"""Slice 2e: Done and Undo on the plain page, in a real browser. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1, so the Mac
never runs it and never needs Playwright (the import is inside the fixture, behind importorskip).

Run on the box:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser
Optional:        INTENDORA_SCREENSHOT_DIR=<dir>   where the one screenshot goes (default: the test's tmp path)

DOM contract the builder implements (the test relies on exactly these names):
  * Each square element carries `data-node="<node id>"` and holds an element with class `badge` (its text is `d/t`, e.g.
    `0/1`), plus a `button[data-action="done"]` when that node's `actions` include `done`. A square that opens a block is
    still a square with `data-node`, and the centre of a block is one too.
  * A polite live region `#notice` with `role="status"` shows exactly `Recorded. Undo` after a successful Done, where
    `Undo` is a `button[data-action="undo"]`, for 10 seconds.
  * `#grid` is created once and is never replaced on a write (AD-10); a write repaints only the `[data-node]` elements
    of the patched nodes and the notice. Moving to another block may rebuild `#grid`'s children.

The service: `create_app` over a store loaded from tests/fixtures/demo-grid.json, under uvicorn in a thread on port 0 of
127.0.0.1, the page's own origin allowed, a fixed clock.
The day chosen: Monday 2026-12-07, 10:00 Europe/Lisbon (the grid's zone). `h-cook-supper` is a daily Habit with target 1,
so it has a target on every day; it sits at position 2 of `g-meals` ("Cooking suppers", position 1 of the centre), so the
block to open is the one `g-meals` opens. NOTE for the lead: `GET /api/day` takes no clock from the app today (it reads the
real day), so the page's first read is the real day and the writes are stamped 2026-12-07. The test is sound because the
Habit is daily (0/1 on any day); it would not be for a weekday-only Habit.
"""

import os
import re
import socket
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: browser test machine only (INTENDORA_BROWSER=1)"
    ),
]

TZ = ZoneInfo("Europe/Lisbon")
CLOCK = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
HABIT = '[data-node="h-cook-supper"]'
BADGE = HABIT + " .badge"
DONE = HABIT + ' button[data-action="done"]'
UNDO = '#notice button[data-action="undo"]'
OBSERVE = """
() => {
  const inside = n => {
    const e = n.nodeType === 1 ? n : n.parentElement;
    return !!(e && e.closest('[data-node="h-cook-supper"], #notice'));
  };
  window.__mutations = [];
  window.__observer = new MutationObserver(records => {
    for (const r of records) {
      window.__mutations.push({type: r.type, inside: inside(r.target),
                               target: (r.target.id || r.target.nodeName) + '.' + (r.target.className || '')});
    }
  });
  window.__observer.observe(document.body, {subtree: true, childList: true, attributes: true, characterData: true});
}
"""


@pytest.fixture
def base_url(tmp_path, demo):
    """The service on a free port of 127.0.0.1, in a thread; its own origin is the one allowed origin."""
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))  # port 0: the system picks, so the origin is known before the app is built
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, demo, now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "the service did not start"
    yield url
    server.should_exit = True
    thread.join(timeout=10)
    store.close()


@pytest.fixture
def phone(base_url):
    """A 390 px wide page with touch, loaded at the top block."""
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        page = context.new_page()
        page.goto(base_url + "/")
        page.expect = sync_api.expect  # one place for the assertion helper
        yield page
        browser.close()


def open_the_meals_block(page):
    page.locator('[data-node="g-meals"]').tap()
    page.expect(page.locator(HABIT)).to_be_visible()


def test_done_then_undo_change_only_the_tapped_square_and_the_notice(phone, tmp_path):
    page, expect = phone, phone.expect
    open_the_meals_block(page)
    expect(page.locator(BADGE)).to_have_text("0/1")
    expect(page.locator(DONE)).to_be_visible()  # must-allow: the Done button is there before the tap
    page.evaluate("document.getElementById('grid').__marker = 'the-same-element'")
    page.evaluate(OBSERVE)

    page.locator(DONE).tap()
    expect(page.locator(BADGE)).to_have_text("1/1")
    notice = page.locator("#notice")
    expect(notice).to_have_text("Recorded. Undo")
    assert notice.get_attribute("role") == "status"
    expect(notice.locator('button[data-action="undo"]')).to_be_visible()
    shots = os.environ.get("INTENDORA_SCREENSHOT_DIR") or str(tmp_path)
    os.makedirs(shots, exist_ok=True)
    page.screenshot(path=os.path.join(shots, "intendora-2e-done-390.png"))

    page.locator(UNDO).tap()
    expect(page.locator(BADGE)).to_have_text("0/1")

    mutations = page.evaluate("window.__mutations")
    page.evaluate("window.__observer.disconnect()")
    assert mutations, "the observer saw nothing, so it proves nothing (the badge and the notice did change)"
    outside = [m for m in mutations if not m["inside"]]
    assert not outside, f"a write changed something outside the tapped square and #notice: {outside[:5]}"
    assert page.evaluate("document.getElementById('grid').__marker") == "the-same-element", "#grid was replaced"


def test_moving_to_another_block_may_rebuild_the_grids_children(phone):  # must-allow: the rule is for writes only
    page, expect = phone, phone.expect
    open_the_meals_block(page)
    page.evaluate("window.__before = document.querySelector('" + HABIT + "')")
    page.locator("#crumbs button").first.tap()  # back to the top block
    expect(page.locator('[data-node="g-meals"]')).to_be_visible()
    expect(page.locator(HABIT)).to_have_count(0)  # the children of #grid really were rebuilt
    assert page.evaluate("document.body.contains(window.__before)") is False
    assert re.search(r"\S", page.locator("#grid").inner_text())
