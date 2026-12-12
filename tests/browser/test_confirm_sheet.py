"""Step 9d: the confirmation sheet asks "Is this true now?" against the test of done, with its evidence.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_confirm_sheet.py

Source: Story 8.4 (and 8.3 for what the operation does), EXPERIENCE.md (wording in backticks is product copy, word for word),
DESIGN.md (one primary key per screen, at least 56 px; low keys), the reference view "Confirmation sheet for the Milestone Half
in 1:55". The grid is `support_confirm_sheet.grid_9d()`: the demo grid plus the nodes each arm needs (its docstring says which). Every check
runs on a phone (390x844, touch) and, where the arm is about layout or the keyboard, at 1280x800 too. The day is Monday 2026-12-07.

DOM contract the builder implements (derived; the tests rely on exactly these):
  * The panel of a Goal or Milestone that is not ongoing offers `button[data-action="confirm_achieved"]` with the text `Reached?`
    (class "row", not disabled), before `Details`, whether or not the node is ready. No other node type and no ongoing Goal has it.
  * Choosing it opens the confirmation sheet: the one visible `[role="dialog"]` is now `[role="dialog"][data-sheet="confirm"]`, with
    `aria-modal="true"`, an accessible name, class "sheet" (the panel is no longer shown). On a phone it rests fully up (translateY 0).
    Focus moves inside it when it opens. A focus trap: Tab and Shift+Tab never leave it. The trap exists only on this sheet: the
    plain node panel (and any other sheet) keeps its own behaviour, and the trap is gone once this sheet is closed.
  * Inside the sheet, each part is an element with `data-section`:
        title            (the node's title is also the heading: `get_by_role("heading", name=<title>)`)
        test-of-done     the test of done word for word
        floor, stretch   only when written on the node (a node with neither shows neither element); the words as written
        evidence         Milestones achieved beneath it with their date, Habit records, links to agents' work (acknowledged work)
        open-work        the supporting work still open (titles); nothing done, achieved or Habit-only listed
        agent-work       agent work awaiting acknowledgement (titles)
        what-stays       `What stays`: the supporting nodes that also support another live parent (titles)
        successor        only when a successor's reason is carried: `Carried from <predecessor's title>`, the carried words,
                         `Use these words` (a button), and an edit field `[data-field="successor-reason"]` (textarea or input)
    Below all of them, the question `Is this true now?` and three keys, found by role and name: `Yes, reached` carries
    `data-key="primary"` (the only one in the sheet, at least 56 px tall); `Not yet` and `Reached another way` carry `data-key="low"`
    (at least 44 px tall). Nothing is written by opening the sheet, by `Use these words`, by typing in the edit field, or by choosing
    `Reached another way` (that one asks first).
  * `Yes, reached` posts `confirm_achieved` with `{node_id, outcome: "yes", idempotency_key}` and, when the person chose to use the carried
    words or wrote words of their own, `reason` with those words. Nothing in the grid changes until the answer comes back; then the squares
    named by the answer's patch are repainted (no reload), and the sheet shows `[data-part="receipt"]`: the word `Achieved`, the date,
    `[data-part="successor"]` naming the successor when there is one, a `History` link or button and a `Undo` button (what Undo does is the
    next step's). The receipt paints the achieved node as a square `[data-node="<id>"][data-state="achieved"]` (the default achieved look:
    a `[data-mark="check"]`, the date as text inside the square, `Achieved` in its accessible name, `--h` 0px for a Milestone and 6px for a Goal).
  * `Reached another way`, when the node has open children, shows the two choices `[data-choice="archive"]` and `[data-choice="keep"]`
    (buttons, at least 44 px) with the titles of the open work, before anything is written; the choice posts `outcome: "another_way"`
    with `open_children` set to `archive` or `keep`.
  * A refusal by the service (for instance a node already confirmed elsewhere) shows its words in the sheet inside `[role="alert"]` (or
    `[data-part="refusal"]`), shows no receipt and patches nothing.
  * `Not yet` closes the sheet; nothing is written and nothing is marked. Esc closes it too. On close focus returns to the square that
    opened the panel (the same grid cell).
"""

import os
import re

import pytest
from support_panel_and_notice_pages import open_panel_of as fix7_open_panel_of
from support_polling import let_the_page_idle, poll_settled, poll_until

from conftest import mod  # noqa: F401  (keeps the rootdir on the path the same way the other browser tests do)
from support_confirm_sheet import (
    AGENT_LINK_OK,
    CARRY_REASON,
    PERSON_REASON,
    get_json,
    live_link,
    serve_9d,
    snapshot,
    unchanged,
)

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

SHEET = '[role="dialog"][data-sheet="confirm"]'
RECEIPT = SHEET + ' [data-part="receipt"]'
CONFIRM_KEY = '[role="dialog"] button[data-action="confirm_achieved"]'
DATE = re.compile(r"7 Dec|Dec 7|2026-12-07|07/12|12/07|7/12")
NOT_REACHED_WORDS = ("not reached", "unreached", "missed", "failed", "fell short", "not yet reached", "not met")
LEAKS = ("undefined", "null", "none", "nan")
WATCHED = [
    "m-cook-three", "m-dinner-party", "m-dinner-party-2", "m-carry", "m-carry-next", "m-solo", "m-arch", "m-arch-c1",
    "m-arch-c2", "m-keep", "m-keep-c1", "g-sauce", "g-sauce-next", "g-health", "m-ready", "g-meals",
]  # fmt: skip

VISIBLE_DIALOGS = """() => [...document.querySelectorAll('[role="dialog"]')].filter((e) => {
  const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
  return !e.hidden && s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0
    && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth;
}).length"""
TY = """() => { const d = [...document.querySelectorAll('[role="dialog"]')].find((e) => e.getBoundingClientRect().width > 0);
  if (!d) return 0; const t = getComputedStyle(d).transform; return t && t !== 'none' ? new DOMMatrix(t).m42 : 0; }"""
IN_DIALOG = "() => !!(document.activeElement && document.activeElement.closest('[role=\"dialog\"]'))"
IN_SHEET = (
    '() => !!(document.activeElement && document.activeElement.closest(\'[role="dialog"][data-sheet="confirm"]\'))'
)
ACTIVE_ID = "() => { const a = document.activeElement; return a ? (a.id || a.textContent.trim().slice(0, 30) || a.tagName) : ''; }"


# ------------------------------------------------------------------ the service, the browser, the page
@pytest.fixture
def url(tmp_path):
    with serve_9d(tmp_path) as served:
        yield served


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


BLOCK_CENTRES = {"2-2", "2-5", "2-8", "5-2", "5-5", "5-8", "8-2", "8-5", "8-8"}


class Page:
    """One page on /app and what the arms do with it."""

    def __init__(self, browser, url, viewport):
        self.phone = viewport == "phone"
        self.url = url
        self.context = browser.new_context(
            viewport={"width": 390, "height": 844} if self.phone else {"width": 1280, "height": 800},
            has_touch=self.phone,
            is_mobile=self.phone,
        )
        self.page = self.context.new_page()
        self.page.set_default_timeout(10000)
        self.page.goto(url + "/app", wait_until="load")
        self.page.wait_for_selector('[role="gridcell"][data-node]')
        self.page.evaluate("window.__same_page = true")
        # the page's own notes about what it showed (AD-21) land after the load: the tests compare against the store once they have
        poll_settled(lambda: get_json(url, "/api/day"), hold=0.5, seconds=6)

    def close(self):
        self.context.close()

    # -- plumbing
    def press(self, locator):
        locator.scroll_into_view_if_needed()
        locator.tap() if self.phone else locator.click()

    def wait(self, fn, seconds=4.0):
        return poll_until(
            lambda: (self.page.evaluate("true"), fn())[1], seconds
        )  # a Playwright call each round runs the routes' callbacks

    def dialogs(self):
        return self.page.evaluate(VISIBLE_DIALOGS)

    def settle(self):
        """The sheet's translateY once it has stopped moving."""
        return poll_settled(
            lambda: self.page.evaluate(TY),
            hold=0.25,
            seconds=5,
            same=lambda a, b: abs(a - b) < 0.05,
            what="the sheet never came to rest",
        )

    @property
    def sheet(self):
        return self.page.locator(SHEET)

    def key(self, name):
        return self.sheet.get_by_role("button", name=name, exact=True)

    def cell_of(self, node_id):
        sq = self.page.locator(f'[role="grid"] [data-node="{node_id}"]')
        assert sq.count() >= 1, node_id
        return sq.first.get_attribute("data-cell")

    def node_at(self, cell):
        return self.page.locator(f'[role="gridcell"][data-cell="{cell}"]').get_attribute("data-node")

    def on_grid(self, node_id):
        return self.page.locator(f'[role="grid"] [data-node="{node_id}"]').count()

    # -- the panel and the sheet
    def has_a_3x3(self, node_id):
        """A Goal has a 3x3 to travel to on the grid shown when the grid has a block centred on it (cells 2-2, 2-5, 2-8, 5-2, 5-5, 5-8, 8-2, 8-5, 8-8)."""
        cells = self.page.eval_on_selector_all(
            f'[role="grid"] [role="gridcell"][data-node="{node_id}"]', "els => els.map(e => e.dataset.cell)"
        )
        return any(c in BLOCK_CENTRES for c in cells)

    def open_panel(self, node_id):
        cell = self.cell_of(node_id)
        selector = f'[role="gridcell"][data-cell="{cell}"]'
        is_goal = self.page.locator(selector).first.get_attribute("data-type") == "goal"
        if is_goal and self.has_a_3x3(node_id):
            # decision 0013: a Goal with a 3x3 travels there and its panel opens from inside it
            fix7_open_panel_of(self.page, selector, self.phone)
        else:
            # a Goal with no 3x3 on the grid shown (decision 0013, 29 Nov) opens its panel like any other square
            sq = self.page.locator(selector)
            sq.tap() if self.phone else sq.click()
        assert self.wait(lambda: self.dialogs() == 1), f"no panel opened for {node_id}"
        return cell

    def expand_panel(self):
        """The card has no handle: a key that stands behind `More` is reached by opening it, as a person does."""
        more = self.page.locator('[role="dialog"] [data-more]')
        if more.count() and more.first.get_attribute("aria-expanded") == "false":
            more.first.tap() if self.phone else more.first.click()
            self.settle()

    def open_confirm(self, node_id):
        cell = self.open_panel(node_id)
        self.expand_panel()
        self.press(self.page.locator(CONFIRM_KEY))
        self.page.wait_for_selector(SHEET, state="visible")
        if self.phone:
            self.settle()
        return cell

    def leave_confirm(self):
        """Esc from the confirmation goes back one level, to the square's own panel (the sheet's way back); a second Esc closes the sheet."""
        self.page.keyboard.press("Escape")
        assert self.wait(lambda: self.page.locator(SHEET).count() == 0 and self.dialogs() == 1), (
            "Esc did not go back to the panel"
        )
        self.page.keyboard.press("Escape")

    def hold_confirm(self):
        """Hold the confirm_achieved request when the page makes it. Returns (bodies, held routes)."""
        bodies, held = [], []

        def handler(route):
            bodies.append(route.request.post_data_json)
            held.append(route)

        self.page.route("**/api/ops/confirm_achieved", handler)
        return bodies, held

    def watch_confirm(self):
        """Let the confirm_achieved request through, and keep what the page sent."""
        bodies = []

        def handler(route):
            bodies.append(route.request.post_data_json)
            route.continue_()

        self.page.route("**/api/ops/confirm_achieved", handler)
        return bodies

    def sheet_text(self):
        return self.sheet.inner_text()


@pytest.fixture(params=["phone", "desktop"])
def both(request, browser, url):
    p = Page(browser, url, request.param)
    yield p
    p.close()


@pytest.fixture
def phone(browser, url):
    p = Page(browser, url, "phone")
    yield p
    p.close()


def section(p, name):
    return p.sheet.locator(f'[data-section="{name}"]')


def no_sideways_scroll(p):
    assert p.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "the page scrolls sideways"


# ------------------------------------------------------------------ the panel offers `Reached?` only where it should
@pytest.mark.parametrize("node_id", ["g-health", "h-cook-supper", "s-clean-out", "q-knife"])
def test_an_ongoing_goal_a_habit_a_step_and_a_quest_never_offer_confirm_achieved(both, node_id):
    """must-refuse: g-health is an ongoing Goal; the others are not Goals or Milestones."""
    both.open_panel(node_id)
    assert both.page.locator(CONFIRM_KEY).count() == 0
    assert "Reached?" not in both.page.locator('[role="dialog"]').inner_text()


@pytest.mark.parametrize("node_id", ["m-cook-three", "m-ready", "g-sauce", "g-pantry", "g-kitchen"])
def test_a_goal_or_a_milestone_offers_confirm_achieved_ready_or_not(both, node_id):
    """must-allow beside the refusals: m-cook-three has open work (not ready), m-ready is ready, the others are Goals."""
    both.open_panel(node_id)
    keys = both.page.locator(CONFIRM_KEY)
    assert keys.count() == 1
    assert keys.inner_text().strip() == "Reached?"
    assert "row" in keys.get_attribute("class").split()
    assert keys.is_enabled() and keys.get_attribute("aria-disabled") != "true"
    names = both.page.eval_on_selector_all(
        '[role="dialog"] button:not(.x)', "els => els.map(e => e.textContent.replace(/\\s+/g, ' ').trim())"
    )
    if "Details" in names:
        assert names.index("Reached?") < names.index("Details"), names


# ------------------------------------------------------------------ the sheet opens, and what it holds
def test_choosing_confirm_achieved_opens_one_modal_sheet_in_place_of_the_panel(both):
    cell = both.open_confirm("m-cook-three")
    assert both.dialogs() == 1, "the panel and the sheet are both showing"
    sheet = both.sheet
    assert sheet.get_attribute("aria-modal") == "true"
    assert sheet.get_attribute("aria-label") or sheet.get_attribute("aria-labelledby")
    assert "sheet" in sheet.get_attribute("class").split()
    assert both.page.locator(CONFIRM_KEY).count() == 0, "the panel's own keys are still on the page"
    assert both.page.evaluate(IN_SHEET), "focus did not move into the sheet"
    assert sheet.get_by_role("heading", name="Three suppers cooked in a week").count() >= 1
    if both.phone:
        assert abs(both.settle()) <= 2.0, "the confirmation sheet does not rest fully up"
        box = sheet.bounding_box()
        assert box["x"] >= -0.5 and box["x"] + box["width"] <= 390.5
    no_sideways_scroll(both)
    assert cell  # the square that opened it is remembered by the page: the focus tests below read it


def test_the_sheet_shows_the_title_and_the_test_of_done_word_for_word_and_the_floor_and_stretch_as_written(both):
    both.open_confirm("m-cook-three")
    assert (
        section(both, "test-of-done").inner_text().count("Three different suppers cooked from scratch in seven days.")
        == 1
    )
    assert "Two suppers." in section(both, "floor").inner_text()
    stretch = section(both, "stretch").inner_text()
    assert "Four suppers." in stretch
    assert not any(w in stretch.lower() for w in NOT_REACHED_WORDS), (
        stretch
    )  # a stretch not reached is shown as written
    text = both.sheet_text().lower()
    assert not any(re.search(rf"\b{w}\b", text) for w in LEAKS), "a missing value leaked into the words"


def test_a_goal_shows_its_own_floor_and_stretch_and_the_centre_goal_its_longer_test(both):
    both.open_confirm("g-sauce")
    assert "I can make the five mother sauces without a recipe." in section(both, "test-of-done").inner_text()
    assert "Two sauces." in section(both, "floor").inner_text()
    assert "All five, for guests." in section(both, "stretch").inner_text()
    both.leave_confirm()
    assert both.wait(lambda: both.dialogs() == 0)
    both.open_confirm("g-kitchen")
    assert "five evenings in the last week of March" in section(both, "test-of-done").inner_text()
    assert "Three home-cooked suppers a week." in section(both, "floor").inner_text()
    assert "A supper for six friends, cooked start to finish." in section(both, "stretch").inner_text()


def test_a_node_with_no_floor_and_no_stretch_shows_neither_and_nothing_of_another_node(both):
    """must-refuse (nothing invented, nothing from m-cook-three) beside the arm above that shows both."""
    both.open_confirm("m-solo")
    assert both.sheet.locator('[data-section="floor"]').count() == 0
    assert both.sheet.locator('[data-section="stretch"]').count() == 0
    assert "Spice jars sorted is true." in section(both, "test-of-done").inner_text()
    text = both.sheet_text()
    for other in ("Two suppers.", "Four suppers.", "A shopping list I trust", "Find a recipe book"):
        assert other not in text, other


def test_the_sheet_lists_the_evidence_with_dates_the_habit_records_and_the_agents_links(both):
    both.open_confirm("m-cook-three")
    evidence = section(both, "evidence")
    text = evidence.inner_text()
    assert "First supper cooked" in text, "the Milestone achieved beneath it is evidence"
    assert DATE.search(text), f"the Milestone's date is not shown: {text!r}"
    assert "Write the list" not in text, "GR24: a Habit hangs under a Goal, so its record is no evidence of a Milestone"
    assert AGENT_LINK_OK in evidence.inner_html(), "an acknowledged agent's work is evidence, as a link"
    assert "Photograph the shelves" in text


def test_the_sheet_lists_the_open_work_the_agent_work_waiting_and_what_stays(both):
    both.open_confirm("m-cook-three")
    open_work = section(both, "open-work").inner_text()
    assert "A shopping list I trust" in open_work and "Buy a pan" in open_work
    for done in ("First supper cooked", "Choose three recipes", "Write the list", "Photograph the shelves"):
        assert done not in open_work, f"{done} is done or achieved or only a record, not open"
    waiting = section(both, "agent-work").inner_text()
    assert "Find a recipe book" in waiting
    assert "Photograph the shelves" not in waiting, "acknowledged work no longer waits"
    stays = section(both, "what-stays")
    assert "What stays" in stays.inner_text()
    assert "A shopping list I trust" in stays.inner_text()
    assert "Buy a pan" not in stays.inner_text(), "a node with one parent does not stay"


def test_a_node_with_nothing_open_shows_no_open_work_no_waiting_agent_and_nothing_that_stays(both):
    """must-refuse twin of the arm above: m-ready has its one Step done and nothing else."""
    both.open_confirm("m-ready")
    text = both.sheet_text()
    for other in ("A shopping list I trust", "Find a recipe book", "Buy a pan"):
        assert other not in text, other
    for name in ("open-work", "agent-work", "what-stays"):
        found = both.sheet.locator(f'[data-section="{name}"]')
        assert found.count() == 0 or "Count the tins" not in found.inner_text(), name


def test_the_question_and_its_three_keys_with_one_primary_and_the_touch_sizes(both):
    both.open_confirm("m-cook-three")
    sheet = both.sheet
    question = sheet.get_by_text("Is this true now?", exact=True)
    assert question.count() == 1
    yes, notyet, other = both.key("Yes, reached"), both.key("Not yet"), both.key("Reached another way")
    for k in (yes, notyet, other):
        assert k.count() == 1
    assert yes.get_attribute("data-key") == "primary"
    assert notyet.get_attribute("data-key") == "low" and other.get_attribute("data-key") == "low"
    assert sheet.locator('[data-key="primary"]').count() == 1, "one primary key only"
    for k in (yes, notyet, other):
        k.scroll_into_view_if_needed()
    assert yes.bounding_box()["height"] >= 56 - 0.5
    assert notyet.bounding_box()["height"] >= 44 - 0.5 and other.bounding_box()["height"] >= 44 - 0.5
    # the question comes after everything it judges
    q_top = question.bounding_box()["y"] if question.is_visible() else None
    if q_top is not None:
        for name in ("test-of-done", "evidence", "open-work", "what-stays"):
            sec = both.sheet.locator(f'[data-section="{name}"]')
            if sec.count():
                assert sec.bounding_box()["y"] < q_top, name
    no_sideways_scroll(both)


# ------------------------------------------------------------------ the focus trap, only on this sheet
def test_the_focus_trap_holds_on_the_confirmation_sheet_going_forward_and_back(both):
    both.open_confirm("m-cook-three")
    assert both.page.evaluate(IN_SHEET)
    seen = set()
    for _ in range(40):
        both.page.keyboard.press("Tab")
        assert both.page.evaluate(IN_SHEET), "Tab left the confirmation sheet"
        seen.add(both.page.evaluate(ACTIVE_ID))
    assert len(seen) >= 3, f"the trap holds focus on one thing, it does not cycle: {seen}"
    for _ in range(12):
        both.page.keyboard.press("Shift+Tab")
        assert both.page.evaluate(IN_SHEET), "Shift+Tab left the confirmation sheet"


def test_the_plain_panel_has_no_focus_trap_and_the_trap_is_gone_once_the_sheet_closes(both):
    """must-allow beside the trap: the node panel's focus can leave it, before and after the confirmation sheet."""

    def leaves_the_panel():
        both.page.locator('[role="dialog"] button:not(.x)').first.focus()
        for _ in range(40):
            both.page.keyboard.press("Tab")
            if not both.page.evaluate(IN_DIALOG):
                return True
        return False

    both.open_panel("m-cook-three")
    assert leaves_the_panel(), "the plain panel traps focus"
    both.page.keyboard.press("Escape")
    assert both.wait(lambda: both.dialogs() == 0)
    both.open_confirm("m-cook-three")
    both.leave_confirm()
    assert both.wait(lambda: both.dialogs() == 0)
    both.open_panel("m-solo")
    assert leaves_the_panel(), "the trap outlived the confirmation sheet"


# ------------------------------------------------------------------ closing: Not yet, Esc, focus back on the square
def test_not_yet_closes_the_sheet_and_nothing_is_written_or_marked(both):
    before = snapshot(both.url, WATCHED)
    cell = both.open_confirm("m-cook-three")
    both.press(both.key("Not yet"))
    assert both.wait(lambda: both.dialogs() == 0), "Not yet did not close the sheet"
    assert both.sheet.count() == 0 or not both.sheet.is_visible()
    unchanged(before, snapshot(both.url, WATCHED), "Not yet changed something")
    assert both.page.locator('[data-node="m-cook-three"][data-state="achieved"]').count() == 0
    assert both.node_at(cell) == "m-cook-three"
    assert both.wait(
        lambda: both.page.evaluate("document.activeElement && document.activeElement.dataset.cell") == cell, seconds=6
    ), "focus did not return to the square"
    assert both.page.evaluate("document.activeElement.dataset.cell") == cell, "focus did not return to the square"


def test_esc_closes_the_sheet_changes_nothing_and_returns_focus_to_the_square(both):
    before = snapshot(both.url, WATCHED)
    cell = both.open_confirm("m-ready")
    both.leave_confirm()
    assert both.wait(lambda: both.dialogs() == 0)
    unchanged(before, snapshot(both.url, WATCHED))
    assert both.wait(
        lambda: both.page.evaluate("document.activeElement && document.activeElement.dataset.cell") == cell, seconds=6
    ), "focus did not return to the square"
    assert both.page.evaluate("document.activeElement.dataset.cell") == cell


def test_opening_the_sheet_writes_nothing(both):
    before = snapshot(both.url, WATCHED)
    both.open_confirm("m-carry")
    unchanged(before, snapshot(both.url, WATCHED))


# ------------------------------------------------------------------ Yes, reached: the commit, then the patch, then the receipt
def test_the_grid_and_the_sheet_change_only_after_the_commit_and_then_the_receipt_shows(both):
    cell = both.open_confirm("m-dinner-party")
    bodies, held = both.hold_confirm()
    both.press(both.key("Yes, reached"))
    assert both.wait(lambda: len(held) == 1), "Yes, reached did not send confirm_achieved"
    assert bodies[0]["node_id"] == "m-dinner-party" and bodies[0]["outcome"] == "yes"
    assert bodies[0].get("idempotency_key")
    assert not bodies[0].get("reason"), "no words were chosen, none are sent"
    let_the_page_idle(both.page)  # nothing was answered, so no square may be patched before the commit
    assert both.node_at(cell) == "m-dinner-party", "a square was patched before the transaction committed"
    assert both.page.locator(RECEIPT).count() == 0, "the receipt showed before the commit"
    assert both.on_grid("m-dinner-party-2") == 0
    held[0].continue_()
    both.page.wait_for_selector(RECEIPT, state="visible")
    receipt = both.page.locator(RECEIPT)
    text = receipt.inner_text()
    assert "Reached" in text and DATE.search(text), text
    assert "Second dinner, for six" in receipt.locator('[data-part="successor"]').inner_text()
    assert receipt.get_by_role("button", name="Undo", exact=True).count() == 0  # the one Undo is the notice's
    assert receipt.get_by_text("History", exact=True).count() >= 1
    assert (
        receipt.get_by_role("link", name="History").count() + receipt.get_by_role("button", name="History").count() >= 1
    )
    # the changed squares are in the grid, with no reload
    assert both.node_at(cell) == "m-dinner-party-2"
    assert both.on_grid("m-dinner-party") == 0
    assert both.page.evaluate("window.__same_page") is True
    # and the store agrees: the successor took the position with the reason written for it, as the person's
    link = live_link(both.url, "m-dinner-party-2", "g-kitchen")
    assert link is not None and link["reason"] == PERSON_REASON and link["reason_source"] == "person"
    assert get_json(both.url, "/api/node/m-dinner-party")["node"]["status"] == "achieved"
    no_sideways_scroll(both)


def test_a_node_with_no_successor_is_confirmed_with_a_receipt_and_no_error(both):
    both.open_confirm("m-solo")
    both.press(both.key("Yes, reached"))
    both.page.wait_for_selector(RECEIPT, state="visible")
    receipt = both.page.locator(RECEIPT)
    assert "Reached" in receipt.inner_text()
    assert receipt.locator('[data-part="successor"]').count() == 0
    # The page keeps an empty live region for its notices; what must not show is an alert with words in it.
    assert all(not (t or "").strip() for t in both.page.locator('[role="alert"]').all_inner_texts())
    assert get_json(both.url, "/api/node/m-solo")["node"]["status"] == "achieved"
    assert both.on_grid("m-solo") == 0


def test_a_refused_confirmation_changes_nothing_on_the_page_and_shows_the_rule(both):
    """must-refuse: the same node confirmed twice. The second time the service refuses; the page shows no receipt for it."""
    from support_confirm_sheet import post_op

    both.open_confirm("m-solo")
    first = post_op(both.url, "confirm_achieved", {"node_id": "m-solo", "outcome": "yes"})
    assert first["ok"] is True
    both.press(both.key("Yes, reached"))
    assert both.wait(lambda: "already" in both.sheet_text().lower() or "confirmed" in both.sheet_text().lower()), (
        "the refusal's own words are not shown"  # wait for the rule's words, not for any alert: one is there before the answer
    )
    assert both.page.locator(RECEIPT).count() == 0, "a refused confirmation was shown as achieved"
    assert both.sheet.locator('[role="alert"], [data-part="refusal"]').count() >= 1, "the refusal is not shown"
    assert "already" in both.sheet_text().lower() or "confirmed" in both.sheet_text().lower()


def test_the_receipt_paints_the_achieved_milestone_with_a_check_the_date_and_no_height(both):
    both.open_confirm("m-dinner-party")
    both.press(both.key("Yes, reached"))
    both.page.wait_for_selector(RECEIPT, state="visible")
    square = both.page.locator(RECEIPT + ' [data-node="m-dinner-party"][data-state="achieved"]')
    assert square.count() == 1
    assert square.locator('[data-mark="check"]').count() == 1
    assert DATE.search(square.inner_text()), "the date is not on the square"
    assert "Achieved" in square.get_attribute("aria-label")
    assert square.evaluate("e => getComputedStyle(e).getPropertyValue('--h').trim()") == "0px", (
        "an achieved Milestone is flush"
    )


def test_a_confirmed_goal_is_replaced_by_its_successor_and_painted_at_the_goal_height(both):
    cell = both.open_confirm("g-sauce")
    both.press(both.key("Yes, reached"))
    both.page.wait_for_selector(RECEIPT, state="visible")
    receipt = both.page.locator(RECEIPT)
    assert "Stocks and broths" in receipt.locator('[data-part="successor"]').inner_text()
    square = receipt.locator('[data-node="g-sauce"][data-state="achieved"]')
    assert square.count() == 1 and square.locator('[data-mark="check"]').count() == 1
    assert square.evaluate("e => getComputedStyle(e).getPropertyValue('--h').trim()") == "5px", (
        "a Goal keeps the goal-off height"
    )
    assert both.node_at(cell) == "g-sauce-next"
    assert both.on_grid("g-sauce") == 0


# ------------------------------------------------------------------ a carried reason: shown, and kept as carried unless the person says
def test_a_reason_written_by_the_person_shows_no_carried_words_and_no_use_these_words(both):
    """must-refuse beside the carried arms: m-dinner-party's successor has a placement reason of the person's."""
    both.open_confirm("m-dinner-party")
    text = both.sheet_text()
    assert "Carried from" not in text and "Use these words" not in text
    assert both.sheet.locator('[data-field="successor-reason"]').count() == 0


def test_a_successor_whose_reason_is_carried_shows_where_it_comes_from_and_the_two_ways_to_make_it_the_persons(both):
    both.open_confirm("m-carry")
    successor = section(both, "successor")
    text = successor.inner_text()
    assert "Carried from Shelf plan agreed" in text
    assert CARRY_REASON in text or successor.locator('[data-field="successor-reason"]').input_value() == CARRY_REASON
    assert successor.get_by_role("button", name="Use these words", exact=True).count() == 1
    assert successor.locator('[data-field="successor-reason"]').count() == 1


def test_left_alone_the_carried_reason_stays_carried_and_traceability_has_it(both):
    bodies = both.watch_confirm()
    both.open_confirm("m-carry")
    both.press(both.key("Yes, reached"))
    both.page.wait_for_selector(RECEIPT, state="visible")
    assert bodies[0]["node_id"] == "m-carry" and not bodies[0].get("reason")
    link = live_link(both.url, "m-carry-next", "g-pantry")
    assert link["reason"] == CARRY_REASON
    assert link["reason_source"].startswith("carried:"), (
        link
    )  # the source Traceability lists as `links_with_carried_reason`
    assert both.page.locator(RECEIPT + ' [data-part="successor"]').inner_text().count("Shelves labelled") >= 1


def test_use_these_words_writes_nothing_until_yes_and_then_the_words_are_the_persons(both):
    before = snapshot(both.url, WATCHED)
    bodies = both.watch_confirm()
    both.open_confirm("m-carry")
    both.press(section(both, "successor").get_by_role("button", name="Use these words", exact=True))
    let_the_page_idle(both.page)  # Use these words writes nothing
    unchanged(before, snapshot(both.url, WATCHED), "Use these words wrote before Yes")
    assert bodies == []
    both.press(both.key("Yes, reached"))
    both.page.wait_for_selector(RECEIPT, state="visible")
    assert bodies[0]["reason"] == CARRY_REASON
    link = live_link(both.url, "m-carry-next", "g-pantry")
    assert link["reason"] == CARRY_REASON and link["reason_source"] == "person"


def test_words_written_in_the_edit_field_are_the_persons_reason_for_the_successor(both):
    bodies = both.watch_confirm()
    both.open_confirm("m-carry")
    field = section(both, "successor").locator('[data-field="successor-reason"]')
    field.scroll_into_view_if_needed()
    field.fill("Labels first, then the shelves.")
    both.press(both.key("Yes, reached"))
    both.page.wait_for_selector(RECEIPT, state="visible")
    assert bodies[0]["reason"] == "Labels first, then the shelves."
    link = live_link(both.url, "m-carry-next", "g-pantry")
    assert link["reason"] == "Labels first, then the shelves." and link["reason_source"] == "person"


# ------------------------------------------------------------------ Reached another way: archive or keep, asked before anything is written
def test_reached_another_way_asks_archive_or_keep_before_anything_is_written(both):
    before = snapshot(both.url, WATCHED)
    both.open_confirm("m-arch")
    both.press(both.key("Reached another way"))
    both.page.wait_for_selector(SHEET + ' [data-choice="archive"]', state="visible")
    text = both.sheet_text()
    assert "Top cupboard cleared" in text and "Bottom cupboard cleared" in text, "the open work is not named"
    for choice in ("archive", "keep"):
        k = both.sheet.locator(f'[data-choice="{choice}"]')
        assert k.count() == 1 and k.evaluate("e => e.tagName") == "BUTTON"
        k.scroll_into_view_if_needed()
        assert k.bounding_box()["height"] >= 44 - 0.5
    assert both.page.locator(RECEIPT).count() == 0
    unchanged(before, snapshot(both.url, WATCHED), "asking wrote something")
    assert both.on_grid("m-arch") >= 1


def test_choosing_archive_archives_the_open_milestones_and_confirms(both):
    bodies = both.watch_confirm()
    both.open_confirm("m-arch")
    both.press(both.key("Reached another way"))
    both.page.wait_for_selector(SHEET + ' [data-choice="archive"]', state="visible")
    both.press(both.sheet.locator('[data-choice="archive"]'))
    both.page.wait_for_selector(RECEIPT, state="visible")
    assert (
        bodies[0]["node_id"] == "m-arch"
        and bodies[0]["outcome"] == "another_way"
        and bodies[0]["open_children"] == "archive"
    )
    for child in ("m-arch-c1", "m-arch-c2"):
        assert get_json(both.url, f"/api/node/{child}")["node"].get("archived_at"), child
    assert get_json(both.url, "/api/node/m-arch")["node"]["status"] == "achieved"
    assert "Reached" in both.page.locator(RECEIPT).inner_text()


def test_choosing_keep_leaves_the_open_milestones_as_they_are_and_confirms(both):
    """must-allow twin of archive."""
    bodies = both.watch_confirm()
    both.open_confirm("m-keep")
    both.press(both.key("Reached another way"))
    both.page.wait_for_selector(SHEET + ' [data-choice="keep"]', state="visible")
    both.press(both.sheet.locator('[data-choice="keep"]'))
    both.page.wait_for_selector(RECEIPT, state="visible")
    assert bodies[0]["outcome"] == "another_way" and bodies[0]["open_children"] == "keep"
    assert not get_json(both.url, "/api/node/m-keep-c1")["node"].get("archived_at")
    assert get_json(both.url, "/api/node/m-keep")["node"]["status"] == "achieved"
