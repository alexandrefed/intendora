"""The named rulings that the old unit tests of `compute` guarded, now asked of a real store through the AI's own door (R13 notes, R14 nothing repeated yet, G2 the cue). R1, R3, R7, R24, R25, G3 and K6 are held by test_k_nokeep.py, test_g_round1.py, test_g_later_parts.py, test_k_next_speed.py, the browser tests and the random walker's checks."""

import random

from support_g_world import Person, answer_next, refusal_of, run_to_finished

NOTHING_REPEATED = "Nothing repeated for this goal yet"
CUE_WORDS = "When and where will you do it? For example: after my morning coffee, at the kitchen table."


def walk_until(world, rng, person, found, calls=200):
    """Answer `next` as the AI until `found(next)` holds; returns that next. Fails when it never does."""
    for _ in range(calls):
        nxt = world.needs("ai")["next"]
        assert nxt is not None, "the walk ended before the question was asked"
        if found(nxt):
            return nxt
        answer_next(world, rng, person)
    raise AssertionError("the question was not asked in time")


def test_r13_a_note_does_not_hold_the_setup_back_and_is_not_a_node_of_the_read(world):
    rng = random.Random(5)
    run_to_finished(world, rng, Person(rng, "one_goal"))
    assert world.needs("ai")["finished"] is True
    world.ai({"type": "Note", "fields": {"title": "What I said and no goal asked"}})
    needs = world.needs("ai")
    assert needs["finished"] is True, "an unplaced Note holds the setup back"
    assert all(n["type"] != "Note" for n in needs["nodes"])
    last = [n["words"] for n in needs["notes"]][-1]  # the walk's own answer to 4.o1 comes first
    assert last == "What I said and no goal asked"


def test_r14_nothing_repeated_yet_is_a_mark_not_a_habit_and_answers_the_part(world):
    rng = random.Random(7)
    person = Person(rng, "one_goal")
    nxt = walk_until(
        world, rng, person, lambda n: any(a.get("say") == NOTHING_REPEATED for a in n.get("alternatives") or [])
    )
    option = next(a for a in nxt["alternatives"] if a["say"] == NOTHING_REPEATED)
    goal = option["save"]["id"]
    assert list(option["save"]["fields"]) == ["habits_asked_on"] and option["save"]["fields"]["habits_asked_on"]
    habits_before = [n for n in world.state()["nodes"] if n["type"] == "Habit"]
    world.ai(option["save"])
    assert world.node(goal)["habits_asked_on"] == option["save"]["fields"]["habits_asked_on"]
    assert [n for n in world.state()["nodes"] if n["type"] == "Habit"] == habits_before, "the mark made a Habit"
    after = world.needs("ai")["next"]
    assert after is None or not any(
        a.get("say") == NOTHING_REPEATED and a["save"]["id"] == goal for a in after.get("alternatives") or []
    ), "the part still asks for a Habit after the person said there is none yet"


def test_g2_the_cue_of_a_habit_is_asked_in_the_approved_words_and_not_yet_known_is_refused_for_it(world):
    rng = random.Random(9)
    person = Person(rng, "one_goal")
    nxt = walk_until(world, rng, person, lambda n: n["save"].get("field") == "when_where")
    assert CUE_WORDS in nxt["say"], nxt["say"]
    habit = nxt["save"]["id"]
    refusal_of(world.ai, {"id": habit, "fields": {"when_where": "Not yet known"}})
    world.ai({"id": habit, "fields": {"when_where": "After my morning coffee, at the kitchen table"}})
    assert world.node(habit)["when_where"] == "After my morning coffee, at the kitchen table"
