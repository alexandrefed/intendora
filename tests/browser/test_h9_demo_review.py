"""The weekly review opened on the build demo has a week to show: its first screen lists at least three lines.
BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_h9_demo_review.py

Fixture: a real `intendora demo --grid build --no-browser` child process on a faked clock, in a fresh temporary folder.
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

FAKE = "2030-03-15T15:00:00+01:00"
START = '[data-view="weekly-review"] [data-step="start"]'


def _clocked():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))
    import support_demo_clock

    return support_demo_clock


def test_the_build_demos_weekly_review_lists_at_least_three_lines(tmp_path):
    sync_api = pytest.importorskip("playwright.sync_api")
    run = _clocked().Clocked(
        tmp_path / "home", FAKE, "demo", "--no-browser", "--grid", "build", INTENDORA_DEMO_VAR=str(tmp_path / "var")
    )
    try:
        port = run.wait_for_page()
        with sync_api.sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True)
            page = context.new_page()
            page.goto(f"http://127.0.0.1:{port}/app", wait_until="load")
            page.wait_for_selector('[role="gridcell"][data-node]')
            page.get_by_role("button", name="Menu").first.tap()
            page.locator('[data-item="weekly-review"]').tap()
            page.wait_for_selector(START, timeout=6000)
            page.wait_for_selector(f"{START} .wr-line, {START} .wr-none", timeout=6000)
            text = page.locator(START).inner_text()
            assert page.locator(f"{START} .wr-line").count() >= 3, text
            assert "Nothing to show here." not in text
            context.close()
            browser.close()
    finally:
        run.kill()
