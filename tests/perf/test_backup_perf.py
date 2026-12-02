"""Slice 3b: a backup of the 50,000-event store, on the gaming PC. Written by the tester; the builder never edits tests/.

Marked `perf` and skipped unless INTENDORA_PERF=1, so the Mac collects it and shows every test as skipped; nothing heavy is
imported here and the store is built only when the variable is set. NEVER set it on the Mac. Run on the box, nothing else running:

    INTENDORA_PERF=1 uv run pytest -q tests/perf/test_backup_perf.py -s

The store is the one `perf_store.build_store` makes for slice 2j (50,000 events, `Meta.seq` 50,000). There is no time budget: the
plan asks for the check to pass and for the duration and the size to be printed, so they can be written in the evidence
note. `tests/perf/` has no conftest (see the naming note in `perf_store.py`), so this file builds its own template; a run of the
whole folder builds it twice.
"""

import json
import subprocess
import time
from datetime import UTC, datetime

import pytest
from perf_store import ENABLED, TOTAL, build_store, copy_store, describe, uptime

pytestmark = [
    pytest.mark.perf,
    pytest.mark.skipif(not ENABLED, reason="perf test: the gaming PC only (INTENDORA_PERF=1)"),
]


@pytest.fixture(scope="session")
def template(tmp_path_factory):
    print(f"\nuptime at the start of the run: {uptime()}")  # noqa: T201
    info = build_store(tmp_path_factory.mktemp("perf-backup-template") / "store")
    print(describe(info))  # noqa: T201
    return info


@pytest.fixture
def store(template, tmp_path):
    from intendora.store import open_store

    copy_store(template["path"], str(tmp_path / "store"))
    s = open_store(str(tmp_path / "store"))
    yield s
    s.close()


def du_bytes(folder):
    out = subprocess.run(["du", "-sb", str(folder)], capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr
    return int(out.stdout.split()[0])


def test_a_backup_of_the_50000_event_store_passes_its_restore_check(store, tmp_path):
    from intendora.ops.backup import backup, counts

    live = counts(store.query)
    assert live["events"] == TOTAL and live["seq"] == TOTAL and live["nodes"] > 0 and live["constraints"] > 0
    started = time.perf_counter()
    out = backup(store, tmp_path / "backups", now=datetime(2026, 12, 9, 10, 0, tzinfo=UTC))
    seconds = time.perf_counter() - started
    folder = tmp_path / "backups" / "20261209T100000Z"
    chk = json.loads((folder / "restore-check.json").read_text())
    assert out["ok"] is True and chk["ok"] is True
    assert chk["live"] == chk["copy"] == live == out["counts"]
    assert counts(store.query) == live  # a backup wrote no event and moved no seq
    print(f"\nbackup of {live['events']} events: {seconds:.2f} s, {du_bytes(folder)} bytes (du -sb) at {folder.name}")  # noqa: T201
    print(f"uptime after the backup: {uptime()}")  # noqa: T201


def test_an_export_of_the_50000_event_store_has_every_event_once(store):
    from intendora.ops.backup import counts, export_all

    live = counts(store.query)
    started = time.perf_counter()
    out = export_all(store)
    seconds = time.perf_counter() - started
    seqs = [e["seq"] if "seq" in e else e["props"]["seq"] for e in out["events"]]
    assert len(seqs) == TOTAL and seqs == sorted(set(seqs)) and out["seq"] == live["seq"]
    assert (len(out["nodes"]), len(out["links"])) == (live["nodes"], live["links"])
    print(f"\nexport of {TOTAL} events: {seconds:.2f} s")  # noqa: T201
