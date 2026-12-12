"""Step 17b: when the server cannot be reached he sees his last grid, and nothing pretends to be saved.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_offline_worker.py

Sources: architecture 9.4 (the shell and `GET /api/day` are network-first and never cache-first; only when the network fails
does the worker serve the last shell and the last day together, painted with their time under `Offline · view only`; static
assets are cache-first under a versioned cache name; POST is never intercepted and never queued; when a read fails every write
control is disabled with the failure words and returns after the next successful read); PRD FR-45 (read-only offline, no write
queue in v1); the epics' offline story; EXPERIENCE.md (`Offline · view only`, the grid stamped with its time, no pretend
success, no offline queue); the phone contract for the worker (a sessionless `GET /sw.js`; never caches a 401 or 403; on a 401
`sign_in_on_this_phone` it deletes its caches and goes to `/signin`; never intercepts POST; lets redirects through; no polling).

How the tests drive the worker: a real Chromium context with service workers allowed, the real app behind a thin front that logs
every request it receives and can be told to answer a path with something else (a 401, a 403, a redirect). "Offline" is
`context.set_offline(True)`: the page's and the worker's requests both fail, the way a phone with no signal fails. The server
clock is fixed and moved between visits, so a stale painting is told from a fresh one.

DOM contract the builder implements (the tests rely on exactly these):
  * `GET /sw.js` answers 200 with no session, a JavaScript content type and a revalidating `Cache-Control` (`no-cache`,
    `no-store` or `max-age=0`). The shell registers it; its scope covers `/app` (derived: a worker that cannot control the shell
    cannot serve it).
  * Offline, `/app` paints the last grid (the same squares) and an element whose text starts `Offline · view only` and, in itself
    or its parent, carries the time of the last read: the `generated_at` of the day it paints, written as HH:MM in the viewer's
    time zone (derived from architecture 9.4: "with their time"). No such text exists while the server answers.
  * Offline, every write control in the open panel (`button[data-action]`) is disabled (`disabled` or `aria-disabled="true"`),
    the failure words `Intendora is not answering. It runs on your computer: wake it, or run intendora there again. Showing your last saved view; changes wait until then.` are on screen, and a squares'
    panel still opens (reading is allowed). After the next successful read the controls are enabled again and the banner is gone.
  * A write sent offline is never queued, never answered by the worker and never replayed: nothing reaches the server afterwards.
  * The worker never answers a 401 or a 403 from its caches and never stores one; both reach the page as the server sent them.
    A 401 with `error.code` `sign_in_on_this_phone` empties every cache and lands the page on `/signin`, for a navigation and
    for a fetch the page makes. A redirect on a navigation is passed through (the page lands where the server sent it).
  * No polling: once the page and the worker are settled, neither sends a request of its own, online or offline, but the page's light check of the store's stamp (`GET /api/health`).
"""

import contextlib
import json
import os
import re
import socket
import tempfile
import threading
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import Error as PlaywrightError
from support_polling import let_the_page_idle, poll_until, watch_for
from support_writes import is_persons_write

from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

TZ = ZoneInfo("Europe/Lisbon")
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
FIRST_READ = datetime(2026, 12, 7, 10, 7, tzinfo=TZ)  # a busy day; the stamp the offline banner must carry is 10:07
NEXT_DAY = datetime(2026, 12, 8, 11, 33, tzinfo=TZ)  # the server moves on between two visits
BANNER = "Offline · view only"
UNAVAILABLE = "Intendora is not answering. It runs on your computer: wake it, or run intendora there again. Showing your last saved view; changes wait until then."
STEP = "s-clean-out"
SIGN_IN = {"ok": False, "error": {"code": "sign_in_on_this_phone", "message": "Sign in on this phone."}}
NOT_SIGNED = {"ok": False, "error": {"code": "no_session", "message": "No session."}}
COMPUTER_ONLY = {"ok": False, "error": {"code": "this_is_done_on_the_computer", "message": "Use the computer."}}


class Front:
    """An ASGI wrapper: logs `(method, path)` for every request, answers `rules[path]` instead of the app when one is set."""

    def __init__(self, app):
        self.app = app
        self.log = []
        self.rules = {}

    async def __call__(self, scope, receive, send):  # noqa: RET503
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        method, path = scope["method"], scope["path"]
        self.log.append((method, path))
        rule = self.rules.get(path)
        if path == "/signin" and rule is None:
            rule = (
                200,
                {"content-type": "text/html; charset=utf-8"},
                b"<!doctype html><title>Sign in</title><p>Sign in on this phone</p>",
            )
        if rule is None:
            return await self.app(scope, receive, send)
        status, headers, body = rule
        await send({"type": "http.response.start", "status": status,
                    "headers": [(k.encode(), v.encode()) for k, v in {**headers, "content-length": str(len(body))}.items()]})  # fmt: skip
        await send({"type": "http.response.body", "body": body})

    def answer(self, path, status, body):
        data = json.dumps(body).encode()
        self.rules[path] = (status, {"content-type": "application/json"}, data)

    def redirect(self, path, to):
        self.rules[path] = (303, {"location": to}, b"")

    def writes(self):
        """The person's writes that reached the server: the page's own `note_shown` (AD-21) is not one."""
        return len([1 for m, p in self.log if is_persons_write(m, p)])

    def count(self, method=None, path=None):
        return len([1 for m, p in self.log if (method is None or m == method) and (path is None or p == path)])


@contextlib.contextmanager
def service():
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(), "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        mod("loader").load_grid(store, json.load(f), now=LOADED_AT)
    clock = {"now": FIRST_READ}
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: clock["now"])
    front = Front(app)
    front.clock = clock
    server = uvicorn.Server(uvicorn.Config(front, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        yield url, front
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


READY = """() => Promise.race([
  navigator.serviceWorker.ready.then((r) => ({ scope: r.scope, script: (r.active || {}).scriptURL || null })),
  new Promise((done) => setTimeout(() => done(null), 25000)),
])"""
CACHE_NAMES = "async () => await caches.keys()"
FETCH_DAY = """async () => {
  try {
    const r = await fetch('/api/day');
    let body = null;
    try { body = await r.json(); } catch (_) {}
    return { status: r.status, body };
  } catch (e) { return { failed: String(e) }; }
}"""
STAMP = """(banner) => {
  const hits = [...document.querySelectorAll('body *')].filter((e) => e.innerText && e.innerText.includes(banner));
  if (!hits.length) return null;
  const el = hits.reduce((a, b) => (b.innerText.length < a.innerText.length ? b : a));
  return { own: el.innerText, around: el.parentElement ? el.parentElement.innerText : '' };
}"""
DISABLED = """() => [...document.querySelectorAll('[role="dialog"] button[data-action]')].map((b) => ({
  action: b.dataset.action, off: b.disabled || b.getAttribute('aria-disabled') === 'true' }))"""


class Phone:
    """One browser context with service workers allowed, a Lisbon clock and an en-GB locale."""

    def __init__(self, browser, url, front):
        self.url, self.front = url, front
        self.context = browser.new_context(
            viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True,
            service_workers="allow", timezone_id="Europe/Lisbon", locale="en-GB",
        )  # fmt: skip
        self.page = self.context.new_page()
        self.requests = []
        self.page.on("request", lambda r: self.requests.append(r))
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))

    def close(self):
        self.context.close()

    def open(self):
        self.page.goto(self.url + "/app", wait_until="load")
        self.page.wait_for_selector('[role="gridcell"][data-node]')

    def registered(self):
        return self.page.evaluate(READY)

    def seed(self):
        """One online visit, the worker taking control, then two more visits so that whatever it keeps is kept."""
        self.open()
        reg = self.registered()
        assert reg, "the shell registered no service worker (GET /sw.js has to be served and registered by the page)"
        assert reg["script"] and reg["script"].endswith("/sw.js"), reg
        for _ in range(2):
            self.page.reload(wait_until="load")
            self.page.wait_for_selector('[role="gridcell"][data-node]')
        self.page.evaluate(FETCH_DAY)  # the day read a launch or a focus makes; the worker may keep it
        poll_until(lambda: self.page.evaluate("caches.match('/api/day').then((r) => !!r)"), 5)
        let_the_page_idle(self.page)

    def offline(self, on=True):
        self.context.set_offline(on)

    def reload_offline(self):
        self.offline(True)
        self.page.reload(wait_until="load")
        self.page.wait_for_selector('[role="gridcell"][data-node]', timeout=5000)

    def nodes(self):
        return sorted(self.page.eval_on_selector_all(".board [data-node]", "els => els.map(e => e.dataset.node)"))

    def day(self):
        return json.loads(self.page.eval_on_selector("#day", "e => e.textContent"))

    def text(self):
        return self.page.evaluate("document.body.innerText")

    def open_panel(self, node_id=STEP):
        self.page.locator(f'.board [data-node="{node_id}"]').first.tap()
        self.page.wait_for_selector('[role="dialog"]', state="visible")

    def panel_keys(self):
        return self.page.evaluate(DISABLED)

    def caches(self):
        return self.page.evaluate(CACHE_NAMES)

    def posts(self):
        return [r for r in self.requests if is_persons_write(r.method, r.url)]


# ------------------------------------------------------------------------------------------------- the worker file


def fetch_plain(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:  # no cookie, no header: nobody signed in
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def test_the_worker_file_is_served_without_a_session_as_javascript_that_is_always_revalidated():
    with service() as (url, _):
        status, headers, body = fetch_plain(url + "/sw.js")
        assert status == 200, f"GET /sw.js answered {status}"
        assert "javascript" in headers.get("content-type", "").lower(), headers.get("content-type")
        cache = headers.get("cache-control", "").lower()
        assert any(w in cache for w in ("no-cache", "no-store", "max-age=0")), (
            f"a worker file that can be cached: {cache!r}"
        )
        assert len(body) > 50, "the worker is empty"
        # beside it, the other half: a path that is not the worker is still not answered with it
        status, _, other = fetch_plain(url + "/sw-not-here.js")
        assert status == 404 and other != body


def test_the_worker_keeps_no_write_queue_and_asks_for_no_background_sync():
    with service() as (url, _):
        status, _, body = fetch_plain(url + "/sw.js")
        assert status == 200, f"GET /sw.js answered {status}"
        text = body.decode("utf-8", errors="ignore")
        assert not re.search(r"""['"](periodic)?sync['"]""", text), "the worker listens for a sync event"
        assert "SyncManager" not in text and "indexedDB" not in text, "the worker holds a queue or a store of writes"


def test_the_shell_registers_the_worker_and_it_covers_the_shell(browser):
    with service() as (url, _):
        p = Phone(browser, url, None)
        try:
            p.open()
            reg = p.registered()
            assert reg, "the shell registered no service worker"
            assert reg["script"].endswith("/sw.js"), reg
            assert reg["scope"] == url + "/", f"the scope is {reg['scope']!r}; it must cover /app"
        finally:
            p.close()


# ------------------------------------------------------------------------------------- online launch: the network wins


def test_an_online_launch_paints_the_server_day_and_never_a_cached_one(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            first = p.day()["day"]
            assert first == "2026-12-07"
            before = front.count("GET", "/app")
            front.clock["now"] = NEXT_DAY  # the server moved on while the page was closed
            p.page.reload(wait_until="load")
            p.page.wait_for_selector('[role="gridcell"][data-node]')
            assert front.count("GET", "/app") == before + 1, "the launch did not ask the server for the shell"
            assert p.day()["day"] == "2026-12-08", f"the page painted {p.day()['day']}: a cached day, not the server's"
            assert p.day()["generated_at"].startswith("2026-12-08T11:33")
            assert BANNER not in p.text(), "the offline banner is up while the server answers"
            label = p.page.inner_text("#day-label")
            assert "8" in label and "Tuesday" in label, f"the day label shows {label!r}, not the server's day"
        finally:
            p.close()


def test_the_day_read_is_network_first_too(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            front.clock["now"] = NEXT_DAY
            out = p.page.evaluate(FETCH_DAY)
            assert out.get("status") == 200 and out["body"]["day"] == "2026-12-08", f"a cached day was served: {out}"
        finally:
            p.close()


# --------------------------------------------------------------------------------------- offline: the last grid, read only


def test_offline_the_last_grid_is_painted_with_its_time_under_the_banner(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            online = p.nodes()
            assert online, "no squares online"
            front.clock["now"] = NEXT_DAY  # an offline phone must show the last read it made, not anything newer
            p.reload_offline()
            assert p.nodes() == online, "offline paints other squares than the last read"
            assert p.day()["generated_at"].startswith("2026-12-07T10:07"), p.day()["generated_at"]
            stamp = p.page.evaluate(STAMP, BANNER)
            assert stamp, f"no banner reading {BANNER!r}; the page says {p.text()[:200]!r}"
            assert stamp["own"].strip().startswith(BANNER), stamp
            assert re.search(r"\b10[:.h]07\b", stamp["own"] + " " + stamp["around"]), (
                f"the banner carries no 10:07: {stamp}"
            )
        finally:
            p.close()


def test_offline_every_write_control_is_disabled_with_the_words_and_the_panel_still_opens(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            p.open_panel()  # online: the keys are alive (the other half of the check)
            keys = p.panel_keys()
            assert keys and all(not k["off"] for k in keys), f"online keys are disabled: {keys}"
            p.reload_offline()
            p.open_panel()  # reading still works offline
            keys = p.panel_keys()
            assert any(k["action"] == "done" for k in keys), f"the Done key is missing offline: {keys}"
            assert all(k["off"] for k in keys), (
                f"a write control is enabled offline: {[k for k in keys if not k['off']]}"
            )
            assert UNAVAILABLE in p.text(), "the failure words are not on screen"
            live = p.page.evaluate(
                "[...document.querySelectorAll('input, textarea, select')].filter(e => !e.disabled).length"
            )
            assert live == 0, "a setup input is still enabled offline"
        finally:
            p.close()


def test_controls_come_back_after_the_next_successful_read(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            p.reload_offline()
            assert BANNER in p.text()
            p.offline(False)
            p.page.reload(wait_until="load")
            p.page.wait_for_selector('[role="gridcell"][data-node]')
            assert BANNER not in p.text(), "the banner stayed after a successful read"
            assert UNAVAILABLE not in p.text()
            p.open_panel()
            keys = p.panel_keys()
            assert keys and all(not k["off"] for k in keys), f"controls stayed disabled online: {keys}"
        finally:
            p.close()


# ------------------------------------------------------------------------------------- no write is queued, kept or replayed


def test_a_write_online_goes_straight_to_the_server_and_not_through_the_worker(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            p.open_panel()
            with p.page.expect_response(
                lambda r: "/api/ops/" in r.url and r.request.method == "POST", timeout=4000
            ) as info:
                p.page.locator('[role="dialog"] button[data-action="done"]').tap()
            assert info.value.ok
            assert info.value.from_service_worker is False, "the worker answered a write"
            assert front.writes() == 1
        finally:
            p.close()


def test_a_write_offline_is_not_sent_not_queued_and_not_replayed_when_the_server_comes_back(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            p.reload_offline()
            p.open_panel()
            p.page.evaluate('document.querySelector(\'[role="dialog"] button[data-action="done"]\').click()')
            let_the_page_idle(p.page)
            assert not p.page.locator("#notice").filter(has_text="Recorded").count(), "the page says Recorded offline"
            # a write sent by hand, past the disabled key: it fails at the network, and the worker does not answer it
            out = p.page.evaluate(
                """async () => { try { const r = await fetch('/api/ops/record_event', {method: 'POST',
                headers: {'Content-Type': 'application/json'}, body: JSON.stringify({kind: 'done', node_id: 's-clean-out',
                idempotency_key: 'by-hand'})}); return {status: r.status}; } catch (e) { return {failed: String(e)}; } }"""
            )
            assert "failed" in out, f"the offline write got an answer: {out}"
            before = front.writes()
            p.offline(False)
            watch_for(
                p.page, lambda: front.writes() != before, 3.0, 0.1
            )  # long enough for any replay, a sync or a retry to show itself
            assert front.writes() == before == 0, "a write reached the server after the connection came back"
            assert not [r for r in p.posts() if r.url.startswith(url) and r.response() is not None and r.response().ok]
        finally:
            p.close()


# -------------------------------------------------------------------------------------------- 401 and 403 are never kept


@pytest.mark.parametrize("status, body", [(401, NOT_SIGNED), (403, COMPUTER_ONLY)])
def test_a_401_or_403_reaches_the_page_as_sent_and_is_never_kept_for_offline(browser, status, body):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            names = p.caches()
            assert names, "the worker keeps nothing at all, so an offline phone has no last grid"
            front.answer("/api/day", status, body)
            front.answer("/app", status, body)
            reply = p.page.request.get(url + "/app")  # no worker on this one; the server's word
            assert reply.status == status
            out = p.page.evaluate(FETCH_DAY)
            assert out.get("status") == status, (
                f"the worker changed the answer ({out}); it must pass a {status} through"
            )
            assert out["body"]["error"]["code"] == body["error"]["code"]
            p.page.reload(wait_until="load")  # a navigation answered with the same status
            assert p.page.url.startswith(url + "/app")
            assert p.caches(), "a refusal emptied the caches (only the sign-in code does that)"
            front.rules.clear()
            p.reload_offline()  # what is kept is the last GOOD read, never the refusal
            assert p.nodes(), "offline shows no grid after a refusal was seen"
            assert BANNER in p.text()
            offline_day = p.page.evaluate(FETCH_DAY)
            assert offline_day.get("status") == 200 and offline_day["body"].get("ok") is True, (
                f"offline /api/day is {offline_day}: a refusal was kept"
            )
            assert p.page.url.startswith(url + "/app")
        finally:
            p.close()


def test_a_refusal_alone_never_becomes_the_offline_page(browser):
    """The worker meets a 403 as its very first answer to /app: going offline later must not paint it as the last grid."""
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            front.answer("/api/day", 403, COMPUTER_ONLY)
            front.answer("/app", 403, COMPUTER_ONLY)
            for _ in range(2):
                p.page.reload(wait_until="load")
            let_the_page_idle(p.page)
            p.offline(True)
            p.page.reload(wait_until="load")
            body = p.text()
            assert "this_is_done_on_the_computer" not in body and "Use the computer." not in body, (
                "a 403 was painted offline"
            )
            assert p.page.locator('[role="gridcell"][data-node]').count() > 0, "no last grid after a refusal"
        finally:
            p.close()


def test_a_401_sign_in_on_a_navigation_empties_every_cache_and_goes_to_signin(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            assert p.caches(), "nothing was kept, so there is nothing to empty"
            front.answer("/app", 401, SIGN_IN)
            front.answer("/api/day", 401, SIGN_IN)
            p.page.reload(wait_until="load")
            p.page.wait_for_url(re.compile(r"/signin$"), timeout=6000)
            assert "Sign in on this phone" in p.text()
            assert p.caches() == [], f"the caches survived a sign-in 401: {p.caches()}"
            # and a phone that is now offline has no last grid of the signed-out person to show
            front.rules.clear()
            p.offline(True)
            with pytest.raises(PlaywrightError):
                p.page.goto(url + "/app", wait_until="load", timeout=4000)
                p.page.wait_for_selector('[role="gridcell"][data-node]', timeout=2000)
        finally:
            p.close()


def test_a_401_sign_in_on_a_read_the_page_makes_empties_every_cache_and_goes_to_signin(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            assert p.caches()
            front.answer("/api/day", 401, SIGN_IN)
            with contextlib.suppress(Exception):
                p.page.evaluate(FETCH_DAY)
            p.page.wait_for_url(re.compile(r"/signin$"), timeout=6000)
            assert p.caches() == [], f"the caches survived a sign-in 401: {p.caches()}"
        finally:
            p.close()


# ------------------------------------------------------------------------------------------------------------ redirects


def test_a_redirect_on_the_shell_passes_through_and_the_cached_grid_does_not_take_its_place(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            front.redirect("/app", "/signin")
            p.page.goto(url + "/app", wait_until="load")
            assert p.page.url == url + "/signin", (
                f"the page is at {p.page.url}; the worker kept the redirect from the person"
            )
            assert "Sign in on this phone" in p.text()
            assert p.page.locator('[role="gridcell"]').count() == 0, "the cached grid replaced a redirect"
        finally:
            p.close()


def test_a_redirect_is_not_what_the_phone_shows_offline_later(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            front.redirect("/app", "/signin")
            p.page.goto(url + "/app", wait_until="load")
            front.rules.clear()
            p.offline(True)
            p.page.goto(url + "/app", wait_until="load")
            p.page.wait_for_selector('[role="gridcell"][data-node]', timeout=5000)
            assert BANNER in p.text(), "offline did not show the last good grid after a redirect was seen"
        finally:
            p.close()


# ------------------------------------------------------------------------------------------------------------ no polling


def update_check(url):
    """The browser's own check of the worker file and of the static files it already has is not polling; neither is the page's one light check of the store's stamp (the page shows the graph as it is)."""
    return url.endswith(("/sw.js", "/api/health"))


def quiet(log):
    return [(m, path) for m, path in log if path not in ("/sw.js", "/api/health")]


def test_nothing_polls_online_or_offline(browser):
    with service() as (url, front):
        p = Phone(browser, url, front)
        try:
            p.seed()
            let_the_page_idle(p.page)
            mark = len(front.log)
            seen = len(p.requests)
            watch_for(
                p.page,
                lambda: quiet(front.log[mark:]) != [] or any(not update_check(r.url) for r in p.requests[seen:]),
                4.0,
                0.1,
            )
            assert quiet(front.log[mark:]) == [], f"the server saw requests nobody asked for: {quiet(front.log[mark:])}"
            assert not [r for r in p.requests[seen:] if not update_check(r.url)], [
                (r.method, r.url) for r in p.requests[seen:] if not update_check(r.url)
            ]
            p.reload_offline()
            let_the_page_idle(p.page)
            seen = len(p.requests)
            mark = len(front.log)
            watch_for(
                p.page,
                lambda: quiet(front.log[mark:]) != [] or any(not update_check(r.url) for r in p.requests[seen:]),
                4.0,
                0.1,
            )
            assert not [r for r in p.requests[seen:] if not update_check(r.url)], (
                f"the offline page keeps trying: {[(r.method, r.url) for r in p.requests[seen:] if not update_check(r.url)]}"
            )
            assert quiet(front.log[mark:]) == []
        finally:
            p.close()
