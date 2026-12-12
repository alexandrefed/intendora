"""The day's order: every square with a count today gets a place; a square that follows an unfinished one waits; an evening Habit is asked next morning.

Contract: the key is (priority, a date due within seven days or already passed, then the picked order, then any later date, rank,
position, id). `day_order` is 1 first, on every square with a count today (done ones too, so a Done renumbers nothing) except an
evening Habit. `suggested_next` is the lowest `day_order` that is still open and does not wait (`waits_behind`).
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_record_and_patch import ORIGIN, FixedClock, good, record
from test_day_first_square import LOADED_AT, day_of, next_of, on, step, world_grid

from conftest import mini_grid, mod


@pytest.fixture
def opened(tmp_path):
    made = []

    def open_it(data, name="s"):
        store = mod("store").open_store(str(tmp_path / name))
        mod("loader").load_grid(store, data, now=LOADED_AT)
        made.append(store)
        return store

    yield open_it
    for store in made:
        store.close()


def pick(store, node_id, n):
    store.query("MATCH (n:Step {id: $id}) SET n.picked = $n", {"id": node_id, "n": n})


def orders(states):
    """The places of the Steps (the world also holds a Quest, which is numbered after them)."""
    return {i: s["day_order"] for i, s in states.items() if "day_order" in s and i.startswith("s-")}


# ---------------------------------------------------------------- the key
def test_a_date_within_the_week_comes_before_the_picked_order(opened):
    data = world_grid(
        step("s-friday", rank=1, position=4, important=True, due="2026-12-11"),
        step("s-wednesday", rank=2, position=5, important=True, due="2026-12-09"),
    )
    store = opened(data)
    pick(store, "s-friday", 1)
    states = day_of(store, on(9))
    assert next_of(states) == "s-wednesday"
    assert states["s-wednesday"]["first_because"] == {"why": "due", "date": "2026-12-09"}
    assert orders(states) == {"s-wednesday": 1, "s-friday": 2}


def test_a_step_dated_a_month_out_does_not_come_before_the_one_picked_first(opened):
    data = world_grid(
        step("s-far", rank=1, position=4, important=True, due="2027-01-08"),
        step("s-undated", rank=2, position=5, important=True),
    )
    store = opened(data)
    pick(store, "s-undated", 1)
    states = day_of(store)
    assert next_of(states) == "s-undated"
    assert states["s-undated"]["first_because"] == {"why": "picked", "order": 1}
    assert orders(states) == {"s-undated": 1, "s-far": 2}


def test_a_step_dated_today_comes_before_an_undated_one_picked_first(opened):
    data = world_grid(
        step("s-soon", rank=2, position=5, important=True, due="2026-12-10"),
        step("s-undated", rank=1, position=4, important=True),
    )
    store = opened(data)
    pick(store, "s-undated", 1)
    assert next_of(day_of(store, on(10))) == "s-soon"


def test_a_date_already_passed_comes_first(opened):
    data = world_grid(
        step("s-old", rank=2, position=5, important=True, due="2026-12-13"),
        step("s-undated", rank=1, position=4, important=True),
    )
    store = opened(data)
    pick(store, "s-undated", 1)
    assert next_of(day_of(store)) == "s-old"


def test_two_undated_steps_follow_the_picked_order(opened):
    data = world_grid(
        step("s-a", rank=1, position=4, important=True),
        step("s-b", rank=2, position=5, important=True),
    )
    store = opened(data)
    pick(store, "s-a", 2)
    pick(store, "s-b", 1)
    states = day_of(store)
    assert next_of(states) == "s-b"
    assert states["s-b"]["first_because"] == {"why": "picked", "order": 1}
    assert orders(states) == {"s-b": 1, "s-a": 2}


def test_a_far_date_only_breaks_a_tie_between_two_picked_equal_steps(opened):
    data = world_grid(
        step("s-late", rank=1, position=4, important=True, due="2027-02-01"),
        step("s-early", rank=2, position=5, important=True, due="2027-01-15"),
    )
    states = day_of(opened(data))
    assert orders(states) == {"s-early": 1, "s-late": 2}, (
        "both are dated after the day: neither is raised, the date still orders them"
    )


def test_priority_still_wins_over_a_date_guard(opened):
    first, second = (
        step("s-dated", rank=1, position=4, important=True, due="2026-12-08"),
        step("s-urgent", rank=2, position=5, important=True),
    )
    second[0]["urgent"] = True
    data = world_grid(first, second)
    states = day_of(opened(data), on(9))
    assert orders(states) == {"s-urgent": 1, "s-dated": 2}, "priority still orders the day"
    assert next_of(states) == "s-dated", "Today lists the Step dated today or earlier, so that is the raised one"
    assert states["s-urgent"]["held"] is True


# ---------------------------------------------------------------- the person's Done, through the door
CLOCK = FixedClock(
    2026, 12, 14, 10, 0, tzinfo=ZoneInfo("Europe/Lisbon")
)  # the day the file reads (see NOW in test_day_first_square.py)


def follows(store, then, first):
    store.query(
        "MATCH (a:Node {id: $a}), (b:Node {id: $b}) CREATE (a)-[:FOLLOWS {id: 'f-1', after_id: $b, follower_id: $a, "
        "reason: 'after it', reason_source: 'person'}]->(b)",
        {"a": then, "b": first},
    )


def test_a_done_renumbers_nothing_and_the_done_square_keeps_its_number(opened, client):
    data = world_grid(
        step("s-a", rank=1, position=4, important=True),
        step("s-b", rank=2, position=5, important=True),
        step("s-c", rank=3, position=6, important=True),
    )
    store = opened(data)
    before = orders(day_of(store))
    assert before == {"s-a": 1, "s-b": 2, "s-c": 3}
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK)
    good(record(c, "done", "s-a"))
    states = day_of(store)
    assert orders(states) == before
    assert next_of(states) == "s-b"


def test_a_square_following_an_unfinished_one_waits_and_is_free_after_its_done(opened, client):
    data = world_grid(
        step("s-then", rank=1, position=4, important=True),
        step("s-first", rank=2, position=5, important=True),
    )
    store = opened(data)
    follows(store, "s-then", "s-first")
    states = day_of(store)
    assert states["s-then"]["waits_behind"] == "s-first"
    assert states["s-then"]["day_order"] == 1
    assert next_of(states) == "s-first"
    assert "waits_behind" not in states["s-first"]
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK)
    good(record(c, "done", "s-first"))
    states = day_of(store)
    assert "waits_behind" not in states["s-then"]
    assert next_of(states) == "s-then"


def test_a_square_with_no_link_never_waits_guard(opened):
    data = world_grid(step("s-a", rank=1, position=4, important=True), step("s-b", rank=2, position=5))
    states = day_of(opened(data))
    assert not any("waits_behind" in s for s in states.values())


# ---------------------------------------------------------------- an evening Habit
def evening_world(opened):
    store = opened(world_with_habits())
    store.query("MATCH (h:Habit {id: 'h-a'}) SET h.evening = true")
    return store


def world_with_habits():
    data = mini_grid()
    data["settings"]["worst_day"] = []
    return data


def test_an_evening_habit_has_no_place_and_is_never_next(opened):
    states = day_of(evening_world(opened))
    assert states["h-a"]["evening"] is True
    assert "day_order" not in states["h-a"]
    assert not states["h-a"].get("suggested_next")
    assert "done" in states["h-a"]["actions"]
    assert "day_order" in states["h-b"] and "evening" not in states["h-b"]


def test_the_next_morning_the_strip_asks_it_and_the_done_counts_for_yesterday(opened, client):
    store = evening_world(opened)
    tuesday = datetime(2026, 12, 8, 10, 0, tzinfo=ZoneInfo("Europe/Lisbon"))
    states = day_of(store, now=tuesday)
    strip = mod_read(store, tuesday)["header"]["morning_strip"]["yesterday_open"]
    entries = {e["node_id"]: e for e in strip}
    assert entries["h-a"]["evening"] is True
    assert "evening" not in entries["h-b"], "a daytime Habit says it is an evening one"
    assert "done_yesterday" in states["h-a"]["actions"]
    c = client(
        store,
        label="Test chart",
        allowed_origins=[ORIGIN],
        clock=FixedClock(2026, 12, 8, 10, 0, tzinfo=ZoneInfo("Europe/Lisbon")),
    )
    good(record(c, "done", "h-a", done_yesterday=True))
    after = mod_read(store, tuesday)["header"]["morning_strip"]["yesterday_open"]
    assert [e["node_id"] for e in after] == ["h-b"]


def mod_read(store, now):
    return mod("ops.day").read_day(store, now=now)
