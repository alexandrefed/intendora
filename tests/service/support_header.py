"""Slice 2i: the grid and helpers shared by test_header.py. Written by the tester; the builder never edits tests/.

Names the tests expect (architecture 9.3, 7.5, 8.2, 8.4; slice 2i):
    GET /api/day -> header: the ten fields of 9.3 and the eleventh of step 7e (`what_mattered_done`), each present with its empty value when it does not apply
        nothing_scheduled, morning_strip, marked_through_ai, review_due_today, low_capacity, low_capacity_suggested,
        obstacle_plans, setup, proposals_waiting, agent_work_waiting
    morning_strip: null, or {yesterday_open: [{node_id, title}...], morning_sentence, grid_time_and_place}
    marked_through_ai: [{event_id, node_id, connection_name, at}], connection_name = the id after `ai:` (until step 5)
    review_due_today: [{node_id, title}...], the monthly revision first, then the weekly review
    low_capacity: {active, list_empty, worst_day_note}
    setup: {complete, next_session (an int 1..8, or null), label (null)}
    POST /api/ops/set_low_capacity {on: true|false, idempotency_key}   the person in the app
        a write result of 2d; events is [] when nothing changes (a second on, an off while off)
        undo is {operation: "reverse_event", event_id} for the event it wrote; reverse_event restores the full day
    Done yesterday (2f): record_event with done_yesterday: true.
    A reverse of a low_capacity event is the existing `reverse_event` operation.

Choices of the tester (the brief left them open), each also said in the tester's report:
  * "Yesterday" and "two days ago" are placed with clients whose clock is that day (CLOCK_SUN, CLOCK_SAT: the service stamps the
    day), then every read is on Monday 2026-12-07 (CLOCK_MON), the way the 2d tests stand.
  * A read as an AI or an agent goes through `read_day(store, actor=, via=, now=)`, because the HTTP door always reads as web.
  * The two `*_shown_day` marks are written by raw Cypher, once as a date and once as ISO text: both mean the same day.
  * Entries of `yesterday_open` and `review_due_today` are dicts holding `node_id` and `title`.

The grid is `header_grid(...)` (invented data), Europe/Paris, day start 04:00. Monday 2026-12-07 is the first Monday of December.
    centre g-centre (obstacles: one `when`/`i_will` pair); ring g-a (position 1) and g-park (position 2, live: false)
    under g-a, positions 1 to 7 (one more, the Step s-other at 8, only with `step=True`):
        1 h-w1 "Walk" daily 1 (worst day)        2 h-w2 "Stretch" daily 2 (worst day)
        3 h-w3 "Tuesday swim" Tuesday only (worst day)
        4 h-o1 "Read" daily 1                    5 h-o2 "Write" daily 1
        6 h-weekly "Weekly review" role weekly_review, Mondays   7 h-monthly "Monthly revision" role monthly_revision, first Monday
    under g-park: h-wpark "Parked walk" daily (listed in the worst day, but its branch is parked)
    `daily=False` makes every Habit a Monday-only one (so Saturday, Sunday and Tuesday hold no target at all).
    `worst=()` empties the worst-day list; `bare=True` drops the obstacles, the role Habits, the sentences and the note.
"""

import copy
from datetime import date
from datetime import datetime as _dt

from support_record_and_patch import (
    CLOCK_MON,
    CLOCK_TUE,
    LOADED_AT,
    NOW_MON,
    ORIGIN,
    TZ,
    FixedClock,
    new_key,
)

from conftest import mod

CLOCK_SAT = FixedClock(2026, 12, 5, 10, 0, tzinfo=TZ)
CLOCK_SUN = FixedClock(2026, 12, 6, 10, 0, tzinfo=TZ)
CLOCK_FRI = FixedClock(2026, 12, 4, 10, 0, tzinfo=TZ)
CLOCK_MON_14 = FixedClock(2026, 12, 14, 10, 0, tzinfo=TZ)  # the second Monday: the weekly review, not the monthly one
MON, SUN, SAT = date(2026, 12, 7), date(2026, 12, 6), date(2026, 12, 5)

HEADER_KEYS = {
    "nothing_scheduled", "morning_strip", "marked_through_ai", "review_due_today", "low_capacity",
    "low_capacity_suggested", "obstacle_plans", "setup", "proposals_waiting", "agent_work_waiting", "what_mattered_done", "palette", "reviews_done_today", "day_minutes", "kept_for_later", "met",
}  # fmt: skip
WHEN, I_WILL = "I feel tired in the evening", "put my shoes by the door"
SENTENCE, PLACE, NOTE = "Begin small today.", "After coffee, at the desk.", "Walk and sleep."
AGENT_X = ("agent:x", "cli")
AI_C_TEST = ("person", "ai:c-test")


def header_grid(daily=True, worst=("h-w1", "h-w2", "h-w3", "h-wpark"), step=False, bare=False):
    base = {"important": False, "urgent": False, "owner": "person"}
    only_monday = {"kind": "weekdays", "weekdays": ["monday"]}

    def habit(node_id, title, target=1, schedule=None, **kw):
        sch = schedule or {"kind": "daily"}
        if not daily:
            sch = only_monday
        return {"id": node_id, "type": "Habit", "title": title, "minimum": "One minute.", "daily_target": target,
                "mode": "count", "time_slots": [], "schedule": sch, **base, **kw}  # fmt: skip

    def goal(node_id, **kw):
        return {"role": "later", "id": node_id, "type": "Goal", "title": node_id, "test_of_done": "Done when it is done.", "live": True,
                **base, **kw}  # fmt: skip

    def sup(frm, to, position, rank=1):
        return {"type": "SUPPORTS", "from": frm, "to": to, "reason": f"{frm} helps {to}", "position": position,
                "rank": rank}  # fmt: skip

    centre = {**goal("g-centre"), "centre": True, "role": "centre", "test_of_done": "Everything above is true."}
    del centre["live"]
    if not bare:
        centre["obstacles"] = [{"when": WHEN, "i_will": I_WILL}]
    nodes = [
        centre, goal("g-a"), {**goal("g-park"), "live": False},
        habit("h-w1", "Walk"), habit("h-w2", "Stretch", target=2),
        habit("h-w3", "Tuesday swim", schedule={"kind": "weekdays", "weekdays": ["tuesday"]}),
        habit("h-o1", "Read"), habit("h-o2", "Write"),
        habit("h-wpark", "Parked walk"),
    ]  # fmt: skip
    links = [
        sup("g-a", "g-centre", 1), sup("g-park", "g-centre", 2, rank=2),
        sup("h-w1", "g-a", 1), sup("h-w2", "g-a", 2), sup("h-w3", "g-a", 3), sup("h-o1", "g-a", 4),
        sup("h-o2", "g-a", 5), sup("h-wpark", "g-park", 1),
    ]  # fmt: skip
    if not bare:
        nodes += [
            habit("h-weekly", "Weekly review", schedule={"kind": "weekdays", "weekdays": ["monday"]},
                  role="weekly_review"),
            habit("h-monthly", "Monthly revision", schedule={"kind": "monthly", "nth": 1, "weekday": "monday"},
                  role="monthly_revision"),
        ]  # fmt: skip
        links += [sup("h-weekly", "g-a", 6), sup("h-monthly", "g-a", 7)]
    if step:
        nodes.append({"id": "s-other", "type": "Step", "title": "Other step", **base})
        links.append(sup("s-other", "g-a", 8))
    settings = {"time_zone": "Europe/Paris", "day_start": "04:00", "worst_day": list(worst)}
    if not bare:
        settings.update(morning_sentence=SENTENCE, grid_time_and_place=PLACE, worst_day_note=NOTE)
    return {"format": "intendora-grid/1", "settings": settings, "nodes": copy.deepcopy(nodes), "links": links}


def open_header(path, **kw):
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, header_grid(**kw), now=LOADED_AT)
    return s


# ---------------------------------------------------------------- reading
def day_json(c, date_=None):
    r = c.get("/api/day", params={"date": date_} if date_ else None)
    assert r.status_code == 200, r.text
    return r.json()


def header_of_door(c):
    return day_json(c)["header"]


def node_of(c, node_id):
    found = [n for n in day_json(c)["nodes"] if n["node_id"] == node_id]
    assert len(found) == 1, f"{node_id} has no square on the day"
    return found[0]


def nodes_by_id(body):
    return {n["node_id"]: n for n in body["nodes"]}


def without_seq(states):
    return {i: {k: v for k, v in s.items() if k != "seq"} for i, s in states.items()}


def ids_of(entries):
    return [e["node_id"] for e in entries]


def as_reader(store, actor, via, now=NOW_MON):
    """The day as an AI (`ai:c-test`) or an agent (`agent:x`) reads it: the header only."""
    return mod("ops.day").read_day(store, actor=actor, via=via, now=now)["header"]


def read_header_as(store, who):
    return as_reader(store, *who)


# ---------------------------------------------------------------- raw state (the brief allows raw Cypher here)
def set_setting(store, name, value):
    rows = store.query(f"MATCH (s:Settings {{key:'settings'}}) SET s.{name} = $v RETURN count(s) AS n", {"v": value})
    assert rows[0]["n"] == 1


def add_proposal(store, pid, status):
    store.query(
        "CREATE (p:Proposal {id:$id, status:$status, kind:'node'}) RETURN p.id AS id", {"id": pid, "status": status}
    )


# ---------------------------------------------------------------- writing
def set_low(c, on=True, k=None, **more):
    return c.post(
        "/api/ops/set_low_capacity",
        json={"on": on, "idempotency_key": k or new_key(), **more},
        headers={"Origin": ORIGIN},
    )


def done_yesterday(c, node_id, k=None):
    return c.post(
        "/api/ops/record_event",
        json={"kind": "done", "node_id": node_id, "done_yesterday": True, "idempotency_key": k or new_key()},
        headers={"Origin": ORIGIN},
    )


def cli_done(c, node_id):
    """The person's Done through the command line (no Origin, `Intendora-Client: cli`)."""
    return c.post(
        "/api/ops/record_event",
        json={"kind": "done", "node_id": node_id, "idempotency_key": new_key()},
        headers={"Intendora-Client": "cli"},
    )


def at_of(entry):
    return _dt.fromisoformat(entry["at"])


__all__ = ["CLOCK_MON", "CLOCK_TUE"]
