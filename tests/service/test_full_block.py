"""A full block: when a goal's eight positions are full, a new Step can wait off the grid, or swap with one already placed (UX 03-sitting-c-breakdown-routine-first-day.md line 35; epics Story 7.6
lines 1295 and 1514; architecture 7.4 "Waiting for a position", 8.2 `read_node` `waiting`; node `full-block`). Written by the tester; the builder never edits tests/.

What the node says: a 5.6 answer `{title, waiting: true}` (no position) and `{title, position, swap: true}` are accepted by the shape check (`content/shapes.py`); Keep of the block writes the waiting Step as a
SUPPORTS link with `waiting` true and no position, keeping its reason, listed under the parent's `waiting`; a swap puts the new Step at that position and the Step it replaces waits with its link and reason
unchanged; the eight-position rule never lets a ninth be positioned.

Derived readings (the tester's; the node names no more):
    * the shape of 5.6 is one of `{title|item, position}` (today's), `{title|item, waiting: true}` (no position) or `{title|item, position, swap: true}`; `waiting` and `swap` are `true` when present; `waiting` with
      a position, `swap` with no position, or any other mix is refused with `a_draft_value_has_the_wrong_shape`;
    * the replaced Step keeps its link: same link id, `reason` and `reason_source`, `waiting` true, no `position` (the 8.4 rule for a Step whose position was given away); it is not archived;
    * a swap names a position another Step holds; the same answer without `swap` is today's refusal, `one_node_per_position_under_a_parent`, with nothing written.
The block is set up with the real operations: the invented person's block answers (`entries`), and eight Steps put under the goal with `create_node` before Keep.
"""

import pytest
from support_keep_session import inner, keep, written_state
from support_keepv2 import HULL, SEED_IDS, entries, save, save_entries, seeded
from support_record_and_patch import NOW_MON, new_key
from support_setup_drafts_and_tools import body, refuse

from conftest import mod

FIRST = "Clear the bench and plug in the heat gun to check it still works. Five minutes."
FIRST_REASON = "Nothing starts until the bench is clear and the heat gun works."
WRONG = "a_draft_value_has_the_wrong_shape"
TAKEN = "one_node_per_position_under_a_parent"


def occupied(store):
    """Eight Steps under the goal, one at each position, made with `create_node` as the person."""
    made = {}
    for position in range(1, 9):
        out = mod("ops.nodes").create_node(
            store,
            {
                "type": "Step", "title": f"Already placed {position}", "parent_id": HULL, "position": position,
                "reason": f"Placed at {position} before the block.", "idempotency_key": new_key(),
            },
            actor="person", via="web", now=NOW_MON,
        )  # fmt: skip
        made[position] = out["result"]["node_id"]
    return made


@pytest.fixture
def block(tmp_path):
    """The goal's block answered (but for 5.6, which each test gives) and its eight positions already full. Returns `(store, who, placed)`."""
    store, who = seeded(tmp_path / "full", "start")
    own = [
        e
        for e in entries("block", scope="new:4.1.1")
        if e["id"] == "5.6" or (e["id"] == "5.r" and e["draft_item"] == "new:5.6.0")
    ]
    save_entries(store, [e for e in entries("block", scope="new:4.1.1") if e not in own], SEED_IDS, who)
    store.first_reason = next(
        e for e in own if e["id"] == "5.r"
    )  # saved with the 5.6 answer: its handle exists only then
    placed = occupied(store)
    yield store, who, placed
    store.close()


def first_step(store, answer, who):
    save(store, body("5.6", answer, item="0", scope=HULL), who)
    save_entries(store, [store.first_reason], SEED_IDS, who)


def children(store):
    """`{child id: link properties}` of every live SUPPORTS link into the goal."""
    rows = store.query(
        "MATCH (c:Node)-[r:SUPPORTS]->(:Node {id: $p}) WHERE r.ended_at IS NULL RETURN c.id AS id, properties(r) AS p",
        {"p": HULL},
    )
    return {r["id"]: r["p"] for r in rows}


def positioned(store):
    return {cid: p["position"] for cid, p in children(store).items() if p.get("position") is not None}


# ---------------------------------------------------------------- the shape check and the draft
@pytest.mark.parametrize(
    "answer",
    [
        {"title": FIRST, "waiting": True},
        {"title": FIRST, "position": 3, "swap": True},
        {"item": "new:5.1.1", "waiting": True},
        {"item": "new:5.1.1", "position": 3, "swap": True},
    ],
    ids=["waiting", "swap", "waiting by item", "swap by item"],
)
def test_the_two_new_answers_of_5_6_are_saved_beside_the_old_one(block, answer):
    store, who, _ = block
    first_step(store, answer, who)
    first_step(store, {"title": FIRST, "position": 3}, who)  # today's answer is still accepted (the twin)


@pytest.mark.parametrize(
    "answer",
    [
        {"title": FIRST, "waiting": True, "position": 3},  # a waiting Step holds no position
        {"title": FIRST, "swap": True},  # a swap names the position it takes
        {"title": FIRST, "position": 3, "swap": "yes"},
        {"title": FIRST, "waiting": "yes"},
        {"title": FIRST, "waiting": True, "swap": True},
        {"title": FIRST, "position": 9, "swap": True},  # no ninth place to swap into
        {"title": FIRST},
    ],
    ids=[
        "waiting and a position",
        "swap with no position",
        "swap as text",
        "waiting as text",
        "waiting and swap",
        "swap into place nine",
        "neither",
    ],
)
def test_a_mixed_or_incomplete_5_6_answer_is_refused_and_writes_nothing(block, answer):
    store, who, _ = block
    before = written_state(store)
    refuse(lambda: first_step(store, answer, who), WRONG)
    assert written_state(store) == before
    first_step(store, {"title": FIRST, "waiting": True}, who)


# ---------------------------------------------------------------- Keep: the Step that waits
def test_keep_writes_the_waiting_step_as_a_link_with_waiting_true_and_no_position_keeping_its_reason(block):
    store, who, placed = block
    first_step(store, {"title": FIRST, "waiting": True}, who)
    inner(keep(store, "block", scope=HULL))
    found = store.query("MATCH (s:Step {title: $t}) RETURN s.id AS id", {"t": FIRST})
    assert len(found) == 1, "the waiting Step was not made"
    link = children(store)[found[0]["id"]]
    assert link["waiting"] is True and link.get("position") is None, link
    assert link["reason"] == FIRST_REASON and link["reason_source"] == "person", link
    assert found[0]["id"] in mod("ops.node_read").read_node(store, HULL)["waiting"], (
        "it is not listed under what waits for a position"
    )
    assert sorted(positioned(store).values()) == list(range(1, 9)) and set(positioned(store)) == set(placed.values()), (
        "a ninth was given a position"
    )


def test_the_eight_position_rule_never_lets_a_ninth_be_positioned_whatever_else_is_kept(block):
    store, who, placed = block
    first_step(store, {"title": FIRST, "waiting": True}, who)
    inner(keep(store, "block", scope=HULL))
    assert len(positioned(store)) == 8
    waiting = [cid for cid, p in children(store).items() if p.get("waiting") is True]
    assert waiting and all(children(store)[cid].get("position") is None for cid in waiting)
    assert set(positioned(store)) == set(placed.values()), (
        "the Milestone and the other Steps wait: nothing took a place"
    )


# ---------------------------------------------------------------- Keep: the swap
def test_a_swap_puts_the_new_step_at_the_position_and_the_one_it_replaces_waits_with_its_link_and_reason(block):
    store, who, placed = block
    victim = placed[3]
    before = children(store)[victim]
    first_step(store, {"title": FIRST, "position": 3, "swap": True}, who)
    inner(keep(store, "block", scope=HULL))
    new = store.query("MATCH (s:Step {title: $t}) RETURN s.id AS id", {"t": FIRST})
    assert len(new) == 1
    after = children(store)
    assert after[new[0]["id"]]["position"] == 3 and after[new[0]["id"]].get("waiting") in (None, False), after[
        new[0]["id"]
    ]
    replaced = after[victim]
    assert replaced["waiting"] is True and replaced.get("position") is None, replaced
    assert (replaced["id"], replaced["reason"], replaced["reason_source"]) == (
        before["id"],
        before["reason"],
        before["reason_source"],
    ), "the link or its reason changed"
    assert victim in mod("ops.node_read").read_node(store, HULL)["waiting"]
    assert store.query("MATCH (n:Node {id: $id}) RETURN n.archived_at AS a", {"id": victim})[0]["a"] is None, (
        "the replaced Step was archived"
    )
    assert sorted(positioned(store).values()) == list(range(1, 9)) and len(positioned(store)) == 8, (
        "a ninth took a place"
    )
    assert set(positioned(store)) == (set(placed.values()) - {victim}) | {new[0]["id"]}


def test_the_same_position_without_swap_is_refused_and_nothing_is_written(block):
    store, who, placed = block
    first_step(store, {"title": FIRST, "position": 3}, who)
    before = written_state(store)
    refuse(lambda: keep(store, "block", scope=HULL), TAKEN)
    assert written_state(store) == before
    assert children(store)[placed[3]]["position"] == 3 and children(store)[placed[3]].get("waiting") in (None, False)
