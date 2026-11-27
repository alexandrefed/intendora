"""Slice 2m, review finding 2 in a real browser: a write that says it belongs to another day makes the page re-read. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run on the box:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_write_day_browser_2m.py

Service: `create_app` over tests/fixtures/demo-grid.json with a clock the test moves (as test_day_change_and_retry.py does), the day starting
Monday 2026-12-07 10:00 Europe/Lisbon. The page's rollover timer is set from the service's `next_day_start_at` (a real-clock wait of days), so it
does not fire during the test, and no `visibilitychange` is sent: the ONLY thing that can make the page re-read after the tap is the `day` the
write answers with. `h-cook-supper` is a daily Habit with target 1, in the block of the related Goal g-meals.
  * must re-read: the clock moves to Tuesday before the tap; the answer's `day` is not the page's, so a GET /api/day follows the POST, and the
    square shows the NEW day's state.
  * must not re-read (twin): the same tap on the same day is applied from the patch, with no GET /api/day after the POST.
"""

import os
from urllib.parse import urlsplit

import pytest
from test_day_change_and_retry import HABIT, service  # noqa: F401, F811  (the service fixture and the Habit of the sibling file)

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: browser test machine only (INTENDORA_BROWSER=1)"
    ),
]
BADGE = HABIT + " .badge"
DONE = HABIT + ' button[data-action="done"]'


@pytest.fixture
def phone(service):  # noqa: F811
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
        page = context.new_page()
        page.goto(service[0] + "/")
        page.set_default_timeout(10000)
        page.expect = sync_api.expect
        page.log = []  # (method, path) of every request, in order
        page.on("request", lambda r: page.log.append((r.method, urlsplit(r.url).path)))
        yield page
        browser.close()


def open_meals(page):
    page.locator('[data-node="g-meals"]').tap()
    page.expect(page.locator(HABIT)).to_be_visible()


def after_the_post(page):
    seen = [e for e in page.log]
    i = max(i for i, (m, p) in enumerate(seen) if m == "POST" and p == "/api/ops/record_event")
    return seen[i + 1 :]


def test_a_write_of_a_new_day_makes_the_page_read_the_day_again(phone, service):  # noqa: F811
    page, expect = phone, phone.expect
    clock = service[2]
    open_meals(page)
    expect(page.locator(BADGE)).to_have_text("0/1")
    clock.advance(days=1)  # the phone wakes up on Tuesday and taps before anything re-read the day
    with page.expect_request(lambda r: r.method == "GET" and urlsplit(r.url).path == "/api/day", timeout=8000):
        page.locator(DONE).tap()  # the event is waited for, not a time: a re-read follows the write, or this times out
    expect(page.locator(BADGE)).to_have_text("1/1")  # and it shows Tuesday's state of the Habit


def test_a_write_of_the_same_day_is_applied_from_its_patch_without_a_new_read(phone):  # the twin
    page, expect = phone, phone.expect
    open_meals(page)
    expect(page.locator(BADGE)).to_have_text("0/1")
    with page.expect_response(lambda r: urlsplit(r.url).path == "/api/ops/record_event"):
        page.locator(DONE).tap()
    expect(page.locator(BADGE)).to_have_text("1/1")
    page.wait_for_timeout(1000)  # lets Playwright deliver events: a re-read, if the page made one, would be logged by now
    assert ("GET", "/api/day") not in after_the_post(page), after_the_post(page)
