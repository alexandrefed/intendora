# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""GR29, the install line in the notices band, at 390 and 1280 wide. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run: lockf -k /tmp/intendora-mac-tests.lock env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest -q tests/browser/test_gr29_install_line.py
"""

import pytest
from support_page_steps import VIEWPORTS, browser, service  # noqa: F401  (the fixture, by its exact name)
from support_store import set_setting

pytestmark = pytest.mark.skipif(
    __import__("os").environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
)
DESKTOP_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
LINE = "Add Intendora to your home screen: tap Share, then Add to Home Screen"
FIRES = "window.dispatchEvent(Object.assign(new Event('beforeinstallprompt', {cancelable: true}), {prompt: () => { window.__prompted = true; return Promise.resolve(); }}));"
STANDALONE = "Object.defineProperty(navigator, 'standalone', {get() { return true; }});"
NO_STORAGE = "Object.defineProperty(window, 'localStorage', {get() { throw new Error('storage is off'); }});"


def setup_finished(store):
    """The install line yields to the not-set-up line until the setup is finished, so these grids are finished ones."""
    set_setting(store, "setup_complete_on", "2030-03-01")


def opened(browser, url, viewport, agent, script=None):
    phone = viewport["width"] < 700
    context = browser.new_context(viewport=viewport, has_touch=phone, is_mobile=phone, user_agent=agent)
    if script:
        context.add_init_script(script)
    page = context.new_page()
    page.set_default_timeout(12000)
    page.goto(url + "/app", wait_until="load")
    page.wait_for_selector('[role="gridcell"][data-node]')
    return context, page


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_iphone_sees_the_line_until_it_is_closed_and_the_grid_still_fits_the_first_screen(browser, viewport):
    with service(seed=setup_finished) as svc:
        context, page = opened(browser, svc.url, viewport, IPHONE)
        try:
            line = page.locator("[data-install-line]")
            assert line.inner_text().replace("×", "").strip() == LINE and line.is_visible()
            page.reload(wait_until="load")  # a second opening: the first one may carry a one-time banner of its own
            page.wait_for_selector("[data-install-line]")
            with_line = page.locator(".board").bounding_box()
            if viewport["width"] < 700:  # the phone's first screen; a desktop scrolls as it did before
                assert with_line["y"] + with_line["height"] <= viewport["height"], (
                    "the 9x9 no longer fits the first screen"
                )
                shown = page.locator("[data-install-line]").bounding_box()
                assert shown["y"] + shown["height"] <= viewport["height"], "the install line is not on the first screen"
                done = page.locator("[data-tray] .is-next .done").bounding_box()
                assert (
                    done["y"] >= with_line["y"] + with_line["height"] - 1
                    and done["y"] + done["height"] <= viewport["height"]
                ), "the tray is not under the board or its raised key's Done is below the first screen"
            page.locator("[data-install-line] .install-close").click()
            assert page.locator(".board").bounding_box() == with_line, "the line costs the grid some room"
            assert page.locator("[data-install-line]").count() == 0
            page.reload(wait_until="load")
            page.wait_for_selector('[role="gridcell"][data-node]')
            assert page.locator("[data-install-line]").count() == 0, "the line comes back after it was closed"
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_line_shows_when_storage_fails(browser, viewport):
    with service(seed=setup_finished) as svc:
        context, page = opened(browser, svc.url, viewport, IPHONE, NO_STORAGE)
        try:
            assert page.locator("[data-install-line]").is_visible()
            page.locator("[data-install-line] .install-close").click()
            assert page.locator("[data-install-line]").count() == 0
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_android_gets_an_install_button_once_the_browser_offers_the_prompt(browser, viewport):
    with service(seed=setup_finished) as svc:
        context, page = opened(browser, svc.url, viewport, ANDROID)
        try:
            assert page.locator("[data-install-line]").count() == 0, "no line before the browser offers the prompt"
            page.evaluate(FIRES)
            page.wait_for_selector("[data-install-button]", state="visible")
            page.locator("[data-install-button]").click()
            assert page.evaluate("window.__prompted") is True
            assert page.locator("[data-install-line]").count() == 0
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_installed_app_shows_nothing(browser, viewport):
    with service(seed=setup_finished) as svc:
        context, page = opened(browser, svc.url, viewport, IPHONE, STANDALONE)
        try:
            assert page.locator("[data-install-line]").count() == 0
        finally:
            context.close()
        context, page = opened(browser, svc.url, viewport, ANDROID, STANDALONE)
        try:
            page.evaluate(FIRES)
            assert page.locator("[data-install-line]").count() == 0
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_desktop_shows_nothing(browser, viewport):
    with service(seed=setup_finished) as svc:
        context, page = opened(browser, svc.url, viewport, DESKTOP_AGENT)
        try:
            page.evaluate(FIRES)
            assert page.locator("[data-install-line]").count() == 0
        finally:
            context.close()
