"""Slice 5c4: my AI proposes nodes and links that wait for me and touch no square or count (Story 4.4; section 8.2 rows `propose` and `read_proposals`; section 8.3 "Session 3's proposals"). Written by the tester; the builder never edits tests/.

Names the builder implements (the story and section 8.2 give the behaviour; "derived" marks the tester's reading where they are silent):

    intendora.ops.proposals.propose(store, body, *, actor, via, now=None, connection=None, centre=None)
        -> {"ok": True, "result": {"batch_id": "...", "proposals": [{"id": "p-...", "kind": "node"|"link", "status": "waiting", "waits_for": <"session_4" or absent>}]}}
        body  {"session": <part>, "question": <id>, "scope": <"centre" or a goal id>,
               "nodes": [{"handle": <text, optional>, "type": "Step"|"Habit"|..., "title": ..., "suggested_reason": ...}],
               "links": [{"type": "SUPPORTS", "from": <a handle of this call, a stored node id or "proposal:<id>">, "to": <same>, "position": <int, optional>,
                          "suggested_reason": ...}]}                                                                      (derived: the story names no argument names)
    intendora.ops.proposals.read_proposals(store, *, batch_id=None, status="waiting", actor, via, now=None, connection=None)
        -> {"proposals": [{"id", "batch_id", "kind", "status", "waits_for" (when set), "result_id" (when set), ...}]}   (derived)
    the stored `:Proposal` (the story's Data line): `id` p-..., `batch_id`, `kind`, `payload_json`, `suggested_reason`, `proposed_by`, `via`, `created_at`, `status`, `depends_on`,
        `waits_for`; one event of kind `proposed` per proposal, written by the same transaction
    connector tools `propose` (writes) and `read_proposals` (reads): their descriptions tell the AI to stop while proposals wait, to say
        `Confirm these in Intendora, then tell me to go on`, and to read `read_proposals(batch_id, status: all)` before continuing.
    rule ids from the story and 8.3: `an_ai_cannot_propose_here`, `this_answer_is_kept_from_ais`, `this_connection_is_read_only`, `a_position_is_1_to_8` (the grid file's own rule, with its
        `...position` path). Chosen here (the story names none): `the_person_answers_first`, for a brainstorm question with no draft written by the person (a draft the person's words relayed through an AI is `written_by: person` and counts, as 5c's save_draft makes it).

`waits_for` is the text `session_4`, as the story, 8.3 and the epics have it, though script 2.0 names its parts, not numbers: the stored word stands for "the related goals are not kept yet".

Where the check line and the data disagree (the data is the fact): the story says "5.1 is refused before the person's own draft" and 8.3 says "(4.1, 5.1)"; in script 2.0 both 4.1 and 5.1 are `brainstorm_first`, so both are pinned.
Heads-up for the orchestrator: `test_setup_session_tools.py::test_a_writing_connection_sees_exactly_the_five_tools_of_the_session` pins the exact tool list, which this slice (and 5a1) extend; the builder says so first.
"""

import json

import pytest
from support_connector_serve import call_json, connect, live_app, run_client
from support_record_and_patch import NOW_MON, counts, day_body
from support_store import (
    connect_who,
    loaded_store,
    refuse,
)

from conftest import day_grid, mod

PARENT = "g-b"  # a related goal with positions 2 and 4 to 8 free
SESSION, QUESTION_ID = "block", "5.2"


@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "store")
    yield s
    s.close()


@pytest.fixture
def ai(store):
    return connect_who(store, name="ChatGPT")


def ops():
    return mod("ops.proposals")


def propose_body(**more):
    """What an AI suggests for one empty square: a Step at position 4 under a related goal, with its reason."""
    out = {
        "parent_id": PARENT,
        "position": 4,
        "type": "Step",
        "title": "Book the survey",
        "reason": "The sale cannot go ahead without it.",
    }
    return {**out, **more}


def propose(store, who, payload=None, now=NOW_MON):
    return ops().propose(store, payload or propose_body(), now=now, **who.kw)


def read(store, who, **kw):
    return ops().read_proposals(store, now=NOW_MON, **who.kw, **kw)


def stored(store):
    """Every `:Proposal` as the store holds it, its JSON decoded, oldest first."""
    rows = store.query("MATCH (p:Proposal) RETURN properties(p) AS p ORDER BY p.created_at, p.id")
    out = []
    for row in rows:
        p = dict(row["p"])
        for field in ("payload_json", "depends_on"):
            if isinstance(p.get(field), str):
                p[field.removesuffix("_json")] = json.loads(p[field])
        out.append(p)
    return out


def proposed_events(store):
    return store.query(
        "MATCH (e:Event {kind: 'proposed'}) RETURN e.actor AS actor, e.via AS via, e.seq AS seq ORDER BY e.seq"
    )


def squares(day):
    """What a person sees of a day: the cells, each node's state without its change counter, and the header without the one count a proposal moves."""
    nodes = [{k: v for k, v in n.items() if k != "seq"} for n in day["nodes"]]
    header = {k: v for k, v in day["header"].items() if k not in ("proposals_waiting", "seq", "generated_at")}
    return {"cells": day["cells"], "nodes": nodes, "header": header}


def unwrap(out):
    return out.get("result", out)


# ---------------------------------------------------------------- the story's first check: three waiting proposals, three events, nothing on the grid moves


# ---------------------------------------------------------------- a link refused by the grid file's rule, beside the one that passes


# ---------------------------------------------------------------- 5.1 and 4.1: the person answers first


# ---------------------------------------------------------------- what the question lets an AI do


def test_a_read_only_connection_cannot_propose_and_one_that_may_write_can(store):
    reader, writer = connect_who(store, name="Reader", read_only=True), connect_who(store, name="Writer")
    before = counts(store)
    refuse(lambda: propose(store, reader), "this_connection_is_read_only")
    assert counts(store) == before and stored(store) == []
    assert propose(store, writer)["ok"] is True


# ---------------------------------------------------------------- Session 3's candidates wait for the related goals
def session3(question="3.1", part="morning-1", **more):
    """A candidate Habit from 3.1 (a success) or 3.7 (an obstacle plan): a node with no link."""
    return {
        "session": part,
        "question": question,
        "scope": "centre",
        "nodes": [
            {
                "type": "Habit",
                "title": "A fixed Saturday slot at the shed",
                "suggested_reason": "It worked for the library course.",
            }
        ],
        "links": [],
        **more,
    }


@pytest.fixture
def centre_only(tmp_path):
    """The related goals do not exist yet: a store holding the centre goal and nothing around it."""
    grid = day_grid()
    grid["nodes"] = [n for n in grid["nodes"] if n["id"] == "g-centre"]
    grid["links"] = []
    store = mod("store").open_store(str(tmp_path / "bare"))
    mod("loader").load_grid(store, grid, now=NOW_MON)
    mod("schema").ensure(store)
    yield store
    store.close()


# ---------------------------------------------------------------- read_proposals
def decide(store, proposal_id, status, result_id=None):
    store.query(
        "MATCH (p:Proposal {id: $id}) SET p.status = $s, p.result_id = $r RETURN p.id AS id",
        {"id": proposal_id, "s": status, "r": result_id},
    )


def test_read_proposals_with_a_batch_and_all_gives_the_confirmed_one_with_the_result_id_and_only_that_batch(store, ai):
    batch = propose(store, ai)["result"]["batch_id"]
    other = propose(store, ai, propose_body(position=5))["result"]["batch_id"]
    mine = [r for r in stored(store) if r["batch_id"] == batch][0]
    decide(store, mine["id"], "confirmed", "n-made-1")
    everything = read(store, ai, batch_id=batch, status="all")["proposals"]
    assert [p["batch_id"] for p in everything] == [batch] and other != batch
    assert everything[0]["status"] == "confirmed" and everything[0]["result_id"] == "n-made-1"


def test_by_default_only_the_waiting_ones_are_listed_and_a_status_picks_the_others(store, ai):  # the twin of "all"
    propose(store, ai)
    propose(store, ai, propose_body(position=5))
    first = stored(store)[0]
    decide(store, first["id"], "rejected")
    assert {p["status"] for p in read(store, ai)["proposals"]} == {"waiting"} and len(read(store, ai)["proposals"]) == 1
    assert [p["id"] for p in read(store, ai, status="rejected")["proposals"]] == [first["id"]]
    assert len(read(store, ai, status="all")["proposals"]) == 2


def test_reading_proposals_changes_nothing(store, ai):
    propose(store, ai)
    before = counts(store)
    read(store, ai, status="all")
    assert counts(store) == before


# ---------------------------------------------------------------- through the connector
@pytest.fixture
def world(tmp_path):
    made = []

    def make(read_only=False):
        store = loaded_store(tmp_path / f"store-{len(made)}")
        token, _ = connect(store, name="Walker", read_only=read_only)
        live = live_app(store)
        made.append((live, store))
        return live, store, token

    yield make
    for live, store in reversed(made):
        live.stop()
        store.close()


def tools(live, token):
    return {t.name: t for t in run_client(live, token, lambda c: c.list_tools())}


def test_the_connector_lists_propose_as_a_writer_and_read_proposals_as_a_reader_and_lists_propose_to_a_read_only_ai_too(
    world,
):
    live, _store, token = world()
    listed = tools(live, token)
    assert {"propose", "read_proposals"} <= set(listed), sorted(listed)
    assert listed["read_proposals"].annotations.model_dump(by_alias=True, exclude_none=True).get("readOnlyHint") is True
    assert listed["propose"].annotations.model_dump(by_alias=True, exclude_none=True).get("readOnlyHint") is not True
    live2, _s2, token2 = world(read_only=True)
    names = set(tools(live2, token2))
    assert "read_proposals" in names and "propose" in names, sorted(
        names
    )  # GR31: the list never depends on approval; a read-only AI's propose is refused by the operation


def test_the_propose_description_says_it_waits_and_points_to_read_proposals(world):
    live, _store, token = world()
    text = tools(live, token)["propose"].description or ""
    assert "waits" in text and "read_proposals" in text, text


def test_propose_then_read_proposals_through_the_connector_with_nothing_on_the_grid_moved(world):
    live, store, token = world()
    before = squares(day_body(store))
    made = unwrap(call_json(live, token, "propose", propose_body()))
    batch = made["batch_id"]
    assert len(made["proposals"]) == 1
    listed = unwrap(call_json(live, token, "read_proposals", {"batch_id": batch, "status": "all"}))["proposals"]
    assert len(listed) == 1 and {p["status"] for p in listed} == {"waiting"}
    assert squares(day_body(store)) == before
