"""The browser's own Back button (a phone's Back) closes what is open instead of leaving the app: a card, then a 3x3 back to the 9x9, then a menu page.

With nothing open it behaves as the browser does (it leaves). Closing by the thing's own key leaves no stale history entry, going forward never reopens
anything, and a link from the AI (`#open=`, `#see=`) still opens its view. Touch emulation on a phone. BROWSER TEST MACHINE ONLY.
"""

import pytest
from support_card import serve_sheets
from support_grid_pages import at_view, browser_only, chromium, dialogs, open_page, tap, wait_until
from support_panel_and_notice_pages import open_panel_of, settle

pytestmark = browser_only

PILLAR = "g-meals"
DIALOG = '[role="dialog"]'


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


@pytest.fixture
def app(browser, tmp_path):
    with serve_sheets(tmp_path) as url:
        context, page = open_page(browser, url, "phone")
        page.wait_for_selector('[data-view="overview"] [data-node]')
        page.wait_for_timeout(600)
        try:
            yield url, page
        finally:
            context.close()


def left_the_app(page):
    return wait_until(lambda: page.url == "about:blank", 4)


def in_the_app(page):
    return page.url.split("#")[0].endswith("/app") and page.locator("h1", has_text="Intendora").count() == 1


def test_back_closes_a_card_and_the_page_is_still_intendora(app):
    url, page = app
    open_panel_of(page, '[data-view="overview"] [data-node="s-clean-out"]', True)
    settle(page)
    assert dialogs(page) == 1
    page.go_back()
    assert wait_until(lambda: dialogs(page) == 0, 4), "Back did not close the card"
    assert in_the_app(page), page.url


def test_forward_does_not_reopen_the_card(app):
    url, page = app
    open_panel_of(page, '[data-view="overview"] [data-node="s-clean-out"]', True)
    settle(page)
    page.go_back()
    assert wait_until(lambda: dialogs(page) == 0, 4)
    page.go_forward()
    page.wait_for_timeout(800)
    assert dialogs(page) == 0, "Forward reopened the card"
    assert in_the_app(page)


def test_back_leaves_a_3x3_for_the_9x9(app):
    url, page = app
    tap(page, page.locator(f'[data-view="overview"] [data-node="{PILLAR}"]').first, True)
    at_view(page, "block")
    page.wait_for_timeout(600)
    page.go_back()
    at_view(page, "overview", seconds=5)
    assert in_the_app(page)
    page.go_forward()
    page.wait_for_timeout(800)
    at_view(page, "overview")


def test_back_closes_a_card_over_a_3x3_then_the_3x3(app):
    url, page = app
    open_panel_of(page, f'[data-view="overview"] [data-node="{PILLAR}"]', True)  # the pillar's 3x3, then its card
    settle(page)
    assert dialogs(page) == 1
    page.go_back()
    assert wait_until(lambda: dialogs(page) == 0, 4), "the first Back did not close the card"
    at_view(page, "block")
    page.go_back()
    at_view(page, "overview", seconds=5)
    assert in_the_app(page)


def test_back_leaves_a_menu_page(app):
    url, page = app
    tap(page, page.locator("#menu-button"), True)
    page.wait_for_timeout(300)
    tap(page, page.locator('[role="menuitem"][data-item="traceability"]'), True)
    assert wait_until(lambda: page.locator('[data-view="overview"]').count() == 0, 5), "the menu page did not open"
    page.go_back()
    assert wait_until(lambda: page.locator('[data-view="overview"]').count() == 1, 5), (
        "Back did not leave the menu page"
    )
    assert in_the_app(page)


def test_with_nothing_open_back_is_the_browsers_own(app):
    url, page = app
    page.go_back()
    assert left_the_app(page), page.url


def test_closing_a_card_by_its_own_key_leaves_no_stale_entry(app):
    url, page = app
    open_panel_of(page, '[data-view="overview"] [data-node="s-clean-out"]', True)
    settle(page)
    page.keyboard.press("Escape")
    assert wait_until(lambda: dialogs(page) == 0, 4)
    page.wait_for_timeout(500)
    page.go_back()
    assert left_the_app(page), "a stale history entry was left by the card"


def test_closing_a_3x3_by_its_own_key_leaves_no_stale_entry(app):
    url, page = app
    tap(page, page.locator(f'[data-view="overview"] [data-node="{PILLAR}"]').first, True)
    at_view(page, "block")
    page.wait_for_timeout(600)
    tap(page, page.locator('[data-view="block"] [data-action="overview"]:visible').first, True)
    at_view(page, "overview", seconds=5)
    page.wait_for_timeout(500)
    page.go_back()
    assert left_the_app(page), "a stale history entry was left by the 3x3"


def test_a_link_from_the_ai_still_opens_its_view(app):
    url, page = app
    page.goto("about:blank")  # a link is followed from outside the page, so the page loads afresh
    page.goto(f"{url}/app#open={PILLAR}")
    at_view(page, "block", seconds=6)
    assert "#" not in page.url, page.url
    page.go_back()  # the link's own view is left by Back
    at_view(page, "overview", seconds=5)
    assert in_the_app(page)
    page.goto("about:blank")
    page.goto(f"{url}/app#see=settings")
    assert wait_until(lambda: page.locator('[data-view="overview"]').count() == 0, 6), (
        "the settings link opened nothing"
    )
    assert "#" not in page.url
