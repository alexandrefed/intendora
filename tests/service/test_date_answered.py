"""A date question that was SHOWN can still be ANSWERED (architecture AD-21 line 661, 8.2 `answer_date_question` "already answered for this date", Appendix C B5; Story 10.4). Written by the tester; the builder never edits tests/.

The bug it pins: `note_shown(date_question)` sets `date_question_for` to the node's target date (AD-21: the question is shown once, so it is not asked twice), and `answer_date_question` refuses when
`date_question_for` equals the target date, so every answer after the question was shown was refused. The mark of what was SHOWN and the fact of what was ANSWERED are two things: the rule is
"already ANSWERED for this date" (rule `this_question_is_already_answered_for_this_date`), never "already shown".

Pinned, with the real operations over the page door (the grid of support_dates_and_research: Milestones m-late 2026-12-01 and m-late2, research Steps s-research and s-research-b):
    * `note_shown(date_question)` then `answer_date_question` (change_plan, shrink, drop, redate) is accepted, and `date_question_for` stays the date the question was asked for;
    * a second answer for the same target date is refused with that rule, nothing written, beside the first that was accepted;
    * undoing the answer (`reverse_event`) allows a new answer for that date, and the date is still marked as shown, so the day does not ask again;
    * a redate to a new date asks again once the new date has passed (the mark still holds the old date), and that new question can be shown and answered;
    * the same for `answer_research` after `note_shown(research_question)` (these pass today: guards beside the date ones).
"""

import pytest
from support_dates_and_research import date_answer, open_research, redate, research_answer
from support_note_shown import day_text, note, props
from support_readiness_and_acknowledge import reverse_by_person
from support_record_and_patch import CLOCK_MON, ORIGIN, TZ, FixedClock, bad, counts, good

RULE = "this_question_is_already_answered_for_this_date"
LATER = FixedClock(2026, 12, 21, 10, 0, tzinfo=TZ)  # after the redated 2026-12-20


@pytest.fixture
def store(tmp_path):
    s = open_research(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def shown(c, node="m-late"):
    good(note(c, "date_question", [node]))


# ---------------------------------------------------------------- a shown question can be answered
@pytest.mark.parametrize("answer", ["change_plan", "shrink", "drop", "redate"])
def test_after_the_question_was_shown_every_kind_of_answer_is_accepted(mon, store, answer):
    shown(mon)
    assert day_text(props(store, "m-late")["date_question_for"]) == "2026-12-01"
    r = redate(mon, "m-late") if answer == "redate" else date_answer(mon, "m-late", answer)
    good(r)
    assert day_text(props(store, "m-late")["date_question_for"]) == "2026-12-01", (
        "the mark still says the question was asked for the passed date"
    )


def test_a_question_never_shown_can_be_answered_too(mon, store):  # noqa: ARG001
    """the twin: the answer does not need the page to have called `note_shown` first."""
    good(date_answer(mon, "m-late", "change_plan"))


def test_the_day_does_not_ask_again_after_the_note_and_the_note_writes_nothing_twice(mon, store):
    shown(mon)
    mark = props(store, "m-late")["date_question_for"]
    before = counts(store)
    assert good(note(mon, "date_question", ["m-late"]))["events"] == [] and counts(store) == before
    assert props(store, "m-late")["date_question_for"] == mark


# ---------------------------------------------------------------- answered once
def test_a_second_answer_for_the_same_date_is_refused_after_the_first_was_accepted(mon, store):
    shown(mon)
    good(date_answer(mon, "m-late", "change_plan"))
    before = counts(store)
    for answer in ("change_plan", "shrink"):
        bad(date_answer(mon, "m-late", answer), 409, RULE)
    bad(redate(mon, "m-late"), 409, RULE)
    assert counts(store) == before


def test_a_second_answer_is_refused_without_a_note_too(mon, store):  # noqa: ARG001
    """guard (green today): the rule already holds when the question was never shown."""
    good(date_answer(mon, "m-late", "change_plan"))
    bad(date_answer(mon, "m-late", "shrink"), 409, RULE)


# ---------------------------------------------------------------- undo
def test_undoing_the_answer_allows_a_new_answer_for_that_date_and_the_question_stays_shown(mon, store):
    shown(mon)
    first = good(date_answer(mon, "m-late", "change_plan"))
    good(reverse_by_person(mon, first["undo"]["event_id"]))
    assert day_text(props(store, "m-late")["date_question_for"]) == "2026-12-01", (
        "undoing the answer must not make the day ask again"
    )
    good(date_answer(mon, "m-late", "shrink"))
    bad(date_answer(mon, "m-late", "change_plan"), 409, RULE)


def test_undoing_a_redate_restores_the_date_and_a_new_answer_is_accepted(mon, store):
    shown(mon)
    first = good(redate(mon, "m-late"))
    good(reverse_by_person(mon, first["undo"]["event_id"]))
    assert day_text(props(store, "m-late")["target_date"]) == "2026-12-01"
    good(date_answer(mon, "m-late", "change_plan"))


# ---------------------------------------------------------------- a new date that passes asks again
def test_a_redated_milestone_asks_again_once_its_new_date_has_passed_and_that_question_is_answerable(client, store):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    shown(c)
    good(redate(c, "m-late", date="2026-12-20"))
    assert day_text(props(store, "m-late")["target_date"]) == "2026-12-20"
    assert day_text(props(store, "m-late")["date_question_for"]) == "2026-12-01", (
        "the mark holds the old date, so the new one is not yet marked as asked"
    )
    later = client(store, allowed_origins=[ORIGIN], clock=LATER)
    assert len(good(note(later, "date_question", ["m-late"]))["events"]) == 1, (
        "the new date's question is shown (the mark moves to it)"
    )
    assert day_text(props(store, "m-late")["date_question_for"]) == "2026-12-20"
    good(date_answer(later, "m-late", "change_plan"))
    bad(date_answer(later, "m-late", "shrink"), 409, RULE)


# ---------------------------------------------------------------- research Steps (guards: green today)
def test_after_the_research_question_was_shown_the_yes_or_no_is_accepted_once(mon, store):
    good(note(mon, "research_question", ["s-research"]))
    assert day_text(props(store, "s-research")["date_question_for"]) == "2026-12-03"
    good(research_answer(mon, "s-research", "yes"))
    assert props(store, "s-research")["decision_answer"] == "yes"
    bad(research_answer(mon, "s-research", "no"), 409, "this_research_step_is_already_answered")


def test_undoing_the_research_answer_allows_a_new_one_and_the_question_stays_shown(mon, store):
    good(note(mon, "research_question", ["s-research-b"]))
    first = good(research_answer(mon, "s-research-b", "yes"))
    good(reverse_by_person(mon, first["undo"]["event_id"]))
    assert props(store, "s-research-b").get("decision_answer") is None
    assert day_text(props(store, "s-research-b")["date_question_for"]) == "2026-12-04"
    good(research_answer(mon, "s-research-b", "no"))
    assert props(store, "s-research-b")["decision_answer"] == "no"
