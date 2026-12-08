"""N6: nobody types their own goal into the demo believing it is kept, and every demo page names the one command for a grid of one's own.

On the entry screen the third card says its copy is not kept and that `intendora` gives a grid of one's own. After Doug's grid and after the empty copy are opened, the top bar's mark says
`not kept` and `run intendora`, at 390 and 1280 wide, with no sideways scroll at 390 (derived).
"""

import os
import pathlib
import sys

import pytest

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

VIEWPORTS = {"phone": (390, 844), "desktop": (1280, 800)}


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(scope="module", params=["doug", "blank"])
def chosen(request, browser, tmp_path_factory):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))
    from support_onecmd import Running

    tmp = tmp_path_factory.mktemp(f"notkept-{request.param}")
    r = Running(tmp / "home", "demo", "--no-browser", INTENDORA_DEMO_VAR=str(tmp / "var"))
    port = r.wait_for_page()
    yield request.param, f"http://127.0.0.1:{port}"
    r.kill()


def new_page(browser, viewport):
    w, h = VIEWPORTS[viewport]
    context = browser.new_context(viewport={"width": w, "height": h}, has_touch=viewport == "phone")
    return context, context.new_page()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_third_card_says_the_copy_is_not_kept_and_names_the_command(browser, chosen, viewport):
    _, base = chosen
    context, page = new_page(browser, viewport)
    try:
        page.goto(base + "/demo", wait_until="load")
        inner = page.locator('[data-id="blank"]').first.inner_text()
        assert "not kept" in inner and "intendora" in inner, inner
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_mark_says_not_kept_and_the_command_after_the_choice(browser, chosen, viewport):
    grid, base = chosen
    context, page = new_page(browser, viewport)
    try:
        page.goto(base + "/demo", wait_until="load")
        page.locator(f'[data-id="{grid}"] button').first.click()
        mark = page.locator(".demo-mark")  # the empty copy has no squares to wait for: wait for the mark itself
        mark.first.wait_for(timeout=8000)
        assert mark.count() == 1 and mark.first.is_visible()
        text = " ".join(mark.first.inner_text().split())
        assert "Demo data" in text and "not kept" in text and "run intendora" in text, text
        if viewport == "phone":
            sideways = page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
            assert not sideways, f"{grid}: the page scrolls sideways at 390 wide"
    finally:
        context.close()
