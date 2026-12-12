"""Slice 7b: he moves into a block, between blocks and into one square with its details.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_move_between_blocks.py

Sources: Story 5.4 (its acceptance criteria are quoted in the test names), the goal button decision 0013, the design skill's
motion rules, EXPERIENCE.md (every backticked word below is product copy, verbatim). Timings are read from the motion tokens
in design/tokens.json (goal-press 90 ms, goal-settle 240 ms, goal-travel 340 ms) and the heights from its relief group
(goal-off 5 px, goal-on 3 px, goal-down 0 px). They are measured by sampling once per animation frame in headless Chromium,
so each has a stated tolerance: 80 ms on a time, 0.3 px on a rest height.

DOM contract the builder implements (the tests rely on exactly these; the shell, grid and sheet are slices 6a3 and 7a1):
  * Exactly one element carrying `data-view` is visible at any time: the overview 9x9 `[role=grid][data-view="overview"]`, a
    block `[role=grid][data-view="block"]` with `data-block="<1..9>"`, or the single square `[data-view="square"]` with
    `data-node="<id>"`. The others are hidden (`hidden`, display none) or absent.
  * The overview's squares are laid out by their cell `"<row>-<col>"` (row r is the r-th row of nine, column c the c-th), so
    the projection's cells sit on a regular 9x9 and block b holds rows 3*((b-1)//3)+1.. and columns 3*((b-1)%3)+1..
    (the 6a3 shell treated the cell as block-position and drew g-meals's two squares far apart: the first test here pins it).
  * A block `[data-view="block"]` holds nine `[role=gridcell]` in reading order, each with `data-cell` (the same row-col) and,
    where filled, `data-node`. Its centre cell is the block's Goal. A cell shows the node's full title, its count as `x/N`
    (the state's `badge`, where the node has a target), a Quest's next Step title, and, where the state lists `done`, an
    inline `button.done` whose text starts with `Done` and whose height is at least 44 px. A Goal or a Milestone has no inline
    Done.
  * Beside a block: four `button[data-move="up|down|left|right"]` (disabled at the edge of the 3x3 arrangement, never
    diagonal) and one `button[data-action="overview"]` with the text `Overview`.
  * The overview has a button named `3×3 view` (U+00D7) and two zoom buttons `button[data-zoom="in"]` and `[data-zoom="out"]`
    (the plus and the minus); the keys `+` and `-` do the same while the focus is in the grid.
  * The Goal's relief height is the CSS custom property `--h` on its square (5px off, 0px down, 3px on); it is what the press
    animates, so reading `getComputedStyle(el).getPropertyValue('--h')` every frame shows the press.
  * In a block, the Goal at the centre rests at 3px; on the overview every Goal rests at 5px. Pressing the block's own Goal
    returns to the overview and it rests at 5px again.
  * The panel's `Open its 3x3` row (a Goal's first row) opens the Goal's OWN block (the block whose centre it is), from either of its
    two squares. The panel's `Details` row opens the single square.
  * The single square `[data-view="square"]`: its text holds the title and the details of its type; every reason link is one
    `[data-reason]` element holding the reason text and, when the source is not the person's own, `Suggested by [name]`
    (`Intendora` for the setup's) or `Carried from [predecessor]`; a `Back` button returns to the same block and position.
    A parent's details list a waiting node under the words `Waiting for a position`.
  * In a block or the single square a minimap `[data-minimap]` of nine `[data-block]` children, about 54 px across in all,
    marks the current block with `aria-current="true"`; there is none on the overview.
  * Swipes: on a block, a swipe LEFT moves to the block on the right (the content follows the finger), RIGHT to the left,
    UP to the block below, DOWN to the block above. A swipe that starts at the screen edge (x under 24 px) is left alone.
"""

import re
import time

import pytest
from support_grid_pages import (
    PRESS_RECORDER,
    Finger,
    arm_recorder,
    at_view,
    block_of,
    browser_only,
    cells_of,
    centre_of,
    chromium,
    close_panel,
    demo_grid,
    height_of,
    open_page,
    open_panel,
    panel_buttons,
    read_recorder,
    rects,
    same_rects,
    sel,
    serve,
    tap,
)
from support_panel_and_notice_pages import open_goal_panel, open_panel_of, press_key
from support_polling import let_the_page_idle, poll_until

pytestmark = browser_only

PRESS, SETTLE, TRAVEL = 90, 240, 340
TIME_TOL = 80
GOAL_OFF, GOAL_ON = 5.0, 3.0

# Block neighbours of the 3x3 arrangement (no wrap, no diagonal), from the block number.
NEIGHBOURS = {
    1: {"right": 2, "down": 4}, 2: {"left": 1, "right": 3, "down": 5}, 3: {"left": 2, "down": 6},
    4: {"up": 1, "right": 5, "down": 7}, 5: {"up": 2, "left": 4, "right": 6, "down": 8},
    6: {"up": 3, "left": 5, "down": 9}, 7: {"up": 4, "right": 8}, 8: {"up": 5, "left": 7, "right": 9},
    9: {"up": 6, "left": 8},
}  # fmt: skip


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve(tmp_path_factory.mktemp("s7b")) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def goal_block(page, node_id, phone=True):
    """From the overview: press a Goal (the press travels to its block, decision 0013); wait for its block.
    (Changed after the step 7 review, finding 11: it used to open the Goal's panel and choose `Open its 3x3`.)"""
    tap(page, page.locator(f'[data-view="overview"] [data-node="{node_id}"]').first, phone)
    at_view(page, "block")


def centre_cell(page):
    return page.locator('[data-view="block"] [role="gridcell"]').nth(4)


# ------------------------------------------------------------------ the overview stays a regular 9x9 (the layout the block needs)


def goal_is_down(page, view="block", cell="2-2", height=None):
    """The Goal at `cell` of `view` rests at its held-down height: the travel and the rise are over."""
    want = GOAL_ON if height is None else height
    return poll_until(lambda: abs(height_of(page, f'{sel(view)} [data-cell="{cell}"]') - want) <= 0.3, 5)


def test_the_overview_is_a_regular_9x9_where_each_cell_sits_at_its_row_and_column(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        got = page.eval_on_selector_all(
            '[role="grid"] [role="gridcell"]',
            "els => els.map(e => { const r = e.getBoundingClientRect(); return [e.dataset.cell, r.left, r.top]; })",
        )
        assert len(got) == 81
        rows, cols = {}, {}
        for cell, left, top in got:
            r, c = (int(x) for x in cell.split("-"))
            rows.setdefault(r, []).append(top)
            cols.setdefault(c, []).append(left)
        for r, tops in rows.items():  # one row of nine: the same top
            assert max(tops) - min(tops) < 1.5, (r, tops)
        for c, lefts in cols.items():  # one column of nine: the same left
            assert max(lefts) - min(lefts) < 1.5, (c, lefts)
        tops = [sum(rows[r]) / 9 for r in range(1, 10)]
        lefts = [sum(cols[c]) / 9 for c in range(1, 10)]
        assert tops == sorted(tops) and lefts == sorted(lefts)  # in order, so the centre cell 5-5 is the middle one
        # must-allow beside it: g-meals's two squares are 3 rows and 3 columns apart, not scattered
        two = [(x, t) for cell, x, t in got if cell in ("2-2", "4-4")]
        assert abs((two[1][0] - two[0][0]) - (two[1][1] - two[0][1])) < 12, two
    finally:
        context.close()


# ------------------------------------------------------------------ Open its 3x3: first row, press, travel, reduced motion


def test_no_panel_but_a_goals_has_open_block_and_a_goals_own_panel_comes_from_inside_its_block(browser, base_url):
    """Changed after the step 7 review, finding 11: a Goal's panel no longer opens from the overview, so it no longer starts with
    `Open its 3x3`; the block is where the press leads. The other types never had it (must-refuse, kept)."""
    context, page = open_page(browser, base_url)
    try:
        open_goal_panel(page, "g-meals")
        assert "Change the words or the date" in panel_buttons(page)  # the card's words for Details
        close_panel(page)
        page.locator("[data-action=overview]").click()
        at_view(page, "overview")
        for node_id in ("m-cook-three", "s-clean-out", "h-prep", "q-knife"):  # must-refuse: only a Goal has a block
            open_panel(page, f'[data-view="overview"] [data-node="{node_id}"]')
            assert "Open its 3x3" not in panel_buttons(page), (node_id, panel_buttons(page))
            close_panel(page)
    finally:
        context.close()


@pytest.mark.parametrize("from_cell", ["2-2", "4-4"])
def test_a_press_on_either_square_of_a_goal_opens_the_goals_own_block(browser, base_url, from_cell):
    context, page = open_page(browser, base_url)
    try:
        page.locator(
            f'[data-view="overview"] [data-cell="{from_cell}"]'
        ).tap()  # a press on the Goal travels to its block
        at_view(page, "block", block=1)  # g-meals is at the centre of block 1 (cell 2-2), whichever square was pressed
        cells = cells_of(page)
        assert len(cells) == 9 and cells[4]["cell"] == "2-2" and cells[4]["node"] == "g-meals", cells
        assert [c["cell"] for c in cells] == [f"{r}-{c}" for r in (1, 2, 3) for c in (1, 2, 3)]
    finally:
        context.close()


def test_pressing_a_goal_goes_down_in_90_ms_rises_to_the_latch_and_the_view_travels_in_340_ms(browser, base_url):
    context, page = open_page(browser, base_url, init_script=PRESS_RECORDER)
    try:
        assert height_of(page, '[data-view="overview"] [data-node="g-meals"]') == pytest.approx(GOAL_OFF, abs=0.3)
        arm_recorder(page, "g-meals")
        page.locator('[data-view="overview"] [data-node="g-meals"]').first.tap()
        at_view(page, "block")
        assert goal_is_down(page), "the Goal never came to rest held down"
        frames = read_recorder(page)
        assert len(frames) > 15, "the recorder saw too few frames"
        down = next((f["t"] for f in frames if f["h"] is not None and f["h"] <= 0.6), None)
        assert down is not None, "the Goal never went down to the board (relief height 0)"
        assert 0 <= down <= PRESS + TIME_TOL, f"went down at {down:.0f} ms, expected within {PRESS} ms +/- {TIME_TOL}"
        shown = [f for f in frames if f["w"]]
        first, final = shown[0], shown[-1]
        assert first["w"] < 0.8 * final["w"], "the block did not scale up from its place in the grid"
        arrived = next(f["t"] for f in shown if f["w"] >= 0.98 * final["w"])
        assert abs((arrived - first["t"]) - TRAVEL) <= TIME_TOL + 20, (
            f"the view travelled for {arrived - first['t']:.0f} ms, expected {TRAVEL} ms +/- {TIME_TOL + 20}"
        )
        assert frames[-1]["h"] == pytest.approx(GOAL_ON, abs=0.3)  # it rests held down, at the goal-on height
        assert height_of(page, f'{sel("block")} [role="gridcell"][data-node="g-meals"]') == pytest.approx(
            GOAL_ON, abs=0.3
        )
    finally:
        context.close()


# What the page declares, not how fast the box runs: every `element.animate(keyframes, options)` the page makes is recorded as it was asked for.
ANIMATE_RECORDER = """
(() => {
  window.__animations = [];
  const original = Element.prototype.animate;
  Element.prototype.animate = function (keyframes, options) {
    const frames = Array.isArray(keyframes) ? keyframes : [];
    window.__animations.push({
      view: (this.closest && this.closest('[data-view]') ? this.closest('[data-view]').dataset.view : null) || this.dataset.view || null,
      properties: [...new Set(frames.flatMap((f) => Object.keys(f)))].filter((k) => k !== 'offset' && k !== 'easing').sort(),
      opacity: frames.map((f) => f.opacity),
      duration: typeof options === 'number' ? options : options && options.duration,
      easing: options && options.easing,
    });
    return original.call(this, keyframes, options);
  };
})();
"""


def settled(page):
    """True once the block is at rest: its last recorded frame is opaque and no animation is left running (polled in the page)."""
    return page.evaluate(
        "() => { const f = window.__rec.frames; const last = f[f.length - 1]; "
        "return !!last && last.o !== null && last.o >= 0.98 && document.getAnimations().length === 0; }"
    )


def poll(page, check, seconds=6.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        page.evaluate("() => new Promise((r) => setTimeout(r, 50))")
    return bool(check())


def test_under_reduced_motion_the_travel_is_a_140_ms_cross_fade_and_the_height_changes_at_once(browser, base_url):
    """Asserts what the page declares: under reduced motion the one animation of the travel is an opacity cross-fade of 140 ms (no transform, no scale), the height takes only its two values, and the same tap with motion on declares a
    transform travel (the twin that shows the recorder sees animations). No wall-clock bound: how fast the box runs does not matter."""
    context, page = open_page(browser, base_url, reduced=True, init_script=PRESS_RECORDER + ANIMATE_RECORDER)
    try:
        arm_recorder(page, "g-meals")
        page.evaluate("window.__animations.length = 0")
        page.locator('[data-view="overview"] [data-node="g-meals"]').first.tap()
        at_view(page, "block")
        assert poll(page, lambda: settled(page)), "the block never came to rest"
        frames = read_recorder(page)
        shown = [f for f in frames if f["w"]]
        assert shown, "the block never showed"
        assert max(f["w"] for f in shown) - min(f["w"] for f in shown) < 2.0, (
            "the block scaled although motion is reduced"
        )
        heights = [f["h"] for f in frames if f["h"] is not None]
        assert all(h > 2.5 for h in heights), "the Goal went down to the board although motion is reduced"
        assert {round(h) for h in heights} <= {5, 3}, (
            f"the height passed through {sorted(set(heights))} instead of changing at once"
        )
        declared = page.evaluate("window.__animations")
        assert declared, "the page declared no animation at all (the recorder saw none)"
        assert not [a for a in declared if "transform" in a["properties"]], f"a travel was declared: {declared}"
        fades = [a for a in declared if a["properties"] == ["opacity"] and a["opacity"] == [0, 1]]
        assert len(fades) == 1 and fades[0]["duration"] == 140, f"not one 140 ms cross-fade: {declared}"
        assert not [a for a in declared if a["duration"] not in (140, 0)], f"another timed animation: {declared}"
    finally:
        context.close()
    context, page = open_page(browser, base_url, reduced=False, init_script=PRESS_RECORDER + ANIMATE_RECORDER)
    try:  # the twin: with motion on the same tap declares a transform travel
        arm_recorder(page, "g-meals")
        page.evaluate("window.__animations.length = 0")
        page.locator('[data-view="overview"] [data-node="g-meals"]').first.tap()
        at_view(page, "block")
        assert poll(page, lambda: settled(page)), "the block never came to rest"
        moving = page.evaluate("window.__animations")
        assert [a for a in moving if "transform" in a["properties"] and a["duration"] and a["duration"] != 140], moving
    finally:
        context.close()


def test_pressing_the_blocks_own_goal_returns_to_the_overview_and_the_goal_rises_to_goal_off(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        goal_block(page, "g-meals")
        assert goal_is_down(page)
        assert height_of(page, f'{sel("block")} [data-cell="2-2"]') == pytest.approx(GOAL_ON, abs=0.3)
        centre_cell(page).tap()
        at_view(page, "overview")
        assert goal_is_down(page, "overview", "2-2", GOAL_OFF)
        assert height_of(page, f'{sel("overview")} [data-cell="2-2"]') == pytest.approx(GOAL_OFF, abs=0.3)
        assert height_of(page, f'{sel("overview")} [data-cell="4-4"]') == pytest.approx(GOAL_OFF, abs=0.3)
    finally:
        context.close()


# ------------------------------------------------------------------ what a block shows, and its arrows


def test_a_block_shows_full_titles_counts_next_steps_and_an_inline_done_of_44_px(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        goal_block(page, "g-meals")
        cells = {c["node"]: c for c in cells_of(page) if c["node"]}
        assert set(cells) == {"m-cook-three", "h-cook-supper", "h-prep", "h-market", "g-meals"}, cells
        assert "Three suppers cooked in a week" in cells["m-cook-three"]["text"]  # the full title, not an identifier
        assert "Prepare the next day's food" in cells["h-prep"]["text"]
        assert re.search(r"\b0/1\b", cells["h-cook-supper"]["text"]) and re.search(r"\b0/2\b", cells["h-prep"]["text"])
        # the inline Done: on the Habits, a small relief key at least 44 px tall; none on the Goal or the Milestone
        for node_id in ("h-cook-supper", "h-prep"):
            key = page.locator(f'{sel("block")} [data-node="{node_id}"] button.done')
            assert key.count() == 1, node_id
            assert key.first.bounding_box()["height"] >= 43.5
            assert key.first.inner_text().strip().startswith("Done")
        for node_id in ("g-meals", "m-cook-three"):
            assert page.locator(f'{sel("block")} [data-node="{node_id}"] button.done').count() == 0, node_id
        at_view(page, "block", block=1)
        page.locator('[data-action="overview"]').click()
        at_view(page, "overview")
        goal_block(page, "g-pantry")  # block 2: a Step with no count word beyond x/N
        assert "Clear out the shelf of expired jars" in " ".join(c["text"] for c in cells_of(page))
        page.locator('[data-action="overview"]').click()
        at_view(page, "overview")
        page.locator('[data-view="overview"] [data-cell="4-4"]').tap()  # centre-block copy of g-meals
        at_view(page, "block", block=1)
    finally:
        context.close()


@pytest.mark.parametrize("tall", [False, True], ids=["short-screen", "tall"])
def test_a_quest_shows_its_next_step_and_count_in_the_centre_block(browser, base_url, tall):
    """A tile names its next step, shows its count and one-line Done key, on a short screen and a tall one.
    (Today stands under the board, so the block sits high on the phone's real 844 px and is roomy there too; the tight layout is held at 560 px.)"""
    context, page = open_page(browser, base_url)
    page.set_viewport_size({**page.viewport_size, "height": 1400 if tall else 560})
    try:
        page.locator('button:has-text("3×3 view")').click()  # nothing selected: the centre block
        at_view(page, "block", block=5)
        cells = {c["node"]: c for c in cells_of(page) if c["node"]}
        assert "Learn the basic knife cuts" in cells["q-knife"]["text"], cells[
            "q-knife"
        ]  # a tile always names its next step
        assert re.search(r"\b0/1\b", cells["q-knife"]["text"])
        done = page.locator(f'{sel("block")} [data-node="q-knife"] button.done')
        assert done.inner_text() == "Done" and done.get_attribute("aria-label") == "Done next step"
        assert page.locator(f'{sel("block")} [data-node="m-dinner-party"] button.done').count() == 0  # a Milestone
    finally:
        context.close()


def test_four_arrows_and_an_overview_key_with_the_edge_ones_disabled_and_no_diagonals(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        goal_block(page, "g-meals")  # block 1: the top left corner
        moves = page.locator("[data-move]")
        assert moves.count() == 4 and sorted(moves.evaluate_all("e => e.map(x => x.dataset.move)")) == [
            "down", "left", "right", "up",
        ]  # fmt: skip
        assert page.locator('[data-action="overview"]').inner_text().strip() == "Overview"
        state = {m: page.locator(f'[data-move="{m}"]').is_disabled() for m in ("up", "down", "left", "right")}
        assert state == {"up": True, "left": True, "right": False, "down": False}, (
            state
        )  # must-refuse beside must-allow
        for m in ("up", "down", "left", "right"):
            assert page.locator(f'[data-move="{m}"]').bounding_box()["height"] >= 43.5, m
    finally:
        context.close()


@pytest.mark.parametrize("start", [1, 2, 5, 9])
def test_each_arrow_goes_to_that_neighbour_and_back(browser, base_url, start):
    context, page = open_page(browser, base_url)
    try:
        page.locator("button:has-text('3×3 view')").click()
        at_view(page, "block", block=5)
        path = {1: ["up", "left"], 2: ["up"], 5: [], 9: ["down", "right"]}[start]
        for m in path:
            page.locator(f'[data-move="{m}"]').click()
            at_view(page, "block")
        at_view(page, "block", block=start)
        for m, target in NEIGHBOURS[start].items():
            page.locator(f'[data-move="{m}"]').click()
            at_view(page, "block", block=target)
            back = {"up": "down", "down": "up", "left": "right", "right": "left"}[m]
            page.locator(f'[data-move="{back}"]').click()
            at_view(page, "block", block=start)
        for m in {"up", "down", "left", "right"} - set(NEIGHBOURS[start]):
            assert page.locator(f'[data-move="{m}"]').is_disabled(), (start, m)
    finally:
        context.close()


def test_a_neighbouring_blocks_goal_rests_at_the_goal_on_height_too(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        goal_block(page, "g-meals")
        page.locator('[data-move="right"]').click()
        at_view(page, "block", block=2)
        assert goal_is_down(page, "block", "2-5")
        cells = cells_of(page)
        assert cells[4]["node"] == "g-pantry"
        assert height_of(page, f'{sel("block")} [data-cell="2-5"]') == pytest.approx(GOAL_ON, abs=0.3)
    finally:
        context.close()


def from_the_first(rs):
    """Each square's box measured from the first square's corner: Today above the grid folds while a 3x3 is open, which moves the whole grid and no square within it."""
    x0, y0 = rs[0][0], rs[0][1]
    return [[x - x0, y - y0, w, h] for x, y, w, h in rs]


def test_a_round_trip_overview_block_neighbour_overview_moves_no_square(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        before = from_the_first(rects(page, '[data-view="overview"] [role="gridcell"]'))
        assert len(before) == 81
        goal_block(page, "g-meals")
        page.locator('[data-move="right"]').click()
        at_view(page, "block", block=2)
        page.locator('[data-action="overview"]').click()
        at_view(page, "overview")
        poll_until(
            lambda: same_rects(before, from_the_first(rects(page, '[data-view="overview"] [role="gridcell"]'))), 5
        )
        assert same_rects(before, from_the_first(rects(page, '[data-view="overview"] [role="gridcell"]')))
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    finally:
        context.close()


# ------------------------------------------------------------------ swipes on the block surface


def swipe_from(page, finger, dx, dy, x0=None):
    bx, by, bw, bh = centre_of(page, sel("block"))
    finger.swipe(bx if x0 is None else x0, by, dx, dy)


@pytest.mark.parametrize("dx,dy,target", [(-140, 0, 2), (0, -140, 4)], ids=["left-goes-right", "up-goes-down"])
def test_a_swipe_on_the_block_moves_to_the_neighbour_in_that_direction(browser, base_url, dx, dy, target):
    context, page = open_page(browser, base_url)
    try:
        goal_block(page, "g-meals")
        assert goal_is_down(page)
        swipe_from(page, Finger(context, page), dx, dy)
        at_view(page, "block", block=target)
    finally:
        context.close()


def test_a_swipe_towards_a_missing_neighbour_a_short_touch_and_an_edge_swipe_move_nothing(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        goal_block(page, "g-meals")  # block 1 has no block to its left or above
        assert goal_is_down(page)
        finger = Finger(context, page)
        swipe_from(page, finger, 140, 0)  # towards the left neighbour: none
        swipe_from(page, finger, 0, 140)
        swipe_from(page, finger, -5, 0)  # a short move is a selection, not a swipe
        swipe_from(page, finger, -140, 0, x0=8)  # started at the screen edge: left to the browser
        let_the_page_idle(page)
        at_view(page, "block", block=1)
    finally:
        context.close()


# ------------------------------------------------------------------ the 3x3 view control, the zoom keys and the minimap


@pytest.mark.parametrize(
    "select_cell,block", [(None, 5)]
)  # a square is selected only while its card is open, and the card dims the page: the other three cases (1-1, 1-4, 6-5) are gone
def test_the_3x3_view_control_goes_to_the_block_of_the_selected_square_or_the_centre_block(
    browser, base_url, select_cell, block
):
    context, page = open_page(browser, base_url)
    try:
        at_view(page, "overview")
        assert block == (5 if select_cell is None else block_of(select_cell))
        if select_cell:
            open_panel(page, f'[data-view="overview"] [data-cell="{select_cell}"]')
        page.get_by_role("button", name="3×3 view").click()
        at_view(page, "block", block=block)
    finally:
        context.close()


def test_plus_and_minus_buttons_and_keys_zoom_between_overview_block_and_single_square(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        at_view(page, "overview")
        page.locator('[data-zoom="in"]').click()
        at_view(page, "block", block=5)
        page.locator('[data-zoom="in"]').click()
        at_view(page, "square")
        page.locator('[data-zoom="out"]').click()
        at_view(page, "block", block=5)
        page.locator('[data-zoom="out"]').click()
        at_view(page, "overview")
        for name in ("in", "out"):
            btn = page.locator(f'[data-zoom="{name}"]')
            assert btn.get_attribute("aria-label") or btn.inner_text().strip(), name  # a name a screen reader can say
    finally:
        context.close()


def test_the_plus_and_minus_keys_zoom_while_the_focus_is_in_the_grid(browser, base_url):
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        at_view(page, "overview")
        page.locator('[data-view="overview"] [data-cell="5-5"]').focus()
        page.keyboard.press("+")
        at_view(page, "block", block=5)
        page.keyboard.press("-")
        at_view(page, "overview")
        page.evaluate(
            "document.activeElement && document.activeElement.blur()"
        )  # focus outside the grid: the key does nothing
        page.keyboard.press("+")
        let_the_page_idle(page)
        at_view(page, "overview")
    finally:
        context.close()


def test_a_minimap_of_nine_blocks_marks_the_current_block_in_the_block_and_the_square_view_only(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        at_view(page, "overview")
        assert page.locator("[data-minimap]:visible").count() == 0
        goal_block(page, "g-meals")
        for view, extra in (("block", None), ("square", "Details")):
            if extra:
                open_panel_of(
                    page, f'{sel("block")} [data-cell="2-2"]'
                )  # the block's own Goal: its panel key, not a press
                press_key(page, "details")
                at_view(page, "square")
            mm = page.locator("[data-minimap]:visible")
            assert mm.count() == 1, view
            assert page.locator("[data-minimap]:visible [data-block]").count() == 9
            width = mm.bounding_box()["width"]
            assert 36 <= width <= 72, f"the minimap is {width:.0f} px across, about 54 expected"
            current = page.locator('[data-minimap]:visible [data-block][aria-current="true"]')
            assert current.count() == 1 and current.get_attribute("data-block") == "1", view
    finally:
        context.close()


# ------------------------------------------------------------------ the single square and its details


def open_details(page, selector):
    """The single square of whatever the selector names. (A Goal's panel is reached from inside its block, finding 11.)"""
    open_panel_of(page, selector)
    press_key(page, "details")
    at_view(page, "square")
    return page.locator(sel("square"))


@pytest.mark.parametrize(
    "node_id,words",
    [
        ("g-pantry", ["Pantry in order", "Every shelf has a label and nothing is past its date."]),
        ("m-dinner-party", ["First dinner for four", "Four guests, three courses, served hot.", "Second dinner, for six",
                            "A second dinner shows the first one was not luck."]),
        ("q-knife", ["Learn the basic knife cuts", "Buy a good chef's knife", "Watch a video on grip and the claw",
                     "Cut a bag of onions", "Dice, slice and chop an onion without looking up."]),
        ("h-prep", ["Prepare the next day's food", "morning", "evening", "Wash one vegetable."]),
        ("s-clean-out", ["Clear out the shelf of expired jars", "The shelf has to be empty before it is sorted."]),
    ],
)  # fmt: skip
def test_the_single_square_shows_the_details_of_its_type(browser, base_url, node_id, words):
    context, page = open_page(browser, base_url)
    try:
        view = open_details(page, f'[data-view="overview"] [data-node="{node_id}"]')
        assert view.get_attribute("data-node") == node_id
        text = view.inner_text().lower()
        for w in words:
            assert w.lower() in text, (node_id, w, text[:600])
    finally:
        context.close()


def test_a_step_shows_its_text_and_no_goal_only_details_and_a_goal_does_not_show_step_words(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        step = open_details(page, '[data-view="overview"] [data-node="s-clean-out"]').inner_text().lower()
        assert "test of done" not in step  # must-refuse: a Step has no test of done
        page.locator('button[data-action="back"], button:has-text("Back")').first.click()
        at_view(page, "overview")
        goal = open_details(page, '[data-view="overview"] [data-node="g-pantry"]').inner_text().lower()
        assert "test of done" in goal  # must-allow: a Goal has one
    finally:
        context.close()


@pytest.mark.parametrize(
    "node_id,reason,source",
    [
        ("g-pantry", "A pantry in order makes cooking quicker to start.", "Suggested by Intendora"),
        ("g-meals", "Supper is where most of a kitchen's use happens.", "Suggested by your AI"),
        ("g-health", "Not yet known", None),
        ("g-guests", "Cooking for others is the point of a good kitchen.", None),
    ],
)
def test_a_reason_carries_its_source_when_it_is_not_the_persons_own(browser, base_url, node_id, reason, source):
    context, page = open_page(browser, base_url)
    try:
        view = open_details(page, f'[data-view="overview"] [data-node="{node_id}"]')
        mine = view.locator("[data-reason]").filter(has_text=reason)
        assert mine.count() == 1, (node_id, view.inner_text()[:500])
        text = mine.first.inner_text()
        if source:
            assert source in text, text
        else:  # must-refuse beside the must-allow: the person's own reason, and a reason not yet known, are not "suggested"
            assert "Suggested by" not in text and "Carried from" not in text, text
    finally:
        context.close()


def test_back_from_the_single_square_returns_to_the_same_block_and_position(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        goal_block(page, "g-meals")
        assert goal_is_down(page)
        before = rects(page, f'{sel("block")} [role="gridcell"]')
        open_details(page, f'{sel("block")} [data-node="h-prep"]')
        page.get_by_role("button", name="Back").click()
        at_view(page, "block", block=1)
        poll_until(lambda: same_rects(before, rects(page, f'{sel("block")} [role="gridcell"]')), 5)
        assert same_rects(before, rects(page, f'{sel("block")} [role="gridcell"]'))
    finally:
        context.close()


def test_a_node_waiting_for_a_position_is_listed_under_a_parent_whose_eight_positions_are_full(browser, base_url):
    waiting_title = next(n["title"] for n in demo_grid()["nodes"] if n["id"] == "h-plan-week")
    context, page = open_page(browser, base_url)
    try:
        view = open_details(page, '[data-view="overview"] [data-cell="5-5"]')  # g-kitchen
        text = view.inner_text()
        assert "Waiting for a position" in text, text[:600]
        after = text.split("Waiting for a position", 1)[1]
        assert waiting_title in after, after[:300]
        page.get_by_role("button", name="Back").click()
        at_view(page, "block", block=5)  # a Goal's details were opened from inside its block: Back returns there
        page.locator("[data-action=overview]").click()
        at_view(page, "overview")
        other = open_details(page, '[data-view="overview"] [data-node="g-pantry"]').inner_text()
        assert "Waiting for a position" not in other  # must-refuse: nothing waits under g-pantry
    finally:
        context.close()
