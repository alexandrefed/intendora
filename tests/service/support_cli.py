"""Slice 2f: the helpers shared by the four test files of the slice. Written by the tester; the builder never edits tests/.

What the tests expect of the product (the plan's "Names every slice shares" and the brief of slice 2f; choices the brief
left open are marked "tester's choice" and repeated in the tester's report):

    intendora today [--date D] [--json]
    intendora done <id> [--time-slot S] [--yesterday] [--note T] [--json]
    intendora undo <event_id> [--json]
    intendora reflect [--sleep T] [--went-well T] [--differently T] [--json]
    common options --url, --store, --agent (the environment variables INTENDORA_URL and INTENDORA_AGENT)
    `intendora.cli.main(argv)` returns the exit code and prints; the tests call it in-process and capture it with capsys.
    --json prints the JSON of the plan's write result (`ok`, `result`, `events`, `undo`, `patch`, `seq`); `today --json`
    prints the body of `GET /api/day` (`day`, `cells`, `nodes`...). Without --json a write prints ONE plain line.
    Errors name the rule id in the text (stdout or stderr) and exit with `EXIT[code]`.

Real clocks: the command line has no clock option, so these tests read "today" from the store itself
(`intendora.ops.day.read_day`) and use only things that are true on any day (the daily Habit `h-daily` of `day_grid()`).
"""

import contextlib
import json
import pathlib
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta

import pytest
from support_record_and_patch import LOADED_AT, nodes_of, open_loaded

from conftest import day_grid, mod

AGENT_VAR, URL_VAR = "INTENDORA_AGENT", "INTENDORA_URL"
HELD = "The service is using this store. Stop it first, then run this again."


@dataclass
class Ran:
    code: int
    out: str
    err: str

    @property
    def text(self):
        return self.out + self.err

    def json(self):
        try:
            return json.loads(self.out)
        except ValueError:
            pytest.fail(f"stdout is not JSON (exit {self.code}): {self.out!r} / stderr {self.err!r}")


def run(capsys, *argv):
    """`intendora.cli.main(argv)` in this process. A usage error (SystemExit) becomes its exit code, so a command that does not exist yet fails on its code."""
    capsys.readouterr()
    try:
        code = mod("cli").main([str(a) for a in argv])
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
    seen = capsys.readouterr()
    return Ran(code, seen.out, seen.err)


# ---------------------------------------------------------------- stores
def loaded_path(tmp_path, name="s"):
    """A closed store folder holding `day_grid()` (Europe/Paris, day start 04:00), loaded on 2026-11-30."""
    path = tmp_path / name
    open_loaded(path).close()
    return path


def rows(path, cypher, **params):
    """Rows from a store that nobody holds; the store is closed again before this returns."""
    s = mod("store").open_store(str(path))
    try:
        return s.query(cypher, params)
    finally:
        s.close()


def record_events(path):
    """Every record_event and reverse_event of the store, oldest first."""
    return rows(
        path,
        "MATCH (e:Event) WHERE e.op IN ['record_event', 'reverse_event'] "
        "RETURN e.id AS id, e.kind AS kind, e.actor AS actor, e.via AS via, e.day AS day, e.node_id AS node_id, "
        "e.recorded_late AS recorded_late, e.time_slot AS time_slot, e.note AS note ORDER BY e.seq",
    )


def reflection_events(path):
    out = rows(
        path,
        "MATCH (e:Event {kind: 'reflection'}) "
        "RETURN e.id AS id, e.seq AS seq, e.actor AS actor, e.via AS via, e.about_day AS about_day, "
        "e.after_json AS after_json ORDER BY e.seq",
    )
    for r in out:
        r["lines"] = json.loads(r["after_json"]) if r["after_json"] else None
    return out


def all_events(path):
    return rows(path, "MATCH (e:Event) RETURN count(e) AS n")[0]["n"]


def real_today(path):
    """The day the service clock gives right now for this store (read by the product's own read)."""
    s = mod("store").open_store(str(path))
    try:
        return date.fromisoformat(mod("ops.day").read_day(s)["day"])
    finally:
        s.close()


def node_of(body, node_id):
    got = nodes_of(body)
    assert node_id in got, f"{node_id} has no square: {sorted(got)}"
    return got[node_id]


def today_body(capsys, *where, extra=()):
    """`intendora today --json` with `where` (for example `--store P`) and the body, after checking the exit code."""
    r = run(capsys, "today", *where, *extra, "--json")
    assert r.code == 0, (r.code, r.text)
    return r.json()


# ---------------------------------------------------------------- a real service, as a subprocess
def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def dead_url():
    """An address on which nothing listens (a port that was free a moment ago)."""
    return f"http://127.0.0.1:{free_port()}"


def _answers(url):
    try:
        with urllib.request.urlopen(url + "/api/grid", timeout=2) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


@contextlib.contextmanager
def serving(path, tmp_path):
    """`intendora serve --store P --port <free>` as a subprocess, polled for at most 10 s, terminated by its own handle."""
    port = free_port()
    exe = pathlib.Path(sys.executable).parent / "intendora"
    assert exe.exists(), f"console command not installed: {exe}"
    log = open(tmp_path / f"serve-{port}.log", "w+")  # noqa: SIM115
    proc = subprocess.Popen([str(exe), "serve", "--store", str(path), "--port", str(port)], stdout=log, stderr=log)
    url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 10
        up = False
        while time.monotonic() < deadline and proc.poll() is None:
            if _answers(url):
                up = True
                break
            time.sleep(0.2)
        log.seek(0)
        assert up, ("the service did not answer within 10 s", proc.poll(), log.read())
        yield url
    finally:
        if proc.poll() is None:
            proc.terminate()  # the process we started, by its own handle
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        log.close()
    assert proc.returncode is not None


__all__ = [
    "AGENT_VAR", "HELD", "LOADED_AT", "URL_VAR", "Ran", "all_events", "day_grid", "dead_url", "free_port",
    "loaded_path", "node_of", "real_today", "record_events", "reflection_events", "rows", "run", "serving",
    "timedelta", "today_body",
]  # fmt: skip
