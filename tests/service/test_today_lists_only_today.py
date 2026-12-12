"""Today lists only today. Contract of the day's data (the page lists from it):

* A Step dated after the day says `later: true` and carries its `due_date`; a Step dated the day or earlier, or undated, does not.
* The raised square (`suggested_next`) is never a later-dated Step.
* An undated open Step is `held: true` (left out of Today) unless no Step is dated the day or earlier, and then only the first undated one
  (in the day's order) is listed.
* The morning strip is shown on the first morning after the setup when yesterday held an open scheduled Habit.
"""

from support_header import header_grid, header_of_door, set_setting
from support_readiness_and_acknowledge import person_done
from support_record_and_patch import CLOCK_MON, LOADED_AT, ORIGIN, good
from test_day_first_square import day_of, next_of, opened, step, world_grid  # noqa: F401  (the `opened` fixture)

from conftest import mod


def on(client, store, clock):
    return client(store, allowed_origins=[ORIGIN], clock=clock)


def test_a_step_dated_after_the_day_is_later_and_carries_its_date(opened):  # noqa: F811  # noqa: F811
    data = world_grid(
        step("s-today", rank=1, position=4, due="2026-12-14"),
        step("s-past", rank=2, position=5, due="2026-12-09"),
        step("s-later", rank=3, position=6, due="2026-12-19"),
        step("s-open", rank=4, position=7),
    )
    states = day_of(opened(data))
    assert states["s-later"]["later"] is True
    assert states["s-later"]["due_date"] == "2026-12-19"
    for dated_now in ("s-today", "s-past"):
        assert "later" not in states[dated_now]
    assert "later" not in states["s-open"]


def test_a_step_open_on_a_second_day_says_aged_and_a_milestone_carries_its_date(opened):  # noqa: F811
    data = world_grid(
        step("s-old", rank=1, position=4, due="2026-12-13"),
        step("s-today", rank=2, position=5, due="2026-12-14"),
        step("s-open", rank=3, position=6),
    )
    states = day_of(opened(data))
    assert states["s-old"]["aged"] is True
    assert "aged" not in states["s-today"] and "aged" not in states["s-open"]
    milestones = [s for s in states.values() if s["type"] == "milestone"]
    assert milestones and all(s["target_date"] for s in milestones), "a Milestone says its finish line"
    assert all("target_date" not in s for s in states.values() if s["type"] != "milestone")


def test_the_raised_square_is_never_a_later_dated_step(opened):  # noqa: F811
    data = world_grid(
        step("s-soon", rank=1, position=4, important=True, due="2026-12-18"),
        step("s-undated", rank=2, position=5),
    )
    states = day_of(opened(data))
    assert states["s-soon"]["later"] is True
    assert next_of(states) != "s-soon"
    assert not states[next_of(states)].get("later")


def test_with_a_step_due_today_the_undated_ones_are_held(opened):  # noqa: F811
    data = world_grid(
        step("s-due", rank=1, position=4, due="2026-12-14"),
        step("s-a", rank=2, position=5),
        step("s-b", rank=3, position=6),
    )
    states = day_of(opened(data))
    assert next_of(states) == "s-due"
    assert states["s-a"]["held"] is True and states["s-b"]["held"] is True
    assert "held" not in states["s-due"]


def test_with_no_step_due_only_the_first_undated_one_is_listed(opened):  # noqa: F811
    data = world_grid(
        step("s-later", rank=1, position=4, due="2026-12-20"),
        step("s-a", rank=2, position=5),
        step("s-b", rank=3, position=6),
    )
    states = day_of(opened(data))
    assert not states[next_of(states)].get("later")
    assert "held" not in states["s-a"]
    assert states["s-b"]["held"] is True
    assert "held" not in states["s-later"]


def test_a_habit_scheduled_today_does_not_stop_the_first_undated_step_being_listed(tmp_path):
    store = mod("store").open_store(str(tmp_path / "h"))
    data = world_grid(step("s-a", rank=1, position=4), step("s-b", rank=2, position=5))
    habit = {"id": "h-x", "type": "Habit", "title": "Walk", "daily_target": 1, "mode": "count", "time_slots": [], "minimum": "One minute.",
             "schedule": {"kind": "daily"}, "important": False, "urgent": False, "owner": "person"}  # fmt: skip
    data["nodes"].append(habit)
    data["links"].append({"type": "SUPPORTS", "from": "h-x", "to": "g-a", "reason": "x", "position": 6, "rank": 3})
    try:
        mod("loader").load_grid(store, data, now=LOADED_AT)
        states = day_of(store)
        assert "held" not in states["s-a"] and states["s-b"]["held"] is True
    finally:
        store.close()


def test_a_step_done_today_stays_listed_when_another_is_chosen(client, tmp_path):
    store = mod("store").open_store(str(tmp_path / "d"))
    mod("loader").load_grid(
        store, world_grid(step("s-a", rank=1, position=4), step("s-b", rank=2, position=5)), now=LOADED_AT
    )
    try:
        c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
        good(person_done(c, "s-a"))
        states = {n["node_id"]: n for n in c.get("/api/day").json()["nodes"]}
        assert "held" not in states["s-a"], "a Step done today is still listed, as done"
    finally:
        store.close()


# ---------------------------------------------------------------- the morning strip on the first morning
def test_the_first_morning_after_the_setup_shows_the_strip_when_yesterday_held_an_open_habit(client, tmp_path):
    store = mod("store").open_store(str(tmp_path / "m"))
    mod("loader").load_grid(store, header_grid(), now=LOADED_AT)
    try:
        set_setting(store, "setup_complete_on", "2026-12-06")
        strip = header_of_door(on(client, store, CLOCK_MON))["morning_strip"]
        assert strip is not None and strip["yesterday_open"], "yesterday's open Habits are asked on the first morning"
    finally:
        store.close()


def test_the_day_the_setup_finished_has_no_strip(client, tmp_path):
    store = mod("store").open_store(str(tmp_path / "m2"))
    mod("loader").load_grid(store, header_grid(), now=LOADED_AT)
    try:
        set_setting(store, "setup_complete_on", "2026-12-07")
        assert header_of_door(on(client, store, CLOCK_MON))["morning_strip"] is None
    finally:
        store.close()


def test_the_first_morning_has_no_strip_when_yesterday_held_nothing_scheduled(client, tmp_path):
    store = mod("store").open_store(str(tmp_path / "m3"))
    mod("loader").load_grid(
        store, header_grid(daily=False), now=LOADED_AT
    )  # Monday-only Habits: Sunday holds no target
    try:
        set_setting(store, "setup_complete_on", "2026-12-06")
        assert header_of_door(on(client, store, CLOCK_MON))["morning_strip"] is None
    finally:
        store.close()
