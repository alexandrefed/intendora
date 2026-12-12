"""Slice 2c: the day read, today's 81 squares. Written by the tester; the builder never edits tests/.

Names the tests expect (stated in the slice plan, "Names every slice shares"):
    intendora.ops.day.read_day(store, *, actor="person", via="web", day=None, now=None) -> the body of GET /api/day:
        {day, seq, generated_at, next_day_start_at, header, cells, nodes}, `day` an ISO date or a date, `nodes` a list
        of node states (or a map from node id to state; the tests accept both)
    intendora.ops.day.project(query, ctx, day) -> the same body's cells and nodes, `query` being `store.query`
    GET /api/day?date=YYYY-MM-DD on `intendora.web.app.create_app(store)`; the answer has `ok: true`
Every read here passes `day=` and `now=`: no test depends on today's real date. 2026-12-07 is a Monday and the first
Monday of its month. The grid is loaded on 2026-11-30, so the loader's own `changed` events belong to another day and
today has no event unless a test seeds one.

Read these choices of the tester (the brief left them open):
  * a node's square state: the centre is `centre`, a live related Goal `goal`, a Habit, Step or Quest with a target
    `active`, with target 0 and not parked `resting`, and anything under a parked branch `parked`;
  * a waiting link (made with raw Cypher) has no position: its node holds no square, is not in `nodes` and is never
    the next square, like any positionless child;
  * the header's keys are the ten top-level fields of the table in 9.3 (the brief says eleven; the table holds ten,
    eleven only when `morning_strip.yesterday_open` is counted).
"""

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from conftest import BUILD, day_grid, mod
from intendora.ops.context import Ctx

DAY, NEXT_DAY = date(2026, 12, 7), date(2026, 12, 8)
TZ = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
SETTINGS = {"time_zone": "Europe/Paris", "day_start": "04:00"}

HEADER_KEYS = {
    "nothing_scheduled", "morning_strip", "marked_through_ai", "review_due_today", "low_capacity",
    "low_capacity_suggested", "obstacle_plans", "setup", "proposals_waiting", "agent_work_waiting", "what_mattered_done", "palette", "reviews_done_today",
}  # fmt: skip
BODY_KEYS = {"day", "seq", "generated_at", "next_day_start_at", "header", "cells", "nodes"}
DAY_KEYS = {
    "later",  # a Step dated after the day
    "aged",  # a Step open on a second day
    "held",  # an undated Step Today leaves out
    "pillar",  # a held Step names the pillar it waits under
    "due_date",  # a Step's own date
    "target_date",  # a Milestone's finish line
    "date_precision",
    "day_order",
    "first_because",
    "waits_behind",
    "evening",
    "week",
    "rest_days",
    "minutes",
    "fits",
}  # present only when they apply
STATE_KEYS = {
    "node_id", "type", "state", "title", "icon", "image", "priority", "target", "done_today", "level", "badge", "time_slots",
    "next_step", "ready", "waiting_ack", "through_ai", "suggested_next", "goal_colour", "goal_kind", "label", "actions", "seq",
    "undo_event_id", "ack_event_id",
    "ai_name", "even_just", "owner",  # the panel's own facts, on the node's state (no top-level `panel_facts`): the AI a Done came through, the minimum
}  # fmt: skip
ACTIONS = {
    "done", "skip", "skip_time_slot", "plan_for_today", "do_it_anyway", "mark_delivered", "details", "why", "history",
    "open_block", "open_goal_grid", "break_down", "acknowledge", "done_yesterday", "undo", "confirm_achieved", "add_successor",
}  # fmt: skip
NOT_SQUARES = {
    "h-nopos",
    "s-wait-nopos",
    "s-waits",
}  # positionless children (two of them waiting): no square, never the next


# ---------------------------------------------------------------- stores
def open_loaded(path, data):
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, data, now=LOADED_AT)
    return s


def mark_waiting(store):
    for child, parent in (
        ("s-waits", "g-b"),
        ("s-wait-nopos", "g-a"),
    ):  # both positionless: a waiting link holds no square
        rows = store.query(
            "MATCH (:Node {id:$c})-[r:SUPPORTS]->(:Node {id:$p}) SET r.waiting = true RETURN count(r) AS n",
            {"c": child, "p": parent},
        )
        assert rows[0]["n"] == 1, (child, rows)


@pytest.fixture
def fresh(tmp_path):
    """The day grid, loaded, with two links marked waiting; one store for the one test (events get seeded into it)."""
    s = open_loaded(tmp_path / "s", day_grid())
    mark_waiting(s)
    yield s
    s.close()


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    """The same, for tests that only read."""
    s = open_loaded(tmp_path_factory.mktemp("day") / "s", day_grid())
    mark_waiting(s)
    yield s
    s.close()


@pytest.fixture(scope="module")
def build_store(tmp_path_factory):
    s = open_loaded(tmp_path_factory.mktemp("build") / "s", json.loads(BUILD.read_text()))
    yield s
    s.close()


def ctx(actor="person", via="web"):
    return Ctx(actor=actor, via=via, settings=SETTINGS, now=NOW)


def event(store, node_id, kind="done", *, actor="person", via="web", slot=None, day=None, reverses=None):
    """Seed one event with the real writer. `day` is the service's own calculation (2026-12-07) unless given."""
    return store.transaction(
        lambda tx: mod("ops.events").append_event(
            tx, ctx(actor, via), "seed", node_id=node_id, kind=kind, time_slot=slot, day=day, reverses=reverses
        )
    )


def read(store, day=DAY):
    return mod("ops.day").read_day(store, day=day, now=NOW)


def by_id(body):
    nodes = body["nodes"]
    return dict(nodes) if isinstance(nodes, dict) else {n["node_id"]: n for n in nodes}


def node(store, node_id, day=DAY):
    got = by_id(read(store, day))
    assert node_id in got, f"{node_id} has no square: {sorted(got)}"
    return got[node_id]


def suggested(body):
    return [i for i, n in by_id(body).items() if n["suggested_next"]]


def placed(body):
    return {c["node_id"] for c in body["cells"] if c["node_id"] is not None}


def meta_seq(store):
    return store.query("MATCH (m:Meta {key:'schema'}) RETURN m.seq AS seq")[0]["seq"]


def event_count(store):
    return store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]


# ---------------------------------------------------------------- the fixture itself (guards)
def test_the_day_grid_fixture_is_a_valid_grid_file_with_the_shape_the_brief_describes():
    data = day_grid()
    assert mod("gridfile").validate(data) == []
    nodes = {n["id"]: n for n in data["nodes"]}
    assert [n["id"] for n in data["nodes"] if n.get("centre")] == ["g-centre"]
    related = [link["from"] for link in data["links"] if link["type"] == "SUPPORTS" and link["to"] == "g-centre"]
    assert len(related) == 8 and nodes["g-park"]["live"] is False and "live" not in nodes["g-b"]
    assert sum(1 for g in related if nodes[g].get("live") is True) == 6
    prio = {(n["important"], n["urgent"]) for n in data["nodes"] if n["type"] in ("Habit", "Step", "Quest")}
    assert prio == {(True, True), (True, False), (False, True), (False, False)}
    assert nodes["h-slots"]["mode"] == "time_slots" and nodes["h-slots"]["title"] == "Read"
    assert nodes["h-count2"]["mode"] == "count" and nodes["h-count2"]["daily_target"] == 2
    assert "daily_target" not in nodes["q-trip"]
    assert nodes["h-monthly"]["schedule"] == {"kind": "monthly", "nth": 1, "weekday": "monday"}
    supports = [link["to"] for link in data["links"] if link["type"] == "SUPPORTS" and link["from"] == "h-both"]
    assert sorted(supports) == ["g-b", "g-park"]


def test_the_build_fixture_is_the_one_the_cell_tests_expect(build_store):
    assert build_store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"] == 27
    assert event_count(build_store) > 0 and meta_seq(build_store) > 0


# ---------------------------------------------------------------- the cells, on the build fixture
def test_the_day_body_has_no_panel_facts_the_facts_are_on_each_nodes_own_state(build_store):
    body = read(build_store)
    assert "panel_facts" not in body, "the panel's facts belong on each node's state"
    states = by_id(body)
    assert all("ai_name" in s and "even_just" in s for s in states.values())


def test_the_build_fixture_gives_81_cells_row_by_row_with_the_centre_in_the_middle(build_store):
    body = read(build_store)
    assert set(body) >= BODY_KEYS
    cells = body["cells"]
    assert len(cells) == 81
    assert [c["cell"] for c in cells] == [f"{r}-{c}" for r in range(1, 10) for c in range(1, 10)]
    assert all(set(c) == {"cell", "node_id"} for c in cells)
    assert next(c for c in cells if c["cell"] == "5-5")["node_id"] == "g-released"
    assert [c["node_id"] for c in cells].count("g-released") == 1


def test_a_related_goal_at_position_1_is_at_4_4_and_2_2_with_one_entry_in_nodes(build_store):
    body = read(build_store)
    where = {c["cell"] for c in body["cells"] if c["node_id"] == "g-plan"}
    assert where == {"4-4", "2-2"}
    entries = [n for n in (body["nodes"].values() if isinstance(body["nodes"], dict) else body["nodes"])
               if n["node_id"] == "g-plan"]  # fmt: skip
    assert len(entries) == 1


def test_every_filled_cell_is_where_appendix_c_b10_puts_it(build_store):
    """The expected 26 filled cells come from the fixture's own links and the formula, written here independently."""
    data = json.loads(BUILD.read_text())
    ri = mod("model").READING_INDEX

    def cell(b, i):
        return f"{3 * (b // 3) + i // 3 + 1}-{3 * (b % 3) + i % 3 + 1}"

    expected = {"5-5": "g-released"}
    for link in data["links"]:
        if link["type"] != "SUPPORTS" or link["position"] is None:
            continue
        p = link["position"]
        if link["to"] == "g-released":
            expected[cell(4, ri[p])] = link["from"]
            expected[cell(ri[p], 4)] = link["from"]
    ring = {link["from"]: link["position"] for link in data["links"] if link.get("to") == "g-released"}
    for link in data["links"]:
        if link["type"] == "SUPPORTS" and link["position"] is not None and link["to"] in ring:
            expected[cell(ri[ring[link["to"]]], ri[link["position"]])] = link["from"]
    assert len(expected) == 26
    got = {c["cell"]: c["node_id"] for c in read(build_store)["cells"] if c["node_id"] is not None}
    assert got == expected
    assert got["1-1"] == "m-ux" and got["4-5"] == "g-store" and got["2-5"] == "g-store"


def test_the_build_fixture_shows_18_nodes_at_most_73_and_every_one_has_a_square(build_store):
    body = read(build_store)
    states = by_id(body)
    assert len(states) == 18 <= 73
    assert set(states) == placed(body)
    assert [c["node_id"] for c in body["cells"]].count(None) == 81 - 26
    for s in states.values():
        live_goal = s["type"] == "goal" and s["state"] == "goal"  # the centre carries none
        extra = set(s) - STATE_KEYS - ({"not_broken_down"} if live_goal else set())  # the one key a live Goal gains
        assert extra <= DAY_KEYS, f"a key outside the day's own: {extra}"
        assert set(s) >= STATE_KEYS
        assert set(s["actions"]) <= ACTIONS and s["priority"] in ("iu", "i", "u", "n")


def test_a_node_without_a_position_or_waiting_for_one_has_no_square_and_is_never_the_next(build_store):
    body = read(build_store)
    out = {"h-weekly", "h-monthly", "m-arch", "m-stories", "m-done", "m-box"}
    assert not out & placed(body)
    assert not out & {i for i, n in by_id(body).items() if n["suggested_next"]}
    assert {"h-record", "m-ux", "s-arch-review"} <= placed(body)  # twin: the positioned ones are there


def test_the_build_fixture_has_exactly_one_next_square_and_it_is_an_important_and_urgent_one_with_work(build_store):
    body = read(build_store)
    one = suggested(body)
    assert len(one) == 1
    assert one[0] in {"s-arch-review", "s-owner-decisions", "q-step1"}  # the iu squares that have a target today
    assert by_id(body)[one[0]]["priority"] == "iu" and by_id(body)[one[0]]["target"] == 1


# ---------------------------------------------------------------- the cells, on the day grid
def test_the_day_grid_places_the_ring_and_a_node_under_two_parents_in_both_blocks(shared):
    body = read(shared)
    cells = {c["cell"]: c["node_id"] for c in body["cells"] if c["node_id"] is not None}
    assert len(body["cells"]) == 81 and len(cells) == 28
    assert cells["5-5"] == "g-centre" and cells["4-4"] == cells["2-2"] == "g-a"
    assert cells["5-4"] == cells["5-2"] == "g-park"
    assert cells["1-4"] == cells["4-2"] == "h-both"  # under g-b at 1 and under g-park at 2
    assert "1-5" not in cells  # g-b position 2 is free: the waiting Step holds no square
    states = by_id(body)
    assert len(states) == 19 and set(states) == set(cells.values())  # one entry for h-both, though it has two squares
    assert [c["node_id"] for c in body["cells"]].count("h-both") == 2


def test_children_of_a_quest_and_positionless_children_have_no_square(shared):
    body = read(shared)
    assert not (NOT_SQUARES | {"s-trip1", "s-trip2", "s-trip3"}) & placed(body)
    assert not NOT_SQUARES & {i for i, n in by_id(body).items() if n["suggested_next"]}
    assert {"q-trip", "s-placed", "h-slots"} <= placed(body)  # twin


def test_the_cells_and_nodes_of_project_are_those_of_read_day(shared):
    body = read(shared)
    projected = mod("ops.day").project(shared.query, ctx(), DAY)
    assert projected["cells"] == body["cells"]
    assert by_id(projected) == by_id(body)


def test_a_day_read_carries_the_day_and_the_seq_of_the_store(shared):
    body = read(shared)
    assert set(body) >= BODY_KEYS
    assert str(body["day"]) == "2026-12-07"
    assert body["seq"] == meta_seq(shared) > 0
    assert body["generated_at"] and body["next_day_start_at"]
    assert str(read(shared, NEXT_DAY)["day"]) == "2026-12-08"


# ---------------------------------------------------------------- targets and states
MONDAY_TARGETS = {
    "h-daily": 1, "h-weekdays": 1, "h-monthly": 1, "h-slots": 2, "h-count2": 2, "s-placed": 1, "q-trip": 1,
    "h-both": 1, "h-b-only": 1, "h-parked": 0,
}  # fmt: skip


@pytest.mark.parametrize("node_id, target", sorted(MONDAY_TARGETS.items()))
def test_targets_on_the_first_monday(shared, node_id, target):
    s = node(shared, node_id)
    assert s["target"] == target and s["done_today"] == 0
    assert s["level"] == 0 and s["badge"] == (f"0/{target}" if target else "0 due")


def test_what_has_a_target_is_active_and_what_has_none_is_resting_or_parked(shared):
    assert all(node(shared, i)["state"] == "active" for i, t in MONDAY_TARGETS.items() if t > 0)
    assert node(shared, "h-parked")["state"] == "parked"
    assert node(shared, "g-centre")["state"] == "centre" and node(shared, "g-a")["state"] == "goal"


def test_the_monthly_habit_rests_the_day_after_and_the_daily_one_does_not(shared):
    tuesday = by_id(read(shared, NEXT_DAY))
    assert (tuesday["h-monthly"]["target"], tuesday["h-monthly"]["state"]) == (0, "resting")
    assert tuesday["h-monthly"]["badge"] == "0 due"
    assert (tuesday["h-weekdays"]["target"], tuesday["h-weekdays"]["state"]) == (
        0,
        "resting",
    )  # Monday, Wednesday, Friday
    assert tuesday["h-daily"]["target"] == 1 and tuesday["h-daily"]["state"] == "active"  # twin
    assert tuesday["h-slots"]["target"] == 2 and tuesday["s-placed"]["target"] == 1


def test_the_weekdays_habit_is_back_on_the_wednesday(shared):
    assert node(shared, "h-weekdays", date(2026, 12, 9))["target"] == 1
    assert node(shared, "h-monthly", date(2026, 12, 14))["target"] == 0  # the second Monday


def test_a_habit_under_a_parked_branch_has_no_target_but_one_that_also_supports_a_live_goal_does(shared):
    assert node(shared, "h-parked")["target"] == 0 and node(shared, "h-parked")["state"] == "parked"
    both = node(shared, "h-both")
    assert both["target"] == 1 and both["state"] != "parked"


def test_a_goal_without_a_live_field_counts_as_live_so_its_own_habit_has_a_target(shared):
    assert node(shared, "h-b-only")["target"] == 1 and node(shared, "h-b-only")["state"] == "active"


def test_no_link_holds_both_a_position_and_waiting(shared):
    rows = shared.query("MATCH ()-[r:SUPPORTS]->() WHERE r.waiting = true RETURN r.position AS position")
    assert len(rows) == 2 and all(r["position"] is None for r in rows)  # the two the fixture marked, positionless
    assert shared.query("MATCH ()-[r:SUPPORTS]->() WHERE r.position IS NOT NULL RETURN count(r) AS n")[0]["n"] > 0


def test_a_waiting_node_holds_no_square_and_is_never_the_next_square(shared):
    body = read(shared)
    assert "s-waits" not in placed(body) and "s-waits" not in by_id(body)  # important and urgent, rank 0
    assert body["cells"][4]["cell"] == "1-5" and body["cells"][4]["node_id"] is None  # the square it might have used
    assert "s-waits" not in suggested(body) and suggested(body) == ["h-slots"]
    assert next(c for c in body["cells"] if c["cell"] == "1-4")["node_id"] == "h-both"  # twin: position 1 is placed


# ---------------------------------------------------------------- the label and the time slots, through the store
def test_a_time_slots_habit_shows_its_slots_pending_before_any_event(fresh):
    s = node(fresh, "h-slots")
    assert s["time_slots"] == [{"name": "Morning", "status": "pending"}, {"name": "Evening", "status": "pending"}]
    assert (s["done_today"], s["badge"], s["seq"]) == (0, "0/2", 0)
    assert s["label"] == "Read, Habit, 0 of 2 today, Morning pending, Evening pending"


def test_a_skipped_morning_and_a_done_evening_give_the_exact_label_of_the_architecture(fresh):
    event(fresh, "h-slots", "skipped", slot="Morning")
    last = event(fresh, "h-slots", "done", slot="Evening")
    s = node(fresh, "h-slots")
    assert s["label"] == "Read, Habit, 1 of 2 today, Morning skipped, Evening done"
    assert s["time_slots"] == [{"name": "Morning", "status": "skipped"}, {"name": "Evening", "status": "done"}]
    assert (s["target"], s["done_today"], s["badge"], s["level"]) == (2, 1, "1/2", 0.5)
    assert s["seq"] == last["seq"]


def test_a_target_1_habit_done_twice_shows_1_plus(fresh):
    event(fresh, "h-daily")
    assert node(fresh, "h-daily")["badge"] == "1/1"  # twin: once is 1/1
    event(fresh, "h-daily")
    s = node(fresh, "h-daily")
    assert (s["done_today"], s["badge"], s["level"]) == (2, "1+", 1)


# ---------------------------------------------------------------- counting
def test_a_persons_done_counts(fresh):
    e = event(fresh, "h-daily")
    s = node(fresh, "h-daily")
    assert (s["done_today"], s["level"], s["badge"]) == (1, 1, "1/1")
    assert (s["waiting_ack"], s["through_ai"], s["seq"]) == (False, False, e["seq"])


def test_an_agents_done_does_not_count_and_waits_for_acknowledgement(fresh):
    e = event(fresh, "h-daily", actor="agent:x", via="mcp")
    s = node(fresh, "h-daily")
    assert (s["done_today"], s["level"], s["badge"]) == (0, 0, "0/1")
    assert s["waiting_ack"] is True and s["through_ai"] is False and s["seq"] == e["seq"]
    other = node(fresh, "h-weekdays")  # twin: a node nobody touched waits for nothing
    assert (other["waiting_ack"], other["done_today"], other["seq"]) == (False, 0, 0)


def test_a_persons_done_through_an_ai_counts_and_says_so(fresh):
    event(fresh, "h-daily", via="ai:c-test")
    s = node(fresh, "h-daily")
    assert (s["done_today"], s["badge"]) == (1, "1/1")
    assert s["through_ai"] is True and s["waiting_ack"] is False
    assert node(fresh, "h-weekdays")["through_ai"] is False


def test_a_reversed_done_does_not_count_and_its_events_still_set_the_seq(fresh):
    done = event(fresh, "h-daily")
    assert node(fresh, "h-daily")["done_today"] == 1  # twin: before the reversal it counts
    undone = event(fresh, "h-daily", "undone", reverses=done["id"])
    s = node(fresh, "h-daily")
    assert (s["done_today"], s["level"], s["badge"]) == (0, 0, "0/1")
    assert s["seq"] == undone["seq"] > done["seq"]  # the undone events are in the seq, the node's own highest
    assert node(fresh, "h-weekdays")["seq"] == 0


def test_a_done_of_another_day_does_not_count_today(fresh):
    event(fresh, "h-daily", day=date(2026, 12, 6))
    s = node(fresh, "h-daily")
    assert (s["done_today"], s["seq"]) == (0, 0)
    assert node(fresh, "h-daily", date(2026, 12, 6))["done_today"] == 1  # twin: it counts on its own day
    event(fresh, "h-daily")
    assert node(fresh, "h-daily")["done_today"] == 1


def test_a_skip_is_not_a_done(fresh):
    e = event(fresh, "h-daily", "skipped")
    s = node(fresh, "h-daily")
    assert s["done_today"] == 0 and s["seq"] == e["seq"]


# ---------------------------------------------------------------- the Quest
def test_a_quests_next_step_is_the_first_step_and_moves_when_that_step_is_done(fresh):
    q = node(fresh, "q-trip")
    assert q["next_step"] == {"node_id": "s-trip1", "title": "Trip step 1"}
    assert (q["target"], q["done_today"]) == (1, 0)
    assert node(fresh, "h-daily")["next_step"] is None  # a Habit has no next step
    event(fresh, "s-trip1")
    q = node(fresh, "q-trip")
    assert q["next_step"] == {"node_id": "s-trip2", "title": "Trip step 2"}
    assert (q["done_today"], q["badge"]) == (1, "1/1")
    event(fresh, "s-trip2")
    assert node(fresh, "q-trip")["next_step"] == {"node_id": "s-trip3", "title": "Trip step 3"}


# ---------------------------------------------------------------- the next square
SLOTS = [("h-slots", "Morning"), ("h-slots", "Evening")]
STAGES = [  # (what has been done so far, the square that is next)
    ([], "h-slots"),  # important and urgent
    (SLOTS, "h-count2"),  # important: rank 1 comes before h-daily's rank 2, though h-daily has the lower position
    (SLOTS + [("h-count2", None), ("h-count2", None)], "h-daily"),
    (SLOTS + [("h-count2", None)] * 2 + [("h-daily", None)], "q-trip"),  # urgent: position 3 before h-monthly's 7
    (SLOTS + [("h-count2", None)] * 2 + [("h-daily", None), ("s-trip1", None)], "h-monthly"),
    (SLOTS + [("h-count2", None)] * 2 + [("h-daily", None), ("s-trip1", None), ("h-monthly", None)], None),
]  # fmt: skip


@pytest.mark.parametrize("stage", range(len(STAGES)))
def test_the_next_square_moves_by_priority_then_rank_then_position(fresh, stage):
    done, expected = STAGES[stage]
    for node_id, slot in done:
        event(fresh, node_id, slot=slot)
    body = read(fresh)
    one = suggested(body)
    assert len(one) == 1, one
    assert not set(one) & (NOT_SQUARES | {"h-parked"})  # iu but positionless, waiting or parked
    if expected is not None:
        assert one == [expected]
    else:  # all the urgent and important ones are done: what is left has neither
        assert (
            by_id(body)[one[0]]["priority"] == "n" and by_id(body)[one[0]]["target"] > by_id(body)[one[0]]["done_today"]
        )


def test_the_square_that_is_next_has_work_left(fresh):
    for node_id, slot in STAGES[3][0]:
        event(fresh, node_id, slot=slot)
    s = by_id(read(fresh))[suggested(read(fresh))[0]]
    assert s["done_today"] < s["target"]


# ---------------------------------------------------------------- the route
def get(client, store, date_text="2026-12-07"):
    return client(store).get("/api/day", params={"date": date_text})


def test_the_route_answers_with_the_day_the_cells_and_the_header(client, shared):
    r = get(client, shared)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and set(body) >= BODY_KEYS
    assert str(body["day"]) == "2026-12-07" and len(body["cells"]) == 81
    assert body["cells"] == json.loads(json.dumps(read(shared)["cells"]))
    assert len(by_id(body)) == 19 and len(suggested(body)) == 1


def test_the_header_carries_every_field_of_9_3(client, shared):
    r = get(client, shared)
    assert r.status_code == 200
    header = r.json()["header"]
    assert isinstance(header, dict)
    assert set(header) >= HEADER_KEYS, HEADER_KEYS - set(header)


@pytest.mark.parametrize("bad", ["24-11-2026", "2026-12-32", "2026-02-30", "tomorrow", "2026-1-7"])
def test_a_date_that_is_not_year_month_day_is_refused_and_nothing_is_written(client, fresh, bad):
    before = (meta_seq(fresh), event_count(fresh))
    r = get(client, fresh, bad)
    assert r.status_code == 422
    body = r.json()
    assert body["ok"] is False and body["error"]["code"] == "invalid"
    assert body["error"]["rule"] == "a_date_is_year_month_day"
    assert (meta_seq(fresh), event_count(fresh)) == before
    assert get(client, fresh, "2026-12-07").status_code == 200  # twin: the same store answers a good date


def test_an_empty_store_says_the_setup_has_not_started_with_81_empty_squares(client, tmp_path):
    s = mod("store").open_store(str(tmp_path / "empty"))
    try:
        mod("schema").ensure(s)
        r = get(client, s)
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True and body["empty_reason"] == "setup_not_started"
        assert len(body["cells"]) == 81 and all(c["node_id"] is None for c in body["cells"])
        assert [c["cell"] for c in body["cells"]][:3] == ["1-1", "1-2", "1-3"]
        assert len(body["nodes"]) == 0
        assert set(body["header"]) >= HEADER_KEYS
    finally:
        s.close()


def test_a_store_with_a_grid_has_no_empty_reason(client, shared):
    r = get(client, shared)
    assert r.status_code == 200 and r.json()["ok"] is True
    assert r.json().get("empty_reason") in (None, "")


def test_five_reads_leave_the_store_as_it_was(client, fresh):
    c = client(fresh)
    event(fresh, "h-daily")
    before = (meta_seq(fresh), event_count(fresh))
    assert before[0] > 0 and before[1] > 0  # the store has something that a read could have changed
    for _ in range(5):
        r = c.get("/api/day", params={"date": "2026-12-07"})
        assert r.status_code == 200 and len(r.json()["cells"]) == 81
    assert (meta_seq(fresh), event_count(fresh)) == before
    assert c.get("/api/day", params={"date": "2026-12-07"}).json()["seq"] == before[0]
