"""Slice 2f: a change of day start or time zone is pending from the next day (AD-6, 7.5), and one clock for reads and writes. Written by the tester; the builder never edits tests/.

Names the tests expect:
    POST /api/ops/set_settings {day_start?: "HH:MM", time_zone?: <IANA name>, idempotency_key}: the success of 8.1, HTTP 200.
        It first promotes a pending change that is due (its values become `day_start` and `time_zone`, the `pending_*`
        keys go), then stores `pending_day_start` / `pending_time_zone` and `pending_from_day` (the day after today,
        under the values in force), and writes ONE `changed` event on Settings whose op is `set_settings`.
        An unknown time zone is HTTP 422, code `invalid`, rule `a_time_zone_is_a_known_name`, and nothing is written.
        A malformed `day_start` is HTTP 422 `invalid` (the rule id is the builder's; derived).
    An event stamped while a change is pending uses the plan's rule (choice 2): with N the day under the new values and O
    the day under the old ones, the day is N once N reaches `pending_from_day`, otherwise O capped at the day before it.
    GET /api/day with no `date` decides "today" with the app's injected clock and the stored Settings, as writes do.
"""

from datetime import date, datetime

import pytest
from support_record_and_patch import (
    ORIGIN,
    TZ,
    FixedClock,
    bad,
    counts,
    good,
    new_key,
    nodes_of,
    post,
    record,
    stored,
)

from conftest import day_grid, mod

LOADED = datetime(2026, 11, 20, 9, 0, tzinfo=TZ)
D24, D25, D26, D27 = date(2026, 11, 24), date(2026, 11, 25), date(2026, 11, 26), date(2026, 11, 27)


def at(day, hour, minute=0):
    return FixedClock(day.year, day.month, day.day, hour, minute, tzinfo=TZ)


def fresh(path):
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, day_grid(), now=LOADED)
    return s


@pytest.fixture
def store(tmp_path):
    s = fresh(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def app(client, store):
    """`app(clock)`: a client over the store whose clock is `clock`."""
    return lambda clock: client(store, allowed_origins=[ORIGIN], clock=clock)


def settings(store):
    return store.query("MATCH (s:Settings {key: 'settings'}) RETURN properties(s) AS p")[0]["p"]


def day_text(value):
    return None if value is None else str(value)[:10]


def set_settings(c, **fields):
    return post(c, "set_settings", {**fields, "idempotency_key": new_key()})


def settings_events(store):
    return store.query(
        "MATCH (e:Event)-[:ON]->(:Settings) WHERE e.op = 'set_settings' "
        "RETURN e.kind AS kind, e.actor AS actor, e.via AS via, e.seq AS seq ORDER BY e.seq"
    )


def day_of_event(store, c, node="h-daily"):
    result = good(record(c, "done", node))
    return stored(store, result["events"][0]["id"])["day"]


# ---------------------------------------------------------------- the pending day start
def test_a_new_day_start_is_stored_as_pending_from_the_next_day_with_one_changed_event(app, store):
    before = counts(store)
    r = good(set_settings(app(at(D24, 15)), day_start="05:00"))
    assert [e["kind"] for e in r["events"]] == ["changed"]
    s = settings(store)
    assert s["day_start"] == "04:00"  # the day start in force does not change yet
    assert (s["pending_day_start"], day_text(s["pending_from_day"])) == ("05:00", "2026-11-25")
    assert counts(store) == (before[0] + 1, before[1] + 1)
    (e,) = settings_events(store)
    assert (e["kind"], e["actor"], e["via"]) == ("changed", "person", "web")


def test_an_event_at_04_30_the_next_morning_is_stamped_the_earlier_day_under_the_pending_day_start(app, store):
    good(set_settings(app(at(D24, 15)), day_start="05:00"))
    assert (
        day_of_event(store, app(at(D25, 4, 30))) == D24
    )  # N is the 24th, below pending_from_day: O capped at the 24th
    # must-allow twins: 05:30 is the new day, and the same minute with no pending change is the new day too
    assert day_of_event(store, app(at(D25, 5, 30))) == D25
    assert day_of_event(store, app(at(D24, 15))) == D24


def test_the_same_minute_without_a_pending_change_is_stamped_the_new_day(
    tmp_path, client
):  # the control of the test above
    s = fresh(tmp_path / "plain")
    try:
        assert day_of_event(s, client(s, allowed_origins=[ORIGIN], clock=at(D25, 4, 30))) == D25
    finally:
        s.close()


def test_the_day_read_follows_the_pending_change(app, store):
    good(set_settings(app(at(D24, 15)), day_start="05:00"))
    body = mod("ops.day").read_day(store, now=at(D25, 4, 30))
    assert body["day"] == "2026-11-24"
    assert body["next_day_start_at"].startswith("2026-11-25T05:00")
    assert mod("ops.day").read_day(store, now=at(D25, 5, 30))["day"] == "2026-11-25"


def test_a_change_made_before_the_day_starts_is_pending_from_that_same_calendar_date(app, store):
    # 02:00 on the 25th is still the 24th under the old 04:00, so the next day is the 25th
    good(set_settings(app(at(D25, 2)), day_start="05:00"))
    assert day_text(settings(store)["pending_from_day"]) == "2026-11-25"
    # and 05:00 on the 25th is already the day it starts, so a change made then is pending from the 26th
    other = good(set_settings(app(at(D25, 5)), day_start="06:00"))
    assert other["ok"] is True
    assert day_text(settings(store)["pending_from_day"]) == "2026-11-26"


def test_a_change_that_is_due_is_promoted_before_the_next_one_is_stored(app, store):
    good(set_settings(app(at(D24, 15)), day_start="05:00"))
    good(set_settings(app(at(D26, 10)), time_zone="Europe/Lisbon"))
    s = settings(store)
    assert s["day_start"] == "05:00"  # promoted
    assert s.get("pending_day_start") is None
    assert (s["time_zone"], s["pending_time_zone"], day_text(s["pending_from_day"])) == (
        "Europe/Paris", "Europe/Lisbon", "2026-11-27",
    )  # fmt: skip
    assert len(settings_events(store)) == 2


# ---------------------------------------------------------------- refusals
def test_an_unknown_time_zone_is_422_and_a_known_one_is_taken(app, store):
    c = app(at(D24, 15))
    before = counts(store)
    err = bad(set_settings(c, time_zone="Mars/Base"), 422, "a_time_zone_is_a_known_name")
    assert err["code"] == "invalid"
    assert counts(store) == before
    assert "pending_time_zone" not in settings(store)
    good(set_settings(c, time_zone="Europe/Lisbon"))  # must-allow twin
    assert settings(store)["pending_time_zone"] == "Europe/Lisbon"


@pytest.mark.parametrize("text", ["25:00", "5am", "04:60"], ids=repr)
def test_a_day_start_that_is_not_hours_and_minutes_is_422_and_writes_nothing(app, store, text):  # derived
    c = app(at(D24, 15))
    before = counts(store)
    r = set_settings(c, day_start=text)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid", (r.status_code, r.text)
    assert counts(store) == before
    good(set_settings(c, day_start="05:30"))  # must-allow twin
    assert settings(store)["pending_day_start"] == "05:30"


def test_the_caller_never_sets_who_or_when_on_set_settings(app, store):  # derived
    before = counts(store)
    r = post(
        app(at(D24, 15)),
        "set_settings",
        {"day_start": "05:00", "at": "2026-11-24T10:00:00", "idempotency_key": new_key()},
    )
    bad(r, 422, "the_caller_never_sets_who_or_when")
    assert counts(store) == before


# ---------------------------------------------------------------- one clock for reads and writes (the defect found in 2e)
def get_day(c, **params):
    r = c.get("/api/day", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_the_day_read_with_no_date_uses_the_apps_clock(app):
    assert get_day(app(at(date(2026, 12, 7), 10)))["day"] == "2026-12-07"
    assert get_day(app(at(date(2026, 12, 21), 10)))["day"] == "2026-12-21"  # must-differ: the clock chooses


def test_the_day_read_before_the_day_start_is_still_the_day_before(app):
    assert get_day(app(at(date(2026, 12, 8), 2, 30)))["day"] == "2026-12-07"
    assert get_day(app(at(date(2026, 12, 8), 4, 30)))["day"] == "2026-12-08"  # must-allow twin: after the day start


def test_a_date_in_the_request_still_wins_over_the_clock(app):  # guard
    assert get_day(app(at(date(2026, 12, 7), 10)), date="2026-12-09")["day"] == "2026-12-09"


def test_what_the_clock_writes_is_what_the_clock_reads(app, store):  # noqa: ARG001
    c = app(at(date(2026, 12, 7), 10))
    assert nodes_of(get_day(c))["h-daily"]["done_today"] == 0
    good(record(c, "done", "h-daily"))
    assert nodes_of(get_day(c))["h-daily"]["done_today"] == 1
    # at 02:30 on the 8th the person's day is still the 7th: the write lands there and the read shows it there
    late = app(at(date(2026, 12, 8), 2, 30))
    good(record(late, "done", "h-count2"))
    seen = get_day(late)
    assert seen["day"] == "2026-12-07"
    assert nodes_of(seen)["h-count2"]["done_today"] == 1
    assert nodes_of(seen)["h-daily"]["done_today"] == 1
    # and at 10:00 on the 8th, a new day, neither count is there
    morning = nodes_of(get_day(app(at(date(2026, 12, 8), 10))))
    assert (morning["h-daily"]["done_today"], morning["h-count2"]["done_today"]) == (0, 0)


# ---------------------------------------------------------------- Done yesterday (AD-6), at 09:00 on 25 Nov 2026 in Paris
NOW25 = datetime(
    2026, 11, 25, 9, 0, tzinfo=TZ
)  # a Wednesday: h-weekdays (Mon, Wed, Fri) has a target today, not yesterday
BODY = {"kind": "done", "node_id": "h-daily", "done_yesterday": True}


def late_record(store, via="web", actor="person", **more):
    return mod("ops.record").record_event(
        store, {**BODY, "idempotency_key": new_key(), **more}, actor=actor, via=via, now=NOW25
    )


def late_row(store, event_id):
    rows = store.query(
        "MATCH (e:Event {id: $id}) RETURN e.day AS day, e.recorded_late AS late, e.at AS at, e.kind AS kind",
        {"id": event_id},
    )
    assert len(rows) == 1
    return rows[0]


def test_done_yesterday_writes_yesterdays_day_and_recorded_late_and_moves_only_yesterday(store):
    r = late_record(store)
    row = late_row(store, r["events"][0]["id"])
    assert (row["day"], row["late"], row["kind"]) == (D24, True, "done")
    assert row["at"] == NOW25  # the moment is the service's, only the day is yesterday's
    day = mod("ops.day").read_day
    assert nodes_of(day(store, day=D24, now=NOW25))["h-daily"]["done_today"] == 1
    assert nodes_of(day(store, day=D25, now=NOW25))["h-daily"]["done_today"] == 0


def test_a_done_without_done_yesterday_is_not_late_and_lands_on_today(store):  # the twin of the case above
    r = mod("ops.record").record_event(
        store,
        {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()},
        actor="person",
        via="web",
        now=NOW25,
    )
    row = late_row(store, r["events"][0]["id"])
    assert (row["day"], row["late"] in (None, False)) == (D25, True)
    assert nodes_of(mod("ops.day").read_day(store, day=D24, now=NOW25))["h-daily"]["done_today"] == 0


def refused(store, rule, **kw):
    before = counts(store)
    with pytest.raises(mod("ops").OpError) as raised:
        late_record(store, **kw)
    assert raised.value.rule == rule, (raised.value.rule, raised.value.message)
    assert counts(store) == before  # nothing was written


def test_done_yesterday_for_a_node_with_no_target_yesterday_is_refused(store):
    # h-weekdays rests on Tuesday 24 Nov and is scheduled today, so "has a target today" would wrongly allow it
    refused(store, "done_yesterday_needs_a_target_yesterday", node_id="h-weekdays")
    assert late_record(store)["ok"] is True  # must-allow twin: h-daily had a target yesterday


def test_done_yesterday_through_an_ai_is_refused(store):
    refused(store, "nothing_is_recorded_for_an_earlier_day_through_an_ai", via="ai:c-test")
    assert late_record(store, via="cli")["ok"] is True  # must-allow twins: the command line and the web
    assert late_record(store, via="web", node_id="h-count2")["ok"] is True
    ok_today = mod("ops.record").record_event(
        store,
        {"kind": "done", "node_id": "h-slots", "idempotency_key": new_key()},
        actor="person",
        via="ai:c-test",
        now=NOW25,
    )
    assert ok_today["ok"] is True  # and through an AI, a Done for today is still fine


@pytest.mark.parametrize("kind", ["extra", "skipped", "planned_today"])
def test_done_yesterday_is_only_for_done(store, kind):
    refused(store, "done_yesterday_is_only_for_done", kind=kind)
    assert late_record(store)["ok"] is True  # must-allow twin: kind done
