"""Slice 5a: the shape of every answer, as machine checks. Written by the tester; the builder never edits tests/.

Pins the shape half of acceptance checks 52 and 53 (a `Not yet known` marker is accepted where the question takes it and
refused with its own rule where it does not) and the shapes table of the plan's section 3.

Names the builder must implement:

    intendora.content.shapes.check_value(question, value) -> None, or raises intendora.ops.Invalid with
        rule `a_draft_value_has_the_wrong_shape` (path `value`), `not_yet_known_is_not_an_answer_here` (path `value`)
        or, for 4.b1 only, `an_inside_goal_names_a_related_goal`
    intendora.content.shapes.value_shape(question) -> dict with a "type" key; "choices" for a choice, "fields" for an object

`question` is the question object of the script. Every shape is checked by question id, as the plan says, so a test builds
nothing but the question it names. A past date is accepted: the date check returns nothing for it, and 5c reports
`date_in_past` itself (the brief does not name another return, so no test pins one). A whole-value marker on 5.3 is not
pinned: its three fields take the marker one by one (ruling 5), and the tests pin that.
"""

import json
from pathlib import Path

import pytest

from conftest import ROOT, mod
from intendora.ops import Invalid

WRONG, NYK = "a_draft_value_has_the_wrong_shape", "not_yet_known_is_not_an_answer_here"
MARK = {"not_yet_known": True}
MAPPING = ROOT / "tests" / "fixtures" / "rehearsal-answers-v2-shapes.json"


def all_questions():
    c = mod("content")
    doc = c.load_script()
    found = {q["id"]: q for s in doc["sessions"] for q in c.questions(doc, s["id"])}
    found.update({q["id"]: q for q in doc["captures"]})  # L.0 belongs to no part
    return found


QUESTIONS = None


def Q(qid):  # noqa: N802
    global QUESTIONS
    if QUESTIONS is None:
        QUESTIONS = all_questions()
    return QUESTIONS[qid]


def ok(qid, value):
    assert mod("content.shapes").check_value(Q(qid), value) is None


def refuse(qid, value, rule=WRONG):
    with pytest.raises(Invalid) as seen:
        mod("content.shapes").check_value(Q(qid), value)
    assert seen.value.rule == rule, f"{qid} {value!r}: {seen.value.rule}"
    assert seen.value.path == "value"
    assert seen.value.message


# ---------------------------------------------------------------- texts and dates
def test_a_text_is_not_blank_and_at_most_2000_characters():
    ok("1.5", "I sailed a club boat twice.")
    ok("1.5", "x" * 2000)
    refuse("1.5", "x" * 2001)
    for blank in ("", "   ", "\n\t "):
        refuse("1.5", blank)
    for not_text in (5, True, None, ["a"], {"a": "b"}):
        refuse("1.5", not_text)


def test_a_date_is_year_month_day():
    ok("1.2", "2027-08-31")
    refuse("1.2", "31 August 2027")
    refuse("1.2", "2027-8-31")
    refuse("1.2", "2027-02-30")  # a day that does not exist
    refuse("1.2", "")
    refuse("1.2", 20270831)


def test_a_date_in_the_past_is_accepted():
    ok("1.2", "2020-01-01")
    ok("5.8b", "2019-12-31")


def test_the_no_goal_sentence_is_a_text_of_1_1():
    ok("1.1", "I do not have a goal yet")
    ok("1.1", "I want to sail the dinghy across the Sound.")
    refuse("1.1", " ")


# ---------------------------------------------------------------- the marker
def test_the_marker_is_accepted_where_the_question_takes_it_and_refused_where_it_does_not():
    ok("1.2", MARK)  # check 53's shape half: 1.2 accepts it
    ok("1.7", MARK)
    refuse("1.4a", MARK, NYK)  # 1.4a never accepts it
    refuse("6.3", MARK, NYK)  # a for_each question (item 3 of the replay) does not either
    refuse("3.7", MARK, NYK)


def test_every_question_follows_its_own_accepts_not_yet_known_flag():
    # Read from the file: a question that takes the marker accepts it, a question that does not refuses it with its own rule.
    taking, refusing = [], []
    for qid, q in all_questions().items():
        if qid == "5.3":
            continue  # its fields take the marker one by one (below)
        if q["accepts_not_yet_known"]:
            ok(qid, MARK)
            taking.append(qid)
        else:
            refuse(qid, MARK, NYK)
            refusing.append(qid)
    assert len(taking) >= 50 and {"1.4a", "3.7", "6.3", "6.4", "6.5a"} <= set(refusing)


def test_the_marker_is_exactly_not_yet_known_true():
    refuse("1.7", {"not_yet_known": False})
    refuse("1.7", {"not_yet_known": True, "extra": 1})
    refuse("1.7", {"not_yet_known": "yes"})


# ---------------------------------------------------------------- choices
def test_a_choice_is_one_of_the_questions_choices_verbatim():
    ok("1.8a", "yours")
    ok("1.8a", "one someone expects of you")
    refuse("1.8a", "Yours")
    refuse("1.8a", "mine")  # the stored name, not the typed one
    ok("6.9", "Monday")
    refuse("6.9", "monday")
    refuse("6.9", "Funday")
    ok("2.7b", "Not sure yet")
    refuse("2.7b", "not_sure")
    ok("3.2", "rest")  # version 2: the ten foundations (the four of version 1.5 are gone)
    ok("3.2", "relationships and community")
    refuse("3.2", "your daily life")
    refuse("3.2", ["mind"])


def test_a_choice_question_describes_its_choices():
    shape = mod("content.shapes").value_shape(Q("6.9"))
    assert shape["choices"] == Q("6.9")["choices"] and len(shape["choices"]) == 7


# ---------------------------------------------------------------- two blanks, one list, one map
def test_3_7_takes_a_when_and_an_i_will():
    ok("3.7", {"when": "the garage is cold", "i_will": "put the lamp on"})
    refuse("3.7", "the garage is cold")
    refuse("3.7", {"when": "the garage is cold"})
    refuse("3.7", {"when": "the garage is cold", "i_will": "   "})
    refuse("3.7", {"when": "a", "i_will": "b", "also": "c"})


def test_3_5_takes_a_habit_and_what_replaces_it():
    ok("3.5", {"habit": "phone in bed", "replaced_by": "phone in the kitchen"})
    refuse("3.5", "phone in bed")
    refuse("3.5", {"habit": "phone in bed"})
    refuse("3.5", {"habit": "", "replaced_by": "x"})


def test_4_4_is_a_test_of_done_or_the_word_ongoing():
    ok("4.4", "ongoing")
    ok("4.4", "Done when the surveyor has signed.")
    refuse("4.4", "")
    refuse("4.4", {"ongoing": True})


def test_4_2_is_a_list_of_handles_and_titles_in_his_order():
    ok("4.2", [{"item": "new:4.1.1"}, {"title": "money"}, {"title": "my own words"}])
    refuse("4.2", {"item": "new:4.1.1"})
    refuse("4.2", [{"item": "new:4.1.1", "title": "money"}])
    refuse("4.2", ["new:4.1.1"])
    refuse("4.2", [{"title": "  "}])


def test_4_5_is_a_list_of_handles():
    ok("4.5", ["new:4.1.1", "new:4.2.3"])
    refuse("4.5", "new:4.1.1")
    refuse("4.5", [1, 2])


def test_4_6_is_one_map_of_handles_to_positions_1_to_8():
    ok("4.6", {"new:4.1.1": 3})
    ok("4.6", {"new:4.1.1": 1, "new:4.1.4": 8})
    refuse("4.6", {"new:4.1.1": 9})
    refuse("4.6", {"new:4.1.1": 0})
    refuse("4.6", {"new:4.1.1": "3"})
    refuse("4.6", {"new:4.1.1": 2.5})
    refuse("4.6", {"new:4.1.1": 3, "new:4.1.4": 3})  # the file: at most one Goal per position
    refuse("4.6", ["new:4.1.1"])


def test_4_b1_places_a_goal_inside_another_one_never_inside_itself():
    ok("4.b1", [{"item": "new:4.1.2", "inside": "new:4.1.1"}])
    refuse("4.b1", [{"item": "new:4.1.2", "inside": "new:4.1.2"}], "an_inside_goal_names_a_related_goal")
    refuse("4.b1", [{"item": "new:4.1.2"}])
    refuse("4.b1", {"item": "new:4.1.2", "inside": "new:4.1.1"})


def test_a_milestone_takes_a_title_a_test_of_done_and_a_date_and_each_may_be_not_yet_known():
    base = {"title": "she floats", "test_of_done": "she floats all day", "target_date": "2027-02-28"}
    ok("5.3", base)
    ok("5.3", {**base, "target_date": MARK})  # ruling 5: the nearest is not known until `That is all`
    ok("5.3", {**base, "test_of_done": MARK})
    ok("5.3", {**base, "title": MARK})
    refuse("5.3", {**base, "target_date": "28 February 2027"})
    refuse("5.3", {k: v for k, v in base.items() if k != "target_date"})
    refuse("5.3", {**base, "target_date": "not yet"})
    refuse("5.3", "she floats")
    ok("5.o1", base)
    refuse("5.o1", {**base, "target_date": "soon"})


def test_a_step_with_a_position_a_quest_and_the_picked_steps():
    ok("5.6", {"title": "Clear the bench", "position": 1})
    ok("5.6", {"item": "new:5.1.2", "position": 8})
    refuse("5.6", {"title": "Clear the bench", "position": 9})
    refuse("5.6", {"position": 3})
    ok("5.7", {"title": "Replace the planks", "result": "two planks in", "steps": ["order", "fit"]})
    refuse("5.7", {"title": "Replace the planks", "result": "two planks in", "steps": "order"})
    refuse("5.7", {"title": "Replace the planks", "steps": ["order"]})
    ok("5.9", [{"item": "new:5.1.1", "due_date": "2026-12-13"}])
    refuse("5.9", [{"item": "new:5.1.1", "due_date": "13 December"}])
    refuse("5.9", [{"due_date": "2026-12-13"}])


def test_a_habit_has_a_target_a_mode_and_slots_and_a_schedule():
    ok("6.5a", {"daily_target": 1, "mode": "count", "time_slots": []})
    ok("6.5a", {"daily_target": 2, "mode": "time_slots", "time_slots": ["morning", "evening"]})
    refuse("6.5a", {"daily_target": 1, "mode": "time_slots", "time_slots": []})
    refuse("6.5a", {"daily_target": -1, "mode": "count", "time_slots": []})
    refuse("6.5a", {"daily_target": 1.5, "mode": "count", "time_slots": []})
    refuse("6.5a", {"daily_target": 1, "mode": "sometimes", "time_slots": []})
    ok("6.5b", {"kind": "daily"})
    ok("6.5b", {"kind": "weekdays", "weekdays": ["monday", "friday"]})
    refuse("6.5b", {"kind": "weekdays", "weekdays": ["Monday"]})
    refuse("6.5b", {"kind": "yearly"})
    ok("6.5b", {"kind": "monthly", "nth": -1, "weekday": "sunday"})
    ok("6.5b", {"kind": "monthly", "nth": 4, "weekday": "monday"})
    refuse("6.5b", {"kind": "monthly", "nth": 5, "weekday": "monday"})
    refuse("6.5b", {"kind": "monthly", "nth": 0, "weekday": "monday"})
    refuse("6.5b", {"kind": "monthly", "nth": 1, "weekday": "Monday"})


def test_the_worst_day_ticks_and_the_date_check_only_the_page_saves():
    ok("6.8", {"ticked": ["new:6.1.3"], "note": "open the shed door"})
    ok("6.8", {"ticked": [], "note": None})  # an empty list means None
    refuse("6.8", {"ticked": "new:6.1.3", "note": None})
    ok("3.8b", {"choice": "Keep my date"})
    ok("3.8b", {"choice": "Change my date", "target_date": "2027-09-30"})
    refuse("3.8b", {"choice": "Change my date"})
    refuse("3.8b", {"choice": "Keep it"})
    ok("1.4b", "Yes")
    refuse("1.4b", "Maybe")


# ---------------------------------------------------------------- every question has a shape that describes itself
PLAIN_CHOICES = {"1.4b", "1.8a", "2.7b", "3.2", "5.2", "6.7b", "6.9", "7.3", "6.n3"}


def test_every_question_has_a_check_and_a_description():
    shapes = mod("content.shapes")
    kinds = set()
    for qid, q in all_questions().items():
        shape = shapes.value_shape(q)
        assert isinstance(shape, dict) and shape.get("type"), qid
        kinds.add(json.dumps(shape["type"]))
        if qid in PLAIN_CHOICES:
            assert q["kind"] == "choice" and q["choices"], qid
        if qid in PLAIN_CHOICES:
            assert shape["choices"] == q["choices"], qid
    assert len(kinds) >= 4  # text, a choice, an object and a list do not all read the same


def test_an_object_shape_names_its_fields():
    shapes = mod("content.shapes")
    assert {"habit", "replaced_by"} <= set(shapes.value_shape(Q("3.5"))["fields"])
    assert {"when", "i_will"} <= set(shapes.value_shape(Q("3.7"))["fields"])
    assert {"title", "test_of_done", "target_date"} <= set(shapes.value_shape(Q("5.3"))["fields"])


# ---------------------------------------------------------------- the fixture (check 53; all the fixture's answers)
def test_every_answer_of_the_fixture_has_its_shape_and_the_two_refused_ones_are_refused():
    doc = json.loads(Path(MAPPING).read_text(encoding="utf-8"))
    answers = doc["answers"]
    assert len(answers) == 189
    accepted = refused = skipped = 0
    for a in answers:
        qid = a["id"]
        if a.get("expect") == "refused":
            refuse(qid, a["value"], NYK)
            refused += 1
            continue
        if a.get("skip") or a["value"] is None:
            skipped += 1
            continue
        ok(qid, a["value"])
        accepted += 1
        for follow in a.get("then", []):
            if follow.get("that_is_all"):
                continue  # the end mark is not an answer; 5c handles it before it asks for a shape
            ok(qid, follow["value"])
            accepted += 1
    assert (refused, skipped) == (2, 1)
    assert accepted >= 175
