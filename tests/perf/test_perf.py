"""Slice 2j: the performance check on the gaming PC. Written by the tester; the builder never edits tests/.

Marked `perf` and skipped unless INTENDORA_PERF=1, so the Mac collects it and shows every test as skipped; nothing heavy is
imported here and the 50,000-event store is built only when the variable is set. NEVER set it on the Mac.

Run on the box:  INTENDORA_PERF=1 uv run pytest -q tests/perf -s
The tests call the operations the doors call: `intendora.ops.day.read_day` and `intendora.ops.record.record_event`, with a
fixed clock (Wednesday 2026-12-09, 10:00 Europe/Paris), so slice 2i changes nothing here. The store is described in `perf_store.py`.

Budgets (NFR-1, architecture 9.1, plan 2j): the median of 10 day reads is under 100 ms after one warm-up; the median of 10
`record_event` calls, each with a new key on a Habit and returning its patch, is under 150 ms; a write costs at most 2.5 times
a read on the same store. Each test starts from its own copy of the same built store, so no test's writes reach another.
A red budget is a result: the builder brings the code under it, nobody loosens the number here.
"""

import time
from datetime import timedelta

import pytest
from perf_store import (
    ENABLED,
    NOW,
    TODAY,
    build_store,
    copy_store,
    describe,
    median_ms,
    time_calls,
    uptime,
)

pytestmark = [
    pytest.mark.perf,
    pytest.mark.skipif(not ENABLED, reason="perf test: the gaming PC only (INTENDORA_PERF=1)"),
]

READ_BUDGET_MS, WRITE_BUDGET_MS, WRITE_OVER_READ = 100.0, 150.0, 2.5
RUNS = 10


@pytest.fixture(scope="session")
def template(tmp_path_factory):
    """The 50,000-event store, built once, closed, and kept as the template every test copies."""
    print(f"\nuptime at the start of the run: {uptime()}")  # noqa: T201
    info = build_store(tmp_path_factory.mktemp("perf-template") / "store")
    print(describe(info))  # noqa: T201
    return info


@pytest.fixture
def store(template, tmp_path):
    from intendora.store import open_store

    copy_store(template["path"], str(tmp_path / "store"))
    s = open_store(str(tmp_path / "store"))
    yield s
    s.close()


def read_once(store):
    from intendora.ops import day

    return day.read_day(store, now=NOW)


def write_once(store, node_id, key):
    from intendora.ops import record

    return record.record_event(
        store, {"kind": "done", "node_id": node_id, "idempotency_key": key}, actor="person", via="web", now=NOW
    )


def measure_reads(store, runs=RUNS):
    read_once(store)  # the warm-up
    seconds, bodies = time_calls([lambda: read_once(store) for _ in range(runs)])
    return seconds, bodies


def measure_writes(store, targets, runs=RUNS):
    write_once(store, targets[runs], "perf-warm-up")  # a warm-up on a Habit the ten do not use
    seconds, results = time_calls([lambda i=i: write_once(store, targets[i], f"perf-write-{i}") for i in range(runs)])
    return seconds, results


# ---------------------------------------------------------------- the instrument
def test_the_timing_helper_can_fail_and_can_pass():
    """Must-refuse first: a call that takes 120 ms is over the read budget. Its twin: a call that takes nothing is under it."""
    slow, _ = time_calls([lambda: time.sleep(0.12) for _ in range(3)])
    quick, _ = time_calls([lambda: None for _ in range(3)])
    assert median_ms(slow) > READ_BUDGET_MS
    assert median_ms(quick) < READ_BUDGET_MS


# ---------------------------------------------------------------- the data is really there
def test_the_store_really_holds_two_years_of_history(template, store):  # noqa: ARG001
    """50,000 events over 700 days against the real store, today's squares, and a Quest with work done today."""
    n = store.query("MATCH (e:Event) RETURN count(e) AS n, min(e.day) AS first, max(e.day) AS last, max(e.seq) AS top")[
        0
    ]
    assert n["n"] == 50_000
    assert n["top"] == 50_000
    assert n["last"].isoformat() == TODAY.isoformat()
    assert (TODAY - n["first"]).days >= 690
    assert store.query("MATCH (m:Meta {key: 'schema'}) RETURN m.seq AS seq")[0]["seq"] == 50_000
    assert store.query("MATCH (x:Node) RETURN count(x) AS n")[0]["n"] == 101

    by = {}
    for r in store.query("MATCH (e:Event) RETURN e.kind AS kind, e.actor AS actor, e.via AS via, count(e) AS n"):
        by[(r["kind"], r["actor"], r["via"])] = r["n"]
    done = sum(v for (k, a, _v), v in by.items() if k == "done")
    skipped = sum(v for (k, _a, _v), v in by.items() if k == "skipped")
    assert 0.03 <= skipped / 50_000 <= 0.07, f"skipped is {skipped / 50_000:.1%}, about 5 % was meant"
    assert done > 0.8 * 50_000, f"only {done} Dones: the store is mostly Dones"
    reversing = store.query("MATCH (:Event)-[r:REVERSES]->(:Event) RETURN count(r) AS n")[0]["n"]
    assert reversing == 1000
    agent_dones = sum(v for (k, a, _v), v in by.items() if k == "done" and a == "agent:x")
    acknowledged = store.query("MATCH (:Event)-[r:ACKNOWLEDGES]->(:Event) RETURN count(r) AS n")[0]["n"]
    assert agent_dones == 400 and acknowledged == 200
    assert by[("done", "person", "ai:c-test")] == 300
    seen = store.query("MATCH (s:Settings {key: 'settings'}) RETURN s.ai_seen_through_seq AS seen")[0]["seen"]
    above = store.query("MATCH (e:Event {via: 'ai:c-test'}) WHERE e.seq > $seen RETURN count(e) AS n", {"seen": seen})[
        0
    ]["n"]
    assert above == 12

    body = read_once(store)
    squares = {c["node_id"] for c in body["cells"] if c["node_id"] is not None}
    assert len(body["cells"]) == 81 and len(squares) == 73
    nodes = {x["node_id"]: x for x in body["nodes"]}
    active = [x for x in nodes.values() if x["state"] == "active"]
    assert len(active) >= 40, f"only {len(active)} active squares today"
    quests = [x for x in nodes.values() if x["type"] == "quest" and x["done_today"] > 0]
    assert len(quests) >= 1
    assert body["header"]["agent_work_waiting"] >= 1
    for back in (1, 2, 3):  # what slice 2i computes needs real work on the days before
        day = TODAY - timedelta(days=back)
        on = store.query(
            "MATCH (e:Event {kind: 'done', actor: 'person'}) WHERE e.day = $d RETURN count(e) AS n", {"d": day}
        )[0]["n"]
        assert on > 0, f"no person Done on {day}"
    worst = store.query("MATCH (s:Settings {key: 'settings'}) RETURN s.worst_day AS w")[0]["w"]
    assert len(worst) >= 3


# ---------------------------------------------------------------- the budgets
def test_the_day_read_median_is_under_100_ms(template, store):  # noqa: ARG001
    seconds, bodies = measure_reads(store)
    median = median_ms(seconds)
    print(  # noqa: T201
        f"\nday read: median of {RUNS} = {median:.1f} ms (budget {READ_BUDGET_MS:.0f} ms), slowest {max(seconds) * 1000:.1f} ms"
    )
    assert all(len(b["cells"]) == 81 and len(b["nodes"]) == 73 for b in bodies)
    assert median < READ_BUDGET_MS


def test_a_write_with_its_patch_median_is_under_150_ms(template, store):
    before = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    seconds, results = measure_writes(store, template["write_targets"])
    median = median_ms(seconds)
    print(  # noqa: T201
        f"\nrecord_event: median of {RUNS} = {median:.1f} ms (budget {WRITE_BUDGET_MS:.0f} ms), slowest {max(seconds) * 1000:.1f} ms"
    )
    assert all(r["ok"] and len(r["events"]) == 1 and "nodes" in r["patch"] for r in results)
    assert all(r["patch"]["nodes"] for r in results), "a Done changes its square, so its patch holds a node"
    after = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    assert after == before + RUNS + 1  # ten writes and the warm-up, each one event
    assert median < WRITE_BUDGET_MS


def test_a_write_costs_no_more_than_2_5_times_a_read(template, store):
    """A write that projects every day twice (or reads more than it needs) is far above this ratio, whatever the budgets say."""
    read_seconds, _ = measure_reads(store)
    write_seconds, _ = measure_writes(store, template["write_targets"])
    reads, writes = median_ms(read_seconds), median_ms(write_seconds)
    ratio = writes / reads
    print(f"\nmedian write {writes:.1f} ms, median read {reads:.1f} ms, ratio {ratio:.2f} (limit {WRITE_OVER_READ})")  # noqa: T201
    assert reads > 0
    assert ratio <= WRITE_OVER_READ
