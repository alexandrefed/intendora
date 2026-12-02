"""Slice fix-rehearsal-1, finding 1 (the blocker): handles after a Keep. Written by the tester; the builder never edits tests/.

The rehearsal in the owner's ChatGPT: after the part `ring` was kept, the position for `start` still named a related goal by its draft handle (`new:4.1.1`),
and `save_draft` refused that handle for 4.4 (`an_item_names_a_thing_of_this_question`). The replay never met it because it swapped kept ids for handles itself.
These tests never do: they save the fixture's answers with the HANDLES as the AI sees them in its context, keep through the real operations, and read
what the position says.

Contract pinned (derived from the findings, the owner's orchestrator brief):
  (a) the ring's Keep records on each related Goal it creates the handle it was named by, as `setup_handle` (the Habit build does the same);
  (b) once a handle's thing is kept, the position names it by the kept node's id (`item` and `reminder.item`), never the handle;
  (c) `save_draft` still accepts a kept handle and stores the draft under the node's id, so the same draft is found either way; an unknown handle or id is refused;
  (d) a later part's Keep resolves a value that names a kept handle to the node's id (4.7 saved before the fix may hold `new:4.1.1`).
Every refusal has its must-allow twin beside it.
"""

import pytest
from support_keep_session import ai_store, inner, keep
from support_keepv2 import SEED_IDS, TITLES, entries, goal, goal_by, live_goals, save, save_entries
from support_setup_drafts_and_tools import all_drafts, body, read, refuse
from support_setup_drafts_and_tools import save as raw_save

HANDLES = list(TITLES)  # new:4.1.1 .. new:4.1.5 and new:4.2.1
AS_HANDLES = {
    h: h for h in SEED_IDS
}  # the fixture's `<id:HANDLE>` placeholders left as the handle itself: what an AI that kept the old handle sends
REFUSAL = "an_item_names_a_thing_of_this_question"


def build_kept_ring(path):
    """The centre and the ring kept for real from an empty store; the ring's drafts saved with handles only. Returns `(store, who, ids)`, `ids` read from the store by title."""
    store, who = ai_store(path)
    save_entries(store, entries("centre"), {}, who)
    save(store, body("1.4b", "Yes"))
    assert inner(keep(store, "centre"))["kept"] is True
    save_entries(store, entries("ring"), {}, who)
    assert inner(keep(store, "ring"))["kept"] is True
    ids = {h: goal_by(store, t)["id"] for h, t in TITLES.items()}
    return store, who, ids


@pytest.fixture
def kept_ring(tmp_path):
    store, who, ids = build_kept_ring(tmp_path / "s")
    yield store, who, ids
    store.close()


def fours(store):
    """The items 4.4 holds drafts for."""
    return sorted(d["item"] for d in all_drafts(store).values() if d["question"] == "4.4")


# ---------------------------------------------------------------- (a) the ring records the handle
def test_the_ring_records_each_related_goals_handle_and_the_centre_has_none(kept_ring):
    store, _, ids = kept_ring
    assert len(set(ids.values())) == 6 and all(v.startswith("g-") for v in ids.values())
    for handle, gid in ids.items():
        assert goal(store, gid).get("setup_handle") == handle, handle
    rows = store.query("MATCH (g:Goal) WHERE g.setup_handle IS NOT NULL RETURN count(g) AS n")
    assert rows[0]["n"] == 6  # the centre carries no handle: nothing else was kept with one


def test_a_goal_kept_by_the_ring_with_no_handle_in_the_drafts_is_not_given_one(tmp_path):
    """Twin: only what the ring was named by gets a handle. The centre (made by `centre`, no handle) has none."""
    store, who = ai_store(tmp_path / "s")
    try:
        save_entries(store, entries("centre"), {}, who)
        save(store, body("1.4b", "Yes"))
        inner(keep(store, "centre"))
        rows = store.query("MATCH (g:Goal) RETURN g.setup_handle AS h")
        assert len(rows) == 1 and rows[0]["h"] is None
    finally:
        store.close()


# ---------------------------------------------------------------- (b) the position names a kept thing by its id
def test_the_position_for_start_names_the_goal_by_its_kept_id_in_item_and_reminder(kept_ring):
    """The fault as it happened: 4.7's draft holds the handle the AI had in its context; the position must still give the node's id."""
    store, who, ids = kept_ring
    save_entries(store, [e for e in entries("start") if e["id"] == "4.7"], AS_HANDLES, who)
    position = read(store, session="start", who=who)["position"]
    assert position["question_id"] == "4.4"
    assert position["item"] == ids["new:4.1.1"]
    assert position["reminder"]["item"] == ids["new:4.1.1"]
    assert not str(position["item"]).startswith("new:") and not str(position["reminder"]["item"]).startswith("new:")


def test_a_handle_not_yet_kept_is_still_named_by_the_handle(tmp_path):
    """Twin of the one above: before the ring is kept the handle is the only name, so the position for 4.3 (asked per related goal) still gives `new:4.1.1`."""
    store, who = ai_store(tmp_path / "s")
    try:
        save_entries(store, entries("centre"), {}, who)
        save(store, body("1.4b", "Yes"))
        inner(keep(store, "centre"))
        ring = [e for e in entries("ring") if e["id"] != "4.3"]
        save_entries(store, ring, {}, who)
        position = read(store, session="ring", who=who)["position"]
        assert position["question_id"] == "4.3" and position["item"] == "new:4.1.1"
    finally:
        store.close()


# ---------------------------------------------------------------- (c) save_draft accepts the id and the kept handle, stores under the id
def four_four_after(store, who, ids, naming):
    """The same three saves of 4.4 for the hull, the AI naming the goal `naming(handle)` each time: no `base_rev`, then `base_rev` 1, then no `base_rev` again.
    Returns what the draft holds afterwards, in the shape the rule decides (value, rev, conflicting alternatives)."""
    name = naming(ids["new:4.1.1"])
    outs = [
        raw_save(store, body("4.4", "Done when the surveyor signs.", item=name, scope="centre"), who),
        raw_save(
            store,
            body("4.4", "Done when the surveyor signs and I have the paper.", item=name, scope="centre", base_rev=1),
            who,
        ),
        raw_save(store, body("4.4", "A third wording, sent with no base revision.", item=name, scope="centre"), who),
    ]
    (held,) = [d for d in all_drafts(store).values() if d["question"] == "4.4"]
    return (
        [(o["result"]["rev"], o["result"]["conflict"]) for o in outs],
        (held["item"], held["value"], held["rev"], len(held.get("alts") or [])),
    )


def test_a_kept_handle_behaves_exactly_like_the_id_it_resolves_to_for_every_save(kept_ring, tmp_path):
    """The handle and the id give the same answers and the same draft, whatever the ordinary rule does with a save with or without `base_rev`
    (here: a second save at the right base_rev replaces; one with no base_rev over an existing draft is kept beside it as a conflict)."""
    store, who, ids = kept_ring
    by_handle = four_four_after(store, who, ids, lambda gid: "new:4.1.1")  # noqa: ARG005
    other, who2, ids2 = build_kept_ring(tmp_path / "t")
    try:
        by_id = four_four_after(other, who2, ids2, lambda gid: gid)
    finally:
        other.close()
    assert by_handle[0] == by_id[0]
    assert by_handle[1][1:] == by_id[1][1:]  # value, rev, number of alternatives
    assert by_handle[1][0] == ids["new:4.1.1"] and by_id[1][0] == ids2["new:4.1.1"]  # one draft each, under the id
    assert fours(store) == [ids["new:4.1.1"]]


def test_the_position_item_then_the_old_handle_is_one_draft_found_either_way(kept_ring):
    store, who, ids = kept_ring
    hull = ids["new:4.1.1"]
    save_entries(store, [e for e in entries("start") if e["id"] == "4.7"], AS_HANDLES, who)
    item = read(store, session="start", who=who)["position"]["item"]
    raw_save(store, body("4.4", "Done when the surveyor signs.", item=item, scope="centre"), who)
    assert fours(store) == [hull]
    raw_save(
        store,
        body("4.4", "Done when the surveyor signs and I have the paper.", item="new:4.1.1", scope="centre", base_rev=1),
        who,
    )
    assert fours(store) == [hull]  # one draft, under the id, never one under the handle
    assert "and I have the paper" in next(d["value"] for d in all_drafts(store).values() if d["question"] == "4.4")


def test_4_4_saved_by_a_kept_handle_of_another_goal_is_stored_under_that_goals_id(kept_ring):
    store, who, ids = kept_ring
    save(
        store, body("4.4", "Done when I sail her back in alone after a capsize.", item="new:4.1.4", scope="centre"), who
    )
    assert fours(store) == [ids["new:4.1.4"]]


@pytest.mark.parametrize("unknown", ["new:4.1.9", "new:4.9.1", "g-not-there", "new:4.1.0"])
def test_an_unknown_handle_or_id_is_still_refused_for_4_4_and_the_kept_one_is_accepted(kept_ring, unknown):
    store, who, ids = kept_ring
    before = all_drafts(store)
    refuse(lambda: save(store, body("4.4", "Done when.", item=unknown, scope="centre"), who), REFUSAL)
    assert all_drafts(store) == before
    assert save(store, body("4.4", "Done when.", item="new:4.1.1", scope="centre"), who) is not None  # the twin
    assert fours(store) == [ids["new:4.1.1"]]


def test_a_kept_handle_of_the_other_numbering_is_also_accepted_for_the_goal_added_in_4_2(kept_ring):
    """`new:4.2.1` (the goal 4.2 added) is a handle too."""
    store, who, ids = kept_ring
    save(store, body("4.4", "Done when I have named five people.", item="new:4.2.1", scope="centre"), who)
    assert fours(store) == [ids["new:4.2.1"]]


# ---------------------------------------------------------------- the whole walk: centre, ring, start, then block's scope (d)
def test_the_walk_with_handles_only_keeps_start_and_opens_block_on_the_chosen_goal(kept_ring):
    """No id is ever swapped in by the test: 4.7 and 4.4 are saved with handles (what an AI that kept the old handle sends), start is kept, the next part is block for the hull."""
    store, who, ids = kept_ring
    hull = ids["new:4.1.1"]
    save_entries(store, entries("start"), AS_HANDLES, who)  # 4.7 value item new:4.1.1; 4.4 item new:4.1.1
    assert fours(store) == [hull]
    out = inner(keep(store, "start"))
    assert out["kept"] is True
    assert live_goals(store) == [hull]
    assert goal(store, hull)["test_of_done"].startswith("Done when the club's surveyor")
    assert (
        store.query(
            "MATCH (:Node {id:$h})-[r:SUPPORTS]->(:Node) WHERE r.leverage IS NOT NULL RETURN count(r) AS n", {"h": hull}
        )[0]["n"]
        == 1
    )
    nxt = read(store, who=who)["position"]
    assert nxt["session"] == "block" and nxt["scope"] == hull
    opened = read(store, session="block", scope=hull, who=who)["position"]
    assert opened["scope"] == hull


def test_a_4_7_naming_a_handle_that_was_never_a_goal_is_still_refused_at_keep_and_the_kept_handle_is_accepted(
    kept_ring,
):
    store, who, ids = kept_ring
    save(store, body("4.7", {"item": "new:4.1.9", "because": "Because."}), who)
    before = all_drafts(store)
    refuse(lambda: keep(store, "start"), "a_start_goal_is_a_related_goal")
    assert all_drafts(store) == before and live_goals(store) == []
    save(store, body("4.7", {"item": "new:4.1.1", "because": "Because."}), who)  # the twin: a kept handle
    save(store, body("4.4", "Done when the surveyor signs.", item="new:4.1.1", scope="centre"), who)
    assert inner(keep(store, "start"))["kept"] is True
    assert live_goals(store) == [ids["new:4.1.1"]]
