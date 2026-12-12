"""What fits the person's minutes (`fits`, `minutes`, the header's `day_minutes`) and days of steps ready per live pillar (`pillars_ready`).

`fits` is on every square with a `day_order`, only when the minutes are known: the first always fits, a Habit costs nothing, a Step with no
size costs 15, and a later square fits when what is used so far plus its cost is within the minutes. `pillars_ready` is a list at the top
of the day body: per live pillar the Steps under it not resolved before today, their minutes and the days they last.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_record_and_patch import ORIGIN, FixedClock, good, record
from test_day_first_square import LOADED_AT, day_of, step, world_grid

from conftest import mod

TZ = ZoneInfo("Europe/Lisbon")
CLOCK = FixedClock(2026, 12, 7, 10, 0, tzinfo=TZ)
TOMORROW = datetime(2026, 12, 8, 10, 0, tzinfo=TZ)
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)  # the day the clock above records on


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


def sized(store, node_id, minutes):
    store.query("MATCH (n:Step {id: $id}) SET n.minutes = $m", {"id": node_id, "m": minutes})


def without_the_quest(data):
    """The world's own Quest would be the day's first square: leave it out so the Steps below are the whole day."""
    gone = {"q-a", "s-one", "s-two", "s-three"}
    data["nodes"] = [n for n in data["nodes"] if n["id"] not in gone]
    data["links"] = [
        lk for lk in data["links"] if not gone & {lk.get("from"), lk.get("to"), lk.get("step"), lk.get("quest")}
    ]
    return data


def four_steps(daily_time="00:20"):
    data = without_the_quest(world_grid(*[step(f"s-{i}", rank=1, position=i + 3) for i in range(1, 5)]))
    if daily_time:
        data["settings"]["daily_time"] = daily_time
    return data


def body_of(store, now=NOW):
    return mod("ops.day").read_day(store, now=now)


def sized_four(opened, daily_time="00:20"):
    store = opened(four_steps(daily_time))
    for node_id, minutes in (("s-1", 15), ("s-2", 15), ("s-3", 5)):
        sized(store, node_id, minutes)
    return store


# ---------------------------------------------------------------- fits
def test_each_square_says_whether_it_fits_the_minutes(opened):
    states = day_of(sized_four(opened))
    assert [states[f"s-{i}"]["fits"] for i in range(1, 5)] == [True, False, True, False]
    assert [states[f"s-{i}"].get("minutes") for i in range(1, 5)] == [15, 15, 5, None]


def test_the_first_always_fits_even_when_it_is_longer_than_the_day(opened):
    store = opened(four_steps("00:05"))
    sized(store, "s-1", 60)
    assert day_of(store)["s-1"]["fits"] is True


def test_a_habit_costs_nothing(opened):
    data = four_steps("00:15")
    data["nodes"].append(
        {"id": "h-x", "type": "Habit", "title": "h-x", "minimum": "One minute.", "daily_target": 1, "mode": "count",
         "time_slots": [], "schedule": {"kind": "daily"}, "important": False, "urgent": False, "owner": "person"}
    )  # fmt: skip
    data["links"].append(
        {"type": "SUPPORTS", "from": "h-x", "to": "g-b", "reason": "h-x helps", "position": 6, "rank": 9}
    )
    store = opened(data)
    for node_id in ("s-1", "s-2", "s-3", "s-4"):
        sized(store, node_id, 15)
    states = day_of(store)
    assert states["h-x"]["fits"] is True
    assert states["s-1"]["fits"] is True and states["s-2"]["fits"] is False


def test_a_milestone_square_shows_the_size_of_its_next_step(opened):
    data = four_steps()
    data["nodes"].append(
        {"id": "m-x", "type": "Milestone", "title": "m-x", "test_of_done": "x", "target_date": "2027-01-31",
         "important": False, "urgent": False, "owner": "person"}
    )  # fmt: skip
    data["links"] += [
        {"type": "SUPPORTS", "from": "m-x", "to": "g-b", "reason": "m-x helps", "position": 6, "rank": 1},
        {"type": "SUPPORTS", "from": "s-1", "to": "m-x", "reason": "s-1 helps", "position": 1, "rank": 1},
    ]
    data["links"] = [lk for lk in data["links"] if not (lk.get("from") == "s-1" and lk.get("to") == "g-a")]
    store = opened(data)
    sized(store, "s-1", 30)
    states = day_of(store)
    assert states["m-x"]["next_step"]["node_id"] == "s-1"
    assert states["m-x"]["minutes"] == 30


def test_with_no_minutes_given_nothing_says_fits_and_the_header_says_null(opened):
    store = sized_four(opened, daily_time=None)
    body = body_of(store)
    assert all("fits" not in n for n in body["nodes"])
    assert body["header"]["day_minutes"] is None
    assert {n["node_id"]: n.get("minutes") for n in body["nodes"] if n["node_id"] in ("s-1", "s-3")} == {
        "s-1": 15,
        "s-3": 5,
    }


def test_words_in_the_time_mean_the_minutes_are_unknown(opened):
    store = sized_four(opened)
    store.query("MATCH (s:Settings {key: 'settings'}) SET s.daily_time = 'half an hour'")
    body = body_of(store)
    assert body["header"]["day_minutes"] is None
    assert all("fits" not in n for n in body["nodes"])


def test_the_header_carries_the_minutes(opened):
    assert body_of(sized_four(opened))["header"]["day_minutes"] == 20


def test_a_done_changes_no_fits_and_no_header_key(opened, client):
    store = sized_four(opened)
    before = day_of(store, NOW)
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK)
    result = good(record(c, "done", "s-1"))
    after = day_of(store, NOW)
    assert {i: s["fits"] for i, s in after.items() if "fits" in s} == {
        i: s["fits"] for i, s in before.items() if "fits" in s
    }
    assert set(result["patch"]["header"]) <= {
        "what_mattered_done",
        "morning_strip",
    }  # the two a Done may move; never day_minutes
    assert "pillars_ready" not in result["patch"]


# ---------------------------------------------------------------- pillars_ready
def pillar_world(opened, daily_time="00:20"):
    """g-a and g-b are pillars; g-park is a parked one. Under g-a: a Step, a Milestone with a Step, a Quest with two Steps."""
    data = world_grid(
        step("s-direct", rank=1, position=1),
        step("s-mile", rank=1, position=1, under="m-x"),
        step("s-b", rank=1, position=6, under="g-b"),
        step("s-park", rank=1, position=1, under="g-park"),
        extra_nodes=[
            {"id": "m-x", "type": "Milestone", "title": "m-x", "test_of_done": "x", "target_date": "2027-01-31",
             "important": False, "urgent": False, "owner": "person"},
            {"id": "q-x", "type": "Quest", "title": "q-x", "result": "A thing delivered.", "important": False,
             "urgent": False, "owner": "person"},
            {"id": "g-park", "type": "Goal", "title": "g-park", "important": False,
             "urgent": False, "owner": "person"},
            *[{"id": f"s-q{i}", "type": "Step", "title": f"s-q{i}", "important": False, "urgent": False, "owner": "person"}
              for i in (1, 2)],
        ],
        extra_links=[
            {"type": "SUPPORTS", "from": "m-x", "to": "g-a", "reason": "m-x helps", "position": 5, "rank": 1},
            {"type": "SUPPORTS", "from": "q-x", "to": "g-a", "reason": "q-x helps", "position": 6, "rank": 1},
            {"type": "SUPPORTS", "from": "g-park", "to": "g-centre", "reason": "g-park helps", "position": 7, "rank": 1},
            {"type": "STEP_OF", "step": "s-q1", "quest": "q-x", "pos": 1},
            {"type": "STEP_OF", "step": "s-q2", "quest": "q-x", "pos": 2},
        ],
    )  # fmt: skip
    if daily_time:
        data["settings"]["daily_time"] = daily_time
    store = opened(data)
    store.query("MATCH (g:Goal) WHERE g.id IN ['g-a', 'g-b', 'g-park'] SET g.role = 'pillar'")
    store.query("MATCH (g:Goal {id: 'g-park'}) SET g.live = false")
    return store


def ready_of(body):
    return {r["node_id"]: r for r in body["pillars_ready"]}


def test_each_live_pillar_is_listed_once_and_a_parked_one_not_at_all(opened):
    ready = body_of(pillar_world(opened))["pillars_ready"]
    assert sorted(r["node_id"] for r in ready) == ["g-a", "g-b"]
    assert set(ready[0]) == {"node_id", "title", "steps", "minutes", "days"}


def test_steps_under_a_milestone_and_a_quest_count(opened):
    store = pillar_world(opened)
    ready = ready_of(body_of(store))
    assert ready["g-a"]["steps"] == 4  # s-direct, s-mile, s-q1, s-q2
    assert ready["g-b"]["steps"] == 1
    sized(store, "s-q1", 30)
    sized(store, "s-mile", 5)
    again = ready_of(body_of(store))["g-a"]
    assert again["minutes"] == 15 + 5 + 30 + 15
    assert again["days"] == 65 // 20


def test_without_minutes_days_is_the_number_of_steps(opened):
    ready = ready_of(body_of(pillar_world(opened, daily_time=None)))
    assert ready["g-a"]["days"] == 4 and ready["g-a"]["steps"] == 4


def test_a_step_done_yesterday_is_not_ready_and_one_done_today_still_is(opened, client):
    store = pillar_world(opened)
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK)
    good(record(c, "done", "s-direct"))
    assert ready_of(body_of(store))["g-a"]["steps"] == 4  # done today: still counted today
    assert ready_of(body_of(store, now=TOMORROW))["g-a"]["steps"] == 3


def test_pillars_ready_is_empty_before_there_is_a_centre(opened, tmp_path):
    store = mod("store").open_store(str(tmp_path / "empty"))
    try:
        assert body_of(store)["pillars_ready"] == []
    finally:
        store.close()


def test_pillars_ready_is_never_in_a_writes_patch(opened, client):
    store = pillar_world(opened)
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK)
    result = good(record(c, "done", "s-direct"))
    assert "pillars_ready" not in result["patch"]
    assert "pillars_ready" not in result["patch"]["header"]
