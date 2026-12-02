"""Step 12c1: during a session I confirm or reject my AI's proposals with my own reason, and a confirmed one becomes drafts of that session (Story 7.3; architecture 8.2 row
`decide_proposal`, 7.5 `:Proposal`, AD-8, AD-20). Written by the tester; the builder never edits tests/.

Spec wording tested:
    8.2 `decide_proposal`: "proposal id, `confirm` with the person's reason and any missing required fields, `edit`, or `reject`" -> "the created node or link (during a setup session:
        new drafts of that session instead), patch; references `proposal:<id>` in waiting proposals resolve to the new `result_id`; dependent proposals of a rejected one become
        `depends_on_rejected`"; refused "reason empty"; surface W (the app), no AI tool.
    Story 7.3: "`Confirm` with an empty reason is refused"; "`Use these words` ... the drafts it becomes carry `reason_source: suggested:<actor>`; and a reason the person types carries
        `person`"; "a proposal confirmed during the session ... becomes drafts of that session ... and reaches the grid only at `Keep these answers`"; "`Reject` ... a `proposal_rejected`
        event is written and every proposal that builds on it is marked `Depends on a rejected proposal`; and a waiting proposal that referred to a confirmed one by `proposal:<id>`
        now refers to its `result_id`".
    Story 4.4: `read_proposals` "returns both with their status and the confirmed one's `result_id`".  7.5: a proposal "appears in no square and no count".
The field names are in support_decide_proposal.py. Each refusal sits beside its allowed twin and checks the event count and `Meta.seq`. "derived" marks the tester's own reading.
"""

import json

import pytest
from support_connector_serve import connect, live_app, run_client
from support_decide_proposal import (
    REASON,
    decide,
    drafts,
    events_of_kind,
    node_count,
    proposal,
    propose_batch,
)
from support_note_shown import refused_somehow
from support_readiness_and_acknowledge import AGENT
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, counts, day_body, good
from support_setup_drafts_and_tools import loaded_store

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


@pytest.fixture
def batch(store):
    return propose_batch(store)


def read_all(store, who, **kw):
    return mod("ops.proposals").read_proposals(
        store,
        status="all",
        now=NOW_MON,
        actor=who.kw["actor"],
        via=who.kw["via"],
        connection=who.kw["connection"],
        **kw,
    )["proposals"]


def squares(day):
    return {
        "cells": day["cells"],
        "nodes": [{k: v for k, v in n.items() if k != "seq"} for n in day["nodes"]],
    }


# ---------------------------------------------------------------- refusals first, each beside its twin
@pytest.mark.parametrize("more", [{}, {"reason": ""}, {"reason": "   "}], ids=["missing", "empty", "blank"])
def test_confirm_with_an_empty_reason_is_refused_beside_confirm_with_a_reason(mon, store, batch, more):
    _, ids = batch
    before = counts(store)
    refused_somehow(decide(mon, ids["step"], "confirm", **more))
    assert counts(store) == before and proposal(store, ids["step"])["status"] == "waiting"
    assert drafts(store) == [] and events_of_kind(store, "proposal_confirmed") == []
    good(decide(mon, ids["step"], "confirm", reason=REASON))
    assert proposal(store, ids["step"])["status"] == "confirmed"


def test_an_unknown_decision_or_proposal_is_refused_beside_the_known_ones(mon, store, batch):
    _, ids = batch
    before = counts(store)
    refused_somehow(decide(mon, ids["step"], "maybe", reason=REASON), statuses=(422,))
    refused_somehow(decide(mon, ids["step"], "", reason=REASON), statuses=(422,))
    r = decide(mon, "p-nosuchid", "reject")
    assert r.status_code == 404 and r.json()["error"]["rule"] != "no_such_operation", r.text
    assert counts(store) == before
    good(decide(mon, ids["step"], "reject"))


def test_a_proposal_already_decided_cannot_be_decided_again(mon, store, batch):
    """derived (8.2 lists only `reason empty` and a missing field, but a decided proposal is no longer waiting)."""
    _, ids = batch
    good(decide(mon, ids["habit"], "confirm", reason=REASON))
    before = counts(store)
    refused_somehow(decide(mon, ids["habit"], "reject"))
    refused_somehow(decide(mon, ids["habit"], "confirm", reason=REASON))
    assert counts(store) == before and proposal(store, ids["habit"])["status"] == "confirmed"
    good(decide(mon, ids["step"], "reject"))  # the twin: another waiting one


def test_an_agent_cannot_decide_a_proposal_but_the_person_can(mon, store, batch):
    """FR-29, 8.2 surface W: the person decides; the AI that proposed cannot confirm its own proposal."""
    _, ids = batch
    before = counts(store)
    refused_somehow(decide(mon, ids["step"], "confirm", origin=None, headers=AGENT, reason=REASON), statuses=(409,))
    refused_somehow(decide(mon, ids["step"], "reject", origin=None, headers=AGENT), statuses=(409,))
    assert counts(store) == before and proposal(store, ids["step"])["status"] == "waiting"
    good(decide(mon, ids["step"], "confirm", reason=REASON))


def test_the_connector_has_no_decide_proposal_tool(tmp_path):
    """guard, green today and to stay green: 8.2 gives `decide_proposal` the app only (no M column)."""
    from support_connector_serve import make_store

    s = make_store(tmp_path / "c")
    token, _ = connect(s)
    live = live_app(s)
    try:
        names = [t.name for t in run_client(live, token, lambda c: c.list_tools())]
    finally:
        live.stop()
        s.close()
    assert "read_day" in names and "decide_proposal" not in names, names


# ---------------------------------------------------------------- confirm during a session: drafts, not nodes
def test_a_confirmed_proposal_becomes_drafts_of_its_session_and_no_node_no_square_no_count_moves(mon, store, batch):
    _, ids = batch
    nodes_before, day_before = node_count(store), squares(day_body(store))
    assert day_body(store)["header"]["proposals_waiting"] == 3
    body = good(decide(mon, ids["step"], "confirm", reason=REASON))
    assert body["events"] and all(e["kind"] == "proposal_confirmed" for e in body["events"])
    made = drafts(store)
    assert made, "the confirmed proposal must become at least one draft"
    assert {d["p"]["session"] for d in made} == {proposal(store, ids["step"])["session"]}
    assert (
        node_count(store) == nodes_before
        and store.query("MATCH (n:Node {title:'Book the survey'}) RETURN n.id AS id") == []
    )
    assert (
        store.query("MATCH (:Node)-[r:SUPPORTS]->(:Node {id:'g-b'}) WHERE r.position = 4 RETURN count(r) AS n")[0]["n"]
        == 0
    )
    assert squares(day_body(store)) == day_before, "reaches the grid only at Keep these answers"
    assert day_body(store)["header"]["proposals_waiting"] == 2
    step = proposal(store, ids["step"])
    assert step["status"] == "confirmed" and step.get("decided_at") and step.get("result_id")
    assert [e["proposal"] for e in events_of_kind(store, "proposal_confirmed")] == [ids["step"]]


def test_use_these_words_gives_the_drafts_the_suggested_source_and_typed_words_give_person(mon, store, batch):
    who, ids = batch
    good(decide(mon, ids["step"], "confirm", use_suggested_reason=True))
    taken = json.dumps([d["p"] for d in drafts(store)], default=str)
    assert "reason_source" in taken and f"suggested:{who.kw['actor']}" in taken, taken
    assert "The sale cannot go ahead without it." in taken
    before = {d["p"]["key"] for d in drafts(store)}
    good(decide(mon, ids["habit"], "confirm", reason=REASON))
    typed = json.dumps([d["p"] for d in drafts(store) if d["p"]["key"] not in before], default=str)
    assert REASON in typed and '"person"' in typed and f"suggested:{who.kw['actor']}" not in typed, typed


def test_a_waiting_proposal_that_named_a_confirmed_one_now_names_its_result(mon, store, batch):
    _, ids = batch
    assert f"proposal:{ids['step']}" in proposal(store, ids["link"])["payload_json"]
    good(decide(mon, ids["step"], "confirm", reason=REASON))
    result = proposal(store, ids["step"])["result_id"]
    payload = proposal(store, ids["link"])["payload_json"]
    assert f"proposal:{ids['step']}" not in payload and result in payload, payload
    assert proposal(store, ids["link"])["status"] == "waiting"


# ---------------------------------------------------------------- reject
def test_rejecting_a_proposal_marks_every_proposal_that_builds_on_it_and_writes_one_event(mon, store, batch):
    _, ids = batch
    before, nodes_before = counts(store), node_count(store)
    body = good(decide(mon, ids["step"], "reject"))
    assert [e["kind"] for e in body["events"]][0] == "proposal_rejected"
    assert [e["proposal"] for e in events_of_kind(store, "proposal_rejected")] == [ids["step"]]
    assert proposal(store, ids["step"])["status"] == "rejected" and proposal(store, ids["step"]).get("decided_at")
    assert proposal(store, ids["link"])["status"] == "depends_on_rejected", "the link built on the rejected Step"
    assert proposal(store, ids["habit"])["status"] == "waiting", "an independent proposal is untouched"
    assert counts(store)[0] > before[0] and drafts(store) == [] and node_count(store) == nodes_before


def test_rejecting_one_that_nothing_builds_on_marks_nothing_else(mon, store, batch):
    _, ids = batch
    good(decide(mon, ids["habit"], "reject"))
    assert [proposal(store, ids[k])["status"] for k in ("step", "link")] == ["waiting", "waiting"]


# ---------------------------------------------------------------- read_proposals reports it
def test_read_proposals_reports_the_statuses_and_the_result_id_after_the_decisions(mon, store, batch):
    who, ids = batch
    good(decide(mon, ids["habit"], "confirm", reason=REASON))
    good(decide(mon, ids["step"], "reject"))
    by = {p["id"]: p for p in read_all(store, who)}
    assert by[ids["habit"]]["status"] == "confirmed" and by[ids["habit"]]["result_id"]
    assert by[ids["step"]]["status"] == "rejected" and "result_id" not in by[ids["step"]]
    assert by[ids["link"]]["status"] == "depends_on_rejected"
    waiting = mod("ops.proposals").read_proposals(
        store, now=NOW_MON, actor=who.kw["actor"], via=who.kw["via"], connection=who.kw["connection"]
    )["proposals"]
    assert waiting == [], "by default only the waiting ones are listed, and none waits now"
