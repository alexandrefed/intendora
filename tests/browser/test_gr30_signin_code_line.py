# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""GR30, the one-time sign-in code in the notices band of the app's page, at 390 and 1280 wide. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

The server's answer is stood in for by the browser (the service half is tests/service/test_gr30_signin_code_on_the_page.py): what is
pinned here is what the page does with it.

Run: lockf -k /tmp/intendora-mac-tests.lock env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest -q tests/browser/test_gr30_signin_code_line.py
"""

import json

import pytest
from playwright.sync_api import expect
from support_page_steps import VIEWPORTS, browser, service  # noqa: F401  (the fixture, by its exact name)

pytestmark = pytest.mark.skipif(
    __import__("os").environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)
LINE = "Sign-in code for ChatGPT (chatgpt.com): ABCD-EFGH, works once, for 10 minutes"
ONE = {"ok": True, "codes": [{"label": "ChatGPT (chatgpt.com)", "code": "ABCD-EFGH", "seconds": 590}]}
NONE = {"ok": True, "codes": []}


def opened(browser, url, viewport, answers):
    """Open /app with the code endpoint answering from `answers` (a list: the last answer repeats); returns `(context, page, calls)`."""
    phone = viewport["width"] < 700
    context = browser.new_context(viewport=viewport, has_touch=phone, is_mobile=phone)
    page = context.new_page()
    page.set_default_timeout(12000)
    calls = []

    def answer(route):
        calls.append(1)
        body = answers[min(len(calls), len(answers)) - 1]
        if body is None:
            route.fulfill(status=404, content_type="application/json", body=json.dumps({"ok": False}))
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    page.route("**/api/signin-code", answer)
    page.goto(url + "/app", wait_until="load")
    page.wait_for_selector('[role="gridcell"][data-node]')
    return context, page, calls


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_line_shows_the_code_in_the_notices_band_and_the_grid_does_not_move(browser, viewport):
    with service() as svc:
        context, page, _calls = opened(browser, svc.url, viewport, [NONE, ONE])
        try:
            expect(page.locator("#signin-code")).to_have_text("")
            before = page.locator(".board").bounding_box()
            page.evaluate("window.dispatchEvent(new Event('focus'))")  # the person comes back to the page
            line = page.locator("#signin-code")
            line.wait_for(state="visible")
            assert line.inner_text().strip() == LINE
            assert page.locator(".notices #signin-code").count() == 1, "the code is in the notices band"
            box, board = line.bounding_box(), page.locator(".board").bounding_box()
            assert box["y"] + box["height"] <= board["y"] + 1, "the line sits above the grid, never over a square"
            assert box["x"] >= 0 and box["x"] + box["width"] <= viewport["width"], "the line fits the width"
            assert board == before, "the line moved the grid"
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_line_goes_when_the_server_no_longer_has_the_code(browser, viewport):
    with service() as svc:
        context, page, _calls = opened(browser, svc.url, viewport, [ONE, NONE])
        try:
            page.locator("#signin-code").wait_for(state="visible")
            page.evaluate("window.dispatchEvent(new Event('focus'))")  # back on the page: the code was used meanwhile
            expect(page.locator("#signin-code")).to_have_text("", timeout=12000)
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_an_idle_page_asks_once_and_never_on_a_timer(browser, viewport):
    with service() as svc:
        context, page, calls = opened(browser, svc.url, viewport, [NONE])
        try:
            page.wait_for_timeout(4500)
            assert len(calls) == 1, "the page asked again by itself"
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_refusal_shows_nothing_and_the_page_stops_asking(browser, viewport):
    with service() as svc:
        context, page, calls = opened(browser, svc.url, viewport, [None])
        try:
            page.wait_for_timeout(500)
            page.evaluate("window.dispatchEvent(new Event('focus'))")
            page.wait_for_timeout(500)
            assert page.locator("#signin-code").inner_text() == ""
            assert len(calls) == 1, "the page kept asking a way that refused it"
        finally:
            context.close()
