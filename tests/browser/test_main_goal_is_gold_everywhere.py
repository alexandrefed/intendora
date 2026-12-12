"""The main goal is gold wherever it is drawn: the 9x9, its own 3x3, the head of its panel and the end of the Why chain, on both demo grids, light and dark. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_main_goal_is_gold_everywhere.py
It reads the `--goal` colour each square is painted with and compares it with the `--goal-main` token of the page, so a navy main goal fails and names the place.
"""

import pytest
import support_visual_walk as vw
from support_page_steps import BROWSER, DESKTOP

pytestmark = [pytest.mark.browser, BROWSER]
GOLD = "() => getComputedStyle(document.documentElement).getPropertyValue('--goal-main').trim().toUpperCase()"
FACE = "(e) => getComputedStyle(e).getPropertyValue('--goal').trim().toUpperCase()"


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("grid", ["build", "doug"])
def test_the_main_goal_is_gold_in_every_place_it_is_drawn(browser, grid, scheme):
    with vw.demo_service(grid) as url:
        p = vw.WalkPage(browser, url, DESKTOP, scheme)
        pg = p.page
        gold = pg.evaluate(GOLD)
        node = vw.node_of(p, ".board [data-type=goal].main")
        seen = {"9x9": pg.eval_on_selector(f'.board [data-node="{node}"]', FACE)}
        chain = pg.locator(".why-column .wc-sq.main, .why-column .mini.main")
        if chain.count():
            seen["why chain"] = chain.first.evaluate(FACE)
        p.hit(f'[data-view="overview"] [data-node="{node}"]')
        p.need('[data-view="block"]')
        pg.wait_for_timeout(700)
        seen["3x3"] = pg.eval_on_selector(f'[data-view="block"] [data-node="{node}"]', FACE)
        p.hit('[data-action="goal_panel"]')
        sheet = p.need('[role="dialog"] .band.sq')
        seen["panel head"] = sheet.first.evaluate(FACE)
        wrong = {place: colour for place, colour in seen.items() if colour != gold}
        p.close()
    assert not wrong, f"{grid} {scheme}: the main goal is not gold ({gold}) in: {wrong}"
