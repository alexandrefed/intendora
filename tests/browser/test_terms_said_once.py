"""GR48 B: the page explains a term once, the first time it shows it. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

* A square's panel carries one line for its kind the first time a square of that kind is opened, never again for that kind, also after a reload.
* The legend names the four kinds by their contours and says what rests.
* Harvest (the menu's `Waiting for your harvest`) and Proposals each open with one line, shown the first time.
* No text overflows, at 390 and 1280, light and dark.
* One name per thing: the panel's key is `Open its 3x3`, the setup's list says `Test of done`.
"""

import pytest
from support_grid_pages import browser_only, chromium, open_page, wait_until
from support_panel_and_notice_pages import open_panel_of, serve_fix

pytestmark = browser_only

OVER = '[data-view="overview"]'
LINE = '[role="dialog"] [data-kind-line]'
CASES = [("phone", "light"), ("phone", "dark"), ("desktop", "light"), ("desktop", "dark")]
STEP_ONE, STEP_TWO = "s-clean-out", "s-x7"
MILESTONE_TEXT = "Milestone · a finish line someone could check, with a date. Its square shows the next step toward it."


@pytest.fixture  # its own store for each case: the kinds a person has met are kept in the store, so a store shared by cases would remember the last one's
def base_url(tmp_path_factory):
    with serve_fix(tmp_path_factory.mktemp("terms-b")) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def square(node_id):
    return f'{OVER} [data-node="{node_id}"]'


def close_panel(page):
    page.keyboard.press("Escape")
    assert wait_until(
        lambda: page.locator('[role="dialog"]').count() == 0 or not page.locator('[role="dialog"]').first.is_visible()
    )


def no_overflow(page, selector):
    assert page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth"), (
        "the page scrolls sideways"
    )
    bad = page.evaluate(
        "(s) => [...document.querySelectorAll(s)].filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => e.className)",
        selector,
    )
    assert not bad, bad


@pytest.mark.parametrize("viewport,scheme", CASES)
def test_a_kind_is_said_once_in_its_panel_and_not_again_after_a_reload(browser, base_url, viewport, scheme):
    phone = viewport == "phone"
    context, page = open_page(browser, base_url, viewport, scheme=scheme)
    try:
        open_panel_of(page, square(STEP_ONE), phone)
        lines = page.locator(LINE)
        assert lines.count() == 1
        assert lines.first.get_attribute("data-kind-line") == "step"
        assert lines.first.inner_text().startswith("Step · ")
        no_overflow(page, '[role="dialog"], [role="dialog"] *')
        close_panel(page)
        open_panel_of(page, square(STEP_TWO), phone)  # a second square of the same kind: nothing
        assert page.locator(LINE).count() == 0
        close_panel(page)
        open_panel_of(page, square("m-cook-three"), phone)  # another kind: its own line
        assert page.locator(LINE).first.inner_text() == MILESTONE_TEXT
        close_panel(page)
        page.reload(wait_until="load")
        page.wait_for_selector('[role="gridcell"][data-node]')
        open_panel_of(page, square(STEP_ONE), phone)
        assert page.locator(LINE).count() == 0, "said again after a reload"
        close_panel(page)
        open_panel_of(page, square("m-cook-three"), phone)
        assert page.locator(LINE).count() == 0
    finally:
        context.close()


@pytest.mark.parametrize("viewport,scheme", CASES)
def test_the_legend_names_the_four_kinds_by_their_contours(browser, base_url, viewport, scheme):
    context, page = open_page(browser, base_url, viewport, scheme=scheme)
    try:
        kinds = page.eval_on_selector_all(
            ".legend .lg-kind", "els => els.map(e => [e.dataset.contour, e.nextElementSibling.textContent])"
        )
        assert kinds == [
            ["dashed", "Repeats"],
            ["solid", "Once, a few minutes"],
            ["double", "Steps to one result"],
            ["fold", "A finish line with a date"],
        ]
        assert page.eval_on_selector_all(
            ".legend .lg-ic", "els => els.map(e => [e.dataset.icon, e.nextElementSibling.textContent])"
        ) == [["moon", "Rests today"]]
        no_overflow(page, ".legend, .legend *")
    finally:
        context.close()


@pytest.mark.parametrize("viewport,scheme", CASES)
def test_harvest_and_proposals_open_with_one_line_the_first_time(browser, base_url, viewport, scheme):
    phone = viewport == "phone"
    context, page = open_page(browser, base_url, viewport, scheme=scheme)
    try:
        for item, region, words in (
            (
                "proposals",
                '[data-list="proposals"]',
                "Things your AI suggested. None is on your grid until you keep it, with your reason.",
            ),
            (
                "awaiting",
                '[data-list="awaiting"]',
                "Work an agent says it finished waits here. Harvest counts it on its square; Reopen sends it back.",
            ),
        ):
            for round_ in (1, 2):
                page.locator("#menu-button").tap() if phone else page.locator("#menu-button").click()
                row = page.locator(f'#main-menu [data-item="{item}"]')
                row.tap() if phone else row.click()
                page.wait_for_selector(region)
                found = page.locator(f"{region} [data-kind-line]")
                assert found.count() == (1 if round_ == 1 else 0), (item, round_)
                if round_ == 1:
                    assert found.first.inner_text() == words
                no_overflow(page, f"{region}, {region} *")
                back = page.locator(f'{region} [data-action="close"], {region} [data-action="back"]')
                back.first.tap() if phone else back.first.click()
                assert wait_until(lambda region=region: page.locator(region).count() == 0)
    finally:
        context.close()


def test_one_name_per_thing_on_the_panel_key(browser, base_url):
    context, page = open_page(browser, base_url, "desktop")
    try:
        open_panel_of(page, square("m-cook-three"), False)
        words = page.eval_on_selector_all('[role="dialog"] button', "els => els.map(e => e.textContent.trim())")
        assert "Open block" not in words
        assert page.locator(".legend").inner_text().count("open its 3x3") == 1
    finally:
        context.close()
