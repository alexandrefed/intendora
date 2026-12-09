"""A resting Habit carries its days in words, and the day's closing line comes only on the Done of the day's first square. Written by the tester; the builder never edits tests/.

Contract (derived from the decisions on a resting Habit's days and on the day line):
    A Habit whose state is `resting` because it is not scheduled that day, and whose schedule is set, has `rest_days` in its state: the words of
    `schedule.days_words` ("Monday and Thursday"). On a day it is scheduled it has no `rest_days` key. A Habit resting because the day is a low-capacity
    day (it is scheduled, and not on the worst-day list) has none either: the key is absent, not None.
    The day line (`reward.day_line` of a Done's answer) is `rewards.DAY_LINE` only when nothing earlier that day showed it AND the Done is on the square
    that was marked `suggested_next` in the day as it stood before the write; any other Done that matters answers None, and a later Done on the
    suggested square (after the line was shown) answers None too. The friendly line and the Milestone keep their own rules.
    The header's `what_mattered_done` is not changed by this: it follows the Done that matters, whichever square it was on.
"""

import copy
import datetime
import json
from zoneinfo import ZoneInfo

import pytest
from support_record_and_patch import ORIGIN, day_body, good, new_key, nodes_of, post, record

from conftest import mini_grid, mod

TZ = ZoneInfo("Europe/Lisbon")
LOADED_AT = datetime.datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
MON = datetime.date(2026, 12, 7)
WED = datetime.date(2026, 12, 9)


def at(day, hour=10):
    return datetime.datetime(2026, 12, day, hour, 0, tzinfo=TZ)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def open_store(path, data):
    store = mod("store").open_store(str(path))
    mod("loader").load_grid(store, data, now=LOADED_AT)
    return store


@pytest.fixture
def made():
    stores = []
    yield stores
    for s in stores:
        s.close()


# ---------------------------------------------------------------- 9. the days a resting Habit comes back
def twice_a_week_grid():
    data = copy.deepcopy(mini_grid())
    for n in data["nodes"]:
        if n["id"] == "h-b":
            n["schedule"] = {"kind": "weekdays", "weekdays": ["monday", "thursday"]}
    return data


def test_a_habit_resting_on_a_day_it_is_not_scheduled_says_its_days(tmp_path, made):
    store = open_store(tmp_path / "s", twice_a_week_grid())
    made.append(store)
    resting = nodes_of(day_body(store, day=WED, now=at(9)))["h-b"]
    assert resting["state"] == "resting"
    assert resting["rest_days"] == "Monday and Thursday"


def test_the_same_habit_on_a_day_it_is_scheduled_has_no_rest_days_key(
    tmp_path, made
):  # the must-allow twin of the test above
    store = open_store(tmp_path / "s", twice_a_week_grid())
    made.append(store)
    scheduled = nodes_of(day_body(store, day=MON, now=at(7)))["h-b"]
    assert scheduled["state"] != "resting"
    assert "rest_days" not in scheduled


def test_a_habit_without_a_schedule_rests_with_no_words(tmp_path, made):
    data = twice_a_week_grid()
    for n in data["nodes"]:
        if n["id"] == "h-b":
            del n["schedule"]
    store = open_store(tmp_path / "s", data)
    made.append(store)
    habit = nodes_of(day_body(store, day=WED, now=at(9)))["h-b"]
    assert "rest_days" not in habit, habit.get("rest_days")


def test_a_daily_habit_resting_on_a_low_capacity_day_has_no_rest_days(tmp_path, client, made):
    store = open_store(
        tmp_path / "s", copy.deepcopy(mini_grid())
    )  # h-b is daily and not on the worst-day list (h-a is)
    made.append(store)
    c = client(store, allowed_origins=[ORIGIN], clock=Clock(at(7)))
    good(post(c, "set_low_capacity", {"on": True, "idempotency_key": new_key()}))
    states = nodes_of(day_body(store, day=MON, now=at(7)))
    assert states["h-b"]["state"] == "resting", (
        "the low-capacity day did not rest the Habit that is off the worst-day list"
    )
    assert "rest_days" not in states["h-b"], "a Habit resting for a low day says days it is not resting for"
    assert states["h-a"]["state"] != "resting"  # the twin: the worst-day Habit is still there


# ---------------------------------------------------------------- 10. the day line goes with the first square
POOL = [f"Placeholder line {n}." for n in ("one", "two", "three", "four", "five", "six")]


def pool_file_of(lines):
    pool = [
        {"id": f"p{i}", "category": "core_dry", "text": x, "safe_on_low_day": True, "min_seen": 0}
        for i, x in enumerate(lines)
    ]
    return json.dumps({"config": {}, "special": {}, "arcs": [], "pool": pool})


def two_that_matter_grid():
    """h-a (the day's first square: first rank) and h-b both matter."""
    data = copy.deepcopy(mini_grid())
    for n in data["nodes"]:
        if n["id"] in ("h-a", "h-b"):
            n["important"] = True
    return data


@pytest.fixture
def rewards(monkeypatch, tmp_path):
    module = mod("ops.rewards")
    pool = tmp_path / "reward_lines.json"
    pool.write_text(pool_file_of(POOL))
    monkeypatch.setattr(module, "POOL_FILE", pool)
    monkeypatch.setattr(module, "pick", lambda lines: lines[0])
    monkeypatch.setattr(module, "draw", lambda: 0.0)
    return module


def done(c, node_id):
    return good(record(c, "done", node_id))["result"]


def first_square(store, clock):
    marked = [i for i, s in nodes_of(day_body(store, now=clock.now)).items() if s.get("suggested_next")]
    assert len(marked) == 1, marked
    return marked[0]


def test_the_day_line_comes_on_the_done_of_the_first_square_and_not_on_another_that_matters(
    tmp_path, client, made, rewards
):
    store = open_store(tmp_path / "s", two_that_matter_grid())
    made.append(store)
    clock = Clock(at(7))
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=clock)
    first = first_square(store, clock)
    other = next(i for i in ("h-a", "h-b") if i != first)
    header = lambda: day_body(store, now=clock.now)["header"]["what_mattered_done"]  # noqa: E731
    assert header() is False
    # a Done on a square that matters but is not the first one: no day line, and the header follows the Done that matters
    answer = done(c, other)["reward"]
    assert answer["day_line"] is None, "the day line came on a Done that was not the day's first square"
    assert header() is True
    # the Done on the first square, the day's line not yet shown: the line comes
    assert done(c, first)["reward"]["day_line"] == rewards.DAY_LINE
    # and only once
    again = done(c, first)
    assert (again.get("reward") or {}).get("day_line") is None, "the day line came a second time"


def test_the_day_line_is_the_one_sentence_of_the_module(rewards):
    assert rewards.DAY_LINE == "That was what mattered today. The rest is extra."


def test_the_first_square_alone_done_first_gets_the_line_and_the_other_gets_none(
    tmp_path, client, made, rewards
):  # the twin, the other way round
    store = open_store(tmp_path / "s", two_that_matter_grid())
    made.append(store)
    clock = Clock(at(7))
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=clock)
    first = first_square(store, clock)
    other = next(i for i in ("h-a", "h-b") if i != first)
    assert done(c, first)["reward"]["day_line"] == rewards.DAY_LINE
    assert done(c, other)["reward"]["day_line"] is None, "the line had been shown: nothing more that day"
