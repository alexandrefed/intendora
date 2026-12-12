# ruff: noqa: F811  (the fixtures `browser` and `shared` are used by name)
"""In both demos, Menu > Setup questions shows a finished setup's view and never the first question, and no first day opens by itself over a demo. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_demo_setup_questions_page.py -q -p no:cacheprovider
"""

import os

import pytest
from test_today_tray import browser, open_page, shared  # noqa: F401

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(os.environ.get("INTENDORA_BROWSER") != "1", reason="browser machine only"),
]

SHOT = os.environ.get("INTENDORA_DEMO_SHOTS")  # a folder: where the screenshots are written when a person wants to look


@pytest.mark.parametrize("screen", ["phone-390", "desktop-1280"])
def test_setup_questions_in_a_demo_is_a_finished_view(browser, shared, screen):
    context, page, _ = open_page(browser, shared.base, screen, "light")
    try:
        assert page.locator("[data-first-day], .first-day").count() == 0, "a first day opened by itself over the demo"
        page.get_by_role("button", name="Menu").tap() if screen.startswith("phone") else page.get_by_role(
            "button", name="Menu"
        ).click()
        row = page.locator("button.row", has_text="Setup questions").first
        row.tap() if screen.startswith("phone") else row.click()
        page.wait_for_timeout(1500)
        text = page.locator("body").inner_text()
        assert "It sounds like you don't have a goal yet" not in text and "the setup takes this path" not in text, text[
            :400
        ]
        if SHOT:
            page.screenshot(path=f"{SHOT}/setup-{shared.grid}-{screen}.png")
    finally:
        context.close()
