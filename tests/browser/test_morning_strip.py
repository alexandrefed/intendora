"""Slice 15a: the morning strip above the grid asks about the night and yesterday once a day, and marks what was done away
from the phone. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped
unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_morning_strip.py

Sources: Story 10.1 of the epics; architecture Appendix C B1 (a later save about the same day is that day's entry, the highest
`seq` wins, nothing is refused as already saved); EXPERIENCE.md and experience/04-daily-use.md (the strip's words are
product copy, word for word); the `setup.html` mock-up, view 1 (the strip's words and its Skip); the design skill (touch keys
at least 44 px, nothing wider than the screen, never over the grid).

The server side exists and is used as it is: the page's day carries `header.morning_strip` (`yesterday_open`,
`morning_sentence`, `grid_time_and_place`) until `note_shown(morning_strip)` has been recorded for the day;
POST /api/ops/note_shown {what: "morning_strip"} (no `targets`), POST /api/ops/save_reflection {sleep, went_well,
differently}, POST /api/ops/record_event {kind: "done", node_id, done_yesterday: true}, GET /api/reflections?from=&to=.

DOM contract the builder implements (the tests rely on exactly these):
  * The strip is `section#strip` (aria-label `This morning`), a child of `.shell` placed in the document before `.board`,
    and never inside it. It is absent from the DOM, or not displayed, when the header has no `morning_strip`.
  * It paints from the day already on the page and, once painted, sends ONE `note_shown` with `what: "morning_strip"` and no
    `targets`. Nothing else is sent by the page by itself: no polling.
  * GR43 (direction C): the strip has no first line and no `strip_done` key. The first thing today is the Today Tray's raised key, with
    its Done (`[data-tray] .is-next .done`, one `record_event` kind `done` for the suggested square) and its `Even just` line; see
    test_first_screen_with_strip.py. The day still carries `header.morning_strip.first_today` (the page makes no request of its own).
  * The lines about yesterday are folded in `#strip-lines`, hidden until the one toggle
    `button[data-action="strip_lines"]` (with `aria-expanded`) is tapped. Inside, in this order: the yesterday list
    `#strip-yesterday` (heading `Anything from yesterday to mark?`, one `li` per square in `header.morning_strip.yesterday_open`
    carrying its title and `button[data-action="done_yesterday"][data-node="<id>"]` reading `Done yesterday`; the whole list
    and its heading are removed when it is empty), then three fields `input[data-field="sleep"]`, `[data-field="went_well"]`,
    `[data-field="differently"]` labelled `How did you sleep? One line, or skip.`, `Yesterday, what went well, and why?`,
    `If you could live yesterday again, what would you do differently?`, then the morning sentence and the "when and where"
    line as plain text when they were written.
  * There is no Save key. The three lines save as typed (after a short pause, or on leaving a field): the last
    `save_reflection` the page sends carries the three values as typed, and the day then holds ONE entry about yesterday,
    the latest words; a later edit the same day replaces it; lines that are blank record nothing.
  * One closing key `button[data-action="skip_strip"]`: it reads `Skip` while no line is typed and `Close` once one is.
    One tap on either closes the strip for the day and sends no write of its own (what was typed is already saved).
    Escape is not part of the contract. The strip never comes back the same day, on any client.
  * A `Done yesterday` key (in the strip or in a square's panel, `button[data-action="done_yesterday"]`) sends one
    `record_event` with `kind: "done"`, the square's `node_id`, `done_yesterday: true` and a non-empty `idempotency_key`; the
    answer's patch repaints the squares it lists, the board is never rebuilt and the page is not reloaded.
  * Every key in the strip is at least 44 px tall and wide; the page never scrolls sideways.
"""

import contextlib
import json
import os
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_polling import let_the_page_idle, poll_quiet, poll_until, watch_for
from support_writes import persons_writes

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
MONDAY = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)  # yesterday: h-cook-supper (1) and h-prep (2) were due
TUESDAY = datetime(2026, 12, 8, 10, 0, tzinfo=TZ)
LAST_MINUTES = datetime(2026, 12, 9, 3, 59, tzinfo=TZ)  # still Tuesday's day: the 04:00 day start has not come
NEXT_DAY = datetime(2026, 12, 9, 4, 30, tzinfo=TZ)  # Wednesday: h-prep had nothing due on Tuesday
SUPPER, PREP = "h-cook-supper", "h-prep"
ASK_YESTERDAY = "Anything from yesterday to mark?"
SLEEP = "How did you sleep? One line, or skip."
WENT_WELL = "Yesterday, what went well, and why?"
DIFFERENTLY = "If you could live yesterday again, what would you do differently?"
SENTENCE = "Slow is smooth, smooth is fast."
WHERE = "At the kitchen table, after breakfast."
REFUSED_TEXT = ("missed", "not done", "skipped", "failed", "streak", "behind", "overdue")


WATCH_GRID = """
(() => {
  window.__stripAtGrid = null;
  const look = () => {
    if (window.__stripAtGrid === null && document.querySelector('.board [role="gridcell"][data-node]')) {
      window.__stripAtGrid = !!document.querySelector('section#strip');
    }
  };
  new MutationObserver(look).observe(document, { subtree: true, childList: true });
})();
"""


class MovingClock:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


@contextlib.contextmanager
def service(at=MONDAY, settings=None):
    """(url, clock): the service on a free port, its own origin allowed; the clock can be moved."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(os.path.join(tempfile.mkdtemp(), "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        grid = json.load(f)
    grid["settings"].update(settings or {})
    mod("loader").load_grid(store, grid, now=LOADED_AT)
    clock = MovingClock(at)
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
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


class Client:
    """One browser context (one device) on /app."""

    def __init__(self, browser, url, wide=False):
        self.url = url
        kw = (
            {"viewport": {"width": 1280, "height": 800}}
            if wide
            else {
                "viewport": {"width": 390, "height": 844},
                "has_touch": True,
                "is_mobile": True,
            }
        )
        self.wide = wide
        self.context = browser.new_context(**kw)
        self.page = self.context.new_page()
        self.page.add_init_script(WATCH_GRID)
        self.page.set_default_timeout(10000)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.requests = []
        self.in_flight = set()
        self.page.on("request", lambda r: (self.requests.append(r), self.in_flight.add(r)))
        self.page.on("requestfinished", lambda r: self.in_flight.discard(r))
        self.page.on("requestfailed", lambda r: self.in_flight.discard(r))
        self.load()

    def load(self):
        self.page.goto(self.url + "/app", wait_until="load")
        self.page.wait_for_selector('[role="gridcell"][data-node]')

    def close(self):
        self.context.close()

    def settle_load(self, quiet=0.7, limit=10.0):
        """The page is idle once its own load is over: the strip, the low-capacity banner and other features each note at load what they showed (AD-21), one at a time after the previous answer, so the load is settled
        when nothing is in flight and nothing new was sent for `quiet` seconds. A test counts what the page does by itself only after that."""
        idle = poll_quiet(
            lambda: len(self.requests), quiet=quiet, seconds=limit, busy=lambda: self.in_flight, each=self.poke
        )
        assert idle, f"the page never became idle after load: {[(r.method, r.url) for r in self.requests[-4:]]}"

    def poke(self):
        """A Playwright call each round, so a captured list of requests is read after the page's events ran."""
        self.page.evaluate("true")

    def tap(self, selector):
        loc = self.page.locator(selector).first
        loc.tap() if not self.wide else loc.click()

    def posts(self, op):
        self.poke()
        return [r for r in self.requests if r.method == "POST" and r.url.endswith(f"/api/ops/{op}")]

    def writes(self):
        self.poke()
        return persons_writes(self.requests)

    def until(self, fn, seconds=3.0, step=0.05):
        """Wait for `fn()`, with a Playwright call each round so the captured request list is current."""
        return poll_until(lambda: (self.poke(), fn())[1], seconds, step)

    def wait_for_post(self, op, seconds=4.0):
        poll_until(lambda: self.posts(op), seconds)
        return self.posts(op)

    def strip_notes(self):
        """The `note_shown` posts about the strip itself: the low-capacity banner (15e) sends its own `note_shown` on a quiet-days day, which is not what these checks count."""
        return [r for r in self.posts("note_shown") if json.loads(r.post_data or "{}").get("what") == "morning_strip"]

    def wait_for_strip_note(self, seconds=4.0):
        poll_until(self.strip_notes, seconds)
        return self.strip_notes()

    def strip(self):
        return self.page.locator("section#strip")

    def strip_shown(self):
        return self.strip().count() == 1 and self.strip().is_visible()

    def expand(self):
        self.tap('#strip button[data-action="strip_lines"]')
        self.page.wait_for_selector("#strip-lines", state="visible", timeout=3000)

    def strip_text(self):
        return self.page.locator("section#strip").inner_text()

    def api(self, method, path, body=None):
        """A same-origin call from the page, as the page itself would make it."""
        return self.page.evaluate(
            """async ([method, path, body]) => {
              const r = await fetch(path, {method, credentials: 'same-origin',
                headers: {'Content-Type': 'application/json'}, body: body ? JSON.stringify(body) : undefined});
              return {status: r.status, json: await r.json()};
            }""",
            [method, path, body],
        )

    def square_rects(self):
        return self.page.evaluate(
            """() => [...document.querySelectorAll('.board [data-node]')].slice(0, 9).map(e => {
              const r = e.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.width), Math.round(r.height)]; })"""
        )

    def mark_board(self):
        self.page.evaluate("window.__board = document.querySelector('.board'); window.__marker = 'same page'")

    def board_untouched(self):
        return self.page.evaluate(
            "window.__marker === 'same page' && window.__board === document.querySelector('.board')"
        )


def post_outside(url, op, body):
    """A write from outside the page, before any page opens (same origin header, as the door wants)."""
    req = urllib.request.Request(
        f"{url}/api/ops/{op}",
        data=json.dumps({**body, "idempotency_key": f"pre-{op}-{time.time_ns()}"}).encode(),
        headers={"Content-Type": "application/json", "Origin": url},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def reflections(c, day="2026-12-06"):
    out = c.api("GET", f"/api/reflections?from={day}&to={day}")
    assert out["status"] == 200, out
    return out["json"]["reflections"]


# --------------------------------------------------------------------------- where it shows, and that it never covers


@pytest.mark.parametrize("wide", [False, True], ids=["phone-390", "desktop-1280"])
def test_the_strip_shows_above_the_grid_and_never_over_it(browser, wide):
    with service() as (url, _clock):
        c = Client(browser, url, wide=wide)
        try:
            assert c.strip_shown(), "no strip on the first opening of the day"
            order = c.page.evaluate(
                """() => { const s = document.querySelector('section#strip'), b = document.querySelector('.board');
                  return { before: !!(s.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING),
                    inside: b.contains(s), inShell: !!s.closest('.shell'), label: s.getAttribute('aria-label'),
                    sb: s.getBoundingClientRect().bottom, bt: b.getBoundingClientRect().top }; }"""
            )
            assert order["inShell"] and order["before"] and not order["inside"], order
            assert order["sb"] <= order["bt"] + 0.5, f"the strip reaches into the grid: {order}"
            assert order["label"] == "This morning"
            assert c.page.locator('.board [role="gridcell"][data-node]').count() >= 9, "the grid is missing"
            assert c.errors == []
        finally:
            c.close()


def test_the_strip_folds_the_lines_about_yesterday_and_no_longer_carries_the_first_thing(browser):
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            embedded = json.loads(c.page.eval_on_selector("#day", "e => e.textContent"))
            assert embedded["header"]["morning_strip"]["first_today"] == {
                "node_id": SUPPER,
                "title": "Cook supper",
                "minimum": "Boil an egg and eat it at the table.",
            }
            assert [
                r
                for r in c.requests
                if r.method == "GET"
                and "/api/" in r.url
                and "/api/signin-code" not in r.url
                and not r.url.endswith("/api/health")
            ] == [], (
                "the first line must come with the day, not from a second read"
            )  # GR30: the page's one read of the sign-in code is not a read of the day
            assert (
                c.page.locator("#strip-first").count() == 0
                and c.page.locator('#strip button[data-action="strip_done"]').count() == 0
            )
            assert "First today" not in c.strip_text()
            raised = c.page.locator(f'[data-tray] [data-tray-node="{SUPPER}"].is-next')
            assert raised.count() == 1, "the first thing today is the tray's raised key"
            assert " ".join(raised.locator(".done").inner_text().split()) == "Done"
            # folded: none of the lines about yesterday is on view until the one tap
            assert not c.page.locator("#strip-lines").is_visible()
            assert ASK_YESTERDAY not in c.strip_text() and SLEEP not in c.strip_text()
            toggle = c.page.locator('#strip button[data-action="strip_lines"]')
            assert toggle.count() == 1 and toggle.get_attribute("aria-expanded") == "false"
            c.expand()
            assert toggle.get_attribute("aria-expanded") == "true"
            body = c.strip_text()
            for words in (ASK_YESTERDAY, SLEEP, WENT_WELL, DIFFERENTLY):
                assert words in body, f"missing: {words}"
            assert body.index(ASK_YESTERDAY) < body.index(SLEEP) < body.index(WENT_WELL) < body.index(DIFFERENTLY)
        finally:
            c.close()


def test_the_grid_is_painted_at_load_together_with_the_strip(browser):
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            assert c.page.evaluate("window.__stripAtGrid") is True, "the grid was painted before the strip was there"
            assert c.strip_shown()
            assert c.page.locator('.board [role="gridcell"][data-node]').count() >= 9
        finally:
            c.close()


def test_the_done_on_the_trays_raised_key_writes_one_done_for_the_suggested_square_and_repaints_it(browser):
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            c.wait_for_strip_note()
            c.mark_board()
            before = c.page.locator(f'.board [data-node="{SUPPER}"]').first.get_attribute("aria-label")
            c.tap("[data-tray] .is-next .done")
            posts = c.wait_for_post("record_event")
            assert len(posts) == 1, "one tap on Done is one write"
            body = json.loads(posts[0].post_data)
            assert body["kind"] == "done" and body["node_id"] == SUPPER and body["idempotency_key"]
            assert not body.get("done_yesterday")
            c.until(
                lambda: c.page.locator(f'.board [data-node="{SUPPER}"]').first.get_attribute("aria-label") != before, 3
            )
            assert c.page.locator(f'.board [data-node="{SUPPER}"]').first.get_attribute("aria-label") != before
            assert c.board_untouched(), "the board was rebuilt or the page reloaded"
        finally:
            c.close()


# --------------------------------------------------------------------------- once a day, across two clients


def test_the_strip_shows_once_per_day_across_two_clients_and_again_on_the_next_day(browser):
    with service() as (url, clock):
        a = Client(browser, url)
        b = None
        try:
            assert a.strip_shown()
            noted = a.wait_for_strip_note()
            assert len(noted) == 1, "the page must note the strip as shown, once"
            body = json.loads(noted[0].post_data)
            assert body["what"] == "morning_strip" and not body.get("targets") and body["idempotency_key"]
            # a second device on the same day: no strip, and the grid is there
            b = Client(browser, url, wide=True)
            assert b.page.locator("section#strip").count() == 0 or not b.strip_shown(), (
                "the second client shows it again"
            )
            assert b.page.locator('.board [role="gridcell"][data-node]').count() >= 9
            assert b.strip_notes() == [], "a client that showed nothing must note nothing"
            # the first device keeps it until it is closed, and its own reload does not bring it back
            assert a.strip_shown(), "the phone must keep the strip until it is closed"
            a.load()
            assert a.page.locator("section#strip").count() == 0 or not a.strip_shown()
            # a new local day asks again
            clock.at = TUESDAY
            fresh = Client(browser, url)
            try:
                assert fresh.strip_shown(), "the next day shows the strip again"
            finally:
                fresh.close()
        finally:
            a.close()
            if b:
                b.close()


def test_the_page_brought_back_to_the_front_across_the_day_start_shows_the_strip(browser):
    with service() as (url, clock):
        c = Client(browser, url)
        try:
            assert c.strip_shown()
            c.tap('#strip button[data-action="skip_strip"]')
            assert not c.strip_shown()
            clock.at = TUESDAY
            c.page.evaluate(
                """() => { Object.defineProperty(document, 'visibilityState', {value: 'visible', configurable: true});
                  Object.defineProperty(document, 'hidden', {value: false, configurable: true});
                  document.dispatchEvent(new Event('visibilitychange')); }"""
            )
            c.until(lambda: c.strip_shown(), 5, step=0.1)
            assert c.strip_shown(), "the strip did not come back on the new day"
        finally:
            c.close()


# --------------------------------------------------------------------------- the lines about yesterday


def test_a_square_left_open_yesterday_is_listed_by_name_with_done_yesterday_and_nothing_reproachful(browser):
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            c.expand()
            rows = c.page.locator("#strip-yesterday li")
            assert rows.count() == 1, "only the square that had a target yesterday is listed"
            assert "Cook supper" in rows.first.inner_text()
            key = rows.first.locator('button[data-action="done_yesterday"]')
            assert key.count() == 1 and key.inner_text().strip() == "Done yesterday"
            assert key.get_attribute("data-node") == SUPPER
            body = c.strip_text().lower()
            for word in REFUSED_TEXT:
                assert word not in body, f"the strip reproaches with {word!r}"
            assert not any(ch.isdigit() for ch in c.strip_text()), "no number is asked or shown"
        finally:
            c.close()


def test_with_no_square_left_open_yesterday_the_line_is_absent_but_the_other_lines_stay(browser):
    with service() as (url, _clock):
        status, out = post_outside(url, "record_event", {"kind": "done", "node_id": SUPPER, "done_yesterday": True})
        assert status == 200 and out["ok"] is True, out
        c = Client(browser, url)
        try:
            assert c.strip_shown()
            c.expand()
            assert c.page.locator("#strip-yesterday").count() == 0
            assert ASK_YESTERDAY not in c.strip_text()
            assert SLEEP in c.strip_text() and WENT_WELL in c.strip_text()
        finally:
            c.close()


def test_the_morning_sentence_and_the_when_and_where_line_show_when_they_were_written(browser):
    with service(settings={"morning_sentence": SENTENCE, "grid_time_and_place": WHERE}) as (url, _clock):
        c = Client(browser, url)
        try:
            c.expand()
            assert SENTENCE in c.strip_text() and WHERE in c.strip_text()
        finally:
            c.close()
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            c.expand()
            assert SENTENCE not in c.strip_text() and WHERE not in c.strip_text()
        finally:
            c.close()


# --------------------------------------------------------------------------- Done yesterday and its window


def test_done_yesterday_in_the_strip_writes_one_done_for_yesterday_and_the_grid_repaints_without_reload(browser):
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            c.expand()
            c.wait_for_strip_note()
            c.mark_board()
            seen = len(c.requests)
            c.tap(f'#strip button[data-action="done_yesterday"][data-node="{SUPPER}"]')
            posts = c.wait_for_post("record_event")
            assert len(posts) == 1, "one tap, one write"
            body = json.loads(posts[0].post_data)
            assert body["kind"] == "done" and body["node_id"] == SUPPER and body["done_yesterday"] is True
            assert body["idempotency_key"]
            c.until(lambda: not (c.page.locator("#strip-yesterday").count()), 3)
            assert c.page.locator("#strip-yesterday").count() == 0, "the marked square must leave the list"
            assert ASK_YESTERDAY not in c.strip_text(), "an emptied list disappears"
            assert c.board_untouched(), "the board was rebuilt or the page reloaded"
            assert [r for r in c.requests[seen:] if r.method == "GET" and "/api/" not in r.url] == []
            # it never changes today's count, and the panel no longer offers the key
            c.tap(f'.board [data-node="{SUPPER}"]')
            c.page.wait_for_selector('[role="dialog"]', state="visible")
            assert c.page.locator('[role="dialog"] button[data-action="done_yesterday"]').count() == 0
            assert c.page.locator('[role="dialog"] button[data-action="done"]').count() == 1, (
                "today's Done is untouched"
            )
        finally:
            c.close()


def test_the_panel_offers_done_yesterday_and_it_writes_a_done_for_yesterday(browser):
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            c.tap('#strip button[data-action="skip_strip"]')
            c.tap(f'.board [data-node="{SUPPER}"]')
            c.page.wait_for_selector('[role="dialog"]', state="visible")
            key = c.page.locator('[role="dialog"] button[data-action="done_yesterday"]')
            assert key.count() == 1 and key.inner_text().strip() == "Done yesterday"
            c.page.locator('[role="dialog"] [data-more]').tap()  # it stands behind `More`
            c.page.wait_for_timeout(300)
            key.tap()
            posts = c.wait_for_post("record_event")
            assert len(posts) == 1, "tapping Done yesterday in the panel sent no single write"
            body = json.loads(posts[0].post_data)
            assert body["kind"] == "done" and body["node_id"] == SUPPER and body["done_yesterday"] is True
        finally:
            c.close()


def test_done_yesterday_works_until_the_end_of_today(browser):
    with service(at=LAST_MINUTES) as (url, _clock):  # 03:59, still the same day as Tuesday
        c = Client(browser, url)
        try:
            c.expand()
            assert c.page.locator(f'#strip-yesterday button[data-node="{PREP}"]').count() == 1
            assert c.page.locator(f'#strip-yesterday button[data-node="{SUPPER}"]').count() == 1
            c.tap(f'#strip button[data-action="done_yesterday"][data-node="{SUPPER}"]')
            posts = c.wait_for_post("record_event")
            assert len(posts) == 1
            assert c.page.evaluate("true")
            assert c.errors == []
        finally:
            c.close()


def test_done_yesterday_is_absent_or_refused_once_the_day_has_passed(browser):
    with service(at=NEXT_DAY) as (url, _clock):  # Tuesday's h-prep rested: nothing was due yesterday
        c = Client(browser, url)
        try:
            c.expand()
            # must-allow beside it: the square that did have a target yesterday is still offered
            assert c.page.locator(f'#strip-yesterday button[data-node="{SUPPER}"]').count() == 1
            assert c.page.locator(f'#strip-yesterday button[data-node="{PREP}"]').count() == 0
            c.tap('#strip button[data-action="skip_strip"]')
            c.tap(f'.board [data-node="{PREP}"]')
            c.page.wait_for_selector('[role="dialog"]', state="visible")
            assert c.page.locator('[role="dialog"] button[data-action="done_yesterday"]').count() == 0
            refused = c.api(
                "POST",
                "/api/ops/record_event",
                {"kind": "done", "node_id": PREP, "done_yesterday": True, "idempotency_key": "late-1"},
            )
            assert refused["json"]["ok"] is False
            assert refused["json"]["error"]["rule"] == "done_yesterday_needs_a_target_yesterday"
        finally:
            c.close()


# --------------------------------------------------------------------------- saving the lines


def type_lines(c, **lines):
    for name, value in lines.items():
        c.page.locator(f'#strip input[data-field="{name}"]').fill(value)


def squares_look(c):
    return c.page.evaluate(
        """() => [...document.querySelectorAll('.board [data-node]')].map(e =>
          [e.dataset.node, e.getAttribute('style'), e.getAttribute('aria-label'), e.className])"""
    )


def wait_saved(c, key, value, seconds=4.0):
    """Wait until the day's entry holds `value` under `key`, polling the API with a Playwright call each round."""
    poll_until(lambda: (lambda entries: bool(entries) and entries[0].get(key) == value)(reflections(c)), seconds, 0.1)
    return reflections(c)


def test_the_lines_save_as_typed_into_one_entry_about_yesterday_and_a_later_edit_becomes_the_days_entry(browser):
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            c.expand()
            labelled = [c.page.get_by_label(w, exact=True).count() for w in (SLEEP, WENT_WELL, DIFFERENTLY)]
            assert labelled == [1, 1, 1], "each field is labelled with the product words"
            assert c.page.locator('#strip button[data-action="save_strip"]').count() == 0, "there is no Save key"
            assert reflections(c) == []
            look = squares_look(c)
            type_lines(
                c,
                sleep="Slept well, woke once.",
                went_well="Cooked early, because I planned it.",
                differently="Start the shopping sooner.",
            )
            c.page.locator('#strip input[data-field="differently"]').blur()
            entries = wait_saved(c, "differently", "Start the shopping sooner.")
            assert len(entries) == 1 and entries[0]["about_day"] == "2026-12-06", entries
            assert entries[0]["sleep"] == "Slept well, woke once."
            assert entries[0]["went_well"] == "Cooked early, because I planned it."
            last = json.loads(c.posts("save_reflection")[-1].post_data)
            assert last["sleep"] == "Slept well, woke once." and last["differently"] == "Start the shopping sooner."
            assert c.posts("record_event") == []
            assert squares_look(c) == look, "no colour, count or readiness changes"
            # the key now reads Close; one tap closes the strip and the lines stay saved
            close = c.page.locator('#strip button[data-action="skip_strip"]')
            assert close.inner_text().strip() == "Close"
            writes_before = len(c.writes())
            close.tap()
            c.until(lambda: not c.strip_shown(), 3)
            assert not c.strip_shown()
            assert len(c.writes()) == writes_before, "closing writes nothing of its own"
            assert len(reflections(c)) == 1
            # later that day: saved as the day's new entry, never refused
            later = c.api(
                "POST", "/api/ops/save_reflection", {"went_well": "A quiet walk too.", "idempotency_key": "later-1"}
            )
            assert later["status"] == 200 and later["json"]["ok"] is True, later
            entries = reflections(c)
            assert len(entries) == 1, "one entry for the day, the later one"
            assert entries[0]["went_well"] == "A quiet walk too."
        finally:
            c.close()


def test_an_edit_in_the_open_strip_replaces_the_days_entry(browser):
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            c.expand()
            type_lines(c, went_well="First words.")
            c.page.locator('#strip input[data-field="went_well"]').blur()
            assert wait_saved(c, "went_well", "First words.")[0]["went_well"] == "First words."
            type_lines(c, went_well="Better words.")
            c.page.locator('#strip input[data-field="went_well"]').blur()
            entries = wait_saved(c, "went_well", "Better words.")
            assert len(entries) == 1 and entries[0]["went_well"] == "Better words."
        finally:
            c.close()


def test_blank_lines_record_nothing_and_skip_closes_the_strip_for_the_day(browser):
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            c.expand()
            type_lines(c, went_well="   ")
            c.page.locator('#strip input[data-field="went_well"]').blur()
            let_the_page_idle(c.page)
            assert reflections(c) == [], "blank lines leave no entry and no mark"
            skip = c.page.locator('#strip button[data-action="skip_strip"]')
            assert skip.inner_text().strip() == "Skip", "no line is typed, so the key reads Skip"
            skip.tap()
            c.until(lambda: not c.strip_shown(), 3)
            assert not c.strip_shown()
            assert reflections(c) == []
        finally:
            c.close()
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            c.mark_board()
            skip = c.page.locator('#strip button[data-action="skip_strip"]')
            assert skip.count() == 1 and skip.inner_text().strip() == "Skip"
            skip.tap()
            c.until(lambda: not c.strip_shown(), 3)
            assert not c.strip_shown()
            assert c.posts("save_reflection") == [] and c.posts("record_event") == []
            assert reflections(c) == []
            assert c.board_untouched()
            c.load()
            assert not c.strip_shown(), "Skip closes the strip for the day"
        finally:
            c.close()


# --------------------------------------------------------------------------- touch, width, steadiness, no polling


def test_keys_are_at_least_44_px_and_nothing_scrolls_sideways_at_390(browser):
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            c.expand()
            keys = c.page.evaluate(
                """() => [...document.querySelectorAll('#strip button, #strip input')]
                  .filter(e => e.getClientRects().length).map(e => {
                    const r = e.getBoundingClientRect();
                    return [e.dataset.action || e.dataset.field, Math.round(r.width), Math.round(r.height)]; })"""
            )
            names = {k[0] for k in keys}
            assert {"strip_lines", "done_yesterday", "skip_strip", "sleep"} <= names, names
            small = [k for k in keys if k[1] < 44 or k[2] < 44]
            assert small == [], f"keys under 44 px: {small}"
            wide = c.page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            assert wide <= 0, f"the page scrolls sideways by {wide}px"
        finally:
            c.close()


def test_nothing_scrolls_sideways_at_1280_and_the_squares_do_not_move_when_the_strip_closes(browser):
    with service() as (url, _clock):
        c = Client(browser, url, wide=True)
        try:
            c.expand()
            assert c.page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 0
            with_strip = c.square_rects()
            assert with_strip, "no squares"
            c.tap('#strip button[data-action="skip_strip"]')
            c.until(lambda: not c.strip_shown(), 3)
            assert not c.strip_shown()
            assert c.square_rects() == with_strip, "the squares moved or changed size when the strip closed"
        finally:
            c.close()


def test_the_strip_adds_no_polling_and_one_note_shown_is_all_the_page_sends_by_itself(browser):
    with service() as (url, _clock):
        c = Client(browser, url)
        try:
            assert c.strip_shown()
            c.wait_for_strip_note()
            c.settle_load()  # every note the load sends (the strip's, the low-capacity banner's ...) is answered before the window opens

            def by_itself():  # the page's one light check of the store's stamp (GET /api/health) is the only thing it sends on its own
                return [r for r in c.requests if not r.url.endswith("/api/health")]

            settled = len(by_itself())
            watch_for(c.page, lambda: len(by_itself()) != settled, 2.5, 0.1)
            assert len(by_itself()) == settled, [(r.method, r.url) for r in by_itself()[settled:]]
            assert len(c.strip_notes()) == 1
            assert [r for r in c.requests if r.method == "POST" and "note_shown" not in r.url] == []
            assert [
                r
                for r in c.requests
                if r.method == "GET"
                and "/api/" in r.url
                and "/api/signin-code" not in r.url
                and not r.url.endswith("/api/health")
            ] == []  # GR30: the sign-in code is read once at load, which settle_load has already waited for
        finally:
            c.close()
