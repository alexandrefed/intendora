"""Slice 5a-position: the shape of every answer to the questions that are new in script 2.0, as machine checks. Written by the tester; the builder never edits tests/.

Pins the ten questions that have an `answer_shape` text and no entry in `content/shapes.py` today (1.9, 4.7, 5.1b, 4.11, 3.9b, 4.10, 4.8, 4.9, L.1, L.0),
beside two that take their kind's shape (3.9 a choice, 1.d4 a text), and the whole version 2 fixture (189 answers in 2.0.2: the main run, the long day and five variants).
Each accept sits beside a refuse. Technical, so every shape here is derived from the question's own `answer_shape` text in the approved file.

Names the builder must implement:

    intendora.content.shapes.entry(question) -> not None for each of the ten
    intendora.content.shapes.check_value(question, value) -> None, or raises `Invalid` (`a_draft_value_has_the_wrong_shape`, path `value`;
        `not_yet_known_is_not_an_answer_here` for the marker where `accepts_not_yet_known` is false: 4.11 and L.0)
    intendora.content.shapes.value_shape(question) -> dict with "type"; "fields" for an object, "choices" for a choice

Choices of the tester: a handle (`new:5.1.<n>`, a related goal's id) is only pinned as non-blank text, as the earlier handle lists are; the fixture's
`<id:new:...>` placeholders are plain text here. For 3.9b, `Move the date` needs its `target_date` and the other choices refuse it (the note's
`target_date is given only with Move the date`); an absent `reason` is not pinned.
"""

import pytest

from conftest import mod
from intendora.ops import Invalid
from script_v2_walk import answers_v2, approved_v2, question_index

WRONG, NYK = "a_draft_value_has_the_wrong_shape", "not_yet_known_is_not_an_answer_here"
MARK = {"not_yet_known": True}
QUESTIONS = question_index(approved_v2())


def Q(qid):  # noqa: N802
    return QUESTIONS[qid]


def ok(qid, value):
    assert mod("content.shapes").check_value(Q(qid), value) is None, (qid, value)


def refuse(qid, value, rule=WRONG):
    with pytest.raises(Invalid) as seen:
        mod("content.shapes").check_value(Q(qid), value)
    assert seen.value.rule == rule, f"{qid} {value!r}: {seen.value.rule}"
    assert seen.value.path == "value" and seen.value.message


def test_1_9_is_the_list_of_the_reasons_ticked_each_word_for_word_and_an_empty_list_means_none():
    choices = Q("1.9")["choices"]
    assert len(choices) == 4
    ok("1.9", [])
    ok("1.9", [choices[2], choices[0]])  # any order
    ok("1.9", choices)
    ok("1.9", MARK)
    refuse("1.9", ["I want to"])  # not one of the choices
    refuse("1.9", choices[0])  # a bare text, not a list
    refuse("1.9", [choices[0].upper()])  # verbatim
    refuse("1.9", None)


def test_4_7_names_a_goal_and_why_in_words_or_not_yet_known():
    ok("4.7", {"item": "g-a", "because": "No sound hull, no boat."})
    ok("4.7", {"item": "g-a", "because": MARK})
    ok("4.7", MARK)
    for bad in (
        {"item": "g-a"},
        {"because": "x"},
        {"item": "", "because": "x"},
        {"item": "g-a", "because": ""},
        {"item": "g-a", "because": "x", "extra": 1},
        "g-a",
        ["g-a"],
    ):
        refuse("4.7", bad)


def test_5_1b_is_the_list_of_the_crossed_out_handles_and_an_empty_list_means_none():
    ok("5.1b", [])
    ok("5.1b", ["new:5.1.2"])
    ok("5.1b", ["new:5.1.2", "new:5.1.5"])
    for bad in ("new:5.1.2", [5], [""], [{"item": "new:5.1.2"}], None):
        refuse("5.1b", bad)


def test_4_11_is_a_goal_to_break_down_now_or_go_to_my_grid_and_never_not_yet_known():
    ok("4.11", {"item": "g-b"})
    ok("4.11", {"choice": "Go to my grid"})
    for bad in (
        {},
        {"choice": "Stay a while"},
        {"item": "g-b", "choice": "Go to my grid"},
        {"item": ""},
        "g-b",
        ["g-b"],
    ):
        refuse("4.11", bad)
    assert Q("4.11")["accepts_not_yet_known"] is False
    refuse("4.11", MARK, NYK)


def test_3_9_and_1_d4_take_the_shape_of_their_kind():
    ok("3.9", "Quite possible")
    ok("3.9", MARK)
    refuse("3.9", "Very possible")
    ok("1.d4", "Take the tarpaulin off on Saturday.")
    refuse("1.d4", "  ")


def test_3_9b_is_a_choice_with_a_reason_and_a_new_date_only_for_move_the_date():
    move, floor, keep = Q("3.9b")["choices"]
    assert move == "Move the date" and keep == "Keep it as it is"
    ok("3.9b", {"choice": keep, "reason": "August still works."})
    ok("3.9b", {"choice": floor, "reason": None})
    ok("3.9b", {"choice": move, "reason": None, "target_date": "2027-09-30"})
    ok("3.9b", MARK)
    refuse("3.9b", {"choice": move, "reason": None})  # a date is needed to move it
    refuse("3.9b", {"choice": keep, "reason": None, "target_date": "2027-09-30"})  # and only then
    refuse("3.9b", {"choice": move, "reason": None, "target_date": "30 September"})
    refuse("3.9b", {"choice": "Move it", "reason": None})
    refuse("3.9b", keep)


def test_4_10_is_one_change_at_a_time_or_leave_it():
    ok("4.10", {"choice": "Leave it"})
    ok("4.10", {"choice": "Add one", "title": "body", "position": 6})
    ok("4.10", {"choice": "Add one", "title": "body", "position": None})
    ok("4.10", {"choice": "Change one", "item": "g-a", "title": "A trailer and a space"})
    ok("4.10", {"choice": "Change one", "item": "g-a", "remove": True})
    ok("4.10", MARK)
    for bad in (
        {"choice": "Add one", "position": 6},  # no title
        {"choice": "Add one", "title": "body", "position": 9},  # a ring has eight places
        {"choice": "Add one", "title": "body", "position": 0},
        {"choice": "Change one", "title": "x"},  # no item
        {"choice": "Change one", "item": "g-a"},  # neither a title nor a removal
        {"choice": "Change one", "item": "g-a", "title": "x", "remove": True},
        {"choice": "Leave it", "title": "x"},
        {"choice": "Move one", "item": "g-a"},
        "Leave it",
    ):
        refuse("4.10", bad)


def test_4_8_is_the_words_after_so_that():
    ok("4.8", "every dry weekend goes on the planks first.")
    ok("4.8", MARK)
    refuse("4.8", "")
    refuse("4.8", ["x"])


def test_4_9_is_the_goal_that_moved_most_and_a_swap_of_two_goals_given_together():
    nothing = {"moved_most": None, "make_live": None, "park": None, "reason": None}
    ok("4.9", nothing)
    ok("4.9", {**nothing, "moved_most": "g-a"})
    ok("4.9", {"moved_most": "g-a", "make_live": "g-park", "park": "g-b", "reason": "Nobody sails in January."})
    ok("4.9", MARK)
    refuse("4.9", {**nothing, "make_live": "g-park"})  # a swap needs both goals
    refuse("4.9", {**nothing, "park": "g-b"})
    refuse("4.9", {**nothing, "moved_most": ""})
    refuse("4.9", {**nothing, "reason": ["x"]})
    refuse("4.9", {**nothing, "extra": 1})
    refuse("4.9", "No change")


def test_l_0_is_an_idea_in_words_and_l_1_one_of_three_choices_for_each_idea():
    ok("L.0", "Ask the leisure centre about the pool.")
    refuse("L.0", "")
    refuse("L.0", ["an idea"])
    assert Q("L.0")["accepts_not_yet_known"] is False
    refuse("L.0", MARK, NYK)
    for choice in Q("L.1")["choices"]:
        ok("L.1", choice)
    ok("L.1", MARK)
    refuse("L.1", "Place it")
    refuse("L.1", {"choice": "Place it now"})


def test_every_new_question_describes_its_shape_for_an_ai():
    shapes = mod("content.shapes")
    for qid in ("1.9", "4.7", "5.1b", "4.11", "3.9b", "4.10", "4.8", "4.9", "L.1", "L.0"):
        shape = shapes.value_shape(Q(qid))
        assert isinstance(shape, dict) and shape.get("type"), qid
    assert {"item", "because"} <= set(shapes.value_shape(Q("4.7"))["fields"])
    assert {"moved_most", "make_live", "park", "reason"} <= set(shapes.value_shape(Q("4.9"))["fields"])
    assert {"choice", "reason", "target_date"} <= set(shapes.value_shape(Q("3.9b"))["fields"])
    assert shapes.value_shape(Q("L.1"))["choices"] == Q("L.1")["choices"]


# ---------------------------------------------------------------- the whole version 2 fixture
def test_every_answer_of_the_version_2_fixture_has_its_shape_and_the_two_refused_ones_are_refused():
    answers = answers_v2()
    assert len(answers) == 189  # 182 in 2.0.1 plus the seven answers to 1.1b (2.0.2)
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
                continue  # the end mark is not an answer
            ok(qid, follow["value"])
            accepted += 1
    assert (refused, skipped) == (2, 1)
    assert accepted >= 175
    assert {a["id"] for a in answers} >= {
        "1.9",
        "4.7",
        "5.1b",
        "4.11",
        "3.9b",
        "4.10",
        "4.8",
        "4.9",
        "L.1",
        "L.0",
    }  # the new ones are in it


def test_6_5a_takes_a_daily_target_of_zero_for_a_resting_square_and_refuses_a_negative_one():
    base = {"mode": "count", "time_slots": []}
    ok("6.5a", {**base, "daily_target": 0})
    ok("6.5a", {**base, "daily_target": 1})
    refuse("6.5a", {**base, "daily_target": -1})
    refuse("6.5a", {**base, "daily_target": 1.5})
    refuse("6.5a", {**base, "daily_target": True})
