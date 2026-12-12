"""The day's counter ("N of M done today") is fixed when the day starts: pressing Done on each key in turn never changes M, N never passes M, and the row of small squares beside it has M squares.
BROWSER TEST MACHINE ONLY. Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_the_days_total_stays.py"""

import re

import pytest
import support_visual_walk as vw
from support_page_steps import BROWSER

pytestmark = [pytest.mark.browser, BROWSER]


@pytest.fixture(scope="module")
def browser():
    from playwright import sync_api

    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.mark.parametrize("grid", ["build", "doug"])
def test_the_total_never_grows_when_a_done_releases_the_next_step(browser, grid):
    with vw.demo_service(grid) as url:
        p = vw.WalkPage(browser, url, vw.PHONE, "light")
        pg = p.page
        vw.go_home(p)
        vw.settle(p)

        def read():
            m = re.search(r"(\d+) of (\d+)", pg.locator("[data-tally-n]").inner_text())
            return int(m.group(1)), int(m.group(2))

        n, m = read()
        assert n == 0 and m > 0
        for _ in range(12):  # a Done on the next key, again and again, until no key is left
            key = pg.locator('.tray .is-next [data-action="done"]:visible')
            if not key.count():
                break
            p.hit('.tray .is-next [data-action="done"]')
            pg.wait_for_timeout(700)
            now_n, now_m = read()
            assert now_m == m, f"the total changed from {m} to {now_m}"
            assert now_n <= now_m
            assert pg.locator("[data-tally-dot]").count() == m
        p.close()
