"""Slice 2f-fix, review findings 5 and 8: an earlier day start never moves today, and one write reads the clock once.
Written by the tester; the builder never edits tests/.

Names and numbers the tests expect (AD-6, A-21: "a change never takes effect at once"):
    Today is 2026-12-08 at 03:00 in Europe/Paris and the day start is 04:00, so the person's day is 2026-12-07.
    `set_settings {day_start: "02:00"}` stores `pending_day_start` 02:00 and `pending_from_day` 2026-12-09, NOT 12-08: under 02:00 the
    calendar day 12-08 is already reached at 03:00, so starting the change on 12-08 would move today at once. The day is then
        12-07 until 04:00 on 12-08, 12-08 from 04:00 on 12-08 until 02:00 on 12-09, and 12-09 from 02:00 on 12-09:
    no day is skipped and none is entered early. The write's own answer (`patch`, `seq`) describes the day in force (12-07).
    A LATER day start (05:00 at 15:00 on 12-07) pending from 12-08 and an earlier one set at noon (from the next day) are as slice 2f pinned them.
    One write reads the clock ONCE (the day of the event, the day the patch is computed for and the day of the checks are one
    reading), so a write begun just before a day start cannot land on the next day with a patch for the previous one.
Real-clock reads are tested by replacing `intendora.ops.context.now_in`, the one function that reads the machine's clock.
"""

from datetime import date, datetime

import pytest
from support_record_and_patch import (
    ORIGIN,
    TZ,
    FixedClock,
    counts,
    good,
    new_key,
    nodes_of,
    open_loaded,
    post,
    record,
    stored,
    without_seq,
)

from conftest import mod

D7, D8, D9 = date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9)


def at(day, hour, minute=0):
    return FixedClock(day.year, day.month, day.day, hour, minute, tzinfo=TZ)


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def app(client, store):
    return lambda clock: client(store, allowed_origins=[ORIGIN], clock=clock)


def set_day_start(c, value):
    return post(c, "set_settings", {"day_start": value, "idempotency_key": new_key()})


def settings(store):
    return store.query("MATCH (s:Settings {key: 'settings'}) RETURN properties(s) AS p")[0]["p"]


def text(value):
    return None if value is None else str(value)[:10]


def day_on(app, clock):
    return app(clock).get("/api/day").json()["day"]


def event_day(app, store, clock):
    return text(stored(store, good(record(app(clock), "done", "h-daily"))["events"][0]["id"])["day"])


# ---------------------------------------------------------------- E. an earlier day start
def test_an_earlier_day_start_set_after_midnight_does_not_move_today(app, store):
    c = app(at(D8, 3))
    before = c.get("/api/day").json()
    assert before["day"] == "2026-12-07"
    out = good(set_day_start(c, "02:00"))
    after = c.get("/api/day").json()
    assert after["day"] == "2026-12-07", "the day jumped the moment the setting was saved"
    assert without_seq(nodes_of(after)) == without_seq(nodes_of(before))
    stored_settings = settings(store)
    assert (stored_settings["day_start"], stored_settings["pending_day_start"]) == ("04:00", "02:00")
    assert text(stored_settings["pending_from_day"]) == "2026-12-09"
    # the write's own answer says nothing about a day that did not change, and its numbers are the ones the page then reads
    assert out["patch"] == {"base_seq": before["seq"], "nodes": [], "cells": [], "header": {}}
    assert out["seq"] == after["seq"] == before["seq"] + 1


@pytest.mark.parametrize(
    "day,hour,minute,expected",
    [
        (D8, 3, 30, "2026-12-07"),  # the same night, after the save: still the old day
        (D8, 4, 30, "2026-12-08"),  # the old day start still opens 12-08
        (D9, 1, 30, "2026-12-08"),  # 12-08 is not cut short before the new start
        (D9, 2, 30, "2026-12-09"),  # from the following night, 02:30 belongs to the new day
        (D9, 3, 30, "2026-12-09"),
    ],
)
def test_after_the_save_no_day_is_skipped_or_entered_early(app, store, day, hour, minute, expected):
    good(set_day_start(app(at(D8, 3)), "02:00"))
    assert day_on(app, at(day, hour, minute)) == expected  # what the page reads
    assert event_day(app, store, at(day, hour, minute)) == expected  # what an event is stamped with


def test_a_later_day_start_still_waits_for_the_next_day(app, store):  # must-allow twin: as slice 2f pinned it
    good(set_day_start(app(at(D7, 15)), "05:00"))
    assert text(settings(store)["pending_from_day"]) == "2026-12-08"
    assert day_on(app, at(D8, 4, 30)) == "2026-12-07"
    assert day_on(app, at(D8, 5, 30)) == "2026-12-08"


def test_an_earlier_day_start_set_at_noon_starts_the_next_day(app, store):  # must-allow twin: +1 day, not +2 always
    good(set_day_start(app(at(D7, 12)), "02:00"))
    assert text(settings(store)["pending_from_day"]) == "2026-12-08"
    assert day_on(app, at(D8, 1, 30)) == "2026-12-07"
    assert day_on(app, at(D8, 2, 30)) == "2026-12-08"


# ---------------------------------------------------------------- C. one clock read per write
BEFORE = datetime(2026, 12, 7, 3, 59, 59, 900_000, tzinfo=TZ)  # the day is still 12-06 (day start 04:00)
AFTER = datetime(2026, 12, 7, 4, 0, 0, 100_000, tzinfo=TZ)  # the day is 12-07


class Moments:
    """A clock that gives the next moment each time it is read, and the last one when it runs out."""

    def __init__(self, *moments):
        self.moments, self.calls = moments, 0

    def __call__(self, *_zone):
        moment = self.moments[min(self.calls, len(self.moments) - 1)]
        self.calls += 1
        return moment


def done_body():
    return {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()}


def h_daily_in(patch):
    return {n["node_id"]: n for n in patch["nodes"]}.get("h-daily")


def test_a_write_just_before_the_day_start_is_stamped_and_patched_for_one_day(store, monkeypatch):
    clock = Moments(BEFORE, AFTER)
    monkeypatch.setattr(mod("ops.context"), "now_in", clock)
    out = mod("ops.record").record_event(store, done_body(), actor="person", via="web")
    row = stored(store, out["events"][0]["id"])
    assert text(row["day"]) == "2026-12-06", "the event took the day of a later reading than the patch"
    assert h_daily_in(out["patch"])["done_today"] == 1, "the patch was computed for another day than the event's"
    assert counts(store)[0] == 49  # one event more than the 48 the grid's load left


@pytest.mark.parametrize("operation", ["record_event", "set_settings"])
def test_a_write_reads_the_clock_exactly_once(store, monkeypatch, operation):
    clock = Moments(AFTER)
    monkeypatch.setattr(mod("ops.context"), "now_in", clock)
    if operation == "record_event":
        mod("ops.record").record_event(store, done_body(), actor="person", via="web")
    else:
        mod("ops.settings").set_settings(
            store, {"day_start": "05:00", "idempotency_key": new_key()}, actor="person", via="web"
        )
    assert clock.calls == 1


def test_a_constant_clock_behaves_as_before(store, monkeypatch):  # must-allow twin: the same write at a steady 10:00
    clock = Moments(datetime(2026, 12, 7, 10, 0, tzinfo=TZ))
    monkeypatch.setattr(mod("ops.context"), "now_in", clock)
    out = mod("ops.record").record_event(store, done_body(), actor="person", via="web")
    assert text(stored(store, out["events"][0]["id"])["day"]) == "2026-12-07"
    assert h_daily_in(out["patch"])["done_today"] == 1


def test_the_service_door_gives_the_same_day_to_the_event_and_the_patch(
    client, store
):  # GUARD: the app reads once today
    c = client(store, allowed_origins=[ORIGIN], clock=Moments(BEFORE, AFTER))
    out = good(record(c, "done", "h-daily"))
    assert text(stored(store, out["events"][0]["id"])["day"]) == "2026-12-06"
    assert h_daily_in(out["patch"])["done_today"] == 1
