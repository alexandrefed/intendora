"""Slice 4 `followups-page`: "What comes next" on the panel and in the details, on a phone. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).
Written by the tester; the builder never edits tests/.

The server's half is `tests/service/test_followups_service.py` (the lead's branch); this file reads what the server says (`chain`, `chain_parent`, `offers_*`,
`version`) and never restates a rule. The DOM contract the builder implements is in the docstring of `support_followups.py`.

THE SERVER CONTRACT (`tests/service/test_followups_service.py`, the lead's reworked head): `add_successor {node_id, title, type?, fields?, reason}`, and `change_successor {node_id, fields?, reason?, remove?}`
(fields and or a reason change a waiting node; `remove: true` alone archives it and closes the chain up); both reversible through `reverse_event`; `read_node` answers `chain`, `chain_parent`,
`offers_add_successor`, `offers_change_successor` (there is no `version`). The page's `Add what comes next` shows only where `offers_add_successor` is true, Change and Remove only where `offers_change_successor` is true.
The add form sends `type` only if the person changed it (the tests never change it, so the body has none).

RED TODAY, FOR TWO REASONS (the server half is on `build/followups-server`, not yet merged):
  * PAGE: every test that looks for a key, a section or a form the page does not draw yet (all of them but the GUARDs);
  * SERVER: the `offers_*`, `chain`, `chain_parent` fields and the two operations. A test that needs a write to succeed is red for both until both halves exist.
  Each test's docstring says which of the two it needs.

GUARD tests (pass once the server half exists, before any page work): `test_confirm_*`, `test_archive_*`.
"""

import re

import pytest
from support_followups import (
    FIRST,
    NEEDS_DATE,
    NEEDS_REASON,
    PARENT_TITLE,
    REASON_SECOND,
    REASON_THIRD,
    SECOND,
    STILL_WAITING,
    THIRD,
    TITLE_FIRST,
    TITLE_SECOND,
    TITLE_THIRD,
    Sent,
    alert_text,
    archived,
    chain_buttons,
    chain_ids,
    dialog_keys,
    field,
    fill_milestone,
    open_add_form,
    open_chain_item,
    open_details,
    overview,
    panel_of,
    reach_key,
    read_node,
    reason_field,
    save_add,
    section,
    serve_followups,
    square,
    square_key,
    square_node,
)
from support_grid_pages import PHONE, at_view, browser_only, chromium, dialogs, get_day, open_page, tap, wait_until
from support_panel_and_notice_pages import press_key, settle, wait_for_notice

pytestmark = browser_only

REASON = "Eight guests shows the table is ready for any evening."
NEW_FIELDS = {"test_of_done": "Eight guests, and nobody left hungry.", "target_date": "2027-05-30"}


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


@pytest.fixture
def url(tmp_path):
    with serve_followups(tmp_path) as u:
        yield u


class Session:
    def __init__(self, browser, url, viewport):
        self.url, self.phone = url, viewport == "phone"
        self.context, self.page = open_page(browser, url, viewport)
        self.sent = Sent(self.page)

    def close(self):
        self.context.close()


@pytest.fixture
def phone(browser, url):
    s = Session(browser, url, "phone")
    yield s
    s.close()


def writes_after(sent, before):
    return sent.writes()[before:]


def date_words(iso):
    """A date written out, in either order, or still in ISO form (the page's choice): `2027-04-30` -> a pattern for 30 Apr / Apr 30 / 2027-04-30."""
    y, m, d = (int(x) for x in iso.split("-"))
    mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1]
    return re.compile(rf"{d}\s+{mon}|{mon}[a-z]*\s+{d}\b|{iso}")


# ================================================================ 1. which panels offer it
@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_the_panel_of_a_milestone_and_a_goal_offers_what_comes_next_and_the_others_do_not(browser, url, viewport):
    """PAGE (the key) and SERVER (`offers_add_successor`, which is read as the cross-check). Must-allow beside must-refuse, at 390 and at 1280."""
    s = Session(browser, url, viewport)
    try:
        for node_id in (FIRST, "g-pantry"):
            panel_of(s.page, node_id, s.phone)
            keys = dialog_keys(s.page)
            assert [k for k in keys if k[0] == "add_successor"], (node_id, keys)
            assert [k[1] for k in keys if k[0] == "add_successor"] == ["Add what comes after this"], keys
            order = [k[0] for k in keys if k[0]]  # the card's `More` key names no action
            after = [a for a in ("details", "why", "history") if a in order]
            assert order.index("confirm_achieved") + 1 == order.index("add_successor"), (
                node_id,
                order,
            )  # right after Reached?
            assert all(order.index("add_successor") < order.index(a) for a in after) and after, (
                node_id,
                order,
            )  # before Details, Why, History
            assert read_node(url, node_id).get("offers_add_successor") is True, node_id
            s.page.keyboard.press("Escape")
            assert wait_until(lambda: dialogs(s.page) == 0)
            s.page.goto(url + "/app", wait_until="load")  # back to the overview: the next panel is reached from there
            s.page.wait_for_selector('[role="gridcell"][data-node]')
        for node_id in ("g-health", "g-kitchen", "s-clean-out", "h-cook-supper"):
            panel_of(s.page, node_id, s.phone)
            keys = dialog_keys(s.page)
            assert keys, node_id  # a panel did open: the absence below is not an empty page
            assert not [k for k in keys if k[0] == "add_successor"], (node_id, keys)
            assert read_node(url, node_id).get("offers_add_successor") is False, node_id
            s.page.keyboard.press("Escape")
            assert wait_until(lambda: dialogs(s.page) == 0)
            s.page.goto(url + "/app", wait_until="load")  # back to the overview: the next panel is reached from there
            s.page.wait_for_selector('[role="gridcell"][data-node]')
    finally:
        s.close()


# ================================================================ 2. the form
def test_the_form_has_the_contracts_fields_the_reason_label_and_a_phones_sizes(phone, url):
    """PAGE (the form) and SERVER (the reason's label needs `chain_parent`, and `After <title>` needs `chain`)."""
    page = phone.page
    form = open_add_form(page, FIRST)
    assert form.get_by_role("heading", name="What comes next", exact=True).count() >= 1, form.inner_text()
    assert "After Third dinner, for eight" in form.inner_text(), form.inner_text()
    assert field(page, "Title").count() == 1
    assert field(page, "Test of done").evaluate("e => e.tagName") == "TEXTAREA"
    assert page.locator('[role="dialog"] input[type="date"]').count() == 1
    assert field(page, "Target date").get_attribute("type") == "date"
    reason_field(
        page, PARENT_TITLE
    )  # waits for the node's read to answer, then finds `How does this help A kitchen I cook in every day?`
    assert page.locator('[role="dialog"] [role="alert"]').count() >= 1
    keys = dialog_keys(page)
    assert [k for k in keys if k[0] == "add_successor_save" and k[1] == "Add"], keys
    assert all(k[2] >= 44 for k in keys), [k for k in keys if k[2] < 44]
    sizes = page.eval_on_selector_all(
        '[role="dialog"] input, [role="dialog"] textarea, [role="dialog"] select',
        "els => els.map(e => getComputedStyle(e).fontSize)",
    )
    assert sizes and all(s == "16px" for s in sizes), sizes
    assert page.evaluate("document.documentElement.scrollWidth") <= PHONE["width"]
    assert not phone.sent.writes(), "opening the form writes nothing"


def test_a_goals_form_asks_a_test_of_done_and_no_date(phone, url):
    """PAGE. Must-refuse twin of the Milestone's form: a Goal has no `Target date`."""
    page = phone.page
    open_add_form(page, "g-pantry")
    assert field(page, "Title").count() == 1 and field(page, "Test of done").count() == 1
    assert page.locator('[role="dialog"] input[type="date"]').count() == 0
    assert "After Pantry in order" in page.locator('[role="dialog"]').inner_text()


# ================================================================ 3. filled and saved, then undone
def test_a_saved_follow_up_is_one_write_listed_in_the_details_and_the_notices_undo_removes_it(phone, url):
    """PAGE and SERVER (`add_successor`, `chain`, `reverse_event`)."""
    page = phone.page
    open_add_form(page, FIRST)
    fill_milestone(page, "Dinner for eight", NEW_FIELDS["test_of_done"], NEW_FIELDS["target_date"], REASON)
    save_add(page)
    assert wait_until(lambda: len(chain_ids(url, FIRST)) == 3, 6.0), chain_ids(url, FIRST)
    writes = phone.sent.writes()
    assert [op for op, _ in writes] == ["add_successor"], writes
    assert writes[0][1] == {"node_id": FIRST, "title": "Dinner for eight", "fields": NEW_FIELDS, "reason": REASON}, (
        writes[0][1]
    )
    chain = read_node(url, FIRST)["chain"]
    assert [c["id"] for c in chain][:2] == [SECOND, THIRD]
    assert chain[2]["title"] == "Dinner for eight"
    assert (chain[2]["placement_reason"], chain[2]["placement_reason_source"]) == (REASON, "person")
    assert wait_until(lambda: dialogs(page) == 0), "the sheet did not close"
    wait_for_notice(page)
    at_view(page, "square")
    assert square_node(page) == FIRST, "the node's details open after the save"
    assert [name for _, name in chain_buttons(page)] == [
        f"Open {TITLE_SECOND}",
        f"Open {TITLE_THIRD}",
        "Open Dinner for eight",
    ]
    tap(page, page.locator('#notice [data-action="undo"]').first)
    assert wait_until(lambda: chain_ids(url, FIRST) == [SECOND, THIRD], 6.0), chain_ids(url, FIRST)
    assert [op for op, _ in phone.sent.writes()] == ["add_successor", "reverse_event"], phone.sent.writes()


# ================================================================ 4. refusals: the words, and the typed text stays
def test_a_blank_reason_sends_nothing_and_a_reason_then_saves(phone, url):
    """PAGE. Must-refuse beside its must-allow twin (the same form, with a reason)."""
    page = phone.page
    open_add_form(page, FIRST)
    fill_milestone(page, "Dinner for eight", NEW_FIELDS["test_of_done"], NEW_FIELDS["target_date"], "   ")
    save_add(page)
    assert wait_until(lambda: alert_text(page) == NEEDS_REASON), alert_text(page)  # the page answered the key
    page.wait_for_load_state("networkidle")  # and nothing is on its way to the server
    assert not phone.sent.writes(), phone.sent.writes()
    assert field(page, "Title").input_value() == "Dinner for eight"
    assert chain_ids(url, FIRST) == [SECOND, THIRD]
    reason_field(page).fill(REASON)
    save_add(page)
    assert wait_until(lambda: len(chain_ids(url, FIRST)) == 3, 6.0)


def test_a_milestone_with_no_date_gets_the_servers_sentence_and_keeps_everything_typed(phone, url):
    """PAGE and SERVER (`a_milestone_needs_a_date`: the sentence is the server's own). Nothing is made, the typed text stays."""
    page = phone.page
    open_add_form(page, FIRST)
    field(page, "Title").fill("Dinner for eight")
    field(page, "Test of done").fill(NEW_FIELDS["test_of_done"])
    reason_field(page).fill(REASON)
    save_add(page)
    assert wait_until(lambda: alert_text(page) == NEEDS_DATE, 6.0), alert_text(page)
    assert chain_ids(url, FIRST) == [SECOND, THIRD], "a refused save made a node"
    assert dialogs(page) == 1
    assert field(page, "Title").input_value() == "Dinner for eight"
    assert field(page, "Test of done").input_value() == NEW_FIELDS["test_of_done"]
    assert reason_field(page).input_value() == REASON
    field(page, "Target date").fill(NEW_FIELDS["target_date"])  # must-allow: the same form with a date
    save_add(page)
    assert wait_until(lambda: len(chain_ids(url, FIRST)) == 3, 6.0)


# ================================================================ 5. the whole chain in the details, each one opened
def test_the_details_list_the_whole_chain_and_open_on_a_waiting_one(phone, url):
    """PAGE (the section, the keys) and SERVER (`chain`, `offers_*`). `Open` on the second item opens the third dinner."""
    page = phone.page
    open_details(page, FIRST)
    assert chain_buttons(page) == [(SECOND, f"Open {TITLE_SECOND}"), (THIRD, f"Open {TITLE_THIRD}")], chain_buttons(
        page
    )
    text = section(page, "Comes next").inner_text()
    assert TITLE_SECOND in text and TITLE_THIRD in text and REASON_SECOND in text and REASON_THIRD in text, text
    assert (
        re.search(r"By\s", text) and date_words("2027-03-15").search(text) and date_words("2027-04-30").search(text)
    ), text
    assert (
        square_key(page, "add_successor").count() == 1
        and "Add what comes next" in square_key(page, "add_successor").first.inner_text()
    )
    open_chain_item(page, THIRD)
    assert section(page, "Comes after").count() == 1
    assert chain_buttons(page, "Comes after") == [(SECOND, f"Open {TITLE_SECOND}")], chain_buttons(page, "Comes after")
    assert "Nothing yet." in section(page, "Comes next").inner_text()
    assert chain_buttons(page) == []
    assert square_key(page, "add_successor").count() == 1  # the end of a chain still takes one more


def test_a_placed_squares_details_offer_no_change_and_no_remove_beside_a_waiting_ones_that_do(phone, url):
    """PAGE. Must-refuse (the placed Milestone) beside must-allow (the waiting one). Reads `offers_change_successor` from the server."""
    page = phone.page
    open_details(page, FIRST)
    assert read_node(url, FIRST).get("offers_change_successor") is False
    assert square_key(page, "change_successor").count() == 0 and square_key(page, "remove_successor").count() == 0
    assert section(page, "Comes after").count() == 0, "a placed square does not come after anything"
    open_chain_item(page, SECOND)
    assert read_node(url, SECOND).get("offers_change_successor") is True
    assert square_key(page, "change_successor").count() == 1 and square_key(page, "remove_successor").count() == 1
    assert (
        "Change" in square_key(page, "change_successor").first.inner_text()
        and "Remove" in square_key(page, "remove_successor").first.inner_text()
    )
    assert chain_buttons(page, "Comes after") == [(FIRST, f"Open {TITLE_FIRST}")], chain_buttons(page, "Comes after")


# ================================================================ 6. changing a waiting one
def test_change_sends_one_change_successor_with_only_what_changed_and_cancel_sends_nothing(phone, url):
    """PAGE and SERVER (`change_successor`). Cancel first (must-refuse), then Save a title and a date, then a reason alone (must-allow)."""
    page = phone.page
    open_details(page, FIRST)
    open_chain_item(page, SECOND)
    tap(page, square_key(page, "change_successor").first)
    square_title = square(page).get_by_label("Title", exact=True)
    assert wait_until(lambda: square_title.count() == 1), "Change did not turn the details into a form"
    square_title.fill("Second dinner, for seven")
    tap(page, square(page).get_by_role("button", name="Cancel", exact=True).first)
    assert wait_until(lambda: TITLE_SECOND in page.locator("#square-title").inner_text()), (
        "Cancel did not bring the details back"
    )
    page.wait_for_load_state("networkidle")  # nothing is on its way to the server
    assert not phone.sent.writes(), phone.sent.writes()
    assert read_node(url, SECOND)["node"]["title"] == TITLE_SECOND
    tap(page, square_key(page, "change_successor").first)
    assert wait_until(lambda: square(page).get_by_label("Title", exact=True).count() == 1)
    square(page).get_by_label("Title", exact=True).fill("Second dinner, for seven")
    square(page).get_by_label(re.compile(r"^Target date", re.I)).fill("2027-03-20")
    tap(page, square(page).get_by_role("button", name="Save", exact=True).first)
    assert wait_until(lambda: read_node(url, SECOND)["node"]["title"] == "Second dinner, for seven", 6.0)
    assert str(read_node(url, SECOND)["node"]["target_date"])[:10] == "2027-03-20"
    assert phone.sent.writes() == [
        (
            "change_successor",
            {"node_id": SECOND, "fields": {"title": "Second dinner, for seven", "target_date": "2027-03-20"}},
        )
    ], phone.sent.writes()
    assert wait_until(lambda: "Second dinner, for seven" in page.locator("#square-title").inner_text())
    # a reason alone: one more change_successor holding only `reason`, stored as the person's
    tap(page, square_key(page, "change_successor").first)
    why = square(page).get_by_label(f"How does this help {PARENT_TITLE}?")
    assert wait_until(lambda: why.count() == 1), "the Change form has no reason field named `How does this help ...?`"
    why.fill("Seven is the table I own.")
    tap(page, square(page).get_by_role("button", name="Save", exact=True).first)
    assert wait_until(
        lambda: phone.sent.of("change_successor")[1:] == [{"node_id": SECOND, "reason": "Seven is the table I own."}],
        6.0,
    ), phone.sent.writes()

    def stored():  # the request is sent before the server has stored it: wait for the stored reason, as the steps above do
        return next(c for c in read_node(url, FIRST)["chain"] if c["id"] == SECOND)

    assert wait_until(lambda: stored()["placement_reason"] == "Seven is the table I own.", 6.0), stored()
    got = stored()
    assert (got["placement_reason"], got["placement_reason_source"]) == ("Seven is the table I own.", "person"), got


# ================================================================ 7. removing a waiting one
def test_remove_asks_first_keep_it_sends_nothing_and_yes_sends_one_remove_that_undo_reverses(phone, url):
    """PAGE and SERVER (`change_successor` with `remove: true`, `reverse_event`). Keep it (must-refuse) before Remove (must-allow)."""
    page = phone.page
    open_details(page, FIRST)
    open_chain_item(page, SECOND)
    tap(page, square_key(page, "remove_successor").first)
    assert wait_until(lambda: square(page).locator('button[data-action="remove_successor_yes"]').count() == 1)
    assert f"Remove {TITLE_SECOND}? What comes after it moves up." in re.sub(r"\s+", " ", square(page).inner_text())
    tap(page, square(page).locator('button[data-action="remove_successor_no"]').first)
    assert wait_until(lambda: square(page).locator('button[data-action="remove_successor_yes"]').count() == 0), (
        "Keep it did not close the question"
    )
    page.wait_for_load_state("networkidle")  # nothing is on its way to the server
    assert not phone.sent.writes(), phone.sent.writes()
    assert chain_ids(url, FIRST) == [SECOND, THIRD]
    tap(page, square_key(page, "remove_successor").first)
    assert wait_until(lambda: square(page).locator('button[data-action="remove_successor_yes"]').count() == 1)
    assert square(page).locator('button[data-action="remove_successor_yes"]').first.inner_text().strip() == "Remove"
    assert square(page).locator('button[data-action="remove_successor_no"]').first.inner_text().strip() == "Keep it"
    tap(page, square(page).locator('button[data-action="remove_successor_yes"]').first)
    assert wait_until(lambda: chain_ids(url, FIRST) == [THIRD], 6.0), chain_ids(url, FIRST)
    assert archived(url, SECOND)
    assert phone.sent.writes() == [("change_successor", {"node_id": SECOND, "remove": True})], phone.sent.writes()
    wait_for_notice(page)
    assert wait_until(lambda: square_node(page) == FIRST), "the predecessor's details open after a remove"
    assert chain_buttons(page) == [(THIRD, f"Open {TITLE_THIRD}")], chain_buttons(page)
    tap(page, page.locator('#notice [data-action="undo"]').first)
    assert wait_until(lambda: chain_ids(url, FIRST) == [SECOND, THIRD], 6.0), chain_ids(url, FIRST)
    assert not archived(url, SECOND)
    assert [op for op, _ in phone.sent.writes()] == ["change_successor", "reverse_event"], phone.sent.writes()


# ================================================================ 8. a Goal's follow-up
def test_a_goal_gets_its_follow_up_from_its_panel_and_lists_it_in_its_details(phone, url):
    """PAGE and SERVER. The Goal's form: a title and a test of done, the reason labelled with the chain's parent."""
    page = phone.page
    open_add_form(page, "g-pantry")
    field(page, "Title").fill("A kitchen for guests")
    field(page, "Test of done").fill("Every guest has a seat.")
    reason_field(page, PARENT_TITLE).fill("A pantry in order is where a kitchen for guests starts.")
    save_add(page)
    assert wait_until(lambda: len(chain_ids(url, "g-pantry")) == 1, 6.0), chain_ids(url, "g-pantry")
    ((op, body),) = phone.sent.writes()
    assert op == "add_successor" and body["node_id"] == "g-pantry" and body["title"] == "A kitchen for guests", body
    assert body["fields"] == {"test_of_done": "Every guest has a seat."} and "type" not in body, body
    assert read_node(url, "g-pantry")["chain"][0]["type"] == "Goal"
    at_view(page, "square")
    assert square_node(page) == "g-pantry"
    assert [name for _, name in chain_buttons(page)] == ["Open A kitchen for guests"], chain_buttons(page)


# ================================================================ 9 and 10. GUARDs: what the server half already gives, seen on the page
def test_confirm_achieved_puts_the_next_dinner_in_its_square_and_the_details_still_list_the_third(phone, url):
    """GUARD after the server half: passes once `build/followups-server` is merged, with no page work (the chain is the page's today: the existing `Comes next` lists the next one)."""
    page = phone.page

    def cells_of(node_id):
        return {c["cell"] for c in get_day(url)["cells"] if c.get("node_id") == node_id}

    before = cells_of(FIRST)  # a node shows in more than one cell of the overview: compare the sets
    assert before
    panel_of(page, FIRST)
    press_key(page, "confirm_achieved")
    page.wait_for_selector('[role="dialog"][data-sheet="confirm"]', state="visible")
    settle(page)
    tap(page, page.get_by_role("button", name="Yes, reached", exact=True).first)
    page.wait_for_selector('[data-part="receipt"]', state="visible", timeout=6000)
    assert cells_of(SECOND) == before and not cells_of(FIRST), (before, cells_of(SECOND), cells_of(FIRST))
    page.keyboard.press("Escape")
    assert wait_until(lambda: dialogs(page) == 0)
    open_details(page, SECOND)
    assert chain_ids(url, SECOND) == [THIRD]
    assert TITLE_THIRD in square(page).inner_text()


def test_archive_of_a_milestone_with_something_waiting_is_refused_in_the_panel_and_a_step_still_archives(phone, url):
    """GUARD after the server half (the server's sentence, shown in the panel by the page that exists today). Must-refuse beside must-allow."""
    page = phone.page
    tap(page, page.locator(overview("g-kitchen")).first)
    at_view(page, "block")
    panel_of_block = page.locator('[data-view="block"] [data-node="' + FIRST + '"]')
    tap(page, panel_of_block.first)
    assert wait_until(lambda: dialogs(page) == 1)
    settle(page)
    reach_key(page, "Archive")
    assert wait_until(
        lambda: STILL_WAITING in re.sub(r"\s+", " ", " ".join(page.locator('[role="dialog"]').all_inner_texts())), 6.0
    ), "the server's sentence is not shown in the panel"
    assert not archived(url, FIRST) and chain_ids(url, FIRST) == [SECOND, THIRD]
    page.keyboard.press("Escape")
    assert wait_until(lambda: dialogs(page) == 0)
    at_view(page, "block")
    # must-allow: a Step with nothing waiting archives from its panel
    page.goto(url + "/app", wait_until="load")
    page.wait_for_selector('[role="gridcell"][data-node]')
    tap(page, page.locator(overview("g-pantry")).first)
    at_view(page, "block")
    page.locator('[data-view="block"] [data-node="s-clean-out"]').first.tap()
    assert wait_until(lambda: dialogs(page) == 1)
    settle(page)
    reach_key(page, "Archive")
    assert wait_until(lambda: archived(url, "s-clean-out"), 6.0)
