"""The selected square, the single square's facts, a press on a Goal, the keys and menu rows that wait for their screens, and the
`Demo data` mark. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_selected_square_and_menu_rows.py

What the tests pin (step 7 review findings 5, 6, 10, 11; page-fix brief item 5; decision 0013 "Worked out on 28 Nov"):
  * The square whose panel is open carries `aria-selected="true"` and a 2 px outline (not the 3 px focus ring); no other square
    does; closing the panel clears it; a repaint of the square after a write (the notice's Undo) keeps it while the panel is open.
  * The single square `[data-view="square"]` shows `owner`, `important`, `urgent`, `count`, `pace`, `delivered`, `evidence` as
    `[data-field]` elements, by type: owner, importance and urgency for every type; count for a Step, a Habit and a Quest; pace and
    delivered for a Quest only; evidence only where there is some (none in this grid).
  * A press on a Goal on the overview travels to its block and opens no panel and writes nothing. The Goal's panel opens from a
    small key `[data-action="goal_panel"]` (44 px) beside the arrows inside its block. Pressing the block's own Goal goes back to the
    overview and opens nothing. A Milestone or a Step still opens its panel from the overview.
  * `Why`, `History` and `Mark delivered` are not in any panel; the menu has its `Waiting for your harvest` and its `Settings` row (9a and 12a2 have their screens)
    (but the menu still opens, with `Setup questions`).
  * A service that runs the demo says `Demo data` on the grid page; one that does not, does not.
"""

import re

import pytest
from support_grid_pages import (
    at_view,
    browser_only,
    cells_of,
    chromium,
    close_panel,
    dialogs,
    open_page,
    panel_buttons,
    serve,
    wait_until,
)
from support_panel_and_notice_pages import (
    GOAL_KEY,
    Writes,
    keys,
    open_goal_panel,
    open_panel,
    open_panel_of,
    outside_write,
    press_key,
    serve_fix,
    state_of,
    wait_for_notice,
)
from support_polling import let_the_page_idle, poll_until

pytestmark = browser_only

OVER = '[data-view="overview"]'
OUTLINE = """(e) => { const s = getComputedStyle(e); return [s.outlineStyle, parseFloat(s.outlineWidth) || 0, s.outlineColor]; }"""


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve_fix(tmp_path_factory.mktemp("fix7s"), settled=True) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def square(node_id):
    return f'{OVER} [data-node="{node_id}"]'


def selected(page):
    return page.eval_on_selector_all('[role="gridcell"][aria-selected="true"]', "els => els.map(e => e.dataset.cell)")


def outline_of(page, cell):
    return page.eval_on_selector(f'{OVER} [data-cell="{cell}"]', OUTLINE)


def cell_of(page, node_id):
    return page.locator(square(node_id)).first.get_attribute("data-cell")


# ------------------------------------------------------------------ the selected square's outline (finding 6)


def test_the_square_whose_panel_is_open_is_selected_with_a_2_px_outline_and_no_other_square_is(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        cell = cell_of(page, "s-clean-out")
        assert selected(page) == []
        open_panel(page, square("s-clean-out"))
        assert selected(page) == [cell], selected(page)
        style, width, _colour = outline_of(page, cell)
        assert style not in ("none", "hidden") and abs(width - 2) < 0.2, (
            f"the selected square's outline is {style} {width}px"
        )
        other = outline_of(page, cell_of(page, "s-x7"))  # must-refuse: a square that is not selected has no outline
        assert other[0] == "none" or other[1] == 0, other
        close_panel(page)
        assert selected(page) == [], "the square stayed selected after its panel closed"
        assert outline_of(page, cell)[0] == "none" or outline_of(page, cell)[1] == 0
    finally:
        context.close()


def test_the_selection_follows_the_panel_from_one_square_to_the_next(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        open_panel(page, square("s-clean-out"))
        assert selected(page) == [cell_of(page, "s-clean-out")]
        open_panel(page, square("h-prep"))
        assert selected(page) == [cell_of(page, "h-prep")], selected(page)
        close_panel(page)
    finally:
        context.close()


def test_on_the_first_opening_a_square_behind_the_sheet_is_reached_by_closing_the_panel_first(browser, tmp_path):
    """The first opening of the day shows the morning strip and the low-capacity offer above the grid, which puts the next square under the sheet's resting
    place on a phone. The page behind a sheet is locked (test_panel_sheet.py), so the person closes the panel (a tap outside it, or Esc) and taps the square:
    the panel and the selection move to it. The tap on the covered square itself is the sheet's, not the square's."""
    with serve_fix(tmp_path) as url:  # not settled: the first opening, strip and offer shown
        context, page = open_page(browser, url)
        try:
            assert page.locator("#strip").count() == 1, "the first opening should show the morning strip"
            open_panel(page, square("s-clean-out"))
            assert selected(page) == [cell_of(page, "s-clean-out")]
            target = square("h-prep")
            hit = page.evaluate(  # must-refuse: the square really is behind the sheet, or this test proves nothing
                """(sel) => { const r = document.querySelector(sel).getBoundingClientRect();
                const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
                return !!e && !!e.closest('[role="dialog"]'); }""",
                target,
            )
            assert hit, "the square must start behind the sheet"
            close_panel(page)
            assert selected(page) == []
            open_panel(page, target)  # must-allow: once the panel is closed the square takes the tap
            assert selected(page) == [cell_of(page, "h-prep")], selected(page)
            close_panel(page)
        finally:
            context.close()


def test_the_outline_survives_a_repaint_of_the_square_after_a_write(browser, tmp_path):
    with serve_fix(tmp_path) as url:
        context, page = open_page(browser, url)
        try:
            cell = cell_of(page, "s-clean-out")
            open_panel(page, square("s-clean-out"))
            press_key(page, "done")
            wait_for_notice(page)
            assert dialogs(page) == 1, "the card stays open after a Done"
            page.keyboard.press("Escape")
            assert wait_until(lambda: dialogs(page) == 0)
            open_panel(page, square("s-clean-out"))  # the panel of the square that was just repainted
            assert selected(page) == [cell]
            page.locator('#notice [data-action="undo"]').tap()  # a write that repaints this very square
            assert wait_until(lambda: state_of(url, "s-clean-out")["done_today"] == 0, seconds=6.0)
            assert wait_until(
                lambda: "0 of 1 today" in page.locator(square("s-clean-out")).first.get_attribute("aria-label")
            )

            # The repaint and the panel settle after the write's answer, so the answer is read until it is consistent, never once: the panel still open means its square is
            # still the selected one with its 2 px outline; the panel closed means nothing is selected.
            def consistent():
                if dialogs(page) == 1:
                    if selected(page) != [cell]:
                        return False
                    style, width, _ = outline_of(page, cell)
                    return style not in ("none", "hidden") and abs(width - 2) < 0.2
                return selected(page) == []

            assert wait_until(consistent, seconds=6.0), (
                dialogs(page),
                selected(page),
                outline_of(page, cell),
                "a repaint cleared the selected square's mark",
            )
        finally:
            context.close()


# ------------------------------------------------------------------ the single square's facts (finding 10)


def details_of(page, selector):
    open_panel_of(page, selector)
    press_key(page, "details")
    at_view(page, "square")
    return page.locator('[data-view="square"]')


def field(view, name):
    return view.locator(f'[data-field="{name}"]')


def text_of(loc):
    return " ".join(loc.first.inner_text().split())


def fields_present(view):
    return view.locator("[data-field]").evaluate_all("els => els.map(e => e.dataset.field)")


def says(view, name, word, true):
    """An importance or urgency fact: said when it is true; when it is false it is absent or says `not`."""
    loc = field(view, name)
    if true:
        assert loc.count() == 1, (name, fields_present(view))
        t = text_of(loc)
        assert re.search(rf"\b{word}\b", t, re.I) and not re.search(r"\bnot\b", t, re.I), t
    elif loc.count():
        assert re.search(r"\b(not|no)\b", text_of(loc), re.I), text_of(loc)


# node, owner words, important, urgent, has count, has pace, has delivered
FACTS = [
    ("s-clean-out", "", False, True, True, False, False),
    ("q-knife", "", True, False, True, True, True),
    ("h-cook-supper", "", True, False, True, False, False),
    ("g-health", "helper", True, False, False, False, False),
    ("m-cook-three", "helper", True, True, False, False, False),
]


@pytest.mark.parametrize("node_id,owner,important,urgent,count,pace,delivered", FACTS)
def test_the_single_square_shows_the_facts_of_its_type(
    browser, base_url, node_id, owner, important, urgent, count, pace, delivered
):
    context, page = open_page(browser, base_url)
    try:
        view = details_of(page, square(node_id))
        got = set(fields_present(view))
        assert field(view, "owner").count() == 1, got
        assert owner in text_of(field(view, "owner")).lower() or not owner
        assert text_of(field(view, "owner")), "an empty owner"
        says(view, "important", "important", important)
        says(view, "urgent", "urgent", urgent)
        assert (field(view, "count").count() == 1) is count, (node_id, got)
        assert (field(view, "pace").count() == 1) is pace, (node_id, got)
        assert (field(view, "delivered").count() == 1) is delivered, (node_id, got)
        assert field(view, "evidence").count() == 0, "evidence shown where there is none"
        if count:
            assert "0 of 1" in text_of(field(view, "count")), text_of(field(view, "count"))
    finally:
        context.close()


def test_the_count_follows_a_done_and_delivered_follows_mark_delivered(browser, tmp_path):
    with serve_fix(tmp_path) as url:
        outside_write(url, "record_event", {"kind": "done", "node_id": "h-cook-supper"}, "habit-done")
        outside_write(url, "mark_delivered", {"node_id": "q-knife"}, "quest-delivered")
        context, page = open_page(browser, url)
        try:
            habit = details_of(page, square("h-cook-supper"))
            assert "1 of 1" in text_of(field(habit, "count")), text_of(field(habit, "count"))
            page.get_by_role("button", name="Back").click()
            at_view(page, "overview")
            quest = details_of(page, square("q-knife"))
            assert re.search(r"deliver", text_of(field(quest, "delivered")), re.I), text_of(field(quest, "delivered"))
            assert not re.search(r"\bnot\b", text_of(field(quest, "delivered")), re.I), text_of(
                field(quest, "delivered")
            )
        finally:
            context.close()


# ------------------------------------------------------------------ a press on a Goal travels to its 3x3 (finding 11)


@pytest.mark.parametrize(
    "cell,block,node_id",
    [("2-2", 1, "g-meals"), ("4-4", 1, "g-meals"), ("2-5", 2, "g-pantry"), ("5-5", 5, "g-kitchen")],
)
def test_a_press_on_a_goal_travels_to_its_block_and_opens_no_panel_and_writes_nothing(
    browser, base_url, cell, block, node_id
):
    context, page = open_page(browser, base_url)
    try:
        writes = Writes(page)
        page.locator(f'{OVER} [data-cell="{cell}"]').tap()
        at_view(page, "block", block=block)
        centre = cells_of(page)[4]
        assert centre["node"] == node_id, centre
        let_the_page_idle(page)
        assert dialogs(page) == 0, "a panel opened on a press on a Goal"
        assert writes.items == [], writes.items
        assert selected(page) == [], "a Goal that only travels is not selected"
    finally:
        context.close()


def test_a_milestone_and_a_step_still_open_their_panel_from_the_overview_and_do_not_travel(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        for node_id in ("m-cook-three", "s-clean-out"):
            open_panel(page, square(node_id))
            at_view(page, "overview")
            close_panel(page)
    finally:
        context.close()


def test_pressing_the_blocks_own_goal_returns_to_the_overview_and_opens_nothing(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        writes = Writes(page)
        page.locator(f'{OVER} [data-cell="2-2"]').tap()
        at_view(page, "block", block=1)
        page.locator('[data-view="block"] [role="gridcell"]').nth(4).tap()
        at_view(page, "overview")
        # a panel that opens late is still a panel: the window is the subject
        assert not poll_until(lambda: dialogs(page) != 0, 0.8), (
            "pressing the block's own Goal opened its panel on the overview"
        )
        assert writes.items == []
    finally:
        context.close()


def test_the_goals_panel_opens_from_a_small_key_beside_the_arrows_inside_its_block(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        assert page.locator(f"{GOAL_KEY}:visible").count() == 0, "the Goal's key shows on the overview"  # must-refuse
        page.locator(f'{OVER} [data-cell="2-2"]').tap()
        at_view(page, "block", block=1)
        gk = page.locator(f"{GOAL_KEY}:visible")
        assert gk.count() == 1
        box = gk.first.bounding_box()
        assert box["height"] >= 43.5 and box["width"] >= 43.5, box
        arrows = [page.locator(f'[data-move="{m}"]').first.bounding_box() for m in ("up", "down", "left", "right")]
        left, top = min(a["x"] for a in arrows), min(a["y"] for a in arrows)
        right, bottom = max(a["x"] + a["width"] for a in arrows), max(a["y"] + a["height"] for a in arrows)
        gap_x = max(left - (box["x"] + box["width"]), box["x"] - right, 0)
        gap_y = max(top - (box["y"] + box["height"]), box["y"] - bottom, 0)
        assert max(gap_x, gap_y) <= 60, (
            f"the Goal's key {box} is not beside the arrows ({left}, {top}, {right}, {bottom})"
        )
        gk.first.tap()
        assert wait_until(lambda: dialogs(page) == 1), "the key opened no panel"
        text = page.locator('[role="dialog"]').inner_text()
        assert "Cooking suppers" in text and "Pillar" in text, text
        assert {"open_goal_grid", "details"} <= {a for a, _ in keys(page)}, keys(
            page
        )  # the panel of the Goal, with its own rows
        at_view(page, "block", block=1)  # opening the panel did not leave the block
        close_panel(page)
        at_view(page, "block", block=1)
        page.locator("[data-action=overview]").click()
        at_view(page, "overview")
        assert page.locator(f"{GOAL_KEY}:visible").count() == 0
    finally:
        context.close()


def test_a_goal_without_a_grid_of_its_own_has_a_panel_without_open_goal_grid(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        open_goal_panel(page, "g-pantry")
        assert "open_goal_grid" not in {a for a, _ in keys(page)}, keys(page)
        assert "details" in {a for a, _ in keys(page)}
    finally:
        context.close()


# ------------------------------------------------------------------ keys and rows that wait for their screens (finding 5)


@pytest.mark.parametrize(
    "node_id", ["s-clean-out", "h-cook-supper", "h-prep", "q-knife", "m-cook-three", "g-meals", "g-pantry"]
)
def test_every_panel_has_why_and_history_last_and_none_has_mark_delivered(browser, base_url, node_id):
    context, page = open_page(browser, base_url)
    try:
        open_panel_of(page, square(node_id))
        names = [n.lower() for n in panel_buttons(page)]
        actions = [a for a, _ in keys(page) if a]  # a Step's row of size tiles sits under its keys and has no action
        assert "mark delivered" not in names and "mark_delivered" not in actions, names
        assert "why it matters" in names and "why" in actions  # Why has its key since 16a: its chain opens from it
        assert "details" in actions  # must-allow beside it: the key that works is still there
        assert "what was done" in names and actions[-1] == "history", (
            actions
        )  # History has its key since 10e2: its screen opens from it, and it comes last
    finally:
        context.close()


def test_the_menu_has_its_awaiting_row_and_its_settings_row_with_agent_work_waiting(browser, tmp_path):
    with serve(tmp_path, proposals=2, agent_done_on="s-clean-out") as url:
        context, page = open_page(browser, url)
        try:
            page.get_by_role("button", name=re.compile(r"^Menu")).tap()
            assert wait_until(lambda: page.locator('[role="menu"]:visible').count() == 1)
            names = page.locator('[role="menu"]:visible [role="menuitem"]').evaluate_all(
                "e => e.map(x => x.textContent.replace(/\\s+/g, ' ').trim())"
            )
            assert names, "the menu opened with no row at all"
            # 9a's and 12a2's screens exist (test_acknowledge_page reads the first row, test_connect_ai_app the second): each row is in the menu once, Settings after Awaiting
            assert len([n for n in names if n.startswith("Waiting for your harvest")]) == 1, names
            assert names.count("Settings") == 1, names
            assert names.index("Settings") > next(
                i for i, n in enumerate(names) if n.startswith("Waiting for your harvest")
            ), names
            assert any(n.startswith("Setup questions") for n in names), names  # must-allow: a row whose screen exists
        finally:
            context.close()


# ------------------------------------------------------------------ the demo mark (brief item 5)


def test_a_service_that_runs_the_demo_says_demo_data_on_the_grid_page(browser, tmp_path):
    with serve_fix(tmp_path, demo=True) as url:
        context, page = open_page(browser, url)
        try:
            mark = page.get_by_text("Demo data", exact=False)
            assert mark.count() >= 1, "no `Demo data` on the grid page of a demo"
            box = mark.first.bounding_box()
            assert box and box["width"] > 0 and box["x"] >= 0 and box["x"] + box["width"] <= 390.5, box
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            context.close()


def test_a_service_that_does_not_run_the_demo_does_not_say_it(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        assert page.get_by_text("Demo data", exact=False).count() == 0
    finally:
        context.close()
