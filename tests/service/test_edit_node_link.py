"""Step 10a1: a node or link is edited in place, refused when it changed since it was read. Written by the tester; the builder never edits tests/.

Acceptance check of the node: `edit_node` with a stale version is refused naming the rule; a good edit writes one changed event with
before_json and after_json. Story 9.1 (the server side of its criteria; the browser ones belong to step 10a2).

The names (operations, input fields, the version) are in the docstring of support_edit_node_link.py. Each refusal sits beside the allowed twin that
proves it is not a blanket refusal, and every refusal checks the event count and `Meta.seq` before and after. "derived" marks the tester's own reading.
"""

import datetime

import pytest
from support_edit_node_link import (
    conflict,
    edit,
    edit_link,
    events_on,
    link_between,
    node_props,
    open_roll,
    refused_somehow,
    version_of,
)
from support_record_and_patch import CLOCK_MON, ORIGIN, bad, counts, day_body, good, new_key, nodes_of, open_loaded


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


def edits(store, node_id, op="edit_node"):
    return [e for e in events_on(store, node_id) if e["op"] == op]


# ------------------------------------------------------------------ the before-check
def test_a_stale_version_is_refused_naming_the_rule_and_a_fresh_one_goes_through(mon, store):
    read = version_of(store, "h-daily")
    good(edit(mon, "h-daily", read, {"title": "First change"}))  # someone else's edit, after the phone read the node
    before = counts(store)
    conflict(edit(mon, "h-daily", read, {"title": "Phone's change"}), "the_node_changed_since_it_was_read")
    assert counts(store) == before
    assert node_props(store, "h-daily")["title"] == "First change"
    good(edit(mon, "h-daily", version_of(store, "h-daily"), {"title": "Phone's change"}))
    assert node_props(store, "h-daily")["title"] == "Phone's change"


def test_a_body_without_the_version_is_invalid_but_with_it_the_edit_goes_through(mon, store):
    """derived: the before-check cannot be skipped by leaving the version out."""
    before = counts(store)
    refused_somehow(edit(mon, "h-daily", None, {"title": "No version"}), codes=("invalid",))
    assert counts(store) == before and node_props(store, "h-daily")["title"] == "h-daily"
    good(edit(mon, "h-daily", version_of(store, "h-daily"), {"title": "With version"}))


def test_an_unknown_node_is_not_found_beside_a_known_one(mon, store):
    before = counts(store)
    bad(edit(mon, "no-such", 1, {"title": "x"}), 404, "no_such_node")
    assert counts(store) == before
    good(edit(mon, "h-daily", version_of(store, "h-daily"), {"title": "x"}))


def test_the_same_key_replays_even_though_the_version_has_moved_on(mon, store):
    """derived: a retry of a save that already happened answers as the first time (8.1), it is not a conflict."""
    key, read = new_key(), version_of(store, "h-daily")
    first = good(edit(mon, "h-daily", read, {"title": "Once"}, key=key))
    before = counts(store)
    again = good(edit(mon, "h-daily", read, {"title": "Once"}, key=key))
    assert again["result"]["replayed"] is True and again["events"] == [first["events"][0]]
    assert counts(store) == before


# ------------------------------------------------------------------ a good edit
def test_a_good_edit_writes_one_changed_event_with_the_old_and_the_new_values(mon, store):
    before = counts(store)
    body = good(edit(mon, "h-daily", version_of(store, "h-daily"), {"title": "Read for ten minutes"}))
    assert counts(store) == (before[0] + 1, before[1] + 1)
    assert [e["kind"] for e in body["events"]] == ["changed"]
    (event,) = edits(store, "h-daily")
    assert (event["actor"], event["via"]) == ("person", "web")
    assert "h-daily" in event["before_json"] and "Read for ten minutes" not in event["before_json"]
    assert "Read for ten minutes" in event["after_json"]
    assert node_props(store, "h-daily")["title"] == "Read for ten minutes"
    states = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert states["h-daily"]["title"] == "Read for ten minutes", (
        "the square repaints alone: the patch carries the edited node"
    )
    assert set(states) == {"h-daily"}


def test_several_fields_saved_together_are_one_event_and_a_changed_priority_is_in_the_patch(mon, store):
    """h-daily starts important and not urgent (priority `i`); the Habit's own words and target change with it."""
    assert nodes_of(day_body(store))["h-daily"]["priority"] == "i"
    before = counts(store)
    body = good(
        edit(
            mon,
            "h-daily",
            version_of(store, "h-daily"),
            {"urgent": True, "minimum": "Two minutes with the book.", "daily_target": 3, "when_where": "On the train"},
        )
    )
    assert counts(store) == (before[0] + 1, before[1] + 1), "one event for the whole save"
    (event,) = edits(store, "h-daily")
    assert "Two minutes with the book." in event["after_json"] and "One minute." in event["before_json"]
    stored = node_props(store, "h-daily")
    assert (stored["urgent"], stored["daily_target"], stored["when_where"]) == (True, 3, "On the train")
    assert {n["node_id"]: n for n in body["patch"]["nodes"]}["h-daily"]["priority"] == "iu"


def test_an_edit_that_changes_nothing_writes_nothing(mon, store):
    """derived: the same words saved again are not a change."""
    before = counts(store)
    body = good(edit(mon, "h-daily", version_of(store, "h-daily"), {"title": "h-daily"}))
    assert body["events"] == [] and counts(store) == before


def test_a_milestones_target_date_is_stored_as_a_date_and_a_bad_date_is_refused(tmp_path, client):
    s = open_roll(tmp_path / "roll")
    try:
        c = client(s, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)
        before = counts(s)
        refused_somehow(edit(c, "m-roll", version_of(s, "m-roll"), {"target_date": "next week"}), codes=("invalid",))
        assert counts(s) == before
        good(edit(c, "m-roll", version_of(s, "m-roll"), {"target_date": "2027-06-30"}))
        assert node_props(s, "m-roll")["target_date"] == datetime.date(2027, 6, 30)
    finally:
        s.close()


# ------------------------------------------------------------------ what cannot be edited
def test_a_node_type_never_changes_beside_an_ordinary_edit(mon, store):
    before = counts(store)
    bad(edit(mon, "h-daily", version_of(store, "h-daily"), {"type": "Goal"}), 409, "a_node_type_never_changes")
    refused_somehow(edit(mon, "h-daily", version_of(store, "h-daily"), {"id": "other"}))
    refused_somehow(edit(mon, "h-daily", version_of(store, "h-daily"), {"colour_of_my_dreams": "blue"}))
    assert counts(store) == before
    good(edit(mon, "h-daily", version_of(store, "h-daily"), {"title": "Fine"}))


def test_a_refused_field_in_a_save_keeps_the_good_fields_out_too(mon, store):
    """derived: one save is all or nothing."""
    before = counts(store)
    refused_somehow(edit(mon, "h-daily", version_of(store, "h-daily"), {"title": "Should not stay", "type": "Goal"}))
    assert counts(store) == before and node_props(store, "h-daily")["title"] == "h-daily"


@pytest.mark.parametrize("blank", ["", "   "])
def test_the_test_of_done_of_a_goal_that_is_not_ongoing_cannot_be_cleared(mon, store, blank):
    before = counts(store)
    bad(
        edit(mon, "g-a", version_of(store, "g-a"), {"test_of_done": blank}),
        409,
        "a_goal_needs_a_test_of_done_or_ongoing",
    )
    assert counts(store) == before and node_props(store, "g-a")["test_of_done"] == "Done when it is done."


def test_a_new_test_of_done_is_accepted_and_an_ongoing_goal_may_have_none(mon, store):
    good(edit(mon, "g-a", version_of(store, "g-a"), {"test_of_done": "I can run ten kilometres."}))
    assert node_props(store, "g-a")["test_of_done"] == "I can run ten kilometres."
    good(edit(mon, "g-c", version_of(store, "g-c"), {"ongoing": True}))
    good(edit(mon, "g-c", version_of(store, "g-c"), {"test_of_done": ""}))
    assert not node_props(store, "g-c").get("test_of_done")


def test_the_centre_goal_can_never_be_made_ongoing_but_another_goal_can(mon, store):
    before = counts(store)
    bad(edit(mon, "g-centre", version_of(store, "g-centre"), {"ongoing": True}), 409, "the_centre_is_never_ongoing")
    assert counts(store) == before and not node_props(store, "g-centre").get("ongoing")
    good(edit(mon, "g-b", version_of(store, "g-b"), {"ongoing": True}))
    assert node_props(store, "g-b")["ongoing"] is True


def test_a_goal_takes_a_colour_and_an_icon_in_one_event_and_nobody_else_does(mon, store):
    before = counts(store)
    bad(edit(mon, "g-a", version_of(store, "g-a"), {"colour": "purple"}), 409, "a_colour_is_a_hex_value")
    refused_somehow(
        edit(mon, "h-daily", version_of(store, "h-daily"), {"colour": "#7A1E64"})
    )  # derived: open choice 4, no colour on a Habit
    refused_somehow(edit(mon, "q-trip", version_of(store, "q-trip"), {"icon": "compass"}))  # derived
    assert counts(store) == before
    good(edit(mon, "g-a", version_of(store, "g-a"), {"colour": "#7A1E64", "icon": "compass"}))
    assert counts(store) == (before[0] + 1, before[1] + 1)
    stored = node_props(store, "g-a")
    assert (stored["colour"], stored["icon"]) == ("#7A1E64", "compass")


# ------------------------------------------------------------------ the link's reason
def test_a_link_reason_is_rewritten_as_the_persons_and_the_old_words_stay_in_the_event(mon, store):
    link = link_between(store, "h-daily", "g-a")
    store.query(
        "MATCH (:Node {id:'h-daily'})-[r:SUPPORTS {id:$id}]->() SET r.reason_source = 'suggested:agent:helper' RETURN count(r) AS n",
        {"id": link["id"]},
    )
    before = counts(store)
    body = good(edit_link(mon, link["id"], "Reading keeps my evenings quiet."))
    assert counts(store) == (before[0] + 1, before[1] + 1)
    now = link_between(store, "h-daily", "g-a")
    assert (now["reason"], now["reason_source"]) == ("Reading keeps my evenings quiet.", "person")
    assert [e["kind"] for e in body["events"]] == ["changed"]
    (event,) = edits(store, "h-daily", op="edit_link")
    assert event["link_id"] == link["id"] and (event["actor"], event["via"]) == ("person", "web")
    assert "h-daily helps g-a" in event["before_json"] and "suggested:agent:helper" in event["before_json"]
    assert "Reading keeps my evenings quiet." in event["after_json"] and '"person"' in event["after_json"]


@pytest.mark.parametrize("blank", ["", "   "])
def test_an_empty_reason_is_refused_and_the_link_is_unchanged(mon, store, blank):
    link = link_between(store, "h-daily", "g-a")
    before = counts(store)
    bad(edit_link(mon, link["id"], blank), 409, "a_reason_cannot_be_empty")
    assert counts(store) == before and link_between(store, "h-daily", "g-a") == link


def test_a_link_that_does_not_exist_is_not_found_beside_one_that_does(mon, store):
    before = counts(store)
    r = edit_link(mon, "l-nowhere", "Whatever.")
    assert (
        r.status_code == 404
        and r.json()["error"]["code"] == "not_found"
        and r.json()["error"]["nothing_written"] is True
    ), r.text
    assert counts(store) == before
    good(edit_link(mon, link_between(store, "h-daily", "g-a")["id"], "Whatever."))
