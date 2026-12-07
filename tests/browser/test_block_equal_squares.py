"""The 3x3 block view: all nine squares are the same size, whatever they hold.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -p no:cacheprovider tests/browser/test_block_equal_squares.py

Source: the owner's phone screenshot of a Goal's 3x3 ("why are the bottom 3 bigger than the upper ones"): the bottom row was taller because its squares held more text
(two Goals saying `Not broken down yet` and a Habit with a long title and a `Done` key). Everything here is derived (no look or wording is chosen):
  * at 390 by 844 and at 1280 by 800, in a block of very different contents, the nine squares have equal heights and equal widths (within 1 px);
  * long text wraps or is clipped inside its square, so every `Done` key in a block is wholly inside its square and at least 44 px tall;
  * the bar under the block (`.moves`) is still on screen on the phone (no scrolling to reach the arrows);
  * must-allow: a block of short content does not grow (at most 140 px tall; today 132 to 137), and the overview's 81 squares are still square and equal.
"""

import json

import pytest
import support_look as look
from support_grid_pages import at_view, browser_only, chromium, tap

pytestmark = browser_only

LONG = "Meals: 7 bowls at night, 3 in the morning"
VIEWPORTS = [pytest.param("phone", id="390"), pytest.param("desktop", id="1280")]

READ = """() => {
  const v = document.querySelector('[data-view="block"]');
  const box = (e) => { const r = e.getBoundingClientRect(); return {l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height}; };
  const cells = [...v.querySelectorAll('[role="gridcell"]')].map((c) => ({
    cell: c.dataset.cell, node: c.dataset.node || null, box: box(c),
    done: [...c.querySelectorAll('button.done, .done')].map(box),
  }));
  const moves = v.querySelector('.moves');
  return {cells, moves: moves ? box(moves) : null, ih: innerHeight};
}"""


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def mixed_grid():
    """The look grid's block of `g-health`, filled with very different squares: a long-titled Habit with a `Done` key,
    two Goals that are not broken down yet, a short Milestone, a short Habit; three positions stay empty."""
    data = look.look_grid()
    data["nodes"] = [
        n
        for n in data["nodes"]
        if n["id"]
        not in {
            "h-count",
            "h-target",
            "h-over",
            "h-plain",
            "h-rest",
            "h-wait",
            "m-ready",
            "m-plain",
            "s-ready",
            "s-open",
        }
    ]
    data["links"] = [
        x
        for x in data["links"]
        if x.get("from")
        not in {
            "h-count",
            "h-target",
            "h-over",
            "h-plain",
            "h-rest",
            "h-wait",
            "m-ready",
            "m-plain",
            "s-ready",
            "s-open",
        }
    ]
    data["nodes"] += [
        look._habit("h-long", LONG, True, False),
        look._habit("h-short", "Stretch", False, False),
        look._milestone("m-short", "Ten pages", False, False),
        {
            "role": "later",
            "id": "g-un-a",
            "type": "Goal",
            "title": "Learn to bake bread properly",
            "important": False,
            "urgent": False,
            "owner": "person",
            "test_of_done": "It is done when I say so.",
        },
        {
            "role": "later",
            "id": "g-un-b",
            "type": "Goal",
            "title": "Hosting",
            "important": False,
            "urgent": False,
            "owner": "person",
            "test_of_done": "It is done when I say so.",
        },
    ]
    placed = ["m-short", "h-short", "g-un-a", "g-un-b", "h-long"]
    data["links"] += [look._supports(n, "g-health", i + 1) for i, n in enumerate(placed)]
    return data


@pytest.fixture(scope="module")
def mixed_url(tmp_path_factory):
    with look.serve(tmp_path_factory.mktemp("blockmixed"), mixed_grid()) as url:
        yield url


@pytest.fixture(scope="module")
def plain_url(tmp_path_factory):
    with open(look.DEMO) as f:
        demo = json.load(f)
    with look.serve(tmp_path_factory.mktemp("blockplain"), demo) as url:
        yield url


def open_block(browser, url, viewport, goal):
    context, page = look.open_page(browser, url, viewport, "light")
    tap(page, page.locator(f'[data-view="overview"] [data-node="{goal}"]').first, viewport == "phone")
    at_view(page, "block")
    page.wait_for_function(
        "() => document.getAnimations().filter((a) => a.playState === 'running' && a.effect && a.effect.getComputedTiming().iterations !== Infinity).length === 0 && !document.querySelector('[aria-busy=\"true\"]')",
        polling="raf",
        timeout=4000,
    )
    return context, page


def sizes(d):
    return [(c["cell"], round(c["box"]["w"], 1), round(c["box"]["h"], 1)) for c in d["cells"]]


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_every_square_of_a_mixed_block_is_the_same_size(browser, mixed_url, viewport):
    context, page = open_block(browser, mixed_url, viewport, "g-health")
    try:
        d = page.evaluate(READ)
        assert len(d["cells"]) == 9, sizes(d)
        heights = {h for _, _, h in sizes(d)}
        widths = {w for _, w, _ in sizes(d)}
        assert max(heights) - min(heights) <= 1.0, f"the squares' heights differ: {sizes(d)}"
        assert max(widths) - min(widths) <= 1.0, f"the squares' widths differ: {sizes(d)}"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_done_key_in_a_mixed_block_is_wholly_inside_its_square_and_44_px_tall(browser, mixed_url, viewport):
    context, page = open_block(browser, mixed_url, viewport, "g-health")
    try:
        d = page.evaluate(READ)
        keys = [(c, k) for c in d["cells"] for k in c["done"]]
        assert keys, "the mixed block shows no Done key (the fixture lost its Habits)"
        for c, k in keys:
            b = c["box"]
            assert k["h"] >= 43.5, f"the Done key of {c['node']} is {k['h']:.0f} px tall"
            assert k["l"] >= b["l"] - 0.5 and k["r"] <= b["r"] + 0.5, f"the Done key of {c['node']} sticks out sideways"
            assert k["t"] >= b["t"] - 0.5 and k["b"] <= b["b"] + 0.5, (
                f"the Done key of {c['node']} {k} sticks out of its square {b}"
            )
    finally:
        context.close()


def test_the_bar_under_a_mixed_block_stays_on_the_phone_screen(browser, mixed_url):
    context, page = open_block(browser, mixed_url, "phone", "g-health")
    try:
        d = page.evaluate(READ)
        assert d["moves"], "the block has no bar of arrows"
        assert d["moves"]["b"] <= d["ih"] + 0.5, f"the bar ends at {d['moves']['b']:.0f} px, the screen at {d['ih']}"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_block_of_short_content_does_not_grow(browser, plain_url, viewport):
    # the demo's `g-health` holds nothing yet: nine squares with no long text, as small as a block gets (132 px at least, 137 px today for the Goal's own square)
    context, page = open_block(browser, plain_url, viewport, "g-health")
    try:
        d = page.evaluate(READ)
        assert len(d["cells"]) == 9
        too_tall = [x for x in sizes(d) if x[2] > 140]
        assert not too_tall, f"a short block grew: {too_tall}"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_block_of_short_content_has_equal_squares(browser, plain_url, viewport):
    context, page = open_block(browser, plain_url, viewport, "g-health")
    try:
        d = page.evaluate(READ)
        hs = [h for _, _, h in sizes(d)]
        ws = [w for _, w, _ in sizes(d)]
        assert max(hs) - min(hs) <= 1.0, f"unequal heights: {sizes(d)}"
        assert max(ws) - min(ws) <= 1.0, f"unequal widths: {sizes(d)}"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_demo_cooking_block_has_equal_squares_though_its_top_row_holds_keys(browser, plain_url, viewport):
    context, page = open_block(browser, plain_url, viewport, "g-meals")
    try:
        d = page.evaluate(READ)
        assert max(h for _, _, h in sizes(d)) - min(h for _, _, h in sizes(d)) <= 1.0, f"unequal heights: {sizes(d)}"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_overview_squares_are_still_square_and_equal(browser, plain_url, viewport):
    context, page = look.open_page(browser, plain_url, viewport, "light")
    try:
        boxes = page.eval_on_selector_all(
            '[data-view="overview"] [role="gridcell"]',
            "els => els.map(e => { const r = e.getBoundingClientRect(); return [r.width, r.height]; })",
        )
        assert len(boxes) == 81
        assert max(w for w, _ in boxes) - min(w for w, _ in boxes) <= 1.0
        assert max(h for _, h in boxes) - min(h for _, h in boxes) <= 1.0
        assert all(abs(w - h) <= 1.0 for w, h in boxes), "an overview square is not square"
    finally:
        context.close()
