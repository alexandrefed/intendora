"""Step 10b1: things are placed, moved, retired and archived, and goals made live, under the eight-position and live-limit rules.
Written by the tester; the builder never edits tests/.

Acceptance check of the node: a ninth child is refused with `Some of these belong under a new middle Goal.`; retire_link sets ended_at and
position_was; swap_positions is one transaction. Story 9.2 (the server side of its criteria; the sheets and their asks are step 10b2).

Names and fields are in the docstring of support_place_move_retire.py. Every refusal sits beside the allowed twin that proves it is not a blanket refusal, and
every refusal checks that nothing was written (events, `Meta.seq`, nodes and links counted before and after). "derived" marks the tester's reading.
"""

import pytest
from support_place_move_retire import (
    LIVE_SENTENCE,
    NINTH,
    USED,
    do,
    events_on,
    link_by_id,
    link_count,
    live_link,
    node_count,
    node_props,
    open_placing,
    positions,
    refused_somehow,
    set_live_limit,
    supports,
)
from support_record_and_patch import CLOCK_MON, ORIGIN, bad, counts, day_body, good, nodes_of


@pytest.fixture
def store(tmp_path):
    s = open_placing(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


def totals(store):
    return counts(store), node_count(store), link_count(store)


# ------------------------------------------------------------------ the eight positions
def test_a_ninth_child_is_refused_with_the_words_and_nothing_is_created(mon, store):
    before = totals(store)
    err = bad(
        do(
            mon,
            "create_node",
            {"type": "Step", "title": "Ninth", "parent_id": "m-full", "position": 4, "reason": "It helps."},
        ),
        409,
        "a_parent_has_at_most_eight_positioned_children",
    )
    assert err["message"] == NINTH
    assert totals(store) == before, "the node and its link are one transaction: neither stays"


def test_a_ninth_child_may_wait_without_a_position_and_does_not_count(mon, store):
    """The twin: the same Step with `waiting: true` is accepted, listed as waiting, and the eight stay eight."""
    body = good(
        do(
            mon,
            "create_node",
            {"type": "Step", "title": "Waits", "parent_id": "m-full", "waiting": True, "reason": "It helps."},
        )
    )
    node_id = body["result"]["node_id"]
    link = live_link(store, node_id, "m-full")
    assert link["waiting"] is True and link.get("position") is None
    assert len(positions(store, "m-full")) == 8


def test_linking_an_existing_node_under_a_full_parent_is_refused_the_same_way(mon, store):
    before = totals(store)
    err = bad(
        do(
            mon,
            "link",
            {"type": "SUPPORTS", "from_id": "g-lone", "to_id": "m-full", "reason": "It helps.", "position": 2},
        ),
        409,
        "a_parent_has_at_most_eight_positioned_children",
    )
    assert err["message"] == NINTH and totals(store) == before
    good(
        do(
            mon,
            "link",
            {"type": "SUPPORTS", "from_id": "g-lone", "to_id": "g-b", "reason": "It helps the sand.", "position": 7},
        )
    )
    assert positions(store, "g-b")["g-lone"] == 7


def test_a_move_to_a_used_position_is_refused_with_the_words_and_nothing_is_swapped(mon, store):
    before = totals(store)
    pos = positions(store, "g-b")
    err = bad(
        do(mon, "move_position", {"node_id": "g-x1", "parent_id": "g-b", "position": 3}),
        409,
        "one_node_per_position_under_a_parent",
        field="position",
    )
    assert err["message"].startswith(USED)
    assert totals(store) == before and positions(store, "g-b") == pos


def test_a_move_to_a_free_position_goes_through_in_one_event_and_repaints_the_square(mon, store):
    body = good(do(mon, "move_position", {"node_id": "g-x1", "parent_id": "g-b", "position": 8}))
    assert positions(store, "g-b")["g-x1"] == 8 and 1 not in positions(store, "g-b").values()
    assert [e["kind"] for e in body["events"]] == ["changed"]
    (event,) = events_on(store, "g-x1", op="move_position")
    assert (event["actor"], event["via"]) == ("person", "web") and event["before_json"] and event["after_json"]
    assert any(c["node_id"] == "g-x1" for c in body["patch"]["cells"])


def test_a_position_outside_one_to_eight_is_refused(mon, store):
    before = totals(store)
    for position in (0, 9, "two"):
        refused_somehow(do(mon, "move_position", {"node_id": "g-x1", "parent_id": "g-b", "position": position}))
    assert totals(store) == before


# ------------------------------------------------------------------ swapping is one transaction
def test_a_swap_that_cannot_complete_changes_neither_square(mon, store):
    """g-a is not a child of g-b: the second half of the swap has nothing to take. Nothing may be left half done."""
    before, pos = totals(store), positions(store, "g-b")
    refused_somehow(do(mon, "swap_positions", {"node_id": "g-x1", "other_id": "g-a", "parent_id": "g-b"}))
    assert totals(store) == before and positions(store, "g-b") == pos


def test_two_squares_trade_positions_in_one_transaction(mon, store):
    body = good(do(mon, "swap_positions", {"node_id": "g-x1", "other_id": "g-x2", "parent_id": "g-b"}))
    pos = positions(store, "g-b")
    assert (pos["g-x1"], pos["g-x2"]) == (2, 1) and pos["g-x3"] == 3
    seqs = [e["seq"] for e in body["events"]]
    assert len(seqs) == 2 and seqs[1] == seqs[0] + 1 and {e["kind"] for e in body["events"]} == {"changed"}
    assert {c["node_id"] for c in body["patch"]["cells"]} >= {"g-x1", "g-x2"}


# ------------------------------------------------------------------ retiring and archiving
def test_a_retired_link_keeps_ended_at_and_position_was_and_its_position_frees(mon, store):
    link = live_link(store, "g-x2", "g-b")
    assert link["position"] == 2
    body = good(do(mon, "retire_link", {"link_id": link["id"]}))
    kept = link_by_id(store, link["id"])
    assert kept["ended_at"] is not None and kept["position_was"] == 2 and kept.get("position") is None
    assert [x["id"] for x in supports(store, "g-x2", "g-b")] == [link["id"]], "the link is kept, History still shows it"
    assert "g-x2" not in positions(store, "g-b")
    (event,) = events_on(store, "g-x2", op="retire_link")
    assert event["link_id"] == link["id"] and [e["kind"] for e in body["events"]] == ["changed"]
    good(
        do(mon, "move_position", {"node_id": "g-x1", "parent_id": "g-b", "position": 2})
    )  # the freed position is free to use


def test_a_link_cannot_be_retired_twice_and_an_unknown_one_is_not_found(mon, store):
    link = live_link(store, "g-x2", "g-b")
    good(do(mon, "retire_link", {"link_id": link["id"]}))
    before = totals(store)
    refused_somehow(do(mon, "retire_link", {"link_id": link["id"]}))  # derived
    r = do(mon, "retire_link", {"link_id": "l-nowhere"})
    assert r.status_code == 404 and r.json()["error"]["rule"] == "no_such_link", r.text
    assert totals(store) == before


def test_archiving_a_node_takes_it_off_the_grid_and_deletes_nothing(mon, store):
    states = nodes_of(day_body(store))
    assert "g-lone" in states and positions(store, "g-a")["g-lone"] == 3
    before_nodes, before_links = node_count(store), link_count(store)
    good(do(mon, "archive_node", {"node_id": "g-lone"}))
    assert node_props(store, "g-lone")["archived_at"] is not None
    assert (node_count(store), link_count(store)) == (before_nodes, before_links), "nothing is deleted"
    assert "g-lone" not in nodes_of(day_body(store))
    assert "g-lone" not in positions(store, "g-a")
    assert all(x.get("ended_at") is not None for x in supports(store, "g-lone", "g-a"))
    assert events_on(store, "g-lone", op="archive_node")


def test_the_waiting_node_takes_a_freed_position_and_loses_waiting(mon, store):
    waiting = good(
        do(
            mon,
            "create_node",
            {"type": "Step", "title": "Waits", "parent_id": "m-full", "waiting": True, "reason": "It helps."},
        )
    )["result"]["node_id"]
    # the position is used: refused with the words; a node that does not wait is refused too
    before = totals(store)
    err = bad(
        do(mon, "place_waiting", {"node_id": waiting, "parent_id": "m-full", "position": 4}),
        409,
        "one_node_per_position_under_a_parent",
    )
    assert err["message"].startswith("This position is already used under this")
    assert (
        "only one item" not in err["message"] and "every square" in err["message"]
    )  # GR28: a full block says so; a block with room names its free squares
    refused_somehow(
        do(mon, "place_waiting", {"node_id": "f1", "parent_id": "m-full", "position": 4})
    )  # derived: f1 is not waiting
    assert totals(store) == before
    good(do(mon, "retire_link", {"link_id": live_link(store, "f4", "m-full")["id"]}))
    body = good(do(mon, "place_waiting", {"node_id": waiting, "parent_id": "m-full", "position": 4}))
    link = live_link(store, waiting, "m-full")
    assert link["position"] == 4 and not link.get("waiting")
    assert [e["kind"] for e in body["events"]] == ["changed"] and len(positions(store, "m-full")) == 8


# ------------------------------------------------------------------ Add here, and links
def test_add_here_creates_the_node_and_its_link_in_one_transaction(mon, store):
    before_nodes, before_links, before = node_count(store), link_count(store), counts(store)
    body = good(
        do(
            mon,
            "create_node",
            {
                "type": "Step",
                "title": "Call the surveyor",
                "parent_id": "g-b",
                "position": 7,
                "reason": "It moves the sand goal.",
            },
        )
    )
    node_id, link_id = body["result"]["node_id"], body["result"]["link_id"]
    assert (node_count(store), link_count(store)) == (before_nodes + 1, before_links + 1)
    node = node_props(store, node_id)
    assert (node["title"], node["created_by"]) == ("Call the surveyor", "person")
    link = live_link(store, node_id, "g-b")
    assert link["id"] == link_id and link["position"] == 7
    assert (link["reason"], link["reason_source"]) == ("It moves the sand goal.", "person")
    assert counts(store)[0] == before[0] + len(body["events"]) and len(body["events"]) >= 1
    assert any(c["node_id"] == node_id for c in body["patch"]["cells"])


@pytest.mark.parametrize("blank", ["", "   "])
def test_a_node_needs_its_reason_and_without_it_neither_the_node_nor_the_link_is_made(mon, store, blank):
    before = totals(store)
    bad(
        do(
            mon,
            "create_node",
            {"type": "Step", "title": "No reason", "parent_id": "g-b", "position": 7, "reason": blank},
        ),
        409,
        "a_reason_cannot_be_empty",
    )
    assert totals(store) == before


def test_a_goal_without_a_test_of_done_is_not_created_but_with_one_it_is(mon, store):
    before = totals(store)
    bad(
        do(
            mon,
            "create_node",
            {"type": "Goal", "title": "Vague", "parent_id": "g-a", "position": 4, "reason": "It helps.", "fields": {}},
        ),
        409,
        "a_goal_needs_a_test_of_done_or_ongoing",
    )
    assert totals(store) == before
    good(
        do(
            mon,
            "create_node",
            {
                "type": "Goal",
                "title": "Clear",
                "parent_id": "g-a",
                "position": 4,
                "reason": "It helps.",
                "fields": {"test_of_done": "I can say when."},
            },
        )
    )
    assert node_count(store) == before[1] + 1


def test_a_habit_can_never_be_the_blocker_of_a_requires_or_blocks_link(mon, store):
    before = totals(store)
    bad(
        do(mon, "link", {"type": "BLOCKS", "from_id": "h-a", "to_id": "g-lone", "reason": "It stops it."}),
        409,
        "a_habit_cannot_be_a_blocker",
    )
    bad(
        do(mon, "link", {"type": "REQUIRES", "from_id": "g-lone", "to_id": "h-b", "reason": "It needs it."}),
        409,
        "a_habit_cannot_be_a_blocker",
    )
    assert totals(store) == before
    good(
        do(mon, "link", {"type": "BLOCKS", "from_id": "m-spare", "to_id": "g-lone", "reason": "It stops it."})
    )  # the twin: a Milestone may
    assert link_count(store) == before[2] + 1


# ------------------------------------------------------------------ the live limit
def says(body):
    return (body["result"] or {}).get("message")


def test_the_fourth_live_goal_is_said_once_and_accepted(mon, store):
    """Three live related Goals (g-a, g-b, g-c3) and `live_limit` 3 (the default): the fourth goes live and the sentence comes back."""
    body = good(do(mon, "set_live", {"node_id": "g-c4", "live": True}))
    assert says(body) == LIVE_SENTENCE.format(n=4)
    assert node_props(store, "g-c4")["live"] is True
    assert [e["kind"] for e in body["events"]] == ["changed"]


def test_below_the_limit_nothing_is_said_and_parking_is_the_other_answer(mon, store):
    good(do(mon, "set_live", {"node_id": "g-c3", "live": False}))  # parking one: two live now
    body = good(do(mon, "set_live", {"node_id": "g-c4", "live": True}))
    assert not says(body), "three live goals is the limit, not above it"
    assert node_props(store, "g-c3")["live"] is False and node_props(store, "g-c4")["live"] is True


def test_the_limit_is_the_one_in_the_settings(mon, store):
    set_live_limit(store, 4)
    assert not says(good(do(mon, "set_live", {"node_id": "g-c4", "live": True})))


def test_only_a_goal_is_made_live_beside_one_that_is(mon, store):
    """derived."""
    before = totals(store)
    refused_somehow(do(mon, "set_live", {"node_id": "q-a", "live": True}))
    assert totals(store) == before
    good(do(mon, "set_live", {"node_id": "g-c4", "live": True}))
