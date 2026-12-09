"""`schedule.days_words(habit)`: the days a Habit is scheduled, in plain words, so a resting Habit can say when it comes back.

Contract (derived from the decision on a resting Habit's days; the Habit is given flattened, as `scheduled_on` takes it):
    weekdays, one day               "Monday"
    weekdays, two days              "Monday and Thursday"
    weekdays, three or more         "Monday, Wednesday and Friday" (a comma between all but the last two, then "and"; always in week order)
    monthly, nth 1 to 4             "the first Monday of the month", "the second ...", "the third ...", "the fourth ..."
    monthly, nth -1                 "the last Monday of the month"
    daily                           "every day"
    no schedule (or none of the above)   None
Pure: no store, no clock. Each case is asserted word for word.
"""

import pytest

from conftest import mod


def words(**habit):
    return mod("schedule").days_words(habit)


@pytest.mark.parametrize(
    ("days", "said"),
    [
        (["monday"], "Monday"),
        (["sunday"], "Sunday"),
        (["monday", "thursday"], "Monday and Thursday"),
        (["monday", "wednesday", "friday"], "Monday, Wednesday and Friday"),
        (["tuesday", "thursday", "saturday", "sunday"], "Tuesday, Thursday, Saturday and Sunday"),
    ],
)
def test_weekdays_are_said_with_and_before_the_last_one(days, said):
    assert words(schedule_kind="weekdays", schedule_weekdays=days) == said


def test_weekdays_are_said_in_week_order_whatever_order_they_were_stored_in():
    assert words(schedule_kind="weekdays", schedule_weekdays=["friday", "monday", "wednesday"]) == (
        "Monday, Wednesday and Friday"
    )
    assert words(schedule_kind="weekdays", schedule_weekdays=["thursday", "monday"]) == "Monday and Thursday"


@pytest.mark.parametrize(("nth", "ordinal"), [(1, "first"), (2, "second"), (3, "third"), (4, "fourth"), (-1, "last")])
def test_a_monthly_habit_says_which_one_of_the_month(nth, ordinal):
    assert (
        words(schedule_kind="monthly", schedule_nth=nth, schedule_weekday="monday")
        == f"the {ordinal} Monday of the month"
    )


def test_a_monthly_habit_names_its_own_weekday():
    assert words(schedule_kind="monthly", schedule_nth=-1, schedule_weekday="friday") == "the last Friday of the month"
    assert words(schedule_kind="monthly", schedule_nth=3, schedule_weekday="sunday") == "the third Sunday of the month"


def test_a_daily_habit_is_every_day():
    assert words(schedule_kind="daily") == "every day"


@pytest.mark.parametrize("habit", [{}, {"schedule_kind": None}, {"schedule_kind": ""}], ids=["none", "null", "empty"])
def test_a_habit_with_no_schedule_has_no_words(habit):  # the twin: the function does not invent days
    assert mod("schedule").days_words(habit) is None
