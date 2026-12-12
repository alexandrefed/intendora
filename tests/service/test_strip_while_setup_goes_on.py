# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""The morning strip while a setup is still going on: it shows from the second morning after the setup began, finished or not; the quiet-day suggestion keeps waiting for a finished setup.

Dates: `CLOCK_MON` is Monday 7 December 2026; yesterday is Sunday 6 December.
"""

from support_header import header_of_door
from support_record_and_patch import CLOCK_MON
from test_header import on, store  # noqa: F401  (`store`: a fixture, by its exact name)


def start_setup(store, began):
    store.query("CREATE (n:Goal {id: 'd', title: 'Draft', role: 'ring', said: 'Draft'}) RETURN n.id AS id")
    store.query("MERGE (s:Settings {key: 'settings'}) SET s.path_kept_on = $on RETURN s.key AS key", {"on": began})


def test_a_setup_that_began_two_days_ago_shows_the_strip(client, store):
    start_setup(store, "2026-12-05")
    assert header_of_door(on(client, store, CLOCK_MON))["morning_strip"] is not None


def test_a_setup_that_began_yesterday_shows_the_strip_when_yesterday_held_an_open_habit(client, store):
    start_setup(store, "2026-12-06")
    assert header_of_door(on(client, store, CLOCK_MON))["morning_strip"][
        "yesterday_open"
    ]  # the grid's daily Habits were open


def test_the_quiet_day_suggestion_still_waits_for_a_finished_setup(client, store):
    start_setup(store, "2026-12-05")
    assert header_of_door(on(client, store, CLOCK_MON))["low_capacity_suggested"] is False


def test_an_evening_habit_saved_the_evening_the_setup_began_is_asked_the_next_morning(client, store):
    start_setup(store, "2026-12-06")  # the setup began yesterday, so no strip is due for its own sake
    store.query("MATCH (h:Habit {id: 'h-o1'}) SET h.evening = true RETURN h.id AS id")
    strip = header_of_door(on(client, store, CLOCK_MON))["morning_strip"]
    assert strip is not None, "the evening Habit left no strip on the next morning"
    asked = [h for h in strip["yesterday_open"] if h["node_id"] == "h-o1"]
    assert asked and asked[0].get("evening") is True, strip["yesterday_open"]
