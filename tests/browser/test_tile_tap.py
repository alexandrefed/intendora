"""A tap on a Step's tile in an opened 3x3 opens its sheet; only a tap on its small Done key records a Done. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run: mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_tile_tap.py -q -p no:cacheprovider

Pinned, at 390x844 with touch, on the pantry's 3x3: a tap at the centre of a Step's tile, a tap on its title and taps all over the tile but the Done key open the sheet and record nothing; a tap on the Done key
records the Done. The Done key is at least 44 px tall and keeps clear space from the title.
"""

import pytest
from support_grid_pages import at_view, browser_only, chromium, dialogs, get_day, open_page, serve, wait_until

pytestmark = browser_only

STEP = "s-clean-out"
TILE = f'[data-view="block"] [data-node="{STEP}"]'


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def done_today(url):
    return next(n for n in get_day(url)["nodes"] if n["node_id"] == STEP)["done_today"]


def to_the_tile(browser, url):
    context, page = open_page(browser, url, viewport="phone")
    page.locator('[data-view="overview"] [data-node="g-pantry"]').first.tap()
    at_view(page, "block")
    page.wait_for_timeout(600)  # the move between views comes to rest
    return context, page


def test_a_tap_at_the_centre_of_the_tile_opens_its_sheet_and_records_nothing(browser, tmp_path):
    with serve(tmp_path) as url:
        context, page = to_the_tile(browser, url)
        try:
            page.locator(TILE).first.tap()
            assert wait_until(lambda: dialogs(page) == 1, 6.0), "no sheet opened"
            assert done_today(url) == 0, "a tap in the middle of the tile recorded a Done"
        finally:
            context.close()


def test_a_tap_on_the_title_opens_its_sheet_and_records_nothing(browser, tmp_path):
    with serve(tmp_path) as url:
        context, page = to_the_tile(browser, url)
        try:
            page.locator(TILE).first.locator(".name").tap()
            assert wait_until(lambda: dialogs(page) == 1, 6.0), "no sheet opened"
            assert done_today(url) == 0, "a tap on the title recorded a Done"
        finally:
            context.close()


def test_the_done_key_is_44_tall_clear_of_the_title_and_the_rest_of_the_tile_opens_the_sheet(browser, tmp_path):
    with serve(tmp_path) as url:
        context, page = to_the_tile(browser, url)
        try:
            tile = page.locator(TILE).first
            box = tile.bounding_box()
            key = tile.locator("button.done").bounding_box()
            name = tile.locator(".name").bounding_box()
            assert key["height"] >= 44, key
            apart = key["y"] >= name["y"] + name["height"] + 4 or key["x"] >= name["x"] + name["width"] + 4
            assert apart, ("the Done key touches the title", key, name)
            for fx in (
                0.1,
                0.3,
                0.5,
                0.7,
                0.9,
            ):  # every point of a grid over the tile, but those within 12 px of the key
                for fy in (0.1, 0.3, 0.5, 0.7, 0.9):
                    x, y = box["x"] + box["width"] * fx, box["y"] + box["height"] * fy
                    if (
                        key["x"] - 12 <= x <= key["x"] + key["width"] + 12
                        and key["y"] - 12 <= y <= key["y"] + key["height"] + 12
                    ):
                        continue
                    tile.tap(position={"x": x - box["x"], "y": y - box["y"]})
                    assert wait_until(lambda: dialogs(page) == 1, 6.0), ("no sheet", fx, fy)
                    assert done_today(url) == 0, ("a Done was recorded", fx, fy)
                    page.keyboard.press("Escape")
                    assert wait_until(lambda: dialogs(page) == 0, 6.0)
                    page.wait_for_timeout(400)
        finally:
            context.close()


def test_a_tap_on_the_done_key_records_the_done(browser, tmp_path):
    with serve(tmp_path) as url:
        context, page = to_the_tile(browser, url)
        try:
            page.locator(TILE).first.locator("button.done").tap()
            assert wait_until(lambda: done_today(url) == 1, 6.0), "the Done key did not record"
        finally:
            context.close()
