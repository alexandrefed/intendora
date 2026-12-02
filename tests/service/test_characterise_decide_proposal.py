"""Brief 6, tester first: `intendora.ops.proposals.decide_proposal` (complexity 29 before the split), characterised at its entry point.

Each case builds the day grid with Settings (`loaded_store`), has an AI make proposals through the real `propose` (a batch of a Step, a Habit and the link of the Step to `g-b`; a proposal for one
empty square; a link between stored nodes; a candidate that waits for the related goals), makes the calls that set the case up, and then calls
`decide_proposal(store, body, actor=, via=, now=)` once. The answer (the write result, or the refusal's code, rule and path) is compared, with what the decision left in the store (the
proposals with their status and payload, how many nodes, links and drafts there are), with the answer RECORDED from the code before the split (`EXPECTED`, written by `characterise_record.py`,
never typed). Refusals sit beside the successes of the same branch, so a function that refuses everything, or allows everything, fails. The split may not change one answer.
"""

import itertools

import pytest
from support_characterise import answer_of, normalise, rules_answered, rules_in, unreached
from support_record_and_patch import NOW_MON, counts
from support_setup_drafts_and_tools import connect_who, loaded_store

from conftest import mod

KEY = itertools.count(1)
WEB = {"actor": "person", "via": "web"}
CLI = {"actor": "person", "via": "cli"}
AGENT = {"actor": "agent:replay", "via": "cli"}
AI = {"actor": "agent:replay", "via": "ai:replay"}
PERSON_BY_AN_AI = {"actor": "person", "via": "ai:replay"}
UNREACHED = {}  # rule -> why no case can reach it
PARENT = "g-b"  # a related Goal: h-both is at position 1 and h-b-only at 3, the other places are free


def decide(store, body, who=WEB, key=True, now=NOW_MON, **more):
    body = dict(body)
    centre = body.pop("centre", None)
    body = {**body, **({"idempotency_key": f"d-{next(KEY):05d}"} if key is True else {})}
    return mod("ops.proposals").decide_proposal(store, body, now=now, centre=centre, **who, **more)


def confirm(store, pid, **more):
    return decide(store, {"proposal_id": pid, "decision": "confirm", **more})


def world(store):
    """What a decision leaves: every proposal (oldest first) with its status and payload, and how many nodes, links, drafts and events there are."""
    proposals = store.query(
        "MATCH (p:Proposal) RETURN p.id AS id, p.kind AS kind, p.status AS status, p.result_id AS result_id, p.reason AS reason, p.reason_source AS reason_source, "
        "p.decision_reason AS decision_reason, p.payload_json AS payload_json, p.depends_on AS depends_on ORDER BY p.created_at, p.kind DESC"
    )
    count = lambda cypher: store.query(cypher)[0]["n"]  # noqa: E731
    return {
        "proposals": proposals,
        "nodes": count("MATCH (n:Node) RETURN count(n) AS n"),
        "live_links": count("MATCH (:Node)-[r:SUPPORTS]->(:Node) WHERE r.ended_at IS NULL RETURN count(r) AS n"),
        "drafts": store.query(
            "MATCH (d:Draft) RETURN d.key AS key, d.reason AS reason, d.reason_source AS reason_source ORDER BY d.reason, d.reason_source, d.key"
        ),
        "events": counts(store)[0],
    }


def answer(store, call):
    before = counts(store)[0]
    got = answer_of(call)
    got["events_written"] = counts(store)[0] - before
    got["world"] = world(store)
    return got


# ---------------------------------------------------------------- the proposals the cases decide
def start(tmp_path):
    store = loaded_store(tmp_path / "s")
    return store, connect_who(store)


def batch(store, who):
    """A Step and a Habit proposed into the block part of `g-b`, and the link of the Step to `g-b` (it names the Step as `proposal:<id>`). Returns {"step", "habit", "link"}."""
    body = {
        "session": "block",
        "question": "5.2",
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
    made = mod("ops.proposals").propose(store, body, now=NOW_MON, **who.kw)["result"]["proposals"]
    titled = {p["id"]: p for p in made}
    rows = store.query("MATCH (p:Proposal) RETURN p.id AS id, p.payload_json AS j")
    by = {r["id"]: r["j"] for r in rows}
    return {
        "step": next(i for i in titled if titled[i]["kind"] == "node" and "survey" in by[i]),
        "habit": next(i for i in titled if titled[i]["kind"] == "node" and "hull" in by[i]),
        "link": next(i for i in titled if titled[i]["kind"] == "link"),
    }


def kept(store, *keys):
    """The part is kept: `Settings.setup_kept` names it, so a confirm reaches the grid and not a draft."""
    store.query("MATCH (s:Settings {key:'settings'}) SET s.setup_kept = $k RETURN s.key AS k", {"k": list(keys)})


def square(
    store, who, position=2, type="Step", title="Book it", reason="It is the next thing.", parent=PARENT, **fields
):
    body = {
        "parent_id": parent,
        "position": position,
        "type": type,
        "title": title,
        **({"reason": reason} if reason else {}),
        **({"fields": fields} if fields else {}),
    }
    return mod("ops.proposals").propose(store, body, now=NOW_MON, **who.kw)["result"]["proposals"][0]["id"]


def stored_link(store, who, position=1):
    """A link proposal between two nodes that are already in the grid."""
    body = {
        "session": "block",
        "question": "5.2",
        "scope": PARENT,
        "links": [
            {"type": "SUPPORTS", "from": "h-b-only", "to": "g-c", "position": position, "suggested_reason": "It helps."}
        ],
    }
    return mod("ops.proposals").propose(store, body, now=NOW_MON, **who.kw)["result"]["proposals"][0]["id"]


def candidate(store, who):
    """A Goal an AI proposes for question 3.1: it waits for the related goals (`waits_for`)."""
    body = {
        "question": "3.1",
        "nodes": [{"handle": "a", "type": "Goal", "title": "Sail more", "suggested_reason": "It is what I want."}],
    }
    return mod("ops.proposals").propose(store, body, now=NOW_MON, **who.kw)["result"]["proposals"][0]["id"]


CASES = {}


def case(fn):
    CASES[fn.__name__] = fn
    return fn


# ---------------------------------------------------------------- refusals of the shape
@case
def refused_who_or_when_in_the_body(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["step"], use_suggested_reason=True, actor="agent:x"))


@case
def refused_unknown_field(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["step"], use_suggested_reason=True, colour="red"))


@case
def refused_no_key(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "reject"}, key=False))


@case
def refused_by_an_agent(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "reject"}, AGENT))


@case
def refused_by_the_person_on_the_command_line(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "reject"}, CLI))


@case
def refused_by_the_person_through_an_ai(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "reject"}, PERSON_BY_AN_AI))


@case
def refused_proposal_id_missing(store, who):
    batch(store, who)
    return answer(store, lambda: decide(store, {"decision": "reject"}))


@case
def refused_proposal_id_blank(store, who):
    batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": "  ", "decision": "reject"}))


@case
def refused_decision_unknown(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "maybe"}))


@case
def refused_decision_missing(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"]}))


@case
def refused_fields_is_empty(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "edit", "fields": {}}))


@case
def refused_fields_is_a_list(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "edit", "fields": ["title"]}))


@case
def refused_parent_id_is_blank(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["step"], use_suggested_reason=True, parent_id=" "))


@case
def refused_parent_id_is_a_number(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["step"], use_suggested_reason=True, parent_id=7))


@case
def refused_an_edit_names_nothing(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "edit"}))


@case
def refused_reason_is_not_text(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["step"], reason=5))


@case
def refused_use_suggested_reason_is_not_true_or_false(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["step"], use_suggested_reason="yes"))


@case
def refused_both_the_suggested_words_and_typed_ones(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["step"], use_suggested_reason=True, reason="My own words."))


@case
def refused_a_confirmation_with_no_reason(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "confirm"}))


@case
def refused_a_confirmation_with_a_blank_reason(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["step"], reason="   "))


@case
def refused_a_confirmation_with_the_suggestion_switched_off(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["step"], use_suggested_reason=False))


@case
def refused_no_such_proposal(store, who):
    batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": "p-nowhere1", "decision": "reject"}))


@case
def refused_a_confirmed_proposal_is_decided(store, who):
    ids = batch(store, who)
    confirm(store, ids["step"], use_suggested_reason=True)
    return answer(store, lambda: confirm(store, ids["step"], use_suggested_reason=True))


@case
def refused_a_rejected_proposal_is_decided(store, who):
    ids = batch(store, who)
    decide(store, {"proposal_id": ids["step"], "decision": "reject"})
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "reject"}))


@case
def refused_an_edit_of_a_decided_proposal(store, who):
    ids = batch(store, who)
    decide(store, {"proposal_id": ids["step"], "decision": "reject"})
    return answer(
        store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "edit", "fields": {"title": "Other"}})
    )


@case
def refused_no_suggested_words_to_use(store, who):
    pid = square(store, who, reason=None)
    return answer(store, lambda: confirm(store, pid, use_suggested_reason=True))


@case
def refused_the_same_key_for_another_command(store, who):
    ids = batch(store, who)
    decide(store, {"proposal_id": ids["step"], "decision": "reject", "idempotency_key": "same"}, key=False)
    return answer(
        store,
        lambda: decide(
            store, {"proposal_id": ids["habit"], "decision": "reject", "idempotency_key": "same"}, key=False
        ),
    )


@case
def refused_a_centre_that_does_not_exist(store, who):
    ids = batch(store, who)
    return answer(
        store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "reject", "centre": "g-nowhere"})
    )


# ---------------------------------------------------------------- an edit
@case
def edited_the_title_of_a_node_proposal(store, who):
    ids = batch(store, who)
    return answer(
        store,
        lambda: decide(
            store, {"proposal_id": ids["step"], "decision": "edit", "fields": {"title": "Book the survey and the lift"}}
        ),
    )


@case
def refused_an_edit_of_a_field_the_proposal_does_not_carry(store, who):
    ids = batch(store, who)
    return answer(
        store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "edit", "fields": {"colour": "red"}})
    )


@case
def refused_an_edit_that_empties_the_title(store, who):
    ids = batch(store, who)
    return answer(
        store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "edit", "fields": {"title": ""}})
    )


@case
def edited_the_position_of_a_link_proposal(store, who):
    pid = stored_link(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": pid, "decision": "edit", "fields": {"position": 3}}))


@case
def refused_an_edit_of_a_link_proposal_that_names_a_title(store, who):
    pid = stored_link(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": pid, "decision": "edit", "fields": {"title": "x"}}))


@case
def refused_an_edit_of_a_link_position_out_of_range(store, who):
    pid = stored_link(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": pid, "decision": "edit", "fields": {"position": 99}}))


@case
def edited_the_position_of_a_square_proposal(store, who):
    pid = square(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": pid, "decision": "edit", "fields": {"position": 5}}))


@case
def refused_an_edit_of_a_square_position_out_of_range(store, who):
    pid = square(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": pid, "decision": "edit", "fields": {"position": 0}}))


# ---------------------------------------------------------------- a rejection
@case
def rejected_with_no_words(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["habit"], "decision": "reject"}))


@case
def rejected_with_the_persons_words(store, who):
    ids = batch(store, who)
    return answer(
        store, lambda: decide(store, {"proposal_id": ids["habit"], "decision": "reject", "reason": "Not now."})
    )


@case
def rejected_a_node_that_a_link_builds_on(store, who):
    ids = batch(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": ids["step"], "decision": "reject"}))


# ---------------------------------------------------------------- a confirmation while the part is not yet kept: it becomes a draft
@case
def confirmed_with_the_persons_words_becomes_a_draft(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["step"], reason="I want the survey done before the season."))


@case
def confirmed_with_the_suggested_words_becomes_a_draft(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["habit"], use_suggested_reason=True))


@case
def confirmed_a_link_before_its_node_becomes_a_draft(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["link"], reason="The survey is what starts it."))


@case
def confirmed_a_node_rewrites_the_link_that_names_it(store, who):
    ids = batch(store, who)
    return answer(store, lambda: confirm(store, ids["step"], use_suggested_reason=True))


@case
def confirmed_the_link_after_its_node(store, who):
    ids = batch(store, who)
    confirm(store, ids["step"], use_suggested_reason=True)
    return answer(store, lambda: confirm(store, ids["link"], use_suggested_reason=True))


@case
def confirmed_a_candidate_for_the_related_goals_becomes_a_draft(store, who):
    pid = candidate(store, who)
    return answer(store, lambda: confirm(store, pid, reason="I would like that."))


@case
def confirmed_again_with_the_same_key_replays(store, who):
    ids = batch(store, who)
    decide(
        store,
        {"proposal_id": ids["step"], "decision": "confirm", "use_suggested_reason": True, "idempotency_key": "again"},
        key=False,
    )
    return answer(
        store,
        lambda: decide(
            store,
            {
                "proposal_id": ids["step"],
                "decision": "confirm",
                "use_suggested_reason": True,
                "idempotency_key": "again",
            },
            key=False,
        ),
    )


# ---------------------------------------------------------------- a confirmation once the part is kept: it reaches the grid
@case
def confirmed_a_habit_in_a_kept_part_makes_the_habit(store, who):
    ids = batch(store, who)
    kept(store, f"block:{PARENT}")
    return answer(store, lambda: confirm(store, ids["habit"], use_suggested_reason=True))


@case
def confirmed_a_step_in_a_kept_part_makes_the_step(store, who):
    ids = batch(store, who)
    kept(store, f"block:{PARENT}")
    return answer(store, lambda: confirm(store, ids["step"], reason="In my words.", fields={"important": True}))


@case
def refused_a_link_that_names_a_proposal_in_a_kept_part(store, who):
    ids = batch(store, who)
    kept(store, f"block:{PARENT}")
    return answer(store, lambda: confirm(store, ids["link"], use_suggested_reason=True))


@case
def confirmed_a_link_after_its_node_in_a_kept_part(store, who):
    ids = batch(store, who)
    kept(store, f"block:{PARENT}")
    confirm(store, ids["step"], use_suggested_reason=True)
    return answer(store, lambda: confirm(store, ids["link"], use_suggested_reason=True))


@case
def confirmed_a_link_between_stored_nodes_in_a_kept_part(store, who):
    pid = stored_link(store, who, position=1)
    kept(store, f"block:{PARENT}")
    return answer(store, lambda: confirm(store, pid, use_suggested_reason=True))


@case
def refused_a_link_into_a_taken_place_in_a_kept_part(store, who):
    pid = stored_link(store, who, position=1)
    store.query(
        "MATCH (a:Node {id:'h-parked'}), (b:Node {id:'g-c'}) CREATE (a)-[:SUPPORTS {id:'l-held', position:1, reason:'x', rank:1}]->(b)"
    )
    kept(store, f"block:{PARENT}")
    return answer(store, lambda: confirm(store, pid, use_suggested_reason=True))


@case
def refused_a_candidate_with_no_parent_chosen(store, who):
    pid = candidate(store, who)
    kept(store, "morning-1")
    return answer(store, lambda: confirm(store, pid, reason="I would like that."))


@case
def refused_a_candidate_under_a_node_that_is_not_a_goal(store, who):
    pid = candidate(store, who)
    kept(store, "morning-1")
    return answer(
        store,
        lambda: confirm(
            store, pid, reason="I would like that.", parent_id="h-both", fields={"test_of_done": "I have sailed more."}
        ),
    )


@case
def refused_a_candidate_goal_with_no_test_of_done(store, who):
    pid = candidate(store, who)
    kept(store, "morning-1")
    return answer(store, lambda: confirm(store, pid, reason="I would like that.", parent_id="g-a"))


@case
def confirmed_a_candidate_with_its_parent_chosen(store, who):
    pid = candidate(store, who)
    kept(store, "morning-1")
    return answer(
        store,
        lambda: confirm(
            store, pid, reason="I would like that.", parent_id="g-a", fields={"test_of_done": "I have sailed more."}
        ),
    )


# ---------------------------------------------------------------- a proposal for one empty square: it reaches the grid at once
@case
def confirmed_a_square_step_with_the_suggested_words(store, who):
    pid = square(store, who, position=2)
    return answer(store, lambda: confirm(store, pid, use_suggested_reason=True))


@case
def confirmed_a_square_step_with_the_persons_words(store, who):
    pid = square(store, who, position=2)
    return answer(store, lambda: confirm(store, pid, reason="My own reason."))


@case
def confirmed_a_square_habit(store, who):
    pid = square(store, who, position=2, type="Habit", title="Stretch")
    return answer(store, lambda: confirm(store, pid, reason="It keeps me going."))


@case
def refused_a_square_into_a_taken_place(store, who):
    pid = square(store, who, position=1)
    return answer(store, lambda: confirm(store, pid, reason="My own reason."))


@case
def refused_a_square_quest_with_no_result(store, who):
    pid = square(store, who, position=4, type="Quest", title="Sell the boat")
    return answer(store, lambda: confirm(store, pid, reason="My own reason."))


@case
def refused_a_square_milestone_with_no_date(store, who):
    pid = square(store, who, position=4, type="Milestone", title="Survey done", test_of_done="It is signed.")
    return answer(store, lambda: confirm(store, pid, reason="My own reason."))


@case
def confirmed_a_square_quest_with_its_result(store, who):
    pid = square(store, who, position=4, type="Quest", title="Sell the boat", result="The boat is sold.")
    return answer(store, lambda: confirm(store, pid, reason="My own reason."))


@case
def refused_a_square_goal_with_no_test_of_done(store, who):
    pid = square(store, who, position=4, type="Goal", title="Sail more")
    return answer(store, lambda: confirm(store, pid, reason="My own reason."))


@case
def rejected_a_square_proposal(store, who):
    pid = square(store, who)
    return answer(store, lambda: decide(store, {"proposal_id": pid, "decision": "reject", "reason": "No."}))


def run(name, tmp_path):
    store, who = start(tmp_path)
    try:
        return normalise(CASES[name](store, who))
    finally:
        store.close()


def record_all():
    import pathlib
    import tempfile

    out = {}
    for name in CASES:
        with tempfile.TemporaryDirectory() as d:
            out[name] = run(name, pathlib.Path(d))
    return out


def rules_of_the_function():
    return rules_in(mod("ops.proposals").decide_proposal) | rules_in(
        mod("ops.proposals")._confirm_into_the_grid, mod("ops.proposals")._edit_waiting
    )


# BEGIN RECORDED
EXPECTED = {
    "refused_who_or_when_in_the_body": {
        "refused": {"code": "invalid", "rule": "the_caller_never_sets_who_or_when", "path": "actor"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_unknown_field": {
        "refused": {"code": "invalid", "rule": "an_unknown_field_is_refused", "path": "colour"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_no_key": {
        "refused": {"code": "invalid", "rule": "a_command_needs_an_idempotency_key", "path": "idempotency_key"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_by_an_agent": {
        "refused": {"code": "refused", "rule": "deciding_a_proposal_happens_in_the_app", "path": "decision"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_by_the_person_on_the_command_line": {
        "refused": {"code": "refused", "rule": "deciding_a_proposal_happens_in_the_app", "path": "decision"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_by_the_person_through_an_ai": {
        "refused": {"code": "refused", "rule": "deciding_a_proposal_happens_in_the_app", "path": "decision"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_proposal_id_missing": {
        "refused": {"code": "invalid", "rule": "proposal_id_is_needed", "path": "proposal_id"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_proposal_id_blank": {
        "refused": {"code": "invalid", "rule": "proposal_id_is_needed", "path": "proposal_id"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_decision_unknown": {
        "refused": {"code": "invalid", "rule": "a_decision_is_confirm_or_reject", "path": "decision"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_decision_missing": {
        "refused": {"code": "invalid", "rule": "a_decision_is_confirm_or_reject", "path": "decision"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_fields_is_empty": {
        "refused": {"code": "invalid", "rule": "fields_are_a_list_of_names_and_values", "path": "fields"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_fields_is_a_list": {
        "refused": {"code": "invalid", "rule": "fields_are_a_list_of_names_and_values", "path": "fields"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_parent_id_is_blank": {
        "refused": {"code": "invalid", "rule": "parent_id_is_an_id", "path": "parent_id"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_parent_id_is_a_number": {
        "refused": {"code": "invalid", "rule": "parent_id_is_an_id", "path": "parent_id"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_an_edit_names_nothing": {
        "refused": {"code": "invalid", "rule": "an_edit_names_what_to_change", "path": "fields"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_reason_is_not_text": {
        "refused": {"code": "invalid", "rule": "reason_is_text", "path": "reason"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_use_suggested_reason_is_not_true_or_false": {
        "refused": {"code": "invalid", "rule": "use_suggested_reason_is_true_or_false", "path": "use_suggested_reason"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_both_the_suggested_words_and_typed_ones": {
        "refused": {"code": "invalid", "rule": "one_reason_not_two", "path": "reason"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_a_confirmation_with_no_reason": {
        "refused": {"code": "invalid", "rule": "a_confirmation_needs_a_reason", "path": "reason"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_a_confirmation_with_a_blank_reason": {
        "refused": {"code": "invalid", "rule": "a_confirmation_needs_a_reason", "path": "reason"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_a_confirmation_with_the_suggestion_switched_off": {
        "refused": {"code": "invalid", "rule": "a_confirmation_needs_a_reason", "path": "reason"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_no_such_proposal": {
        "refused": {"code": "not_found", "rule": "no_such_proposal", "path": "proposal_id"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_a_confirmed_proposal_is_decided": {
        "refused": {"code": "refused", "rule": "this_proposal_is_already_decided", "path": "proposal_id"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "draft:g-b|5.2|<id1>",
                    "reason": "The sale cannot go ahead without it.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "draft:g-b|5.2|<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [
                {
                    "key": "g-b|5.2|<id1>",
                    "reason": "The sale cannot go ahead without it.",
                    "reason_source": "suggested:agent:chatgpt",
                }
            ],
            "events": 52,
        },
    },
    "refused_a_rejected_proposal_is_decided": {
        "refused": {"code": "refused", "rule": "this_proposal_is_already_decided", "path": "proposal_id"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "rejected",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "depends_on_rejected",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 52,
        },
    },
    "refused_an_edit_of_a_decided_proposal": {
        "refused": {"code": "refused", "rule": "this_proposal_is_already_decided", "path": "proposal_id"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "rejected",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "depends_on_rejected",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 52,
        },
    },
    "refused_no_suggested_words_to_use": {
        "refused": {"code": "refused", "rule": "there_are_no_words_to_use", "path": "use_suggested_reason"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 2, "title": "Book it", "type": "Step"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 49,
        },
    },
    "refused_the_same_key_for_another_command": {
        "refused": {"code": "refused", "rule": "this_key_was_used_for_another_command", "path": "idempotency_key"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "rejected",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "depends_on_rejected",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 52,
        },
    },
    "refused_a_centre_that_does_not_exist": {
        "refused": {"code": "not_found", "rule": "no_such_node", "path": "centre"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "edited_the_title_of_a_node_proposal": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "proposal_id": "<id1>", "status": "waiting", "undoable": True},
            "events": [{"id": "<id2>", "seq": 52, "kind": "changed"}],
            "undo": {"operation": "reverse_event", "event_id": "<id2>"},
            "patch": {"base_seq": 51, "nodes": [], "cells": [], "header": {}},
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey and the lift", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 52,
        },
    },
    "refused_an_edit_of_a_field_the_proposal_does_not_carry": {
        "refused": {"code": "invalid", "rule": "an_unknown_field_is_refused", "path": "fields.colour"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_an_edit_that_empties_the_title": {
        "refused": {"code": "invalid", "rule": "a_title_is_not_empty", "path": "fields.title"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "edited_the_position_of_a_link_proposal": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "proposal_id": "<id1>", "status": "waiting", "undoable": True},
            "events": [{"id": "<id2>", "seq": 50, "kind": "changed"}],
            "undo": {"operation": "reverse_event", "event_id": "<id2>"},
            "patch": {"base_seq": 49, "nodes": [], "cells": [], "header": {}},
            "seq": 50,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "h-b-only", "position": 3, "to": "g-c", "type": "SUPPORTS"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
        },
    },
    "refused_an_edit_of_a_link_proposal_that_names_a_title": {
        "refused": {"code": "invalid", "rule": "an_unknown_field_is_refused", "path": "fields.title"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "h-b-only", "position": 1, "to": "g-c", "type": "SUPPORTS"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 49,
        },
    },
    "refused_an_edit_of_a_link_position_out_of_range": {
        "refused": {"code": "invalid", "rule": "a_position_is_1_to_8", "path": "fields.position"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "h-b-only", "position": 1, "to": "g-c", "type": "SUPPORTS"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 49,
        },
    },
    "edited_the_position_of_a_square_proposal": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "proposal_id": "<id1>", "status": "waiting", "undoable": True},
            "events": [{"id": "<id2>", "seq": 50, "kind": "changed"}],
            "undo": {"operation": "reverse_event", "event_id": "<id2>"},
            "patch": {"base_seq": 49, "nodes": [], "cells": [], "header": {}},
            "seq": 50,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Book it", "type": "Step"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
        },
    },
    "refused_an_edit_of_a_square_position_out_of_range": {
        "refused": {"code": "invalid", "rule": "a_position_is_1_to_8", "path": "fields.position"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 2, "title": "Book it", "type": "Step"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 49,
        },
    },
    "rejected_with_no_words": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "proposal_id": "<id1>", "status": "rejected", "undoable": True},
            "events": [{"id": "<id2>", "seq": 52, "kind": "proposal_rejected"}],
            "undo": {"operation": "reverse_event", "event_id": "<id2>"},
            "patch": {"base_seq": 51, "nodes": [], "cells": [], "header": {"proposals_waiting": 2}},
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "rejected",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 52,
        },
    },
    "rejected_with_the_persons_words": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "proposal_id": "<id1>", "status": "rejected", "undoable": True},
            "events": [{"id": "<id2>", "seq": 52, "kind": "proposal_rejected"}],
            "undo": {"operation": "reverse_event", "event_id": "<id2>"},
            "patch": {"base_seq": 51, "nodes": [], "cells": [], "header": {"proposals_waiting": 2}},
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "rejected",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": "Not now.",
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 52,
        },
    },
    "rejected_a_node_that_a_link_builds_on": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "proposal_id": "<id1>", "status": "rejected", "undoable": True},
            "events": [{"id": "<id2>", "seq": 52, "kind": "proposal_rejected"}],
            "undo": {"operation": "reverse_event", "event_id": "<id2>"},
            "patch": {"base_seq": 51, "nodes": [], "cells": [], "header": {"proposals_waiting": 1}},
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "rejected",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "depends_on_rejected",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 52,
        },
    },
    "confirmed_with_the_persons_words_becomes_a_draft": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "draft:g-b|5.2|<id1>",
            },
            "events": [{"id": "<id2>", "seq": 52, "kind": "proposal_confirmed"}],
            "undo": None,
            "patch": {
                "base_seq": 51,
                "nodes": [],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "centre",
                        "label": "First sitting · 1 of 6",
                        "drafts_waiting": [{"session": "block", "scope": "g-b", "count": 1}],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            }
                        ],
                    },
                    "proposals_waiting": 2,
                },
            },
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "draft:g-b|5.2|<id1>",
                    "reason": "I want the survey done before the season.",
                    "reason_source": "person",
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "draft:g-b|5.2|<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [
                {
                    "key": "g-b|5.2|<id1>",
                    "reason": "I want the survey done before the season.",
                    "reason_source": "person",
                }
            ],
            "events": 52,
        },
    },
    "confirmed_with_the_suggested_words_becomes_a_draft": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "draft:g-b|5.2|<id1>",
            },
            "events": [{"id": "<id2>", "seq": 52, "kind": "proposal_confirmed"}],
            "undo": None,
            "patch": {
                "base_seq": 51,
                "nodes": [],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "centre",
                        "label": "First sitting · 1 of 6",
                        "drafts_waiting": [{"session": "block", "scope": "g-b", "count": 1}],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            }
                        ],
                    },
                    "proposals_waiting": 2,
                },
            },
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "draft:g-b|5.2|<id2>",
                    "reason": "A small look finds a leak early.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [
                {
                    "key": "g-b|5.2|<id2>",
                    "reason": "A small look finds a leak early.",
                    "reason_source": "suggested:agent:chatgpt",
                }
            ],
            "events": 52,
        },
    },
    "confirmed_a_link_before_its_node_becomes_a_draft": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "draft:g-b|5.2|<id1>",
            },
            "events": [{"id": "<id2>", "seq": 52, "kind": "proposal_confirmed"}],
            "undo": None,
            "patch": {
                "base_seq": 51,
                "nodes": [],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "centre",
                        "label": "First sitting · 1 of 6",
                        "drafts_waiting": [{"session": "block", "scope": "g-b", "count": 1}],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            }
                        ],
                    },
                    "proposals_waiting": 2,
                },
            },
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "confirmed",
                    "result_id": "draft:g-b|5.2|<id3>",
                    "reason": "The survey is what starts it.",
                    "reason_source": "person",
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [{"key": "g-b|5.2|<id3>", "reason": "The survey is what starts it.", "reason_source": "person"}],
            "events": 52,
        },
    },
    "confirmed_a_node_rewrites_the_link_that_names_it": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "draft:g-b|5.2|<id1>",
            },
            "events": [{"id": "<id2>", "seq": 52, "kind": "proposal_confirmed"}],
            "undo": None,
            "patch": {
                "base_seq": 51,
                "nodes": [],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "centre",
                        "label": "First sitting · 1 of 6",
                        "drafts_waiting": [{"session": "block", "scope": "g-b", "count": 1}],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            }
                        ],
                    },
                    "proposals_waiting": 2,
                },
            },
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "draft:g-b|5.2|<id1>",
                    "reason": "The sale cannot go ahead without it.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "draft:g-b|5.2|<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [
                {
                    "key": "g-b|5.2|<id1>",
                    "reason": "The sale cannot go ahead without it.",
                    "reason_source": "suggested:agent:chatgpt",
                }
            ],
            "events": 52,
        },
    },
    "confirmed_the_link_after_its_node": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "draft:g-b|5.2|<id1>",
            },
            "events": [{"id": "<id2>", "seq": 53, "kind": "proposal_confirmed"}],
            "undo": None,
            "patch": {
                "base_seq": 52,
                "nodes": [],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "centre",
                        "label": "First sitting · 1 of 6",
                        "drafts_waiting": [{"session": "block", "scope": "g-b", "count": 2}],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            }
                        ],
                    },
                    "proposals_waiting": 1,
                },
            },
            "seq": 53,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "draft:g-b|5.2|<id1>",
                    "reason": "The sale cannot go ahead without it.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "confirmed",
                    "result_id": "draft:g-b|5.2|<id3>",
                    "reason": "The survey is what lets this goal move.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"from": "draft:g-b|5.2|<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [
                {
                    "key": "g-b|5.2|<id1>",
                    "reason": "The sale cannot go ahead without it.",
                    "reason_source": "suggested:agent:chatgpt",
                },
                {
                    "key": "g-b|5.2|<id3>",
                    "reason": "The survey is what lets this goal move.",
                    "reason_source": "suggested:agent:chatgpt",
                },
            ],
            "events": 53,
        },
    },
    "confirmed_a_candidate_for_the_related_goals_becomes_a_draft": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "draft:centre|3.1|<id1>",
            },
            "events": [{"id": "<id2>", "seq": 50, "kind": "proposal_confirmed"}],
            "undo": None,
            "patch": {
                "base_seq": 49,
                "nodes": [],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "centre",
                        "label": "First sitting · 1 of 6",
                        "drafts_waiting": [{"session": "morning-1", "scope": "centre", "count": 1}],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            }
                        ],
                    },
                    "proposals_waiting": 0,
                },
            },
            "seq": 50,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "draft:centre|3.1|<id1>",
                    "reason": "I would like that.",
                    "reason_source": "person",
                    "decision_reason": None,
                    "payload_json": '{"title": "Sail more", "type": "Goal"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [{"key": "centre|3.1|<id1>", "reason": "I would like that.", "reason_source": "person"}],
            "events": 50,
        },
    },
    "confirmed_again_with_the_same_key_replays": {
        "returned": {
            "ok": True,
            "result": {"replayed": True},
            "events": [{"id": "<id1>", "seq": 52, "kind": "proposal_confirmed"}],
            "undo": None,
            "patch": {"base_seq": 52, "nodes": [], "cells": [], "header": {}},
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "draft:g-b|5.2|<id1>",
                    "reason": "The sale cannot go ahead without it.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "draft:g-b|5.2|<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [
                {
                    "key": "g-b|5.2|<id1>",
                    "reason": "The sale cannot go ahead without it.",
                    "reason_source": "suggested:agent:chatgpt",
                }
            ],
            "events": 52,
        },
    },
    "confirmed_a_habit_in_a_kept_part_makes_the_habit": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "<id2>",
                "undoable": True,
            },
            "events": [
                {"id": "<id3>", "seq": 53, "kind": "proposal_confirmed"},
                {"id": "<id4>", "seq": 52, "kind": "changed"},
            ],
            "undo": {"operation": "reverse_event", "event_id": "<id3>"},
            "patch": {"base_seq": 51, "nodes": [], "cells": [], "header": {"proposals_waiting": 2}},
            "seq": 53,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "<id3>",
                    "reason": "A small look finds a leak early.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id4>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 26,
            "live_links": 22,
            "drafts": [],
            "events": 53,
        },
    },
    "confirmed_a_step_in_a_kept_part_makes_the_step": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "<id2>",
                "undoable": True,
            },
            "events": [
                {"id": "<id3>", "seq": 53, "kind": "proposal_confirmed"},
                {"id": "<id4>", "seq": 52, "kind": "changed"},
            ],
            "undo": {"operation": "reverse_event", "event_id": "<id3>"},
            "patch": {"base_seq": 51, "nodes": [], "cells": [], "header": {"proposals_waiting": 2}},
            "seq": 53,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "<id2>",
                    "reason": "In my words.",
                    "reason_source": "person",
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id4>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "<id2>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 26,
            "live_links": 22,
            "drafts": [],
            "events": 53,
        },
    },
    "refused_a_link_that_names_a_proposal_in_a_kept_part": {
        "refused": {"code": "refused", "rule": "confirm_the_node_first", "path": "proposal_id"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id2>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "proposal:<id1>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "confirmed_a_link_after_its_node_in_a_kept_part": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "<id2>",
                "undoable": True,
            },
            "events": [
                {"id": "<id3>", "seq": 55, "kind": "proposal_confirmed"},
                {"id": "<id4>", "seq": 54, "kind": "changed"},
            ],
            "undo": {"operation": "reverse_event", "event_id": "<id3>"},
            "patch": {
                "base_seq": 53,
                "nodes": [
                    {
                        "node_id": "<id5>",
                        "type": "step",
                        "state": "active",
                        "title": "Book the survey",
                        "owner": "person",
                        "icon": "check",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 54,
                        "label": "Book the survey, Step, 0 of 1 today",
                    }
                ],
                "cells": [{"cell": "2-6", "node_id": "<id5>"}],
                "header": {"proposals_waiting": 1},
            },
            "seq": 55,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "<id2>",
                    "reason": "The sale cannot go ahead without it.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"title": "Book the survey", "type": "Step"}',
                    "depends_on": None,
                },
                {
                    "id": "<id3>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
                {
                    "id": "<id4>",
                    "kind": "link",
                    "status": "confirmed",
                    "result_id": "<id5>",
                    "reason": "The survey is what lets this goal move.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"from": "<id2>", "position": 4, "to": "g-b", "type": "SUPPORTS"}',
                    "depends_on": ["<id1>"],
                },
            ],
            "nodes": 26,
            "live_links": 23,
            "drafts": [],
            "events": 55,
        },
    },
    "confirmed_a_link_between_stored_nodes_in_a_kept_part": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "<id2>",
                "undoable": True,
            },
            "events": [
                {"id": "<id3>", "seq": 51, "kind": "proposal_confirmed"},
                {"id": "<id4>", "seq": 50, "kind": "changed"},
            ],
            "undo": {"operation": "reverse_event", "event_id": "<id3>"},
            "patch": {
                "base_seq": 49,
                "nodes": [
                    {
                        "node_id": "h-b-only",
                        "type": "habit",
                        "state": "active",
                        "title": "h-b-only",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["done", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 50,
                        "label": "h-b-only, Habit, 0 of 1 today",
                    }
                ],
                "cells": [{"cell": "1-7", "node_id": "h-b-only"}],
                "header": {"proposals_waiting": 0},
            },
            "seq": 51,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "link",
                    "status": "confirmed",
                    "result_id": "<id2>",
                    "reason": "It helps.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"from": "h-b-only", "position": 1, "to": "g-c", "type": "SUPPORTS"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 23,
            "drafts": [],
            "events": 51,
        },
    },
    "refused_a_link_into_a_taken_place_in_a_kept_part": {
        "refused": {"code": "refused", "rule": "one_node_per_position_under_a_parent", "path": "position"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "link",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"from": "h-b-only", "position": 1, "to": "g-c", "type": "SUPPORTS"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 23,
            "drafts": [],
            "events": 49,
        },
    },
    "refused_a_candidate_with_no_parent_chosen": {
        "refused": {"code": "refused", "rule": "choose_the_parent_first", "path": "parent_id"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Sail more", "type": "Goal"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 49,
        },
    },
    "refused_a_candidate_under_a_node_that_is_not_a_goal": {
        "refused": {"code": "refused", "rule": "the_parent_is_a_goal", "path": "parent_id"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Sail more", "type": "Goal"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 49,
        },
    },
    "refused_a_candidate_goal_with_no_test_of_done": {
        "refused": {"code": "refused", "rule": "this_stays_a_draft_until_it_is_whole", "path": "fields"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"title": "Sail more", "type": "Goal"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 49,
        },
    },
    "confirmed_a_candidate_with_its_parent_chosen": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "<id2>",
                "undoable": True,
            },
            "events": [
                {"id": "<id3>", "seq": 52, "kind": "proposal_confirmed"},
                {"id": "<id4>", "seq": 50, "kind": "changed"},
                {"id": "<id5>", "seq": 51, "kind": "changed"},
            ],
            "undo": {"operation": "reverse_event", "event_id": "<id3>"},
            "patch": {
                "base_seq": 49,
                "nodes": [
                    {
                        "node_id": "<id2>",
                        "type": "goal",
                        "state": "goal",
                        "title": "Sail more",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 51,
                        "label": "Sail more, Goal",
                        "not_broken_down": True,
                    }
                ],
                "cells": [{"cell": "2-1", "node_id": "<id2>"}],
                "header": {"proposals_waiting": 0},
            },
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 3,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "<id2>",
                    "reason": "I would like that.",
                    "reason_source": "person",
                    "decision_reason": None,
                    "payload_json": '{"title": "Sail more", "type": "Goal"}',
                    "depends_on": None,
                }
            ],
            "nodes": 26,
            "live_links": 23,
            "drafts": [],
            "events": 52,
        },
    },
    "confirmed_a_square_step_with_the_suggested_words": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "<id2>",
                "undoable": True,
            },
            "events": [
                {"id": "<id3>", "seq": 52, "kind": "proposal_confirmed"},
                {"id": "<id4>", "seq": 50, "kind": "changed"},
                {"id": "<id5>", "seq": 51, "kind": "changed"},
            ],
            "undo": {"operation": "reverse_event", "event_id": "<id3>"},
            "patch": {
                "base_seq": 49,
                "nodes": [
                    {
                        "node_id": "<id2>",
                        "type": "step",
                        "state": "active",
                        "title": "Book it",
                        "owner": "person",
                        "icon": "check",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 51,
                        "label": "Book it, Step, 0 of 1 today",
                    }
                ],
                "cells": [{"cell": "1-5", "node_id": "<id2>"}],
                "header": {"proposals_waiting": 0},
            },
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 3,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "<id2>",
                    "reason": "It is the next thing.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 2, "title": "Book it", "type": "Step"}',
                    "depends_on": None,
                }
            ],
            "nodes": 26,
            "live_links": 23,
            "drafts": [],
            "events": 52,
        },
    },
    "confirmed_a_square_step_with_the_persons_words": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "<id2>",
                "undoable": True,
            },
            "events": [
                {"id": "<id3>", "seq": 52, "kind": "proposal_confirmed"},
                {"id": "<id4>", "seq": 50, "kind": "changed"},
                {"id": "<id5>", "seq": 51, "kind": "changed"},
            ],
            "undo": {"operation": "reverse_event", "event_id": "<id3>"},
            "patch": {
                "base_seq": 49,
                "nodes": [
                    {
                        "node_id": "<id2>",
                        "type": "step",
                        "state": "active",
                        "title": "Book it",
                        "owner": "person",
                        "icon": "check",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 51,
                        "label": "Book it, Step, 0 of 1 today",
                    }
                ],
                "cells": [{"cell": "1-5", "node_id": "<id2>"}],
                "header": {"proposals_waiting": 0},
            },
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 3,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "<id2>",
                    "reason": "My own reason.",
                    "reason_source": "person",
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 2, "title": "Book it", "type": "Step"}',
                    "depends_on": None,
                }
            ],
            "nodes": 26,
            "live_links": 23,
            "drafts": [],
            "events": 52,
        },
    },
    "confirmed_a_square_habit": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "<id2>",
                "undoable": True,
            },
            "events": [
                {"id": "<id3>", "seq": 52, "kind": "proposal_confirmed"},
                {"id": "<id4>", "seq": 50, "kind": "changed"},
                {"id": "<id5>", "seq": 51, "kind": "changed"},
            ],
            "undo": {"operation": "reverse_event", "event_id": "<id3>"},
            "patch": {
                "base_seq": 49,
                "nodes": [
                    {
                        "node_id": "<id2>",
                        "type": "habit",
                        "state": "active",
                        "title": "Stretch",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["done", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 51,
                        "label": "Stretch, Habit, 0 of 1 today",
                    }
                ],
                "cells": [{"cell": "1-5", "node_id": "<id2>"}],
                "header": {
                    "morning_strip": {
                        "yesterday_open": [
                            {"node_id": "h-b-only", "title": "h-b-only"},
                            {"node_id": "h-both", "title": "h-both"},
                            {"node_id": "h-count2", "title": "h-count2"},
                            {"node_id": "h-daily", "title": "h-daily"},
                            {"node_id": "h-slots", "title": "Read"},
                            {"node_id": "<id2>", "title": "Stretch"},
                        ],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": {"node_id": "h-slots", "title": "Read", "minimum": "One minute."},
                        "setup_theme": None,
                    },
                    "proposals_waiting": 0,
                },
            },
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 3,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "<id2>",
                    "reason": "It keeps me going.",
                    "reason_source": "person",
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 2, "title": "Stretch", "type": "Habit"}',
                    "depends_on": None,
                }
            ],
            "nodes": 26,
            "live_links": 23,
            "drafts": [],
            "events": 52,
        },
    },
    "refused_a_square_into_a_taken_place": {
        "refused": {"code": "refused", "rule": "one_node_per_position_under_a_parent", "path": "position"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 1, "title": "Book it", "type": "Step"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 49,
        },
    },
    "refused_a_square_quest_with_no_result": {
        "refused": {"code": "refused", "rule": "this_stays_a_draft_until_it_is_whole", "path": "fields"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Sell the boat", "type": "Quest"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 49,
        },
    },
    "refused_a_square_milestone_with_no_date": {
        "refused": {"code": "refused", "rule": "this_stays_a_draft_until_it_is_whole", "path": "fields"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 4, "test_of_done": '
                    '"It is signed.", "title": "Survey done", "type": '
                    '"Milestone"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 49,
        },
    },
    "confirmed_a_square_quest_with_its_result": {
        "returned": {
            "ok": True,
            "result": {
                "replayed": False,
                "proposal_id": "<id1>",
                "status": "confirmed",
                "result_id": "<id2>",
                "undoable": True,
            },
            "events": [
                {"id": "<id3>", "seq": 52, "kind": "proposal_confirmed"},
                {"id": "<id4>", "seq": 50, "kind": "changed"},
                {"id": "<id5>", "seq": 51, "kind": "changed"},
            ],
            "undo": {"operation": "reverse_event", "event_id": "<id3>"},
            "patch": {
                "base_seq": 49,
                "nodes": [
                    {
                        "node_id": "<id2>",
                        "type": "quest",
                        "state": "active",
                        "title": "Sell the boat",
                        "owner": "person",
                        "icon": "list-numbers",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["done", "mark_delivered", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 51,
                        "label": "Sell the boat, Quest, 0 of 1 today",
                    }
                ],
                "cells": [{"cell": "2-6", "node_id": "<id2>"}],
                "header": {"proposals_waiting": 0},
            },
            "seq": 52,
            "day": "2026-12-07",
        },
        "events_written": 3,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "confirmed",
                    "result_id": "<id2>",
                    "reason": "My own reason.",
                    "reason_source": "person",
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 4, "result": "The '
                    'boat is sold.", "title": "Sell the boat", "type": '
                    '"Quest"}',
                    "depends_on": None,
                }
            ],
            "nodes": 26,
            "live_links": 23,
            "drafts": [],
            "events": 52,
        },
    },
    "refused_a_square_goal_with_no_test_of_done": {
        "refused": {"code": "refused", "rule": "this_stays_a_draft_until_it_is_whole", "path": "fields"},
        "events_written": 0,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "waiting",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Sail more", "type": "Goal"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 49,
        },
    },
    "rejected_a_square_proposal": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "proposal_id": "<id1>", "status": "rejected", "undoable": True},
            "events": [{"id": "<id2>", "seq": 50, "kind": "proposal_rejected"}],
            "undo": {"operation": "reverse_event", "event_id": "<id2>"},
            "patch": {"base_seq": 49, "nodes": [], "cells": [], "header": {"proposals_waiting": 0}},
            "seq": 50,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "proposals": [
                {
                    "id": "<id1>",
                    "kind": "node",
                    "status": "rejected",
                    "result_id": None,
                    "reason": None,
                    "reason_source": None,
                    "decision_reason": "No.",
                    "payload_json": '{"parent_id": "g-b", "position": 2, "title": "Book it", "type": "Step"}',
                    "depends_on": None,
                }
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
        },
    },
}

RULES = [
    "a_confirmation_needs_a_reason",
    "a_decision_is_confirm_or_reject",
    "an_edit_names_what_to_change",
    "an_unknown_field_is_refused",
    "choose_the_parent_first",
    "confirm_the_node_first",
    "deciding_a_proposal_happens_in_the_app",
    "fields_are_a_list_of_names_and_values",
    "no_such_proposal",
    "one_reason_not_two",
    "parent_id_is_an_id",
    "proposal_id_is_needed",
    "reason_is_text",
    "the_parent_is_a_goal",
    "there_are_no_words_to_use",
    "this_proposal_is_already_decided",
    "this_stays_a_draft_until_it_is_whole",
    "use_suggested_reason_is_true_or_false",
]
# END RECORDED


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_answer_is_the_one_recorded(name, tmp_path):
    assert name in EXPECTED, "record the answers: uv run python tests/service/characterise_record.py decide_proposal"
    assert run(name, tmp_path) == EXPECTED[name]


def test_every_case_is_recorded_and_no_other():
    assert set(EXPECTED) == set(CASES)


def test_the_cases_hold_both_refusals_and_successes():
    refused = [n for n, a in EXPECTED.items() if "refused" in a]
    returned = [n for n, a in EXPECTED.items() if "returned" in a]
    assert len(refused) >= 25 and len(returned) >= 20
    assert all(EXPECTED[n]["events_written"] == 0 for n in refused), "a refusal writes nothing"
    assert all(EXPECTED[n]["events_written"] >= 1 for n in returned if not n.endswith("replays"))


def test_every_refusal_the_function_can_name_is_reached_by_a_case():
    assert RULES, "record the answers first"
    assert unreached(RULES, rules_answered(EXPECTED), UNREACHED) == set()
