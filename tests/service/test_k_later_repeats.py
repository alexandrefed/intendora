"""The repeat conditions of the later parts, lost with 4bb58dda's tests/unit/test_g_lane3_needs.py and restored on a real store. Written by the tester; the builder never edits it.

A store whose setup finished on Saturday 28 November 2026 (`support_g_after_setup.finished_world`), then the clock moved to a later day and `next` answered as the AI answers it, until the question the rule is about is asked or `next` ends.
  * the monthly choice (`goals_chosen_on`) is offered again on a monthly revision after an earlier month, not in the month it was made;
  * the ring check (`ring_checked_on`) is asked again a month after the last one, not a week after it;
  * "start with fewer" asks the goal's Habit again (`habits_asked_on` cleared), "keep all of these" does not (tests/service/test_g_later_parts.py `test_effect_3_*`; here the same rule is read from the mark the choice leaves);
  * the worst-day list is offered again at a weekly review while it is empty, not once it holds a Habit.
Every must-ask sits beside a must-not-ask on the same store (a fresh one, the other mark).
"""

import datetime

import pytest
from support_g_after_setup import at, finished_world, moment_dates
from support_g_world import body_for


def goals_centre(world):
    return next(n for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "centre")["id"]


def asked_on(world, day, field, *, max_calls=120):
    """Move the clock to `day` and answer `next` until it asks `field`: that `next`'s save, or None when `next` ends first."""
    world.clock = at(day)
    for _ in range(max_calls):
        nxt = world.needs("ai")["next"]
        if nxt is None:
            return None
        if nxt["save"].get("field") == field:
            return nxt["save"]
        world.ai(body_for(world, world.person, nxt["save"]))
    raise AssertionError(f"`next` never ended and never asked {field} on {day}")


@pytest.fixture
def make(tmp_path):
    made = []

    def build(name):
        world = finished_world(tmp_path, name=name)
        made.append(world)
        return world

    yield build
    for world in made:
        world.close()


def test_the_monthly_choice_is_asked_again_when_the_mark_is_from_an_earlier_month_and_not_in_its_own_month(make):
    probe = make("probe")
    day = moment_dates(probe)["monthly_revision_1"]
    earlier = (day.replace(day=1) - datetime.timedelta(days=1)).isoformat()  # the last day of the month before
    assert earlier[:7] != day.isoformat()[:7]
    again = make("earlier-month")
    again.page({"id": goals_centre(again), "fields": {"goals_chosen_on": earlier}})
    assert asked_on(again, day, "goals_chosen_on") == {"id": goals_centre(again), "field": "goals_chosen_on"}
    same = make("same-month")
    same.page({"id": goals_centre(same), "fields": {"goals_chosen_on": day.isoformat()}})
    assert asked_on(same, day, "goals_chosen_on") is None, "the choice was made today: it is not asked again"


def next_review_in_a_later_month(world, mark):
    """The first day on the weekly review's own weekday that falls in a month after `mark`'s."""
    day = mark + datetime.timedelta(days=7)
    while day.month == mark.month and day.year == mark.year:
        day += datetime.timedelta(days=7)
    return day


def test_the_ring_check_is_asked_again_a_month_later_and_not_a_week_later(make):
    first = make("first-ring-check")
    mark = moment_dates(first)["weekly_review_1"]
    assert asked_on(first, mark, "ring_checked_on") == {"id": goals_centre(first), "field": "ring_checked_on"}, (
        "the ring check is asked at its moment"
    )
    week = make("a-week-later")
    week.page({"id": goals_centre(week), "fields": {"ring_checked_on": mark.isoformat()}})
    assert asked_on(week, mark + datetime.timedelta(days=7), "ring_checked_on") is None, "a week on: not again"
    month = make("a-month-later")
    month.page({"id": goals_centre(month), "fields": {"ring_checked_on": mark.isoformat()}})
    later = next_review_in_a_later_month(month, mark)
    assert asked_on(month, later, "ring_checked_on") == {"id": goals_centre(month), "field": "ring_checked_on"}, (
        f"a month on ({later}): asked again"
    )


def choose(world, choice):
    """The person's answer to 6.7b, as it is stored (on the centre), with no Habits-asked mark yet."""
    world.page({"id": goals_centre(world), "fields": {"habits_choice": choice}})
    world.store.query("MATCH (g:Goal) REMOVE g.habits_asked_on RETURN count(g) AS n")


def test_start_with_fewer_asks_the_goals_habit_again_until_a_habit_is_saved_and_keep_all_does_not(make):
    fewer = make("fewer")
    day = moment_dates(fewer)["weekly_review_1"]
    choose(fewer, "start_with_fewer")
    asked = asked_on(fewer, day, "minimum")
    habit = next((n for n in fewer.state()["nodes"] if asked and n["id"] == asked["id"]), None)
    assert asked and habit and habit["type"] == "Habit" and not habit.get("role"), (
        f"`start with fewer` asked no goal's Habit its smallest version again: {asked}"
    )
    fewer.ai(body_for(fewer, fewer.person, asked))  # a Habit is saved: the choice is answered
    marked = [n for n in fewer.state()["nodes"] if n["type"] == "Goal" and n.get("habits_asked_on")]
    assert marked, "saving the Habit wrote no `habits_asked_on` on the goal"
    assert asked_on(fewer, day, "minimum") is None, "the Habits are asked again after the mark was written"
    keep = make("keep-all")
    choose(keep, "keep_all_of_these")
    assert asked_on(keep, day, "minimum") is None, "`keep all of these` asked the Habits again"


def test_the_worst_day_list_is_offered_again_while_it_is_empty_and_not_once_it_holds_a_habit(make):
    empty = make("worst-empty")
    day = moment_dates(empty)["weekly_review_1"]
    assert empty.state()["settings"].get("worst_day") in (None, [], ""), "the list starts empty again"
    assert asked_on(empty, day, "worst_day") == {"id": "settings", "field": "worst_day"}
    filled = make("worst-filled")
    habit = next(n for n in filled.state()["nodes"] if n["type"] == "Habit" and not n.get("role"))["id"]
    filled.set_setting("worst_day", [habit])
    assert asked_on(filled, day, "worst_day") is None, "the list holds a Habit: it is not offered again"
