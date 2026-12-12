"""A 3x3 tile's drawing has its own place: the free area between the tile's words and its bottom row.
BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_tile_drawing_has_its_own_place.py

  * On both demo grids, on a computer and a phone, in every drawing style, in every opened 3x3: no shown drawing's box meets a key's box (the Done key, the count) or any line of text of the tile; a drawing is shown only
    where its free area is at least 40 px; a Habit's drawing is the closing ring; the darker lower half is never drawn.
  * The narrow layout (tiles about 92 px, the first screen of a day): the title in two lines at most, then the count beside a Done key that leaves it room, and nothing else: no date, no next step, no drawing; the count
    and the key touch neither each other nor the tile's edge.
"""

import pytest
from support_look import VIEWPORTS
from support_visual_walk import demo_service

from conftest import mod  # noqa: F401  (conftest puts the service's modules on the path)

pytestmark = [pytest.mark.browser]

STYLES = ("fill", "dots", "ring", "bars", "illustrated")

PROBE = """
([narrow]) => {
  const out = [];
  const shown = (e) => { const s = getComputedStyle(e), r = e.getBoundingClientRect(); return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0; };
  const meet = (a, b) => !(a.right <= b.left + 1 || a.left >= b.right - 1 || a.bottom <= b.top + 1 || a.top >= b.bottom - 1);
  for (const t of document.querySelectorAll('[data-view="block"] .tile.sq[data-node]')) {
    const box = t.getBoundingClientRect();
    const art = [...t.querySelectorAll(':scope > .pd, :scope > svg.kg')].filter(shown);
    const keys = [...t.querySelectorAll(':scope > .done, .top > .count')].filter(shown).map((e) => e.getBoundingClientRect());
    const lines = [];
    for (const e of t.querySelectorAll(':scope > .name, :scope > .by, :scope .inside *')) {
      if (!shown(e)) continue;
      const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
      for (let n = w.nextNode(); n; n = w.nextNode()) { const r = document.createRange(); r.selectNodeContents(n); for (const q of r.getClientRects()) if (q.width > 0.5) lines.push(q); }
    }
    const name = t.querySelector(':scope > .name');
    const nameLines = name ? (() => { const nb = name.getBoundingClientRect(); const r = document.createRange(); r.selectNodeContents(name); return new Set([...r.getClientRects()].filter((q) => q.width > 0.5 && q.bottom <= nb.bottom + 1).map((q) => Math.round(q.top))).size; })() : 0;
    const count = t.querySelector('.top > .count'), done = t.querySelector(':scope > .done');
    out.push({
      id: t.dataset.node, width: box.width, nameLines, nh: name && [name.clientHeight, getComputedStyle(name).lineHeight, getComputedStyle(name).webkitLineClamp, getComputedStyle(name).fontSize],
      art: art.map((a) => ({ tag: a.tagName, ring: !!a.querySelector('[data-arc]') && a.matches('.pd'), h: a.getBoundingClientRect().height,
        key: keys.some((k) => meet(a.getBoundingClientRect(), k)), text: lines.some((l) => meet(a.getBoundingClientRect(), l)) })),
      pf: t.querySelectorAll(':scope > .pf').length,
      by: !!t.querySelector(':scope > .by') && shown(t.querySelector(':scope > .by')),
      inside: !!t.querySelector(':scope > .inside') && shown(t.querySelector(':scope > .inside')),
      type: t.dataset.type,
      cr: count && JSON.stringify([count.getBoundingClientRect().left, count.getBoundingClientRect().right, done && done.getBoundingClientRect().left, box.left, box.right]), countDone: count && done ? meet(count.getBoundingClientRect(), done.getBoundingClientRect()) : null,
      countInside: count ? count.getBoundingClientRect().right <= box.right - 2 && count.getBoundingClientRect().left >= box.left : null,
      countShown: count ? shown(count) : null,
    });
  }
  return out;
}
"""


def open_page(browser, url, viewport, scheme, style):
    w, h = VIEWPORTS[viewport]
    context = browser.new_context(
        viewport={"width": w, "height": h}, color_scheme=scheme, has_touch=viewport == "phone"
    )
    context.add_init_script(f"localStorage.setItem('intendora-drawings','{style}')")
    page = context.new_page()
    page.goto(url + "/app", wait_until="load", timeout=20000)
    page.wait_for_function("() => document.querySelectorAll('[role=gridcell]').length >= 81", timeout=20000)
    page.wait_for_timeout(1200)
    return context, page


def pillars(page):
    return page.evaluate(
        "() => [...document.querySelectorAll('[data-view=\"overview\"] [role=gridcell][data-node]')].filter((e) => e.dataset.type === 'goal' && !e.classList.contains('main')).map((e) => e.dataset.node)"
    )


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.mark.parametrize("style", STYLES)
@pytest.mark.parametrize("viewport", ["desktop", "phone"])
@pytest.mark.parametrize("grid", ["build", "doug"])
def test_no_drawing_lies_under_a_key_or_across_a_line_of_text(browser, grid, viewport, style):
    with demo_service(grid) as url:
        context, page = open_page(browser, url, viewport, "light", style)
        try:
            bad, seen = [], 0
            for node in pillars(page)[:4]:
                page.locator(f'[data-view="overview"] [data-node="{node}"]').first.click()
                page.wait_for_selector('[data-view="block"] .tile.sq[data-node]')
                page.wait_for_timeout(800)
                for t in page.evaluate(PROBE, [False]):
                    seen += 1
                    if t["pf"]:
                        bad.append(f"{t['id']}: the darker lower half is drawn")
                    for a in t["art"]:
                        if a["key"] or a["text"]:
                            bad.append(
                                f"{grid}/{viewport}/{style} {t['id']}: a drawing meets a key or a line of text {a}"
                            )
                        if a["h"] < 39.5:
                            bad.append(f"{t['id']}: a drawing under 40 px is shown ({a['h']})")
                        if t["type"] == "habit" and not a["ring"] and style not in ("dots", "bars"):
                            bad.append(f"{t['id']}: a Habit's tile drawing is the closing ring")
                page.get_by_role("button", name="Overview").first.click()
                page.wait_for_selector('[data-view="overview"]')
                page.wait_for_timeout(500)
            assert seen, "no tile was read"
            assert not bad, "\n".join(bad[:20])
        finally:
            context.close()


@pytest.mark.parametrize("grid", ["build", "doug"])
def test_the_narrow_layout_keeps_the_title_the_count_and_the_key_and_nothing_else(browser, grid):
    with demo_service(grid) as url:
        context, page = open_page(browser, url, "desktop", "light", "illustrated")
        try:
            node = pillars(page)[0]
            page.locator(f'[data-view="overview"] [data-node="{node}"]').first.click()
            page.wait_for_selector('[data-view="block"] .tile.sq[data-node]')
            page.wait_for_timeout(800)
            page.evaluate(
                "() => { const w = document.querySelector('.blockwrap'); w.style.setProperty('width', '300px'); w.style.setProperty('max-width', '300px'); window.dispatchEvent(new Event('resize')); }"
            )
            page.wait_for_timeout(800)
            tiles = page.evaluate(PROBE, [True])
            narrow = [t for t in tiles if t["width"] < 100]
            assert narrow, f"no tile is narrow: {[t['width'] for t in tiles]}"
            bad = []
            for t in narrow:
                if t["nameLines"] > 2:
                    bad.append(f"{t['id']}: the title takes {t['nameLines']} lines {t['nh']}")
                if t["by"] or t["inside"] or t["art"]:
                    bad.append(f"{t['id']}: a date, a next step or a drawing is shown in a narrow tile")
                if t["countShown"] and (t["countDone"] or not t["countInside"]):
                    bad.append(f"{t['id']}: the count meets the key or the edge {t['cr']}")
            assert not bad, "\n".join(bad)
        finally:
            context.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("style", ["fill", "ring"])
def test_the_doug_board_at_1440_keeps_every_title_inside_its_square_and_clear_of_a_drawing(browser, style, scheme):
    """Squares of about 58 px (between the icon line and the drawing line) have a title and a count: no title leaves its square and no drawing sits beside them."""
    with demo_service("doug") as url:
        w, h = 1440, 900
        context = browser.new_context(viewport={"width": w, "height": h}, color_scheme=scheme)
        context.add_init_script(f"localStorage.setItem('intendora-drawings','{style}')")
        page = context.new_page()
        page.goto(url + "/app", wait_until="load", timeout=20000)
        page.wait_for_function("() => document.querySelectorAll('[role=gridcell]').length >= 81", timeout=20000)
        page.wait_for_timeout(1200)
        try:
            got = page.evaluate(
                """() => [...document.querySelectorAll('.board .sq:has(> .sq-name)')].filter((e) => e.querySelector(':scope > .sq-name').getBoundingClientRect().width > 0).map((e) => {
                  const b = e.getBoundingClientRect(), n = e.querySelector(':scope > .sq-name').getBoundingClientRect();
                  const draw = [...e.querySelectorAll(':scope > .pd, :scope > svg.kg')].filter((d) => getComputedStyle(d).display !== 'none');
                  return { id: e.dataset.node, out: n.bottom > b.bottom + 1 || n.top < b.top - 1, draw: draw.length };
                })"""
            )
            if got:  # the board is wide enough to carry titles at all
                assert not [g for g in got if g["out"]], [g for g in got if g["out"]]
                assert not [g for g in got if g["draw"]], "a drawing beside a title in a square too small for both"
        finally:
            context.close()
