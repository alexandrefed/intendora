"""Two behaviours the page already has get the checks they never had.
BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_h9_demo_checks.py

  * At 390 px a Done pressed with the page scrolled down leaves the "Recorded" notice inside the viewport.
  * In the 9x9 no empty place shows a plus and pressing one opens its sheet; in an opened 3x3 an empty place says "Add here".
"""

import os

import pytest
from support_look import VIEWPORTS, look_grid, open_page, serve
from support_polling import poll_until

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

TITLES = ".tk-cell .tk-title, [data-tray-title]"


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def tap(page, locator):
    locator.first.tap() if page.evaluate("matchMedia('(pointer: coarse)').matches") else locator.first.click()


def test_the_notice_stays_in_view_after_a_done_pressed_low_on_a_phone(browser, tmp_path):
    with serve(tmp_path, look_grid()) as url:
        context, page = open_page(browser, url, "phone", "light")
        try:
            page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
            assert page.evaluate("window.scrollY") > 100, (
                "the page is too short to scroll: the check would prove nothing"
            )
            cell = page.locator(
                '.board [data-view="overview"] [data-node="h-count"], [data-view="overview"] [data-node="h-count"]'
            ).first
            cell.scroll_into_view_if_needed()
            cell.tap()
            page.wait_for_selector('[role="dialog"] button[data-action="done"]', state="visible", timeout=4000)
            page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
            page.locator('[role="dialog"] button[data-action="done"]').tap()
            notice = page.locator("#notice")
            assert poll_until(lambda: notice.is_visible() and "Recorded" in notice.inner_text(), 4), (
                "no Recorded notice"
            )
            box = notice.bounding_box()
            height = VIEWPORTS["phone"][1]
            assert box and box["y"] >= 0 and box["y"] + box["height"] <= height, f"the notice is out of view: {box}"
        finally:
            context.close()


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_the_9x9_shows_no_plus_on_an_empty_place(browser, tmp_path, viewport):
    with serve(tmp_path, look_grid()) as url:
        context, page = open_page(browser, url, viewport, "light")
        try:
            empty = page.locator('[data-view="overview"] [role="gridcell"]:not([data-node])')
            assert empty.count() > 0, "the grid has no empty place"
            seen = page.eval_on_selector_all(
                '[data-view="overview"] [role="gridcell"]:not([data-node])',
                "els => els.flatMap(e => [...e.querySelectorAll('svg')].map(s => getComputedStyle(s).opacity))",
            )
            assert seen and all(float(o) == 0 for o in seen), f"a plus shows in the 9x9: {seen}"
        finally:
            context.close()


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_pressing_an_empty_place_in_the_9x9_opens_its_sheet(browser, tmp_path, viewport):
    with serve(tmp_path, look_grid()) as url:
        context, page = open_page(browser, url, viewport, "light")
        try:
            # an empty place of a live block: the block of the Goal `g-pantry`, found by its own centre
            spot = page.evaluate(
                """() => {
                  const cells = [...document.querySelectorAll('[data-view="overview"] [role="gridcell"]')];
                  const at = (e) => e.dataset.cell.split('-').map(Number);
                  const centre = cells.find((e) => e.dataset.node === 'g-pantry' && at(e)[0] % 3 === 2 && at(e)[1] % 3 === 2);
                  const [r, c] = at(centre);
                  const near = cells.find((e) => !e.dataset.node && Math.abs(at(e)[0] - r) <= 1 && Math.abs(at(e)[1] - c) <= 1);
                  return near.dataset.cell;
                }"""
            )
            first = page.locator(f'[data-view="overview"] [role="gridcell"][data-cell="{spot}"]')
            first.scroll_into_view_if_needed()
            first.tap() if viewport == "phone" else first.click()
            assert poll_until(lambda: page.locator('[role="dialog"]').count() == 1, 4), (
                "pressing an empty place opened no sheet"
            )
        finally:
            context.close()


def test_an_empty_place_in_an_opened_3x3_says_add_here(browser, tmp_path):
    with serve(tmp_path, look_grid()) as url:
        context, page = open_page(browser, url, "phone", "light")
        try:
            tap(page, page.locator('[data-view="overview"] [data-node="g-pantry"]'))
            page.wait_for_selector('[data-view="block"]', timeout=4000)
            empty = page.locator('[data-view="block"] [role="gridcell"]:not([data-node])').first
            assert poll_until(lambda: "Add here" in (empty.inner_text() or ""), 4), (
                "an empty place of an opened 3x3 says nothing"
            )
            assert empty.locator(".add").is_visible()
        finally:
            context.close()


EMPTY_SPOTS = """() => {
  const cells = [...document.querySelectorAll('[data-view="overview"] [role="gridcell"]')];
  const at = (e) => e.dataset.cell.split('-').map(Number);
  const goals = new Set(cells.filter((e) => e.dataset.node && e.dataset.type === 'goal').map((e) => e.dataset.cell));
  const centreOf = (e) => { const [r, c] = at(e); return `${3 * Math.floor((r - 1) / 3) + 2}-${3 * Math.floor((c - 1) / 3) + 2}`; };
  const empties = cells.filter((e) => !e.dataset.node);
  const hasGoal = (e) => { const t = cells.find((x) => x.dataset.cell === centreOf(e)); return !!(t && t.dataset.node); };
  return {
    noGoal: empties.find((e) => !hasGoal(e) && centreOf(e) !== e.dataset.cell)?.dataset.cell,
    centre: empties.find((e) => centreOf(e) === e.dataset.cell)?.dataset.cell,
  };
}"""


@pytest.mark.parametrize("which", ["noGoal", "centre"])
def test_an_empty_place_with_no_goal_block_or_a_centre_stays_quiet_in_the_9x9(browser, tmp_path, which):
    with serve(tmp_path, look_grid()) as url:
        context, page = open_page(browser, url, "desktop", "light")
        try:
            cell = page.evaluate(EMPTY_SPOTS)[which]
            assert cell, f"the grid has no {which} empty place"
            page.locator(f'[data-view="overview"] [role="gridcell"][data-cell="{cell}"]').click()
            page.wait_for_timeout(600)
            assert page.locator('[role="dialog"]').count() == 0, f"a {which} empty place opened a sheet"
        finally:
            context.close()


def test_a_scroll_over_an_empty_place_on_a_phone_opens_no_sheet(browser, tmp_path):
    with serve(tmp_path, look_grid()) as url:
        context, page = open_page(browser, url, "phone", "light")
        try:
            spot = page.evaluate(
                """() => {
                  const cells = [...document.querySelectorAll('[data-view="overview"] [role="gridcell"]')];
                  const at = (e) => e.dataset.cell.split('-').map(Number);
                  const centre = cells.find((e) => e.dataset.node === 'g-pantry' && at(e)[0] % 3 === 2 && at(e)[1] % 3 === 2);
                  const [r, c] = at(centre);
                  return cells.find((e) => !e.dataset.node && Math.abs(at(e)[0] - r) <= 1 && Math.abs(at(e)[1] - c) <= 1).dataset.cell;
                }"""
            )
            tile = page.locator(f'[data-view="overview"] [role="gridcell"][data-cell="{spot}"]')
            tile.scroll_into_view_if_needed()
            box = tile.bounding_box()
            cdp = context.new_cdp_session(page)
            cdp.send(
                "Input.synthesizeScrollGesture",
                {
                    "x": box["x"] + box["width"] / 2,
                    "y": box["y"] + box["height"] / 2,
                    "yDistance": -150,
                    "gestureSourceType": "touch",
                },
            )
            page.wait_for_timeout(700)
            assert page.locator('[role="dialog"]').count() == 0, (
                "a scroll that started on an empty place opened its sheet"
            )
        finally:
            context.close()
