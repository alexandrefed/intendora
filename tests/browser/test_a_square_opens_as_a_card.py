"""A press on a square opens a card in the middle of the screen, with the squares around it as smaller cards. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).
At 1280x800 and at 390x844 with touch, light and dark where the look is the point.

THE DOM CONTRACT these tests rely on (the card replaces the right-hand sheet and the bottom sheet):
  * The card is `[role="dialog"]` (class `sheet`), laid over a dimmed board (`.cardlayer > .scrim`). It sits in the middle of the screen: never docked to the right, never
    flush with the bottom. It grows out of the square pressed and shrinks back into it (no animation when the person asks for reduced motion).
  * Its top is the square made big: `.band` (also `.who`), the square's own face and contour, its title `h3`, its kind, where it stands. A Step that is done wears the check on a green face.
  * Under it, `[data-card-words]`: `[data-line=words]` (label `Your words`, a Quest's `Result, in your words`, a Habit's `Minimum, in your words`), `[data-line=when]` (`Date`, a Habit's `When`)
    and `[data-line=why]` (`Why it matters`); a line the square has nothing for is hidden.
  * One primary key, `[data-primary]`, first among the keys: `Done` (`Done next step` for a Quest or a Milestone that has a step), `Reached?` when the square has no Done. Under it a quiet `[data-more]`
    (`More`, then `Fewer` while open) opens the rest, each key still `button[data-action]`, with the plain words of the table in the brief; each opens inside the card with a `Back`.
  * A Quest or a Milestone says, above the key, `p[data-card-next]`: `1 of 2 today. Next: <step>` until the day's number is reached, then `Done for today. Next: <step>.`
  * Around the card, smaller cards `button.nbr` with `data-area` = `toward` (above), `before` (left), `next` (right), `inside-item` (below, at most three, then a fourth `[data-more]` that reads `and N more`),
    each with `data-go=<node id>`. A press on one makes that square the card in the middle; nothing is written. On a phone, before, next and inside sit in one row (`.below`) that scrolls sideways
    and says so (`data-scrolls`) while there is more to the side.
  * `button.x` (`Close`) closes the card; so do Esc and a press outside; focus goes back to the square that opened it.
  * A Done keeps the card open and says the change at once: the band, the count, the key, the cards of the Steps inside; the notice offers Undo.
"""

import re

import pytest
from support_card import QUEST, QUEST_STEPS, serve_sheets
from support_followups import FIRST
from support_grid_pages import browser_only, chromium, dialogs, open_page, tap, wait_until
from support_panel_and_notice_pages import STEP_A, STEP_B, open_panel_of, settle
from support_writes import persons_writes

pytestmark = browser_only

DIALOG = '[role="dialog"]'
MILESTONE = FIRST  # `m-dinner-party`: two Steps, a successor, the main goal above it
SIX = "m-cook-three"  # six Steps (and a Milestone) inside: three show, then "and 3 more"
BARE = "m-bare-test"


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


@pytest.fixture
def url(tmp_path):
    with serve_sheets(tmp_path) as u:
        yield u


class Session:
    def __init__(self, browser, url, viewport, scheme="light", reduced=False):
        self.phone = viewport == "phone"
        self.context, self.page = open_page(browser, url, viewport, scheme=scheme, reduced=reduced)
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


def open_card(s, node_id):
    open_panel_of(s.page, overview(node_id), s.phone)
    settle(s.page)
    s.page.wait_for_timeout(500)  # the card has grown to its size and the cards around it have arrived
    return wait_around(s.page)


def wait_around(page):
    """The cards around the one in the middle arrive when its read answers."""
    wait_until(lambda: page.locator(".cardlayer .nbr").count() >= 0, 1)
    page.wait_for_timeout(350)
    return page.locator(DIALOG)


def title(page):
    return page.locator(f"{DIALOG} .band h3").inner_text().strip()


def around(page, area=None):
    sel = ".cardlayer .nbr" + (f'[data-area="{area}"]' if area else "")
    return page.eval_on_selector_all(
        sel, "els => els.map(e => [e.dataset.area, e.dataset.go || null, e.innerText.replace(/\\s+/g, ' ').trim()])"
    )


def card_box(page):
    return page.locator(DIALOG).bounding_box()


def more(page):
    return page.locator(f"{DIALOG} [data-more]")


def open_more(s):
    k = more(s.page)
    if k.get_attribute("aria-expanded") == "false":
        tap(s.page, k, s.phone)
        assert wait_until(lambda: more(s.page).get_attribute("aria-expanded") == "true")


def key(page, action):
    return page.locator(f'{DIALOG} button[data-action="{action}"]')


def words_line(page, name):
    box = page.locator(f'{DIALOG} [data-line="{name}"]')
    if box.count() == 0 or not box.first.is_visible():
        return None
    return [t.strip() for t in box.first.inner_text().split("\n") if t.strip()]


# ---------------------------------------------------------------------------------------------- 1. where it opens and what it looks like
def test_the_card_opens_in_the_middle_of_the_screen_over_a_dimmed_board(s):
    page = s.page
    open_card(s, "s-clean-out")
    box = card_box(page)
    size = page.viewport_size
    centre = box["x"] + box["width"] / 2
    assert abs(centre - size["width"] / 2) <= 24, f"the card is not in the middle: {box}"
    assert box["x"] > 4 and box["x"] + box["width"] < size["width"] - 4, box
    if s.phone:
        assert box["y"] + box["height"] < size["height"] - 8, f"the card sits on the bottom edge: {box}"
    scrim = page.locator(".cardlayer .scrim")
    assert scrim.count() == 1
    assert (
        page.evaluate("getComputedStyle(document.querySelector('.cardlayer .scrim')).backgroundColor")
        != "rgba(0, 0, 0, 0)"
    )
    assert page.locator(".side .sheet").count() == 0, "nothing is docked in the right column any more"
    assert page.locator(f"{DIALOG} .grab").count() == 0, "no drag handle: it is a card, not a bottom sheet"


def test_the_card_grows_out_of_the_square_and_moves_nothing_for_reduced_motion(browser, url):
    moved = {}
    for reduced in (False, True):
        session = Session(browser, url, "desktop", reduced=reduced)
        page = session.page
        page.evaluate(
            "() => { window.__moves = 0; const o = Element.prototype.animate; Element.prototype.animate = function (frames, ...a) {"
            " if (this.matches('[role=dialog]') && JSON.stringify(frames).includes('transform')) window.__moves++; return o.call(this, frames, ...a); }; }"
        )
        open_panel_of(page, overview("s-clean-out"), False)
        page.wait_for_timeout(500)
        moved[reduced] = page.evaluate("window.__moves")
        session.close()
    assert moved[False] >= 1, "the card should grow out of the square"
    assert moved[True] == 0, "a person who asks for reduced motion sees the card appear, not travel"


def test_the_band_is_the_square_made_big_with_its_own_face_and_contour(s):
    page = s.page
    for node_id, kind in (
        ("s-clean-out", "step"),
        ("h-cook-supper", "habit"),
        ("q-knife", "quest"),
        (MILESTONE, "milestone"),
    ):
        open_card(s, node_id)
        band = page.locator(f"{DIALOG} .band")
        assert band.get_attribute("data-type") == kind, node_id
        face = page.evaluate(f"getComputedStyle(document.querySelector('{overview(node_id)}')).backgroundColor")
        assert (
            page.evaluate("getComputedStyle(document.querySelector('[role=dialog] .band')).backgroundColor") == face
        ), f"{node_id}: the band wears the square's own face"
        edge = page.evaluate(
            f"(() => {{ const a = getComputedStyle(document.querySelector('{overview(node_id)}'), '::after'); const b = getComputedStyle(document.querySelector('[role=dialog] .band'), '::after'); return [a.borderTopStyle, b.borderTopStyle]; }})()"
        )
        assert edge[0] == edge[1], f"{node_id}: the band keeps the contour of its kind {edge}"
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0)


def test_the_close_key_never_covers_the_folded_corner_of_a_milestone(s):
    page = s.page
    open_card(s, MILESTONE)
    x = page.locator(f"{DIALOG} button.x").bounding_box()
    band = page.locator(f"{DIALOG} .band").bounding_box()
    fold = {"x": band["x"] + band["width"] - 30, "y": band["y"], "w": 30, "h": 30}
    overlap = not (
        x["x"] + x["width"] <= fold["x"]
        or x["x"] >= fold["x"] + fold["w"]
        or x["y"] + x["height"] <= fold["y"]
        or x["y"] >= fold["y"] + fold["h"]
    )
    assert not overlap, (x, fold)
    assert x["width"] >= 44 and x["height"] >= 44, x


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_card_reads_in_both_themes(browser, url, scheme):
    session = Session(browser, url, "desktop", scheme=scheme)
    page = session.page
    open_card(session, MILESTONE)
    text = page.evaluate("getComputedStyle(document.querySelector('[role=dialog] .card-words .words')).color")
    ground = page.evaluate("getComputedStyle(document.querySelector('[role=dialog]')).backgroundImage")
    assert text and ground != "none"
    assert title(page) == "First dinner for four"
    session.close()


# ---------------------------------------------------------------------------------------------- 2. what the person wrote
def test_a_milestone_shows_its_words_its_date_and_why_it_matters(s):
    page = s.page
    open_card(s, MILESTONE)
    assert words_line(page, "words") == ["Your words", "Four guests, three courses, served hot."]
    assert words_line(page, "when")[0] == "Date"
    assert words_line(page, "when")[1] == "Jan 31, 2027"
    why = words_line(page, "why")
    assert why[0] == "Why it matters" and why[1].strip(), why


def test_a_quest_shows_its_result_in_its_words(s):
    open_card(s, "q-knife")
    line = words_line(s.page, "words")
    assert line[0] == "Result, in your words" and line[1].strip(), line


def test_a_habit_shows_its_minimum_in_its_words(s):
    open_card(s, "h-cook-supper")
    line = words_line(s.page, "words")
    assert line is None or line[0] == "Minimum, in your words", line


def test_a_line_with_nothing_to_say_is_not_shown(s):
    page = s.page
    open_card(s, "s-clean-out")
    assert words_line(page, "when")[0] == "Date", "a Step with a day shows it"
    page.keyboard.press("Escape")
    assert wait_until(lambda: dialogs(page) == 0)
    open_card(s, STEP_A[0])
    assert words_line(page, "when") is None, "a Step with no day shows no date line"


# ---------------------------------------------------------------------------------------------- 3. one key, and More
def test_there_is_one_primary_key_first_and_the_rest_wait_behind_more(s):
    page = s.page
    open_card(s, "s-clean-out")
    primary = page.locator(f"{DIALOG} [data-primary]")
    assert primary.count() == 1 and primary.inner_text().strip() == "Done"
    box = primary.bounding_box()
    assert box["height"] >= 56
    assert more(page).inner_text().strip() == "More"
    assert more(page).get_attribute("aria-expanded") == "false"
    assert not key(page, "details").is_visible(), "the other keys wait behind More"
    open_more(s)
    assert more(page).inner_text().strip() == "Fewer"
    assert key(page, "details").is_visible()


MORE_LABELS = {
    "add_successor": "Add what comes after this",
    "details": "Change the words or the date",
    "why": "Why it matters",
    "history": "What was done",
    "move": "Move to another place",
    "retire": "Take it out of its place",
    "archive": "Put it away",
}


def test_the_keys_behind_more_carry_the_plain_words(s):
    page = s.page
    open_card(s, MILESTONE)
    open_more(s)
    seen = {}
    for action in MORE_LABELS:
        k = key(page, action)
        if k.count():
            seen[action] = k.first.inner_text().strip()
    assert seen.get("add_successor") == MORE_LABELS["add_successor"], seen
    page.keyboard.press("Escape")
    assert wait_until(lambda: dialogs(page) == 0)
    open_card(s, "s-clean-out")
    open_more(s)
    for action in ("details", "why", "history"):
        k = key(page, action)
        assert k.count() == 1, (
            action,
            page.eval_on_selector_all(f"{DIALOG} button", "e => e.map(x => x.dataset.action)"),
        )
        assert k.first.inner_text().strip() == MORE_LABELS[action]
        assert k.first.bounding_box()["height"] >= 44, (action, k.first.bounding_box())


def test_a_milestone_with_no_step_offers_reached_as_its_one_key(s):
    page = s.page
    open_card(s, BARE)
    primary = page.locator(f"{DIALOG} [data-primary]")
    assert primary.inner_text().strip() == "Reached?"
    assert page.locator(f"{DIALOG} [data-action='done']").count() == 0


def test_a_key_behind_more_opens_inside_the_card_with_a_back_key(s):
    page = s.page
    open_card(s, "g-pantry")
    open_more(s)
    tap(page, key(page, "add_successor"), s.phone)
    assert wait_until(lambda: page.locator(f'{DIALOG} button[data-action="back"]').count() == 1)
    assert dialogs(page) == 1
    assert page.locator(".cardlayer .nbr:visible").count() == 0, "the neighbours step aside while a form is on"
    tap(page, page.locator(f'{DIALOG} button[data-action="back"]'), s.phone)
    assert wait_until(lambda: page.locator(f'{DIALOG} button[data-action="back"]').count() == 0)
    assert title(page) == "Pantry in order"
    assert s.writes() == []


# ---------------------------------------------------------------------------------------------- 4. the cards around it
def test_a_step_of_a_milestone_has_the_milestone_above_and_the_next_step_to_the_right(s):
    page = s.page
    open_card(s, STEP_A[0])
    toward = around(page, "toward")
    assert len(toward) == 1 and toward[0][1] == MILESTONE, toward
    assert "First dinner for four" in toward[0][2] and "Toward" in toward[0][2]
    assert around(page, "before") == []
    nxt = around(page, "next")
    assert len(nxt) == 1 and nxt[0][1] == STEP_B[0] and STEP_B[1] in nxt[0][2], nxt


def test_the_second_step_has_the_first_to_its_left(s):
    open_card(s, STEP_B[0])
    before = around(s.page, "before")
    assert len(before) == 1 and before[0][1] == STEP_A[0], before
    assert around(s.page, "next") == []


def test_a_milestone_has_its_steps_inside_its_next_milestone_after_it_and_the_main_goal_above(s):
    page = s.page
    open_card(s, MILESTONE)
    inside = [a for a in around(page, "inside-item") if a[1]]
    assert [a[1] for a in inside] == [STEP_A[0], STEP_B[0]], inside
    assert around(page, "next")[0][1] == "m-dinner-party-2"
    toward = around(page, "toward")[0]
    assert toward[1] == "g-kitchen" and "up to" not in toward[2], toward


def test_a_square_two_levels_below_the_main_goal_names_the_main_goal(s):
    open_card(s, "m-cook-three")
    toward = around(s.page, "toward")[0]
    assert toward[1] == "g-meals" and "up to A kitchen I cook in every day" in toward[2], toward


def test_inside_shows_three_then_a_fourth_card_that_says_how_many_more(s):
    page = s.page
    open_card(s, SIX)
    page.wait_for_timeout(300)
    inside = around(page, "inside-item")
    assert len(inside) == 4, inside
    assert [a[1] for a in inside[:3]] == ["s-more-1", "s-more-2", "s-more-3"]
    assert inside[3][1] is None and "and 3 more" in inside[3][2], inside
    assert page.locator(".cardlayer .nbr[data-more]").inner_text().startswith("and 3 more")
    tap(page, page.locator(".cardlayer .nbr[data-more]"), s.phone)
    assert wait_until(lambda: page.locator(f'{DIALOG} button[data-action="back"]').count() == 1)
    listed = page.eval_on_selector_all(f"{DIALOG} button[data-go]", "e => e.map(x => x.dataset.go)")
    assert listed == [f"s-more-{i}" for i in range(1, 7)], listed
    tap(page, page.locator(f'{DIALOG} button[data-go="s-more-5"]'), s.phone)
    assert wait_until(lambda: title(page) == "A step number 5 toward the list")
    assert s.writes() == []


def test_a_quest_has_its_steps_inside_in_order(s):
    open_card(s, QUEST)
    inside = around(s.page, "inside-item")
    assert [a[1] for a in inside] == [sid for sid, _ in QUEST_STEPS], inside


def test_a_press_on_a_smaller_card_makes_that_square_the_card_and_writes_nothing(s):
    page = s.page
    open_card(s, STEP_A[0])
    tap(page, page.locator('.cardlayer .nbr[data-area="next"]'), s.phone)
    assert wait_until(lambda: title(page) == STEP_B[1])
    page.wait_for_timeout(300)
    assert [a[1] for a in around(page, "before")] == [STEP_A[0]]
    tap(page, page.locator('.cardlayer .nbr[data-area="toward"]'), s.phone)
    assert wait_until(lambda: title(page) == "First dinner for four")
    assert dialogs(page) == 1
    assert s.writes() == [], "walking from card to card writes nothing"


def test_every_small_card_is_a_target_a_finger_can_hit(s):
    open_card(s, SIX)
    boxes = s.page.eval_on_selector_all(
        ".cardlayer .nbr", "els => els.map(e => { const r = e.getBoundingClientRect(); return [r.width, r.height]; })"
    )
    assert boxes and all(w >= 44 and h >= 44 for w, h in boxes), boxes


def test_on_a_phone_before_next_and_inside_share_one_row_that_scrolls_sideways_and_says_so(browser, url):
    session = Session(browser, url, "phone")
    page = session.page
    open_card(session, SIX)
    row = page.locator(".cardlayer .below")
    assert row.count() == 1
    toward = page.locator('.cardlayer .nbr[data-area="toward"]').bounding_box()
    card = card_box(page)
    assert toward["y"] + toward["height"] <= card["y"] + 2, "toward sits above the card"
    kids = page.eval_on_selector_all(".cardlayer .below .nbr", "els => els.map(e => e.getBoundingClientRect().top)")
    assert len(kids) >= 3 and max(kids) - min(kids) < 4, f"one row: {kids}"
    assert page.evaluate(
        "(() => { const r = document.querySelector('.cardlayer .below'); return r.scrollWidth > r.clientWidth + 6; })()"
    )
    assert row.get_attribute("data-scrolls") is not None, "the row says there is more to the side"
    session.close()


def test_on_a_computer_before_is_left_next_is_right_inside_is_below_and_toward_above(browser, url):
    session = Session(browser, url, "desktop")
    page = session.page
    open_card(session, MILESTONE)
    card = card_box(page)
    n = page.locator('.cardlayer .nbr[data-area="next"]').bounding_box()
    assert n["x"] >= card["x"] + card["width"] - 2
    i = page.locator('.cardlayer .nbr[data-area="inside-item"]').first.bounding_box()
    assert i["y"] >= card["y"] + card["height"] - 2
    above = page.locator('.cardlayer .nbr[data-area="toward"]').bounding_box()
    assert above["y"] + above["height"] <= card["y"] + 2
    tap(page, page.locator('.cardlayer .nbr[data-area="next"]'), False)
    assert wait_until(lambda: title(page) == "Second dinner, for six")
    page.wait_for_timeout(600)
    card = card_box(page)
    b = page.locator('.cardlayer .nbr[data-area="before"]').bounding_box()
    assert b["x"] + b["width"] <= card["x"] + 2, "what came before is on the left"
    session.close()


# ---------------------------------------------------------------------------------------------- 5. closing
def test_esc_the_close_key_and_a_press_outside_each_close_the_card_and_give_the_focus_back(s):
    page = s.page
    for how in ("esc", "x", "outside"):
        open_card(s, "s-clean-out")
        if how == "esc":
            page.keyboard.press("Escape")
        elif how == "x":
            tap(page, page.locator(f"{DIALOG} button.x"), s.phone)
        else:
            size = page.viewport_size
            page.mouse.click(6, size["height"] - 6) if not s.phone else page.touchscreen.tap(6, size["height"] - 6)
        assert wait_until(lambda: dialogs(page) == 0), how
        page.wait_for_timeout(500)
        assert (
            page.evaluate(
                "document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.node : null"
            )
            == "s-clean-out"
        ), how
    assert s.writes() == []


def test_opening_and_closing_a_card_writes_nothing_and_every_non_empty_square_opens_one(s):
    page = s.page
    ids = page.eval_on_selector_all(
        '[data-view="overview"] [role="gridcell"][data-node]', "els => els.map(e => [e.dataset.node, e.dataset.type])"
    )
    ids = [
        i
        for i, t in dict(ids).items()
        if page.locator(overview(i) + ":visible").count() and (t != "goal" or i == "g-kitchen")
    ]
    opened = 0
    for node_id in ids:
        if not page.locator(overview(node_id) + ":visible").count():
            continue
        opened += 1
        open_panel_of(page, overview(node_id) + ":visible", s.phone)
        assert wait_until(lambda: dialogs(page) == 1), node_id
        assert title(page), node_id
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0), node_id
    assert opened >= 7, (opened, ids)
    assert s.writes() == []


# ---------------------------------------------------------------------------------------------- 6. a Done is seen at once
def band_face(page):
    return page.evaluate("getComputedStyle(document.querySelector('[role=dialog] .band')).backgroundColor")


def band_icon(page):
    return page.evaluate("document.querySelector('[role=dialog] .band .ic').innerHTML.length")


def test_done_on_a_step_turns_the_band_green_with_a_check_and_offers_undo_and_the_card_stays(s):
    page = s.page
    open_card(s, "s-clean-out")
    before = band_face(page)
    icon_before = band_icon(page)
    tap(page, page.locator(f"{DIALOG} [data-primary]"), s.phone)
    assert wait_until(lambda: band_face(page) != before, 4), "nothing happened on the card after Done"
    green = page.evaluate(
        "getComputedStyle(document.documentElement).getPropertyValue('--ramp-4').trim().toLowerCase()"
    )
    rgb = [int(green[i : i + 2], 16) for i in (1, 3, 5)]
    assert band_face(page) == f"rgb({rgb[0]}, {rgb[1]}, {rgb[2]})", (band_face(page), green)
    assert band_icon(page) != icon_before, "the check replaces the drawing"
    assert dialogs(page) == 1, "the card stays open"
    assert s.writes() == ["record_event"]
    assert wait_until(lambda: page.locator('#notice [data-action="undo"]').count() == 1, 6), "the notice offers Undo"
    undo = page.locator('#notice [data-action="undo"]').bounding_box()
    assert undo is not None and undo["height"] >= 36
    tap(page, page.locator('#notice [data-action="undo"]'), s.phone)
    assert wait_until(lambda: band_face(page) == before, 6), "Undo puts the band back"
    assert s.writes() == ["record_event", "reverse_event"]


def test_done_next_step_on_a_quest_counts_the_day_then_no_green_key_contradicts_done_for_today(s):
    page = s.page
    open_card(s, QUEST)
    line = page.locator(f"{DIALOG} [data-card-next]")
    assert line.inner_text().strip() == f"0 of 2 today. Next: {QUEST_STEPS[0][1]}", line.inner_text()
    assert page.locator(f"{DIALOG} [data-primary]").inner_text().strip() == "Done next step"
    tap(page, page.locator(f"{DIALOG} [data-primary]"), s.phone)
    assert wait_until(lambda: line.inner_text().strip() == f"1 of 2 today. Next: {QUEST_STEPS[1][1]}", 4), (
        line.inner_text()
    )
    assert "Done" in page.locator('.cardlayer .nbr[data-go="s-sauce-1"]').inner_text(), (
        "the first Step's card says it is done the same moment"
    )
    assert dialogs(page) == 1
    page.wait_for_timeout(400)
    tap(page, page.locator(f"{DIALOG} [data-primary]"), s.phone)
    assert wait_until(lambda: line.inner_text().strip() == f"Done for today. Next: {QUEST_STEPS[2][1]}.", 4), (
        line.inner_text()
    )
    page.wait_for_timeout(400)
    assert page.locator(f"{DIALOG} [data-primary]").count() == 0, "no green key after the day's number is reached"
    assert page.locator(f"{DIALOG} button.done").count() == 0
    open_more(s)
    one_more = page.locator(f'{DIALOG} button[data-action="done"]')
    assert (
        one_more.inner_text().strip() == "Do one more" and "go" not in (one_more.get_attribute("class") or "").split()
    )
    assert s.writes()[:2] == ["record_event", "record_event"]


def test_the_toward_card_of_the_main_goal_is_gold_with_dark_text(s):
    page = s.page
    open_card(s, MILESTONE)
    band = page.locator(
        '.cardlayer .nbr[data-area="toward"] .mini'
    )  # the way up is one low key whose small square carries the colour
    assert "main" in band.get_attribute("class").split()
    main_square = page.evaluate(
        'getComputedStyle(document.querySelector(\'[data-view="overview"] [data-node="g-kitchen"]\')).backgroundColor'
    )
    assert band.evaluate("e => getComputedStyle(e).backgroundColor") == main_square


def test_a_notice_never_covers_the_toward_card(s):
    page = s.page
    open_card(s, "s-clean-out")
    tap(page, page.locator(f"{DIALOG} [data-primary]"), s.phone)
    assert wait_until(lambda: page.locator('#notice [data-action="undo"]').count() == 1, 6)
    page.wait_for_timeout(500)
    n = page.locator("#notice").bounding_box()
    t = page.locator('.cardlayer .nbr[data-area="toward"]').bounding_box()
    assert t["y"] >= n["y"] + n["height"] - 1, (n, t)


def _stack_stays_below_the_notice_with_more_open(session, node_id):
    page = session.page
    open_card(session, node_id)
    tap(page, page.locator(f"{DIALOG} [data-primary]"), session.phone)
    assert wait_until(lambda: page.locator('#notice [data-action="undo"]').count() == 1, 6)
    page.wait_for_timeout(500)
    more = page.locator(f"{DIALOG} [data-more]")
    if more.count():
        tap(page, more.first, session.phone)
        page.wait_for_timeout(700)
    n = page.locator("#notice").bounding_box()
    t = page.locator('.cardlayer .nbr[data-area="toward"]').bounding_box()
    assert t["y"] >= n["y"] + n["height"] - 1, ("the notice covers the Toward card", n, t)
    assert page.evaluate("() => document.querySelector('.cardlayer .walk').scrollTop") == 0, "the whole stack slid"
    band = page.locator(f"{DIALOG} .band").bounding_box()
    card = page.locator(DIALOG).bounding_box()
    assert band["y"] >= card["y"] - 1 and band["y"] <= card["y"] + 4, ("the band left the top of the card", band, card)
    assert card["y"] + card["height"] <= page.viewport_size["height"] + 1, "the card runs off the screen"


@pytest.mark.parametrize("node_id", ["s-clean-out", QUEST])
def test_with_more_open_the_notice_never_covers_the_stack_and_the_body_scrolls_inside_the_card(s, node_id):
    _stack_stays_below_the_notice_with_more_open(s, node_id)


def test_with_more_open_on_the_demo_grid_the_notice_never_covers_the_stack(browser, tmp_path):
    from support_grid_pages import serve

    with serve(tmp_path) as u:
        session = Session(browser, u, "phone")
        try:
            _stack_stays_below_the_notice_with_more_open(session, "s-clean-out")
        finally:
            session.close()


def test_a_square_done_for_today_shows_no_green_key_and_undo_is_a_quiet_one(s):
    page = s.page
    open_card(s, "s-clean-out")
    tap(page, page.locator(f"{DIALOG} [data-primary]"), s.phone)
    assert wait_until(lambda: page.locator(f"{DIALOG} [data-primary]").inner_text().strip() == "Undo", 6)
    page.wait_for_timeout(400)
    key = page.locator(f"{DIALOG} [data-primary]")
    classes = key.get_attribute("class").split()
    assert "go" not in classes and "done" not in classes and "primary" not in classes, classes
    assert "quiet" in classes, classes
    assert page.locator(f"{DIALOG} .go").count() == 0, "a green key is still on the card"
    keys = page.locator(f"{DIALOG} .keys .pr").inner_text()
    assert keys.strip().splitlines()[-1].strip() == "More" or "More" in page.locator(f"{DIALOG} .keys").inner_text()


def test_done_next_step_on_a_milestone_marks_the_step_inside_done_at_once(s):
    page = s.page
    open_card(s, MILESTONE)
    first = page.locator(f'.cardlayer .nbr[data-go="{STEP_A[0]}"]')
    assert "Done" not in first.inner_text()
    tap(page, page.locator(f"{DIALOG} [data-primary]"), s.phone)
    assert wait_until(lambda: "Done" in page.locator(f'.cardlayer .nbr[data-go="{STEP_A[0]}"]').inner_text(), 4), (
        "the Step inside does not say it is done"
    )
    line = page.locator(f"{DIALOG} [data-card-next]")
    assert wait_until(lambda: line.inner_text().strip() == "Next: " + STEP_B[1], 4), (
        line.inner_text()
    )  # a Milestone's own count stays 0 of 1 until it is reached
    assert dialogs(page) == 1


def test_the_notice_with_undo_is_reachable_above_the_dimmed_board(s):
    page = s.page
    open_card(s, "s-clean-out")
    tap(page, page.locator(f"{DIALOG} [data-primary]"), s.phone)
    assert wait_until(lambda: page.locator('#notice [data-action="undo"]').count() == 1, 6)
    box = page.locator('#notice [data-action="undo"]').bounding_box()
    top = page.evaluate(
        "([x, y]) => { const e = document.elementFromPoint(x, y); return e ? (e.closest('#notice') ? 'notice' : e.className) : null; }",
        [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2],
    )
    assert top == "notice", f"the Undo key is under something: {top}"


def test_nothing_in_the_card_says_a_score_a_streak_or_a_percentage(s):
    page = s.page
    for node_id in (MILESTONE, QUEST, "h-prep"):
        open_card(s, node_id)
        text = page.evaluate("document.querySelector('.cardlayer').innerText")
        assert not re.search(r"%|streak|score|late|missed|overdue|great job|well done", text, re.I), (node_id, text)
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0)


def test_a_habit_done_for_today_says_so_offers_one_more_quietly_and_never_counts_past_its_number(s):
    page = s.page
    open_card(s, "h-cook-supper")
    assert page.locator(f"{DIALOG} [data-primary]").inner_text().strip() == "Done"
    tap(page, page.locator(f"{DIALOG} [data-primary]"), s.phone)
    assert wait_until(lambda: "Done for today" in page.locator(f"{DIALOG} .band").inner_text(), 4), page.locator(
        f"{DIALOG} .band"
    ).inner_text()
    page.wait_for_timeout(400)
    assert page.locator(f"{DIALOG} [data-primary]").count() == 0, "no green key after the day's number is reached"
    assert page.locator(f"{DIALOG} button.done").count() == 0
    open_more(s)
    one_more = page.locator(f'{DIALOG} button[data-action="done"]')
    assert (
        one_more.inner_text().strip() == "Do one more" and "go" not in (one_more.get_attribute("class") or "").split()
    )
    tap(page, one_more, s.phone)
    page.wait_for_timeout(700)
    text = page.locator(f"{DIALOG} .band").inner_text()
    assert "Done for today" in text and not re.search(r"\b[2-9] of 1 today", text), text
