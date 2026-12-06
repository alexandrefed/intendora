"""Step 10b2, server half: `create_node` under a parent whose eight positions are all held (Story 9.2: "Given a parent with eight positioned children, when a ninth is added ...").
Written by the tester; the builder never edits tests/.

The design these checks pin (from the server owner):
  * `create_node` with no `position`, no `waiting` and no `swap`, under a parent whose eight positions are all held, is REFUSED (409): rule `the_eight_positions_are_full`, the sentence
    `Some of these belong under a new middle Goal.`, and the three choices (group, wait, swap) in the error's `detail`; nothing is written. (The page shows its three keys from this refusal.)
    Under a parent that is not full, or with a free position, `create_node` is unchanged (the twins).
  * `waiting: true` with no position: the node waits for a place (SUPPORTS link `waiting` true, no position, its reason kept).
    `position` plus `swap: true`: the node takes that position and the node that held it waits, keeping its link id, reason and reason_source. Each is ONE operation, ONE event, ONE undo:
    reversing it puts everything back, the swapped node in its place again.
  * A flag is exactly `true` when present (as `content/shapes.py check_step` says for 5.6); `waiting` and `swap` together, or `swap` with no position, are refused.
  * Keep's 5.6 swap and `create_node`'s swap leave the same state for the same input (one shared place).
"id" fields and the word `detail` for the three choices are the tester's reading ("derived"): the error's detail must name group, wait and swap.
"""

import json

import pytest
from support_place_move_retire import (
    NINTH,
    USED,
    do,
    link_count,
    live_link,
    node_count,
    node_props,
    open_placing,
    positions,
    refused_somehow,
    supports,
)
from support_record_and_patch import CLOCK_MON, ORIGIN, bad, counts, good, reverse

FULL = "the_eight_positions_are_full"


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


def add(mon, parent="m-full", **more):
    return do(
        mon, "create_node", {"type": "Step", "title": "New thing", "parent_id": parent, "reason": "It helps.", **more}
    )


# ------------------------------------------------------------------ (1) the full parent refuses a node with no place named
def test_no_position_under_a_full_parent_is_refused_with_the_words_the_rule_and_the_three_choices_and_nothing_is_written(
    mon, store
):
    assert len(positions(store, "m-full")) == 8
    before = totals(store)
    err = bad(add(mon), 409, FULL)
    assert err["message"] == NINTH
    detail = json.dumps(err.get("detail")).lower()
    for word in ("group", "wait", "swap"):
        assert word in detail, (word, err)
    assert totals(store) == before and not store.query("MATCH (n:Node {title:'New thing'}) RETURN n.id AS id")


def test_the_same_add_is_unchanged_under_a_parent_that_is_not_full_and_with_a_free_position(mon, store):
    assert len(positions(store, "g-b")) == 6
    body = good(add(mon, parent="g-b"))  # no position under a parent with room: it takes the lowest free square
    assert live_link(store, body["result"]["node_id"], "g-b").get("position") == 7
    good(add(mon, parent="g-b", position=8))
    good(do(mon, "retire_link", {"link_id": live_link(store, "f4", "m-full")["id"]}))  # m-full has a free position now
    assert len(positions(store, "m-full")) == 7
    good(add(mon, position=4))
    freed = live_link(store, "f5", "m-full")["position"]
    good(do(mon, "retire_link", {"link_id": live_link(store, "f5", "m-full")["id"]}))
    free = sorted(set(range(1, 9)) - set(positions(store, "m-full").values()))
    assert free == [freed], free  # exactly one square is free: the one f5 let go
    body = good(add(mon))  # seven held again: not full, so a node with no place named takes the free one
    assert live_link(store, body["result"]["node_id"], "m-full").get("position") == freed == 5


def test_a_held_position_without_swap_is_still_the_used_position_refusal(mon, store):
    before = totals(store)
    err = bad(
        add(mon, parent="g-b", position=3), 409, "one_node_per_position_under_a_parent"
    )  # g-b is not full: x3 holds 3
    assert err["message"].startswith(USED) and totals(store) == before


# ------------------------------------------------------------------ (2) it waits, or it swaps; one event, one undo
def test_waiting_true_with_no_position_makes_a_node_that_waits_with_its_reason_a_plain_create_taken_back_by_archiving(
    mon, store
):
    held = positions(store, "m-full")
    body = good(add(mon, waiting=True, reason="It can wait for a place."))
    node_id = body["result"]["node_id"]
    link = live_link(store, node_id, "m-full")
    assert link["waiting"] is True and link.get("position") is None, link
    assert (link["reason"], link["reason_source"]) == ("It can wait for a place.", "person")
    assert positions(store, "m-full") == held, "a waiting node never counts toward the eight"
    assert body["undo"] is None, (
        "a plain create has no undo: archiving takes it back (architecture 8.2, test_reverse_event)"
    )
    good(do(mon, "archive_node", {"node_id": node_id}))
    assert node_props(store, node_id).get("archived_at") is not None and positions(store, "m-full") == held


def swapped(mon):
    """f4 is swapped out of m-full's position 4 by a new Step. Returns (response body, the new node's id)."""
    body = good(add(mon, position=4, swap=True, reason="It matters more."))
    return body, body["result"]["node_id"]


def test_a_swap_takes_the_position_the_holder_waits_and_keeps_its_link_id_reason_and_source(mon, store):
    held = positions(store, "m-full")
    victim = live_link(store, "f4", "m-full")
    body, new = swapped(mon)
    assert live_link(store, new, "m-full")["position"] == 4
    waiting = live_link(store, "f4", "m-full")
    assert waiting["waiting"] is True and waiting.get("position") is None, waiting
    assert (waiting["id"], waiting["reason"], waiting["reason_source"]) == (
        victim["id"],
        victim["reason"],
        victim["reason_source"],
    )
    assert node_props(store, "f4").get("archived_at") is None, "the swapped node is not archived"
    assert positions(store, "m-full") == {**{k: v for k, v in held.items() if k != "f4"}, new: 4}
    assert len(body["events"]) == 1 and body["undo"], (
        "one operation, one event recording the new node and the link it demoted, one undo"
    )
    before = counts(store)
    out = good(reverse(mon, body["undo"]["event_id"]))
    assert counts(store)[0] == before[0] + 1 and len(out["events"]) == 1, "one compensating event"
    back = live_link(store, "f4", "m-full")
    assert back["id"] == victim["id"] and back["position"] == 4 and back.get("waiting") is not True, back
    assert (back["reason"], back["reason_source"]) == (victim["reason"], victim["reason_source"])
    assert positions(store, "m-full") == held, "the undo did not put everything back"
    assert node_props(store, new).get("archived_at") is not None, "the new node is archived by the undo"
    assert not [x for x in supports(store, new, "m-full") if x.get("ended_at") is None]


LATER = "Reverse the later change first."


@pytest.mark.parametrize("change", ["the new node", "the held link"])
def test_a_swap_is_not_reversed_when_the_new_node_or_the_held_link_changed_since(mon, store, change):
    body, new = swapped(mon)
    link = live_link(store, new, "m-full") if change == "the new node" else live_link(store, "f4", "m-full")
    good(do(mon, "retire_link", {"link_id": link["id"]}))
    before = totals(store)
    err = bad(reverse(mon, body["undo"]["event_id"]), 409, err_rule(mon, body))
    assert err["message"] == LATER and totals(store) == before


def err_rule(mon, body):
    """The refusal's rule id is the builder's: read it from the answer, not from the test."""
    r = reverse(mon, body["undo"]["event_id"])
    return r.json()["error"]["rule"]


# ------------------------------------------------------------------ (3) a flag is exactly true; the two together are refused
@pytest.mark.parametrize(
    "more",
    [
        {"waiting": "yes"},
        {"waiting": False},
        {"waiting": 1},
        {"waiting": True, "position": 4},
        {"swap": True},
        {"swap": "yes", "position": 4},
        {"swap": 1, "position": 4},
        {"swap": False, "position": 4},
        {"waiting": True, "swap": True},
        {"waiting": True, "swap": True, "position": 4},
    ],
    ids=[
        "waiting text",
        "waiting false",
        "waiting one",
        "waiting with a position",
        "swap with no position",
        "swap text",
        "swap one",
        "swap false",
        "waiting and swap",
        "waiting and swap with a position",
    ],
)
def test_a_flag_is_true_when_present_and_waiting_with_swap_or_swap_alone_is_refused_with_nothing_written(
    mon, store, more
):
    before = totals(store)
    refused_somehow(add(mon, **more))
    assert totals(store) == before
    good(add(mon, waiting=True))  # must-allow: the same call with the one flag right


# ------------------------------------------------------------------ (4) Keep's swap and create_node's swap leave the same state
