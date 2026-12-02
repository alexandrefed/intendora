"""Step 12c1, the edges of Keep with confirmed proposals: a link whose other end is not confirmed, and where a confirmed link is placed (Story 7.3 and 7.4; architecture 8.2 `decide_proposal` and `keep_session`, 8.3, 7.7). Written by the tester; the builder never edits tests/.

Reading of the spec (each is "derived"; the spec gives the effects, not the sentences):
    * Keep writes a confirmed link only when both its ends are real: a node of the grid, or a node proposal that is confirmed too (its draft is kept in the same Keep and the link then runs between the nodes made).
      A link whose end is a proposal that is not confirmed at Keep is NOT written; its draft stays open, its proposal stays `confirmed` with its `result_id` still the draft, and the Keep still succeeds for everything else.
      The part itself cannot be kept a second time (`this_session_is_already_kept`), so nothing is "written on a later Keep" for that part: what is left is the draft, which the proposals queue (Story 9.4) decides.
    * The ORDER of the person's confirms must not matter: confirming the link first and its Step second leaves both confirmed, so Keep writes the Step and the link (the case the first tests did not meet).
    * Position (8.2/7.7, 7.4): a confirmed link's payload position is taken when it is free under the parent at Keep (counting the part's own links of the same Keep); when it is taken, the lowest free position of the
      parent is used instead; when the parent has no free position (eight children) Keep never writes a ninth child: it refuses, or holds the proposal's link as a draft, saying "Some of these belong under a new middle Goal." and
      writing nothing of that link. (The other reading, a positionless waiting child, is NOT what the coordinator asked for: it is red here.)
The part is the hull's `block`, as in test_decide_then_keep.py; the part's own places are read from a twin store kept with no proposal (never assumed).
"""

import pytest
from support_decide_proposal import decide, drafts, proposal
from support_keep_session import inner, keep
from support_keepv2 import HULL, SEED_IDS, entries, save_entries, seeded
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, counts, good

from conftest import mod
from intendora.ops import OpError

TITLE = "Book the survey"
WORDS = "Because the surveyor signs first, my words."
FULL = "Some of these belong under a new middle Goal."


def prepared(path):
    """The hull's block part answered by the person, not yet kept; `(store, who)`."""
    store, who = seeded(path, "start")
    save_entries(store, entries("block", scope="new:4.1.1"), SEED_IDS, who)
    return store, who


@pytest.fixture
def hull(tmp_path):
    store, who = prepared(tmp_path / "s")
    yield store, who
    store.close()


@pytest.fixture
def mon(client, hull):
    return client(hull[0], allowed_origins=[ORIGIN], clock=CLOCK_MON)


@pytest.fixture
def own_places(tmp_path):
    """The positions the part's own nodes take under the hull when it is kept alone (read from a twin store, never assumed)."""
    store, _who = prepared(tmp_path / "twin")
    inner(keep(store, "block", scope=HULL))
    places = positions_under(store, HULL)
    store.close()
    assert places, "the twin kept nothing under the hull, so the position tests would prove nothing"
    return places


def positions_under(store, parent):
    rows = store.query("MATCH (:Node)-[r:SUPPORTS]->(:Node {id: $p}) RETURN r.position AS pos", {"p": parent})
    return {r["pos"] for r in rows if r["pos"] is not None}


def children_of(store, parent):
    return store.query(
        "MATCH (a:Node)-[r:SUPPORTS]->(:Node {id: $p}) RETURN a.id AS id, r.position AS pos", {"p": parent}
    )


def propose(store, who, position=None, with_node=True):  # noqa: ARG001
    """A Step and the link that puts it under the hull (at `position` when given); returns `(step proposal id, link proposal id)`."""
    link = {"type": "SUPPORTS", "from": "a", "to": HULL, "suggested_reason": "It lets this goal move."}
    if position is not None:
        link["position"] = position
    body = {
        "session": "block",
        "question": "5.2",
        "scope": HULL,
        "nodes": [
            {"handle": "a", "type": "Step", "title": TITLE, "suggested_reason": "The sale cannot go ahead without it."}
        ],
        "links": [link],
    }
    mod("ops.proposals").propose(store, body, now=NOW_MON, **who.kw)
    rows = [r["p"] for r in store.query("MATCH (p:Proposal) RETURN properties(p) AS p ORDER BY p.created_at, p.id")]
    return next(p["id"] for p in rows if p["kind"] == "node"), next(p["id"] for p in rows if p["kind"] == "link")


def step_nodes(store):
    return store.query("MATCH (n:Node {title: $t}) RETURN n.id AS id", {"t": TITLE})


def the_link_draft(store, link_id):
    return [d["p"] for d in drafts(store) if d["p"].get("proposal_id") == link_id]


# ---------------------------------------------------------------- (1) a link whose other end is not confirmed
def test_a_confirmed_link_whose_step_is_still_waiting_is_not_written_and_stays_a_draft(mon, hull):
    store, who = hull
    step_id, link_id = propose(store, who)
    good(decide(mon, link_id, "confirm", reason=WORDS))  # the Step is never confirmed
    out = inner(keep(store, "block", scope=HULL))
    assert out["kept"] is True, out
    assert step_nodes(store) == [], "a Step nobody confirmed reached the grid"
    assert proposal(store, step_id)["status"] == "waiting"
    left = the_link_draft(store, link_id)
    assert len(left) == 1 and left[0]["status"] == "open", f"the link's draft is not left open: {left}"
    assert str(proposal(store, link_id)["result_id"]).startswith("draft:"), (
        "the link proposal names a link that was never written"
    )
    assert not [c for c in children_of(store, HULL) if c["pos"] is None], "a link with no end was written"


def test_the_part_cannot_be_kept_a_second_time_so_the_held_link_waits_for_the_queue(
    mon, hull
):  # derived from `this_session_is_already_kept`
    store, who = hull
    _step_id, link_id = propose(store, who)
    good(decide(mon, link_id, "confirm", reason=WORDS))
    inner(keep(store, "block", scope=HULL))
    with pytest.raises(OpError) as caught:
        keep(store, "block", scope=HULL)
    assert caught.value.rule == "this_session_is_already_kept"
    assert len(the_link_draft(store, link_id)) == 1


@pytest.mark.parametrize("link_first", [True, False], ids=["link then step", "step then link"])
def test_the_order_of_the_confirms_does_not_matter_both_are_written(mon, hull, link_first):
    store, who = hull
    step_id, link_id = propose(store, who)
    order = [(link_id, {"reason": WORDS}), (step_id, {"use_suggested_reason": True})]
    for pid, more in order if link_first else order[::-1]:
        good(decide(mon, pid, "confirm", **more))
    out = inner(keep(store, "block", scope=HULL))
    assert out["kept"] is True, out
    made = step_nodes(store)
    assert len(made) == 1, f"the Step was not made once: {made}"
    up = [c for c in children_of(store, HULL) if c["id"] == made[0]["id"]]
    assert len(up) == 1 and up[0]["pos"] in range(1, 9), f"the Step is not under the hull with a position: {up}"
    assert the_link_draft(store, link_id) == [], "the link's draft is still waiting although both ends were confirmed"
    assert proposal(store, step_id)["result_id"] == made[0]["id"]


# ---------------------------------------------------------------- (2) positions
def under_hull_at(store, step_id):
    rows = [c for c in children_of(store, HULL) if c["id"] == step_id]
    return rows[0]["pos"] if rows else None


def keep_with_step(mon, store, who, position):
    step_id, link_id = propose(store, who, position=position)
    good(decide(mon, step_id, "confirm", use_suggested_reason=True))
    good(decide(mon, link_id, "confirm", reason=WORDS))
    out = inner(keep(store, "block", scope=HULL))
    assert out["kept"] is True, out
    made = step_nodes(store)
    assert len(made) == 1, f"the Step was not made once: {made}"
    return made[0]["id"]


def test_a_free_payload_position_is_the_one_taken(mon, hull, own_places):
    store, who = hull
    free = [p for p in range(1, 9) if p not in own_places]
    assert free, "the part's own nodes fill the hull: this test needs a free position"
    wanted = free[-1]
    node = keep_with_step(mon, store, who, wanted)
    assert under_hull_at(store, node) == wanted, (
        f"the link asked for {wanted}, free, and got {under_hull_at(store, node)}"
    )
    assert positions_under(store, HULL) >= own_places, "the part's own places moved"


def test_a_payload_position_the_part_took_itself_in_the_same_keep_goes_to_the_lowest_free_one(mon, hull, own_places):
    store, who = hull
    taken = min(own_places)
    lowest = next(p for p in range(1, 9) if p not in own_places)
    node = keep_with_step(mon, store, who, taken)
    assert under_hull_at(store, node) == lowest, (
        f"asked for {taken} (the part's own), expected {lowest}, got {under_hull_at(store, node)}"
    )
    all_positions = [c["pos"] for c in children_of(store, HULL) if c["pos"] is not None]
    assert len(all_positions) == len(set(all_positions)), "two children share a position"


def test_a_link_with_no_payload_position_takes_the_lowest_free_one(mon, hull, own_places):  # the twin
    store, who = hull
    node = keep_with_step(mon, store, who, None)
    assert under_hull_at(store, node) == next(p for p in range(1, 9) if p not in own_places)


def fill_the_hull(store, own_places):
    """Steps under the hull in every position the part's own nodes will not take: the parent will hold eight."""
    for position in [p for p in range(1, 9) if p not in own_places]:
        sid = f"s-fill-{position}"
        store.query(
            "CREATE (n:Node:Step {id: $id, title: $t, important: false, urgent: false, owner: 'person'}) RETURN n.id AS id",
            {"id": sid, "t": f"Filler {position}"},
        )
        store.query(
            "MATCH (a:Node {id: $a}), (b:Node {id: $b}) CREATE (a)-[:SUPPORTS {id: $l, reason: 'a filler', reason_source: 'person', position: $p, rank: $p}]->(b) RETURN a.id AS id",
            {"a": sid, "b": HULL, "l": f"l-fill-{position}", "p": position},
        )


def test_when_the_parent_would_hold_a_ninth_child_the_link_is_refused_or_held_with_the_rule_and_nothing_of_it_is_written(
    mon, hull, own_places
):
    store, who = hull
    fill_the_hull(store, own_places)
    assert len(positions_under(store, HULL)) == 8 - len(
        own_places
    )  # the fillers are there; the part's own come with Keep
    step_id, link_id = propose(store, who, position=min(own_places))
    good(decide(mon, step_id, "confirm", use_suggested_reason=True))
    good(decide(mon, link_id, "confirm", reason=WORDS))
    before = counts(store)
    try:
        out = inner(keep(store, "block", scope=HULL))
    except OpError as refusal:
        assert FULL in refusal.message, f"the refusal does not say what to do: {refusal.message!r}"
        assert counts(store) == before, "a refused Keep wrote something"
        assert step_nodes(store) == [] and len(the_link_draft(store, link_id)) == 1
        return
    # held, not refused: the part kept, the Step and its link are not written, and the person is told why
    assert out["kept"] is True, out
    assert FULL in str(out["held_back"]), f"the link is held without saying why: {out['held_back']}"
    assert len(the_link_draft(store, link_id)) == 1 and the_link_draft(store, link_id)[0]["status"] == "open"
    on_hull = children_of(store, HULL)
    assert len(on_hull) <= 8, f"a ninth child was written: {on_hull}"
    assert all(c["pos"] is not None for c in on_hull), "a child with no position was written under a full parent"
    assert not [c for c in on_hull if c["id"] in {n["id"] for n in step_nodes(store)}], (
        "the held Step's link was written"
    )


def test_the_twin_a_parent_with_a_free_position_takes_the_same_link(mon, hull, own_places):
    store, who = hull
    fill_the_hull(store, {*own_places, *[p for p in range(1, 9) if p not in own_places][-1:]})  # one place stays free
    free = [p for p in range(1, 9) if p not in own_places][-1]
    node = keep_with_step(mon, store, who, free)
    assert under_hull_at(store, node) == free
    assert len(children_of(store, HULL)) == 8
