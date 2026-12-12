"""The facts the AI saves about the day's order and the rhythm: how the words are turned into stored values."""

import pytest

from conftest import mod


def parse(node_type, raw):
    return mod("ops.setup_schema").parse(node_type, raw)


def stored(node_type, **raw):
    values, problems = parse(node_type, raw)
    assert not problems, problems
    return values


def refused_fields(node_type, **raw):
    return [p["field"] for p in parse(node_type, raw)[1]]


def test_a_step_size_is_5_15_30_or_60():
    assert stored("Step", minutes=15) == {"minutes": 15}
    assert refused_fields("Step", minutes=20) == ["minutes"]
    assert refused_fields("Step", minutes=0) == ["minutes"]


def test_the_place_in_the_days_order_starts_at_1():
    assert refused_fields("Step", picked=0) == ["picked"]
    assert stored("Step", picked=2) == {"picked": 2}


@pytest.mark.parametrize("typ", ["Step", "Milestone", "Quest", "Habit"])
def test_important_and_urgent_are_saved_on_every_type_that_has_them(typ):
    assert stored(typ, important=True, urgent=False) == {"important": True, "urgent": False}


@pytest.mark.parametrize(
    ("said", "per_week"),
    [("weekly", 1), ("Once a week", 1), ("twice a week", 2), ("3 times a week", 3), ("4 a week", 4)],
)
def test_a_number_of_times_a_week_is_a_weekly_schedule(said, per_week):
    assert stored("Habit", schedule=said) == {"schedule": {"per_week": per_week}}


def test_a_week_count_outside_1_to_7_is_refused_and_named_days_still_work():
    assert refused_fields("Habit", schedule="8 a week") == ["schedule"]
    assert refused_fields("Habit", schedule="0 times a week") == ["schedule"]
    assert stored("Habit", schedule="monday and friday") == {"schedule": ["monday", "friday"]}
    assert stored("Habit", schedule="daily") == {"schedule": "daily"}


def test_a_habit_done_in_the_evening_keeps_the_flag():
    assert stored("Habit", evening=True) == {"evening": True}
    assert stored("Habit", evening=False) == {"evening": False}


@pytest.mark.parametrize(("said", "kept"), [(20, "00:20"), ("90", "01:30"), (5, "00:05"), (1439, "23:59")])
def test_a_time_given_as_minutes_is_stored_as_hours_and_minutes(said, kept):
    assert stored("Settings", daily_time=said) == {"daily_time": kept}


def test_a_time_said_in_words_stays_as_said():
    assert stored("Settings", daily_time="thirty minutes") == {"daily_time": "thirty minutes"}


def test_days_a_week_is_1_to_7():
    assert refused_fields("Settings", days_a_week=0) == ["days_a_week"]
    assert refused_fields("Settings", days_a_week=8) == ["days_a_week"]
    assert stored("Settings", days_a_week=4) == {"days_a_week": 4}
