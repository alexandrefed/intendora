"""Slice 2c: when a Habit is scheduled and what its target is (architecture 7.3 and 9.1). Written by the tester; the
builder never edits tests/.

Names the tests expect, in `intendora.schedule` (pure, no store):
    scheduled_on(habit, day) -> bool          is the Habit scheduled on `day` (a datetime.date)?
    slots_on(habit, day) -> list[str]         the time slots that count that day, in order: the Habit's `time_slots` when
                                              it is a time_slots Habit scheduled that day, else []
    habit_target(habit, day) -> int           0 when not scheduled; in `count` mode `daily_target`; in `time_slots` mode
                                              the number of slots scheduled that day (the stored daily_target is ignored)
`habit` is a Habit as the store keeps it (architecture 7.3, flattened): `schedule_kind` ("daily", "weekdays" or
"monthly"), `schedule_weekdays` (lowercase names), `schedule_nth` (1 to 4, or -1 for the last) and `schedule_weekday`,
`mode` ("count" or "time_slots"), `time_slots` (a list of names) and `daily_target`.

2026-12-07 is a Monday, the first Monday of December 2026. December 2026 has Mondays on the 7th, 14th, 21st and 28th and
Tuesdays on the 1st, 8th, 15th, 22nd and 29th; January 2027 has its first Monday on the 4th.
"""

from datetime import date

import pytest

from conftest import mod


def habit(kind="daily", target=1, mode="count", slots=(), **kw):
    return {"schedule_kind": kind, "daily_target": target, "mode": mode, "time_slots": list(slots), **kw}


def monthly(nth, weekday):
    return habit("monthly", schedule_nth=nth, schedule_weekday=weekday)


def on(h, day):
    return mod("schedule").scheduled_on(h, day)


# ---------------------------------------------------------------- daily and weekdays
@pytest.mark.parametrize("day", [date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 12), date(2026, 12, 13)])
def test_a_daily_habit_is_scheduled_every_day_of_the_week(day):
    assert on(habit("daily"), day) is True


MWF = habit("weekdays", schedule_weekdays=["monday", "wednesday", "friday"])


@pytest.mark.parametrize(
    "day, expected",
    [
        (date(2026, 12, 7), True),  # Monday
        (date(2026, 12, 9), True),  # Wednesday
        (date(2026, 12, 11), True),  # Friday
        (date(2026, 12, 8), False),  # Tuesday
        (date(2026, 12, 12), False),  # Saturday
        (date(2026, 12, 13), False),  # Sunday
    ],
)
def test_a_weekdays_habit_is_scheduled_only_on_its_named_days(day, expected):
    assert on(MWF, day) is expected


def test_a_weekdays_habit_naming_sunday_is_scheduled_on_a_sunday_and_not_on_the_monday_after():
    sunday = habit("weekdays", schedule_weekdays=["sunday"])
    assert on(sunday, date(2026, 12, 13)) is True
    assert on(sunday, date(2026, 12, 14)) is False


# ---------------------------------------------------------------- monthly: the nth weekday of the month
@pytest.mark.parametrize(
    "day, expected",
    [
        (date(2026, 12, 7), True),  # the first Monday
        (date(2026, 12, 14), False),  # the second
        (date(2026, 12, 21), False),
        (date(2026, 12, 28), False),
        (date(2026, 12, 8), False),  # the day after: a Tuesday
        (date(2027, 1, 4), True),  # the first Monday of the next month
        (date(2027, 1, 11), False),
    ],
)
def test_the_first_monday_habit_is_scheduled_on_the_first_monday_of_each_month_only(day, expected):
    assert on(monthly(1, "monday"), day) is expected


@pytest.mark.parametrize(
    "nth, weekday, day",
    [
        (2, "monday", date(2026, 12, 14)),
        (4, "monday", date(2026, 12, 28)),
        (4, "tuesday", date(2026, 12, 22)),  # the fourth Tuesday is not the last one: there are five
        (-1, "tuesday", date(2026, 12, 29)),  # the last Tuesday
        (-1, "monday", date(2026, 12, 28)),
        (-1, "friday", date(2026, 12, 25)),
    ],
)
def test_the_nth_weekday_and_the_last_one_are_found(nth, weekday, day):
    assert on(monthly(nth, weekday), day) is True


@pytest.mark.parametrize(
    "nth, weekday, day",
    [
        (4, "tuesday", date(2026, 12, 29)),  # twin of the last: the fifth Tuesday is not the fourth
        (-1, "tuesday", date(2026, 12, 22)),  # the fourth Tuesday is not the last
        (-1, "monday", date(2026, 12, 21)),
        (2, "monday", date(2026, 12, 7)),
    ],
)
def test_a_weekday_that_is_not_the_nth_or_not_the_last_is_not_scheduled(nth, weekday, day):
    assert on(monthly(nth, weekday), day) is False


# ---------------------------------------------------------------- slots and target
MONDAY, TUESDAY = date(2026, 12, 7), date(2026, 12, 8)


def test_the_first_monday_habit_has_target_1_on_2026_12_07_and_0_on_2026_12_08():
    h = monthly(1, "monday")
    assert mod("schedule").habit_target(h, MONDAY) == 1
    assert mod("schedule").habit_target(h, TUESDAY) == 0


def test_a_count_habit_has_its_daily_target_when_scheduled_and_0_when_not():
    s = mod("schedule")
    assert s.habit_target(habit("daily", target=2), MONDAY) == 2
    assert s.habit_target(habit("daily", target=1), MONDAY) == 1
    assert s.habit_target(MWF, MONDAY) == 1  # scheduled
    assert s.habit_target(MWF, TUESDAY) == 0  # not scheduled
    assert s.habit_target(habit("daily", target=0), MONDAY) == 0  # a stored 0 stays 0


def test_a_count_habit_ignores_its_time_slots():
    h = habit("daily", target=2, mode="count", slots=("Morning", "Evening"))
    assert mod("schedule").habit_target(h, MONDAY) == 2
    h3 = habit("daily", target=1, mode="count", slots=("Morning", "Evening"))
    assert mod("schedule").habit_target(h3, MONDAY) == 1  # not 2: the slots are not counted in count mode


def test_a_time_slots_habit_has_one_target_per_scheduled_slot():
    s = mod("schedule")
    h = habit("daily", target=2, mode="time_slots", slots=("Morning", "Evening"))
    assert s.slots_on(h, MONDAY) == ["Morning", "Evening"]
    assert s.habit_target(h, MONDAY) == 2
    three = habit("daily", target=2, mode="time_slots", slots=("Morning", "Noon", "Evening"))
    assert s.habit_target(three, MONDAY) == 3  # the number of slots, not the stored daily_target
    assert s.slots_on(three, MONDAY) == ["Morning", "Noon", "Evening"]


def test_a_time_slots_habit_on_a_day_it_is_not_scheduled_has_no_slots_and_target_0():
    s = mod("schedule")
    h = habit("weekdays", target=2, mode="time_slots", slots=("Morning", "Evening"), schedule_weekdays=["wednesday"])
    assert s.slots_on(h, MONDAY) == []
    assert s.habit_target(h, MONDAY) == 0
    assert s.slots_on(h, date(2026, 12, 9)) == ["Morning", "Evening"]  # twin: on its own day the slots are there
    assert s.habit_target(h, date(2026, 12, 9)) == 2
