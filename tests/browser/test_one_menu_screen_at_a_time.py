"""Choosing a menu row while another menu screen is open puts the first away: one screen at a time, for every ordered pair of rows that open a screen, at 390 touch and at 1280.
BROWSER TEST MACHINE ONLY. Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_one_menu_screen_at_a_time.py
The rows and the marks of their screens: History `[data-view=history]`, Deep dive `[data-view=deep-dive]`, Traceability `[data-view=traceability]`, Proposals `.pq`, Waiting for your harvest `.ack-list`,
Weekly review `[data-view=weekly-review]`, Monthly revision `[data-view=monthly-revision]`, Settings `.connectscreen`; Setup questions is `#setup`."""

import pytest
import support_visual_walk as vw
from support_page_steps import BROWSER

pytestmark = [pytest.mark.browser, BROWSER]
SCREENS = {
    "history": '[data-view="history"]',
    "deep-dive": '[data-view="deep-dive"]',
    "traceability": '[data-view="traceability"]',
    "proposals": ".pq",
    "awaiting": ".ack-list",
    "weekly-review": '[data-view="weekly-review"]',
    "monthly-revision": '[data-view="monthly-revision"]',
    "settings": ".connectscreen",
    "setup": "#setup",
}
SIZES = {"phone": vw.PHONE, "desktop": vw.DESKTOP}


@pytest.fixture(scope="module")
def browser():
    from playwright import sync_api

    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def shown(page):
    return sorted(name for name, sel in SCREENS.items() if page.locator(sel).count())


@pytest.mark.parametrize("size", list(SIZES))
@pytest.mark.parametrize("first", list(SCREENS))
def test_every_pair_of_menu_screens_leaves_one_open(browser, size, first):
    bad = []
    with vw.demo_service("build") as url:
        p = vw.WalkPage(browser, url, SIZES[size], "light")
        for first, second in ((first, other) for other in SCREENS if other != first):
            vw.go_home(p)
            for row in (first, second):
                p.choose(row)
                p.poll(lambda row=row: row in shown(p.page), 6)  # a screen reads what it shows before it stands
            p.page.wait_for_timeout(300)
            got = shown(p.page)
            if got != [second]:
                bad.append(f"{first} then {second}: {got}")
        p.close()
    assert not bad, "\n".join(bad)
