"""Slice 3b: the helpers shared by the three service test files of the slice. Written by the tester; the builder never edits tests/.

Names the tests expect the builder to implement (the plan, "Slice 3b", contract of the tester brief; every one is also listed in
the tester's report):

    intendora.store.Store.path                 the folder the store was opened on
    intendora.store.Store.flushed(work)        owner-thread job: flush, then work(tx) with autocommit ON; returns work's result
    intendora.store.open_store(path, read_only=False)
    intendora.ops.backup.counts(query)         {nodes, links, events, constraints, drafts, schema_version, seq}
    intendora.ops.backup.backup(store, backup_dir, *, keep=30, label=None, now=None) -> {ok, path, counts}
    intendora.ops.backup.export_all(store)     {format, exported_at, seq, nodes, links, events, settings, drafts, proposals}
    intendora.restore_check                    `python -m intendora.restore_check <store folder>` prints counts as JSON, exit 0; one line, exit 2
    POST /api/backup {label?, keep?}, GET /api/export, create_app(..., backup_dir=None, keep=30)
    intendora backup | restore | export, and `intendora serve --backup-dir`

How the tests reach what the brief leaves open (each is repeated in the report):
  * The restore check's child process is staged through `subprocess.run` as an attribute of the `subprocess` module (the builder
    brief names `subprocess.run`), the copy through `shutil.copytree` and the disk through `shutil.disk_usage`, also as attributes.
  * Every test removes CLAUDECODE, INTENDORA_AGENT and INTENDORA_URL from the environment (slice 3a's Claude rule is not 3b's).
  * Every POST to the service carries an allowed Origin or `Intendora-Client: cli` (3a's `a_write_names_its_door` is not pinned here).
"""

import contextlib
import json
import pathlib
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import namedtuple
from datetime import UTC, date, datetime, timedelta

import pytest
from support_cli import HELD, Ran, free_port, run  # noqa: F401  (re-exported for the three test files)
from support_record_and_patch import LOADED_AT, NOW_MON, open_loaded

from conftest import DEMO, mod

UTC = UTC
GIB = 1024**3
ORIGIN = "http://testserver"
FOUR = ("SUPPORTS", "REQUIRES", "BLOCKS", "STEP_OF")
CHECK_FILE = "restore-check.json"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("CLAUDECODE", "INTENDORA_AGENT", "INTENDORA_URL"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def at(year, month, day, hour=3, minute=0, second=0):
    """An aware UTC instant; the service clock is read as an instant and the folder name is its UTC form."""
    return datetime(year, month, day, hour, minute, second, tzinfo=UTC)


def stamp_of(instant):
    return instant.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


# ---------------------------------------------------------------- stores
def day_store(tmp_path, name="s"):
    """An OPEN store holding `day_grid()` (Europe/Paris), loaded on 2026-11-30. The caller closes it."""
    return open_loaded(tmp_path / name)


def demo_store(tmp_path, name="d"):
    """An OPEN store holding the invented demo grid (all four link kinds; Europe/Lisbon), loaded on 2026-11-30."""
    s = mod("store").open_store(str(tmp_path / name))
    mod("loader").load_grid(s, json.loads(DEMO.read_text()), now=LOADED_AT)
    return s


def closed_day_store(tmp_path, name="s"):
    path = tmp_path / name
    open_loaded(path).close()
    return path


def rows(path, cypher, **params):
    """Rows from a store folder nobody holds (opened and closed again)."""
    s = mod("store").open_store(str(path))
    try:
        return s.query(cypher, params)
    finally:
        s.close()


def live_counts(store):
    """The seven counts worked out here with plain Cypher, independent of `intendora.ops.backup.counts`."""
    one = lambda cy: store.query(cy)[0]["n"]  # noqa: E731
    meta = store.query("MATCH (m:Meta {key: 'schema'}) RETURN m.version AS version, m.seq AS seq")[0]
    return {
        "nodes": one("MATCH (n:Node) RETURN count(n) AS n"),
        "links": sum(one(f"MATCH ()-[r:{t}]->() RETURN count(r) AS n") for t in FOUR),
        "events": one("MATCH (e:Event) RETURN count(e) AS n"),
        "constraints": len(store.query("SHOW CONSTRAINTS")),
        "drafts": one("MATCH (d:Draft) RETURN count(d) AS n"),
        "schema_version": meta["version"],
        "seq": meta["seq"],
    }


def folder_counts(path, read_only=False):
    """The same seven counts for a store folder nobody holds; `read_only=True` for a backup, which must not change."""
    s = mod("store").open_store(str(path), read_only=True) if read_only else mod("store").open_store(str(path))
    try:
        return live_counts(s)
    finally:
        s.close()


def extra_event(store, n, now=NOW_MON, node="h-daily"):
    return mod("ops.record").record_event(
        store, {"kind": "extra", "node_id": node, "idempotency_key": f"k3b-{n}"}, actor="person", via="web", now=now
    )


def add_raw_events(store, how_many):
    """Add `how_many` plain Event nodes to the store, one transaction, with the next seq numbers and Meta.seq moved to match."""
    base = store.query("MATCH (m:Meta {key: 'schema'}) RETURN m.seq AS seq")[0]["seq"]
    when = at(2026, 12, 1, 10)
    batch = [
        {
            "target": "h-daily",
            "props": {
                "id": f"e-raw{base + i:07d}", "seq": base + i, "kind": "done", "actor": "person", "op": "record_event",
                "via": "web", "at": when, "day": when.date(), "idempotency_key": f"k-raw-{base + i}",
            },
        }
        for i in range(1, how_many + 1)
    ]  # fmt: skip
    insert = "UNWIND $rows AS r MATCH (t:Node {id: r.target}) CREATE (e:Event) SET e = r.props CREATE (e)-[:ON]->(t) RETURN count(e) AS n"

    def work(tx):
        for i in range(0, how_many, 1000):
            tx.query(insert, {"rows": batch[i : i + 1000]})
        tx.query("MATCH (m:Meta {key: 'schema'}) SET m.seq = $seq RETURN m.seq AS seq", {"seq": base + how_many})

    store.transaction(work)


def read_check(folder):
    return json.loads((pathlib.Path(folder) / CHECK_FILE).read_text())


def names(folder):
    folder = pathlib.Path(folder)
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


def dated(folder):
    """The folders in `folder` that are named like a backup made without a label."""
    import re

    return [n for n in names(folder) if re.fullmatch(r"\d{8}T\d{6}Z", n)]


def files_under(root):
    root = pathlib.Path(root)
    return {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}


def fingerprint(root):
    """Size and modification time of every file under `root`: equal before and after means nothing was written."""
    root = pathlib.Path(root)
    return {str(p.relative_to(root)): (p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}


def tree_size(root):
    return sum(p.stat().st_size for p in pathlib.Path(root).rglob("*") if p.is_file())


# ---------------------------------------------------------------- staging the three things the brief names
def stage_check(monkeypatch, **delta):
    """Wrap `subprocess.run`: the real child runs, and what it printed is shifted by `delta` (e.g. events=777) when it is the
    restore check. Returns the list of (args, kwargs) of every call, so a test can read how the child was started."""
    real = subprocess.run
    calls = []

    def fake(args, *a, **kw):
        calls.append((list(map(str, args)), dict(kw)))
        done = real(args, *a, **kw)
        if delta and "intendora.restore_check" in calls[-1][0]:
            data = json.loads(done.stdout)
            for key, value in delta.items():
                data[key] += value
            text = json.dumps(data) + "\n"
            out = text.encode() if isinstance(done.stdout, bytes) else text
            return subprocess.CompletedProcess(done.args, done.returncode, out, done.stderr)
        return done

    monkeypatch.setattr(subprocess, "run", fake)
    return calls


def stage_broken_check(monkeypatch):
    """The child exits with 2 and prints one line, as `restore_check` does when it cannot open a folder."""

    def fake(args, *a, **kw):  # noqa: ARG001
        return subprocess.CompletedProcess(args, 2, "", "cannot open this folder as a store\n")

    monkeypatch.setattr(subprocess, "run", fake)


def stage_disk(monkeypatch, free):
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: usage(10**15, 10**15 - free, free))


def stage_slow_copy(monkeypatch, seconds=0.5):
    """`shutil.copytree` waits before it copies, so a write that is not held off by the backup would land in that wait.
    Returns an Event that is set the moment the copy starts."""
    real = shutil.copytree
    entered = threading.Event()

    def slow(*a, **kw):
        entered.set()
        time.sleep(seconds)
        return real(*a, **kw)

    monkeypatch.setattr(shutil, "copytree", slow)
    return entered


# ---------------------------------------------------------------- a real service, as a subprocess, with its own arguments
def _answers(url):
    try:
        with urllib.request.urlopen(url + "/api/grid", timeout=2) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


@contextlib.contextmanager
def serving_with(path, tmp_path, *extra):
    """`intendora serve --store P --port <free> *extra` as a subprocess, polled for at most 15 s, ended by its own handle."""
    port = free_port()
    exe = pathlib.Path(sys.executable).parent / "intendora"
    assert exe.exists(), f"console command not installed: {exe}"
    log = open(tmp_path / f"serve3b-{port}.log", "w+")  # noqa: SIM115
    proc = subprocess.Popen(
        [str(exe), "serve", "--store", str(path), "--port", str(port), *map(str, extra)], stdout=log, stderr=log
    )
    url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 15
        up = False
        while time.monotonic() < deadline and proc.poll() is None:
            if _answers(url):
                up = True
                break
            time.sleep(0.2)
        log.seek(0)
        assert up, ("the service did not answer within 15 s", proc.poll(), log.read())
        yield url
    finally:
        if proc.poll() is None:
            proc.terminate()  # the process this test started, by its own handle
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        log.close()


def rule_of(exc):
    """The rule id an exception carries once a door has turned it into the one error shape."""
    return mod("ops.result").error_body(exc)["error"]["rule"]


def code_of(exc):
    return mod("ops.result").error_body(exc)["error"]["code"]


def a_day(offset=0):
    return date(2026, 12, 1) + timedelta(days=offset)


__all__ = [
    "CHECK_FILE", "FOUR", "GIB", "HELD", "NOW_MON", "ORIGIN", "UTC", "Ran", "a_day", "add_raw_events", "at", "clean_env",
    "closed_day_store", "code_of", "day_store", "demo_store", "dated", "extra_event", "files_under", "fingerprint",
    "folder_counts", "free_port", "live_counts", "names", "read_check", "rows", "rule_of", "run", "serving_with",
    "stage_broken_check", "stage_check", "stage_disk", "stage_slow_copy", "stamp_of", "tree_size",
]  # fmt: skip
