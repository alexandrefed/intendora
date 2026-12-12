# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""GR28, what a newcomer sees first, at 390 and 1280 wide. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run: lockf -k /tmp/intendora-mac-tests.lock env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest -q tests/browser/test_k_page2_first_screens.py
"""

import pytest
from support_page_steps import DESKTOP, PHONE, VIEWPORTS, Page, browser, service  # noqa: F401  (the fixture, by its exact name)
from test_g_setup_screen import served as blank
from test_setup_goals_choice import served as going_on

from conftest import mod

pytestmark = pytest.mark.skipif(
    __import__("os").environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)
INTRO = "Intendora puts one main goal in the centre of a 9x9 grid and breaks it down until each day shows what to do next, with your reason on every link."
HINT = "Tap a square to see what it is and why it is there"


def open_blank(browser, url, viewport):
    phone = viewport["width"] < 700
    context = browser.new_context(viewport=viewport, has_touch=phone, is_mobile=phone)
    page = context.new_page()
    page.set_default_timeout(12000)
    page.goto(url + "/app", wait_until="load")
    page.wait_for_selector("#setup [data-say]", state="visible")
    return context, page


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_1_the_empty_first_screen_says_what_intendora_is_above_the_question(browser, viewport):
    with blank() as (url, _world):
        context, page = open_blank(browser, url, viewport)
        try:
            intro = page.locator("#setup [data-intro]")
            assert intro.inner_text().strip() == INTRO
            assert intro.bounding_box()["y"] < page.locator("#setup [data-say]").bounding_box()["y"]
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_5_next_with_nothing_chosen_says_what_to_do_and_the_goal_is_not_asked_twice_in_the_same_words(
    browser, viewport
):
    with blank() as (url, _world):
        context, page = open_blank(browser, url, viewport)
        try:
            page.get_by_role("button", name="Next").click()
            first = page.locator("#setup [data-say]").inner_text()
            assert page.locator("#setup .sstatus").first.inner_text().strip() == "Write an answer first."
            page.locator("#setup textarea").first.fill("Pass the bar exam")
            page.get_by_role("button", name="Next").click()
            page.wait_for_function("(t) => document.querySelector('#setup [data-say]').innerText !== t", arg=first)
            # the typed words are also the goal's own words: the page does not ask "In your own words" (test_the_page_does_not_ask_the_goal_twice.py)
            assert "own words" not in page.locator("#setup [data-say]").inner_text()
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_2_the_tap_line_shows_until_the_first_tap_on_a_square_and_is_remembered(browser, viewport):
    with service() as svc:
        page = Page(browser, svc.url, viewport)
        try:
            hint = page.page.locator("[data-tap-hint]")
            assert hint.inner_text().strip() == HINT and hint.is_visible()
            assert hint.bounding_box()["y"] < page.page.locator(".board").bounding_box()["y"]
            page.hit(page.page.locator('.board [data-node="m-cook-three"], .board [role="gridcell"][data-node]').first)
            assert page.poll(lambda: page.page.locator("[data-tap-hint]").count() == 0), "the line stays after a tap"
            page.reload()
            assert page.page.locator("[data-tap-hint]").count() == 0, "the line comes back after a tap"
            assert page.errors == []
        finally:
            page.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_2_the_tap_line_shows_when_storage_fails(browser, viewport):
    with service() as svc:
        phone = viewport["width"] < 700
        context = browser.new_context(viewport=viewport, has_touch=phone, is_mobile=phone)
        context.add_init_script(
            "Object.defineProperty(window, 'localStorage', {get() { throw new Error('storage is off'); }});"
        )
        page = context.new_page()
        try:
            page.goto(svc.url + "/app", wait_until="load")
            page.wait_for_selector('[role="gridcell"][data-node]')
            assert page.locator("[data-tap-hint]").inner_text().strip() == HINT
        finally:
            context.close()


def test_2_square_titles_show_at_desktop_width_and_the_phone_keeps_the_icons(browser):
    with service() as svc:
        desktop = Page(browser, svc.url, DESKTOP)
        phone = Page(browser, svc.url, PHONE)
        try:
            names = desktop.page.locator(".board .sq-name:visible")
            side = desktop.page.locator(".board .sq").first.bounding_box()["width"]
            if side >= 56:  # a square under 56 px shows its icon alone, whatever the width of the screen
                assert names.count() > 0
                assert any(t.strip() for t in names.all_inner_texts())
            else:
                assert names.count() == 0
            assert phone.page.locator(".board .sq-name:visible").count() == 0
            box = phone.page.locator(".board").bounding_box()
            assert box["y"] + box["height"] <= PHONE["height"], (
                "the whole 9x9 no longer fits the first screen of a phone"
            )
            # Today's keys stand under the board, and the raised key with its Done is on the same screen
            tray = phone.page.locator("[data-tray]").bounding_box()
            assert tray["y"] >= box["y"] + box["height"] - 1, "today's keys are not under the board"
            done = phone.page.locator("[data-tray] .is-next .done").bounding_box()
            assert done["y"] + done["height"] <= PHONE["height"], (
                "the raised key's Done is below the first screen of a phone"
            )
        finally:
            desktop.close()
            phone.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_4_while_a_setup_goes_on_the_card_sits_above_the_grid(browser, tmp_path, viewport):
    with going_on(tmp_path) as (url, world, _needs):
        # no AI connected: the card asks at once (with an AI it folds to one line, see test_morning_after_setup)
        mod("ops.connections").revoke_ai(world.store, {"connection_id": world.connection}, actor="person", via="web")
        page = Page(browser, url, viewport)
        try:
            card = page.need("#setup-home [data-say]")
            board = page.page.locator(".board").first.bounding_box()
            asked = card.first.bounding_box()
            assert asked["y"] + asked["height"] <= board["y"], "the card is not above the grid"
            assert asked["y"] + asked["height"] <= viewport["height"], "the next question is below the first screen"
        finally:
            page.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_4_a_loaded_grid_shows_no_card(browser, viewport):
    with service() as svc:
        page = Page(browser, svc.url, viewport)
        try:
            page.settle()
            assert page.page.locator("#setup-home, #setup").count() == 0
        finally:
            page.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_7_the_title_on_a_parked_square_is_read_at_4_5_to_1(browser, viewport, scheme):
    with service() as svc:
        phone = viewport["width"] < 700
        context = browser.new_context(viewport=viewport, has_touch=phone, is_mobile=phone, color_scheme=scheme)
        page = context.new_page()
        try:
            page.goto(svc.url + "/app", wait_until="load")
            page.wait_for_selector('[role="gridcell"][data-node]')
            ratio = page.evaluate(
                """() => {
                  const el = document.querySelector('.board .sq.parked');
                  if (!el) return null;
                  const rgb = (s) => s.match(/[\\d.]+/g).slice(0, 3).map(Number);
                  const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
                  const lum = (c) => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
                  const cs = getComputedStyle(el);
                  const a = lum(rgb(cs.color)), b = lum(rgb(cs.backgroundColor));
                  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
                }"""
            )
            assert ratio is not None, "the demo has no parked square"
            assert ratio >= 4.5, ratio
        finally:
            context.close()
