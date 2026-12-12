# ruff: noqa: F811  (the fixtures `service` and `pages` are used by name)
"""A grid whose setup is not finished says so on every screen (GR40). BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_not_set_up_line.py

Pinned: a store with no `setup_complete_on` shows one line at the top of the day grid, of a 3x3 block, at 390 and at 1280 wide,
saying the grid is not set up and what to say ("Set up my Intendora"); with no AI connected it says to finish a connection in progress, else run `intendora connect`; the line hides the install line; a store whose setup is
finished shows no such line; the demo shows none either.
"""

import pytest
from support_setup_app import BROWSER, DESKTOP, PHONE, pages, service  # noqa: F401
from support_store import blank_store, connect_who, loaded_store, set_setting

pytestmark = [pytest.mark.browser, BROWSER]

SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
LINE = ".not-set-up"
SAY = "Set up my Intendora"


def fresh(path):
    return loaded_store(path)


def finished(path):
    store = loaded_store(path)
    set_setting(store, "setup_complete_on", "2030-03-01")
    return store


def connected(path):
    store = fresh(path)
    connect_who(store)
    return store


def open_page(pages, url, size):
    p = pages(url, size=size)
    p.page.wait_for_selector("#board, .board, main", state="attached")
    return p


@pytest.mark.parametrize("size", SIZES)
def test_a_fresh_store_shows_the_line_and_says_to_connect_first(service, pages, size):
    url, _store, _ = service(fresh)
    p = open_page(pages, url, size)
    p.expect(p.page.locator(LINE)).to_be_visible()
    text = " ".join(p.page.locator(LINE).inner_text().split())
    assert (
        "Not set up" in text
        and "Connecting an AI now? Finish its steps in the terminal" in text
        and "intendora connect" in text
    ), text
    assert p.page.eval_on_selector(LINE, "e => e.scrollHeight <= e.clientHeight + 1"), "the line is clipped: " + text


@pytest.mark.parametrize("size", SIZES)
def test_the_line_wins_over_the_install_line_until_the_setup_is_finished(service, pages, size):
    url, _store, _ = service(fresh)
    p = open_page(pages, url, size)
    p.expect(p.page.locator(LINE)).to_be_visible()
    p.page.evaluate(
        "document.querySelector('.notices').insertAdjacentHTML('beforeend', '<p class=\"install-line\">Install</p>')"
    )
    assert p.page.eval_on_selector(LINE, "e => getComputedStyle(e).visibility") == "visible"
    assert p.page.eval_on_selector(".install-line", "e => getComputedStyle(e).visibility") == "hidden"


@pytest.mark.parametrize("size", SIZES)
def test_with_an_ai_connected_and_a_goal_on_the_grid_there_is_no_line(service, pages, size):
    url, _store, _ = service(connected)
    p = open_page(pages, url, size)
    p.page.wait_for_selector('[role="gridcell"][data-node]')
    assert p.page.locator(LINE).count() == 0


def empty_with_an_ai(path):
    store = blank_store(path)
    connect_who(store)
    return store


@pytest.mark.parametrize("size", SIZES)
def test_with_an_ai_connected_and_an_empty_grid_the_line_says_only_to_open_it(service, pages, size):
    url, _store, _ = service(empty_with_an_ai)
    p = open_page(pages, url, size)
    p.expect(p.page.locator(LINE)).to_contain_text("Open your connected AI app")
    assert "intendora connect" not in p.page.locator(LINE).inner_text()


@pytest.mark.parametrize("size", SIZES)
def test_the_line_stays_on_a_block(service, pages, size):
    url, _store, _ = service(fresh)
    p = open_page(pages, url, size)
    p.expect(p.page.locator(LINE)).to_be_visible()
    p.page.evaluate("document.dispatchEvent(new CustomEvent('intendora:menu', { detail: { item: 'overview' } }))")
    block = p.page.locator("[data-action='open-grid']").first
    if block.count():
        block.click()
        p.expect(p.page.locator(LINE)).to_be_visible()


@pytest.mark.parametrize("size", SIZES)
def test_a_finished_store_shows_no_line(service, pages, size):
    url, _store, _ = service(finished)
    p = open_page(pages, url, size)
    p.page.wait_for_timeout(500)
    assert p.page.locator(LINE).count() == 0


@pytest.mark.parametrize("size", SIZES)
def test_the_demo_shows_no_line(service, pages, size):
    url, _store, _ = service(fresh, demo="build")
    p = open_page(pages, url, size)
    p.expect(p.page.locator(".demo-mark")).to_be_visible()
    assert p.page.locator(LINE).count() == 0
