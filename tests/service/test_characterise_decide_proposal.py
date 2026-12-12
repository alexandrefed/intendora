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
from support_store import connect_who, loaded_store

from conftest import mod

KEY = itertools.count(1)
WEB = {"actor": "person", "via": "web"}
CLI = {"actor": "person", "via": "cli"}
AGENT = {"actor": "agent:replay", "via": "cli"}
AI = {"actor": "agent:replay", "via": "ai:replay"}
PERSON_BY_AN_AI = {"actor": "person", "via": "ai:replay"}
UNREACHED = {
    "choose_the_parent_first": "only a candidate that waits for the related goals has it, and `propose` makes only one empty square now",
    "confirm_the_node_first": "only a link proposal has it, and `propose` makes only one empty square now",
    "the_parent_is_a_goal": "a square proposal names a parent that `propose` already checked; the candidate branch is gone",
}  # rule -> why no case can reach it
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
    """A Step (position 4) and a Habit (position 5) proposed for two empty squares of `g-b`. Returns {"step", "habit"}."""
    ops = mod("ops.proposals")
    step = ops.propose(
        store,
        {
            "parent_id": PARENT,
            "position": 4,
            "type": "Step",
            "title": "Book the survey",
            "reason": "The sale cannot go ahead without it.",
        },
        now=NOW_MON,
        **who.kw,
    )["result"]["proposals"][0]["id"]
    habit = ops.propose(
        store,
        {
            "parent_id": PARENT,
            "position": 5,
            "type": "Habit",
            "title": "Walk the hull once a week",
            "reason": "A small look finds a leak early.",
        },
        now=NOW_MON,
        **who.kw,
    )["result"]["proposals"][0]["id"]
    return {"step": step, "habit": habit}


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
    # GR32: a Goal here is a pillar and needs no test of done, so what this case protects (a thing that is reached is refused without its test of done) is pinned on a Milestone
    pid = square(store, who, position=4, type="Milestone", title="Sail more", target_date="2027-06-30")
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull '
                    'once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull once a '
                    'week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull once a week", '
                    '"type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull once a '
                    'week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": '
                    '"Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the '
                    'hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull '
                    'once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull once '
                    'a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull once a '
                    'week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull once a '
                    'week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull once a '
                    'week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull once a '
                    'week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull '
                    'once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull once '
                    'a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, '
                    '"title": "Walk the hull once a week", '
                    '"type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, '
                    '"title": "Walk the hull once a week", '
                    '"type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk '
                    'the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": '
                    '"Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, '
                    '"title": "Walk the hull once a '
                    'week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull once a '
                    'week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "result_id": "<id2>",
                    "reason": "The sale cannot go ahead without it.",
                    "reason_source": "suggested:agent:chatgpt",
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk '
                    'the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 26,
            "live_links": 23,
            "drafts": [],
            "events": 53,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk '
                    'the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk '
                    'the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk '
                    'the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the '
                    'hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
        },
    },
    "edited_the_title_of_a_node_proposal": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "proposal_id": "<id1>", "status": "waiting", "undoable": True},
            "events": [{"id": "<id2>", "seq": 51, "kind": "changed"}],
            "undo": {"operation": "reverse_event", "event_id": "<id2>"},
            "patch": {"base_seq": 50, "nodes": [], "cells": [], "header": {}},
            "seq": 51,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the '
                    'survey and the lift", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the '
                    'hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, '
                    '"title": "Walk the hull once a '
                    'week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk '
                    'the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 50,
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
            "events": [{"id": "<id2>", "seq": 51, "kind": "proposal_rejected"}],
            "undo": {"operation": "reverse_event", "event_id": "<id2>"},
            "patch": {"base_seq": 50, "nodes": [], "cells": [], "header": {"proposals_waiting": 1}},
            "seq": 51,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull once a '
                    'week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "rejected_with_the_persons_words": {
        "returned": {
            "ok": True,
            "result": {"replayed": False, "proposal_id": "<id1>", "status": "rejected", "undoable": True},
            "events": [{"id": "<id2>", "seq": 51, "kind": "proposal_rejected"}],
            "undo": {"operation": "reverse_event", "event_id": "<id2>"},
            "patch": {"base_seq": 50, "nodes": [], "cells": [], "header": {"proposals_waiting": 1}},
            "seq": 51,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": "Walk the hull '
                    'once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 25,
            "live_links": 22,
            "drafts": [],
            "events": 51,
        },
    },
    "confirmed_again_with_the_same_key_replays": {
        "returned": {
            "ok": True,
            "result": {"replayed": True},
            "events": [{"id": "<id1>", "seq": 53, "kind": "proposal_confirmed"}],
            "undo": None,
            "patch": {"base_seq": 53, "nodes": [], "cells": [], "header": {}},
            "seq": 53,
            "day": "2026-12-07",
        },
        "events_written": 0,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": '
                    '"Walk the hull once a week", "type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 26,
            "live_links": 23,
            "drafts": [],
            "events": 53,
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
                {"id": "<id4>", "seq": 51, "kind": "changed"},
                {"id": "<id5>", "seq": 52, "kind": "changed"},
            ],
            "undo": {"operation": "reverse_event", "event_id": "<id3>"},
            "patch": {
                "base_seq": 50,
                "nodes": [
                    {
                        "node_id": "<id2>",
                        "type": "habit",
                        "state": "active",
                        "title": "Walk the hull once a week",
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
                        "goal_kind": None,
                        "actions": ["done", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 52,
                        "label": "Walk the hull once a week, Habit, 0 of 1 today",
                        "day_order": 10,
                    }
                ],
                "cells": [{"cell": "3-6", "node_id": "<id2>"}],
                "header": {
                    "morning_strip": {
                        "yesterday_open": [
                            {"node_id": "h-b-only", "title": "h-b-only"},
                            {"node_id": "h-both", "title": "h-both"},
                            {"node_id": "h-count2", "title": "h-count2"},
                            {"node_id": "h-daily", "title": "h-daily"},
                            {"node_id": "h-slots", "title": "Read"},
                            {"node_id": "<id2>", "title": "Walk the hull once a week"},
                        ],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": {"node_id": "h-slots", "title": "Read", "minimum": "One minute."},
                    },
                    "proposals_waiting": 1,
                },
            },
            "seq": 53,
            "day": "2026-12-07",
        },
        "events_written": 3,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, '
                    '"title": "Walk the hull once a week", '
                    '"type": "Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 26,
            "live_links": 23,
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
                {"id": "<id4>", "seq": 51, "kind": "changed"},
                {"id": "<id5>", "seq": 52, "kind": "changed"},
            ],
            "undo": {"operation": "reverse_event", "event_id": "<id3>"},
            "patch": {
                "base_seq": 50,
                "nodes": [
                    {
                        "node_id": "<id2>",
                        "type": "step",
                        "state": "active",
                        "title": "Book the survey",
                        "owner": "person",
                        "icon": "check",
                        "image": None,
                        "priority": "i",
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
                        "goal_kind": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 52,
                        "label": "Book the survey, Step, 0 of 1 today",
                        "day_order": 4,
                    },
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
                        "goal_kind": None,
                        "actions": ["done", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "h-b-only, Habit, 0 of 1 today",
                        "day_order": 9,
                    },
                    {
                        "node_id": "h-both",
                        "type": "habit",
                        "state": "active",
                        "title": "h-both",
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
                        "goal_kind": None,
                        "actions": ["done", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "h-both, Habit, 0 of 1 today",
                        "day_order": 7,
                    },
                    {
                        "node_id": "h-monthly",
                        "type": "habit",
                        "state": "active",
                        "title": "h-monthly",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "u",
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
                        "goal_kind": None,
                        "actions": ["done", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "h-monthly, Habit, 0 of 1 today",
                        "day_order": 6,
                    },
                    {
                        "node_id": "h-weekdays",
                        "type": "habit",
                        "state": "active",
                        "title": "h-weekdays",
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
                        "goal_kind": None,
                        "actions": ["done", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "h-weekdays, Habit, 0 of 1 today",
                        "day_order": 8,
                    },
                    {
                        "node_id": "q-trip",
                        "type": "quest",
                        "state": "active",
                        "title": "q-trip",
                        "owner": "person",
                        "icon": "list-numbers",
                        "image": None,
                        "priority": "u",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": {"node_id": "s-trip1", "title": "Trip step 1"},
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "goal_kind": None,
                        "actions": ["done", "mark_delivered", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "q-trip, Quest, 0 of 1 today",
                        "day_order": 5,
                    },
                    {
                        "node_id": "s-placed",
                        "type": "step",
                        "state": "active",
                        "title": "s-placed",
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
                        "goal_kind": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "s-placed, Step, 0 of 1 today",
                        "day_order": 10,
                        "held": True,
                    },
                ],
                "cells": [{"cell": "2-6", "node_id": "<id2>"}],
                "header": {"proposals_waiting": 1},
            },
            "seq": 53,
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
                    "reason": "In my words.",
                    "reason_source": "person",
                    "decision_reason": None,
                    "payload_json": '{"parent_id": "g-b", "position": 4, "title": "Book the survey", "type": "Step"}',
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
                    "payload_json": '{"parent_id": "g-b", "position": 5, "title": '
                    '"Walk the hull once a week", "type": '
                    '"Habit"}',
                    "depends_on": None,
                },
            ],
            "nodes": 26,
            "live_links": 23,
            "drafts": [],
            "events": 53,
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
                        "goal_kind": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 51,
                        "label": "Book it, Step, 0 of 1 today",
                        "day_order": 10,
                        "held": True,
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
                        "goal_kind": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 51,
                        "label": "Book it, Step, 0 of 1 today",
                        "day_order": 10,
                        "held": True,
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
                        "goal_kind": None,
                        "actions": ["done", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 51,
                        "label": "Stretch, Habit, 0 of 1 today",
                        "day_order": 10,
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
                        "goal_kind": None,
                        "actions": ["done", "mark_delivered", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 51,
                        "label": "Sell the boat, Quest, 0 of 1 today",
                        "day_order": 10,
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
                    "payload_json": '{"parent_id": "g-b", "position": 4, '
                    '"target_date": "2027-06-30", "title": "Sail '
                    'more", "type": "Milestone"}',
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
    "deciding_a_proposal_happens_in_the_app",
    "fields_are_a_list_of_names_and_values",
    "no_such_proposal",
    "one_reason_not_two",
    "proposal_id_is_needed",
    "reason_is_text",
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
    assert len(refused) >= 25 and len(returned) >= 10
    assert all(EXPECTED[n]["events_written"] == 0 for n in refused), "a refusal writes nothing"
    assert all(EXPECTED[n]["events_written"] >= 1 for n in returned if not n.endswith("replays"))


def test_every_refusal_the_function_can_name_is_reached_by_a_case():
    assert RULES, "record the answers first"
    assert unreached(RULES, rules_answered(EXPECTED), UNREACHED) == set()
