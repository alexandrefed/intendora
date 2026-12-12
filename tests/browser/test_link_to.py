"""A link opens a view of the page: `#open=<id>` a 3x3, `#see=today|settings|weekly-review` a part of the page, once at load.
BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1). The page does nothing on the demo or when the hash means nothing, and the address bar is cleaned."""

import pytest
from support_grid_pages import FIRST_LOAD_MS, PHONE, at_view, browser_only, wait_until
from support_panel_and_notice_pages import serve_fix

pytestmark = browser_only

PILLAR = "g-meals"


def open_with(browser, url, fragment):
    context = browser.new_context(viewport=PHONE, has_touch=True, is_mobile=True)
    context.set_default_timeout(10000)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{url}/app{fragment}", wait_until="load", timeout=FIRST_LOAD_MS)
    page.wait_for_selector('[role="gridcell"][data-node]', timeout=FIRST_LOAD_MS)
    return context, page, errors


def hash_of(page):
    return page.evaluate("location.hash")


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve_fix(tmp_path_factory.mktemp("link")) as url:
        yield url


def test_open_shows_that_pillars_own_3x3_and_cleans_the_address(browser, base_url):
    context, page, errors = open_with(browser, base_url, f"#open={PILLAR}")
    try:
        at_view(page, "block")
        assert wait_until(lambda: hash_of(page) == "")
        assert errors == []
    finally:
        context.close()


def test_see_settings_shows_the_settings_screen(browser, base_url):
    context, page, errors = open_with(browser, base_url, "#see=settings")
    try:
        assert wait_until(lambda: page.locator("section.connectscreen:visible").count() == 1)
        assert wait_until(lambda: hash_of(page) == "")
        assert errors == []
    finally:
        context.close()


@pytest.mark.parametrize(
    "fragment", ["#see=today", "#see=glance"]
)  # an older link to the removed glance view opens Today
def test_see_today_brings_the_tray_into_view_on_a_phone(browser, base_url, fragment):
    context, page, errors = open_with(browser, base_url, fragment)
    try:
        tray = page.locator("section.tray")
        assert wait_until(lambda: hash_of(page) == "")

        def inside():
            box = tray.bounding_box()
            return bool(box) and box["y"] >= -1 and box["y"] < PHONE["height"]

        assert wait_until(inside)
        if page.locator("section.tray .tk").count():
            assert wait_until(lambda: page.evaluate("document.activeElement?.classList.contains('tk')"))
        assert errors == []
    finally:
        context.close()


@pytest.mark.parametrize("fragment", ["#open=no-such-thing", "#see=nothing", "#open=../../x", "#other"])
def test_a_hash_that_means_nothing_changes_nothing_and_logs_no_error(browser, base_url, fragment):
    context, page, errors = open_with(browser, base_url, fragment)
    try:
        at_view(page, "overview")
        assert page.locator("section.connectscreen:visible").count() == 0
        assert errors == []
    finally:
        context.close()


def test_on_the_demo_a_hash_does_nothing(browser, tmp_path):
    with serve_fix(tmp_path, demo=True) as url:
        context, page, errors = open_with(browser, url, f"#open={PILLAR}")
        try:
            at_view(page, "overview")
            assert errors == []
        finally:
            context.close()
