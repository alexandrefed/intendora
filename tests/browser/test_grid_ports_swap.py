"""The old page's grid tests, ported to the shell at `/`. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_grid_ports_swap.py

Ported from the retired `test_undo_on_the_square_browser.py` (a done Step looks done after a reload and offers Undo), `test_below_the_grid_browser.py`
(a counted square shows the check exactly when today's target is reached, Quest included), `test_write_day_browser_2m.py` (a write that names another day re-reads the day; the same day is patched) and
`test_empty_store_browser_3f.py` (the empty store, in the new look). The squares are the shell's: `[data-mark="check"]` for a counted square that has
reached its target, `[data-mark="count"]` while it has not, the panel's `Undo` key; the empty store shows `Start with your main Goal`.
"""

import pytest
from support_grid_pages import browser_only, chromium, dialogs, open_panel, wait_until
from support_panel_and_notice_pages import key, keys, press_key
from support_polling import let_the_page_idle
from support_swap import SQUARES, marks, open_root, serve_moving

pytestmark = browser_only

STEP = "s-clean-out"
HABIT = "h-cook-supper"
SLOTS = "h-prep"
QUEST = "q-knife"
START = "Start with your main Goal"
BAD_NODE_URLS = ("/api/grid/None", "/api/grid/null", "/api/grid/undefined")


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def square(node_id):
    return f'[data-view="overview"] [data-node="{node_id}"]'


def settled(page):
    page.evaluate("Promise.all(document.getAnimations().map(a => a.finished))")


def done_on(page, node_id):
    open_panel(page, square(node_id))
    with page.expect_response(lambda r: "/api/ops/record_event" in r.url and r.request.method == "POST"):
        press_key(page, "done")
    assert wait_until(lambda: dialogs(page) == 0), "the panel stayed open after the Done"
    settled(page)


# ---------------------------------------------------------------- a done Step still looks done after a reload, with its Undo
def test_a_done_step_still_shows_the_check_after_a_reload_and_its_panel_offers_undo(browser, tmp_path):
    with serve_moving(tmp_path) as (url, store, _clock):
        context, page, _log = open_root(browser, url)
        try:
            assert (
                marks(page, STEP, "check") == 0 and marks(page, STEP, "count") == 1
            )  # must-allow: before the Done it counts
            done_on(page, STEP)
            assert marks(page, STEP, "check") == 1 and marks(page, STEP, "count") == 0
            page.reload(wait_until="load")
            page.wait_for_selector(SQUARES)
            settled(page)
            assert marks(page, STEP, "check") == 1, "the Step does not look done after a reload"
            open_panel(page, square(STEP))
            assert [a for a, _ in keys(page)][0] == "undo", keys(page)
            assert key(page, "undo").inner_text().strip() == "Undo"
            with page.expect_response(lambda r: "/api/ops/reverse_event" in r.url):
                press_key(page, "undo")
            assert wait_until(lambda: marks(page, STEP, "count") == 1, 6.0), "Undo did not bring the count mark back"
            assert marks(page, STEP, "check") == 0
        finally:
            context.close()


# ---------------------------------------------------------------- a counted square shows the check exactly when today's target is reached
def with_a_quest_of_two(grid):
    """The demo grid plus a Quest with a daily target of 2 and two Steps, in a free position of the centre goal."""
    import copy

    data = copy.deepcopy(grid)
    base = {"important": False, "urgent": False, "owner": "person"}
    data["nodes"] += [
        {
            "id": "q-two",
            "type": "Quest",
            "title": "Learn two sauces",
            "result": "Two sauces I can make unaided.",
            "daily_target": 2,
            **base,
        },
        {"id": "s-two-a", "type": "Step", "title": "Make the white sauce", **base},
        {"id": "s-two-b", "type": "Step", "title": "Make the tomato sauce", **base},
    ]
    data["links"] += [
        {
            "type": "SUPPORTS",
            "from": "q-two",
            "to": "g-kitchen",
            "reason": "Sauces make suppers easy.",
            "position": 7,
            "rank": 7,
        },
        {"type": "STEP_OF", "step": "s-two-a", "quest": "q-two", "pos": 1},
        {"type": "STEP_OF", "step": "s-two-b", "quest": "q-two", "pos": 2},
    ]
    return data


def test_a_quest_shows_the_check_only_when_todays_target_is_reached_like_a_step(browser, tmp_path):
    """DESIGN.md (the heights table) and UX-DR3: a Step, Quest or Habit at N of N or more today gets the end colour and the check. A Quest below
    its target today shows none (must-refuse); one that meets it shows it (must-allow); the Step half is the same rule."""
    from support_swap import demo_grid

    with serve_moving(tmp_path, grid=with_a_quest_of_two(demo_grid())) as (url, _store, _clock):
        context, page, _log = open_root(browser, url)
        try:
            assert (
                marks(page, "q-two", "count") > 0 and marks(page, "q-two", "check") == 0
            )  # a target of 2: nothing done yet
            done_on(page, STEP)
            assert marks(page, STEP, "check") > 0  # the Step half: target 1 reached
            done_on(page, QUEST)  # target 1, one done
            assert marks(page, QUEST, "check") > 0, "a Quest that met its target today shows no check"
            done_on(page, "q-two")  # target 2, one done
            assert marks(page, "q-two", "check") == 0, "a Quest below its target today shows the check"
            assert marks(page, "q-two", "count") > 0
            done_on(page, "q-two")  # target 2, two done
            assert marks(page, "q-two", "check") > 0, "a Quest that met a target of 2 shows no check"
        finally:
            context.close()


# ---------------------------------------------------------------- a write that names another day re-reads the day
def test_a_write_whose_answer_names_another_day_is_followed_by_one_read_of_the_day(browser, tmp_path):
    with serve_moving(tmp_path) as (url, _store, clock):
        context, page, log = open_root(browser, url)
        try:
            assert marks(page, SLOTS, "count") == 1  # Monday: two slots to do
            clock.advance(days=1)  # the phone wakes up on Tuesday and taps before anything re-read the day
            open_panel(page, square(HABIT))
            with page.expect_request(
                lambda r: r.method == "GET" and r.url.split("?")[0].endswith("/api/day"), timeout=8000
            ):
                press_key(
                    page, "done"
                )  # the re-read is waited for, not a time: it follows the write, or this times out
            assert wait_until(lambda: marks(page, HABIT, "check") == 1, 6.0), "the square does not show Tuesday's Done"
            assert wait_until(lambda: marks(page, SLOTS, "count") == 0, 6.0), (
                "the square still shows Monday's two slots"
            )
            reads = [e for e in log.after_the_last_post("/api/ops/record_event") if e == ("GET", "/api/day")]
            assert len(reads) == 1, reads
        finally:
            context.close()


def test_a_write_of_the_same_day_is_patched_without_a_new_read(browser, tmp_path):  # the twin
    with serve_moving(tmp_path) as (url, _store, _clock):
        context, page, log = open_root(browser, url)
        try:
            done_on(page, HABIT)
            assert marks(page, HABIT, "check") == 1
            let_the_page_idle(page)  # a re-read, if the page made one, would be logged by now
            assert ("GET", "/api/day") not in log.after_the_last_post("/api/ops/record_event"), log.after_the_last_post(
                "/api/ops/record_event"
            )
            assert marks(page, SLOTS, "count") == 1  # Monday's squares are untouched
        finally:
            context.close()


# ---------------------------------------------------------------- the empty store, in the new look
def test_an_empty_store_shows_the_setup_start_and_no_error_and_a_reload_shows_the_same(browser, tmp_path):
    with serve_moving(tmp_path, empty=True) as (url, _store, _clock):
        context, page, log = open_root(browser, url, wait=False)
        try:
            page.get_by_text(START).first.wait_for(state="visible")
            assert page.locator('[role="gridcell"][data-node]').count() == 0
            assert log.refused() == [], log.refused()
            asked = [u for _m, _p, u in log.requests]
            assert not [u for u in asked if any(u.split("?")[0].endswith(bad) for bad in BAD_NODE_URLS)], asked
            assert log.console_errors == [], log.console_errors
            page.reload(wait_until="load")
            page.get_by_text(START).first.wait_for(state="visible")
            assert page.locator('[role="gridcell"][data-node]').count() == 0
            assert log.console_errors == [], log.console_errors
        finally:
            context.close()


def test_once_the_demo_is_in_the_store_a_reload_shows_the_grid_and_not_the_setup_start(browser, tmp_path):  # the twin
    from support_swap import LOADED_AT, demo_grid

    from conftest import mod

    with serve_moving(tmp_path, empty=True) as (url, store, _clock):
        context, page, _log = open_root(browser, url, wait=False)
        try:
            page.get_by_text(START).first.wait_for(state="visible")
            mod("loader").load_grid(store, demo_grid(), now=LOADED_AT)  # the store is the one the service reads
            page.reload(wait_until="load")
            page.wait_for_selector(SQUARES)
            assert page.locator('[role="gridcell"][data-node]').count() > 0
            assert page.get_by_text(START).count() == 0 or not page.get_by_text(START).first.is_visible()
        finally:
            context.close()
