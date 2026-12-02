"""Step 10c: he keeps or rewrites a reason that is not yet his (Story 9.3, the browser half). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_reason_page.py

The server's `keep_reason` is part of this step (its own tests are tests/service/test_keep_reason.py); `edit_link` is on main (10a1). The contract of the page (DOM names, what is sent) is in support_edit_and_reason_pages.py. Sources: Story 9.3 ("`Suggested by orchestrator` beside it, with
`Use these words` and the edit field", "a reason suggested by the setup reads `Suggested by Intendora`, a carried one `Carried from [predecessor]`, and a `not_yet_known` one shows the text `Not yet known`", "`Use these words` keeps the words, sets
`reason_source: person` and writes one `changed` event with the old and new source", "the edit field stores them with `reason_source: person`; an empty reason is refused with `a_reason_cannot_be_empty`", "a waiting successor's `placement_reason`
suggested by an agent: `keep_reason` on the node makes its `placement_reason_source` person"); EXPERIENCE.md 195. The demo grid of support_grid_pages has g-pantry's reason suggested by the setup, g-meals's by the agent `orchestrator`, g-health's `Not yet known`
and g-guests's the person's own; this file also makes one reason carried and one waiting successor's placement reason suggested. At 390 and 1280.
"""

import json

import pytest
from support_edit_and_reason_pages import (
    VIEWPORTS,
    browser_only,
    capture_requests,
    chromium,
    events,
    link_id,
    link_props,
    node_props,
    open_details,
    open_page,
    press,
    press_write,
    serve_store,
    wait_until,
    writes,
)
from support_edit_and_reason_pages import body_of as body

pytestmark = browser_only

PANTRY = "A pantry in order makes cooking quicker to start."
MEALS = "Supper is where most of a kitchen's use happens."
GUESTS = "Cooking for others is the point of a good kitchen."
SUCCESSOR = "A second dinner shows the first one was not luck."


def set_up(store):
    """g-guests's reason becomes carried from the link g-pantry has (its from-node is `Pantry in order`); the waiting successor's placement reason is suggested by the agent `orchestrator`."""
    old = store.query("MATCH (:Node {id: 'g-pantry'})-[r:SUPPORTS]->(:Node {id: 'g-kitchen'}) RETURN r.id AS id")[0][
        "id"
    ]
    store.query(
        "MATCH (:Node {id: 'g-guests'})-[r:SUPPORTS]->(:Node {id: 'g-kitchen'}) SET r.reason_source = $s RETURN count(r) AS n",
        {"s": f"carried:{old}"},
    )
    store.query(
        "MATCH (n:Node {id: 'm-dinner-party-2'}) SET n.placement_reason_source = 'suggested:agent:orchestrator' RETURN n.id AS id"
    )


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


@pytest.fixture
def service(tmp_path):
    with serve_store(tmp_path, set_up) as pair:
        yield pair


def reason_box(view, words):
    box = view.locator("[data-reason]").filter(has_text=words)
    assert box.count() == 1, f"no single reason with {words!r}: {view.inner_text()[:600]!r}"
    return box.first


def keys(box):
    return {
        "use": box.locator('button[data-action="keep_reason"]'),
        "edit": box.locator('button[data-action="edit_reason"]'),
        "save": box.locator('button[data-action="save_reason"]'),
        "field": box.locator('[data-field="reason"]'),
    }


# ---------------------------------------------------------------- which reasons offer what
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_use_these_words_sits_beside_a_suggested_or_carried_reason_and_beside_no_other(browser, service, viewport):
    url, _store = service
    phone = viewport == "phone"
    context, page = open_page(browser, url, viewport)
    try:
        for node, words, note, use, edit in (
            ("g-pantry", PANTRY, "Suggested by Intendora", True, True),
            ("g-meals", MEALS, "Suggested by orchestrator", True, True),
            ("g-guests", GUESTS, "Carried from Pantry in order", True, True),
            ("g-health", "Not yet known", None, False, True),
        ):
            view = open_details(page, node, phone)
            box = reason_box(view, words)
            if note:
                assert note in box.inner_text(), (node, box.inner_text())
            k = keys(box)
            assert (k["use"].count() == 1) is use and (k["edit"].count() == 1) is edit, (node, box.inner_text())
            page.locator('button[data-action="back"], button:has-text("Back")').first.click()
            wait_until(lambda: page.locator('[data-view="overview"]').count() >= 1)
        own = open_details(page, "g-kitchen", phone)  # the twin: the person's own reason offers nothing to keep
        mine = own.locator("[data-reason]").filter(has_text="It keeps the kitchen")
        if mine.count():
            assert keys(mine.first)["use"].count() == 0
    finally:
        context.close()


# ---------------------------------------------------------------- Use these words
@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("node,words", [("g-pantry", PANTRY), ("g-meals", MEALS), ("g-guests", GUESTS)])
def test_use_these_words_keeps_the_words_as_the_persons_with_one_changed_event(browser, service, viewport, node, words):
    url, store = service
    phone = viewport == "phone"
    lid = link_id(url, node, "g-kitchen")
    before = link_props(store, lid)
    context, page = open_page(browser, url, viewport)
    try:
        sent = capture_requests(page)
        view = open_details(page, node, phone)
        box = reason_box(view, words)
        answer = press_write(page, keys(box)["use"], "keep_reason", phone, what="the key")
        assert answer.json()["ok"] is True, answer.text()
        asked = [body(r) for r in writes(sent) if "keep_reason" in r.url]
        assert len(asked) == 1 and asked[0]["link_id"] == lid and asked[0]["idempotency_key"], asked
        after = link_props(store, lid)
        assert (after["reason"], after["reason_source"]) == (words, "person") and before["reason_source"] != "person"
        ev = events(store, "keep_reason")
        assert len(ev) == 1 and ev[0]["kind"] == "changed" and ev[0]["link_id"] == lid, ev
        assert before["reason_source"] in ev[0]["before"] and '"person"' in ev[0]["after"] and words in ev[0]["before"]
        mine = reason_box(view, words)
        assert wait_until(
            lambda: "Suggested by" not in mine.inner_text() and "Carried from" not in mine.inner_text()
        ), "the note is still beside the words"
        assert keys(mine)["use"].count() == 0, "Use these words is still offered for words that are the person's now"
    finally:
        context.close()


def test_only_the_reason_chosen_changes_the_others_stay_as_they_were(browser, service):
    url, store = service
    meals, pantry = link_id(url, "g-meals", "g-kitchen"), link_id(url, "g-pantry", "g-kitchen")
    context, page = open_page(browser, url, "phone")
    try:
        view = open_details(page, "g-meals", True)
        press_write(page, keys(reason_box(view, MEALS))["use"], "keep_reason", True, what="Use these words")
        assert link_props(store, meals)["reason_source"] == "person"
        assert link_props(store, pantry)["reason_source"] == "suggested:system", "another reason was kept too"
    finally:
        context.close()


# ---------------------------------------------------------------- the edit field
@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("node,words", [("g-pantry", PANTRY), ("g-health", "Not yet known")])
def test_new_words_are_saved_as_the_persons_own_through_edit_link(browser, service, viewport, node, words):
    url, store = service
    phone = viewport == "phone"
    lid = link_id(url, node, "g-kitchen")
    context, page = open_page(browser, url, viewport)
    try:
        sent = capture_requests(page)
        view = open_details(page, node, phone)
        box = reason_box(view, words)
        press(page, keys(box)["edit"], phone, what="Edit")
        assert wait_until(lambda: keys(box)["field"].count() == 1), "Edit shows no field"
        assert keys(box)["field"].input_value() == words, "the field does not start with the reason as it is"
        assert float(keys(box)["field"].evaluate("e => parseFloat(getComputedStyle(e).fontSize)")) >= 16
        keys(box)["field"].fill("My own words about the pantry.")
        answer = press_write(page, keys(box)["save"], "edit_link", phone, what="the key")
        assert answer.json()["ok"] is True, answer.text()
        asked = [body(r) for r in writes(sent) if "edit_link" in r.url]
        assert (
            len(asked) == 1 and asked[0]["link_id"] == lid and asked[0]["reason"] == "My own words about the pantry."
        ), asked
        after = link_props(store, lid)
        assert (after["reason"], after["reason_source"]) == ("My own words about the pantry.", "person")
        ev = events(store, "edit_link")
        assert len(ev) == 1 and ev[0]["link_id"] == lid and words in ev[0]["before"], ev
        mine = reason_box(view, "My own words about the pantry.")
        assert wait_until(lambda: "Suggested by" not in mine.inner_text() and "Carried from" not in mine.inner_text())
    finally:
        context.close()


def test_an_empty_reason_is_refused_in_the_servers_words_and_nothing_is_written(browser, service):
    url, store = service
    lid = link_id(url, "g-pantry", "g-kitchen")
    context, page = open_page(browser, url, "phone")
    try:
        view = open_details(page, "g-pantry", True)
        box = reason_box(view, PANTRY)
        press(page, keys(box)["edit"], True, what="Edit")
        keys(box)["field"].fill("   ")
        answer = press_write(page, keys(box)["save"], "edit_link", True, what="the key")
        assert answer.json()["ok"] is False and answer.json()["error"]["rule"] == "a_reason_cannot_be_empty", (
            answer.text()
        )
        message = answer.json()["error"]["message"]
        assert wait_until(lambda: message in view.inner_text()), f"the refusal says {message!r} nowhere on the page"
        assert (
            link_props(store, lid)["reason"] == PANTRY and link_props(store, lid)["reason_source"] == "suggested:system"
        )
        assert events(store, "edit_link") == [] and events(store, "keep_reason") == []
    finally:
        context.close()


# ---------------------------------------------------------------- a waiting successor's placement reason
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_suggested_placement_reason_of_a_waiting_successor_is_kept_on_the_node(browser, service, viewport):
    url, store = service
    phone = viewport == "phone"
    assert node_props(store, "m-dinner-party-2")["placement_reason_source"] == "suggested:agent:orchestrator"
    context, page = open_page(browser, url, viewport)
    try:
        sent = capture_requests(page)
        view = open_details(page, "m-dinner-party", phone)
        box = reason_box(view, SUCCESSOR)
        assert "Suggested by orchestrator" in box.inner_text()
        answer = press_write(page, keys(box)["use"], "keep_reason", phone, what="the key")
        assert answer.json()["ok"] is True, answer.text()
        asked = [body(r) for r in writes(sent) if "keep_reason" in r.url]
        assert len(asked) == 1 and asked[0].get("node_id") == "m-dinner-party-2" and "link_id" not in asked[0], asked
        after = node_props(store, "m-dinner-party-2")
        assert (after["placement_reason"], after["placement_reason_source"]) == (SUCCESSOR, "person")
        ev = events(store, "keep_reason")
        assert len(ev) == 1 and json.loads(ev[0]["after"])["reason_source"] == "person", ev
    finally:
        context.close()
