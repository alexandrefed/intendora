"""Slice 2g: the day roll (AD-17, 7.4, 8.4, Appendix C B6). Written by the tester; the builder never edits tests/.

Names the tests expect (the plan's "Names every slice shares" and the brief of slice 2g):
    intendora.ops.roll.roll_day(store, now=None)      idempotent; records the day in `Meta.rolled_through`; one transaction
    intendora.ops.node_read.read_node(store, node_id, now=None)   -> {node, links, left_grid: [ids], waiting: [ids]}
    GET /api/node/<id>   200 with that shape (plus whatever else), or 404 `no_such_node` in the one error shape
    The roll runs before every operation (inside run.read and run.write), before the plain page's layout read
    (GET /api/grid), and when the app starts (its lifespan, read through `create_app(clock=...)`).

The grid is `roll_grid()` of conftest: `day_grid()` plus the Milestone `m-roll` (a ring node) with Steps s-r1 to s-r5 at
positions 1 to 5 (ranks 1 to 5), the waiting successors s-r1-next (own reason) and s-r4-next (none), and under m-roll the
positionless s-wait-a (rank 5), s-wait-b (rank 2) and s-no-wait (rank 0, NOT waiting). `open_rolled` makes s-wait-a,
s-wait-b, s-waits (under g-b) and s-wait-nopos (under g-a) `waiting: true`. D is Monday 2026-12-07, D+1 Tuesday.

Choices of the tester (the brief left them open):
  * A Step that left keeps `position_was` (its old position) and `left_grid_on` (the day the roll ran for, here D+1).
    The tests pin `left_grid_on` only for a one-day roll, not for a jump of several days.
  * Each Step leaving is exactly one `changed` event ON that Step carrying the link's id (`link_id`). A waiting node that
    gains a position is exactly one event ON that node. A successor with a reason is exactly one `replaced` event ON the
    successor; its `before_json` holds `placement_reason` and `placement_reason_source`.
  * A pending day start due that day is exactly one `changed` event ON the Settings record.
  * `roll_day`'s return value is not pinned (the brief says only "the changes it made"); the store is.
  * `read_node` takes `now=` like `read_day`. `node` carries the node's id as `id` or `node_id`.
  * "target 0" of a Step that waits again is read as: it is in no cell of the day and absent from its `nodes`.
  * A Step whose done was undone is no longer listed under `left_grid`.
Each must-refuse sits beside a must-allow twin; a test that passes today (before the roll exists) is a guard and says so.
"""

from datetime import date, datetime

import pytest
from support_record_and_patch import (
    CLOCK_MON,
    CLOCK_TUE,
    LOADED_AT,
    NOW_MON,
    NOW_TUE,
    ORIGIN,
    TZ,
    FixedClock,
    bad,
    counts,
    deliver,
    good,
    new_key,
    nodes_of,
    post,
    record,
    reverse,
)

from conftest import mod, roll_grid

MON, TUE, WED, THU = date(2026, 12, 7), date(2026, 12, 8), date(2026, 12, 9), date(2026, 12, 10)
WAITING_LINKS = (("s-wait-a", "m-roll"), ("s-wait-b", "m-roll"), ("s-waits", "g-b"), ("s-wait-nopos", "g-a"))
SUCCESSOR_REASON = "Starts right after the first step."


def at(day, hour=10, minute=0):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ)


def clock(day, hour=10, minute=0):
    return FixedClock(day.year, day.month, day.day, hour, minute, tzinfo=TZ)


# ---------------------------------------------------------------- the store and what the tests read from it
def set_waiting(store, child, parent, value):
    rows = store.query(
        "MATCH (:Node {id:$c})-[r:SUPPORTS]->(:Node {id:$p}) SET r.waiting = $w RETURN count(r) AS n",
        {"c": child, "p": parent, "w": value},
    )
    assert rows[0]["n"] == 1, (child, parent, rows)


def open_rolled(path):
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, roll_grid(), now=LOADED_AT)
    for child, parent in WAITING_LINKS:
        set_waiting(s, child, parent, True)
    return s


@pytest.fixture
def store(tmp_path):
    s = open_rolled(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def app(client, store):
    return lambda clk: client(store, allowed_origins=[ORIGIN], clock=clk)


def links(store, child, parent):
    rows = store.query(
        "MATCH (:Node {id:$c})-[r:SUPPORTS]->(:Node {id:$p}) RETURN properties(r) AS p ORDER BY r.id",
        {"c": child, "p": parent},
    )
    return [r["p"] for r in rows]


def link(store, child, parent):
    found = links(store, child, parent)
    assert len(found) == 1, (child, parent, found)
    return found[0]


def node_props(store, node_id):
    rows = store.query("MATCH (n:Node {id:$id}) RETURN properties(n) AS p", {"id": node_id})
    assert len(rows) == 1, node_id
    return rows[0]["p"]


def day_of_text(value):
    return None if value is None else str(value)[:10]


def rolled_through(store):
    return day_of_text(store.query("MATCH (m:Meta {key:'schema'}) RETURN m.rolled_through AS d")[0]["d"])


def roll_events(store):
    """Every event the roll wrote (via `day_start`), in order, with the id of the node or record it is ON."""
    return store.query(
        "MATCH (e:Event)-[:ON]->(n) WHERE e.via = 'day_start' "
        "RETURN e.id AS id, e.seq AS seq, e.kind AS kind, e.actor AS actor, e.via AS via, e.op AS op, "
        "e.link_id AS link_id, e.before_json AS before_json, e.after_json AS after_json, coalesce(n.id, n.key) AS on "
        "ORDER BY e.seq"
    )


def settings_of(store):
    return store.query("MATCH (s:Settings {key:'settings'}) RETURN properties(s) AS p")[0]["p"]


def cell_of(body, node_id):
    return next((c["cell"] for c in body["cells"] if c["node_id"] == node_id), None)


def holder(body, cell):
    found = [c["node_id"] for c in body["cells"] if c["cell"] == cell]
    assert len(found) == 1, cell
    return found[0]


def day_json(c):
    r = c.get("/api/day")
    assert r.status_code == 200, r.text
    return r.json()


def node_json(c, node_id):
    r = c.get(f"/api/node/{node_id}")
    assert r.status_code == 200, (r.status_code, r.text)
    body = r.json()
    assert {"node", "links", "left_grid", "waiting"} <= set(body), sorted(body)
    return body


def read_mon(store):
    """The day on Monday as the first operation of the test's Monday (so a roll for D, which has nothing to move, runs)."""
    return mod("ops.day").read_day(store, now=NOW_MON)


def done_on_monday(store, app, *node_ids, kind="done"):
    """Record `kind` on each node on Monday. Returns the Monday day read and the ids of the events written."""
    c = app(CLOCK_MON)
    ids = [good(record(c, kind, node_id))["events"][0]["id"] for node_id in node_ids]
    return read_mon(store), ids


def roll_tuesday(store):
    mod("ops.day").read_day(store, now=NOW_TUE)


def first_roll_effects(store, n0):
    """Events written since `n0 = counts(store)`: they are all the roll's, and Meta.seq grew by exactly their number."""
    written = roll_events(store)
    assert written, "the roll wrote no event at all"
    n1 = counts(store)
    assert (n1[0] - n0[0], n1[1] - n0[1]) == (len(written), len(written)), (n0, n1, len(written))
    return written


# ---------------------------------------------------------------- guard: the grid the tests stand on (true before the roll)
def test_the_grid_the_roll_tests_stand_on_is_what_they_say(store):
    mon = read_mon(store)
    for i in range(1, 6):
        assert cell_of(mon, f"s-r{i}") is not None, f"s-r{i} has no square on Monday"
    for waiting in ("s-wait-a", "s-wait-b", "s-no-wait", "s-r1-next", "s-r4-next"):
        assert cell_of(mon, waiting) is None, waiting
    assert [link(store, f"s-r{i}", "m-roll").get("position") for i in range(1, 6)] == [1, 2, 3, 4, 5]
    assert {c: link(store, c, "m-roll").get("waiting") for c in ("s-wait-a", "s-wait-b", "s-no-wait")} == {
        "s-wait-a": True, "s-wait-b": True, "s-no-wait": False,
    }  # fmt: skip
    assert node_props(store, "s-r1-next")["placement_reason"] == SUCCESSOR_REASON
    assert roll_events(store) == []


# ---------------------------------------------------------------- A. a Step done on D leaves its square on D+1
TRIGGERS = {
    "read_day_function": (lambda store, app: mod("ops.day").read_day(store, now=NOW_TUE), 0),  # noqa: ARG005
    "get_api_day": (lambda store, app: app(CLOCK_TUE).get("/api/day"), 0),  # noqa: ARG005
    "a_write": (lambda store, app: good(record(app(CLOCK_TUE), "done", "h-daily")), 1),  # noqa: ARG005
}


@pytest.mark.parametrize("trigger", sorted(TRIGGERS))
def test_a_step_done_on_d_leaves_its_square_at_the_first_operation_of_d_plus_1_and_keeps_its_link(store, app, trigger):
    mon, _ids = done_on_monday(store, app, "s-r2")
    square = cell_of(mon, "s-r2")
    assert square is not None
    old = link(store, "s-r2", "m-roll")
    assert old.get("position") == 2 and "position_was" not in old and old.get("ended_at") is None
    n0 = counts(store)
    run_it, own = TRIGGERS[trigger]
    run_it(store, app)
    after = link(store, "s-r2", "m-roll")  # exactly one link: nothing retired, nothing copied
    assert after["id"] == old["id"]
    assert after.get("position") is None, "the Step still holds its square"
    assert after.get("position_was") == 2 and day_of_text(after.get("left_grid_on")) == "2026-12-08"
    assert after.get("ended_at") is None, "the roll ended the link: the Milestone would lose the Step (A-26)"
    tue = day_json(app(CLOCK_TUE))
    assert cell_of(tue, "s-r2") is None and "s-r2" not in nodes_of(tue)
    assert "s-r2" in node_json(app(CLOCK_TUE), "m-roll")["left_grid"]
    written = roll_events(store)
    mine = [e for e in written if e["on"] == "s-r2"]
    assert len(mine) == 1 and mine[0]["kind"] == "changed" and mine[0]["link_id"] == old["id"]
    n1 = counts(store)
    assert (n1[0] - n0[0], n1[1] - n0[1]) == (len(written) + own, len(written) + own)
    assert rolled_through(store) == "2026-12-08"


@pytest.mark.parametrize("now", [at(MON, 22), at(TUE, 3, 59)], ids=["same_evening", "before_the_day_start"])
def test_a_step_done_today_keeps_its_square_until_the_next_day_start(store, app, now):  # guard before the roll exists
    done_on_monday(store, app, "s-r2")
    n0 = counts(store)
    mod("ops.day").read_day(store, now=now)
    kept = link(store, "s-r2", "m-roll")
    assert kept.get("position") == 2 and "position_was" not in kept and "left_grid_on" not in kept
    assert roll_events(store) == [] and counts(store) == n0
    assert cell_of(day_json(app(FixedClock(now.year, now.month, now.day, now.hour, now.minute, tzinfo=TZ))), "s-r2")
    assert roll_events(store) == [] and counts(store) == n0  # the day read above rolled nothing either


def test_the_roll_waits_for_the_day_start_not_for_midnight_and_then_runs(store, app):
    done_on_monday(store, app, "s-r2")
    mod("ops.day").read_day(store, now=at(TUE, 3, 59))  # still Monday for the person
    assert link(store, "s-r2", "m-roll").get("position") == 2
    mod("ops.day").read_day(store, now=at(TUE, 4, 0))  # the new day begins
    assert link(store, "s-r2", "m-roll").get("position") is None
    assert rolled_through(store) == "2026-12-08"


def test_a_skipped_step_leaves_the_same_way(store, app):
    done_on_monday(store, app, "s-r2", kind="skipped")
    old = link(store, "s-r2", "m-roll")
    assert old.get("position") == 2
    n0 = counts(store)
    roll_tuesday(store)
    after = link(store, "s-r2", "m-roll")
    assert after.get("position") is None and after.get("position_was") == 2
    assert day_of_text(after.get("left_grid_on")) == "2026-12-08" and after.get("ended_at") is None
    assert "s-r2" in node_json(app(CLOCK_TUE), "m-roll")["left_grid"]
    assert len([e for e in first_roll_effects(store, n0) if e["on"] == "s-r2"]) == 1


# ---------------------------------------------------------------- service start (the app's lifespan)
def test_the_service_start_rolls_before_any_request(store, app):
    done_on_monday(store, app, "s-r2")
    n0 = counts(store)
    with app(CLOCK_TUE):  # entering the client runs the app's startup; no request has been made
        after = link(store, "s-r2", "m-roll")
        assert after.get("position") is None and after.get("position_was") == 2
        assert after.get("ended_at") is None and day_of_text(after.get("left_grid_on")) == "2026-12-08"
        assert len([e for e in first_roll_effects(store, n0) if e["on"] == "s-r2"]) == 1
        assert rolled_through(store) == "2026-12-08"


def test_a_service_start_on_the_same_day_moves_nothing(store, app):  # guard before the roll exists
    done_on_monday(store, app, "s-r2")
    n0 = counts(store)
    with app(CLOCK_MON):
        kept = link(store, "s-r2", "m-roll")
        assert kept.get("position") == 2 and "position_was" not in kept
        assert roll_events(store) == [] and counts(store) == n0


# ---------------------------------------------------------------- B. who takes the freed position: the Step's own successor
def test_a_successor_with_its_own_reason_takes_the_position_with_that_reason_and_source(store, app):
    mon, _ids = done_on_monday(store, app, "s-r1")
    square = cell_of(mon, "s-r1")
    old = link(store, "s-r1", "m-roll")
    n0 = counts(store)
    roll_tuesday(store)
    taken = link(store, "s-r1-next", "m-roll")
    assert taken.get("position") == 1 and taken["reason"] == SUCCESSOR_REASON and taken["reason_source"] == "person"
    assert taken.get("waiting") in (None, False) and taken.get("ended_at") is None and taken["parent_id"] == "m-roll"
    assert taken["id"] != old["id"]
    props = node_props(store, "s-r1-next")
    assert "placement_reason" not in props and "placement_reason_source" not in props
    assert holder(day_json(app(CLOCK_TUE)), square) == "s-r1-next"
    # the Step itself left and kept its link
    assert (
        link(store, "s-r1", "m-roll").get("position") is None and link(store, "s-r1", "m-roll").get("position_was") == 1
    )
    # the successor beat the waiting nodes, who still wait
    for waiting in ("s-wait-a", "s-wait-b"):
        w = link(store, waiting, "m-roll")
        assert w.get("position") is None and w["waiting"] is True, waiting
    written = first_roll_effects(store, n0)
    replaced = [e for e in written if e["kind"] == "replaced"]
    assert len(replaced) == 1 and replaced[0]["on"] == "s-r1-next"
    assert SUCCESSOR_REASON in (replaced[0]["before_json"] or "")
    assert "placement_reason_source" in (replaced[0]["before_json"] or "")
    assert len([e for e in written if e["on"] == "s-r1"]) == 1


def test_a_successor_without_a_reason_carries_the_old_one(store, app):
    mon, _ids = done_on_monday(store, app, "s-r4")
    square = cell_of(mon, "s-r4")
    old = link(store, "s-r4", "m-roll")
    assert "placement_reason" not in node_props(store, "s-r4-next")
    n0 = counts(store)
    roll_tuesday(store)
    taken = link(store, "s-r4-next", "m-roll")
    assert taken.get("position") == 4 and taken["reason"] == old["reason"] == "s-r4 helps m-roll"
    assert taken["reason_source"] == f"carried:{old['id']}"
    assert taken.get("waiting") in (None, False) and taken.get("ended_at") is None
    assert holder(day_json(app(CLOCK_TUE)), square) == "s-r4-next"
    assert len([e for e in first_roll_effects(store, n0) if e["on"] == "s-r4-next"]) >= 1


def test_a_successor_with_a_positionless_link_to_the_parent_reuses_that_link(store, app):  # choice 18
    store.query(
        "MATCH (c:Node {id:'s-r1-next'}), (p:Node {id:'m-roll'}) CREATE (c)-[r:SUPPORTS]->(p) "
        "SET r = {id:'l-waiting-before', parent_id:'m-roll', reason:'A reason it already had.', "
        "reason_source:'person', rank:9, waiting:true} RETURN count(r) AS n"
    )
    done_on_monday(store, app, "s-r1")
    roll_tuesday(store)
    only = link(store, "s-r1-next", "m-roll")  # one link, not two
    assert only["id"] == "l-waiting-before" and only.get("position") == 1
    assert only.get("waiting") in (None, False) and only.get("ended_at") is None
    assert "placement_reason" not in node_props(store, "s-r1-next")


# ---------------------------------------------------------------- C. no successor: the waiting node with the lowest rank
def test_without_a_successor_the_waiting_node_with_the_lowest_rank_takes_the_position(store, app):
    mon, _ids = done_on_monday(store, app, "s-r2")
    square = cell_of(mon, "s-r2")
    n0 = counts(store)
    roll_tuesday(store)
    taker = link(store, "s-wait-b", "m-roll")  # rank 2, though its id sorts after s-wait-a (rank 5)
    assert taker.get("position") == 2 and taker.get("waiting") in (None, False) and taker.get("ended_at") is None
    assert taker["reason"] == "s-wait-b helps m-roll"
    loser = link(store, "s-wait-a", "m-roll")
    assert loser.get("position") is None and loser["waiting"] is True
    assert link(store, "s-no-wait", "m-roll").get("position") is None  # positionless is not the same as waiting
    for child, parent in (("s-waits", "g-b"), ("s-wait-nopos", "g-a")):  # rank 0 but another parent
        other = link(store, child, parent)
        assert other.get("position") is None and other["waiting"] is True, child
    assert holder(day_json(app(CLOCK_TUE)), square) == "s-wait-b"
    written = first_roll_effects(store, n0)
    assert len([e for e in written if e["on"] == "s-wait-b"]) == 1
    assert {e["on"] for e in written} == {"s-r2", "s-wait-b"}
    assert node_json(app(CLOCK_TUE), "m-roll")["waiting"] == ["s-wait-a"]


def test_a_rank_tie_goes_to_the_lower_node_id(store, app):
    store.query("MATCH (:Node {id:'s-wait-a'})-[r:SUPPORTS]->() SET r.rank = 3 RETURN count(r) AS n")
    store.query("MATCH (:Node {id:'s-wait-b'})-[r:SUPPORTS]->() SET r.rank = 3 RETURN count(r) AS n")
    done_on_monday(store, app, "s-r2")
    roll_tuesday(store)
    assert link(store, "s-wait-a", "m-roll").get("position") == 2
    assert link(store, "s-wait-b", "m-roll").get("position") is None


def test_with_nothing_waiting_the_position_stays_empty(store, app):
    set_waiting(store, "s-wait-a", "m-roll", False)
    set_waiting(store, "s-wait-b", "m-roll", False)
    mon, _ids = done_on_monday(store, app, "s-r2")
    square = cell_of(mon, "s-r2")
    n0 = counts(store)
    roll_tuesday(store)
    assert holder(day_json(app(CLOCK_TUE)), square) is None
    for child in ("s-wait-a", "s-wait-b", "s-no-wait"):
        assert link(store, child, "m-roll").get("position") is None, child
    written = first_roll_effects(store, n0)
    assert [e["on"] for e in written] == ["s-r2"]  # only the leaving: nobody else changed
    assert link(store, "s-r2", "m-roll").get("position_was") == 2


# ---------------------------------------------------------------- D. what stays
def test_a_habit_a_delivered_quest_and_a_quests_step_stay_while_a_done_step_leaves(store, app):
    c = app(CLOCK_MON)
    good(record(c, "done", "h-daily"))
    good(record(c, "done", "q-trip"))  # lands on the Quest's own Step s-trip1
    good(deliver(c, "q-trip"))
    good(record(c, "done", "s-r2"))
    n0 = counts(store)
    roll_tuesday(store)
    written = first_roll_effects(store, n0)
    assert {e["on"] for e in written} == {"s-r2", "s-wait-b"}, "the roll touched something that had to stay"
    habit = link(store, "h-daily", "g-a")
    quest = link(store, "q-trip", "g-a")
    assert habit.get("position") == 1 and quest.get("position") == 3
    for kept in (habit, quest):
        assert "position_was" not in kept and "left_grid_on" not in kept and kept.get("ended_at") is None
    tue = day_json(app(CLOCK_TUE))
    assert cell_of(tue, "h-daily") is not None and cell_of(tue, "q-trip") is not None
    states = nodes_of(tue)
    assert (states["h-daily"]["done_today"], states["h-daily"]["target"]) == (0, 1)
    assert node_props(store, "q-trip").get("delivered_at") is not None
    step_of = store.query("MATCH (:Node {id:'s-trip1'})-[r:STEP_OF]->(:Node {id:'q-trip'}) RETURN r.ended_at AS e")
    assert len(step_of) == 1 and step_of[0]["e"] is None


# ---------------------------------------------------------------- E. running twice, a long gap, a clock that goes back
def test_a_second_roll_the_same_day_writes_nothing_and_a_later_day_writes_only_what_is_new(store, app):
    done_on_monday(store, app, "s-r2")
    roll = mod("ops.roll").roll_day
    n0 = counts(store)
    roll(store, now=NOW_TUE)
    n1 = counts(store)
    assert n1[0] > n0[0] and rolled_through(store) == "2026-12-08"
    roll(store, now=NOW_TUE)
    mod("ops.day").read_day(store, now=NOW_TUE)
    day_json(app(CLOCK_TUE))
    assert counts(store) == n1 and rolled_through(store) == "2026-12-08"
    roll(store, now=at(WED))  # a new day with nothing new to move: the day is recorded, no event is written
    assert counts(store) == n1 and rolled_through(store) == "2026-12-09"
    roll(store, now=NOW_MON)  # a clock that goes back changes nothing
    assert counts(store) == n1 and rolled_through(store) == "2026-12-09"
    assert (
        link(store, "s-r2", "m-roll").get("position_was") == 2
        and link(store, "s-wait-b", "m-roll").get("position") == 2
    )


def test_a_roll_that_jumps_several_days_handles_them_in_one_pass(store, app):
    done_on_monday(store, app, "s-r2")
    n0 = counts(store)
    mod("ops.roll").roll_day(store, now=at(THU))
    written = first_roll_effects(store, n0)
    assert {e["on"] for e in written} == {"s-r2", "s-wait-b"} and len(written) == 2
    assert rolled_through(store) == "2026-12-10"
    after = link(store, "s-r2", "m-roll")
    assert after.get("position") is None and after.get("position_was") == 2 and after.get("left_grid_on") is not None
    assert link(store, "s-wait-b", "m-roll").get("position") == 2
    n1 = counts(store)
    mod("ops.roll").roll_day(store, now=at(THU, 20))
    assert counts(store) == n1 and rolled_through(store) == "2026-12-10"


# ---------------------------------------------------------------- F. who wrote the roll, and one transaction
def test_every_roll_event_is_the_systems_at_the_day_start_and_seq_grows_by_their_number(store, app):
    done_on_monday(store, app, "s-r1", "s-r2", "s-r4")  # a successor with a reason, one without, and a waiting node
    n0 = counts(store)
    roll_tuesday(store)
    written = first_roll_effects(store, n0)
    assert len(written) >= 6, [(e["kind"], e["on"]) for e in written]
    assert {(e["actor"], e["via"]) for e in written} == {("system", "day_start")}
    assert [e["seq"] for e in written] == list(range(n0[1] + 1, n0[1] + 1 + len(written)))
    assert {e["on"] for e in written} >= {"s-r1", "s-r2", "s-r4", "s-r1-next", "s-r4-next", "s-wait-b"}
    assert {c: link(store, c, "m-roll").get("position") for c in ("s-r1-next", "s-r4-next", "s-wait-b")} == {
        "s-r1-next": 1, "s-r4-next": 4, "s-wait-b": 2,
    }  # fmt: skip
    assert link(store, "s-wait-a", "m-roll").get("position") is None  # one waiting node, three freed squares: one taken


class FailingTx:
    """A transaction handle that raises on the second event it is asked to create."""

    def __init__(self, tx):
        self.tx, self.events = tx, 0

    def query(self, cypher, params=None):
        if "CREATE (e:Event)" in cypher:
            self.events += 1
            if self.events == 2:
                raise RuntimeError("injected failure in the middle of the roll")
        return self.tx.query(cypher, params)


class FailingStore:
    def __init__(self, store):
        self.store = store

    def transaction(self, work):
        return self.store.transaction(lambda tx: work(FailingTx(tx)))

    def __getattr__(self, name):
        return getattr(self.store, name)


def test_the_roll_is_one_transaction_a_failure_in_the_middle_keeps_nothing(store, app):
    done_on_monday(store, app, "s-r2")
    n0, through = counts(store), rolled_through(store)
    with pytest.raises(RuntimeError, match="injected failure"):
        mod("ops.roll").roll_day(FailingStore(store), now=NOW_TUE)
    assert counts(store) == n0 and rolled_through(store) == through
    assert link(store, "s-r2", "m-roll").get("position") == 2 and "position_was" not in link(store, "s-r2", "m-roll")
    assert link(store, "s-wait-b", "m-roll").get("position") is None and roll_events(store) == []
    mod("ops.day").read_day(store, now=NOW_TUE)  # the next operation rolls, and succeeds (twin)
    assert (
        link(store, "s-r2", "m-roll").get("position") is None and link(store, "s-wait-b", "m-roll").get("position") == 2
    )
    assert len(roll_events(store)) == 2 and rolled_through(store) == "2026-12-08"


# ---------------------------------------------------------------- G. undoing a done after the roll (8.4)
def test_undoing_a_done_after_the_roll_gave_its_position_away_makes_the_step_wait(store, app):
    mon, ids = done_on_monday(store, app, "s-r2")
    square = cell_of(mon, "s-r2")
    roll_tuesday(store)
    assert holder(day_json(app(CLOCK_TUE)), square) == "s-wait-b"  # the position was given away
    n0 = counts(store)
    out = good(reverse(app(CLOCK_TUE), ids[0]))
    assert "undone" in [e["kind"] for e in out["events"]]
    waiting = link(store, "s-r2", "m-roll")
    assert waiting["waiting"] is True and waiting.get("position") is None and waiting.get("ended_at") is None
    n1 = counts(store)
    assert n1[0] - n0[0] >= 1 and n1[1] - n0[1] == n1[0] - n0[0]
    node = node_json(app(CLOCK_TUE), "m-roll")
    assert "s-r2" in node["waiting"] and "s-r2" not in node["left_grid"]
    tue = day_json(app(CLOCK_TUE))
    assert cell_of(tue, "s-r2") is None and "s-r2" not in nodes_of(tue)  # target 0: it has no square to be due in
    assert holder(tue, square) == "s-wait-b"  # whoever took the position keeps it


def test_undoing_a_done_when_its_old_position_is_still_free_takes_it_back_in_the_same_transaction(store, app):
    set_waiting(store, "s-wait-a", "m-roll", False)
    set_waiting(store, "s-wait-b", "m-roll", False)
    mon, ids = done_on_monday(store, app, "s-r2")
    square = cell_of(mon, "s-r2")
    roll_tuesday(store)
    assert holder(day_json(app(CLOCK_TUE)), square) is None  # left, and nobody took it
    n0 = counts(store)
    out = good(reverse(app(CLOCK_TUE), ids[0]))
    back = link(store, "s-r2", "m-roll")
    assert back.get("position") == 2 and back.get("waiting") in (None, False) and back.get("ended_at") is None
    tue = day_json(app(CLOCK_TUE))
    assert holder(tue, square) == "s-r2"
    s = nodes_of(tue)["s-r2"]
    assert (s["done_today"], s["target"]) == (0, 1)
    assert {"cell": square, "node_id": "s-r2"} in out["patch"]["cells"]
    assert "s-r2" in [n["node_id"] for n in out["patch"]["nodes"]]
    n1 = counts(store)
    assert n1[0] - n0[0] >= 1 and n1[1] - n0[1] == n1[0] - n0[0]
    assert "s-r2" not in node_json(app(CLOCK_TUE), "m-roll")["waiting"]


# ---------------------------------------------------------------- H. a pending day start
def test_a_pending_day_start_due_on_d_plus_1_moves_into_day_start_at_the_roll(store, app):
    good(post(app(clock(MON, 15)), "set_settings", {"day_start": "05:00", "idempotency_key": new_key()}, ORIGIN))
    before = settings_of(store)
    assert before["day_start"] == "04:00" and before["pending_day_start"] == "05:00"
    assert day_of_text(before["pending_from_day"]) == "2026-12-08"
    n0 = counts(store)
    roll_tuesday(store)
    after = settings_of(store)
    assert after["day_start"] == "05:00"
    assert not [k for k in after if k.startswith("pending_")], after
    written = first_roll_effects(store, n0)
    assert len(written) == 1 and written[0]["on"] == "settings" and written[0]["kind"] == "changed"
    assert (written[0]["actor"], written[0]["via"]) == ("system", "day_start")


def test_a_pending_day_start_not_yet_due_stays_pending(store, app):  # guard before the roll exists
    good(post(app(clock(MON, 15)), "set_settings", {"day_start": "05:00", "idempotency_key": new_key()}, ORIGIN))
    n0 = counts(store)
    mod("ops.day").read_day(store, now=at(MON, 20))
    after = settings_of(store)
    assert after["day_start"] == "04:00" and after["pending_day_start"] == "05:00"
    assert roll_events(store) == [] and counts(store) == n0


# ---------------------------------------------------------------- I. the patch and the plain page
def test_the_patch_of_the_first_write_of_a_new_day_carries_the_rolls_changes(store, app):
    mon, _ids = done_on_monday(store, app, "s-r2")
    square = cell_of(mon, "s-r2")
    n0 = counts(store)
    out = good(record(app(CLOCK_TUE), "done", "h-daily"))
    written = roll_events(store)
    assert len(written) == 2
    assert counts(store) == (n0[0] + 2 + 1, n0[1] + 2 + 1) and out["seq"] == counts(store)[1]
    assert out["patch"]["cells"] == [{"cell": square, "node_id": "s-wait-b"}]
    entered = {n["node_id"]: n for n in out["patch"]["nodes"]}
    assert {"s-wait-b", "h-daily"} <= set(entered)
    assert entered["h-daily"]["done_today"] == 1 and entered["s-wait-b"]["target"] == 1


def test_a_read_made_first_shows_the_rolled_grid_and_writes_the_rolls_events_once(store, app):
    mon, _ids = done_on_monday(store, app, "s-r2")
    square = cell_of(mon, "s-r2")
    n0 = counts(store)
    first = day_json(app(CLOCK_TUE))
    assert holder(first, square) == "s-wait-b" and "s-r2" not in nodes_of(first)
    written = first_roll_effects(store, n0)
    assert len(written) == 2
    n1 = counts(store)
    assert day_json(app(CLOCK_TUE))["cells"] == first["cells"] and counts(store) == n1
    out = good(
        record(app(CLOCK_TUE), "done", "h-daily")
    )  # the write after the read: the roll's changes are not in its patch
    assert out["patch"]["cells"] == [] and counts(store) == (n1[0] + 1, n1[1] + 1)


def test_the_plain_pages_layout_read_rolls_first(store, app):
    def children(c):
        r = c.get("/api/grid/m-roll")
        assert r.status_code == 200, r.text
        return {x["id"] for x in r.json()["blocks"][4]["cells"] if x}

    done_on_monday(store, app, "s-r2")
    assert {"s-r2", "s-r1"} <= children(app(CLOCK_MON))  # twin: the same day keeps it
    assert "s-wait-b" not in children(app(CLOCK_MON))
    n0 = counts(store)
    kids = children(app(CLOCK_TUE))  # the first operation of Tuesday is the layout read
    assert "s-r2" not in kids and "s-wait-b" in kids
    first_roll_effects(store, n0)


# ---------------------------------------------------------------- J. read_node and GET /api/node/<id>
def test_read_node_lists_what_left_the_grid_and_what_waits(store, app):
    done_on_monday(store, app, "s-r2")
    body = node_json(app(CLOCK_MON), "m-roll")  # twin: before the roll nothing has left
    assert body["left_grid"] == [] and sorted(body["waiting"]) == ["s-wait-a", "s-wait-b"]
    assert (body["node"].get("id") or body["node"].get("node_id")) == "m-roll"
    assert isinstance(body["links"], list) and body["links"]
    tue = node_json(app(CLOCK_TUE), "m-roll")
    assert tue["left_grid"] == ["s-r2"] and tue["waiting"] == ["s-wait-a"]
    assert isinstance(tue["links"], list) and tue["links"]


def test_read_node_as_the_first_operation_of_a_day_rolls_first(store, app):
    done_on_monday(store, app, "s-r2")
    n0 = counts(store)
    body = mod("ops.node_read").read_node(store, "m-roll", now=NOW_TUE)
    assert {"node", "links", "left_grid", "waiting"} <= set(body)
    assert body["left_grid"] == ["s-r2"] and body["waiting"] == ["s-wait-a"]
    first_roll_effects(store, n0)


def test_an_unknown_node_is_a_404_in_the_one_error_shape(store, app):  # noqa: ARG001
    c = app(CLOCK_TUE)
    bad(c.get("/api/node/no-such-node"), 404, "no_such_node")
    assert c.get("/api/node/m-roll").status_code == 200  # twin
