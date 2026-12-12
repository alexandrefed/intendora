"""A square's card has a way back from every sub-sheet (a form, a list or a question that takes the card's place).
BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1). At 1280x800 and at 390x844 with touch.

THE DOM CONTRACT these tests rely on:
  * Every sub-sheet (the sheet's content replaced by a form, a list or a question: `What comes next`, `Reached?`, `Colour and icon`, the Add form of an empty square)
    carries, first in the dialog and at its top left, one key `button[data-action="back"]` that reads `Back`, at least 44 px tall. Pressing it, or Esc, puts the square's
    own sheet back as it was: the same keys, the same scroll, the focus on the key that opened the sub-sheet. Esc closes the sheet only from the first level.
    What was typed in a sub-sheet that is left is not kept, and leaving it asks nothing and writes nothing.
  * The first level has one block `[data-contents]` between the head (`.who`) and the keys. Its lines are `p[data-line=<name>]`: `test` (a Milestone's or a Goal's
    `Test of done`), `result` (a Quest's `Result`), `minimum`, `days`, `today` (a Habit), `size`, `day` (a Step), `squares` (a pillar or the main goal). Steps are
    `ol[data-steps] > li[data-state="done|next|later"]`, at most five, then `p[data-more]` `and N more`; with none, `p[data-none]` `No step yet.`
  * The keys: the one primary key first (`Done`, or `Reached?` when the square has no Done), then what is done most, then `What comes next`, `Details`, `Why`, `History`;
    after a gap `Move`, `Retire`, `Archive` as quieter rows (`data-action` move, retire, archive, class `quiet`).
Details, Why and History take the person out of the sheet to the page's own view, which has its own `Back`: they are not sub-sheets of it.
"""

import pytest
from support_card import serve_sheets
from support_followups import FIRST
from support_grid_pages import (
    at_view,
    browser_only,
    chromium,
    dialogs,
    open_page,
    reveal,
    sel,
    tap,
    wait_until,
)
from support_panel_and_notice_pages import (
    open_panel_of,
    press_key,
    settle,
)
from support_writes import persons_writes

pytestmark = browser_only

DIALOG = '[role="dialog"]'


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


@pytest.fixture
def url(tmp_path):
    with serve_sheets(tmp_path) as u:
        yield u


class Session:
    def __init__(self, browser, url, viewport):
        self.phone = viewport == "phone"
        self.context, self.page = open_page(browser, url, viewport)
        self.requests = []
        self.page.on("request", lambda r: self.requests.append(r))

    def close(self):
        self.context.close()

    def writes(self):
        return [r.url.split("/api/ops/")[1].split("?")[0] for r in persons_writes(self.requests)]


@pytest.fixture(params=["phone", "desktop"])
def s(request, browser, url):
    session = Session(browser, url, request.param)
    yield session
    session.close()


def overview(node_id):
    return f'[data-view="overview"] [data-node="{node_id}"]'


def open_panel(s, node_id):
    open_panel_of(s.page, overview(node_id), s.phone)
    return settle(s.page)


def keys(page):
    return page.eval_on_selector_all(
        f"{DIALOG} button:not(.x)",
        "els => els.map(e => [e.dataset.action || null, e.textContent.replace(/\\s+/g, ' ').trim()])",
    )


def actions(page):
    return [a for a, _ in keys(page)]


def active_action(page):
    return page.evaluate(
        "document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.action || null : null"
    )


def key(page, action):
    return page.locator(f'{DIALOG} button[data-action="{action}"]')


def back_key(page):
    return page.locator(f'{DIALOG} button[data-action="back"]')


def leave_overview(page):
    page.goto(page.url.split("/app")[0] + "/app", wait_until="load")
    page.wait_for_selector('[role="gridcell"][data-node]')


def scroll_of(page):
    return page.evaluate("document.querySelector('.sheet .in').scrollTop")


# ---------------------------------------------------------------------------------------------- 1. the way back
SUB_SHEETS = [
    ("a Milestone's next one", FIRST, "add_successor"),
    ("a Milestone's confirmation", FIRST, "confirm_achieved"),
    ("a pillar's next one", "g-pantry", "add_successor"),
    ("a pillar's colour and icon", "g-pantry", "colour_icon"),
    ("the main goal's colour and icon", "g-kitchen", "colour_icon"),
]


@pytest.mark.parametrize(("what", "node_id", "action"), SUB_SHEETS, ids=[w for w, _, _ in SUB_SHEETS])
def test_every_sub_sheet_has_a_back_key_that_returns_to_the_first_level(s, what, node_id, action):
    page = s.page
    open_panel(s, node_id)
    reveal(
        page, key(page, action)
    )  # a person opens `More` to reach the key; Back puts the card back as it was, `More` open
    first = keys(page)
    assert action in [a for a, _ in first], (what, first)
    assert back_key(page).count() == 0, "the first level has no Back"
    page.eval_on_selector(".sheet .in", "e => { e.scrollTop = 30; }")
    key(
        page, action
    ).scroll_into_view_if_needed()  # pressing a key brings it into view first; the card must come back to where it stood when it was pressed
    before_scroll = scroll_of(page)
    press_key(page, action, s.phone)
    assert wait_until(lambda: back_key(page).count() == 1), f"{what}: no Back key in the sub-sheet"
    settle(page)
    back = back_key(page)
    assert back.inner_text().strip() == "Back"
    box = back.bounding_box()
    assert box["height"] >= 44, box
    inner = page.locator(f"{DIALOG} button:not(.x)").first
    assert inner.get_attribute("data-action") == "back", "Back is the first key of the sub-sheet"
    sheet = page.locator(DIALOG).bounding_box()
    assert box["x"] - sheet["x"] < 40, "Back sits at the sheet's left"
    assert page.evaluate("document.documentElement.scrollWidth") <= page.viewport_size["width"]
    tap(page, back, s.phone)
    assert wait_until(lambda: back_key(page).count() == 0), "Back did not leave the sub-sheet"
    settle(page)
    assert dialogs(page) == 1, "Back must not close the sheet"
    assert keys(page) == first, "the first level is back with the same keys"
    assert active_action(page) == action, "focus is on the key that opened the sub-sheet"
    assert scroll_of(page) == before_scroll, "the scroll is where it was"
    assert not s.writes(), "going back writes nothing"


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_escape_goes_back_one_level_and_closes_only_from_the_first(browser, url, viewport):
    s = Session(browser, url, viewport)
    try:
        page = s.page
        open_panel(s, FIRST)
        reveal(page, key(page, "add_successor"))
        first = keys(page)
        press_key(page, "add_successor", s.phone)
        assert wait_until(lambda: back_key(page).count() == 1)
        page.keyboard.press("Escape")
        assert wait_until(lambda: back_key(page).count() == 0), "Esc left the sub-sheet"
        settle(page)
        assert dialogs(page) == 1 and keys(page) == first
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0), "Esc closes the sheet from its first level"
    finally:
        s.close()


@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_what_was_typed_in_a_sub_sheet_is_not_kept_and_nothing_is_asked_or_written(browser, url, viewport):
    s = Session(browser, url, viewport)
    try:
        page = s.page
        open_panel(s, FIRST)
        press_key(page, "add_successor", s.phone)
        assert wait_until(lambda: back_key(page).count() == 1)
        title = page.locator(DIALOG).get_by_label("Title", exact=True)
        title.fill("Something typed")
        tap(page, back_key(page), s.phone)
        assert wait_until(lambda: back_key(page).count() == 0)
        assert dialogs(page) == 1 and page.locator("[role=alertdialog]").count() == 0
        press_key(page, "add_successor", s.phone)
        assert wait_until(lambda: back_key(page).count() == 1)
        assert page.locator(DIALOG).get_by_label("Title", exact=True).input_value() == ""
        assert not s.writes()
    finally:
        s.close()


def test_a_tap_outside_closes_the_sheet_from_a_sub_sheet(s):
    page = s.page
    open_panel(s, FIRST)
    press_key(page, "add_successor", s.phone)
    assert wait_until(lambda: back_key(page).count() == 1)
    page.mouse.click(5, 5) if not s.phone else page.touchscreen.tap(5, 5)
    assert wait_until(lambda: dialogs(page) == 0), "a press outside closes the sheet, whatever its level"


@pytest.mark.parametrize(
    ("node_id", "kind"), [("s-clean-out", "Step"), ("h-cook-supper", "Habit"), ("q-knife", "Quest")]
)
def test_the_keys_that_leave_the_sheet_land_on_a_page_that_has_its_own_back(s, node_id, kind):
    """A Step, a Habit and a Quest have no sub-sheet; Details leaves the sheet for the square's page, whose `Back` returns to the grid."""
    page = s.page
    open_panel(s, node_id)
    assert "add_successor" not in actions(page) and "colour_icon" not in actions(page), kind
    press_key(page, "details", s.phone)
    at_view(page, "square")
    back = page.locator(f"{sel('square')} button.back")
    assert back.count() == 1 and back.bounding_box()["height"] >= 44
    tap(page, back, s.phone)
    at_view(page, "overview")
