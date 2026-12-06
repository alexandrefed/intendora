"""Step 10d, the server half: outside a setup session a confirmed proposal creates the node and the link; the other decisions the queue needs (Story 9.4; architecture 8.2 row `decide_proposal`
"`confirm` with the person's reason and any missing required fields, `edit`, or `reject`" -> "the created node or link (during a setup session: new drafts of that session instead)"; Story 7.3's `Use these words`).
Written by the tester; the builder never edits tests/.

Today `decide_proposal` knows only `confirm` and `reject`, takes no missing field and no parent, and for a part that is already kept (outside a session) refuses with
`this_proposal_is_decided_in_the_proposals_queue`: so the queue has NO server write yet. These tests ask for it; the server half of 10d is the orchestrator's.

Names (derived; the spec names the decisions, not the fields):
    POST /api/ops/decide_proposal {proposal_id, decision: "confirm" | "edit" | "reject", reason?, use_suggested_reason?, fields?, parent_id?, idempotency_key}   the person in the app only
      * `confirm` of a node proposal whose part is KEPT creates the node (type and title and the other block fields of the proposal, `fields` filling what the proposal could not carry), stores its id as the
        proposal's `result_id` (no `draft:` prefix), status `confirmed`, one `proposal_confirmed` event; no draft is written;
      * `confirm` of a link proposal creates the SUPPORTS link between the nodes the payload names (a node proposal confirmed before has been replaced by its `result_id`), with the person's reason
        (`reason_source: person`) or the suggested one (`suggested:<proposer>` when `use_suggested_reason`), at the proposal's position;
      * a node that lacks a required field the block cannot carry (a Milestone with no date) is refused, message `This stays a draft until it has a date.`, the proposal stays waiting and nothing is written; the same
        confirm with `fields: {target_date}` creates it;
      * a Session 3 candidate (`waits_for: session_4`, no link) is confirmed with `parent_id` (a related Goal) and creates the node AND its SUPPORTS link to that parent with the reason; without a parent it is refused;
      * `edit` with `fields` changes what the waiting proposal will create (here its `title`), keeps it waiting and writes no node; an unknown field is refused.
The proposals are made by the real `ops.proposals.propose` (support_decide_proposal's batch: a Step and a Habit under g-b and the link of the Step at position 4); the part is kept with `setup_kept`.
"""

import json

import pytest
from support_decide_proposal import REASON, decide, drafts, node_count, proposal, propose_batch
from support_note_shown import refused_somehow
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, counts, good
from support_store import loaded_store, set_setting

from conftest import mod

PARENT = "g-b"


@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "s")
    set_setting(s, "setup_kept", [f"block:{PARENT}"])  # the part of these proposals is kept: no session is open
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


@pytest.fixture
def batch(store):
    return propose_batch(store)


def node_by_title(store, title):
    return [r["id"] for r in store.query("MATCH (n:Node {title: $t}) RETURN n.id AS id", {"t": title})]


def live_link(store, child, parent):
    rows = store.query(
        "MATCH (:Node {id:$c})-[r:SUPPORTS]->(:Node {id:$p}) WHERE r.ended_at IS NULL RETURN properties(r) AS p",
        {"c": child, "p": parent},
    )
    return [r["p"] for r in rows]


# ---------------------------------------------------------------- refusals first, each beside its twin
def test_an_empty_reason_is_refused_outside_a_session_and_a_reason_confirms(mon, store, batch):
    """guard (green today for the refusal): the words are needed whatever the part."""
    _, ids = batch
    before = counts(store)
    refused_somehow(decide(mon, ids["step"], "confirm", reason="  "), statuses=(422,))
    assert counts(store) == before and node_by_title(store, "Book the survey") == []
    good(decide(mon, ids["step"], "confirm", reason=REASON))


def test_an_agent_cannot_decide_in_the_queue_either(mon, store, batch):
    from support_readiness_and_acknowledge import AGENT

    _, ids = batch
    before = counts(store)
    refused_somehow(decide(mon, ids["step"], "confirm", origin=None, headers=AGENT, reason=REASON), statuses=(409,))
    assert counts(store) == before and node_by_title(store, "Book the survey") == []
    good(decide(mon, ids["step"], "confirm", reason=REASON))


# ---------------------------------------------------------------- confirm creates the node, then the link
def test_confirming_the_node_proposal_creates_the_node_and_no_draft(mon, store, batch):
    _, ids = batch
    nodes_before = node_count(store)
    out = good(decide(mon, ids["step"], "confirm", reason=REASON))
    (made,) = node_by_title(store, "Book the survey")
    assert node_count(store) == nodes_before + 1 and drafts(store) == []
    step = proposal(store, ids["step"])
    assert step["status"] == "confirmed" and step["result_id"] == made, step
    assert [e["kind"] for e in out["events"]][0] == "proposal_confirmed"
    typ = store.query("MATCH (n:Node {id:$id}) RETURN labels(n) AS l, n.created_by AS by", {"id": made})[0]
    assert "Step" in typ["l"] and typ["by"] == "person"


# ---------------------------------------------------------------- a field the block could not carry
def milestone_proposal(store, who):
    body = {
        "parent_id": PARENT, "position": 6, "type": "Milestone", "title": "Survey done",
        "fields": {"test_of_done": "The surveyor's report is in my hands."}, "reason": "It marks the end of the hull checks.",
    }  # fmt: skip
    out = mod("ops.proposals").propose(store, body, now=NOW_MON, **who.kw)
    return out["result"]["proposals"][0]["id"]


def test_a_milestone_with_no_date_stays_a_draft_until_it_is_given_one(mon, store, batch):
    who, _ = batch
    pid = milestone_proposal(store, who)
    before = counts(store)
    r = decide(mon, pid, "confirm", reason=REASON)
    assert r.status_code in (409, 422), r.text
    err = r.json()["error"]
    assert err["rule"] != "no_such_operation" and "This stays a draft until it has a date." in err["message"], err
    assert (
        counts(store) == before
        and proposal(store, pid)["status"] == "waiting"
        and node_by_title(store, "Survey done") == []
    )
    good(decide(mon, pid, "confirm", reason=REASON, fields={"target_date": "2027-03-31"}))
    (made,) = node_by_title(store, "Survey done")
    assert (
        str(store.query("MATCH (n:Node {id:$id}) RETURN n.target_date AS d", {"id": made})[0]["d"])[:10] == "2027-03-31"
    )


# ---------------------------------------------------------------- a candidate that waits for the related Goals


# ---------------------------------------------------------------- edit
def test_edit_changes_what_the_waiting_proposal_will_create_and_creates_nothing(mon, store, batch):
    _, ids = batch
    nodes_before = node_count(store)
    good(decide(mon, ids["step"], "edit", fields={"title": "Book the survey this week"}))
    assert proposal(store, ids["step"])["status"] == "waiting"
    assert json.loads(proposal(store, ids["step"])["payload_json"])["title"] == "Book the survey this week"
    assert node_count(store) == nodes_before and drafts(store) == []
    good(decide(mon, ids["step"], "confirm", reason=REASON))
    assert node_by_title(store, "Book the survey this week") and not node_by_title(store, "Book the survey")


def test_edit_refuses_a_field_the_proposal_does_not_carry_and_changes_nothing(mon, store, batch):
    _, ids = batch
    before = (counts(store), proposal(store, ids["step"])["payload_json"])
    refused_somehow(decide(mon, ids["step"], "edit", fields={"colour": "red"}), statuses=(422,))
    refused_somehow(decide(mon, ids["step"], "edit"), statuses=(422,))
    assert (counts(store), proposal(store, ids["step"])["payload_json"]) == before
    good(decide(mon, ids["step"], "edit", fields={"title": "Book the survey sooner"}))


# ---------------------------------------------------------------- one undo per decision
def live_nodes_titled(store, title):
    return [
        r["id"]
        for r in store.query("MATCH (n:Node {title: $t}) WHERE n.archived_at IS NULL RETURN n.id AS id", {"t": title})
    ]


def undo_of(body):
    assert body["undo"] and body["undo"]["operation"] == "reverse_event", body["undo"]
    return body["undo"]["event_id"]


def reverse(c, event_id):
    from support_readiness_and_acknowledge import reverse_by_person

    return reverse_by_person(c, event_id)


def test_undoing_a_confirmed_node_takes_the_node_away_and_the_proposal_waits_again(mon, store, batch):
    _, ids = batch
    out = good(decide(mon, ids["step"], "confirm", reason=REASON))
    assert live_nodes_titled(store, "Book the survey")
    good(reverse(mon, undo_of(out)))
    assert live_nodes_titled(store, "Book the survey") == [], "the node stayed on the grid"
    waiting = proposal(store, ids["step"])
    assert waiting["status"] == "waiting" and not waiting.get("result_id"), waiting
    refused_somehow(reverse(mon, undo_of(out)))  # an undo is done once
    good(decide(mon, ids["step"], "confirm", reason=REASON))  # and the person can decide again


def test_undoing_a_rejection_brings_the_proposal_back(mon, store, batch):
    _, ids = batch
    out = good(decide(mon, ids["step"], "reject"))
    assert proposal(store, ids["step"])["status"] == "rejected"
    good(reverse(mon, undo_of(out)))
    assert proposal(store, ids["step"])["status"] == "waiting"


def test_undoing_an_edit_puts_the_title_back(mon, store, batch):
    _, ids = batch
    out = good(decide(mon, ids["step"], "edit", fields={"title": "Book the survey this week"}))
    good(reverse(mon, undo_of(out)))
    assert json.loads(proposal(store, ids["step"])["payload_json"])["title"] == "Book the survey"


# ---------------------------------------------------------------- the person only, for every decision
@pytest.mark.parametrize(
    "decision, more", [("confirm", {"reason": REASON}), ("reject", {}), ("edit", {"fields": {"title": "Sneaky"}})]
)
def test_an_agent_and_an_ai_token_cannot_confirm_reject_or_edit(mon, store, batch, decision, more):
    from support_readiness_and_acknowledge import AGENT

    _, ids = batch
    token = mod("ops.connections").connect_ai(store, {"name": "Other"}, actor="person", via="web", now=NOW_MON)[
        "result"
    ]["token"]
    before = counts(store)
    refused_somehow(decide(mon, ids["step"], decision, origin=None, headers=AGENT, **more), statuses=(409,))
    r = decide(mon, ids["step"], decision, headers={"Authorization": f"Bearer {token}"}, **more)
    assert r.status_code == 403, r.text
    assert counts(store) == before and proposal(store, ids["step"])["status"] == "waiting"
    assert json.loads(proposal(store, ids["step"])["payload_json"])["title"] == "Book the survey"
