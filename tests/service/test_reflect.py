"""Slice 2f: the morning lines (Appendix C, B1). Written by the tester; the builder never edits tests/.

Names the tests expect:
    POST /api/ops/save_reflection {sleep?, went_well?, differently?, idempotency_key}: the success of 8.1 (HTTP 200).
        The service sets `about_day` to the person's yesterday; the caller cannot send it (HTTP 422 `invalid`). Lines that
        are blank after trimming are dropped. One `reflection` event on Settings carries `about_day` and an `after_json` that
        holds exactly the lines kept. A second save about the same day writes a second event; the one with the highest
        `seq` is that day's entry. All three lines blank: with no entry for the day nothing is written (`ok: true`,
        `events: []`); over an entry an empty entry is written (`after_json` is `{}`). Never refused as already saved.
    GET /api/reflections?from=YYYY-MM-DD&to=YYYY-MM-DD (both days included) -> `{"ok": true, "reflections": [entry, ...]}`:
        the latest entry for each day in the range; an entry is `{about_day: "YYYY-MM-DD", sleep, went_well, differently,
        event_id}` with `null` (or no key) for a line that was not kept. The order of the list is not pinned.
        A malformed date is HTTP 422 `a_date_is_year_month_day`.
    (The tester's choice of the entry's field names: the brief names the function `read_reflections`, not its fields.)
Saves are made with the clock at 09:00 on 25 Nov 2026 in Paris, so yesterday is 24 Nov; nothing depends on the real date.
"""

import json
from datetime import date, datetime

import pytest
from support_record_and_patch import (
    ORIGIN,
    TZ,
    FixedClock,
    bad,
    counts,
    day_body,
    good,
    new_key,
    nodes_of,
    post,
    without_seq,
)

from conftest import day_grid, mod

D24, D25, D26 = date(2026, 11, 24), date(2026, 11, 25), date(2026, 11, 26)
LOADED = datetime(2026, 11, 20, 9, 0, tzinfo=TZ)


def at(day, hour=9, minute=0):
    return FixedClock(day.year, day.month, day.day, hour, minute, tzinfo=TZ)


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    mod("loader").load_grid(s, day_grid(), now=LOADED)
    yield s
    s.close()


@pytest.fixture
def c25(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=at(D25))


def save(c, origin=ORIGIN, **lines):
    return post(c, "save_reflection", {**lines, "idempotency_key": new_key()}, origin)


def reflections(store):
    out = store.query(
        "MATCH (e:Event {kind: 'reflection'})-[:ON]->(s:Settings) "
        "RETURN e.id AS id, e.seq AS seq, e.actor AS actor, e.via AS via, e.about_day AS about_day, "
        "e.after_json AS after_json ORDER BY e.seq"
    )
    for r in out:
        r["lines"] = json.loads(r["after_json"])
        r["about_day"] = str(r["about_day"])[:10]
    return out


def read(c, frm, to):
    r = c.get("/api/reflections", params={"from": frm, "to": to})
    assert r.status_code == 200, (r.status_code, r.text)
    body = r.json()
    assert body["ok"] is True
    return body["reflections"]


def lines_of(entry):
    return {k: entry.get(k) for k in ("sleep", "went_well", "differently")}


# ---------------------------------------------------------------- the save
def test_a_save_writes_one_reflection_event_about_yesterday_with_exactly_the_lines_given(c25, store):
    r = good(save(c25, sleep="ok", went_well="x"))
    assert [e["kind"] for e in r["events"]] == ["reflection"]
    (e,) = reflections(store)
    assert (e["actor"], e["via"], e["about_day"]) == ("person", "web", "2026-11-24")
    assert e["lines"] == {"sleep": "ok", "went_well": "x"}  # exactly those two keys
    assert e["id"] == r["events"][0]["id"]


def test_blank_lines_are_dropped_and_the_third_line_is_kept_when_given(c25, store):
    good(save(c25, sleep="   ", went_well="x", differently="earlier"))
    assert reflections(store)[0]["lines"] == {"went_well": "x", "differently": "earlier"}


def test_the_day_it_is_about_is_the_persons_yesterday_not_the_calendars(client, store):
    late = client(store, allowed_origins=[ORIGIN], clock=at(date(2026, 12, 8), 2, 30))  # still the 7th: about the 6th
    good(save(late, sleep="ok"))
    assert reflections(store)[0]["about_day"] == "2026-12-06"
    day = client(store, allowed_origins=[ORIGIN], clock=at(date(2026, 12, 8), 10))
    good(save(day, sleep="ok"))
    assert (
        reflections(store)[1]["about_day"] == "2026-12-07"
    )  # must-allow twin: from 04:00 on the 8th it is about the 7th


def test_the_command_line_header_records_via_cli(c25, store):
    r = c25.post(
        "/api/ops/save_reflection",
        json={"sleep": "ok", "idempotency_key": new_key()},
        headers={"Intendora-Client": "cli"},
    )
    good(r)
    assert (reflections(store)[0]["actor"], reflections(store)[0]["via"]) == ("person", "cli")


# ---------------------------------------------------------------- a second save, and blank saves (B1)
def test_a_second_save_the_same_day_writes_a_second_event_and_the_latest_is_the_days_entry(c25, store):
    first = good(save(c25, sleep="ok", went_well="x"))
    second = good(save(c25, sleep="better"))
    saved = reflections(store)
    assert [e["id"] for e in saved] == [first["events"][0]["id"], second["events"][0]["id"]]  # both stay
    assert saved[0]["lines"] == {"sleep": "ok", "went_well": "x"}  # the first is not edited
    (entry,) = read(c25, "2026-11-24", "2026-11-24")  # one entry for the day: the latest
    assert entry["about_day"] == "2026-11-24" and entry["event_id"] == second["events"][0]["id"]
    assert lines_of(entry) == {"sleep": "better", "went_well": None, "differently": None}


def test_it_is_never_refused_as_already_saved(c25, store):
    for i in range(3):
        r = save(c25, sleep=f"night {i}")
        assert r.status_code == 200, (i, r.text)
    assert len(reflections(store)) == 3


def test_an_all_blank_first_save_writes_nothing_and_is_ok(c25, store):
    before = counts(store)
    r = good(save(c25, sleep="  ", went_well="", differently="\t"))
    assert r["events"] == [] and r["undo"] is None
    assert counts(store) == before and reflections(store) == []
    assert read(c25, "2026-11-24", "2026-11-24") == []
    # must-allow twins: no line at all is the same, and one real line is written
    assert good(save(c25))["events"] == [] and counts(store) == before
    assert len(good(save(c25, sleep="ok"))["events"]) == 1
    assert counts(store)[0] == before[0] + 1


def test_an_all_blank_save_over_an_entry_writes_an_empty_entry(c25, store):
    good(save(c25, sleep="ok", went_well="x"))
    n = counts(store)[0]
    r = good(save(c25, sleep=" "))
    assert len(r["events"]) == 1 and counts(store)[0] == n + 1
    saved = reflections(store)
    assert len(saved) == 2 and saved[-1]["lines"] == {}  # and the first entry is still in the history
    assert saved[0]["lines"] == {"sleep": "ok", "went_well": "x"}
    (entry,) = read(c25, "2026-11-24", "2026-11-24")
    assert entry["event_id"] == r["events"][0]["id"]
    assert lines_of(entry) == {"sleep": None, "went_well": None, "differently": None}


def test_saving_the_morning_lines_changes_no_count(client, store, c25):  # noqa: ARG001
    nodes_before = without_seq(nodes_of(day_body(store, D25, at(D25))))
    yesterday_before = without_seq(nodes_of(day_body(store, D24, at(D25))))
    good(save(c25, sleep="ok", went_well="x", differently="y"))
    good(save(c25, sleep="again"))
    assert without_seq(nodes_of(day_body(store, D25, at(D25)))) == nodes_before
    assert without_seq(nodes_of(day_body(store, D24, at(D25)))) == yesterday_before
    assert nodes_of(day_body(store, D24, at(D25)))["h-daily"]["done_today"] == 0
    # must-differ: a Done does change the count, so the comparison above could have failed
    post(c25, "record_event", {"kind": "done", "node_id": "h-daily", "idempotency_key": new_key()})
    assert nodes_of(day_body(store, D25, at(D25)))["h-daily"]["done_today"] == 1


def test_a_retry_with_the_same_key_replays_and_writes_no_second_event(c25, store):
    body = {"sleep": "ok", "idempotency_key": "reflect-retry-1"}
    first = good(post(c25, "save_reflection", body))
    again = good(post(c25, "save_reflection", body))
    assert again["result"]["replayed"] is True and again["events"] == first["events"]
    assert len(reflections(store)) == 1
    # must-allow twin: another key is another save
    good(post(c25, "save_reflection", {**body, "idempotency_key": "reflect-retry-2"}))
    assert len(reflections(store)) == 2


# ---------------------------------------------------------------- what the caller may not do
@pytest.mark.parametrize("field", ["about_day", "day", "at"])
def test_the_caller_cannot_set_the_day_it_is_about(c25, store, field):
    before = counts(store)
    r = post(c25, "save_reflection", {"sleep": "ok", field: "2026-11-01", "idempotency_key": new_key()})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid", (r.status_code, r.text)
    assert counts(store) == before
    assert len(good(save(c25, sleep="ok"))["events"]) == 1  # must-allow twin


def test_the_caller_never_sets_who(c25, store):  # noqa: ARG001
    bad(post(c25, "save_reflection", {"sleep": "ok", "actor": "agent:x", "idempotency_key": new_key()}), 422,
        "the_caller_never_sets_who_or_when")  # fmt: skip


def test_a_save_needs_an_idempotency_key_and_a_foreign_origin_is_refused(c25, store):
    before = counts(store)
    bad(post(c25, "save_reflection", {"sleep": "ok"}), 422, "a_command_needs_an_idempotency_key")
    r = save(c25, origin="https://elsewhere.example", sleep="ok")
    assert r.status_code == 403, (r.status_code, r.text)
    assert counts(store) == before


# ---------------------------------------------------------------- reading
def test_read_reflections_gives_the_latest_entry_of_each_day_in_the_range_both_ends_included(client, store):
    good(save(client(store, allowed_origins=[ORIGIN], clock=at(D25)), sleep="a"))  # about the 24th
    c26 = client(store, allowed_origins=[ORIGIN], clock=at(D26))
    good(save(c26, sleep="b"))
    good(save(c26, sleep="b2"))  # about the 25th, twice
    both = read(c26, "2026-11-24", "2026-11-25")
    assert sorted((e["about_day"], e["sleep"]) for e in both) == [("2026-11-24", "a"), ("2026-11-25", "b2")]
    assert [(e["about_day"], e["sleep"]) for e in read(c26, "2026-11-25", "2026-11-25")] == [("2026-11-25", "b2")]
    assert read(c26, "2026-11-01", "2026-11-23") == []  # must-allow twins above: a range with entries is not empty
    assert read(c26, "2026-11-26", "2026-11-30") == []


def test_a_bad_date_in_the_range_is_422(c25):
    for params in ({"from": "yesterday", "to": "2026-11-25"}, {"from": "2026-11-24", "to": "25/11/2026"}):
        r = c25.get("/api/reflections", params=params)
        assert r.status_code == 422, (params, r.status_code, r.text)
        assert r.json()["error"]["rule"] == "a_date_is_year_month_day"
    assert c25.get("/api/reflections", params={"from": "2026-11-24", "to": "2026-11-25"}).status_code == 200
