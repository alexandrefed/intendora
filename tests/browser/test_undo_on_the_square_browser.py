"""Slice 2k: a done Step looks done and offers Undo, also after a reload, in a real browser. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1, so the Mac
never runs it (the Playwright import is inside the fixture, behind importorskip).

Run on the box:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_undo_on_the_square_browser.py

DOM contract the builder implements (on top of the one of test_done_undo.py; the tests rely on exactly these names):
  * A square (`[data-node="<id>"]`) whose node state has `undo` in `actions` holds `button[data-action="undo"]`: text `Undo`,
    `aria-label` = `Undo: <title>`. A tap on it posts `reverse_event` with that state's `undo_event_id`. A square whose state
    lacks `done` has no `button[data-action="done"]`; one whose state lacks `undo` has no undo button.
  * A square of a Step or Habit with `done_today >= target` and `target > 0` carries the class `is-done` on its `[data-node]`
    element, and loses it when undone.
  * `#notice` keeps its behaviour: exactly `Recorded. Undo` after a Done, its Undo works, gone 10 seconds after the Done.
    Both Undo buttons (square and notice) undo the same event; after either is used both are gone and the badge is back.
  * AD-10: a Done or an Undo changes only the tapped node's `[data-node]` elements and `#notice`; `#grid` is never replaced.
  * At 390 px wide with touch, the square's Done and Undo buttons are at least 44 by 44 CSS px.

The service: `create_app` over a store loaded from tests/fixtures/demo-grid.json, under uvicorn in a thread on port 0 of
127.0.0.1, its own origin allowed. THE REAL CLOCK is used (no `clock=`): `GET /api/day` reads the real day, so writes must be
stamped the same day or a done would not show as done today after a reload (see the note in test_done_undo.py). The tests are
sound on any day because the nodes used have a target every day: the Step `s-clean-out` ("Clear out the shelf of expired
jars", position 1 of the block `g-pantry`, target 1 until it is done) and the daily Habit `h-cook-supper` (block `g-meals`).
"""

import json
import os
import re
import socket
import threading
import time

import pytest
from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: browser test machine only (INTENDORA_BROWSER=1)"
    ),
]

from datetime import datetime  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402

LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=ZoneInfo("Europe/Lisbon"))
STEP_ID, STEP_TITLE = "s-clean-out", "Clear out the shelf of expired jars"
HABIT_ID, HABIT_TITLE = "h-cook-supper", "Cook supper"
STEP = f'[data-node="{STEP_ID}"]'
HABIT = f'[data-node="{HABIT_ID}"]'
IS_DONE = re.compile(r"(^|\s)is-done(\s|$)")
NOTICE_UNDO = '#notice button[data-action="undo"]'


def sel(square, action):
    return f'{square} button[data-action="{action}"]'


def observe_script(node_id):
    return (
        """
() => {
  const inside = n => {
    const e = n.nodeType === 1 ? n : n.parentElement;
    return !!(e && e.closest('[data-node="%s"], #notice'));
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
        % node_id
    )


@pytest.fixture
def base_url(tmp_path, demo):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, demo, now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url])  # the real clock, see the docstring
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
        page.expect = sync_api.expect
        page.posts = []  # every POST the page sends: (path, parsed body)
        page.on(
            "request",
            lambda r: page.posts.append((r.url.split("/api", 1)[-1], json.loads(r.post_data or "{}")))
            if r.method == "POST"
            else None,
        )
        yield page
        browser.close()


def open_block(page, block_id, square):
    page.locator(f'[data-node="{block_id}"]').tap()
    page.expect(page.locator(square)).to_be_visible()


def open_pantry(page):
    open_block(page, "g-pantry", STEP)


def open_meals(page):
    open_block(page, "g-meals", HABIT)


def tap_done(page, square):
    with page.expect_response(lambda r: r.url.split("?")[0].endswith("/api/ops/record_event")) as info:
        page.locator(sel(square, "done")).tap()
    return info.value.json()


def reverse_posts(page):
    return [b for path, b in page.posts if path.split("?")[0] == "/ops/reverse_event" or path.split("?")[0].endswith("/ops/reverse_event")]


def day_state(page, node_id):
    return page.evaluate(
        "async id => (await (await fetch('/api/day')).json()).nodes.find(n => n.node_id === id)", node_id
    )


def box(page, selector):
    b = page.locator(selector).bounding_box()
    assert b is not None, f"{selector} has no box"
    return b


# ---------------------------------------------------------------- a Step looks done and offers Undo
def test_a_step_before_its_done_offers_done_and_no_undo_and_is_not_marked_done(phone):  # the must-allow twin
    page, expect = phone, phone.expect
    open_pantry(page)
    expect(page.locator(STEP + " .badge")).to_have_text("0/1")
    expect(page.locator(sel(STEP, "done"))).to_be_visible()
    expect(page.locator(sel(STEP, "undo"))).to_have_count(0)
    expect(page.locator(STEP)).not_to_have_class(IS_DONE)
    expect(page.locator('#grid button[data-action="undo"]')).to_have_count(0)  # nowhere on the grid


def test_after_done_the_step_has_no_done_button_but_an_undo_button_and_looks_done(phone):
    page, expect = phone, phone.expect
    open_pantry(page)
    tap_done(page, STEP)
    expect(page.locator(STEP + " .badge")).to_have_text("1/1")
    expect(page.locator(sel(STEP, "done"))).to_have_count(0)
    undo = page.locator(sel(STEP, "undo"))
    expect(undo).to_have_count(1)
    expect(undo).to_have_text("Undo")
    assert undo.get_attribute("aria-label") == f"Undo: {STEP_TITLE}"
    expect(page.locator(STEP)).to_have_class(IS_DONE)


def test_after_a_reload_the_done_step_still_looks_done_and_its_undo_brings_everything_back(phone):  # the walk's item 2
    page, expect = phone, phone.expect
    open_pantry(page)
    answer = tap_done(page, STEP)
    event_id = answer["undo"]["event_id"]
    page.reload()
    open_pantry(page)
    expect(page.locator(STEP + " .badge")).to_have_text("1/1")
    expect(page.locator(sel(STEP, "done"))).to_have_count(0)
    expect(page.locator(sel(STEP, "undo"))).to_have_count(1)
    expect(page.locator(STEP)).to_have_class(IS_DONE)
    expect(page.locator("#notice")).to_have_text("")  # the notice is gone with the reload: the square is all there is
    page.posts.clear()
    page.locator(sel(STEP, "undo")).tap()
    expect(page.locator(STEP + " .badge")).to_have_text("0/1")
    expect(page.locator(sel(STEP, "done"))).to_be_visible()
    expect(page.locator(sel(STEP, "undo"))).to_have_count(0)
    expect(page.locator(STEP)).not_to_have_class(IS_DONE)
    sent = reverse_posts(page)
    assert [b.get("event_id") for b in sent] == [event_id], sent  # it reversed the event the Done had written


def test_the_undo_of_the_square_posts_the_undo_event_id_of_its_state(phone):
    page = phone
    open_pantry(page)
    tap_done(page, STEP)
    state = day_state(page, STEP_ID)
    assert state["undo_event_id"] and "undo" in state["actions"] and "done" not in state["actions"]
    page.posts.clear()
    page.locator(sel(STEP, "undo")).tap()
    page.expect(page.locator(STEP + " .badge")).to_have_text("0/1")
    assert [b.get("event_id") for b in reverse_posts(page)] == [state["undo_event_id"]]


# ---------------------------------------------------------------- a Habit keeps Done and gains Undo
def test_a_habit_after_done_keeps_done_and_gains_undo_and_is_marked_done(phone):
    page, expect = phone, phone.expect
    open_meals(page)
    expect(page.locator(sel(HABIT, "undo"))).to_have_count(0)  # twin: nothing to undo before
    expect(page.locator(HABIT)).not_to_have_class(IS_DONE)
    tap_done(page, HABIT)
    expect(page.locator(HABIT + " .badge")).to_have_text("1/1")
    expect(page.locator(sel(HABIT, "done"))).to_have_count(1)
    expect(page.locator(sel(HABIT, "undo"))).to_have_count(1)
    expect(page.locator(HABIT)).to_have_class(IS_DONE)
    page.locator(sel(HABIT, "undo")).tap()
    expect(page.locator(HABIT + " .badge")).to_have_text("0/1")
    expect(page.locator(sel(HABIT, "undo"))).to_have_count(0)
    expect(page.locator(sel(HABIT, "done"))).to_have_count(1)
    expect(page.locator(HABIT)).not_to_have_class(IS_DONE)


# ---------------------------------------------------------------- the notice
def test_the_notice_says_recorded_undo_and_is_gone_ten_seconds_after_the_done(phone):
    page, expect = phone, phone.expect
    open_pantry(page)
    started = time.monotonic()
    tap_done(page, STEP)
    expect(page.locator("#notice")).to_have_text("Recorded. Undo")
    while time.monotonic() - started < 8:
        time.sleep(0.2)
    expect(page.locator("#notice")).to_have_text("Recorded. Undo")  # present at about 8 seconds
    expect(page.locator(NOTICE_UNDO)).to_have_count(1)
    while time.monotonic() - started < 12:
        time.sleep(0.2)
    expect(page.locator("#notice")).to_have_text("")  # absent by 12 seconds
    expect(page.locator(NOTICE_UNDO)).to_have_count(0)
    expect(page.locator(sel(STEP, "undo"))).to_have_count(1)  # the square's Undo does not expire with the notice


def test_the_notice_undo_and_the_square_undo_undo_the_same_event_and_both_go_away(phone):
    page, expect = phone, phone.expect
    open_pantry(page)
    event_id = tap_done(page, STEP)["undo"]["event_id"]
    expect(page.locator(NOTICE_UNDO)).to_have_count(1)
    expect(page.locator(sel(STEP, "undo"))).to_have_count(1)
    page.posts.clear()
    page.locator(NOTICE_UNDO).tap()  # the notice's one
    expect(page.locator(STEP + " .badge")).to_have_text("0/1")
    expect(page.locator(NOTICE_UNDO)).to_have_count(0)
    expect(page.locator(sel(STEP, "undo"))).to_have_count(0)
    assert [b.get("event_id") for b in reverse_posts(page)] == [event_id]
    # and again with the square's one: the notice goes too
    event_id = tap_done(page, STEP)["undo"]["event_id"]
    page.posts.clear()
    page.locator(sel(STEP, "undo")).tap()
    expect(page.locator(STEP + " .badge")).to_have_text("0/1")
    expect(page.locator(NOTICE_UNDO)).to_have_count(0)
    expect(page.locator(sel(STEP, "undo"))).to_have_count(0)
    assert [b.get("event_id") for b in reverse_posts(page)] == [event_id]


# ---------------------------------------------------------------- AD-10
def test_an_undo_tapped_in_the_square_changes_only_that_square_and_the_notice(phone):
    page, expect = phone, phone.expect
    open_pantry(page)
    tap_done(page, STEP)
    page.evaluate("document.getElementById('grid').__marker = 'the-same-element'")
    page.evaluate(observe_script(STEP_ID))
    page.locator(sel(STEP, "undo")).tap()
    expect(page.locator(STEP + " .badge")).to_have_text("0/1")
    mutations = page.evaluate("window.__mutations")
    page.evaluate("window.__observer.disconnect()")
    assert mutations, "the observer saw nothing, so it proves nothing (the badge and the buttons did change)"
    assert [m for m in mutations if m["inside"]], "nothing changed inside the square, so the Undo did nothing visible"
    outside = [m for m in mutations if not m["inside"]]
    assert not outside, f"an Undo changed something outside the tapped square and #notice: {outside[:5]}"
    assert page.evaluate("document.getElementById('grid').__marker") == "the-same-element", "#grid was replaced"


def test_a_done_on_a_step_changes_only_that_square_and_the_notice(phone):  # the same rule for the Done that now swaps buttons
    page, expect = phone, phone.expect
    open_pantry(page)
    page.evaluate("document.getElementById('grid').__marker = 'the-same-element'")
    page.evaluate(observe_script(STEP_ID))
    page.locator(sel(STEP, "done")).tap()
    expect(page.locator(sel(STEP, "undo"))).to_have_count(1)
    mutations = page.evaluate("window.__mutations")
    page.evaluate("window.__observer.disconnect()")
    assert [m for m in mutations if m["inside"]]
    assert not [m for m in mutations if not m["inside"]]
    assert page.evaluate("document.getElementById('grid').__marker") == "the-same-element"


# ---------------------------------------------------------------- touch size (G)
def test_done_and_undo_buttons_in_a_square_are_at_least_44_by_44(phone):
    page = phone
    open_meals(page)
    before = box(page, sel(HABIT, "done"))  # must-allow twin: the Done button, before anything is done
    assert before["width"] >= 44 and before["height"] >= 44, before
    tap_done(page, HABIT)  # a Habit shows both buttons after a Done
    done, undo = box(page, sel(HABIT, "done")), box(page, sel(HABIT, "undo"))
    for name, b in (("done", done), ("undo", undo)):
        assert b["width"] >= 44 and b["height"] >= 44, (name, b)
    page.locator(sel(HABIT, "undo")).tap()
    page.expect(page.locator(HABIT + " .badge")).to_have_text("0/1")


def test_the_undo_button_of_a_done_step_is_at_least_44_by_44(phone):
    page = phone
    open_pantry(page)
    tap_done(page, STEP)
    b = box(page, sel(STEP, "undo"))
    assert b["width"] >= 44 and b["height"] >= 44, b
