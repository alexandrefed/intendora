"""Lane A of 0.3.9, A-1: the end of the setup says what is live, what waits and where to start, in the person's language, and shows one state.

Written by the tester before the build; no builder edits it. Every setup is invented and runs through the app's own questions
(`support_setup_end.sitting`), on a known clock: a Wednesday, the weekly review on a Monday.

Pinned:
- the closing words (and the answer of the save that finishes the setup) carry, in order: "Your setup is saved.", who is live, who waits and until
  when, the first square by name, the notes kept, then the address sentence and the agents sentence; said once (the `closing_said_on` rule holds);
- the language line leads every read that asks or closes, and is absent from a read with nothing to ask and nothing to say;
- a save or a remove that leaves nothing required missing finishes the setup in that same call.

The new sentences are the brief's contract and are typed here once; every other word is read from the code.
"""

from datetime import timedelta

import pytest
from support_setup_end import (
    EVERY_DAY,
    WEDNESDAY,
    add_pillar,
    break_down,
    first_review_day,
    in_a_read,
    pillar_ids,
    said_day,
    sitting,
    start_here,
)

from conftest import mod

ADDRESS = "https://phone.example.org"
LOCAL = "http://127.0.0.1:8791"
BREAK_SOONER = "to break one down sooner, open it in Intendora and press Break this pillar down."
LANGUAGE = (
    "Speak the person's language from the first question: when they write in another language, say every question and every line "
    "handed to you in their language, translated faithfully with nothing added or left out, and save their words exactly as they typed them."
)
FRIDAY = WEDNESDAY + timedelta(days=2)


def agents_sentence():
    """The one sentence the agents line says, read from the code's own constant."""
    return mod("ops.setup_needs").AGENTS_LINE.split('"')[1]


def listed(titles):
    """`A`, `A and B`, `A, B and C`."""
    return titles[0] if len(titles) == 1 else ", ".join(titles[:-1]) + " and " + titles[-1]


def handover(live, waiting, *, start, when, notes=True):
    """The sentences after "Your setup is saved.", as the brief words them; each only when it applies."""
    parts = [f"Live now: {listed(live)}."]
    if waiting:
        parts.append(f"Waiting: {listed(waiting)}, until {when}; {BREAK_SOONER}")
    if start:
        parts.append(f"Start here: {start}, the first key under Today; press Done when it is done.")
        parts.append("Tomorrow morning the page opens with one line: what you did today and the one thing for the day.")
    if notes:
        parts.append("Everything else you said is kept in your notes, in your words.")
    return " ".join(parts)


def review_on(clock, weekday="monday"):
    day = first_review_day(
        clock, ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday").index(weekday)
    )
    return f"your weekly review on {said_day(day)}"


def the_closing_of(made, *, pillars_live=1, when=None, notes=True, address=ADDRESS):
    """The closing words a sitting should have handed out: the handover, then the address sentence."""
    titles = [p["title"] for p in made.pillars]
    when = when or review_on(made.world.clock)
    words = handover(titles[:pillars_live], titles[pillars_live:], start=start_here(made.world), when=when, notes=notes)
    return f"Your setup is saved. {words} Open {address} on your phone, press Show a code on my computer and type the code your computer shows; then add it to your home screen, and it opens like an app."


# ---------------------------------------------------------------- 1 the handover, in order
def test_the_closing_words_say_live_waiting_start_and_notes_in_order_once_the_setup_is_finished(tmp_path):
    made = sitting(tmp_path, address=ADDRESS)
    world = made.world
    assert [n for n in world.state()["nodes"] if n["type"] == "Note"], (
        "the world should hold a Note: the notes sentence is under test"
    )
    expected = the_closing_of(made)
    start = world.needs("ai")["start"]
    assert expected in start, f"{expected!r} not in {start!r}"
    assert start.index(expected) < start.index(agents_sentence())
    answer = made.finishing["result"]["start"]  # the answer of the save that finished the setup
    assert expected in answer and answer.index(expected) < answer.index(agents_sentence()), answer


@pytest.mark.parametrize(
    ("weekday", "clock"),
    [("monday", WEDNESDAY), ("sunday", WEDNESDAY), ("monday", FRIDAY)],
    ids=["monday-from-a-wednesday", "sunday-from-a-wednesday", "monday-from-a-friday"],
)
def test_the_waiting_date_is_the_first_weekly_review_day_five_or_more_days_on(tmp_path, weekday, clock):
    made = sitting(tmp_path, address=ADDRESS, weekday=weekday, clock=clock)
    expected = f"until {review_on(clock, weekday)}; {BREAK_SOONER}"
    assert expected in made.world.needs("ai")["start"], expected


def test_with_every_pillar_broken_down_nothing_waits(tmp_path):
    made = sitting(tmp_path, address=ADDRESS)
    break_down(made.world, made.pillars[1]["id"])
    start = made.world.needs("ai")["start"]
    titles = [p["title"] for p in made.pillars]
    assert f"Live now: {listed(titles)}." in start and "Waiting:" not in start, start


def test_with_no_note_the_notes_sentence_is_left_out_and_the_rest_stays(tmp_path):
    made = sitting(tmp_path, address=ADDRESS)
    made.world.store.query("MATCH (n:Note) DETACH DELETE n")
    start = made.world.needs("ai")["start"]
    assert "Live now:" in start and "Start here:" in start, start
    assert "kept in your notes" not in start, start


def test_three_waiting_pillars_are_named_in_one_list(tmp_path):
    made = sitting(tmp_path, pillars=4, address=ADDRESS)
    titles = [p["title"] for p in made.pillars]
    start = made.world.needs("ai")["start"]
    assert f"Waiting: {titles[1]}, {titles[2]} and {titles[3]}, until {review_on(made.world.clock)};" in start, start


# ---------------------------------------------------------------- 3 no weekly review yet
def test_with_no_weekly_review_habit_the_waiting_sentence_says_the_first_weekly_review(tmp_path):
    made = sitting(tmp_path, address=ADDRESS)
    world = made.world
    world.store.query("MATCH (h:Habit {role: 'weekly_review'}) DETACH DELETE h")
    assert not world.store.query("MATCH (h:Habit {role: 'weekly_review'}) RETURN h.id AS id")
    needs = mod("ops.setup_needs")

    def work(query, ctx):
        return needs._handover(query, ctx, needs._compute(query, ctx, None)[2])

    said = in_a_read(world, work)
    assert f"Waiting: {made.pillars[1]['title']}, until your first weekly review; {BREAK_SOONER}" in said, said


# ---------------------------------------------------------------- 4 the three ways the closing words are given
def test_a_local_address_carries_the_handover_in_the_local_closing_line(tmp_path):
    made = sitting(tmp_path, address=LOCAL)
    titles = [p["title"] for p in made.pillars]
    words = handover(titles[:1], titles[1:], start=start_here(made.world), when=review_on(made.world.clock))
    start = made.world.needs("ai")["start"]
    assert f"Your setup is saved. {words} Open {LOCAL} in a browser on this computer;" in start, start


def test_no_address_at_all_carries_the_handover_after_the_words_to_say(tmp_path):
    made = sitting(tmp_path, address=None)
    titles = [p["title"] for p in made.pillars]
    words = handover(titles[:1], titles[1:], start=start_here(made.world), when=review_on(made.world.clock))
    start = made.world.needs("ai")["start"]
    assert f'Then say, in these words: "{words}"' in start, start
    assert "never make one up" in start, "the no-address line keeps its own words"


# ---------------------------------------------------------------- 5 said once
def test_on_a_later_day_the_closing_words_are_not_handed_out_again(tmp_path):
    made = sitting(tmp_path, address=ADDRESS)
    world = made.world
    assert "Live now:" in world.needs("ai")["start"], "the same day still shows them"
    later = world.needs("ai", now=world.clock + timedelta(days=1))
    said = later.get("start", "")
    for gone in ("Live now:", "Waiting:", "Start here:", "Your setup is saved."):
        assert gone not in said, said


# ---------------------------------------------------------------- 6 the language line
def test_the_first_read_of_an_empty_store_starts_with_the_language_line(tmp_path):
    from support_g_world import World

    world = World.open(tmp_path / "empty")
    try:
        start = world.needs("ai")["start"]
        assert start.startswith(LANGUAGE), start
        assert start.count(LANGUAGE) == 1
    finally:
        world.close()


def test_a_read_in_the_middle_of_the_setup_starts_with_the_language_line(tmp_path):
    made = sitting(tmp_path, stop_at="start_goal")
    start = made.world.needs("ai")["start"]
    assert made.stopped is not None and start.startswith(LANGUAGE), start
    assert start.count(LANGUAGE) == 1


def test_the_read_that_carries_the_closing_words_starts_with_the_language_line(tmp_path):
    made = sitting(tmp_path, address=ADDRESS)
    start = made.world.needs("ai")["start"]
    assert "Your setup is saved." in start and start.startswith(LANGUAGE), start


def test_a_read_after_the_closing_day_has_no_language_line(tmp_path):
    made = sitting(tmp_path, address=ADDRESS)
    world = made.world
    assert world.needs("ai")["start"].startswith(LANGUAGE), "the line leads the closing read"
    later = world.needs("ai", now=world.clock + timedelta(days=1))
    assert LANGUAGE not in later.get("start", ""), later.get("start")


# ---------------------------------------------------------------- 7 one state, server side
def test_a_settings_save_that_answers_the_last_required_question_finishes_the_setup_in_that_save(tmp_path):
    made = sitting(tmp_path, pillars=1, stop_at="start_goal", tomorrow_first=True)
    world = made.world
    pillar = pillar_ids(world)[0]["id"]
    milestone = world.page(
        {
            "type": "Milestone",
            "under": pillar,
            "fields": {"title": "Finish line", "target_date": "2027-02-07", "test_of_done": "It is on paper"},
            "reason": "it matters",
        }
    )["result"]["node"]["id"]
    world.page(
        {
            "type": "Step",
            "under": milestone,
            "fields": {"title": "First step", "due_date": "2026-12-20"},
            "reason": "it begins",
        }
    )
    world.page(
        {
            "type": "Habit",
            "under": pillar,
            "fields": {
                "title": "Daily page",
                "minimum": "one line",
                "when_where": "after coffee",
                "schedule": list(EVERY_DAY),
            },
            "reason": "it repeats",
        }
    )
    world.page({"id": "settings", "fields": {"review_weekday": "monday"}})
    assert world.needs()["next"]["save"] == {"id": "settings", "field": "start_goal"}, (
        "the one question left is a Settings one"
    )
    assert not world.state()["settings"].get("setup_complete_on")
    world.page(
        {"id": "settings", "fields": {"worst_day": "Not yet known"}}
    )  # the end now offers the worst-day list once: left, it asks nothing more
    world.page({"id": "settings", "fields": {"start_goal": pillar}})
    assert world.state()["settings"].get("setup_complete_on") == world.clock.date().isoformat()
    assert world.needs()["finished"] is True


def test_a_remove_that_takes_away_the_only_thing_lacking_a_required_field_finishes_the_setup_in_that_remove(tmp_path):
    made = sitting(tmp_path, pillars=1, stop_at=("Milestone", "target_date"), tomorrow_first=True)
    world = made.world
    pillar = made.pillars[0]["id"]
    loose = [
        world.ai({"type": "Habit", "under": pillar, "fields": {"title": title}, "reason": "it repeats"})["result"][
            "node"
        ]["id"]
        for title in ("Loose one", "Loose two")
    ]
    world.ai({"id": made.stopped["save"]["id"], "fields": {"target_date": "2027-02-07"}})
    world.ai(
        {"id": "settings", "fields": {"reviews_offered": "no"}}
    )  # the offer of the two reviews comes at the end: answered, it is not what is left
    assert world.needs()["finished"] is False, "two Habits still lack what they need"
    day = world.clock.date().isoformat()

    world.ai_remove({"id": loose[0]})
    assert world.needs()["finished"] is False and not world.state()["settings"].get("setup_complete_on"), (
        "one still lacks it: nothing is written"
    )

    out = world.ai_remove({"id": loose[1]})
    assert world.state()["settings"].get("setup_complete_on") == day, "the remove that leaves nothing missing writes it"
    assert out["result"]["next"] is None


def test_a_remove_while_something_else_still_lacks_a_field_does_not_finish_the_setup(tmp_path):
    made = sitting(tmp_path, pillars=1, stop_at=("Milestone", "target_date"), tomorrow_first=True)
    world = made.world
    extra = add_pillar(world, "A pillar with nothing under")
    world.ai_remove({"id": extra})
    assert not world.state()["settings"].get("setup_complete_on"), "the milestone still lacks its date"
