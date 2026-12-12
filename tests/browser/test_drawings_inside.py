"""What is drawn inside a square, in the two styles the person chooses in Settings ("Drawings in the squares").
BROWSER TEST MACHINE ONLY. Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_drawings_inside.py

Contract (derived from the lane brief):
  * Plain (the default, nothing stored; an old stored "plain" reads as Plain): a Habit, Step, Quest or Milestone square keeps the icon of its kind at every count (nothing done, part way,
    done): never the kind's own drawing and never a `.pf` or a progress drawing. A Goal keeps its icon (the bold drawing of its name).
  * Illustrated (`localStorage["intendora-drawings"] = "illustrated"`): those four kinds carry a glyph that shows the progress, and no `.pf`:
    a Habit's loop arc is done/target of 100, a Quest of four steps at two of four has two solid stairs, a Milestone's pennant is higher at
    done than at nothing done. A Goal's icon is the duotone drawing of the same name.
  * Choosing in Settings switches every square at once, without a reload; the choice survives a reload; while Plain is in use the page
    never asks for the duotone file.
"""

import copy
import os
import re

import pytest
from support_look import COMBOS, VIEWPORTS, look_grid, person_done, projection, rgb_of, serve
from support_panel_and_notice_pages import open_panel_of, press_key

from conftest import mod  # noqa: F401  (conftest puts the service's modules on the path)

BROWSER = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: browser test machine only (INTENDORA_BROWSER=1)"
)
pytestmark = [pytest.mark.browser, BROWSER]

PICKED = {"g-meals": "cooking-pot", "g-health": "stethoscope"}
CELL = '[role="gridcell"][data-node="{}"]'


def grid():
    data = look_grid(PICKED)
    data = copy.deepcopy(data)
    for node in data["nodes"]:
        if node["id"] == "q-knife":
            node["daily_target"] = 4  # a Quest at two of four
    return data


def record(url):
    person_done(url, "h-count", "dr-1")
    person_done(url, "q-knife", "dr-2")
    person_done(url, "q-knife", "dr-3")


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    from support_look import CLOCK

    with serve(tmp_path_factory.mktemp("drawings"), grid(), CLOCK, record) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def open_with(browser, url, viewport, scheme, drawings=None, requests=None):
    """A page on /app with the drawing style stored before any script runs (None = nothing stored)."""
    w, h = viewport if isinstance(viewport, tuple) else VIEWPORTS[viewport]
    context = browser.new_context(
        viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=viewport == "phone"
    )
    if drawings:
        context.add_init_script(f"localStorage.setItem('intendora-drawings', '{drawings}')")
    page = context.new_page()
    if requests is not None:
        page.on("request", lambda r: requests.append(r.url))
    page.goto(url + "/app", wait_until="load", timeout=15000)
    page.wait_for_function("() => document.querySelectorAll('[role=gridcell]').length >= 81", timeout=15000)
    page.wait_for_selector(CELL.format("h-count"))
    return context, page


def luminance(rgb):
    def lin(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def own_svgs(page, node_id):
    return page.locator(CELL.format(node_id)).first.locator(":scope > svg")


def duotone(page, name):
    return page.evaluate("async (n) => (await import('/static/js/icons-duotone.js')).ICONS[n]", name)


def bold(page, name):
    return page.evaluate("async (n) => (await import('/static/js/icons.js')).ICONS[n]", name)


def parsed(page, markup):
    """The markup as the browser serialises it, so two spellings of one drawing compare equal."""
    return page.evaluate(
        "(m) => { const d = document.createElement('div'); d.innerHTML = '<svg>' + m + '</svg>'; return d.firstChild.innerHTML; }",
        markup,
    )


def goal_square(page, node_id):
    """The first square of a Goal that is not the centre one, so a pillar's own icon."""
    return page.locator(f"{CELL.format(node_id)}:not(.main)").first


# ============================================================ Plain, the default
@pytest.mark.parametrize("viewport,scheme", COMBOS)
def test_plain_keeps_the_icon_of_its_kind_at_every_count(browser, base_url, viewport, scheme):
    """A task square shows ONE drawing in Plain: its kind's icon, the same at nothing done, part way and done. Progress is the colour, the height and the count, never a different drawing."""
    context, page = open_with(browser, base_url, viewport, scheme)
    try:
        assert page.evaluate("document.documentElement.dataset.drawings") == "fill"
        for node_id in ("h-count", "h-target", "h-plain", "q-knife", "m-plain"):
            assert own_svgs(page, node_id).count() == 1, f"{node_id}: one drawing in Plain"
        assert page.locator(".pf").count() == 0, "no darker lower half anywhere"
        for node_id in ("h-count", "q-knife", "h-plain", "h-target", "m-plain", "h-over"):
            cell = page.locator(CELL.format(node_id)).first
            assert cell.locator("[data-arc]").count() == 0, f"{node_id}: no closing drawing in Plain"
            assert cell.locator("[data-step]").count() == 0, f"{node_id}: no stairs drawing in Plain"
        assert page.locator(CELL.format("h-count")).first.locator("svg").first.evaluate(
            "e => e.outerHTML"
        ) == page.locator(CELL.format("h-plain")).first.locator("svg").first.evaluate("e => e.outerHTML"), (
            "a Habit at 1 of 3 shows the same icon as a Habit at nothing done"
        )
    finally:
        context.close()


@pytest.mark.parametrize("viewport,scheme", COMBOS)
def test_plain_keeps_the_goal_icons(browser, base_url, viewport, scheme):
    context, page = open_with(browser, base_url, viewport, scheme)
    try:
        want = bold(page, "cooking-pot")
        got = goal_square(page, "g-meals").locator(":scope > svg").first.inner_html()
        assert got == parsed(page, want)
        centre = page.locator('[role="gridcell"].main').first.locator(":scope > svg").first.inner_html()
        assert centre == parsed(page, bold(page, "target"))
    finally:
        context.close()


def test_plain_never_asks_for_the_duotone_file(browser, base_url):
    asked = []
    context, page = open_with(browser, base_url, "desktop", "light", requests=asked)
    try:
        page.wait_for_timeout(500)
        assert not [u for u in asked if "icons-duotone" in u], asked
    finally:
        context.close()


# ============================================================ Illustrated
@pytest.mark.parametrize("viewport,scheme", COMBOS)
def test_illustrated_draws_a_glyph_of_each_kind_that_shows_the_progress(browser, base_url, viewport, scheme):
    context, page = open_with(browser, base_url, viewport, scheme, drawings="illustrated")
    try:
        assert page.evaluate("document.documentElement.dataset.drawings") == "illustrated"
        for node_id in ("h-count", "q-knife", "m-plain"):
            assert own_svgs(page, node_id).count() == 1, node_id
            assert page.locator(CELL.format(node_id)).first.locator(".pf").count() == 0, "no fill in Illustrated"
        arc = page.locator(CELL.format("h-count")).first.locator("[data-arc]")
        assert abs(float(arc.get_attribute("data-arc")) - 100 / 3) <= 0.5, "1 of 3 is 33 of 100"
        assert page.locator(CELL.format("h-plain")).first.locator("[data-arc]").get_attribute("data-arc") == "0"
        steps = page.locator(CELL.format("q-knife")).first.locator("rect")
        assert steps.count() == 4
        assert page.locator(CELL.format("q-knife")).first.locator('rect[data-step="solid"]').count() == 2
        assert own_svgs(page, "s-open").count() <= 1
        pennant = page.locator(CELL.format("m-plain")).first.locator("[data-y]")
        assert float(pennant.get_attribute("data-y")) == 14, "nothing done: the flag is low"
    finally:
        context.close()


def test_a_milestone_flag_is_higher_when_it_is_done(browser, base_url):
    context, page = open_with(browser, base_url, "desktop", "light", drawings="illustrated")
    try:
        low = float(page.locator(CELL.format("m-plain")).first.locator("[data-y]").get_attribute("data-y"))
        person_done(base_url, "m-plain", "dr-flag")
        page.reload(wait_until="load")
        page.wait_for_selector(CELL.format("m-plain"))
        high = float(page.locator(CELL.format("m-plain")).first.locator("[data-y]").get_attribute("data-y"))
        assert high < low, (high, low)  # a smaller y is higher on the square
    finally:
        context.close()


@pytest.mark.parametrize("viewport,scheme", COMBOS)
def test_illustrated_pillars_are_the_duotone_drawing_of_the_same_name(browser, base_url, viewport, scheme):
    context, page = open_with(browser, base_url, viewport, scheme, drawings="illustrated")
    try:
        want = parsed(page, duotone(page, "cooking-pot"))
        assert want != parsed(page, bold(page, "cooking-pot")) and 'opacity="0.2"' in want
        sq = goal_square(page, "g-meals").locator(":scope > svg").first
        page.wait_for_function(
            '([id, w]) => document.querySelector(`[role=gridcell][data-node="${id}"]:not(.main) > svg`).innerHTML === w',
            arg=["g-meals", want],
            timeout=10000,
        )
        assert sq.inner_html() == want
        centre = page.locator('[role="gridcell"].main').first.locator(":scope > svg").first.inner_html()
        assert centre == parsed(page, duotone(page, "target"))
    finally:
        context.close()


# ============================================================ the setting
def open_settings(page):
    page.locator("#menu-button").click()
    page.get_by_role("button", name="Settings", exact=True).or_(
        page.get_by_role("menuitem", name="Settings", exact=True)
    ).first.click()
    key = page.get_by_role("button", name="Drawings in the squares")
    key.wait_for(timeout=15000)
    return key


def choose(page, label):
    open_settings(page).click()
    page.get_by_role("radio", name=label, exact=True).click()


def test_choosing_in_settings_switches_every_square_without_a_reload_and_survives_a_reload(browser, base_url):
    context, page = open_with(browser, base_url, "desktop", "light")
    try:
        marker = page.evaluate("window.__same = 'yes'")
        key = open_settings(page)
        box = key.bounding_box()
        assert box["height"] >= 44, "the row is at least 44 px tall"
        assert "Plain" in key.inner_text()
        key.click()
        page.get_by_role("radio", name="Illustrated", exact=True).click()
        assert page.evaluate("window.__same") == "yes", "no reload"
        assert page.evaluate("localStorage.getItem('intendora-drawings')") == "illustrated"
        assert page.evaluate("document.documentElement.dataset.drawings") == "illustrated"
        page.wait_for_function(
            "() => [...document.querySelectorAll('button')].some(b => /Drawings in the squares\\s*Illustrated/.test(b.innerText))",
            timeout=10000,
        )
        page.get_by_role("button", name="Back", exact=True).first.click()
        page.wait_for_selector(CELL.format("h-count"))
        assert own_svgs(page, "h-count").count() == 1 and page.locator(".pf").count() == 0
        page.reload(wait_until="load")
        page.wait_for_selector(CELL.format("h-count"))
        assert page.evaluate("document.documentElement.dataset.drawings") == "illustrated"
        assert page.locator(CELL.format("h-count")).first.locator("[data-arc]").count() == 1
        choose(page, "Plain")
        page.get_by_role("button", name="Back", exact=True).first.click()
        page.wait_for_selector(CELL.format("h-count"))
        assert own_svgs(page, "h-count").count() == 1 and page.locator(".pf").count() == 0
        assert marker is not None
    finally:
        context.close()


def test_the_goal_picker_draws_its_icons_in_the_style_in_use(browser, base_url):
    context, page = open_with(browser, base_url, "desktop", "light", drawings="illustrated")
    try:
        proj = projection(page)
        assert proj  # the page holds its day
        page.wait_for_function("async () => !!(await import('/static/js/icons-duotone.js')).ICONS.heart", timeout=10000)
        open_panel_of(page, '[data-view="overview"] [data-node="g-meals"]', False)
        press_key(page, "colour_icon", False)
        icon = page.locator('.cip-icon[data-icon="heart"]').first
        icon.wait_for(timeout=10000)
        assert icon.locator("svg").inner_html() == parsed(page, duotone(page, "heart"))
    finally:
        context.close()


# ============================================================ the five styles, probed square by square (the sheets' ideas)
STYLES = ("fill", "dots", "ring", "bars", "illustrated")
KINDS = ("habit", "step", "quest", "milestone")
COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(")

PROBE = """
async ({style, type, done, target, size}) => {
  const sqm = await import('/static/js/square.js');
  document.documentElement.dataset.drawings = style;
  await sqm.loadDrawings();
  const theme = sqm.readTheme();
  document.querySelector('[data-probe]')?.remove();
  const host = document.createElement('div');
  host.dataset.probe = '1';
  for (const [k, v] of [['position', 'fixed'], ['left', '20px'], ['top', '20px'], ['width', size + 'px'], ['height', size + 'px'], ['z-index', '99999']]) host.style.setProperty(k, v);
  const sq = document.createElement('div');
  const node = {node_id: 'probe', type, state: 'active', priority: 'i', level: 1, done_today: done, target, label: done + '/' + target, badge: done + '/' + target, title: 'Probe', owner: 'person'};
  sqm.paintSquare(sq, node, theme, false, true);
  sq.style.setProperty('width', '100%');
  sq.style.setProperty('height', '100%');
  host.append(sq);
  document.body.append(host);
  const rect = (e) => { const r = e.getBoundingClientRect(); return {x: r.x, y: r.y, w: r.width, h: r.height}; };
  const out = {box: rect(sq), face: getComputedStyle(sq).backgroundColor, check: [...sq.querySelectorAll(':scope > .mk-check')].some((c) => getComputedStyle(c).display !== 'none')};
  const pf = sq.querySelector(':scope > .pf');
  out.pf = pf ? rect(pf) : null;
  const pd = sq.querySelector(':scope > .pd');
  if (pd) {
    out.pd = {style: pd.dataset.style, markup: pd.outerHTML, colour: getComputedStyle(pd).color, rect: rect(pd),
      dots: [...pd.querySelectorAll('[data-dot]')].map((d) => d.dataset.on === '1'),
      bars: [...pd.querySelectorAll('[data-bar]')].map((d) => d.dataset.on === '1'),
      arc: pd.querySelector('[data-arc]')?.getAttribute('data-arc') ?? null};
  }
  const g = sq.querySelector(':scope > svg');
  if (g) {
    out.g = {markup: g.outerHTML, colour: getComputedStyle(g).color, rect: rect(g),
      arc: g.querySelector('[data-arc]')?.getAttribute('data-arc') ?? null,
      solid: g.querySelectorAll('[data-step="solid"]').length, steps: g.querySelectorAll('[data-step]').length,
      segOn: g.querySelectorAll('[data-seg="on"]').length, segs: g.querySelectorAll('[data-seg]').length,
      y: g.querySelector('[data-y]')?.getAttribute('data-y') ?? null, star: g.querySelector('[data-star]')?.getAttribute('data-star') ?? null};
  }
  return out;
}
"""


def probe(page, style, kind, done, target, size):
    return page.evaluate(PROBE, {"style": style, "type": kind, "done": done, "target": target, "size": size})


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _leaves_the_square(where, m):
    inside = m["pf"] or (m.get("pd") or {}).get("rect") or (m.get("g") or {}).get("rect")
    if not inside:
        return []
    box = m["box"]
    if (
        inside["x"] >= box["x"] - 1
        and inside["y"] >= box["y"] - 1
        and inside["x"] + inside["w"] <= box["x"] + box["w"] + 1
        and inside["y"] + inside["h"] <= box["y"] + box["h"] + 1
    ):
        return []
    return [f"{where}: the drawing leaves the square"]


def _glyph_shape_faults(where, kind, done, target, p, g):
    """The glyph of one kind shows the share done."""
    if kind == "habit":
        want = 100 * p
        if g["arc"] is None or abs(float(g["arc"].split()[0]) - want) > 1:
            return [f"{where}: loop arc {g['arc']} want {want:.1f}"]
    elif kind == "step":
        if g["segs"] < 3 or abs(g["segOn"] / g["segs"] - p) > 1 / g["segs"] + 1e-9:
            return [f"{where}: ring segments {g['segOn']}/{g['segs']} want {p:.2f}"]
    elif kind == "quest":
        bad = []
        if g["steps"] < 2 or abs(g["solid"] - p * g["steps"]) > 1:
            bad.append(f"{where}: stairs {g['solid']}/{g['steps']} want {p:.2f}")
        if (g["star"] == "on") != (done >= target):
            bad.append(f"{where}: the star is {g['star']}")
        return bad
    elif g["y"] is None or abs(float(g["y"]) - (14 - 9 * p)) > 0.2:
        return [f"{where}: flag y {g['y']} want {14 - 9 * p:.1f}"]
    return []


def _glyph_whole_faults(where, kind, g, m):
    """At done the glyph is whole and no check is drawn over it."""
    whole = {
        "habit": g["arc"] is not None and float(g["arc"].split()[0]) >= 99,
        "step": g["segs"] and g["segOn"] == g["segs"],
        "quest": g["steps"] and g["solid"] == g["steps"] and g["star"] == "on",
        "milestone": g["y"] is not None and float(g["y"]) <= 5.2,
    }[kind]
    bad = [] if whole else [f"{where}: the glyph is not whole at done"]
    if m["check"]:
        bad.append(f"{where}: a check is drawn over the whole glyph")
    return bad


def _glyph_faults(where, kind, done, target, p, m):
    """(faults, marks, colour, rect) of a square drawn as a glyph; marks is None when there is no glyph to go on with."""
    g = m.get("g")
    if not g:
        return [f"{where}: no glyph"], None, None, None
    bad = []
    if m["pf"] or m.get("pd"):
        bad.append(f"{where}: a fill or a progress drawing beside the glyph")
    bad += _glyph_shape_faults(where, kind, done, target, p, g)
    if done >= target:
        bad += _glyph_whole_faults(where, kind, g, m)
    share = g["rect"]["w"] / m["box"]["w"]
    if not 0.58 <= share <= 0.68:
        bad.append(f"{where}: the glyph is {share:.2f} of the face, want 0.60 to 0.66")
    return bad, [g["markup"]], g["colour"], g["rect"]


def _count_faults(where, effective, pd, done, target, p):
    """The drawing's own count (dots, bars, or the ring's arc) shows the share done."""
    if effective == "dots":
        if len(pd["dots"]) != target or sum(pd["dots"]) != min(done, target):
            return [f"{where}: dots {sum(pd['dots'])}/{len(pd['dots'])}"]
    elif effective == "bars":
        if len(pd["bars"]) != target or sum(pd["bars"]) != min(done, target):
            return [f"{where}: bars {sum(pd['bars'])}/{len(pd['bars'])}"]
    elif pd["arc"] is None or abs(float(pd["arc"].split()[0]) - 100 * min(p, 1)) > 1:
        return [f"{where}: ring {pd['arc']} want {100 * p:.1f}"]
    return []


def _progress_faults(where, style, done, target, p, m):
    """(faults, marks, colour, rect) of a square drawn as a progress drawing; marks is None when the checks end here."""
    pd = m.get("pd")
    marks_style = style in ("dots", "ring", "bars") and not (style != "ring" and target > 5)
    live = (0 <= done <= target) if marks_style else (0 < done < target)
    bad = []
    if not live:
        if m["pf"] or pd or (marks_style and m.get("g")):
            bad.append(f"{where}: a drawing at nothing done or at done")
        if done >= target and not m["check"]:
            bad.append(f"{where}: no check at done")
        return bad, None, None, None
    if marks_style and done >= target and not m["check"]:
        bad.append(f"{where}: no check beside the whole drawing")
    effective = "fill" if style in ("dots", "bars") and target > 5 else style
    if effective == "fill":
        g = m.get("g") or {}
        if (
            m["pf"]
            or m.get("pd")
            or g.get("arc") is not None
            or g.get("steps")
            or g.get("segs")
            or g.get("y") is not None
        ):
            bad.append(
                f"{where}: Plain draws the icon of its kind at every count, never a fill, a progress drawing or the kind's own drawing"
            )
        return bad, None, None, None
    if not pd or pd["style"] != effective:
        return bad + [f"{where}: no {effective} drawing"], None, None, None
    if m["pf"]:
        bad.append(f"{where}: a fill beside the {effective} drawing")
    bad += _count_faults(where, effective, pd, done, target, p)
    return bad, [pd["markup"]], pd["colour"], pd["rect"]


def _look_faults(where, glyph_mode, marks, colour, rect, m, size):
    """The drawing types no colour, is the right share of the face, reads against it and is not too small."""
    bad = [f"{where}: a colour typed in the drawing" for markup in marks if COLOUR.search(markup)]
    face = rgb_of(m["face"])
    shown = (
        rgb_of(colour)
        if glyph_mode
        else tuple(round(0.85 * c + 0.15 * f) for c, f in zip(rgb_of(colour), face, strict=False))
    )
    if not glyph_mode and abs(rect["w"] / m["box"]["w"] - 0.5) > 0.04:
        bad.append(f"{where}: the drawing is {rect['w'] / m['box']['w']:.2f} of the face wide, want half")
    if contrast(shown, face) < 3:
        bad.append(f"{where}: drawing {colour} on {m['face']} is under 3:1")
    if rect["w"] < 0.4 * size or rect["h"] < 0.4 * size:
        bad.append(f"{where}: the drawing is too small ({rect['w']:.0f} x {rect['h']:.0f})")
    return bad


def check_probe(style, kind, done, target, size, m):
    """The faults of one square, as strings (empty = right)."""
    p = done / target
    where = f"{style}/{kind} {done}of{target} @{size}"
    bad = _leaves_the_square(where, m)
    glyph_mode = style == "illustrated"
    if glyph_mode:
        found, marks, colour, rect = _glyph_faults(where, kind, done, target, p, m)
    else:
        found, marks, colour, rect = _progress_faults(where, style, done, target, p, m)
    bad += found
    if marks is None:
        return bad
    return bad + _look_faults(where, glyph_mode, marks, colour, rect, m, size)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_every_style_draws_every_kind_at_every_count_at_both_sizes(browser, base_url, scheme):
    context, page = open_with(browser, base_url, "desktop", scheme)
    try:
        bad = []
        for style in STYLES:
            for kind in KINDS:
                for size in (37, 120):
                    for done in (0, 1, 2, 3):
                        bad += check_probe(style, kind, done, 3, size, probe(page, style, kind, done, 3, size))
        assert not bad, "\n".join(bad[:40])
    finally:
        context.close()


def test_dots_and_bars_beyond_five_fall_back_to_the_fill(browser, base_url):
    context, page = open_with(browser, base_url, "desktop", "light")
    try:
        for style in ("dots", "bars"):
            assert not check_probe(style, "habit", 4, 8, 120, probe(page, style, "habit", 4, 8, 120))
            assert not check_probe(style, "habit", 2, 5, 120, probe(page, style, "habit", 2, 5, 120))
    finally:
        context.close()


# ============================================================ the board: each style paints the real squares and never covers a title
@pytest.mark.parametrize("size", ["desktop", (1440, 900)], ids=["1280", "1440"])
@pytest.mark.parametrize("style", STYLES)
def test_a_board_in_each_style_never_draws_over_a_title(browser, base_url, style, size):
    """Under the icon line (ICON_LINE_PX) a square is its face, contour and one icon (no title, no mark); at the line and above it a drawing never crosses a title."""
    context, page = open_with(browser, base_url, size, "light", drawings=style)
    try:
        small = page.evaluate("document.querySelector('.board').hasAttribute('data-small')")
        titles = page.evaluate(
            "[...document.querySelectorAll('.board .sq-name')].filter((e) => e.getBoundingClientRect().width > 0 && getComputedStyle(e).display !== 'none').length"
        )
        assert (titles == 0) == small, f"small={small} but {titles} titles are shown"
        tight = page.evaluate("document.querySelector('.board').hasAttribute('data-tight')")
        drawn = page.evaluate(
            "[...document.querySelectorAll('.board .sq:has(> .sq-name)')].filter((e) => [...e.querySelectorAll(':scope > .pd, :scope > svg.kg')].some((d) => getComputedStyle(d).display !== 'none')).length"
        )
        assert not (tight and not small and drawn), f"{drawn} squares draw beside a title with no room for it"
        overflow = page.evaluate(
            "[...document.querySelectorAll('.board .sq:has(> .sq-name)')].filter((e) => { const b = e.getBoundingClientRect(); const n = e.querySelector(':scope > .sq-name').getBoundingClientRect(); return n.width > 0 && (n.bottom > b.bottom + 1 || n.top < b.top - 1); }).map((e) => e.dataset.node)"
        )
        assert overflow == [], f"titles leave their squares: {overflow}"
        assert page.evaluate("document.documentElement.dataset.drawings") == style
        got = page.evaluate(
            """() => [...document.querySelectorAll('.board .sq')].map((sq) => {
              const name = sq.querySelector(':scope > .sq-name');
              const draw = sq.querySelector(':scope > .pd') || sq.querySelector(':scope > svg:not(.mk svg)');
              if (!name || !draw || sq.querySelector(':scope > .pf')) return null;
              const a = name.getBoundingClientRect(), b = draw.getBoundingClientRect();
              const hit = !(b.right <= a.left + 1 || b.left >= a.right - 1 || b.bottom <= a.top + 1 || b.top >= a.bottom - 1);
              return hit ? sq.dataset.node : null;
            }).filter(Boolean)"""
        )
        assert got == [], got
        want = {
            "fill": "svg:not(:has([data-arc]))",
            "dots": '.pd[data-style="dots"]',
            "ring": '.pd[data-style="ring"]',
            "bars": '.pd[data-style="bars"]',
            "illustrated": "svg [data-arc]",
        }[style]
        assert page.locator(CELL.format("h-count")).first.locator(want).count() >= 1
        count = page.locator(CELL.format("h-count")).first.locator(".mk-count")
        assert count.is_visible() == (style in ("fill", "ring") and not small), (
            f"{style}: the corner count shows only in Plain and Ring, and not under the icon line"
        )
    finally:
        context.close()


def test_an_old_stored_plain_reads_as_fill(browser, base_url):
    context, page = open_with(browser, base_url, "desktop", "light", drawings="plain")
    try:
        assert page.evaluate("document.documentElement.dataset.drawings") == "fill"
        assert page.locator(CELL.format("h-count")).first.locator("[data-arc]").count() == 0, (
            "Plain keeps the icon of the kind at 1 of 3"
        )
        key = open_settings(page)
        assert "Plain" in key.inner_text()
    finally:
        context.close()


def test_settings_offers_five_choices_each_with_a_live_sample_and_each_repaints_without_a_reload(browser, base_url):
    context, page = open_with(browser, base_url, "desktop", "light")
    try:
        page.evaluate("window.__same = 'yes'")
        open_settings(page).click()
        labels = [r.inner_text().strip() for r in page.get_by_role("radio").all()]
        assert labels == ["Plain", "Dots", "Ring", "Bars", "Illustrated"], labels
        radios = page.get_by_role("radio").all()
        widths = {round(r.bounding_box()["width"]) for r in radios}
        assert max(widths) - min(widths) <= 1, f"equal-width keys: {widths}"
        for r in radios:
            assert r.locator(".sq").count() == 1, "each choice shows a small live sample square"
            sample, key = r.locator(".sq").bounding_box(), r.bounding_box()
            assert abs(sample["width"] - 28) <= 1 and abs(sample["height"] - 28) <= 1, sample
            assert (
                sample["x"] >= key["x"]
                and sample["y"] >= key["y"]
                and sample["x"] + sample["width"] <= key["x"] + key["width"]
                and sample["y"] + sample["height"] <= key["y"] + key["height"]
            ), (sample, key)
            assert abs((sample["y"] + sample["height"] / 2) - (key["y"] + key["height"] / 2)) <= 1.5, (
                "centred in its key"
            )
            text = r.evaluate(
                "e => { const r = document.createRange(); r.selectNodeContents([...e.childNodes].find(n => n.nodeType === 3)); const b = r.getBoundingClientRect(); return [b.x, b.width]; }"
            )
            assert abs(text[0] - (sample["x"] + sample["width"]) - 12) <= 2, "12 px from the label"
        page.keyboard.press("Escape")
        for label, style in (
            ("Dots", "dots"),
            ("Ring", "ring"),
            ("Bars", "bars"),
            ("Illustrated", "illustrated"),
            ("Plain", "fill"),
        ):
            choose(page, label)
            assert page.evaluate("window.__same") == "yes", "no reload"
            assert page.evaluate("localStorage.getItem('intendora-drawings')") == style
            assert page.evaluate("document.documentElement.dataset.drawings") == style
            page.get_by_role("button", name="Back", exact=True).first.click()
            page.wait_for_selector(CELL.format("h-count"))
            page.wait_for_function(
                """([style]) => {
                  const sq = document.querySelector('[role=gridcell][data-node="h-count"]');
                  const q = document.querySelector('[role=gridcell][data-node="q-knife"]');
                  const want = {fill: 'svg', dots: '.pd[data-style=dots]', ring: '.pd[data-style=ring]', bars: '.pd[data-style=bars]', illustrated: 'svg [data-arc]'}[style];
                  if (style === 'fill') return !!sq.querySelector(want) && !sq.querySelector('[data-arc]') && !!q.querySelector(want) && !q.querySelector('[data-step]');
                  return !!sq.querySelector(want) && !!q.querySelector(style === 'illustrated' ? '[data-step]' : want);
                }""",
                arg=[style],
                timeout=10000,
            )
            open_settings(page)
        assert page.evaluate("window.__same") == "yes"
    finally:
        context.close()


# ============================================================ small squares (under 40 px) show no progress drawing
SMALL_PROBE = """
async ({style}) => {
  const sqm = await import('/static/js/square.js');
  document.documentElement.dataset.drawings = style;
  await sqm.loadDrawings();
  const theme = sqm.readTheme();
  document.querySelector('[data-small]')?.remove();
  const host = document.createElement('div');
  host.dataset.small = '1';
  host.className = 'who';
  host.style.setProperty('position', 'fixed');
  host.style.setProperty('left', '10px');
  host.style.setProperty('top', '10px');
  const seen = [];
  for (const [cls, type] of [['mini', 'habit'], ['wc-sq', 'habit'], ['mini', 'quest'], ['wc-sq', 'milestone'], ['mini', 'step']]) {
    const sq = document.createElement('div');
    sqm.paintSquare(sq, {node_id: 'p', type, state: 'active', priority: 'i', level: 1, done_today: 1, target: 3, label: '1/3', badge: '1/3', title: 'P', owner: 'person'}, theme, false, true);
    sq.classList.add(cls);
    host.append(sq);
  }
  document.body.append(host);
  const shown = (e) => { const r = e.getBoundingClientRect(); return getComputedStyle(e).display !== 'none' && r.width > 0 && r.height > 0; };
  return [...host.children].map((sq) => ({cls: sq.className, w: sq.getBoundingClientRect().width,
    drawings: [...sq.querySelectorAll(':scope > .pf, :scope > .pd, :scope > svg.kg')].filter(shown).length}));
}
"""


@pytest.mark.parametrize("style", STYLES)
def test_a_small_square_draws_no_progress(browser, base_url, style):
    context, page = open_with(browser, base_url, "desktop", "light")
    try:
        got = page.evaluate(SMALL_PROBE, {"style": style})
        assert all(g["w"] < 41 for g in got), got
        assert all(g["drawings"] == 0 for g in got), got
        # the real page: the small squares of the chain and the panel's head
        page.evaluate("(s) => { document.documentElement.dataset.drawings = s }", style)
        real = page.evaluate(
            "() => [...document.querySelectorAll('.mini.sq, .wc-sq')].filter((e) => e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().width < 41)"
            ".map((e) => e.querySelectorAll(':scope > .pf, :scope > .pd, :scope > svg.kg').length && [...e.querySelectorAll(':scope > .pf, :scope > .pd, :scope > svg.kg')].some((d) => getComputedStyle(d).display !== 'none') ? 1 : 0)"
        )
        assert not any(real), real
    finally:
        context.close()


# ============================================================ a 3x3 tile: the count and the title, the drawing beside and behind them
TILE_PROBE = """
() => {
  const rgb = (s) => (s.match(/[\\d.]+/g) || []).slice(0, 3).map(Number);
  const out = [];
  for (const el of document.querySelectorAll('[data-view="block"] .tile.sq[data-node]')) {
    const name = el.querySelector(':scope > .name'), count = el.querySelector('.top > .count');
    const drawing = el.querySelector(':scope > .pf, :scope > .pd, :scope > svg.kg');
    const cs = getComputedStyle(el), ns = name && getComputedStyle(name);
    out.push({
      id: el.dataset.node, type: el.dataset.type, name: !!name, count: count ? count.textContent : null,
      face: rgb(cs.backgroundColor), text: ns ? rgb(ns.color) : null,
      drawing: drawing ? { tag: drawing.className.baseVal ?? drawing.className, opacity: Number(getComputedStyle(drawing).opacity),
        fill: drawing.matches('.pf') ? rgb(getComputedStyle(drawing).backgroundColor) : null, ink: rgb(getComputedStyle(drawing).color),
        z: getComputedStyle(drawing).zIndex } : null,
      textZ: ns ? ns.zIndex : null, kindIcons: el.querySelectorAll(':scope > svg:not(.kg), .top > svg').length,
    });
  }
  return out;
}
"""


@pytest.mark.parametrize("style", ("fill", "ring", "illustrated"))
@pytest.mark.parametrize("viewport,scheme", COMBOS)
def test_a_tile_shows_its_count_and_title_with_the_drawing_behind_never_over_them(
    browser, base_url, viewport, scheme, style
):
    context, page = open_with(browser, base_url, viewport, scheme, style)
    try:
        page.locator('[data-view="overview"] [data-node="g-health"]').first.click()
        page.wait_for_selector('[data-view="block"] .tile.sq[data-node="h-count"]')
        page.wait_for_timeout(900)
        tiles = {t["id"]: t for t in page.evaluate(TILE_PROBE)}
        assert tiles["h-count"]["count"] == "1/3", tiles["h-count"]
        for node_id, t in tiles.items():
            if t["type"] not in ("habit", "step", "quest", "milestone"):
                continue
            assert t["name"], f"{node_id}: the title is shown"
            assert t["kindIcons"] == 0 or t["count"] is None, (
                f"{node_id}: a counted tile shows no kind icon beside the count"
            )
            if t["type"] == "milestone":
                assert t["kindIcons"] == 0, f"{node_id}: a Milestone's tile holds no flag icon"
            d = t["drawing"]
            if d:
                assert int(d["z"] or 0) < int(t["textZ"] or 1), f"{node_id}: the drawing sits behind the text"
                under = d["fill"] or [
                    round(f * (1 - d["opacity"]) + c * d["opacity"]) for f, c in zip(t["face"], d["ink"], strict=False)
                ]
                assert contrast(t["text"], under) >= 4.5, (
                    f"{node_id}: text {t['text']} over the drawing {under}: {contrast(t['text'], under):.2f}:1"
                )
        h = tiles["h-count"]["drawing"]
        assert h, "a Habit at 1 of 3 shows a drawing of its progress in its tile"
        assert h["fill"] is None, "no darker lower half in a tile: a Habit's progress is its drawing"
    finally:
        context.close()


@pytest.mark.parametrize("style", ("fill", "illustrated", "ring"))
def test_a_small_picture_of_a_square_part_way_is_never_a_blank_face(browser, base_url, style):
    """The head of "Why it matters" and the chain's markers are squares drawn small: each shows the kind's icon where a drawing would be too small."""
    context, page = open_with(browser, base_url, "desktop", "light", drawings=style)
    try:
        page.wait_for_selector(".mini.sq, .wc-sq")
        got = page.evaluate(
            "() => [...document.querySelectorAll('.mini.sq, .wc-sq')].filter((e) => e.getBoundingClientRect().width > 0).map((e) => e.querySelectorAll(':scope > svg').length)"
        )
        assert got and all(n >= 1 for n in got), got
    finally:
        context.close()
