"""Each kind of square has its own contour; a Milestone also has a folded corner; resting and parked squares look not pressable.
BROWSER TEST MACHINE ONLY. Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -p no:cacheprovider tests/browser/test_kind_contours.py

Contract (the contour is the square's `::after`):
  * Step: a solid border. Habit: a dashed border. Quest: a solid border plus a solid outline with a negative offset (a double line).
    Milestone: a solid border and exactly one `[data-mark="fold"]`, in the top right, about 28% of the square's side.
  * A Goal and an empty place draw no kind contour (a Goal keeps its inner line, an empty place its dotted outline).
  * Width: 1.5 px in the 9x9, 2 px on a tile of an opened 3x3.
  * A resting Habit is flush, draws its dashed contour in the resting line colour, shows the moon and offers no Done in its panel.
    A parked square draws its kind's contour at reduced opacity.
  * `--edge` against the face the page paints is at least 3:1.
  * Only a Habit's contour is dashed.
Every check runs at 390 and 1280 px, in light and dark.
"""

import os

import pytest
import support_look as look
from support_grid_pages import at_view, tap
from support_panel_and_notice_pages import open_panel_of

from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

SIDE = 0.28
WIDTH_9X9 = pytest.approx(1.25, abs=0.3)  # 1.5 px, which a screen of one device pixel per pixel draws as 1

AFTER = """(sel) => {
  const el = document.querySelector(sel);
  if (!el) return null;
  const a = getComputedStyle(el, '::after');
  const cs = getComputedStyle(el);
  return {
    type: el.dataset.type, content: a.content, display: a.display,
    border: {style: a.borderTopStyle, width: parseFloat(a.borderTopWidth), colour: a.borderTopColor},
    outline: {style: a.outlineStyle, width: parseFloat(a.outlineWidth), offset: parseFloat(a.outlineOffset), colour: a.outlineColor},
    opacity: Number(a.opacity), edge: cs.getPropertyValue('--edge').trim(), face: el.style.backgroundColor,
    h: cs.getPropertyValue('--h').trim(), cls: el.className,
    folds: el.querySelectorAll('[data-mark="fold"]').length,
  };
}"""

FOLD = """(sel) => {
  const el = document.querySelector(sel), f = el.querySelector('[data-mark="fold"]');
  const b = el.getBoundingClientRect(), r = f.getBoundingClientRect();
  return {side: b.width, w: r.width, h: r.height, right: b.right - r.right, top: r.top - b.top};
}"""


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with look.serve(tmp_path_factory.mktemp("contours"), look.look_grid(), record=look.record_look_day) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(params=look.COMBOS, ids=[f"{v}-{s}" for v, s in look.COMBOS])
def page(request, browser, base_url):
    viewport, scheme = request.param
    context, pg = look.open_page(browser, base_url, viewport, scheme)
    pg.scheme, pg.viewport_name = scheme, viewport
    try:
        yield pg
    finally:
        context.close()


def over(node_id):
    return f'[data-view="overview"] [role="gridcell"][data-node="{node_id}"]'


def after(page, sel):
    got = page.evaluate(AFTER, sel)
    assert got, f"no square for {sel}"
    return got


# one live square of each kind in the look fixture and the demo
HABIT, STEP, QUEST, MILESTONE = "h-count", "s-clean-out", "q-knife", "m-plain"


def test_a_habit_has_a_dashed_contour(page):
    for node in ("h-count", "h-plain", "h-target"):
        a = after(page, over(node))
        assert a["border"]["style"] == "dashed" and a["border"]["width"] == WIDTH_9X9, (node, a)
        assert a["outline"]["style"] == "none", (node, a)


def test_a_step_has_a_solid_contour(page):
    a = after(page, over(STEP))
    assert a["border"]["style"] == "solid" and a["border"]["width"] == WIDTH_9X9, a
    assert a["outline"]["style"] == "none", a


def test_a_quest_has_a_double_line(page):
    a = after(page, over(QUEST))
    assert a["border"]["style"] == "solid" and a["border"]["width"] > 0, a
    assert a["outline"]["style"] == "solid" and a["outline"]["width"] > 0 and a["outline"]["offset"] < 0, a


def test_a_milestone_has_a_solid_contour_and_one_folded_corner(page):
    for node in ("m-plain", "m-ready"):
        a = after(page, over(node))
        assert a["border"]["style"] == "solid" and a["border"]["width"] == WIDTH_9X9, (node, a)
        assert a["outline"]["style"] == "none", (node, a)
        assert a["folds"] == 1, (node, "exactly one fold", a["folds"])
        f = page.evaluate(FOLD, over(node))
        assert f["w"] == pytest.approx(f["side"] * SIDE, abs=1.5) and f["h"] == pytest.approx(
            f["side"] * SIDE, abs=1.5
        ), f
        assert f["right"] < 4 and abs(f["top"]) < 4, ("the fold sits in the top right", f)


def test_only_a_milestone_has_a_fold(page):
    count = page.evaluate(
        "() => [...document.querySelectorAll('[role=gridcell]')].filter(e => e.querySelector('[data-mark=fold]') && e.dataset.type !== 'milestone').length"
    )
    assert count == 0


def test_a_goal_and_an_empty_place_draw_no_kind_contour(page):
    goal = after(page, over("g-health"))
    assert goal["border"]["style"] == "solid"  # a Goal's own inner line is kept, never a kind's dashed or double one
    assert goal["outline"]["style"] == "none", goal
    assert goal["folds"] == 0
    page.evaluate("() => document.querySelector('[role=gridcell]:not([data-node])').setAttribute('data-probe', '1')")
    empty = page.evaluate(AFTER, "[role=gridcell][data-probe]")
    assert empty["content"] in ("none", "normal"), empty
    assert empty["outline"]["style"] == "none"


def test_only_the_habit_contour_is_dashed(page):
    bad = page.evaluate(
        """() => [...document.querySelectorAll('[role=gridcell][data-node]')]
          .filter(e => e.dataset.type !== 'habit' && getComputedStyle(e, '::after').borderTopStyle === 'dashed' || getComputedStyle(e).borderTopStyle === 'dashed' && e.dataset.type !== 'habit')
          .map(e => e.dataset.node)"""
    )
    assert not bad, bad


def test_the_contour_is_at_least_3_to_1_against_the_face(page):
    colour = mod("colour")
    seen = 0
    for node in ("h-count", "h-target", "h-over", "h-plain", "h-wait", "s-clean-out", "q-knife", "m-plain", "m-ready"):
        a = after(page, over(node))
        assert a["edge"].startswith("#"), (node, "--edge is set on the square", a["edge"])
        face = look.rgb_of(a["face"])
        face_hex = "#{:02X}{:02X}{:02X}".format(*face)
        assert colour.contrast(a["edge"], face_hex) >= 3.0, (node, a["edge"], face_hex)
        seen += 1
    assert seen == 9


def test_a_resting_habit_is_flush_dashed_in_the_resting_line_and_shows_the_moon(page):
    a = after(page, over("h-rest"))
    assert a["h"] == "0px", a
    assert a["border"]["style"] == "dashed" and a["border"]["width"] > 0, a
    line = page.evaluate(
        "() => getComputedStyle(document.documentElement).getPropertyValue('--square-resting-line').trim()"
    )
    want = tuple(int(line[i : i + 2], 16) for i in (1, 3, 5))
    assert look.rgb_of(a["border"]["colour"]) == want, (a["border"]["colour"], line)
    assert page.evaluate(
        "(sel) => { const el = document.querySelector(sel); return [...el.querySelectorAll('svg')].some(s => s.closest('.mk') === null) }",
        over("h-rest"),
    )
    own = page.evaluate("async () => { const m = await import('/static/js/icons.js'); return m.ICONS.moon; }")
    paths = page.evaluate(
        "(sel) => [...document.querySelector(sel).querySelectorAll('svg path')].map(p => p.getAttribute('d'))",
        over("h-rest"),
    )
    assert any(f' d="{d}"' in own for d in paths), "the resting square shows the moon"
    open_panel_of(page, over("h-rest"), page.viewport_name == "phone")
    words = page.eval_on_selector_all('[role="dialog"] button', "els => els.map(e => e.textContent.trim())")
    assert "Done" not in words, words


def test_a_parked_square_shows_its_kind_contour_at_reduced_opacity(page):
    a = after(page, over("g-guests"))
    assert a["h"] == "0px" and a["border"]["style"] == "solid", a  # a parked Goal keeps its own inner line
    # The fixture has no parked Habit, so paint one with the page's own paintSquare on a throw-away square inside the board.
    got = page.evaluate(
        """async () => {
          const m = await import('/static/js/square.js');
          const board = document.querySelector('.board');
          const out = {};
          for (const type of ['habit', 'step', 'quest', 'milestone']) {
            const el = document.createElement('div');
            board.append(el);
            m.paintSquare(el, {type, state: 'parked', title: 'Probe', priority: 'n', level: 0, target: 1, done_today: 0, badge: '0/1', owner: 'person'}, m.readTheme(), false, true);
            const a = getComputedStyle(el, '::after');
            out[type] = {style: a.borderTopStyle, opacity: Number(a.opacity), h: el.style.getPropertyValue('--h')};
            el.remove();
          }
          return out;
        }"""
    )
    for kind, want in {"habit": "dashed", "step": "solid", "quest": "solid", "milestone": "solid"}.items():
        assert got[kind]["style"] == want and got[kind]["opacity"] == pytest.approx(0.5, abs=0.01), (kind, got[kind])


def open_block(page, goal="g-health"):
    tap(page, page.locator(f'[data-view="overview"] [data-node="{goal}"]').first, page.viewport_name == "phone")
    at_view(page, "block")
    page.wait_for_function(
        "() => document.getAnimations().filter((a) => a.playState === 'running' && a.effect && a.effect.getComputedTiming().iterations !== Infinity).length === 0 && !document.querySelector('[aria-busy=\"true\"]')",
        polling="raf",
        timeout=4000,
    )


def test_a_tile_of_an_opened_3x3_has_a_2px_contour_and_a_milestone_its_fold(page):
    open_block(page)
    tiles = page.evaluate(
        """() => [...document.querySelectorAll('[data-view="block"] [role=gridcell][data-type]')]
          .filter(e => ['habit','step','quest','milestone'].includes(e.dataset.type) && !e.classList.contains('resting') && !e.classList.contains('parked'))
          .map(e => { const a = getComputedStyle(e, '::after'); return {node: e.dataset.node, type: e.dataset.type, w: parseFloat(a.borderTopWidth), style: a.borderTopStyle,
              fold: getComputedStyle(e, '::before').content !== 'none' ? parseFloat(getComputedStyle(e, '::before').width) / Math.min(e.getBoundingClientRect().width * 0.28, 22) : 0}; })"""
    )
    kinds = {t["type"] for t in tiles}
    assert {"habit", "milestone"} <= kinds, tiles
    for t in tiles:
        assert t["w"] == pytest.approx(2 if t["type"] != "quest" else 1.5, abs=0.5), t
        assert t["style"] == ("dashed" if t["type"] == "habit" else "solid"), t
        assert (t["fold"] == pytest.approx(1, abs=0.05)) if t["type"] == "milestone" else t["fold"] == 0, t


def test_the_contour_drops_with_the_face_when_a_square_is_pressed(page):
    sel = over("h-count")
    read = "(sel) => getComputedStyle(document.querySelector(sel), '::after').transform"
    rest = page.evaluate(read, sel)
    assert rest not in ("none", "matrix(1, 0, 0, 1, 0, 0)"), ("the contour rides the face's lift", rest)
    page.locator(sel).first.scroll_into_view_if_needed()
    box = page.locator(sel).first.bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    try:
        page.wait_for_function(
            "(sel) => ['none', 'matrix(1, 0, 0, 1, 0, 0)'].includes(getComputedStyle(document.querySelector(sel), '::after').transform)",
            arg=sel,
            timeout=2000,
        )
    finally:
        page.mouse.up()
