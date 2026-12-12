"""Step 7 review, finding 4: an open page notices other writes, a hidden page coming back, and a new day. Real browser.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_page_sync.py

Contract the tests pin (sources: architecture 9.3 and AD-10, Story 5.3 of the epics, the review's probes):
  * Reads: the answer of a write carries `seq` and its patch `base_seq`; `GET /api/day` carries `seq`, `day` and
    `next_day_start_at` (and takes `?centre=` for a Goal's own 9x9).
  * A write whose patch `base_seq` is not the `seq` the page last saw is not painted as it stands: the page reads `/api/day`
    (with `?centre=` inside a nested grid) and shows what that says. A write with no one in between sends no extra read.
  * The `visibilitychange` event to `visible` makes one read of `/api/day`; the page repaints only when the answer differs
    from what it shows (the board's DOM is not touched when nothing changed).
  * The page sets one timer for `next_day_start_at`; when the clock crosses it, one read and a repaint for the new day,
    announced in `#notice` (derived: the architecture says "a polite announcement"; its words are the builder's).
  * After a Done inside a Goal's own 9x9 the overview shows the server's counts and exactly one Suggested next.
  * An idle, visible page reads nothing but the store's stamp (`GET /api/health`, every second or two): no day read, no write; a stamp that
    did not move makes no further read. (Old rule: no request at all; the page now shows the graph as it is, see test_page_follows_the_graph.py.)
What the page shows is read from the squares: the count in the aria-label (`N of M today`), the words `Suggested next` in the
label, and the single `data-suggested="true"` marker. It is compared with the service's own `GET /api/day`, never with
what the test last wrote.

Derived (technical): all of the above. Wording and look are not pinned.
"""

import json
import os
import re
import socket
import tempfile
import threading
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta

import pytest
from support_grid_pages import (
    CLOCK,
    DESKTOP,
    LOADED_AT,
    PHONE,
    choose,
    chromium,
    demo_grid,
    dialogs,
    get_day,
    open_panel,
    wait_until,
)
from support_polling import let_the_page_idle, poll_quiet, poll_until, watch_for

from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

VIEWPORTS = ["phone", "desktop"]
COUNTED = ("step", "habit", "quest")
DAY_URL = re.compile(r"/api/day(\?.*)?$")


class MovingClock:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


@contextmanager
def serve_moving():
    """The demo grid under uvicorn with a clock the test can move; yields (url, clock)."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(), "store"))
    mod("loader").load_grid(store, demo_grid(), now=LOADED_AT)
    clock = MovingClock(CLOCK)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=clock)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        yield url, clock
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


class Open:
    """A page on the service, with every request it makes recorded."""

    def __init__(self, browser, url, viewport, fake_time=None):
        self.url, self.phone = url, viewport == "phone"
        self.context = browser.new_context(
            viewport=PHONE if self.phone else DESKTOP, has_touch=self.phone, is_mobile=self.phone
        )
        self.context.set_default_timeout(10000)
        self.page = self.context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.requests = []
        self.in_flight = set()
        self.page.on("request", lambda r: (self.requests.append((r.method, r.url)), self.in_flight.add(r)))
        self.page.on("requestfinished", lambda r: self.in_flight.discard(r))
        self.page.on("requestfailed", lambda r: self.in_flight.discard(r))
        if fake_time is not None:
            self.page.clock.install(time=fake_time)
        self.page.goto(url + "/app", wait_until="load")
        self.page.wait_for_selector('[role="gridcell"][data-node]')
        self.settle_load()
        self.mark()

    def settle_load(self, quiet=0.7, limit=10.0):
        """The page is idle once its own load is over: several features note at load what they showed (AD-21), one at a time, each after the
        previous answer, so the load is settled when nothing is in flight and nothing new was sent for `quiet` seconds. Only then does a test
        start counting (`mark`) or change the world behind the page's back."""
        idle = poll_quiet(
            lambda: len(self.requests),
            quiet=quiet,
            seconds=limit,
            busy=lambda: self.in_flight,
            each=lambda: self.page.evaluate("true"),  # a Playwright call each round delivers the request events
        )
        assert idle, f"the page never became idle after load: {self.requests[-4:]}, in flight {len(self.in_flight)}"

    def mark(self):
        self.base = len(self.requests)

    def day_reads(self):
        """The `/api/day` reads the page made since `mark()` (the page's own load is before the mark)."""
        return [u for m, u in self.requests[self.base :] if m == "GET" and DAY_URL.search(u)]

    def any_requests(self):
        return [(m, u) for m, u in self.requests[self.base :] if "/static/" not in u]

    def close(self):
        self.context.close()

    def done_on(self, selector):
        open_panel(self.page, selector, self.phone)
        with self.page.expect_response(
            lambda r: "/api/ops/record_event" in r.url and r.request.method == "POST"
        ) as info:
            key = self.page.locator('[role="dialog"] button[data-action="done"]')
            assert key.count() == 1, "the panel has no single Done key"
            key.tap() if self.phone else key.click()
        return info.value.json()

    def observe(self):
        self.page.evaluate(
            """(() => { window.__muts = []; const b = document.querySelector('[data-view="overview"]');
            new MutationObserver((l) => { window.__muts.push(...l.map((m) => m.type + ':' + (m.attributeName || ''))); })
              .observe(b, {subtree: true, childList: true, attributes: true, characterData: true}); })()"""
        )

    def mutations(self):
        return self.page.evaluate("window.__muts")


def outside_done(url, node_id, key):
    """Another client (the person's other device): a direct write through the page's door, as the review's probe did."""
    req = urllib.request.Request(
        f"{url}/api/ops/record_event",
        data=json.dumps({"kind": "done", "node_id": node_id, "idempotency_key": key}).encode(),
        headers={"Content-Type": "application/json", "Origin": url},
    )
    out = json.load(urllib.request.urlopen(req))
    assert out["ok"] is True, out
    return out


HIDE = """() => { Object.defineProperty(document, 'visibilityState', {value: 'hidden', configurable: true});
  Object.defineProperty(document, 'hidden', {value: true, configurable: true});
  document.dispatchEvent(new Event('visibilitychange')); }"""
SHOW = """() => { Object.defineProperty(document, 'visibilityState', {value: 'visible', configurable: true});
  Object.defineProperty(document, 'hidden', {value: false, configurable: true});
  document.dispatchEvent(new Event('visibilitychange')); }"""

PICTURE = """() => {
  const shown = [...document.querySelectorAll('[data-view="overview"]')].filter((e) => {
    const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return !e.hidden && s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0;
  });
  if (shown.length !== 1) return {error: 'visible overview grids: ' + shown.length};
  const b = shown[0];
  return {centre: b.dataset.centre || null,
    marked: b.querySelectorAll('[data-suggested="true"]').length,
    squares: [...b.querySelectorAll('[role="gridcell"][data-node]')].map((e) => ({node: e.dataset.node, label: e.getAttribute('aria-label') || ''}))};
}"""


def page_picture(page):
    """{node id: (done, target) or None, underlined} of the visible grid, plus the count of underline markers.
    A Goal shows twice on the grid, so squares are grouped by node id and must all agree."""
    snap = page.evaluate(PICTURE)
    assert "error" not in snap, snap
    seen = {}
    for sq in snap["squares"]:
        m = re.search(r"(\d+) of (\d+) today", sq["label"])
        value = ((int(m.group(1)), int(m.group(2))) if m else None, "Suggested next" in sq["label"])
        seen.setdefault(sq["node"], set()).add(value)
    return {n: (next(iter(v)) if len(v) == 1 else ("DISAGREE", sorted(map(str, v)))) for n, v in seen.items()}, snap


def server_picture(day):
    out = {}
    for n in day["nodes"]:
        counted = n["type"] in COUNTED and n["target"] > 0
        out[n["node_id"]] = ((n["done_today"], n["target"]) if counted else None, bool(n["suggested_next"]))
    return out


def differs(url, page, centre=None):
    """'' when the page shows what the service says, else the plain difference."""
    day = get_day(url, centre)
    truth = server_picture(day)
    shown, snap = page_picture(page)
    if snap["centre"] != centre:
        return f"the page shows the grid of {snap['centre']}, the test expected {centre}"
    bad = {n: (v, truth.get(n)) for n, v in shown.items() if truth.get(n) != v}
    if bad:
        return f"page vs service (page, service): {bad}"
    want = 1 if any(v[1] for v in truth.values()) else 0
    if snap["marked"] != want:
        return f"the page marks {snap['marked']} squares Suggested next, the service names {want}"
    return ""


def agrees(url, page, centre=None, seconds=4.0):
    wait_until(lambda: differs(url, page, centre) == "", seconds)
    return differs(url, page, centre)


# ------------------------------------------------------------------ (a) another client wrote, then a Done on the page


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_done_on_the_page_after_another_clients_write_shows_the_services_counts_and_underline(browser, viewport):
    with serve_moving() as (url, _):
        p = Open(browser, url, viewport)
        try:
            assert differs(url, p.page) == "", "the page does not start from the service's own picture"
            seq_before = get_day(url)["seq"]
            outside_done(url, "h-cook-supper", "other-device-1")  # the underline's square is done from outside
            assert get_day(url)["seq"] > seq_before
            p.mark()
            out = p.done_on('[data-view="overview"] [data-node="q-knife"]')
            assert out["ok"] is True
            assert out["patch"]["base_seq"] > seq_before, (
                "the probe is not behind: the answer's patch was taken after the outside write"
            )
            problem = agrees(url, p.page)
            assert problem == "", f"the page was behind (the answer's seq told it so) and was not repainted: {problem}"
            shown, snap = page_picture(p.page)
            assert shown["h-cook-supper"][0] == (1, 1), "the outside Done is not shown"
            assert shown["q-knife"][0] == (1, 1), "the page's own Done is not shown"
            assert len(p.day_reads()) == 1, f"one read of the day expected, got {p.day_reads()}"
            assert p.errors == []
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_done_on_the_page_with_no_one_in_between_is_painted_from_its_answer_with_no_extra_read(browser, viewport):
    with serve_moving() as (url, _):
        p = Open(browser, url, viewport)
        try:
            p.done_on('[data-view="overview"] [data-node="q-knife"]')
            assert agrees(url, p.page) == ""
            assert page_picture(p.page)[0]["q-knife"][0] == (1, 1)
            let_the_page_idle(p.page)
            assert p.day_reads() == [], f"the page was in step, so the answer's patch is enough: {p.day_reads()}"
        finally:
            p.close()


# ------------------------------------------------------------------ (b) the page is hidden, then shown again


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_shown_again_after_another_clients_write_it_reads_the_day_once_and_repaints(browser, viewport):
    with serve_moving() as (url, _):
        p = Open(browser, url, viewport)
        try:
            p.page.evaluate(HIDE)
            outside_done(url, "h-cook-supper", "other-device-2")
            let_the_page_idle(p.page)
            assert p.day_reads() == [], "a hidden page must not read the day"
            assert differs(url, p.page) != "", "the probe is wrong: the page already agrees"
            p.page.evaluate(SHOW)
            assert agrees(url, p.page) == "", differs(url, p.page)
            assert poll_until(lambda: len(p.day_reads()) >= 1, 3, page=p.page), (
                "shown again, the page did not read the day"
            )
            let_the_page_idle(p.page)
            assert len(p.day_reads()) == 1, f"one read when shown, got {p.day_reads()}"
            assert page_picture(p.page)[0]["h-cook-supper"][0] == (1, 1)
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_shown_again_with_nothing_changed_it_reads_once_and_touches_nothing(browser, viewport):
    with serve_moving() as (url, _):
        p = Open(browser, url, viewport)
        try:
            p.observe()
            p.page.evaluate(HIDE)
            p.page.evaluate(SHOW)
            assert poll_until(lambda: len(p.day_reads()) >= 1, 3, page=p.page), (
                "shown again, the page did not read the day"
            )
            let_the_page_idle(p.page)
            assert len(p.day_reads()) == 1, p.day_reads()
            assert p.mutations() == [], f"nothing changed, yet the grid was touched: {p.mutations()[:6]}"
            assert differs(url, p.page) == ""
        finally:
            p.close()


# ------------------------------------------------------------------ (c) the clock crosses next_day_start_at


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_clock_crossing_the_day_start_repaints_once_for_the_new_day(browser, viewport):
    with serve_moving() as (url, clock):
        start = get_day(url)
        p = Open(browser, url, viewport, fake_time=CLOCK)
        try:
            p.done_on('[data-view="overview"] [data-node="h-cook-supper"]')
            assert page_picture(p.page)[0]["h-cook-supper"][0] == (1, 1)
            p.mark()
            before = start["next_day_start_at"]
            assert datetime.fromisoformat(before) > CLOCK
            gap = datetime.fromisoformat(before) - CLOCK.astimezone(datetime.fromisoformat(before).tzinfo)
            p.page.clock.fast_forward(int(gap.total_seconds() - 3600) * 1000)  # one hour before the day starts
            p.page.wait_for_load_state("networkidle")  # no animation frame here: the page's clock is a fake one
            assert p.day_reads() == [], f"before the day start nothing is read: {p.day_reads()}"
            clock.at = clock.at + timedelta(hours=19)  # the service is now in the next day
            assert get_day(url)["day"] != start["day"]
            p.page.clock.fast_forward(2 * 3600 * 1000)  # the page's clock crosses next_day_start_at
            assert wait_until(lambda: len(p.day_reads()) >= 1, 6.0), (
                "the clock crossed the day start and the page read nothing"
            )
            problem = agrees(url, p.page)
            assert problem == "", f"the page does not show the new day: {problem}"
            assert page_picture(p.page)[0]["h-cook-supper"][0] == (0, 1), "yesterday's Done is still shown"
            p.page.wait_for_load_state("networkidle")  # no animation frame here: the page's clock is a fake one
            assert len(p.day_reads()) == 1, f"one repaint for the new day, got {p.day_reads()}"
            notice = p.page.evaluate("(document.getElementById('notice') || {}).textContent || ''").strip()
            assert notice != "", "the new day is not announced in the polite notice"
            assert p.errors == []
        finally:
            p.close()


# ------------------------------------------------------------------ (d) a Done inside a Goal's own 9x9


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_done_inside_a_goals_own_grid_leaves_the_overview_right_on_return(browser, viewport):
    with serve_moving() as (url, _):
        p = Open(browser, url, viewport)
        try:
            open_panel(p.page, '[data-view="overview"] [data-node="g-meals"]', p.phone)
            choose(p.page, "Open this pillar's grid", p.phone)
            nested = '[data-view="overview"][data-centre="g-meals"]'
            p.page.wait_for_selector(nested + ' [data-node="h-cook-supper"]')
            p.done_on(nested + ' [data-node="h-cook-supper"]')
            assert agrees(url, p.page, "g-meals") == "", differs(url, p.page, "g-meals")
            p.page.keyboard.press("Escape")  # the card stays open after a Done; a person closes it to go back
            assert wait_until(lambda: dialogs(p.page) == 0)
            back = p.page.locator("button.back")
            assert back.count() == 1, "no way back to the overview"
            back.tap() if p.phone else back.click()
            p.page.wait_for_selector('[data-view="overview"]:not([data-centre])', state="visible")
            problem = agrees(url, p.page)
            assert problem == "", f"back on the overview it is not the service's picture: {problem}"
            shown, snap = page_picture(p.page)
            assert snap["marked"] == 1, f"exactly one Suggested next on the overview, found {snap['marked']}"
            assert shown["h-cook-supper"][0] == (1, 1)
        finally:
            p.close()


# ------------------------------------------------------------------ (e) no polling


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_an_idle_visible_page_sends_no_request(browser, viewport):
    with serve_moving() as (url, _):
        p = Open(browser, url, viewport)
        try:
            # the window is the test's subject: nothing may happen in it but the light check of the stamp
            def more_than_the_stamp():
                return [(m, u) for m, u in p.any_requests() if not u.endswith("/api/health")]

            watch_for(p.page, lambda: more_than_the_stamp() != [], 3.5, 0.1)
            assert p.day_reads() == [], p.day_reads()
            assert more_than_the_stamp() == [], more_than_the_stamp()
        finally:
            p.close()
