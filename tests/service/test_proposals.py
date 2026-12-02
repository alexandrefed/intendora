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
from support_connector_serve import call_json, connect, live_app, refusal_in, run_client
from support_record_and_patch import NOW_MON, counts, day_body
from support_setup_drafts_and_tools import (
    GOAL,
    body,
    connect_who,
    loaded_store,
    plain,
    refuse,
    save,
    save_all,
    set_setting,
)

from conftest import day_grid, mod
from intendora.ops import OpError  # noqa: F401  (the refusals are OpError)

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
    """Two nodes and one link, each with a suggested reason: a Step and a Habit for the related goal, the Step placed at position 4."""
    out = {
        "session": SESSION,
        "question": QUESTION_ID,
        "scope": PARENT,
        "nodes": [
            {
                "handle": "a",
                "type": "Step",
                "title": "Book the survey",
                "suggested_reason": "The sale cannot go ahead without it.",
            },
            {
                "handle": "b",
                "type": "Habit",
                "title": "Walk the hull once a week",
                "suggested_reason": "A small look finds a leak early.",
            },
        ],
        "links": [
            {
                "type": "SUPPORTS",
                "from": "a",
                "to": PARENT,
                "position": 4,
                "suggested_reason": "The survey is what lets this goal move.",
            }
        ],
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
def test_two_nodes_and_one_link_store_three_waiting_proposals_in_one_batch(store, ai):
    before_day, before = squares(day_body(store)), counts(store)
    out = propose(store, ai)
    assert out["ok"] is True
    rows = stored(store)
    assert (
        [r["kind"] for r in rows].count("node") == 2 and [r["kind"] for r in rows].count("link") == 1 and len(rows) == 3
    )
    assert {r["status"] for r in rows} == {"waiting"}
    assert len({r["batch_id"] for r in rows}) == 1 and rows[0]["batch_id"] == out["result"]["batch_id"]
    assert sorted(p["id"] for p in out["result"]["proposals"]) == sorted(r["id"] for r in rows) and all(
        r["id"].startswith("p-") for r in rows
    )
    assert {r["proposed_by"] for r in rows} == {ai.kw["actor"]} and {r["via"] for r in rows} == {ai.kw["via"]}
    assert all(r["suggested_reason"] for r in rows) and all(r.get("waits_for") in (None, "") for r in rows)
    assert {r["payload"].get("title") for r in rows if r["kind"] == "node"} == {
        "Book the survey",
        "Walk the hull once a week",
    }
    events = proposed_events(store)
    assert len(events) == 3 and {e["actor"] for e in events} == {ai.kw["actor"]}
    assert counts(store) == (before[0] + 3, before[1] + 3), "one event and one sequence step per proposal, nothing else"
    after = day_body(store)
    assert squares(after) == before_day, "a waiting proposal moved a square or a count"
    assert after["header"]["proposals_waiting"] == 3


def test_the_link_waits_on_the_node_it_names_and_the_nodes_wait_on_nothing(store, ai):  # derived
    propose(store, ai)
    rows = stored(store)
    node_a = next(r for r in rows if r["kind"] == "node" and r["payload"]["title"] == "Book the survey")
    link = next(r for r in rows if r["kind"] == "link")
    assert link["depends_on"] == [node_a["id"]]
    assert all(not r.get("depends_on") for r in rows if r["kind"] == "node")


def test_a_second_call_is_a_second_batch_and_the_first_stays_as_it_was(store, ai):
    first = propose(store, ai)["result"]["batch_id"]
    second = propose(store, ai, propose_body(links=[]))["result"]["batch_id"]
    assert first != second
    assert len(stored(store)) == 5
    assert sorted(p["batch_id"] for p in read(store, ai)["proposals"]).count(first) == 3


# ---------------------------------------------------------------- a link refused by the grid file's rule, beside the one that passes
def test_a_link_at_position_9_is_refused_with_the_grid_files_rule_and_path_and_nothing_is_stored(store, ai):
    before = counts(store)
    caught = refuse(
        lambda: propose(store, ai, propose_body(links=[{**propose_body()["links"][0], "position": 9}])),
        "a_position_is_1_to_8",
    )
    assert caught.path.endswith(".position"), caught.path
    assert counts(store) == before and stored(store) == []


@pytest.mark.parametrize("position", [1, 8])
def test_the_edges_of_the_range_are_let_through(
    store, ai, position
):  # the twin: position 1 is taken under g-b by h-both, so only free ones are used below
    free = 8 if position == 8 else 4
    out = propose(store, ai, propose_body(links=[{**propose_body()["links"][0], "position": free}]))
    assert out["ok"] is True and len(stored(store)) == 3


# ---------------------------------------------------------------- 5.1 and 4.1: the person answers first
@pytest.mark.parametrize(("session", "question", "scope"), [("block", "5.1", GOAL), ("ring", "4.1", "centre")])
def test_a_brainstorm_question_is_refused_before_the_persons_own_draft(store, ai, session, question, scope):
    before = counts(store)
    refuse(
        lambda: propose(store, ai, propose_body(session=session, question=question, scope=scope)),
        "the_person_answers_first",
    )
    assert counts(store) == before and stored(store) == []


def test_the_persons_words_relayed_through_an_ai_count_as_their_own_draft(
    store, ai
):  # "through any door": a draft saved through a connection is written_by person
    refuse(lambda: propose(store, ai, propose_body(question="5.1", scope=GOAL)), "the_person_answers_first")
    save(store, body("5.1", "A thing the person said in the chat", item="1", scope=GOAL), ai)
    assert propose(store, ai, propose_body(question="5.1", scope=GOAL, links=[]))["ok"] is True


def test_with_the_persons_own_draft_written_in_the_app_the_same_proposal_is_let_in(store, ai):  # the twin
    save_all(store, plain(qids={"5.1"}))  # the person's own list, saved as the page does
    out = propose(store, ai, propose_body(question="5.1", scope=GOAL, links=[]))
    assert out["ok"] is True and len(stored(store)) == 2


def test_the_draft_of_another_goal_does_not_open_this_one(store, ai):  # derived: the draft is per question and scope
    save(store, body("5.1", "Only for g-a", item="1", scope=GOAL))  # the person, in the app
    refuse(lambda: propose(store, ai, propose_body(question="5.1", scope="g-b")), "the_person_answers_first")


# ---------------------------------------------------------------- what the question lets an AI do
@pytest.mark.parametrize(
    ("session", "question", "scope"),
    [("centre", "1.1", "centre"), ("block", "5.1b", GOAL), ("centre", "1.4b", "centre")],
)
def test_a_question_that_is_not_save_and_propose_is_refused(store, ai, session, question, scope):
    before = counts(store)
    refuse(
        lambda: propose(store, ai, propose_body(session=session, question=question, scope=scope, links=[])),
        "an_ai_cannot_propose_here",
    )
    assert counts(store) == before and stored(store) == []


def test_a_save_and_propose_question_is_let_through(store, ai):  # the twin of the three above
    assert propose(store, ai, propose_body(question="5.2"))["ok"] is True


def test_a_private_question_is_refused_while_the_person_keeps_it_from_ais_and_let_in_when_not(store, ai):
    set_setting(store, "ai_reads_why", False)
    refuse(lambda: propose(store, ai, session3()), "this_answer_is_kept_from_ais")
    assert stored(store) == []
    set_setting(store, "ai_reads_why", True)
    assert propose(store, ai, session3())["ok"] is True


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


@pytest.mark.parametrize(("question", "part"), [("3.1", "morning-1"), ("3.7", "cost-and-obstacles")])
def test_a_session_3_candidate_is_a_node_with_no_link_and_waits_for_session_4(centre_only, question, part):
    who = connect_who(centre_only)
    out = propose(centre_only, who, session3(question, part))
    rows = stored(centre_only)
    assert len(rows) == 1 and rows[0]["kind"] == "node" and rows[0]["status"] == "waiting"
    assert rows[0]["waits_for"] == "session_4"
    assert (
        not [r for r in rows if r["kind"] == "link"] and out["result"]["proposals"][0].get("waits_for") == "session_4"
    )
    listed = read(centre_only, who)["proposals"]
    assert [p["waits_for"] for p in listed] == ["session_4"], "read_proposals must list it with that mark"


def test_a_session_3_proposal_with_a_link_is_refused_since_no_goal_exists_to_link_it_to(
    centre_only,
):  # derived from "stored as node Proposals with no link"
    who = connect_who(centre_only)
    link = {"type": "SUPPORTS", "from": "x", "to": "g-centre", "suggested_reason": "It helps."}
    node = {"handle": "x", "type": "Habit", "title": "H", "suggested_reason": "Because."}
    with pytest.raises(OpError):
        propose(centre_only, who, session3(nodes=[node], links=[link]))
    assert stored(centre_only) == []


def test_a_proposal_from_the_breakdown_does_not_wait_for_session_4(store, ai):  # the twin
    propose(store, ai)
    assert all(not r.get("waits_for") for r in stored(store))
    assert all("waits_for" not in p or not p["waits_for"] for p in read(store, ai)["proposals"])


# ---------------------------------------------------------------- read_proposals
def decide(store, proposal_id, status, result_id=None):
    store.query(
        "MATCH (p:Proposal {id: $id}) SET p.status = $s, p.result_id = $r RETURN p.id AS id",
        {"id": proposal_id, "s": status, "r": result_id},
    )


def test_read_proposals_with_a_batch_and_all_gives_both_a_confirmed_and_a_rejected_one_with_the_result_id(store, ai):
    batch = propose(store, ai)["result"]["batch_id"]
    other = propose(store, ai, propose_body(links=[]))["result"]["batch_id"]
    nodes = [r for r in stored(store) if r["batch_id"] == batch and r["kind"] == "node"]
    decide(store, nodes[0]["id"], "confirmed", "n-made-1")
    decide(store, nodes[1]["id"], "rejected")
    everything = read(store, ai, batch_id=batch, status="all")["proposals"]
    assert (
        len(everything) == 3
        and {p["batch_id"] for p in everything} == {batch}
        and other not in {p["batch_id"] for p in everything}
    )
    by = {p["id"]: p for p in everything}
    assert by[nodes[0]["id"]]["status"] == "confirmed" and by[nodes[0]["id"]]["result_id"] == "n-made-1"
    assert by[nodes[1]["id"]]["status"] == "rejected"
    assert sorted(p["status"] for p in everything) == ["confirmed", "rejected", "waiting"]


def test_by_default_only_the_waiting_ones_are_listed_and_a_status_picks_the_others(store, ai):  # the twin of "all"
    propose(store, ai)
    first = stored(store)[0]
    decide(store, first["id"], "rejected")
    assert {p["status"] for p in read(store, ai)["proposals"]} == {"waiting"} and len(read(store, ai)["proposals"]) == 2
    assert [p["id"] for p in read(store, ai, status="rejected")["proposals"]] == [first["id"]]
    assert len(read(store, ai, status="all")["proposals"]) == 3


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


def test_the_connector_lists_propose_as_a_writer_and_read_proposals_as_a_reader_and_hides_propose_from_a_read_only_ai(
    world,
):
    live, _store, token = world()
    listed = tools(live, token)
    assert {"propose", "read_proposals"} <= set(listed), sorted(listed)
    assert listed["read_proposals"].annotations.model_dump(by_alias=True, exclude_none=True).get("readOnlyHint") is True
    assert listed["propose"].annotations.model_dump(by_alias=True, exclude_none=True).get("readOnlyHint") is not True
    live2, _s2, token2 = world(read_only=True)
    names = set(tools(live2, token2))
    assert "read_proposals" in names and "propose" not in names, sorted(
        names
    )  # the twin: reading stays, writing is hidden


def test_the_two_descriptions_tell_the_ai_to_stop_and_what_to_say_and_to_read_before_going_on(world):
    live, _store, token = world()
    listed = tools(live, token)
    for name in ("propose", "read_proposals"):
        text = listed[name].description or ""
        assert "Confirm these in Intendora, then tell me to go on" in text, (name, text)
        assert "read_proposals(batch_id, status: all)" in text and "stop" in text.lower(), (name, text)


def test_propose_then_read_proposals_through_the_connector_with_nothing_on_the_grid_moved(world):
    live, store, token = world()
    before = squares(day_body(store))
    made = unwrap(call_json(live, token, "propose", propose_body()))
    batch = made["batch_id"]
    assert len(made["proposals"]) == 3
    listed = unwrap(call_json(live, token, "read_proposals", {"batch_id": batch, "status": "all"}))["proposals"]
    assert len(listed) == 3 and {p["status"] for p in listed} == {"waiting"}
    assert squares(day_body(store)) == before


def test_a_refusal_through_the_connector_is_the_one_error_shape(world):
    live, store, token = world()

    async def go(client):
        try:
            await client.call_tool("propose", propose_body(question="5.1", scope=GOAL))
        except Exception as exc:  # noqa: BLE001
            return exc
        return None

    exc = run_client(live, token, go)
    assert exc is not None and refusal_in(exc)["rule"] == "the_person_answers_first"
    assert stored(store) == []
