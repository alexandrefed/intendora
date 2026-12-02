"""Slice 2l: the speed of the 9x9 around a centre, of a write that names its centre, and the whole-store count of agent work
waiting. Written by the tester; the builder never edits tests/. GAMING PC ONLY.

Marked `perf` and skipped unless INTENDORA_PERF=1, so the Mac collects it and shows every test as skipped; nothing heavy is imported at module
level. NEVER set it on the Mac. Run on the box:  INTENDORA_PERF=1 uv run pytest -q tests/perf -s

It uses the store of slice 2j (`perf_store.py`: 50,000 events, 101 nodes, a fixed clock on Wednesday 2026-12-09 at 10:00) and its
timing helpers; it builds its own copy of the template (a second session fixture), because a fixture defined in `test_perf.py` is not
shared with this module and there is no conftest (a second conftest would shadow the one every service test imports).

The ring Goal used is the first one of the template whose own 9x9 holds a Milestone with Steps beneath it; the test finds it by reading
the day around each ring Goal and says which it chose. Budgets (NFR-1, plan 2l): the median of 10 reads around it under 100 ms after a
warm-up; the median of 10 `record_event` Dones with `centre=<that Goal>`, each with a new key on a Habit, under 150 ms; the main read's
`agent_work_waiting` equals a count written here from the raw events, and is above 8.
A red budget is a result: the builder brings the code under it, nobody loosens the number here.
"""

import pytest
from perf_store import ENABLED, NOW, build_store, copy_store, describe, median_ms, time_calls, uptime

pytestmark = [
    pytest.mark.perf,
    pytest.mark.skipif(not ENABLED, reason="perf test: the gaming PC only (INTENDORA_PERF=1)"),
]

READ_BUDGET_MS, WRITE_BUDGET_MS = 100.0, 150.0
RUNS = 10
RING = [f"g-{n:02d}" for n in range(1, 9)]


@pytest.fixture(scope="session")
def template_2l(tmp_path_factory):
    print(f"\nuptime at the start of the run: {uptime()}")  # noqa: T201
    info = build_store(tmp_path_factory.mktemp("perf-2l-template") / "store")
    print(describe(info))  # noqa: T201
    return info


@pytest.fixture
def store(template_2l, tmp_path):
    from intendora.store import open_store

    copy_store(template_2l["path"], str(tmp_path / "store"))
    s = open_store(str(tmp_path / "store"))
    yield s
    s.close()


def read_around(store, centre):
    from intendora.ops import day

    return day.read_day(store, now=NOW, centre=centre)


def ring_goal_with_a_milestone_and_steps(store):
    """(ring Goal id, a Milestone of its 9x9, number of nodes there): the first ring Goal whose read has Steps of a Milestone."""
    for goal in RING:
        body = read_around(store, goal)
        states = {n["node_id"]: n for n in body["nodes"]}
        milestones = [i for i, n in states.items() if n["type"] == "milestone"]
        deep = [i for i in states if i.startswith("ms-")]  # the template's Steps beneath its Milestones
        if milestones and deep:
            return goal, milestones[0], len(states)
    raise AssertionError("no ring Goal of the template holds a Milestone with Steps on its own 9x9")


def waiting_agent_dones_raw(store):
    """The number of agent Dones that wait for acknowledgement, counted here from the raw events, not by the service:
    an agent's done, on a node that is not archived, that no `undone` reverses, and that no acknowledgement (itself not reversed) settles."""
    dones = {
        r["id"]
        for r in store.query(
            "MATCH (e:Event {kind: 'done'})-[:ON]->(x:Node) WHERE e.actor STARTS WITH 'agent:' AND x.archived_at IS NULL "
            "RETURN e.id AS id"
        )
    }
    reversed_ids = {r["id"] for r in store.query("MATCH (:Event)-[:REVERSES]->(b:Event) RETURN b.id AS id")}
    settled = {
        r["done"]
        for r in store.query(
            "MATCH (a:Event {kind: 'acknowledged'})-[:ACKNOWLEDGES]->(d:Event) RETURN a.id AS ack, d.id AS done"
        )
        if r["ack"] not in reversed_ids
    }
    return len(dones - reversed_ids - settled)


# ---------------------------------------------------------------- the instrument
def test_the_chosen_goal_really_has_a_milestone_with_steps_and_the_read_is_nested(template_2l, store):  # noqa: ARG001
    goal, milestone, nodes = ring_goal_with_a_milestone_and_steps(store)
    print(f"\nring Goal {goal}, Milestone {milestone}, {nodes} nodes on its 9x9")  # noqa: T201
    body = read_around(store, goal)
    assert len(body["cells"]) == 81 and 10 <= nodes <= 73
    from intendora.ops import day

    main = {n["node_id"] for n in day.read_day(store, now=NOW)["nodes"]}
    assert {n["node_id"] for n in body["nodes"]} - main, (
        "the read around it shows squares the main sheet does not: it is nested"
    )


# ---------------------------------------------------------------- the budgets
def test_the_read_around_a_ring_goal_median_is_under_100_ms(template_2l, store):  # noqa: ARG001
    goal, _milestone, nodes = ring_goal_with_a_milestone_and_steps(store)
    read_around(store, goal)  # the warm-up
    seconds, bodies = time_calls([lambda: read_around(store, goal) for _ in range(RUNS)])
    median = median_ms(seconds)
    print(  # noqa: T201
        f"\nread around {goal} ({nodes} nodes): median of {RUNS} = {median:.1f} ms (budget {READ_BUDGET_MS:.0f} ms), slowest {max(seconds) * 1000:.1f} ms"
    )  # noqa: T201
    assert all(len(b["cells"]) == 81 and len(b["nodes"]) == nodes for b in bodies)
    assert median < READ_BUDGET_MS


def test_a_done_with_a_centre_median_is_under_150_ms(template_2l, store):
    from intendora.ops import record

    goal, _milestone, _nodes = ring_goal_with_a_milestone_and_steps(store)
    targets = template_2l["write_targets"]

    def write(node_id, key):
        return record.record_event(
            store,
            {"kind": "done", "node_id": node_id, "idempotency_key": key},
            actor="person",
            via="web",
            now=NOW,
            centre=goal,
        )

    before = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    write(targets[RUNS], "perf-2l-warm-up")  # a warm-up on a Habit the ten do not use
    seconds, results = time_calls([lambda i=i: write(targets[i], f"perf-2l-{i}") for i in range(RUNS)])
    median = median_ms(seconds)
    print(  # noqa: T201
        f"\nrecord_event with centre={goal}: median of {RUNS} = {median:.1f} ms (budget {WRITE_BUDGET_MS:.0f} ms), slowest {max(seconds) * 1000:.1f} ms"
    )  # noqa: T201
    assert all(r["ok"] and len(r["events"]) == 1 and "nodes" in r["patch"] for r in results)
    assert store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"] == before + RUNS + 1
    assert median < WRITE_BUDGET_MS


# ---------------------------------------------------------------- the count of agent work waiting
def test_the_header_count_of_agent_work_waiting_is_the_raw_count_and_is_above_8(template_2l, store):  # noqa: ARG001
    from intendora.ops import day

    raw = waiting_agent_dones_raw(store)
    header = day.read_day(store, now=NOW)["header"]["agent_work_waiting"]
    print(f"\nagent work waiting: raw count {raw}, header {header}")  # noqa: T201
    assert raw > 8, "the template leaves about half of its 400 agent Dones unacknowledged, and 8 recent ones waiting"
    assert header == raw
