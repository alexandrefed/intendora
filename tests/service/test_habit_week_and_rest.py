"""A weekly Habit (any day until its count is met) and a Habit off its day (not pressable). The server stays permissive."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_record_and_patch import (
    ORIGIN,
    FixedClock,
    good,
    nodes_of,
    open_loaded,
    record,
)

from conftest import mod

TZ = ZoneInfo("Europe/Paris")
MON, TUE, WED, THU = (datetime(2026, 12, d, 10, 0, tzinfo=TZ) for d in (7, 8, 9, 10))
NEXT_MON = datetime(2026, 12, 14, 10, 0, tzinfo=TZ)


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    s.query(
        "MATCH (h:Habit {id: 'h-count2'}) SET h.schedule_kind = 'weekly', h.schedule_per_week = 1, h.daily_target = 1"
    )
    yield s
    s.close()


def state(store, now, node="h-count2"):
    return nodes_of(mod("ops.day").read_day(store, now=now))[node]


def at(client, store, d):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=FixedClock(2026, 12, d, 10, 0, tzinfo=TZ))


def test_a_weekly_habit_is_open_every_day_until_its_count_is_met(store, client):
    for now in (MON, WED):
        s = state(store, now)
        assert s["state"] == "active" and s["target"] == 1
        assert s["week"] == {"done": 0, "count": 1}
    good(record(at(client, store, 8), "done", "h-count2"))
    s = state(store, WED)
    assert s["target"] == 0 and s["state"] == "resting"
    assert "rest_days" not in s
    assert s["week"] == {"done": 1, "count": 1}
    s = state(store, NEXT_MON)
    assert s["target"] == 1 and s["week"] == {"done": 0, "count": 1}


def test_the_week_counts_the_day_itself_too(store, client):
    good(record(at(client, store, 9), "done", "h-count2"))
    s = state(store, WED)
    assert s["week"] == {"done": 1, "count": 1}
    assert s["done_today"] == 1


def test_a_weekly_habit_never_enters_the_morning_strip(store):
    strip = mod("ops.day").read_day(store, now=WED)["header"]["morning_strip"]["yesterday_open"]
    assert "h-count2" not in {e["node_id"] for e in strip}


def test_a_habit_off_its_day_offers_no_plan_and_no_extra(store):
    s = state(store, TUE, "h-weekdays")
    assert s["rest_days"]
    assert "plan_for_today" not in s["actions"] and "do_it_anyway" not in s["actions"]
    assert {"details", "why", "history"} <= set(s["actions"])


def test_the_same_habit_on_its_day_lists_done_twin(store):
    assert "done" in state(store, MON, "h-weekdays")["actions"]


def test_the_server_still_accepts_a_plan_on_an_off_day_habit(store, client):
    good(record(at(client, store, 8), "planned_today", "h-weekdays"))
