"""When a Habit is scheduled and what its target is. Pure: no store, no clock.

A Habit is given as the store keeps it, flattened: `schedule_kind`, `schedule_weekdays`, `schedule_nth`,
`schedule_weekday`, `mode`, `time_slots` and `daily_target`.
"""

import calendar

from intendora.model import WEEKDAYS


def scheduled_on(habit, day):
    """Is the Habit scheduled on `day` (a date)?"""
    kind = habit.get("schedule_kind")
    if not kind:  # no days said yet
        return False
    weekday = WEEKDAYS[day.weekday()]
    if kind == "daily":
        return True
    if kind == "weekdays":
        return weekday in (habit.get("schedule_weekdays") or [])
    if kind == "monthly":
        if weekday != habit.get("schedule_weekday", "monday"):
            return False
        nth = habit.get("schedule_nth", 1)
        if nth == -1:  # the last one: no later one fits in the month
            return day.day + 7 > calendar.monthrange(day.year, day.month)[1]
        return (day.day - 1) // 7 + 1 == nth
    return False


_ORDINALS = {1: "first", 2: "second", 3: "third", 4: "fourth", -1: "last"}


def days_words(habit):
    """The days a Habit is scheduled, in plain words ("Monday and Thursday"); None when no schedule is set."""
    kind = habit.get("schedule_kind")
    if kind == "daily":
        return "every day"
    if kind == "weekdays":
        names = [d.capitalize() for d in WEEKDAYS if d in (habit.get("schedule_weekdays") or [])]
        if not names:
            return None
        return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
    if kind == "monthly":
        ordinal = _ORDINALS.get(habit.get("schedule_nth", 1))
        weekday = habit.get("schedule_weekday", "monday")
        return f"the {ordinal} {weekday.capitalize()} of the month" if ordinal else None
    return None


def slots_on(habit, day):
    """The time slots that count on `day`: the Habit's own when it is a time-slots Habit scheduled that day, else none."""
    if habit.get("mode") == "time_slots" and scheduled_on(habit, day):
        return list(habit.get("time_slots") or [])
    return []


def habit_target(habit, day):
    """0 when not scheduled; the daily target in count mode; the number of slots that day in time-slots mode."""
    if not scheduled_on(habit, day):
        return 0
    if habit.get("mode") == "time_slots":
        return len(slots_on(habit, day))
    return int(habit.get("daily_target") or 0)
