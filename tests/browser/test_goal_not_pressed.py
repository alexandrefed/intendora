"""Every Goal square reads as not pressed to a screen reader. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits
tests/. Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_goal_not_pressed.py

Runs on a tree that has the Goal press that travels to its 3x3 (a press on a Goal on the overview opens its block, opens no panel and
writes nothing). `aria-pressed` is not allowed on a `gridcell`, so the form is a button inside the cell.

DOM contract (the grid is 6a3's, the keys 7c's; what this slice adds is pinned here):
  * Every `[role=gridcell]` that holds a Goal (the day's node of type `goal`; a Goal shown twice has two cells, both count), in the
    overview and in a block, contains exactly one `button` with `aria-pressed="false"`. No `[role=gridcell]` carries `aria-pressed`
    at all. A cell that holds no Goal (a Step, a Habit, a Quest, a Milestone, an empty square) contains nothing with `aria-pressed`
    (a Habit's own `Done` key is not a pressed-state button and stays).
  * The accessibility tree (read through the browser's own protocol) gives that button the role `button`, the property `pressed`
    = false, and a name that holds the Goal's title and the word `Goal`; the gridcell itself has no `pressed` property.
  * The button is not a second tab stop: the grid still has exactly one element with tabIndex >= 0 (the gridcell, as 7c pins).
  * The button fills its square, so a tap anywhere on the square hits it; a tap or an Enter or a Space on it never turns it to
    `aria-pressed="true"`, opens no panel and writes nothing; a tap travels to the Goal's own block as before.
"""

import json

import pytest
from support_grid_pages import (
    at_view,
    browser_only,
    chromium,
    day_of,
    dialogs,
    get_day,
    open_page,
    serve,
)
from support_polling import let_the_page_idle, poll_until

pytestmark = browser_only

GRID = '[role="grid"]:visible'
VIEWPORTS = ["phone", "desktop"]


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve(tmp_path_factory.mktemp("s6f")) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


# One read of the whole screen, in one evaluate: each gridcell, its node, what is inside it, its box and its button's box.
SCREEN = """(grid) => [...document.querySelectorAll(grid + ' [role="gridcell"]')].map((c) => {
  const b = [...c.querySelectorAll('button')];
  const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; };
  return {cell: c.dataset.cell, node: c.dataset.node || null, pressedOnCell: c.getAttribute('aria-pressed'),
    buttons: b.map((e) => ({pressed: e.getAttribute('aria-pressed'), tabIndex: e.tabIndex, box: box(e), text: e.textContent.trim()})),
    anyPressed: c.querySelectorAll('[aria-pressed]').length, box: box(c)};
})"""


def screen(page, grid='[data-view="overview"]'):
    return page.evaluate(SCREEN, grid)


def goal_ids(page):
    return {n["node_id"] for n in day_of(page)["nodes"] if n["type"] == "goal"}


def titles(page):
    return {n["node_id"]: n["title"] for n in day_of(page)["nodes"]}


def assert_the_goals_and_only_the_goals_hold_a_not_pressed_button(page, grid='[data-view="overview"]'):
    goals = goal_ids(page)
    cells = screen(page, grid)
    assert cells, "no square on the screen"
    goal_cells = [c for c in cells if c["node"] in goals]
    assert goal_cells, "no Goal on the screen"
    for c in cells:
        assert c["pressedOnCell"] is None, (
            f"the gridcell {c['cell']} carries aria-pressed={c['pressedOnCell']} (not allowed on a gridcell)"
        )
        if c["node"] in goals:
            assert len(c["buttons"]) == 1, (
                f"the Goal square {c['cell']} ({c['node']}) holds {len(c['buttons'])} buttons, expected 1"
            )
            assert c["buttons"][0]["pressed"] == "false", (
                f"the Goal square {c['cell']} button has aria-pressed={c['buttons'][0]['pressed']!r}"
            )
            assert c["anyPressed"] == 1, (
                f"the Goal square {c['cell']} holds {c['anyPressed']} aria-pressed elements, expected exactly 1"
            )
        else:  # must-refuse beside the must-allow: a square that is not a Goal gets no such button
            assert not any(b["pressed"] is not None for b in c["buttons"]), (
                f"the square {c['cell']} ({c['node']}) is not a Goal and holds a pressed-state button"
            )
            assert c["anyPressed"] == 0, f"the square {c['cell']} ({c['node']}) is not a Goal and holds aria-pressed"
    return goal_cells


# ------------------------------------------------------------------ the DOM, overview and block


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_every_goal_square_on_the_overview_holds_one_not_pressed_button_and_no_other_square_does(
    browser, base_url, viewport
):
    context, page = open_page(browser, base_url, viewport=viewport)
    try:
        goal_cells = assert_the_goals_and_only_the_goals_hold_a_not_pressed_button(page)
        by_node = {}
        for c in goal_cells:
            by_node.setdefault(c["node"], []).append(c["cell"])
        shown_twice = {n: cs for n, cs in by_node.items() if len(cs) == 2}
        assert shown_twice, f"the demo has a Goal shown twice and the page shows none: {by_node}"
        for cs in shown_twice.values():  # both cells of a Goal shown twice
            assert len(cs) == 2 and all(any(g["cell"] == c for g in goal_cells) for c in cs)
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_goals_in_a_block_hold_one_not_pressed_button_too(browser, base_url, viewport):
    context, page = open_page(browser, base_url, viewport=viewport)
    try:
        page.locator('[data-view="overview"] [data-cell="2-2"]').click()
        at_view(page, "block", block=1)
        assert_the_goals_and_only_the_goals_hold_a_not_pressed_button(page, '[data-view="block"]')
    finally:
        context.close()


# ------------------------------------------------------------------ the accessibility tree


def ax_of(page, cdp, selector):
    """The browser's accessibility node of the first element matching `selector`: (role, name, {property: value})."""
    node = cdp.send("DOM.describeNode", {"objectId": _object_id(cdp, selector)})
    ax = cdp.send(
        "Accessibility.getPartialAXTree", {"backendNodeId": node["node"]["backendNodeId"], "fetchRelatives": False}
    )
    first = ax["nodes"][0]
    props = {p["name"]: p["value"].get("value") for p in first.get("properties", [])}
    return first.get("role", {}).get("value"), first.get("name", {}).get("value", ""), props


def _object_id(cdp, selector):
    out = cdp.send("Runtime.evaluate", {"expression": f"document.querySelector({json.dumps(selector)})"})
    assert "objectId" in out["result"], f"nothing on the page matches {selector}"
    return out["result"]["objectId"]


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_screen_reader_reads_each_goal_square_as_a_not_pressed_button_with_the_squares_name(
    browser, base_url, viewport
):
    context, page = open_page(browser, base_url, viewport=viewport)
    try:
        cdp = context.new_cdp_session(page)
        cdp.send("DOM.enable")
        cdp.send("Accessibility.enable")
        goals = goal_ids(page)
        names = titles(page)
        n = 0
        for c in screen(page, '[data-view="overview"]'):
            cell = f'[data-view="overview"] [data-cell="{c["cell"]}"]'
            if c["node"] in goals:
                role, name, props = ax_of(page, cdp, f"{cell} button")
                assert role == "button", f"{cell}: the tree reads {role!r}, not a button"
                assert props.get("pressed") in ("false", False), (
                    f"{cell}: the tree reads pressed={props.get('pressed')!r}, expected false"
                )
                assert names[c["node"]] in name and any(w in name for w in ("Pillar", "Main goal", "Goal")), (
                    f"{cell}: the button's name is {name!r}"
                )
                _, _, cell_props = ax_of(page, cdp, cell)
                assert "pressed" not in cell_props, f"{cell}: the gridcell itself reads as pressable: {cell_props}"
                n += 1
            elif c["node"]:  # must-refuse: a Step, a Habit, a Quest, a Milestone is not a button in the tree
                role, _name, props = ax_of(page, cdp, cell)
                assert role == "gridcell" and "pressed" not in props, f"{cell}: {role} {props}"
        assert n >= 6, f"only {n} Goal squares checked"
    finally:
        context.close()


# ------------------------------------------------------------------ the tab stop and the button's size


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_button_is_not_a_second_tab_stop_and_it_fills_its_square(browser, base_url, viewport):
    context, page = open_page(browser, base_url, viewport=viewport)
    try:
        stops = page.eval_on_selector_all(
            f"{GRID} *", "els => els.filter(e => e.tabIndex >= 0).map(e => e.tagName + ':' + (e.dataset.cell || ''))"
        )
        assert stops == ["DIV:5-5"], f"the grid has {len(stops)} tab stops {stops}, expected the one gridcell 5-5"
        goals = goal_ids(page)
        for c in screen(page):
            if c["node"] not in goals:
                continue
            assert len(c["buttons"]) == 1, f"the Goal square {c['cell']} holds {len(c['buttons'])} buttons, expected 1"
            b = c["buttons"][0]
            assert b["tabIndex"] == -1, f"the button in {c['cell']} is a tab stop (tabIndex {b['tabIndex']})"
            cl, ct, cw, ch = c["box"]
            bl, bt, bw, bh = b["box"]
            assert bw >= cw * 0.9 and bh >= ch * 0.9, (
                f"the button in {c['cell']} is {bw:.0f}x{bh:.0f} in a square of {cw:.0f}x{ch:.0f}"
            )
            assert cl - 1 <= bl and ct - 1 <= bt and bl + bw <= cl + cw + 1 and bt + bh <= ct + ch + 1, (
                f"the button in {c['cell']} sticks out of its square: {b['box']} in {c['box']}"
            )
    finally:
        context.close()


# ------------------------------------------------------------------ pressing behaves as before, and never turns it to pressed


def writes_of(page):
    items = []

    def on(request):
        if request.method == "POST" and "/api/ops/" in request.url:
            items.append(request.url)

    page.on("request", on)
    return items


def test_a_tap_on_a_goal_square_travels_to_its_block_and_the_button_stays_not_pressed(browser, base_url):
    context, page = open_page(browser, base_url, viewport="phone")
    try:
        writes = writes_of(page)
        seq = get_day(base_url)["seq"]
        page.locator('[data-view="overview"] [data-cell="4-5"]').tap()  # the g-pantry copy in the centre block
        at_view(page, "block", block=2)
        let_the_page_idle(page)
        assert dialogs(page) == 0, "a panel opened on a press on a Goal"
        assert writes == [] and get_day(base_url)["seq"] == seq, "a press on a Goal wrote something"
        page.locator('[data-view="block"] [role="gridcell"]').nth(4).tap()  # back to the overview
        at_view(page, "overview")
        assert_the_goals_and_only_the_goals_hold_a_not_pressed_button(page)
        assert page.locator('[aria-pressed="true"]').count() == 0, (
            "something on the page reads as pressed after a Goal was pressed"
        )
    finally:
        context.close()


def test_a_tap_on_the_other_copy_of_a_goal_shown_twice_travels_the_same_way(browser, base_url):
    context, page = open_page(browser, base_url, viewport="phone")
    try:
        page.locator(
            '[data-view="overview"] [data-cell="2-5"]'
        ).tap()  # the g-pantry copy at the centre of its own block
        at_view(page, "block", block=2)
        assert dialogs(page) == 0
        assert page.locator('[aria-pressed="true"]').count() == 0
    finally:
        context.close()


@pytest.mark.parametrize("key", ["Enter", " "])
def test_enter_and_space_on_a_focused_goal_square_open_no_panel_write_nothing_and_leave_it_not_pressed(
    browser, base_url, key
):
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        writes = writes_of(page)
        seq = get_day(base_url)["seq"]
        page.locator(f'{GRID} [data-cell="4-5"]').focus()
        page.keyboard.press(key)
        let_the_page_idle(page)
        assert dialogs(page) == 0, f"{key!r} on a Goal opened a panel"
        assert writes == [] and get_day(base_url)["seq"] == seq, f"{key!r} on a Goal wrote something"
        assert page.locator('[aria-pressed="true"]').count() == 0, f"{key!r} left something reading as pressed"
    finally:
        context.close()


def test_the_keys_still_land_on_the_gridcell_and_the_arrows_still_move_between_squares(browser, base_url):
    """7c's roving tab stop is unchanged: the focus is on the gridcell, not the button, and the arrows move it."""
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        page.locator(f'{GRID} [data-cell="4-5"]').focus()
        assert page.evaluate("document.activeElement.dataset.cell") == "4-5"
        page.keyboard.press("ArrowRight")
        assert page.evaluate("document.activeElement.dataset.cell") == "4-6"
        page.keyboard.press("ArrowDown")
        assert page.evaluate("document.activeElement.dataset.cell") == "5-6"
        assert page.evaluate("document.activeElement.getAttribute('role')") == "gridcell"
    finally:
        context.close()


def test_a_non_goal_square_still_opens_its_panel_on_a_tap(browser, base_url):
    """Must-allow beside the refusals: the squares that are not Goals are untouched."""
    context, page = open_page(browser, base_url, viewport="phone")
    try:
        page.locator('[data-view="overview"] [data-node="s-clean-out"]').first.tap()
        poll_until(lambda: dialogs(page) == 1, 3)
        assert dialogs(page) == 1, "a Step did not open its panel"
    finally:
        context.close()
