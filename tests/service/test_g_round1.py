"""Walk round 1 (4 Dec 2026): the faults two real ChatGPT walks found, as checks that fail on the integration branch before the fix.

R2 the person's first words (`told_as`) are never replaced; R4 no page-door refusal holds a snake_case word;
R7 on the direction path the centre must carry a date and a test of done; R11 a skipped field gets no default; R13 words said before a goal exists are Notes with no parent. R3 (the setup finishes on the goal the person chose) is in tests/unit/test_g_needs.py.
Derived: the brief names the behaviour, and the store forms are those of g2's lane (a draft link has status `draft`, the old reason sits on the goal node as `reason_was`).
"""

import json
import random
import re

import pytest
from support_g_checks import Snap
from support_g_world import NOT_YET_KNOWN, Person, answer_next, refusal_of

from conftest import mod

SNAKE = re.compile(r"\b[a-z]+(?:_[a-z]+)+\b")


# ---------------------------------------------------------------- R1
# ---------------------------------------------------------------- R2
@pytest.mark.parametrize("door", ["ai", "page"])
def test_r2_told_as_keeps_the_first_words_when_the_person_corrects_it(world, door):
    call = getattr(world, door)
    made = call(
        {"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre", "told_as": "Under two hours"}}
    )
    goal = made["result"]["node"]["id"]
    call({"id": goal, "fields": {"told_as": "The time is 1h55, not under two hours."}})
    held = world.node(goal)["told_as"]
    assert "Under two hours" in held, f"the first words were replaced: {held!r}"
    assert "1h55" in held, f"the correction was not kept: {held!r}"
    assert held.index("Under two hours") < held.index("1h55"), f"the first words must come first: {held!r}"


def test_r2_beside_it_another_text_field_is_replaced_as_before(world):
    made = world.ai({"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre"}})
    goal = made["result"]["node"]["id"]
    world.ai({"id": goal, "fields": {"title": "Run a half marathon in 1h55"}})
    assert world.node(goal)["title"] == "Run a half marathon in 1h55"


# ---------------------------------------------------------------- R4
BODIES = (
    {},
    {"fields": {"title": "typed in the page"}},
    {"id": "A typed answer in words"},
    {"id": "a-goal-that-does-not-exist", "fields": {"title": "x"}},
    {"type": "Bogus", "fields": {"title": "x"}},
    {"type": "Goal"},
    {"type": "Habit", "fields": {"title": "Read ten pages"}},
)


def refusal_text(refusal):
    sentence = str(refusal).split(": ", 1)[-1]  # the page shows the sentence, not the rule's name before it
    return json.dumps({"message": sentence, "detail": getattr(refusal, "detail", None)}, default=str)


def test_r4_no_refusal_the_page_shows_holds_a_field_name(world):
    centre = world.page({"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre"}})["result"]["node"][
        "id"
    ]
    bodies = [*BODIES, {"id": centre, "fields": {"not_a_field": "x"}}, {"id": centre}]
    refused = 0
    for body in bodies:
        try:
            world.page(body)
        except mod("ops").OpError as refusal:  # only the deliberate refusal: any other error is a crash and fails
            refused += 1
            shown = refusal_text(refusal)
            found = SNAKE.findall(shown)
            assert not found, f"the page would show a field name for {body}: {found[:6]} in {shown[:200]}"
    assert refused >= 4, "the bodies were meant to be refused"


def test_r4_beside_it_a_good_page_save_is_allowed(world):
    out = world.page({"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre"}})
    assert out["ok"] is True


# ---------------------------------------------------------------- R7
def make_direction_centre(world):
    made = world.ai(
        {
            "type": "Goal",
            "fields": {
                "title": "Be the manager who moves things",
                "role": "centre",
            },
        }
    )
    world.ai({"id": "settings", "fields": {"path": "direction_and_dated_line"}})
    return made["result"]["node"]["id"]


@pytest.mark.parametrize("field_name", ["target_date", "test_of_done"])
def test_r7_on_the_direction_path_the_centre_cannot_take_not_yet_known_for_its_date_or_test(world, field_name):
    centre = make_direction_centre(world)
    refusal_of(world.ai, {"id": centre, "fields": {field_name: NOT_YET_KNOWN}})


def test_r7_beside_it_on_another_path_the_centre_date_may_be_not_yet_known(world):
    made = world.ai({"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre"}})
    centre = made["result"]["node"]["id"]
    world.ai({"id": centre, "fields": {"target_date": NOT_YET_KNOWN}})
    assert "target_date" in (world.node(centre).get("not_yet_known") or [])


def test_r7_next_asks_the_date_of_the_centre_on_the_direction_path(world):
    centre = make_direction_centre(world)
    rng = random.Random(7)
    person = Person(rng, "direction")
    asked = []
    for _ in range(40):
        nxt = world.needs("ai")["next"]
        if nxt is None:
            break
        asked.append(nxt["save"])
        if asked[-1].get("id") == centre and asked[-1].get("field") == "target_date":
            return
        answer_next(world, rng, person)
    pytest.fail(f"`next` never asked the centre for its date (1.2); it asked {asked[:12]}")


# ---------------------------------------------------------------- R11
def test_r11_a_habit_saved_without_a_schedule_has_none_stored(world):
    centre = make_direction_centre(world)
    made = world.ai({"type": "Habit", "fields": {"title": "Read ten pages", "minimum": "One page"}, "under": centre})
    habit = world.node(made["result"]["node"]["id"])
    given = {k: v for k, v in habit.items() if k.startswith("schedule")}
    assert not any(given.values()), f"a schedule the person never gave was stored: {given}"


def test_r11_a_schedule_answered_not_yet_known_is_refused_or_stays_unknown(world):
    centre = make_direction_centre(world)
    made = world.ai({"type": "Habit", "fields": {"title": "Read ten pages", "minimum": "One page"}, "under": centre})
    habit = made["result"]["node"]["id"]
    try:
        world.ai({"id": habit, "fields": {"schedule": NOT_YET_KNOWN}})
    except mod("ops").OpError:
        return  # a field that cannot be left unknown is refused, and nothing is filled in for it
    stored = world.node(habit)
    given = {k: v for k, v in stored.items() if k.startswith("schedule") and v}
    assert not given, f"a skipped schedule became a value: {given}"


def test_r11_beside_it_a_schedule_the_person_gave_is_kept(world):
    centre = make_direction_centre(world)
    made = world.ai(
        {
            "type": "Habit",
            "fields": {"title": "Read ten pages", "minimum": "One page", "schedule": ["monday", "friday"]},
            "under": centre,
        }
    )
    stored = world.node(made["result"]["node"]["id"])
    held = json.dumps({k: v for k, v in stored.items() if k.startswith("schedule")}, default=str)
    assert "monday" in held and "friday" in held, f"the days the person gave are not stored: {held}"


# ---------------------------------------------------------------- R13 settled: notes (decision 0020, item 11)
FIRST_WORDS = (
    "I love painting watercolours on Sunday mornings.",
    "I am good at organising people and calming them down.",
    "My daughter calls my painting a hobby.",
)


def notes_of(world):
    return [n for n in Snap.of(world.store).nodes if n["type"] == "Note"]


def test_r13_on_the_no_goal_path_every_answer_is_stored_word_for_word_one_note_each(world):
    for words in FIRST_WORDS:
        world.ai({"type": "Note", "fields": {"title": words}})
    titles = [n.get("title") for n in notes_of(world)]
    assert sorted(titles) == sorted(FIRST_WORDS), f"the notes hold {titles}"


def test_r13_a_note_is_allowed_with_goals_around_and_nothing_attaches_it(world):
    centre = make_direction_centre(world)
    world.ai({"type": "Note", "fields": {"title": "A thought with no place"}})
    snap = Snap.of(world.store)
    note = next(n for n in snap.nodes if n["type"] == "Note")
    assert not [k for k in snap.links if note["id"] in (k["from"], k["to"])], "a Note was linked by itself"
    assert centre in snap.ids()


def test_r13_creating_goals_and_habits_leaves_existing_notes_untouched(world):
    for words in FIRST_WORDS:
        world.ai({"type": "Note", "fields": {"title": words}})
    before = sorted(n["title"] for n in notes_of(world))
    centre = make_direction_centre(world)
    world.ai(
        {"type": "Habit", "fields": {"title": "Paint for ten minutes", "minimum": "One brushstroke"}, "under": centre}
    )
    assert sorted(n["title"] for n in notes_of(world)) == before


def test_r13_the_ai_cannot_put_a_note_under_a_goal(world):
    centre = make_direction_centre(world)
    refusal_of(world.ai, {"type": "Note", "fields": {"title": "What I said about it"}, "under": centre})
    refusal_of(world.page, {"type": "Note", "fields": {"title": "What I said about it"}, "under": centre})


def test_r13_the_ai_cannot_remove_a_note_and_the_note_stays(world):
    note = world.ai({"type": "Note", "fields": {"title": "What I said"}})["result"]["node"]["id"]
    refusal_of(world.ai_remove, {"id": note})
    assert note in Snap.of(world.store).ids()


def test_r13_a_note_carries_no_node_label_and_no_status(world):
    world.ai({"type": "Note", "fields": {"title": "What I said"}})
    note = notes_of(world)[0]
    assert note["is_node"] is False, "a Note carries the Node label"
    assert "status" not in note or note["status"] is None, "a Note has a status"


def test_r13_an_empty_note_is_refused(world):
    refusal_of(world.ai, {"type": "Note", "fields": {"title": "   "}})


# ---------------------------------------------------------------- R20 (round 2): every milestone the person names is saved
def test_r20_several_milestones_named_in_one_turn_are_all_saved_even_with_no_date(world):
    """Walk L3: three named, one saved. Each is its own draft under its goal at once; a date the person did not give is Not yet known."""
    centre = make_direction_centre(world)
    named = ["Outline the plot", "Write the first half", "Write the second half"]
    for title in named:
        world.ai({"type": "Milestone", "under": centre, "fields": {"title": title, "target_date": NOT_YET_KNOWN}})
    held = {n.get("title") for n in Snap.of(world.store).nodes if n["type"] == "Milestone"}
    assert set(named) <= held, f"the store holds {sorted(held)} of the three named"


def test_r20_beside_it_a_milestone_with_a_date_is_saved(world):
    centre = make_direction_centre(world)
    out = world.ai(
        {"type": "Milestone", "under": centre, "fields": {"title": "Outline the plot", "target_date": "2027-02"}}
    )
    assert out["ok"] is True


# ---------------------------------------------------------------- R25 (round 2): the centre keeps the person's own first words
OPENING = "Honestly? I want to stop drowning."


def test_r25_the_opening_line_is_stored_verbatim_in_the_centres_told_as(world):
    centre = world.ai(
        {"type": "Goal", "fields": {"title": "Stop drowning at work", "role": "centre", "told_as": OPENING}}
    )["result"]["node"]["id"]
    assert world.node(centre)["told_as"] == OPENING


def test_r25_saying_the_same_words_again_does_not_store_them_twice(world):
    centre = world.ai(
        {"type": "Goal", "fields": {"title": "Stop drowning at work", "role": "centre", "told_as": OPENING}}
    )["result"]["node"]["id"]
    world.ai({"id": centre, "fields": {"told_as": OPENING}})
    assert world.node(centre)["told_as"].count("stop drowning") == 1, world.node(centre)["told_as"]


def test_r25_next_asks_for_the_persons_words_of_a_new_centre_first(world):
    world.ai({"type": "Goal", "fields": {"title": "Stop drowning at work", "role": "centre"}})
    nxt = world.needs("ai")["next"]
    assert nxt["save"].get("field") == "told_as", f"next asks {nxt['save']}, not for the person's own words"
