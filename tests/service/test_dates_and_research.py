"""Step 15d1: a passed date gets its one calm question, a research Step its yes or no, and both answers can be undone. Written by the tester; the builder never edits tests/.

Acceptance check of the node: `answer_date_question` redate sets the date and `date_question_for`; undoing `answer_research` removes `decision_answer` and keeps
`date_question_for` (B5). Architecture 8.2 rows `answer_date_question` and `answer_research`, AD-21, 8.4, Appendix C B5; Story 10.4. The names (operations, fields) are in the
docstring of support_dates_and_research.py. Each refusal sits beside its allowed twin and checks the event count and `Meta.seq` before and after. "derived" marks the tester's own reading.

Spec wording tested:
    8.2 `answer_date_question`: "node id, `change_plan`, `redate` with reason and date, `shrink`, `drop`, or `rethink` (centre only)" -> "patch; sets `date_question_for`";
        refused "already answered for this date".
    8.2 `answer_research`: "sets `decision_answer` and records the Step `done` (op `answer_research`), one transaction"; refused "not a research Step (no `decision`); already answered".
    B5: "reversing the `done` that has `op: answer_research` writes `undone` with a REVERSES link. In the same transaction it removes `decision_answer`. `date_question_for` stays,
        so the time-up question is not shown again, and `answer_research` is accepted on that Step again."
    8.4: "`changed` ... a `changed` event restoring `before_json`".  Story 10.4: "`Drop`: the Milestone is archived"; "does not ask again, because the page called `note_shown(date_question)`".
"""

import pytest
from support_dates_and_research import (
    NEW_DATE,
    REASON,
    date_answer,
    events_with_op,
    open_research,
    redate,
    research_answer,
)
from support_note_shown import day_text, note, props, refused_somehow, stored_event
from support_readiness_and_acknowledge import AGENT, reverse_by_person
from support_record_and_patch import CLOCK_MON, ORIGIN, counts, good, new_key


@pytest.fixture
def store(tmp_path):
    s = open_research(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


# ================================================================ answer_date_question: refusals first, each beside its twin
def test_a_redate_without_a_reason_is_refused_beside_the_one_with_a_reason(mon, store):
    before = counts(store)
    for reason in (None, "", "   "):
        more = {} if reason is None else {"reason": reason}
        refused_somehow(date_answer(mon, "m-late", "redate", date=NEW_DATE, **more))
    assert counts(store) == before and day_text(props(store, "m-late")["target_date"]) == "2026-12-01"
    good(redate(mon, "m-late"))


def test_a_redate_without_a_date_or_with_one_that_is_not_a_date_is_refused(mon, store):
    before = counts(store)
    for date in (None, "", "tomorrow", "2026-13-40"):
        more = {} if date is None else {"date": date}
        refused_somehow(date_answer(mon, "m-late", "redate", reason=REASON, **more))
    assert counts(store) == before and props(store, "m-late").get("date_question_for") is None
    good(redate(mon, "m-late"))


def test_an_unknown_or_missing_answer_is_refused_beside_the_four_known_ones(mon, store):
    before = counts(store)
    refused_somehow(date_answer(mon, "m-late", "forget_it"), statuses=(422,))
    refused_somehow(date_answer(mon, "m-late", ""), statuses=(422,))
    r = mon.post(
        "/api/ops/answer_date_question",
        json={"node_id": "m-late", "idempotency_key": new_key()},
        headers={"Origin": ORIGIN},
    )
    refused_somehow(r, statuses=(422,))
    assert counts(store) == before
    good(date_answer(mon, "m-late", "change_plan"))


def test_rethink_is_for_the_centre_goal_only(mon, store):
    """8.2: `rethink` (centre only). Refused on a Milestone, beside `change_plan` on the same kind of node."""
    before = counts(store)
    refused_somehow(date_answer(mon, "m-late", "rethink"))
    assert counts(store) == before and props(store, "m-late").get("date_question_for") is None
    good(date_answer(mon, "m-late", "change_plan"))


def test_a_node_with_no_date_has_no_question_to_answer(mon, store):
    """derived: the question is about a passed date; a Goal and a Habit here carry none (note_shown refuses the same)."""
    before = counts(store)
    refused_somehow(date_answer(mon, "g-a", "change_plan"))
    refused_somehow(date_answer(mon, "h-o1", "change_plan"))
    assert counts(store) == before
    good(date_answer(mon, "m-late", "change_plan"))


def test_a_question_already_answered_for_this_date_is_refused_and_the_other_milestone_is_independent(mon, store):
    good(date_answer(mon, "m-late", "change_plan"))
    before = counts(store)
    for answer in ("change_plan", "shrink", "drop"):
        refused_somehow(date_answer(mon, "m-late", answer))
    refused_somehow(redate(mon, "m-late"))
    assert counts(store) == before and day_text(props(store, "m-late")["target_date"]) == "2026-12-01"
    assert props(store, "m-late").get("archived_at") is None
    good(redate(mon, "m-late2"))  # the twin: another Milestone, its own date


def test_an_agent_cannot_answer_a_date_question_but_the_person_can(mon, store):
    """derived (8.2 surface W only; Story 10.2/10.4: the questions are the person's)."""
    before = counts(store)
    refused_somehow(date_answer(mon, "m-late", "change_plan", origin=None, headers=AGENT), statuses=(409,))
    assert counts(store) == before and props(store, "m-late").get("date_question_for") is None
    good(date_answer(mon, "m-late", "change_plan"))


def test_an_unknown_field_is_refused_in_a_date_answer(mon, store):
    """derived (the shared body check): the caller names no actor, no day."""
    before = counts(store)
    refused_somehow(date_answer(mon, "m-late", "change_plan", actor="person"), statuses=(422,))
    refused_somehow(date_answer(mon, "m-late", "change_plan", day="2026-12-07"), statuses=(422,))
    assert counts(store) == before
    good(date_answer(mon, "m-late", "change_plan"))


# ================================================================ answer_date_question: what it writes
def test_a_redate_sets_the_new_date_and_marks_the_question_answered_in_one_changed_event(mon, store):
    before = counts(store)
    body = good(redate(mon, "m-late"))
    assert counts(store) == (before[0] + 1, before[1] + 1), "one transaction, one event"
    assert day_text(props(store, "m-late")["target_date"]) == NEW_DATE
    assert day_text(props(store, "m-late")["date_question_for"]) == "2026-12-01", (
        "the mark is the passed date the question was asked for"
    )
    (listed,) = body["events"]
    event = stored_event(store, listed["id"])
    assert (event["kind"], event["op"], event["actor"], event["via"]) == (
        "changed",
        "answer_date_question",
        "person",
        "web",
    )
    (written,) = events_with_op(store, "answer_date_question")
    assert REASON in f"{written['note'] or ''}{written['after_json'] or ''}", "the reason is kept with the event"
    assert (
        props(store, "m-late2")["target_date"] is not None and props(store, "m-late2").get("date_question_for") is None
    )


@pytest.mark.parametrize("answer", ["change_plan", "shrink"])
def test_change_plan_and_shrink_mark_the_question_answered_and_move_no_date(mon, store, answer):
    body = good(date_answer(mon, "m-late", answer))
    assert len(body["events"]) == 1 and events_with_op(store, "answer_date_question")[0]["kind"] == "changed"
    assert day_text(props(store, "m-late")["date_question_for"]) == "2026-12-01"
    assert day_text(props(store, "m-late")["target_date"]) == "2026-12-01"
    assert props(store, "m-late").get("archived_at") is None


def test_a_drop_archives_the_milestone_and_marks_the_question_answered(mon, store):
    good(date_answer(mon, "m-late", "drop"))
    assert props(store, "m-late").get("archived_at") is not None
    assert day_text(props(store, "m-late")["date_question_for"]) == "2026-12-01"
    assert props(store, "m-late2").get("archived_at") is None


def test_an_answered_question_is_not_asked_again_so_the_page_noting_it_writes_nothing(mon, store):
    """AD-21: "`answer_date_question` and `answer_research` also set the mark"; a call that sets nothing new writes nothing."""
    good(date_answer(mon, "m-late", "change_plan"))
    before = counts(store)
    assert good(note(mon, "date_question", ["m-late"]))["events"] == [] and counts(store) == before
    assert len(good(note(mon, "date_question", ["m-late2"]))["events"]) == 1  # the twin: the other one was never asked


# ================================================================ answer_date_question: undo
def test_undoing_a_redate_puts_the_date_back(mon, store):
    body = good(redate(mon, "m-late"))
    assert body["undo"]["operation"] == "reverse_event" and body["undo"]["event_id"] == body["events"][0]["id"]
    good(reverse_by_person(mon, body["undo"]["event_id"]))
    assert day_text(props(store, "m-late")["target_date"]) == "2026-12-01"
    assert (
        store.query(
            "MATCH (:Event {kind:'undone'})-[:REVERSES]->(e:Event {id:$id}) RETURN count(e) AS n",
            {"id": body["undo"]["event_id"]},
        )[0]["n"]
        == 1
    )


def test_undoing_a_drop_brings_the_milestone_back(mon, store):
    body = good(date_answer(mon, "m-late", "drop"))
    assert props(store, "m-late").get("archived_at") is not None
    good(reverse_by_person(mon, body["undo"]["event_id"]))
    assert props(store, "m-late").get("archived_at") is None
    assert props(store, "m-late2").get("archived_at") is None


def test_an_undo_cannot_be_undone_and_an_answer_undone_twice_is_refused(mon, store):
    body = good(redate(mon, "m-late"))
    undone = good(reverse_by_person(mon, body["undo"]["event_id"]))
    before = counts(store)
    refused_somehow(reverse_by_person(mon, undone["events"][0]["id"]))  # an undo is not undone
    refused_somehow(reverse_by_person(mon, body["undo"]["event_id"]))  # already undone
    assert counts(store) == before


# ================================================================ answer_research: refusals first, each beside its twin
def test_a_step_without_a_decision_or_a_node_that_is_not_a_step_is_refused_beside_a_research_step(mon, store):
    before = counts(store)
    refused_somehow(research_answer(mon, "s-plain", "yes"))
    refused_somehow(research_answer(mon, "m-late", "yes"))
    refused_somehow(research_answer(mon, "h-o1", "no"))
    assert counts(store) == before and props(store, "s-plain").get("decision_answer") is None
    good(research_answer(mon, "s-research", "yes"))


def test_an_answer_that_is_not_yes_or_no_is_refused_beside_both_of_them(mon, store):
    before = counts(store)
    for answer in ("maybe", "", "Yes", "true"):
        refused_somehow(research_answer(mon, "s-research", answer), statuses=(422,))
    assert counts(store) == before and props(store, "s-research").get("decision_answer") is None
    good(research_answer(mon, "s-research", "no"))
    good(research_answer(mon, "s-research-b", "yes"))


def test_a_step_already_answered_is_refused_and_keeps_its_first_answer(mon, store):
    good(research_answer(mon, "s-research", "yes"))
    before = counts(store)
    refused_somehow(research_answer(mon, "s-research", "no"))
    refused_somehow(research_answer(mon, "s-research", "yes"))
    assert counts(store) == before and props(store, "s-research")["decision_answer"] == "yes"
    good(research_answer(mon, "s-research-b", "no"))  # the twin: another research Step


def test_an_agent_cannot_answer_a_research_step_but_the_person_can(mon, store):
    """derived (8.2 surface W only): the yes or no is the person's decision (decision 45)."""
    before = counts(store)
    refused_somehow(research_answer(mon, "s-research", "yes", origin=None, headers=AGENT), statuses=(409,))
    assert counts(store) == before and props(store, "s-research").get("decision_answer") is None
    good(research_answer(mon, "s-research", "yes"))


# ================================================================ answer_research: what it writes
def test_an_answer_stores_the_decision_marks_the_question_and_records_the_step_done_in_one_event(mon, store):
    before = counts(store)
    body = good(research_answer(mon, "s-research", "yes", note="It is worth a month."))
    assert counts(store) == (before[0] + 1, before[1] + 1), "one transaction, one event: the done"
    assert props(store, "s-research")["decision_answer"] == "yes"
    assert day_text(props(store, "s-research")["date_question_for"]) == "2026-12-03", (
        "the mark is the due date the question was asked for"
    )
    (listed,) = body["events"]
    event = stored_event(store, listed["id"])
    assert (event["kind"], event["op"], event["actor"], event["via"]) == ("done", "answer_research", "person", "web")
    (written,) = events_with_op(store, "answer_research")
    assert (written["node"], written["id"]) == ("s-research", listed["id"])
    assert props(store, "s-research-b").get("decision_answer") is None


def test_a_no_is_stored_as_no(mon, store):
    good(research_answer(mon, "s-research-b", "no"))
    assert props(store, "s-research-b")["decision_answer"] == "no"


def test_an_answered_research_step_is_not_asked_again_so_the_page_noting_it_writes_nothing(mon, store):
    good(research_answer(mon, "s-research", "yes"))
    before = counts(store)
    assert good(note(mon, "research_question", ["s-research"]))["events"] == [] and counts(store) == before
    assert len(good(note(mon, "research_question", ["s-research-b"]))["events"]) == 1  # the twin: never asked


# ================================================================ B5: undoing the answer
def test_undoing_the_done_of_answer_research_removes_the_answer_and_keeps_the_mark(mon, store):
    """B5: `decision_answer` goes, `date_question_for` stays, `answer_research` is accepted again, and the time-up question is not asked again."""
    body = good(research_answer(mon, "s-research", "yes"))
    done_id = body["events"][0]["id"]
    assert body["undo"] == {"operation": "reverse_event", "event_id": done_id}
    good(reverse_by_person(mon, done_id))
    step = props(store, "s-research")
    assert step.get("decision_answer") is None, "the answer is removed in the same transaction as the undone event"
    assert day_text(step["date_question_for"]) == "2026-12-03", "the mark stays"
    assert (
        store.query(
            "MATCH (:Event {kind:'undone'})-[:REVERSES]->(e:Event {id:$id}) RETURN count(e) AS n", {"id": done_id}
        )[0]["n"]
        == 1
    )
    before = counts(store)
    assert (
        good(note(mon, "research_question", ["s-research"]))["events"] == [] and counts(store) == before
    )  # not asked again
    good(research_answer(mon, "s-research", "no"))  # accepted on that Step again
    assert props(store, "s-research")["decision_answer"] == "no"


def test_undoing_an_ordinary_done_leaves_a_decision_answer_alone_only_because_it_has_none(mon, store):
    """the twin of B5: a Done on another Step is undone as before (record_event, then reverse_event), and an answered research Step keeps its answer meanwhile."""
    good(research_answer(mon, "s-research", "yes"))
    plain = good(
        mon.post(
            "/api/ops/record_event",
            json={"kind": "done", "node_id": "s-plain", "idempotency_key": new_key()},
            headers={"Origin": ORIGIN},
        )
    )
    good(reverse_by_person(mon, plain["events"][0]["id"]))
    assert props(store, "s-research")["decision_answer"] == "yes"
    assert props(store, "s-plain").get("decision_answer") is None
