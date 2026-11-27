"""Slice 2f-fix, review findings 2 and 3: a failed tap keeps its key, and an open page follows the day, in a real browser.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless
INTENDORA_BROWSER=1, so the Mac never runs it (the Playwright import is inside the fixture, behind importorskip).

Run on the browser test machine:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser

The DOM contract is the one of test_done_undo.py (`data-node`, `.badge`, `button[data-action="done"]`, `#notice`, `#grid`)
plus the error line `#err`, which holds the words of a failed write.

What the tests expect of the page:
  * Retry: the key made for a tap on a square is kept until ANY answer arrives from the service (a success or a refusal), so a
    tap after a network failure sends the same `idempotency_key`; the store ends with exactly one `done` event. How many
    requests one tap sends (one, or two with the page's own retry) is the builder's: the test taps until the Done shows.
  * Day change: when the page becomes visible again it asks `/api/day`; if the day changed it repaints the squares with the new
    day's states, and `#grid` stays the same element (no reload).
Service: `create_app` over tests/fixtures/demo-grid.json under uvicorn in a thread on port 0 of 127.0.0.1, its own origin
allowed, a clock the test can move (a mutable object passed as `clock=`). The day starts Monday 2026-12-07 10:00 Europe/Lisbon.
`h-cook-supper` is a daily Habit with target 1: it has a target on every day, so it reads `0/1` on a fresh day.
"""

import json
import os
import re
import socket
import threading
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

TZ = ZoneInfo("Europe/Lisbon")
START = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
HABIT = '[data-node="h-cook-supper"]'
BADGE = HABIT + " .badge"
DONE = HABIT + ' button[data-action="done"]'
VISIBLE_AGAIN = """
() => {
  Object.defineProperty(document, 'visibilityState', {value: 'visible', configurable: true});
  Object.defineProperty(document, 'hidden', {value: false, configurable: true});
  document.dispatchEvent(new Event('visibilitychange'));
}
"""


class MovingClock:
    """The service clock: a callable the test can move."""

    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at

    def advance(self, **delta):
        self.at = self.at + timedelta(**delta)


@pytest.fixture
def service(tmp_path, demo):
    """(url, store, clock): the service on a free port of 127.0.0.1, in a thread; its own origin is the allowed one."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, demo, now=LOADED_AT)
    clock = MovingClock(START)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=clock)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "the service did not start"
    yield url, store, clock
    server.should_exit = True
    thread.join(timeout=10)
    store.close()


@pytest.fixture
def phone(service):
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        page = context.new_page()
        page.goto(service[0] + "/")
        page.expect = sync_api.expect
        yield page
        browser.close()


def open_the_meals_block(page):
    page.locator('[data-node="g-meals"]').tap()
    page.expect(page.locator(HABIT)).to_be_visible()


def done_events(store):
    return store.query(
        "MATCH (e:Event {kind: 'done', op: 'record_event'})-[:ON]->(n:Node {id: 'h-cook-supper'}) RETURN e.id AS id"
    )


def test_a_failed_tap_keeps_its_key_so_the_done_is_counted_once(phone, service):
    page, expect = phone, phone.expect
    store = service[1]
    bodies, failing = [], {"left": 2}  # the first two record_event requests never reach the service

    def handler(route):
        bodies.append(json.loads(route.request.post_data))
        if failing["left"] > 0:
            failing["left"] -= 1
            route.abort("failed")
        else:
            route.continue_()

    page.route(re.compile(r"/api/ops/record_event(\?.*)?$"), handler)
    open_the_meals_block(page)
    expect(page.locator(BADGE)).to_have_text("0/1")

    page.locator(DONE).tap()
    expect(page.locator("#err")).not_to_have_text("")  # must-refuse: the person is told it did not go through
    assert done_events(store) == []
    expect(page.locator(BADGE)).to_have_text("0/1")

    for _ in range(4):  # taps until the Done shows (one request per tap, or two with the page's own retry)
        if page.locator(BADGE).inner_text() == "1/1":
            break
        page.locator(DONE).tap()
        page.wait_for_timeout(400)
    expect(page.locator(BADGE)).to_have_text("1/1")  # must-allow: a later tap goes through

    assert len(bodies) >= 3, bodies
    keys = {b["idempotency_key"] for b in bodies}
    assert len(keys) == 1, f"a new key was made for the same square after a failure: {keys}"
    assert len(done_events(store)) == 1, "the Done was counted more than once"


def test_a_page_that_becomes_visible_after_the_day_start_shows_the_new_day(phone, service):
    page, expect = phone, phone.expect
    _, store, clock = service
    open_the_meals_block(page)
    page.locator(DONE).tap()
    expect(page.locator(BADGE)).to_have_text("1/1")
    page.evaluate("document.getElementById('grid').__marker = 'the-same-element'")

    page.evaluate(VISIBLE_AGAIN)  # must-allow: the same day, seen again, keeps what the day holds
    page.wait_for_timeout(600)
    expect(page.locator(BADGE)).to_have_text("1/1")

    clock.advance(days=1)  # Tuesday 10:00: past the 04:00 day start
    page.evaluate(VISIBLE_AGAIN)
    expect(page.locator(BADGE)).to_have_text("0/1")  # the new day's count, without a reload
    assert page.evaluate("document.getElementById('grid').__marker") == "the-same-element", "#grid was replaced"
    assert len(done_events(store)) == 1  # Monday's Done is still Monday's
    page.locator(DONE).tap()  # a tap on the new day counts for the new day, not on top of yesterday's
    expect(page.locator(BADGE)).to_have_text("1/1")
    assert len(done_events(store)) == 2
