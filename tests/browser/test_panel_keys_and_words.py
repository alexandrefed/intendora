"""The panel's keys and words: every action the server lists is a key, Done sends its time slot, a refusal shows inside the panel,
and the status line, `Even just` and the notice say what EXPERIENCE.md says. BROWSER TEST MACHINE ONLY. Written by the tester;
the builder never edits tests/. Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_panel_keys_and_words.py

What the tests pin (derived from the step 7 review, findings 1, 2, 5, 7, 8 and the page-fix brief, items 4 and 5; the words are
EXPERIENCE.md's backticks: `Recorded. Moves [Milestone] forward. Undo`, `Even just: [its minimum]`,
`Morning skipped. Evening available. 0 of 1 today.`, `Undo`, `Do it anyway`):
  * The keys of a panel are the node's own `actions` from the day, in the server's order, as `button[data-action]`, minus the ones
    whose screens do not exist yet (`why`, `history`, `mark_delivered`: hidden) and the two that nodes 9d and 9a add
    (`confirm_achieved`, `acknowledge`). `done_yesterday` is absent, or it writes. `open_block` may be left out of a Goal's panel
    opened from inside its own 3x3.
  * `Undo` in the panel reverses the node's last change (`reverse_event` with the state's `undo_event_id`), also after the notice
    has gone and also for the earlier of two changes.
  * `Do it anyway` on a resting square records `kind: extra`; the target stays 0.
  * `Done, Morning` sends `time_slot: morning` from the panel and from a block tile; a Habit without slots sends none.
  * A refusal shows inside the open panel (`[data-panel-problem]`), `#problem` stays empty; a lost connection still shows in `#problem`.
  * The panel's status line `[data-status]` and `Even just` line `[data-even-just]` (see support_panel_and_notice_pages.py for the contract).
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_grid_pages import (
    at_view,
    browser_only,
    chromium,
    day_of,
    demo_grid,
    dialogs,
    open_page,
    wait_until,
)
from support_panel_and_notice_pages import (
    HIDDEN_KEYS,
    KEY_WORDS,
    LATER_KEYS,
    MAYBE_KEYS,
    MILESTONE,
    STEP_A,
    STEP_B,
    Writes,
    key,
    keys,
    notice_text,
    open_panel,
    open_panel_of,
    outside_write,
    press_key,
    serve_fix,
    state_of,
    wait_for_notice,
)

pytestmark = browser_only

REST_DAY = datetime(2026, 12, 8, 10, 0, tzinfo=ZoneInfo("Europe/Lisbon"))  # h-prep rests (target 0)
REFUSAL = "This Step is already done. Undo the last Done to change it."
OFFLINE = "Intendora is not answering. It runs on your computer: wake it, or run intendora there again. Showing your last saved view; changes wait until then."
OVER = '[data-view="overview"]'
PAGE_KEY = "colour_icon"
NODES = ["s-clean-out", "h-cook-supper", "h-prep", "q-knife", "m-cook-three", "g-meals", "g-pantry", "s-x7"]


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve_fix(tmp_path_factory.mktemp("fix7a")) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def square(node_id):
    return f'{OVER} [data-node="{node_id}"]'


def the_minimum(node_id):
    return next(n for n in demo_grid()["nodes"] if n["id"] == node_id)["minimum"]


def shown_actions(state):
    """What the panel must show for this state: the server's actions, less what is hidden or later, in the server's order."""
    shown = [a for a in state["actions"] if a not in HIDDEN_KEYS | LATER_KEYS | MAYBE_KEYS | {"open_block"}]
    if (
        state["type"] == "goal"
    ):  # the page's own key, not a server action: only on a Goal's panel, before Why and History
        at = next((i for i, a in enumerate(shown) if a in ("why", "history")), len(shown))
        shown.insert(at, PAGE_KEY)
    # The order the sheet gives its keys (day/sheets): Reached? first of the rows, then what is known about the square (what comes next, break this goal
    # down, details, colour and icon, why, history), then Move, Retire, Archive. A stable sort: the server's order holds inside the other group.
    about = ["add_successor", "break_down", "details", PAGE_KEY, "why", "history"]
    rank = {"confirm_achieved": 0, **{a: 2 + i / 10 for i, a in enumerate(about)}, "move": 3, "retire": 3, "archive": 3}
    return [a for _, a in sorted(enumerate(shown), key=lambda ia: (rank.get(ia[1], 1), ia[0]))]


def got_actions(page):
    return [
        a for a, _ in keys(page) if a and a not in MAYBE_KEYS | {"open_block"}
    ]  # a Step's four size keys name no action


# ------------------------------------------------------------------ every action the server lists is a key (finding 1, 5)


@pytest.mark.parametrize("node_id", NODES)
def test_the_panel_has_a_key_for_every_action_the_server_lists_and_for_nothing_else(browser, base_url, node_id):
    context, page = open_page(browser, base_url)
    try:
        state = next(n for n in day_of(page)["nodes"] if n["node_id"] == node_id)
        open_panel_of(page, square(node_id))
        assert got_actions(page) == shown_actions(state), (keys(page), state["actions"])
        # must-refuse: a key whose screen does not exist yet is not shown, whatever the server lists
        shown = {a for a, _ in keys(page)}
        assert not (shown & HIDDEN_KEYS), (node_id, shown & HIDDEN_KEYS)
        assert not (shown & LATER_KEYS), (node_id, shown & LATER_KEYS)
        # every key is a native enabled button with words, and the words are EXPERIENCE's where they are fixed
        sizes = [
            text for action, text in keys(page) if not action and text != "More"
        ]  # `More` is the card's one quiet key
        assert sizes in ([], ["5 min", "15 min", "30 min", "1 h"]), sizes
        for action, text in keys(page):
            if not action:
                continue
            assert action and text, (action, text)
            if action in KEY_WORDS:
                assert text == KEY_WORDS[action], (action, text)
        assert (
            page.eval_on_selector_all('[role="dialog"] button:not(.x)', "els => els.filter(e => e.disabled).length")
            == 0
        )
    finally:
        context.close()


def test_a_done_square_and_a_resting_square_offer_undo_and_do_it_anyway(browser, tmp_path):
    with serve_fix(tmp_path, clock=REST_DAY, days_unsaid=("h-prep",)) as url:
        context, page = open_page(browser, url)
        try:
            state = state_of(url, "h-prep")
            assert state["target"] == 0 and "do_it_anyway" in state["actions"], state["actions"]
            open_panel(page, square("h-prep"))
            assert [a for a, _ in keys(page) if a][:2] == ["plan_for_today", "do_it_anyway"], keys(page)
            assert key(page, "do_it_anyway").inner_text().strip() == "Do it anyway"
            assert (
                page.locator('[role="dialog"] button[data-action="undo"]').count() == 0
            )  # must-refuse: nothing to undo yet
        finally:
            context.close()


# ------------------------------------------------------------------ Undo from the panel (finding 1)


def test_undo_in_the_panel_reverses_a_done_after_the_notice_has_gone(browser, tmp_path):
    with serve_fix(tmp_path) as url:
        context, page = open_page(browser, url)
        try:
            writes = Writes(page)
            open_panel(page, square("s-clean-out"))
            assert (
                page.locator('[role="dialog"] button[data-action="undo"]').count() == 0
            )  # nothing to undo before a Done
            press_key(page, "done")
            wait_for_notice(page)
            assert wait_until(lambda: state_of(url, "s-clean-out")["done_today"] == 1)
            event_id = state_of(url, "s-clean-out")["undo_event_id"]
            assert event_id
            assert wait_until(lambda: notice_text(page) == "", seconds=14.0), "the notice never went"
            open_panel(page, square("s-clean-out"))
            assert [a for a, _ in keys(page)][0] == "undo", keys(page)
            assert key(page, "undo").inner_text().strip() == "Undo"
            press_key(page, "undo")
            assert wait_until(lambda: state_of(url, "s-clean-out")["done_today"] == 0, seconds=6.0), (
                "Undo changed nothing"
            )
            assert writes.of("reverse_event") and writes.of("reverse_event")[-1]["event_id"] == event_id
            assert wait_until(  # the server's answer is not the page's repaint: wait for the square to be painted again
                lambda: "0 of 1 today" in page.locator(square("s-clean-out")).first.get_attribute("aria-label"), 6.0
            )
            open_panel(page, square("s-clean-out"))  # the square is open again: Done is back, Undo is gone
            assert "done" in [a for a, _ in keys(page)] and "undo" not in [a for a, _ in keys(page)], keys(page)
        finally:
            context.close()


def test_undo_in_the_panel_reverses_the_earlier_of_two_changes_and_leaves_the_later_one(browser, tmp_path):
    with serve_fix(tmp_path) as url:
        context, page = open_page(browser, url)
        try:
            open_panel(page, square("s-clean-out"))
            press_key(page, "done")
            wait_for_notice(page)
            open_panel(page, square("s-x7"))
            press_key(page, "done")
            assert wait_until(lambda: state_of(url, "s-x7")["done_today"] == 1)
            wait_for_notice(page)  # the second change replaced the notice: the first has no notice now
            open_panel(page, square("s-clean-out"))
            press_key(page, "undo")
            assert wait_until(lambda: state_of(url, "s-clean-out")["done_today"] == 0, seconds=6.0)
            assert state_of(url, "s-x7")["done_today"] == 1, "Undo on the first square undid the second one"
        finally:
            context.close()


# ------------------------------------------------------------------ Do it anyway (finding 1)


def test_do_it_anyway_records_an_extra_and_leaves_the_resting_square_resting(browser, tmp_path):
    """An extra is undone from the notice (EXPERIENCE.md line 248, `Undo notice or H`), not from the node's own `undo` (architecture line 841: only the latest effective done): the notice offers Undo, it reverses that extra and the square
    is as it was, and the node's actions never gain `undo`."""
    with serve_fix(tmp_path, clock=REST_DAY, days_unsaid=("h-prep",)) as url:
        context, page = open_page(browser, url)
        try:
            writes = Writes(page)
            before = state_of(url, "h-prep")
            assert "undo" not in before["actions"]
            open_panel(page, square("h-prep"))
            with page.expect_response(
                lambda r: r.url.endswith("/api/ops/record_event") and r.request.method == "POST"
            ) as sent:
                press_key(page, "do_it_anyway")
            extra_event = sent.value.json()["events"][0]["id"]
            assert wait_until(lambda: len(writes.of("record_event")) == 1, seconds=6.0), writes.items
            body = writes.of("record_event")[0]
            assert body["kind"] == "extra" and body["node_id"] == "h-prep" and body.get("idempotency_key"), body
            wait_for_notice(page)  # the notice offers Undo
            after = state_of(url, "h-prep")
            assert after["target"] == 0 and after["level"] == before["level"], (
                before,
                after,
            )  # extra: target and level unchanged
            assert "undo" not in after["actions"], after[
                "actions"
            ]  # the node's own Undo is for a done, not for an extra
            page.locator('#notice [data-action="undo"]').click()
            assert wait_until(lambda: len(writes.of("reverse_event")) == 1, seconds=6.0), writes.items
            assert writes.of("reverse_event")[0]["event_id"] == extra_event, writes.of("reverse_event")
            quiet = lambda s: {k: v for k, v in s.items() if k not in ("seq", "undo_event_id")}  # noqa: E731
            assert wait_until(lambda: quiet(state_of(url, "h-prep")) == quiet(before), seconds=6.0), (
                quiet(before),
                quiet(state_of(url, "h-prep")),
            )  # the square is back to what it was
            assert "undo" not in state_of(url, "h-prep")["actions"]
        finally:
            context.close()


# ------------------------------------------------------------------ Done, Morning sends its slot (finding 2)


def test_done_morning_from_the_panel_marks_the_morning_slot_and_the_key_moves_on_to_evening(browser, tmp_path):
    with serve_fix(tmp_path) as url:
        context, page = open_page(browser, url)
        try:
            writes = Writes(page)
            label_before = page.locator(square("h-prep")).first.get_attribute("aria-label")
            open_panel(page, square("h-prep"))
            assert key(page, "done").inner_text().strip() == "Done, Morning"
            press_key(page, "done")
            assert wait_until(lambda: len(writes.of("record_event")) == 1, seconds=6.0)
            assert writes.of("record_event")[0].get("time_slot") == "morning", writes.items
            assert wait_until(
                lambda: [s["status"] for s in state_of(url, "h-prep")["time_slots"]] == ["done", "pending"], 6.0
            ), state_of(url, "h-prep")["time_slots"]
            assert state_of(url, "h-prep")["done_today"] == 1
            assert wait_until(  # the page repaints the square after the answer; the panel is built from what it shows
                lambda: page.locator(square("h-prep")).first.get_attribute("aria-label") != label_before, 6.0
            )
            open_panel(page, square("h-prep"))
            assert wait_until(lambda: key(page, "done").inner_text().strip() == "Done, Evening", 6.0)
        finally:
            context.close()


def test_done_on_a_habit_without_slots_sends_no_slot_and_the_block_tile_sends_its_slot(browser, tmp_path):
    with serve_fix(tmp_path) as url:
        context, page = open_page(browser, url)
        try:
            writes = Writes(page)
            open_panel(page, square("h-cook-supper"))  # must-allow beside: no slots, no time_slot
            press_key(page, "done")
            assert wait_until(lambda: len(writes.of("record_event")) == 1, seconds=6.0)
            assert "time_slot" not in writes.of("record_event")[0], writes.items
            wait_for_notice(page)
            page.locator(f'{OVER} [data-cell="1-3"]').focus()  # h-prep, in block 1: the key `+` opens the block
            page.keyboard.press("+")
            at_view(page, "block", block=1)
            tile = page.locator('[data-view="block"] [data-node="h-prep"] button.done')
            assert (
                tile.count() == 1 and tile.first.get_attribute("aria-label") == "Done, Morning"
            )  # a narrow tile's key reads "Done" on one line and keeps the slot in its name
            tile.first.tap()
            assert wait_until(lambda: len(writes.of("record_event")) == 2, seconds=6.0)
            assert writes.of("record_event")[1].get("time_slot") == "morning", writes.items
            assert wait_until(
                lambda: [s["status"] for s in state_of(url, "h-prep")["time_slots"]] == ["done", "pending"], 6.0
            )
        finally:
            context.close()


# ------------------------------------------------------------------ a refusal shows in the panel (finding 8)


def test_a_refusal_shows_inside_the_open_panel_and_not_at_the_top_of_the_page(browser, tmp_path):
    with serve_fix(tmp_path) as url:
        context, page = open_page(browser, url)
        try:
            open_panel(page, square("s-clean-out"))
            outside_write(
                url, "record_event", {"kind": "done", "node_id": "s-clean-out"}, "other-device-1"
            )  # the page does not hear
            press_key(page, "done")
            problem = page.locator('[role="dialog"] [data-panel-problem]')
            assert wait_until(lambda: problem.count() == 1 and REFUSAL in problem.inner_text(), seconds=6.0), (
                page.locator('[role="dialog"]').inner_text()
            )
            assert dialogs(page) == 1, "the panel closed on a refusal"
            box, dlg = problem.bounding_box(), page.locator('[role="dialog"]').bounding_box()
            assert box["y"] >= dlg["y"] - 0.5 and box["y"] + box["height"] <= dlg["y"] + dlg["height"] + 0.5, (box, dlg)
            assert box["y"] >= 0 and box["y"] + box["height"] <= 844, box  # on the screen, near the finger
            assert page.locator("#problem").inner_text().strip() == "", "the refusal also showed at the top of the page"
            assert "Recorded" not in notice_text(page)
        finally:
            context.close()


def test_a_lost_connection_still_shows_in_the_top_line_and_nothing_is_called_recorded(browser, tmp_path):
    with serve_fix(tmp_path) as url:
        context, page = open_page(browser, url)
        try:
            page.route("**/api/ops/**", lambda route: route.abort())
            open_panel(page, square("s-clean-out"))
            press_key(page, "done")
            assert wait_until(lambda: OFFLINE in page.locator("#problem").inner_text(), seconds=6.0)
            assert "Recorded" not in notice_text(page)
            assert state_of(url, "s-clean-out")["done_today"] == 0
        finally:
            context.close()


# ------------------------------------------------------------------ the status line (finding 7)


@pytest.mark.parametrize("node_id", NODES)
def test_every_panel_has_one_status_line_under_the_type(browser, base_url, node_id):
    context, page = open_page(browser, base_url)
    try:
        open_panel_of(page, square(node_id))
        status = page.locator('[role="dialog"] [data-status]')
        assert status.count() == 1, node_id
        text = " ".join(status.inner_text().split())
        assert text, node_id
        # beside the title and the type, above the keys
        dlg = page.locator('[role="dialog"]')
        title_box = dlg.locator("h3").first.bounding_box()
        first_key = page.locator('[role="dialog"] button:not(.x)').first.bounding_box()
        box = status.bounding_box()
        assert box["y"] >= title_box["y"] and box["y"] + box["height"] <= first_key["y"] + 1, (
            box,
            title_box,
            first_key,
        )
        if node_id in ("s-clean-out", "s-x7", "h-cook-supper", "q-knife"):
            assert "0 of 1 today" in text, text
    finally:
        context.close()


def test_a_habit_with_a_skipped_slot_says_which_slot_is_skipped_and_which_is_left(browser, tmp_path):
    with serve_fix(tmp_path) as url:
        outside_write(url, "record_event", {"kind": "skipped", "node_id": "h-prep", "time_slot": "morning"}, "skip-m")
        state = state_of(url, "h-prep")
        context, page = open_page(browser, url)
        try:
            open_panel(page, square("h-prep"))
            text = " ".join(page.locator('[role="dialog"] [data-status]').inner_text().split())
            assert text.startswith("Morning skipped. Evening available."), text
            assert text.endswith(f"{state['done_today']} of {state['target']} today."), (
                text,
                state["done_today"],
                state["target"],
            )
            # must-refuse: a Habit with no skipped slot does not talk of skipping
            page.keyboard.press("Escape")
            assert wait_until(lambda: dialogs(page) == 0)
            open_panel(page, square("h-cook-supper"))
            other = page.locator('[role="dialog"] [data-status]').inner_text()
            assert "skipped" not in other.lower() and "available" not in other.lower(), other
        finally:
            context.close()


def test_a_square_marked_through_the_persons_ai_says_through_that_ai(browser, tmp_path):
    with serve_fix(tmp_path, via_ai=("s-clean-out",)) as url:
        outside_write(url, "record_event", {"kind": "done", "node_id": "s-x7"}, "own-done")  # a Done made in the app
        assert state_of(url, "s-clean-out")["through_ai"] is True and state_of(url, "s-x7")["through_ai"] is False
        context, page = open_page(browser, url)
        try:
            open_panel(page, square("s-clean-out"))
            assert "through Claude Code" in " ".join(page.locator('[role="dialog"] [data-status]').inner_text().split())
            page.keyboard.press("Escape")
            assert wait_until(lambda: dialogs(page) == 0)
            open_panel(page, square("s-x7"))
            assert "through" not in page.locator('[role="dialog"] [data-status]').inner_text().lower()
        finally:
            context.close()


def test_the_suggested_square_shows_even_just_and_its_minimum_above_done_and_no_other_does(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        suggested = [n["node_id"] for n in day_of(page)["nodes"] if n["suggested_next"]]
        assert suggested == ["h-cook-supper"], suggested
        open_panel(page, square("h-cook-supper"))
        line = page.locator('[role="dialog"] [data-even-just]')
        assert line.count() == 1
        assert " ".join(line.inner_text().split()) == f"Even just: {the_minimum('h-cook-supper')} That counts."
        assert line.bounding_box()["y"] + line.bounding_box()["height"] <= key(page, "done").bounding_box()["y"] + 1
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0)
        for node_id in ("h-prep", "s-clean-out", "q-knife"):  # must-refuse: only the suggested square
            open_panel(page, square(node_id))
            assert page.locator('[role="dialog"] [data-even-just]').count() == 0, node_id
            assert "Even just" not in page.locator('[role="dialog"]').inner_text(), node_id
            page.keyboard.press("Escape")
            assert wait_until(lambda: dialogs(page) == 0)
    finally:
        context.close()


# ------------------------------------------------------------------ the notice names the Milestone (brief, item 4)


def test_the_first_done_of_the_day_under_a_milestone_says_which_milestone_it_moves_forward(browser, tmp_path):
    with serve_fix(tmp_path, milestone_steps=True) as url:
        context, page = open_page(browser, url)
        try:
            for n, (node_id, _title) in enumerate((STEP_A, STEP_B)):
                open_panel(page, square(node_id))
                press_key(page, "done")
                assert wait_until(lambda nid=node_id: state_of(url, nid)["done_today"] == 1, seconds=6.0)
                wait_for_notice(page)
                text = notice_text(page)
                assert text.startswith("Recorded.") and text.endswith("Undo"), text
                if n == 0:
                    assert f"Moves {MILESTONE[1]} forward." in text, text
                else:  # once a day: the second Done under the same Milestone does not name it again
                    assert "Moves" not in text, text
        finally:
            context.close()


def test_a_first_done_that_moves_no_milestone_reads_recorded_undo_with_no_milestone(browser, tmp_path):
    with serve_fix(tmp_path, milestone_steps=True) as url:
        context, page = open_page(browser, url)
        try:
            open_panel(page, square("s-clean-out"))  # under a Goal, not a Milestone
            press_key(page, "done")
            wait_for_notice(page)
            text = notice_text(page)
            assert text.startswith("Recorded.") and text.endswith("Undo") and "Moves" not in text, text
            assert page.locator('#notice [data-action="undo"]').count() == 1
        finally:
            context.close()
