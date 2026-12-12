"""N6: nobody types their own goal into the demo believing it is kept, and every demo page names the one command for a grid of one's own.

On Doug's grid the top line says the copy is not kept and carries the key "Start your own" (it shows `uvx intendora`); on the build grid the mark says `not kept` and `run intendora`,
at 390 and 1280 wide, with no sideways scroll at 390 (derived).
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


@pytest.fixture(scope="module", params=["doug", "build"])
def chosen(request, browser, tmp_path_factory):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))
    from support_onecmd import Running

    tmp = tmp_path_factory.mktemp(f"notkept-{request.param}")
    r = Running(tmp / "home", "demo", "--no-browser", "--grid", request.param, INTENDORA_DEMO_VAR=str(tmp / "var"))
    port = r.wait_for_page()
    yield request.param, f"http://127.0.0.1:{port}"
    r.kill()


def new_page(browser, viewport):
    w, h = VIEWPORTS[viewport]
    context = browser.new_context(viewport={"width": w, "height": h}, has_touch=viewport == "phone")
    return context, context.new_page()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_mark_says_not_kept_and_names_the_command(browser, chosen, viewport):
    grid, base = chosen
    context, page = new_page(browser, viewport)
    try:
        page.goto(base + "/", wait_until="load")
        mark = page.locator(".demo-mark")
        mark.first.wait_for(timeout=8000)
        assert mark.count() == 1 and mark.first.is_visible()
        text = " ".join(mark.first.inner_text().split())
        assert "Demo data" in text and "not kept" in text, text
        if grid == "build":
            assert "run intendora" in text, text
        else:  # Doug's line carries the key that shows the command instead
            assert page.get_by_role("button", name="Start your own").is_visible()
        if viewport == "phone":
            sideways = page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
            assert not sideways, f"{grid}: the page scrolls sideways at 390 wide"
    finally:
        context.close()
