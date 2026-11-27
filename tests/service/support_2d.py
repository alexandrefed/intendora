"""Slice 2d: the helpers shared by test_record.py and test_patch.py. Written by the tester; the builder never edits tests/.

Names the tests expect (stated in the slice plan, "Names every slice shares", and in the brief of slice 2d):
    POST /api/ops/<operation> on `intendora.web.app.create_app(store, label=, allowed_origins=, clock=)`, JSON body.
        record_event   {kind, node_id, time_slot?, note?, evidence?, idempotency_key}   kind: done, skipped, planned_today, extra
        reverse_event  {event_id, idempotency_key}
        mark_delivered {node_id, idempotency_key}
    A success is HTTP 200 and {ok: true, result, events: [{id, seq, kind}], undo, patch: {base_seq, nodes, cells, header}, seq}.
    A refusal is the one error shape of 8.1 with HTTP_STATUS (invalid 422, refused 409, not_found 404, internal 500) and,
    for a foreign Origin only, 403.

Choices of the tester (the brief left them open), each also said in the tester's report:
  * `clock=` is passed a `FixedClock`: a datetime that is ALSO callable (calling it returns a plain aware datetime), so the
    builder may treat the argument as the instant itself or as a function returning it. Both readings work.
  * The week the tests stand on: 2026-12-07 is a Monday and the first Monday of its month (every Habit but h-parked has
    a target), 2026-12-08 is the Tuesday (h-weekdays and h-monthly rest, h-daily does not), 2026-12-09 is the Wednesday.
  * Success is HTTP 200 (the brief fixes no other code).
  * `patch.nodes` is a list of full node states, `patch.cells` a list of {cell, node_id}, `patch.header` a dict of the
    header fields that changed. None of the three operations of 2d can change a cell or a header field, so the tests
    pin `cells == []` and `header == {}` as the exact difference (a builder that returns the whole header fails).
"""

import itertools
from datetime import date, datetime
from zoneinfo import ZoneInfo

from conftest import day_grid, mod

TZ = ZoneInfo("Europe/Paris")
MON, TUE, WED = date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9)
NOW_MON = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
NOW_TUE = datetime(2026, 12, 8, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
ORIGIN = "http://testserver"
CODES = {422: "invalid", 409: "refused", 404: "not_found", 500: "internal"}


class FixedClock(datetime):
    """A datetime that can also be called, so `clock=` works whether the service reads it as a value or as a function."""

    def __call__(self):
        return datetime(
            self.year, self.month, self.day, self.hour, self.minute, self.second, self.microsecond, tzinfo=self.tzinfo
        )


CLOCK_MON = FixedClock(2026, 12, 7, 10, 0, tzinfo=TZ)
CLOCK_TUE = FixedClock(2026, 12, 8, 10, 0, tzinfo=TZ)


# ---------------------------------------------------------------- stores
def open_loaded(path):
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, day_grid(), now=LOADED_AT)
    return s


def counts(store):
    """(how many events, Meta.seq): taken before and after every write, so a write that wrote nothing is visible."""
    events = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    return events, store.query("MATCH (m:Meta {key:'schema'}) RETURN m.seq AS seq")[0]["seq"]


def stored(store, event_id):
    """The one stored event with this id: its own fields and the id of the node it is ON."""
    rows = store.query(
        "MATCH (e:Event {id:$id})-[:ON]->(n:Node) RETURN e.kind AS kind, e.seq AS seq, e.actor AS actor, e.via AS via, "
        "e.day AS day, e.at AS at, e.idempotency_key AS key, e.time_slot AS time_slot, e.note AS note, "
        "e.evidence AS evidence, n.id AS node_id",
        {"id": event_id},
    )
    assert len(rows) == 1, f"event {event_id} is not stored exactly once ON a node: {rows}"
    return rows[0]


def reversed_by(store, undone_id):
    """The ids of the events that the event `undone_id` REVERSES."""
    rows = store.query("MATCH (:Event {id:$id})-[:REVERSES]->(b:Event) RETURN b.id AS id", {"id": undone_id})
    return [r["id"] for r in rows]


def delivered_at(store, node_id):
    rows = store.query("MATCH (n:Node {id:$id}) RETURN n.delivered_at AS at", {"id": node_id})
    assert len(rows) == 1, node_id
    return rows[0]["at"]


# ---------------------------------------------------------------- the day, read the way the tests compare it
def day_body(store, day=MON, now=NOW_MON):
    return mod("ops.day").read_day(store, day=day, now=now)


def nodes_of(body):
    nodes = body["nodes"]
    return dict(nodes) if isinstance(nodes, dict) else {n["node_id"]: n for n in nodes}


def without_seq(states):
    return {i: {k: v for k, v in s.items() if k != "seq"} for i, s in states.items()}


# ---------------------------------------------------------------- the door
_keys = itertools.count(1)


def new_key():
    return f"probe-{next(_keys):05d}"


def post(c, operation, body, origin=ORIGIN):
    """POST one operation. `origin=None` sends no Origin header at all (the command line)."""
    headers = {} if origin is None else {"Origin": origin}
    return c.post(f"/api/ops/{operation}", json=body, headers=headers)


def record(c, kind, node_id, key=None, origin=ORIGIN, **more):
    return post(
        c, "record_event", {"kind": kind, "node_id": node_id, "idempotency_key": key or new_key(), **more}, origin
    )


def reverse(c, event_id, key=None, origin=ORIGIN):
    return post(c, "reverse_event", {"event_id": event_id, "idempotency_key": key or new_key()}, origin)


def deliver(c, node_id, key=None, origin=ORIGIN):
    return post(c, "mark_delivered", {"node_id": node_id, "idempotency_key": key or new_key()}, origin)


def good(response):
    """A success: HTTP 200 and the write-result shape of 8.1. Returns the body."""
    assert response.status_code == 200, (response.status_code, response.text)
    body = response.json()
    assert body["ok"] is True, body
    assert {"result", "events", "undo", "patch", "seq"} <= set(body), sorted(body)
    assert set(body["patch"]) == {"base_seq", "nodes", "cells", "header"}, sorted(body["patch"])
    assert all(set(e) == {"id", "seq", "kind"} for e in body["events"]), body["events"]
    return body


def bad(response, status, rule, *, field=None, message=None):
    """A refusal in the one error shape, with this HTTP status and this rule id. Returns the error."""
    assert response.status_code == status, (response.status_code, response.text)
    body = response.json()
    assert body["ok"] is False and "patch" not in body, body
    err = body["error"]
    assert {"code", "rule", "message", "field", "fix", "nothing_written"} <= set(err), sorted(err)
    assert err["rule"] == rule, err
    if status in CODES:
        assert err["code"] == CODES[status], err
    assert err["nothing_written"] is True, err
    if field is not None:
        assert err["field"] == field, err
    if message is not None:
        assert err["message"] == message, err
    return err
