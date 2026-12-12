"""The Milestone's `Reached?` question fits its card at 390x844, 1280x800 and 1440x900: nothing is cut on a side, the card does not scroll sideways, and a line about an earlier Done is gone when it opens.
BROWSER TEST MACHINE ONLY. Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_the_reached_screen_fits.py"""

import pytest
import support_visual_walk as vw
from support_page_steps import BROWSER

pytestmark = [pytest.mark.browser, BROWSER]
SIZES = {"phone": vw.PHONE, "desktop-1280": vw.DESKTOP, "desktop-1440": {"width": 1440, "height": 900}}


@pytest.fixture(scope="module")
def browser():
    from playwright import sync_api

    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.mark.parametrize("size", list(SIZES))
def test_the_reached_question_is_whole_and_alone(browser, size):
    with vw.demo_service("build") as url:
        p = vw.WalkPage(browser, url, SIZES[size], "light")
        page = p.page
        for _ in range(3):  # the Milestone's three steps, each Done leaving its line in the notice
            vw.go_home(p)
            p.open_panel("m-walk")
            page.wait_for_timeout(500)
            if not page.locator('[role="dialog"] button[data-action="done"]:visible').count():
                break  # the steps are all done already
            p.hit('[role="dialog"] button[data-action="done"]')
            page.wait_for_timeout(600)
        vw.go_home(p)
        p.open_panel("m-walk")
        page.wait_for_timeout(500)
        p.hit('[role="dialog"] button[data-action="confirm_achieved"]')
        page.wait_for_timeout(900)
        got = page.evaluate(
            """() => {
              const d = document.querySelector('[role="dialog"]');
              const r = d.getBoundingClientRect();
              const inner = d.querySelector('.in');
              const cut = [...d.querySelectorAll('.in *')].filter((e) => {
                const b = e.getBoundingClientRect();
                return b.width > 0 && e.checkVisibility() && (b.left < r.left - 3 || b.right > r.right + 3);
              }).map((e) => e.tagName + '.' + e.className);
              return {sideways: inner.scrollWidth - inner.clientWidth, left: inner.scrollLeft, cut, notice: document.getElementById('notice').innerText.trim()};
            }"""
        )
        p.close()
    assert got["sideways"] <= 0 and got["left"] == 0, got
    assert not got["cut"], got["cut"]
    assert got["notice"] == "", got["notice"]
