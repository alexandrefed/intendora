"""Slice 7c: the grid works with the keyboard and a screen reader.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_grid_keyboard.py

Sources: Story 5.5, architecture section 10 "Accessibility basics", EXPERIENCE.md "Keyboard map" (a key table, read here
as: Tab enters once, arrows and Home/End move, Enter opens the panel, Menu key and Shift+F10 open it, Esc closes it and returns
the focus, Space records only where it is safe, Ctrl or Cmd+Z reverses the last change outside a text field).

Depends on: the tests marked "needs 7a2" use the panel's Done, Undo and the `Recorded. Undo` notice that slice 7a2 builds, so
they can only pass once 7a2 is merged under this slice; they fail now for the missing behaviour, not for the missing slice.

DOM contract (the grid is 6a3's, the notice 7a2's; what 7c adds is pinned here):
  * The grid is the visible `[role=grid]`, the overview 9x9 of slice 7b. Its squares are `[role=gridcell]` with `data-cell`
    `"<row>-<col>"`: the arrow keys move by that row and column (Down from 2-2 is 3-2, Right from 3-3 is 3-4), stop at the edges,
    Home and End go to the first and last square of the row (r-1 and r-9).
  * One tab stop: exactly one square has tabindex="0" at any time and it is the one that has (or last had) the focus; Tab enters
    the grid at that square, the next Tab leaves it.
  * Menu key (`ContextMenu`) and Shift+F10 open the panel of the focused square, like Enter; Esc closes it and returns the focus
    to that square.
  * Space: on a focused Step it records `Done`; on a Habit with time slots it records the first pending time slot; on a Goal or
    a Milestone it only opens the panel and records nothing.
  * Ctrl+Z or Cmd+Z, with the focus anywhere but in a text field, reverses the last change; in a text field it does nothing.
  * The notice is a polite live region present in the page before any message (`[role=status]` or `[aria-live=polite]`, never
    assertive and never `role=alert`); it holds `Recorded.` and an `Undo` button after a Done and does not move the focus.
  * Each filled square's accessible name starts with the state's `label`; the grid is not a live region, so only the focused square
    is announced.
  * The focus ring on a square is 3 px, `focus-ring` (#1E4F75, dark #B3DEFA), with an outline offset so it sits outside the square.
"""

import json

import pytest
from support_grid_pages import (
    browser_only,
    chromium,
    dialogs,
    get_day,
    open_page,
    serve,
    wait_until,
)
from support_polling import let_the_page_idle

pytestmark = browser_only

GRID = '[role="grid"]:visible'
ACTIVE = "document.activeElement"

DESCRIBE = """() => { const a = document.activeElement; if (!a || a === document.body) return null;
  const sq = a.closest('[role="gridcell"]'); return {cell: sq ? sq.dataset.cell : null, inGrid: !!a.closest('[role="grid"]'),
  tag: a.tagName, text: (a.textContent || '').trim().slice(0, 30)}; }"""


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve(tmp_path_factory.mktemp("s7c")) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def focus_cell(page, cell):
    page.locator(f'{GRID} [data-cell="{cell}"]').focus()
    assert page.evaluate(DESCRIBE)["cell"] == cell


def focused_cell(page):
    return page.evaluate(DESCRIBE)["cell"]


def tab_stops(page):
    return page.eval_on_selector_all(
        f"{GRID} [tabindex]", "els => els.filter(e => e.tabIndex >= 0).map(e => e.dataset.cell)"
    )


def state_of(url, node_id):
    return next(n for n in get_day(url)["nodes"] if n["node_id"] == node_id)


# ------------------------------------------------------------------ one tab stop


def add_probes(page):
    """Two buttons of the test's own, one first and one last in the page, so that Tab has somewhere else to go."""
    page.evaluate(
        """() => { for (const [id, first] of [['probe-before', true], ['probe-after', false]]) {
          const b = document.createElement('button'); b.id = id; b.textContent = id;
          first ? document.body.prepend(b) : document.body.append(b); } }"""
    )


def test_tab_enters_the_grid_once_at_the_active_square_and_the_next_tab_leaves_it(browser, base_url):
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        add_probes(page)
        page.locator("#probe-before").focus()
        in_grid = []
        for _ in range(40):
            page.keyboard.press("Tab")
            d = page.evaluate(DESCRIBE)
            if d and d["inGrid"]:
                in_grid.append(d["cell"])
            if page.evaluate("document.activeElement.id") == "probe-after":
                break
        else:
            raise AssertionError("Tab never got past the grid")
        assert in_grid == ["5-5"], f"the grid took {len(in_grid)} Tab stops {in_grid}, expected one at the centre Goal"
        assert tab_stops(page) == ["5-5"]
    finally:
        context.close()


def test_the_tab_stop_follows_the_focus_so_tab_comes_back_at_the_square_last_used(browser, base_url):
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        add_probes(page)
        focus_cell(page, "5-5")
        page.keyboard.press("ArrowRight")
        page.keyboard.press("ArrowDown")
        assert focused_cell(page) == "6-6"
        assert tab_stops(page) == ["6-6"]  # exactly one tabindex 0, and it moved
        page.keyboard.press("Shift+Tab")
        d = page.evaluate(DESCRIBE)
        assert not (d and d["inGrid"]), d
        page.keyboard.press("Tab")
        assert focused_cell(page) == "6-6"
    finally:
        context.close()


# ------------------------------------------------------------------ arrows, Home, End


@pytest.mark.parametrize(
    "start,key,want",
    [
        ("5-5", "ArrowRight", "5-6"), ("5-5", "ArrowLeft", "5-4"), ("5-5", "ArrowUp", "4-5"), ("5-5", "ArrowDown", "6-5"),
        ("2-2", "ArrowDown", "3-2"), ("2-2", "ArrowUp", "1-2"), ("2-2", "ArrowRight", "2-3"), ("2-2", "ArrowLeft", "2-1"),
        ("3-3", "ArrowRight", "3-4"), ("3-3", "ArrowDown", "4-3"), ("4-4", "ArrowLeft", "4-3"), ("4-4", "ArrowUp", "3-4"),
        ("7-9", "ArrowUp", "6-9"), ("1-9", "ArrowLeft", "1-8"),
    ],
)  # fmt: skip
def test_an_arrow_moves_to_the_next_square_by_row_and_column(browser, base_url, start, key, want):
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        focus_cell(page, start)
        page.keyboard.press(key)
        assert focused_cell(page) == want
        assert tab_stops(page) == [want]
    finally:
        context.close()


@pytest.mark.parametrize(
    "start,keys",
    [
        ("1-1", ["ArrowUp", "ArrowLeft"]), ("1-9", ["ArrowUp", "ArrowRight"]),
        ("9-1", ["ArrowDown", "ArrowLeft"]), ("9-9", ["ArrowDown", "ArrowRight"]),
        ("1-5", ["ArrowUp"]), ("5-9", ["ArrowRight"]), ("9-5", ["ArrowDown"]), ("5-1", ["ArrowLeft"]),
    ],
)  # fmt: skip
def test_the_arrows_stop_at_the_edges_and_never_wrap(browser, base_url, start, keys):
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        focus_cell(page, start)
        for key in keys:
            page.keyboard.press(key)
            assert focused_cell(page) == start, (key, focused_cell(page))
    finally:
        context.close()


@pytest.mark.parametrize(
    "start,key,want", [("5-5", "Home", "5-1"), ("5-5", "End", "5-9"), ("3-7", "Home", "3-1"), ("8-2", "End", "8-9")]
)
def test_home_and_end_go_to_the_first_and_last_square_of_the_row(browser, base_url, start, key, want):
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        focus_cell(page, start)
        page.keyboard.press(key)
        assert focused_cell(page) == want
    finally:
        context.close()


# ------------------------------------------------------------------ Enter, the Menu key, Shift+F10, Esc


@pytest.mark.parametrize("key", ["Enter", "ContextMenu", "Shift+F10"])
def test_enter_the_menu_key_and_shift_f10_open_the_panel_and_escape_closes_it_with_the_focus_back(
    browser, base_url, key
):
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        focus_cell(page, "1-4")  # s-clean-out
        assert dialogs(page) == 0
        page.keyboard.press(key)
        assert wait_until(lambda: dialogs(page) == 1), f"{key} did not open the panel"
        assert "Clear out the shelf of expired jars" in page.locator('[role="dialog"]').inner_text()
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0)
        assert focused_cell(page) == "1-4", "the focus did not return to the square that opened the panel"
    finally:
        context.close()


def test_a_key_that_is_not_one_of_them_does_not_open_a_panel(browser, base_url):
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        focus_cell(page, "1-4")
        for key in ("a", "F10", "x"):
            page.keyboard.press(key)
        let_the_page_idle(page)
        assert dialogs(page) == 0
    finally:
        context.close()


# ------------------------------------------------------------------ Space: only where it is safe (needs 7a2 for the records)


def test_space_on_a_goal_or_a_milestone_records_nothing(browser, base_url):
    """Changed after the step 7 review, finding 11: a press on a Goal travels to its block instead of opening a panel, so only the
    Milestone is still expected to open its panel; the Goal is only required to record nothing."""
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        focus_cell(page, "1-1")  # m-cook-three: the panel
        page.keyboard.press(" ")
        assert wait_until(lambda: dialogs(page) == 1), "1-1"
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0)
        before = get_day(base_url)
        focus_cell(page, "2-2")  # g-meals: it travels or it opens its panel, but it never records
        page.keyboard.press(" ")
        let_the_page_idle(page)
        after = get_day(base_url)
        # a first press on a kind of square only records that the person has met it (the header's `met` list): the counter moves by exactly one for each kind newly met, and not at all otherwise
        added = [k for k in after["header"]["met"] if k not in before["header"]["met"]]
        assert after["seq"] - before["seq"] == len(added), (
            f"a Space on a Goal or a Milestone wrote something: the counter moved by {after['seq'] - before['seq']} for {len(added)} new kind(s) met"
        )
        assert state_of(base_url, "g-meals")["done_today"] == 0
        assert state_of(base_url, "m-cook-three")["done_today"] == 0
    finally:
        context.close()


def test_space_on_a_step_records_its_done_and_opens_no_panel_needs_7a2(browser, tmp_path):
    with serve(tmp_path) as url:
        context, page = open_page(browser, url, viewport="desktop")
        try:
            assert state_of(url, "s-clean-out")["done_today"] == 0
            focus_cell(page, "1-4")
            page.keyboard.press(" ")
            assert wait_until(lambda: state_of(url, "s-clean-out")["done_today"] == 1), "Space did not record the Done"
            assert dialogs(page) == 0
            assert focused_cell(page) == "1-4"
            cell = page.locator(
                f'{GRID} [data-cell="1-4"]'
            )  # the page repaints after the server's answer: wait for the label in the DOM, not for one read
            assert wait_until(lambda: "1 of 1 today" in (cell.get_attribute("aria-label") or "")), cell.get_attribute(
                "aria-label"
            )
        finally:
            context.close()


def test_space_on_a_habit_with_time_slots_records_the_current_time_slot_needs_7a2(browser, tmp_path):
    with serve(tmp_path) as url:
        context, page = open_page(browser, url, viewport="desktop")
        try:
            focus_cell(page, "1-3")  # h-prep: morning and evening
            page.keyboard.press(" ")
            assert wait_until(lambda: state_of(url, "h-prep")["done_today"] == 1), "Space did not record the Habit"
            slots = {s["name"]: s["status"] for s in state_of(url, "h-prep")["time_slots"]}
            assert slots == {"morning": "done", "evening": "pending"}, slots
        finally:
            context.close()


# ------------------------------------------------------------------ Ctrl or Cmd + Z (needs 7a2)


@pytest.mark.parametrize("combo", ["Control+z", "Meta+z"])
def test_ctrl_or_cmd_z_reverses_the_last_change_outside_a_text_field_needs_7a2(browser, tmp_path, combo):
    with serve(tmp_path) as url:
        context, page = open_page(browser, url, viewport="desktop")
        try:
            focus_cell(page, "1-4")
            page.keyboard.press(" ")
            assert wait_until(lambda: state_of(url, "s-clean-out")["done_today"] == 1)
            page.keyboard.press(combo)
            assert wait_until(lambda: state_of(url, "s-clean-out")["done_today"] == 0), f"{combo} did not reverse it"

            def label():
                return page.locator(f'{GRID} [data-cell="1-4"]').get_attribute("aria-label") or ""

            assert wait_until(lambda: "0 of 1 today" in label(), 5.0), f"the page still reads: {label()}"
            assert "0 of 1 today" in label()
        finally:
            context.close()


def test_ctrl_z_in_a_text_field_does_not_reverse_the_change_needs_7a2(browser, tmp_path):
    with serve(tmp_path) as url:
        context, page = open_page(browser, url, viewport="desktop")
        try:
            focus_cell(page, "1-4")
            page.keyboard.press(" ")
            assert wait_until(lambda: state_of(url, "s-clean-out")["done_today"] == 1)
            page.evaluate(
                "(() => { const i = document.createElement('input'); i.type = 'text'; i.id = 'probe'; document.body.append(i); i.focus(); })()"
            )
            page.keyboard.press("Control+z")
            let_the_page_idle(page)
            assert state_of(url, "s-clean-out")["done_today"] == 1, "Ctrl+Z reversed a change from inside a text field"
        finally:
            context.close()


# ------------------------------------------------------------------ the notice: a polite live region (needs 7a2)


def test_the_notice_is_a_polite_live_region_that_exists_before_the_message_and_never_takes_the_focus(browser, tmp_path):
    with serve(tmp_path) as url:
        context, page = open_page(browser, url, viewport="desktop")
        try:
            polite = '[role="status"], [aria-live="polite"]'
            assert page.locator(polite).count() >= 1, "no polite live region exists before the first message"
            assert page.locator('[role="alert"], [aria-live="assertive"]').count() == 0
            focus_cell(page, "1-4")
            page.keyboard.press(" ")
            assert wait_until(lambda: "Recorded." in page.locator(polite).first.inner_text()), (
                "the notice never said Recorded."
            )
            region = page.locator(polite).filter(has_text="Recorded.").first
            assert region.locator("button", has_text="Undo").count() == 1
            assert focused_cell(page) == "1-4", "the notice took the focus"
            assert page.locator('[role="alert"], [aria-live="assertive"]').count() == 0
        finally:
            context.close()


# ------------------------------------------------------------------ what a screen reader reads


def test_every_square_is_named_from_its_state_label_and_the_grid_is_not_a_live_region(browser, base_url):
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        nodes = {n["node_id"]: n for n in json.loads(page.eval_on_selector("#day", "e => e.textContent"))["nodes"]}
        squares = page.eval_on_selector_all(
            f'{GRID} [role="gridcell"][data-node]',
            "els => els.map(e => [e.dataset.node, e.getAttribute('aria-label')])",
        )
        assert len(squares) >= 10
        for node_id, name in squares:
            label = nodes[node_id]["label"]
            wanted = [label.replace(", Goal", f", {w}") for w in ("Pillar", "Main goal")] + [
                label
            ]  # a goal under the main goal is read as a Pillar, the centre as the Main goal
            assert name and any(name.startswith(w) for w in wanted), (node_id, name, label)
        # must-refuse: nothing around the 81 squares announces them all
        live = page.evaluate(
            """() => { const g = document.querySelector('[role="grid"]'); let bad = 0;
              for (let e = g; e && e.nodeType === 1; e = e.parentElement) {
                const l = e.getAttribute('aria-live'); if (l && l !== 'off') bad++;
                if (['status', 'log', 'alert', 'marquee', 'timer'].includes(e.getAttribute('role'))) bad++; }
              return bad + g.querySelectorAll('[aria-live]:not([aria-live=off]), [role=status], [role=alert]').length; }"""
        )
        assert live == 0, "the grid or something around it is a live region"
        assert page.locator(f"{GRID} [role=gridcell]").first.get_attribute("aria-label")  # an empty square is named too
    finally:
        context.close()


@pytest.mark.parametrize("scheme,ring", [("light", (30, 79, 117)), ("dark", (179, 222, 250))])
@pytest.mark.parametrize("cell", ["5-5", "1-4"])
def test_the_keyboard_focus_ring_is_3_px_in_the_focus_ring_colour_and_sits_outside_the_square(
    browser, base_url, scheme, ring, cell
):
    context, page = open_page(browser, base_url, viewport="desktop", scheme=scheme)
    try:
        for _ in range(40):  # arrive by Tab, so that it is a keyboard focus
            page.keyboard.press("Tab")
            d = page.evaluate(DESCRIBE)
            if d and d["inGrid"]:
                break
        if cell != "5-5":
            page.keyboard.press("Home")
            page.keyboard.press("ArrowUp")
            page.keyboard.press("ArrowUp")
            page.keyboard.press("ArrowUp")
            page.keyboard.press("ArrowRight")
            page.keyboard.press("ArrowRight")
            page.keyboard.press("ArrowRight")
            page.keyboard.press("ArrowRight")
        css = page.evaluate(
            "(() => { const s = getComputedStyle(document.activeElement); return [s.outlineWidth, s.outlineStyle, s.outlineColor, s.outlineOffset]; })()"
        )
        assert css[0] == "3px" and css[1] == "solid", css
        nums = [
            int(float(x))
            for x in css[2][css[2].index("(") + 1 : css[2].index(")")].replace("/", ",").replace(" ", ",").split(",")
            if x
        ][:3]
        assert tuple(nums) == ring, (scheme, css)
        assert float(css[3].replace("px", "")) >= 1, "the ring touches the square: it needs an offset"
    finally:
        context.close()
