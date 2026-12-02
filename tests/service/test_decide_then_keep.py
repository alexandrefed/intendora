"""Step 12c1, the two paths the first tests leave: a confirmed proposal reaches the grid through Keep, and a confirm in a part that is already kept is refused (Story 7.3 and 7.4; architecture 8.2 rows `decide_proposal` and `keep_session`, 8.3 Keep, AD-20). Written by the tester; the builder never edits tests/.

What the spec says, and what these tests read from it (each reading is "derived"):
    7.3  a proposal confirmed during a part that is not yet kept "becomes drafts of that part and reaches the grid only at `Keep these answers`"; the reason typed carries `reason_source: person`, the suggested words
         `suggested:<proposer's actor>` (AD-20).
    8.2  `decide_proposal` returns "the created node or link (during a setup session: new drafts of that session instead)"; a waiting proposal that named a confirmed one as `proposal:<id>` now names its `result_id`.
    8.3  Keep writes the part's drafts as nodes and links, each with its reason and its `reason_source`, and removes the drafts it consumed.
So, once the person keeps the part (the real `keep_session`, as the page calls it, after the person's own answers for it are saved):
    * the confirmed Step proposal is ONE real Step node with its own title, and the confirmed link proposal is a SUPPORTS link from that Step to the goal the part is about, carrying the reason the person
      confirmed it with and the matching `reason_source` (`person` for typed words, `suggested:<proposed_by>` for the suggestion taken); its position is free under that goal, placed by the part as it places its own nodes;
    * the Step proposal's `result_id` then names that node (before Keep it names a draft, `draft:<key>`; after, the node that was made);
    * the draft the confirm wrote is consumed: none is left open under its key;
    * a part kept with no proposal confirmed makes no such node (the twin that proves the setup keeps by itself).
Where the first tester's design may make this red (the point of this file): the confirmed draft is keyed `<scope>|<question>|<proposal id>`, an item no Keep mapping reads, whereas Keep maps items such as `new:5.1.n`.
Decided where the plan is silent: the link is proposed with no position, so the part chooses.
"""

import pytest
from support_decide_proposal import decide, drafts, events_of_kind, node_count, proposal
from support_keep_session import inner, keep
from support_keepv2 import HULL, SEED_IDS, entries, save_entries, seeded, with_kept_keys
from support_note_shown import refused_somehow
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, counts, good

from conftest import mod

TITLE = "Book the survey"
STEP_TYPED = "I want the survey done before the season, in my words."
LINK_TYPED = "The survey is what lets the hull work start, my own words."
LINK_SUGGESTED = "The survey is what lets this goal move."


@pytest.fixture
def hull(tmp_path):
    """The hull's block part, answered by the person, not yet kept; the AI that will propose into it."""
    store, who = seeded(tmp_path / "s", "start")
    save_entries(store, entries("block", scope="new:4.1.1"), SEED_IDS, who)
    yield store, who
    store.close()


@pytest.fixture
def mon(client, hull):
    return client(hull[0], allowed_origins=[ORIGIN], clock=CLOCK_MON)


def propose_step_and_link(store, who, title=TITLE):
    """The AI proposes into the block part of the hull: a Step, and the link that puts it under the hull (no position: the part chooses)."""
    body = {
        "session": "block",
        "question": "5.2",
        "scope": HULL,
        "nodes": [
            {"handle": "a", "type": "Step", "title": title, "suggested_reason": "The sale cannot go ahead without it."}
        ],
        "links": [{"type": "SUPPORTS", "from": "a", "to": HULL, "suggested_reason": LINK_SUGGESTED}],
    }
    made = mod("ops.proposals").propose(store, body, now=NOW_MON, **who.kw)["result"]["proposals"]
    return next(p["id"] for p in made if p["kind"] == "node"), next(p["id"] for p in made if p["kind"] == "link")


def titled(store, title):
    return store.query(
        "MATCH (n:Node {title: $t}) RETURN n.id AS id, labels(n) AS labels, properties(n) AS p", {"t": title}
    )


def links_into(store, child, parent):
    return store.query(
        "MATCH (a:Node {id: $a})-[r:SUPPORTS]->(b:Node {id: $b}) RETURN properties(r) AS p", {"a": child, "b": parent}
    )


# ---------------------------------------------------------------- (1) confirm, then Keep
def test_a_part_kept_with_no_proposal_confirmed_makes_no_such_step(hull):  # the twin: the setup keeps by itself
    store, _who = hull
    out = inner(keep(store, "block", scope=HULL))
    assert out["kept"] is True, out
    assert titled(store, TITLE) == []


@pytest.mark.parametrize("link_words", ["typed", "suggested"])
def test_a_confirmed_step_and_link_become_one_real_step_and_one_link_with_their_reason_when_the_part_is_kept(
    mon, hull, link_words
):
    store, who = hull
    step_id, link_id = propose_step_and_link(store, who)
    suggested = link_words == "suggested"
    nodes_before = node_count(store)
    # one confirm with typed words, one with the suggestion, in each order the screen allows
    good(decide(mon, step_id, "confirm", **({"reason": STEP_TYPED} if suggested else {"use_suggested_reason": True})))
    good(decide(mon, link_id, "confirm", **({"use_suggested_reason": True} if suggested else {"reason": LINK_TYPED})))
    assert node_count(store) == nodes_before and titled(store, TITLE) == [], "nothing reaches the grid before Keep"
    confirmed_draft = proposal(store, step_id)["result_id"]
    assert confirmed_draft.startswith("draft:")

    out = inner(keep(store, "block", scope=HULL))
    assert out["kept"] is True, out
    made = titled(store, TITLE)
    assert len(made) == 1 and "Step" in made[0]["labels"], f"the confirmed Step was not made once: {made}"
    node = made[0]["id"]
    assert TITLE in str(out["written"]), "the Keep's result does not list the node it wrote"
    up = links_into(store, node, HULL)
    assert len(up) == 1, f"the Step has no SUPPORTS link to the hull: {up}"
    want_reason = LINK_SUGGESTED if suggested else LINK_TYPED
    want_source = f"suggested:{who.kw['actor']}" if suggested else "person"
    assert (up[0]["p"]["reason"], up[0]["p"]["reason_source"]) == (want_reason, want_source), up[0]["p"]
    assert up[0]["p"].get("position") in range(1, 9), "the part places it under the goal as it places its own"
    assert proposal(store, step_id)["result_id"] == node, (
        "the proposal's result_id does not lead to the node that was made"
    )
    assert not [d for d in drafts(store) if d["p"]["key"].endswith(f"|{step_id}") and d["p"].get("status") == "open"], (
        "the draft the confirm wrote was not consumed by Keep"
    )


def test_the_person_can_still_keep_when_a_proposal_waits_and_it_stays_waiting(mon, hull):  # noqa: ARG001
    store, who = hull
    step_id, _link_id = propose_step_and_link(store, who)
    out = inner(keep(store, "block", scope=HULL))
    assert out["kept"] is True and titled(store, TITLE) == [], "a waiting proposal reached the grid"
    assert proposal(store, step_id)["status"] == "waiting"


# ---------------------------------------------------------------- (2) the part is already kept
def test_a_confirm_in_a_part_that_is_already_kept_makes_the_node_and_a_link_before_its_node_is_refused_and_the_same_in_an_open_part_works(
    mon, hull
):
    """Story 9.4 replaces the old refusal (`this_proposal_is_decided_in_the_proposals_queue`): in a kept part the confirm makes the node; a link whose end is still a proposal is refused, writing nothing."""
    store, who = hull
    step_id, link_id = propose_step_and_link(store, who)
    good(
        decide(mon, step_id, "confirm", reason=STEP_TYPED)
    )  # the twin first: the part is open, so the confirm is a draft, exactly as before
    assert proposal(store, step_id)["status"] == "confirmed" and proposal(store, step_id)["result_id"].startswith(
        "draft:"
    )
    with_kept_keys(store, f"block:{HULL}")
    other_step, other_link = propose_step_and_link(store, who, title="Order the varnish")
    before, drafts_before, confirmed_before = (
        counts(store),
        drafts(store),
        len(events_of_kind(store, "proposal_confirmed")),
    )
    for words in ({"reason": LINK_TYPED}, {"use_suggested_reason": True}):
        err = refused_somehow(decide(mon, other_link, "confirm", **words), statuses=(409,))
        assert err["rule"] == "confirm_the_node_first", err
    assert counts(store) == before and drafts(store) == drafts_before, "a refused confirm wrote something"
    assert proposal(store, other_link)["status"] == "waiting" and "result_id" not in proposal(store, other_link)
    assert len(events_of_kind(store, "proposal_confirmed")) == confirmed_before, "a refused confirm left an event"
    nodes_before = node_count(store)
    good(
        decide(mon, other_step, "confirm", reason=STEP_TYPED)
    )  # the node first: in a kept part it is made, not drafted
    made = titled(store, "Order the varnish")
    assert len(made) == 1 and "Step" in made[0]["labels"] and node_count(store) == nodes_before + 1, made
    assert (
        proposal(store, other_step)["status"] == "confirmed"
        and proposal(store, other_step)["result_id"] == made[0]["id"]
    )
    assert drafts(store) == drafts_before, "a confirm in a kept part wrote a draft"


def test_a_reject_in_a_part_that_is_already_kept_still_works_and_marks_what_builds_on_it(mon, hull):
    store, who = hull
    step_id, link_id = propose_step_and_link(store, who)
    with_kept_keys(store, f"block:{HULL}")
    good(
        decide(mon, step_id, "reject")
    )  # the state is reached with a reject: a reject works in a kept part as in an open one
    assert proposal(store, step_id)["status"] == "rejected"
    assert proposal(store, link_id)["status"] == "depends_on_rejected"
    assert len(events_of_kind(store, "proposal_rejected")) == 1
    assert drafts(store) == [] or all(
        d["p"]["key"].count("|") < 2 or not d["p"]["key"].endswith(f"|{step_id}") for d in drafts(store)
    )
