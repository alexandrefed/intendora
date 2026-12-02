"""Fix pos-1: a `picked.live` condition is decided by the goal the picked answer names. Written by the tester; the builder never edits tests/.

Question 6.n3 (`Make [Goal] live, place this under a live Goal, or keep it under [Goal], quiet?`) is for each Habit named in 6.1 and its `when` is
`{"question": "6.n1", "picked.live": false}`: it is asked only of a Habit whose 6.n1 answer (the id of a kept related Goal) names a Goal that is NOT live.
The position took the condition to hold always, so 6.n3 was asked for every Habit. Every question id comes from the served script.

The store is the hull broken down (live, `g-a`) with the sand goal (`g-b`, a kept related Goal, parked); the routine's drafts are written one by one, as the
page does. Each refusal sits beside its twin: the live Goal's Habit is not asked 6.n3 while the parked Goal's Habit is.

Choices of the tester (derived): a 6.n1 answer that names no kept related Goal (the marker, a skip, an id that is no related Goal) names nothing, so the
condition holds as false for it ("not asked before its source is answered"); `picked.live: true` is the mirror and holds only for a live Goal.
"""

import copy

import pytest
from support_keepv2 import HULL, SAND, seeded
from support_setup_drafts_and_tools import ScriptSwap
from support_setup_position import MARK, PAGE, pos, put

from conftest import mod

LIVE_HABIT, PARKED_HABIT = "new:6.1.1", "new:6.1.2"
BEFORE_6N3 = ("6.n1", "6.n2", "6.3", "6.4", "6.5a", "6.5b")


def _script():
    return mod("content").load_script()


def _all(part):
    return part["questions"] + [x for b in part.get("branches", []) for x in b.get("questions", [])]


def _question(qid):
    for part in _script()["sessions"]:
        for q in _all(part):
            if q["id"] == qid:
                return q
    raise AssertionError(qid)


def routine_store(tmp_path, *, picks=None):
    """The hull's routine with two new Habits named in 6.1, the first serving the live hull and the second the parked sand goal.

    `picks` maps a Habit handle to its 6.n1 answer (none given for a handle left out). Everything the routine asks before 6.n3 is answered for both.
    """
    store, _who = seeded(tmp_path, "block")
    picks = {LIVE_HABIT: HULL, PARKED_HABIT: SAND} if picks is None else picks
    put(
        store, "6.1", "0", [{"title": "Sweep the shed floor"}, {"title": "Check the meter"}], scope=HULL, part="routine"
    )
    for handle, value in picks.items():
        put(store, "6.n1", handle, value, scope=HULL, part="routine")
    for qid in BEFORE_6N3[1:]:
        for handle in picks:
            put(store, qid, handle, "an answer", scope=HULL, part="routine")
    return store


def asked_of_6n3(store):
    """The Habit handles the position asks 6.n3 for, in turn, answering each as it goes, until the routine asks something else or ends."""
    seen = []
    for _ in range(6):
        p = pos(store, PAGE, session="routine", scope=HULL)
        if p["question_id"] != "6.n3":
            return seen, p
        seen.append(p["item"])
        put(store, "6.n3", p["item"], "keep it under [Goal], quiet", scope=HULL, part="routine")
    raise AssertionError(f"6.n3 never ended: {seen}")


def set_live(store, goal, live):
    store.query("MATCH (n:Node {id: $id}) SET n.live = $v RETURN n.id AS id", {"id": goal, "v": live})


@pytest.fixture
def store(tmp_path):
    s = routine_store(tmp_path / "a")
    yield s
    s.close()


def test_the_script_under_test_is_the_one_the_fault_is_about():
    q = _question("6.n3")
    assert q["for_each"] == "habit" and q["when"] == {"question": "6.n1", "picked.live": False}


def test_the_position_asks_6_n3_only_for_the_habit_whose_goal_is_parked(store):
    seen, p = asked_of_6n3(store)
    assert seen == [PARKED_HABIT]  # refusal: the live goal's Habit is never asked; twin: the parked one is
    assert p["question_id"] != "6.n3"


def test_the_answer_follows_the_goals_liveness_both_ways(store):
    assert asked_of_6n3(store)[0] == [PARKED_HABIT]
    set_live(store, SAND, True)  # the parked goal is made live: its Habit is no longer asked
    assert asked_of_6n3(store)[0] == []
    # the other way: the live hull is parked, the sand goal stays live: now the first Habit is the one asked
    set_live(store, HULL, False)
    for h in (LIVE_HABIT, PARKED_HABIT):
        store.query("MATCH (d:Draft {question: '6.n3', item: $h}) DELETE d RETURN count(d) AS n", {"h": h})
    assert asked_of_6n3(store)[0] == [LIVE_HABIT]


@pytest.mark.parametrize("source", ["marker", "skipped", "unknown_id"])
def test_a_6_n1_answer_that_names_no_related_goal_does_not_make_6_n3_asked(tmp_path, source):
    """The condition's source holds no goal: false, so 6.n3 is not asked for that Habit (and the one with a parked goal still is: the twin)."""
    s = routine_store(tmp_path / source, picks={PARKED_HABIT: SAND})
    try:
        value = {"marker": MARK, "skipped": None, "unknown_id": "g-no-such-goal"}[source]
        if source == "skipped":
            put(s, "6.n1", LIVE_HABIT, None, scope=HULL, part="routine", status="skipped")
        else:
            put(s, "6.n1", LIVE_HABIT, value, scope=HULL, part="routine")
        for qid in BEFORE_6N3[1:]:
            put(s, qid, LIVE_HABIT, "an answer", scope=HULL, part="routine")
        assert asked_of_6n3(s)[0] == [PARKED_HABIT], source
    finally:
        s.close()


def test_a_habit_whose_6_n1_is_not_answered_yet_is_asked_6_n1_not_6_n3(tmp_path):
    s = routine_store(tmp_path / "d", picks={PARKED_HABIT: SAND})  # no 6.n1 for the first Habit
    try:
        p = pos(s, PAGE, session="routine", scope=HULL)
        assert (p["question_id"], p["item"]) == ("6.n1", LIVE_HABIT)
    finally:
        s.close()


# ---------------------------------------------------------------- the opposite form, through a small changed script
@pytest.fixture
def mirrored(tmp_path):
    script = copy.deepcopy(_script())
    for part in script["sessions"]:
        for q in _all(part):
            if q["id"] == "6.n3":
                q["when"] = {"question": "6.n1", "picked.live": True}
    swap = ScriptSwap()
    swap.use(script)
    s = routine_store(tmp_path / "m")
    yield s
    s.close()
    swap.restore()


def test_picked_live_true_asks_only_for_the_habit_whose_goal_is_live(mirrored):
    assert asked_of_6n3(mirrored)[0] == [
        LIVE_HABIT
    ]  # refusal: the parked goal's Habit is not asked; twin: the live one is


def test_picked_live_true_follows_the_goals_liveness(mirrored):
    set_live(mirrored, SAND, True)
    assert asked_of_6n3(mirrored)[0] == [LIVE_HABIT, PARKED_HABIT]
    set_live(mirrored, HULL, False)
    set_live(mirrored, SAND, False)
    for h in (LIVE_HABIT, PARKED_HABIT):
        mirrored.query("MATCH (d:Draft {question: '6.n3', item: $h}) DELETE d RETURN count(d) AS n", {"h": h})
    assert asked_of_6n3(mirrored)[0] == []
