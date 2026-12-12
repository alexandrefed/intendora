"""A weekly Habit: scheduled every day, its target decided by how many times it was done this week (pure, no store)."""

from datetime import date, timedelta

from conftest import mod

WEEK = [date(2026, 12, 7) + timedelta(days=i) for i in range(7)]  # Monday to Sunday


def weekly(count=None, **kw):
    habit = {"schedule_kind": "weekly", "daily_target": 1, "mode": "count", "time_slots": [], **kw}
    if count is not None:
        habit["schedule_per_week"] = count
    return habit


def test_a_weekly_habit_is_scheduled_every_day_of_the_week():
    schedule = mod("schedule")
    assert all(schedule.scheduled_on(weekly(), day) for day in WEEK)


def test_the_week_unknown_gives_target_zero():
    schedule = mod("schedule")
    assert all(schedule.habit_target(weekly(), day) == 0 for day in WEEK)


def test_once_a_week_is_open_until_it_was_done():
    schedule = mod("schedule")
    assert schedule.habit_target(weekly(), WEEK[2], 0) == 1
    assert schedule.habit_target(weekly(), WEEK[2], 1) == 0
    assert schedule.habit_target(weekly(1), WEEK[2], 1) == 0


def test_three_a_week_closes_on_the_third():
    schedule = mod("schedule")
    assert [schedule.habit_target(weekly(3), WEEK[4], n) for n in (0, 1, 2, 3, 4)] == [1, 1, 1, 0, 0]


def test_the_words():
    schedule = mod("schedule")
    assert schedule.days_words(weekly()) == "once a week, any day"
    assert schedule.days_words(weekly(1)) == "once a week, any day"
    assert schedule.days_words(weekly(3)) == "3 times a week, any day"


def test_a_daily_habit_ignores_the_week_guard():
    schedule = mod("schedule")
    daily = {"schedule_kind": "daily", "daily_target": 2, "mode": "count", "time_slots": []}
    assert schedule.habit_target(daily, WEEK[0], 5) == 2
    assert schedule.habit_target(daily, WEEK[0]) == 2
