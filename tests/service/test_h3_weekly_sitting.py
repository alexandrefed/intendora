"""The weekly sitting's read: `guide.for_you.week` on a finished setup, the three offers in its `say`, and the two answers the person's words are kept in.

Every setup is invented, on a known clock (a Wednesday, the weekly review on a Monday).

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_h3_weekly_sitting.py -q -p no:cacheprovider
"""

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from support_g_world import TZ, World
from support_record_and_patch import new_key
from support_setup_end import WEDNESDAY, sitting

from conftest import mod

MILESTONE = "print-the-route-map"
FIRST_STEP = "call-the-harbour-office"
RHYTHM_OFFER = "These two weeks you came on about 3 days a week; the plan says 5. Make 3 the plan?"
STATIC = Path(__file__).resolve().parents[2] / "src" / "intendora" / "web" / "static"


@pytest.fixture
def made(tmp_path):
    sat = sitting(tmp_path, pillars=2)
    yield sat.world
    sat.world.close()


def week_of(world, now=None):
    return world.needs("ai", now=now)["guide"]["for_you"].get("week")


def at(day, hour=10, minute=0):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ)


def centre_of(world):
    return next(n["id"] for n in world.state()["nodes"] if n.get("role") == "centre")


def ring_of(world):
    return [n["id"] for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "pillar"]


def new_step(world, title, *, when, minutes=15, under=MILESTONE):
    """A Step the AI saves at `when` (a datetime), dated that day."""
    world.clock = when
    return world.ai(
        {
            "type": "Step",
            "under": under,
            "fields": {"title": title, "due_date": when.date().isoformat(), "minutes": minutes},
            "reason": "It moves the milestone on.",
        }
    )["result"]["node"]["id"]


def done(world, node_id, when):
    world.clock = when
    return mod("ops.record").record_event(
        world.store,
        {"kind": "done", "node_id": node_id, "idempotency_key": new_key()},
        actor="person",
        via="web",
        now=when,
    )


# ---------------------------------------------------------------- the week exists once the setup is finished
def test_there_is_no_week_before_the_setup_is_finished(tmp_path):
    world = World.open(tmp_path / "early")
    try:
        world.ai({"type": "Goal", "fields": {"title": "Row across the lake", "role": "centre"}})
        assert "week" not in world.needs("ai")["guide"]["for_you"]
    finally:
        world.close()


def test_a_finished_setup_gives_the_week_and_reading_it_writes_nothing(made):
    seq = made.store.query("MATCH (m:Meta {key: 'schema'}) RETURN m.seq AS seq")
    events = made.events()
    week = week_of(made)
    assert set(week) == {
        "contract", "review_due_today", "done_last_7_days", "kept_notes", "open_milestones", "ready", "next_pillar",
        "planning_minutes", "doing_minutes", "draft", "say",
    }  # fmt: skip
    assert made.events() == events
    assert made.store.query("MATCH (m:Meta {key: 'schema'}) RETURN m.seq AS seq") == seq
    for sentence in (
        "Nothing is saved before their yes",
        "one save with items",
        "nothing when they are not in the conversation",
    ):
        assert sentence in week["draft"]


def test_the_contract_mirrors_the_saved_settings(made):
    before = week_of(made)
    assert before["contract"] == {"minutes": None, "days_a_week": None, "review_day": "monday"}
    assert "their day" in before["draft"]
    made.ai({"id": "settings", "fields": {"daily_time": 20, "days_a_week": 5}})
    after = week_of(made)
    assert after["contract"] == {"minutes": 20, "days_a_week": 5, "review_day": "monday"}
    assert "about 20 minutes on 5 days" in after["draft"]


def test_the_review_is_due_on_its_day_only(made):
    assert week_of(made)["review_due_today"] is False  # a Wednesday
    assert week_of(made, now=at(WEDNESDAY.date() + timedelta(days=5)))["review_due_today"] is True  # the Monday


# ---------------------------------------------------------------- the done list, the notes, the milestones
def test_the_dones_of_seven_days_the_kept_notes_and_the_open_milestones(made):
    made.store.query("CREATE (n:Node:Note {id: 'a-note', title: 'Ask about the oars'})")
    week = week_of(made)
    assert week["kept_notes"] == ["Ask about the oars"]
    milestone = next(m for m in week["open_milestones"] if m["id"] == MILESTONE)
    assert [s["id"] for s in milestone["open_steps"]] == [FIRST_STEP]
    assert set(milestone) == {"id", "title", "target_date", "pillar", "open_steps"}
    assert milestone["pillar"] and milestone["target_date"] == "2027-04-22"
    assert week["done_last_7_days"] == []
    step = new_step(made, "Walk to the jetty", when=at(WEDNESDAY.date()))
    done(made, step, at(WEDNESDAY.date(), 11))
    week = week_of(made, now=at(WEDNESDAY.date(), 12))
    assert [(d["day"], d["title"]) for d in week["done_last_7_days"]] == [("2026-12-09", "Walk to the jetty")]
    left = next(m for m in week["open_milestones"] if m["id"] == MILESTONE)["open_steps"]
    assert step not in [s["id"] for s in left]
    later = week_of(made, now=at(WEDNESDAY.date() + timedelta(days=7)))
    assert later["done_last_7_days"] == [], "a Done of seven days ago is outside the last seven days"


# ---------------------------------------------------------------- the next pillar
def test_the_next_pillar_is_the_first_with_no_step_ready_and_says_whether_there_is_room(made):
    first, second = ring_of(made)
    week = week_of(made)
    assert week["next_pillar"]["node_id"] == second
    assert week["next_pillar"]["room"] is False, "no minutes saved: no room is promised"
    made.ai({"id": "settings", "fields": {"daily_time": 60, "days_a_week": 5}})
    assert week_of(made)["next_pillar"]["room"] is True
    made.ai({"id": "settings", "fields": {"daily_time": 5, "days_a_week": 1}})
    assert week_of(made)["next_pillar"]["room"] is False, "5 minutes in the week and 15 already ready"


def test_a_parked_pillar_comes_first_in_the_ring_when_it_is_first_and_none_is_left_when_every_pillar_has_steps(made):
    first, second = ring_of(made)
    made.store.query("MATCH (n:Goal {id: $id}) SET n.live = false", {"id": first})
    assert week_of(made)["next_pillar"]["node_id"] == first
    assert week_of(made)["next_pillar"]["parked"] is True
    made.store.query("MATCH (n:Goal {id: $id}) SET n.live = true", {"id": first})
    made.ai(
        {
            "type": "Milestone",
            "under": second,
            "fields": {"title": "Boat hired", "target_date": "2027-03-07", "test_of_done": "A boat is booked"},
            "reason": "No boat, no row.",
        }
    )
    step = made.ai(
        {
            "type": "Step",
            "under": next(n["id"] for n in made.state()["nodes"] if n.get("title") == "Boat hired"),
            "fields": {"title": "Ask for prices", "due_date": "2026-12-10"},
            "reason": "A price comes first.",
        }
    )
    assert step
    assert week_of(made)["next_pillar"] is None


# ---------------------------------------------------------------- planning against doing
@pytest.mark.parametrize(
    ("span", "sentence"),
    [(19, True), (4, False)],
    ids=["planning-20-doing-60", "planning-5-doing-60"],
)
def test_the_sentence_comes_when_planning_passes_a_tenth_of_doing(made, span, sentence):
    day = WEDNESDAY.date() + timedelta(days=10)  # the setup's own saves are out of the last seven days
    one = new_step(made, "Mark the route", when=at(day), minutes=30)
    two = new_step(made, "Book the boat", when=at(day, 10, span), minutes=30)
    done(made, one, at(day, 11))
    done(made, two, at(day, 11, 5))
    week = week_of(made, now=at(day, 12))
    assert (week["planning_minutes"], week["doing_minutes"]) == (span + 1, 60)
    said = [line for line in week["say"] if line.startswith("Planning took")]
    assert bool(said) is sentence
    if sentence:
        assert said == [
            "Planning took about 20 minutes this week, doing about 60. To make planning shorter: keep the drafted week as it is and change only what does not fit."
        ]


def test_no_sentence_when_nothing_was_done(made):
    day = WEDNESDAY.date() + timedelta(days=10)
    new_step(made, "Mark the route", when=at(day))
    week = week_of(made, now=at(day, 12))
    assert week["planning_minutes"] == 1 and week["doing_minutes"] == 0
    assert not [line for line in week["say"] if line.startswith("Planning took")]


# ---------------------------------------------------------------- the real rhythm offered back
def came_on_six_days(world):
    """Dones on six different days of the fourteen that end on the 23rd of December."""
    for n in (10, 11, 14, 15, 16, 17):
        day = WEDNESDAY.date().replace(day=n)
        done(world, new_step(world, f"Row the lap of the 12 {n}", when=at(day)), at(day, 11))


def test_the_rhythm_is_offered_after_two_weeks_when_the_days_differ(made):
    made.ai({"id": "settings", "fields": {"days_a_week": 5}})
    came_on_six_days(made)
    on_the_day = at(WEDNESDAY.date() + timedelta(days=14))
    assert RHYTHM_OFFER in week_of(made, now=on_the_day)["say"]
    assert RHYTHM_OFFER not in week_of(made, now=at(WEDNESDAY.date() + timedelta(days=13)))["say"], "not before day 14"


def test_a_yes_and_a_no_both_end_the_offer(made):
    made.ai({"id": "settings", "fields": {"days_a_week": 5}})
    came_on_six_days(made)
    on_the_day = at(WEDNESDAY.date() + timedelta(days=14))
    made.ai({"id": "settings", "fields": {"days_a_week": 3}})
    assert not [line for line in week_of(made, now=on_the_day)["say"] if line.startswith("These two weeks")]
    made.ai({"id": "settings", "fields": {"days_a_week": 5}})
    assert RHYTHM_OFFER in week_of(made, now=on_the_day)["say"]
    made.ai({"id": "settings", "fields": {"rhythm_offer_declined_on": on_the_day.date().isoformat()}})
    assert not [line for line in week_of(made, now=on_the_day)["say"] if line.startswith("These two weeks")]
    assert not [
        line for line in week_of(made, now=on_the_day + timedelta(days=30))["say"] if line.startswith("These two weeks")
    ]


def test_no_offer_without_days_saved_and_the_day_carries_no_week(made):
    came_on_six_days(made)
    on_the_day = at(WEDNESDAY.date() + timedelta(days=14))
    assert not [line for line in week_of(made, now=on_the_day)["say"] if line.startswith("These two weeks")]
    made.ai({"id": "settings", "fields": {"days_a_week": 5}})
    body = mod("ops.day").read_day(made.store, now=on_the_day)
    assert "week" not in body and "week" not in body["header"]
    assert RHYTHM_OFFER not in str(body)


# ---------------------------------------------------------------- the monthly look at the finish line
FIRST_MONDAY = datetime(2027, 1, 4, 10, 0, tzinfo=TZ)
FINISH = "About half the route is done"


def finish_lines(world, now):
    return [line for line in week_of(world, now=now)["say"] if line.startswith("Your finish line:")]


def test_the_question_comes_in_the_first_weekly_sitting_of_a_month_and_goes_when_answered(made):
    centre = next(n for n in made.state()["nodes"] if n.get("role") == "centre")
    assert not finish_lines(made, WEDNESDAY), "not on a day the review is not due"
    assert not finish_lines(made, datetime(2026, 12, 14, 10, 0, tzinfo=TZ)), "a Monday after the 7th"
    asked = finish_lines(made, FIRST_MONDAY)
    assert len(asked) == 1
    assert centre["test_of_done"] in asked[0] and asked[0].endswith("Where is it today?")
    made.clock = FIRST_MONDAY
    made.ai({"id": centre["id"], "fields": {"finish_line_now": FINISH}})
    assert not finish_lines(made, FIRST_MONDAY)
    assert finish_lines(made, datetime(2027, 2, 1, 10, 0, tzinfo=TZ)), "it comes back the next month"


def test_the_answer_is_listed_by_its_day_with_its_words(made):
    centre = centre_of(made)
    made.clock = FIRST_MONDAY
    made.ai({"id": centre, "fields": {"finish_line_now": FINISH}})
    events = mod("ops.history").read_history(made.store, node_id=centre)["events"]
    kept = [e for e in events if e.get("why") == FINISH]
    assert [e["day"] for e in kept] == ["2027-01-04"]
    assert made.node(centre)["finish_line_now_on"] == "2027-01-04"


# ---------------------------------------------------------------- the page
def test_the_weekly_review_page_says_what_to_tell_the_ai():
    source = (STATIC / "features" / "weekly_review.js").read_text()
    assert "Your AI can draft this week with you: tell it Plan my week in Intendora." in source
