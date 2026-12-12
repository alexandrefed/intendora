"""The AI is told, once, that it can drift and how to bring it back; the reminder to refocus stands while a setup or a weekly sitting is going on; `where_we_are` is always in
`guide.for_you`; and on the two mornings after the first save an AI that reads the setup or the day is handed what to start from. Every setup is invented, on a known clock.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_refocus_and_morning_handover.py -q -p no:cacheprovider
"""

from datetime import datetime, timedelta

import pytest
from support_g_world import TZ, World, leaks_in
from support_setup_end import WEDNESDAY, sitting
from test_day_fits_and_ready import four_steps

from conftest import mod

DRIFT = "I can drift into solving your problems instead of finishing your plan"
REFOCUS_KEYS = "refocus"
SATURDAY = datetime(2026, 12, 5, 10, 0, tzinfo=TZ)
CENTRE = {"title": "Row across the lake", "role": "centre", "test_of_done": "The boat touches the far jetty"}


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = SATURDAY
    yield made
    made.close()


@pytest.fixture
def finished(tmp_path):
    sat = sitting(tmp_path, pillars=2)
    yield sat.world
    sat.world.close()


def packet(world, now=None):
    return world.needs("ai", now=now)["guide"]


def drift_lines(guide):
    return [line for line in guide["say"] if DRIFT in line]


def refocus_reminders(guide):
    return [r for r in guide["for_you"]["reminders"] if REFOCUS_KEYS in r.lower() and "read the setup again" in r]


def centre(world):
    return world.ai({"type": "Goal", "fields": CENTRE})["result"]["node"]["id"]


def at(day, hour=10):
    return datetime(day.year, day.month, day.day, hour, 0, tzinfo=TZ)


# ---------------------------------------------------------------- A.1 the line said once
def test_the_drift_line_is_in_the_first_answer_of_a_first_sitting_and_not_again(world):
    first = packet(world)
    assert len(drift_lines(first)) == 1
    line = drift_lines(first)[0]
    assert "refocus" in line and "what is next" in line
    assert drift_lines(packet(world)) != [], "a read says nothing as said: it is recorded by the next save"
    centre(world)
    assert drift_lines(packet(world)) == []
    assert drift_lines(packet(world)) == []


def test_the_drift_line_comes_once_more_in_the_first_weekly_sitting(finished):
    assert drift_lines(packet(finished)) == [], "a Wednesday is no weekly sitting, and the first sitting said it"
    monday = at(WEDNESDAY.date() + timedelta(days=5))
    assert len(drift_lines(packet(finished, monday))) == 1
    finished.clock = monday
    finished.ai({"id": "settings", "fields": {"daily_time": 20}})
    assert drift_lines(packet(finished, monday)) == []
    assert drift_lines(packet(finished, at(monday.date() + timedelta(days=7)))) == []


# ---------------------------------------------------------------- A.2 the standing reminder
def test_the_reminder_stands_while_a_setup_goes_on(world):
    assert len(refocus_reminders(packet(world))) == 1, "before any goal"
    centre(world)
    assert len(refocus_reminders(packet(world))) == 1
    text = refocus_reminders(packet(world))[0]
    for part in ("refocus", "what is next", "where we are", "read the setup again", "one line", "never from memory"):
        assert part in text.lower(), part


def test_the_reminder_stands_in_a_weekly_sitting_and_is_absent_on_a_finished_setup_outside_one(finished):
    assert refocus_reminders(packet(finished)) == []
    monday = at(WEDNESDAY.date() + timedelta(days=5))
    assert len(refocus_reminders(packet(finished, monday))) == 1


# ---------------------------------------------------------------- A.3 where_we_are
def test_where_we_are_is_in_every_read_with_a_goal_and_leaks_nothing(world, finished):
    assert not packet(world)["for_you"].get("where_we_are")
    centre(world)
    reads = [packet(world), packet(finished), packet(finished, at(WEDNESDAY.date() + timedelta(days=5)))]
    for guide in reads:
        line = guide["for_you"]["where_we_are"]
        assert isinstance(line, str) and line.strip()
        assert leaks_in(line) == []
    assert "open" in reads[0]["for_you"] and "still_missing" in reads[0]["for_you"]


def test_where_we_are_stays_after_the_said_once_stand_line_is_recorded(finished):
    first = packet(finished)["for_you"]["where_we_are"]
    assert packet(finished)["for_you"]["where_we_are"] == first


# ---------------------------------------------------------------- B.2 the morning part
def started_on_saturday(world):
    """Four open Steps saved on Saturday through the loader; the setup is not finished."""
    mod("loader").load_grid(world.store, four_steps(), now=SATURDAY)


def test_the_two_mornings_carry_the_morning_part_and_the_third_does_not(world):
    started_on_saturday(world)
    sunday, monday, tuesday = (at(SATURDAY.date() + timedelta(days=n)) for n in (1, 2, 3))
    assert "morning" not in packet(world, SATURDAY)["for_you"]
    for day in (sunday, monday):
        morning = packet(world, day)["for_you"]["morning"]
        assert set(morning) == {"yesterday_done", "today", "still_missing", "reminder"}
        assert morning["yesterday_done"] == []
        assert morning["still_missing"], "the setup is not finished"
        assert morning["reminder"] == (
            "Start from this: say what they did yesterday in one line, name today's one thing, then ask the one open question. Do not restart the setup."
        )
    assert "morning" not in packet(world, tuesday)["for_you"]


def test_a_read_writes_nothing_on_a_morning(world):
    started_on_saturday(world)
    sunday = at(SATURDAY.date() + timedelta(days=1))
    events = world.events()
    seq = world.store.query("MATCH (m:Meta {key: 'schema'}) RETURN m.seq AS seq")
    state = world.state()["settings"]
    packet(world, sunday)
    packet(world, sunday)
    assert world.events() == events
    assert world.store.query("MATCH (m:Meta {key: 'schema'}) RETURN m.seq AS seq") == seq
    assert world.state()["settings"] == state


def test_read_day_hands_an_ai_the_same_part_and_the_person_none(world):
    started_on_saturday(world)
    sunday = at(SATURDAY.date() + timedelta(days=1))
    who = world.who("ai")
    ai = mod("ops.day").read_day(world.store, actor=who["actor"], via=who["via"], now=sunday)
    assert ai["guide"]["for_you"]["morning"] == packet(world, sunday)["for_you"]["morning"]
    person = mod("ops.day").read_day(world.store, actor="person", via="web", now=sunday)
    assert "guide" not in person
    third = mod("ops.day").read_day(
        world.store, actor=who["actor"], via=who["via"], now=at(SATURDAY.date() + timedelta(days=3))
    )
    assert "guide" not in third


def test_the_header_names_the_morning_that_sends_the_person_to_their_ai(world):
    started_on_saturday(world)

    def read(n):
        return mod("ops.day").read_day(
            world.store, actor="person", via="web", now=at(SATURDAY.date() + timedelta(days=n))
        )["header"]

    assert read(1)["morning_ai"] is True and read(2)["morning_ai"] is True
    assert "morning_ai" not in read(3) and "morning_ai" not in read(0)
