"""Slice 2m, review finding 5: the write budget on the SLOW path, the one the other perf files never time. Written by the tester; the
builder never edits tests/. GAMING PC ONLY.

Marked `perf` and skipped unless INTENDORA_PERF=1, so the Mac collects it and shows every test as skipped; nothing heavy is imported at module
level. NEVER set it on the Mac. Run on the box:  INTENDORA_PERF=1 uv run pytest -q tests/perf/test_perf_slow_write.py -s

The other perf files time 10 writes in a row after a warm-up, so every write starts from the projection the previous one kept
(`store._last_projection`, architecture 9.2). The slow path is the write that cannot: the first one after a restart, after a grid switch,
or after a write from another door. Here `store._last_projection = None` is set before each write to stand for exactly that.

It uses the 50,000-event template of slice 2j (`perf_store.py`) and builds its own copy of it (a session fixture of its own), then runs the
same write as test_perf_around_centre.py: `record_event` Done, a new key each, on a count Habit of the template, with `now=NOW`.
Budgets (NFR-1): the median of 10 writes, kept projection cleared before each, is under 150 ms on the top sheet, and under 150 ms with
`centre=<the ring Goal test_perf_around_centre picks>`. Both medians are printed. The instrument check: with the clearing the median is higher than
without it (the two kinds of write are interleaved, so drift cancels), otherwise the clearing did nothing.
A red budget is a result: report the numbers, the builder brings the code under it, nobody loosens the number here.
"""

import pytest
from perf_store import ENABLED, NOW, build_store, copy_store, describe, median_ms, time_calls, uptime
from test_perf_around_centre import ring_goal_with_a_milestone_and_steps

pytestmark = [
    pytest.mark.perf,
    pytest.mark.skipif(not ENABLED, reason="perf test: the gaming PC only (INTENDORA_PERF=1)"),
]

WRITE_BUDGET_MS = 150.0
RUNS = 10


@pytest.fixture(scope="session")
def template_2m(tmp_path_factory):
    print(f"\nuptime at the start of the run: {uptime()}")  # noqa: T201
    info = build_store(tmp_path_factory.mktemp("perf-2m-template") / "store")
    print(describe(info))  # noqa: T201
    return info


@pytest.fixture
def store(template_2m, tmp_path):
    from intendora.store import open_store

    copy_store(template_2m["path"], str(tmp_path / "store"))
    s = open_store(str(tmp_path / "store"))
    yield s
    s.close()


def write(store, node_id, key, centre=None):
    from intendora.ops import record

    return record.record_event(
        store,
        {"kind": "done", "node_id": node_id, "idempotency_key": key},
        actor="person",
        via="web",
        now=NOW,
        centre=centre,
    )


def cold_write(store, node_id, key, centre=None):
    """The first write after a restart, a grid switch or a write from another door: nothing is kept."""
    store._last_projection = None
    return write(store, node_id, key, centre)


def timed_cold_writes(store, targets, prefix, centre=None):
    calls = [lambda i=i: cold_write(store, targets[i], f"{prefix}-{i}", centre) for i in range(RUNS)]
    return time_calls(calls)


def test_the_clearing_really_makes_the_write_slower(template_2m, store):  # the instrument
    targets = template_2m["write_targets"]
    write(store, targets[RUNS], "perf-2m-warm-up")
    cold, warm = [], []
    for i in range(RUNS // 2):
        s, _ = time_calls([lambda i=i: cold_write(store, targets[2 * i], f"perf-2m-i-cold-{i}")])
        cold += s
        s, _ = time_calls(
            [lambda i=i: write(store, targets[2 * i + 1], f"perf-2m-i-warm-{i}")]
        )  # reuses what the cold write kept
        warm += s
    cold_ms, warm_ms = median_ms(cold), median_ms(warm)
    print(f"\ninstrument: median kept projection cleared {cold_ms:.1f} ms, kept {warm_ms:.1f} ms")  # noqa: T201
    assert cold_ms > warm_ms, "clearing the kept projection did not make the write slower: the test measures nothing"


def test_a_cold_write_on_the_top_sheet_median_is_under_150_ms(template_2m, store):
    targets = template_2m["write_targets"]
    before = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    write(
        store, targets[RUNS], "perf-2m-top-warm-up"
    )  # a warm-up on a Habit the ten do not use (it keeps a projection; each timed write clears it)
    seconds, results = timed_cold_writes(store, targets, "perf-2m-top")
    median = median_ms(seconds)
    print(  # noqa: T201
        f"\ncold record_event, top sheet: median of {RUNS} = {median:.1f} ms (budget {WRITE_BUDGET_MS:.0f} ms), slowest {max(seconds) * 1000:.1f} ms"
    )  # noqa: T201
    assert all(r["ok"] and len(r["events"]) == 1 for r in results)
    assert store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"] == before + RUNS + 1
    assert median < WRITE_BUDGET_MS


def test_a_cold_write_with_a_centre_median_is_under_150_ms(template_2m, store):
    goal, _milestone, _nodes = ring_goal_with_a_milestone_and_steps(store)
    targets = template_2m["write_targets"]
    write(store, targets[RUNS], "perf-2m-nested-warm-up", centre=goal)
    seconds, results = timed_cold_writes(store, targets, "perf-2m-nested", centre=goal)
    median = median_ms(seconds)
    print(  # noqa: T201
        f"\ncold record_event, centre={goal}: median of {RUNS} = {median:.1f} ms (budget {WRITE_BUDGET_MS:.0f} ms), slowest {max(seconds) * 1000:.1f} ms"
    )  # noqa: T201
    assert all(r["ok"] and len(r["events"]) == 1 and "nodes" in r["patch"] for r in results)
    assert median < WRITE_BUDGET_MS
