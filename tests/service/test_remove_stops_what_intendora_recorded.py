"""`intendora remove` stops a process only when Intendora's own record names it and the process still has the recorded command line.

The processes are started by the test itself; the command runs in a child Python with a scratch HOME and INTENDORA_HOME, so the real machine
is never reached. Nothing is found by name: a process that looks like Intendora but has no record is left running.
"""

import json
import os
import pathlib
import subprocess
import sys
import threading
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
SLEEP = [sys.executable, "-c", "import time; time.sleep(300)", "intendora-test-child"]


@pytest.fixture
def scratch(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    (data / ".intendora-home").write_text("x")
    kids = []

    def child():
        proc = subprocess.Popen(SLEEP, stdin=subprocess.DEVNULL)
        threading.Thread(
            target=proc.wait, daemon=True
        ).start()  # reaped as soon as it ends, so it is gone and not a zombie
        kids.append(proc)
        return proc

    yield home, data, child
    for proc in kids:
        if proc.poll() is None:
            proc.kill()


def command_of(pid):
    sys.path.insert(0, str(ROOT / "src"))
    from intendora import running

    return running.command_of(pid)


def record(data, proc, command="same"):
    folder = data / "running"
    folder.mkdir(exist_ok=True)
    body = {
        "pid": proc.pid,
        "kind": "start",
        "port": 8771,
        "command": command_of(proc.pid) if command == "same" else command,
    }
    (folder / f"{proc.pid}.json").write_text(json.dumps(body))


def remove(home, data, *args):
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("CLAUDECODE", "INTENDORA_AGENT", "INTENDORA_DEMO_VAR", "XDG_DATA_HOME")
    }
    env.update(HOME=str(home), USERPROFILE=str(home), INTENDORA_HOME=str(data), PYTHONPATH=str(ROOT / "src"))
    return subprocess.run(
        [sys.executable, "-m", "intendora.cli", "remove", *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        cwd=ROOT,
    )


def gone(proc):
    end = time.monotonic() + 15
    while time.monotonic() < end:
        if proc.poll() is not None:
            return True
        time.sleep(0.1)
    return False


def test_a_recorded_process_is_listed_stopped_and_its_folder_removed(scratch):
    home, data, child = scratch
    proc = child()
    record(data, proc)
    dry = remove(home, data, "--dry-run")
    assert dry.returncode == 0 and f"process {proc.pid}" in dry.stdout and "will be stopped" in dry.stdout, (
        dry.stdout + dry.stderr
    )
    assert proc.poll() is None, "a dry run stops nothing"
    done = remove(home, data, "--yes")
    assert done.returncode == 0, done.stdout + done.stderr
    assert gone(proc) and f"stopped process {proc.pid}" in done.stdout
    assert not data.exists()


def test_a_process_whose_command_line_is_not_the_recorded_one_is_not_stopped(scratch):
    home, data, child = scratch
    proc = child()
    record(data, proc, command="intendora start --remembered")  # the pid is alive but is not what was recorded
    done = remove(home, data, "--yes")
    assert proc.poll() is None, "a reused process id must never be stopped"
    assert "cannot be shown to be Intendora's" in done.stdout
    assert not data.exists(), "the folder is still removed: that process was never Intendora's"


def test_a_process_that_looks_like_intendora_but_has_no_record_is_never_found(scratch):
    home, data, child = scratch
    proc = child()  # its command line says intendora; nothing records it
    done = remove(home, data, "--yes")
    assert done.returncode == 0, done.stdout + done.stderr
    assert proc.poll() is None


def test_a_play_run_stopped_from_outside_loses_its_temporary_copy_too(scratch):
    import shutil
    import tempfile

    home, data, child = scratch
    copy = pathlib.Path(tempfile.mkdtemp(prefix="intendora-play-"))
    (copy / "demo-store").mkdir()
    try:
        proc = child()
        record(data, proc)
        path = data / "running" / f"{proc.pid}.json"
        body = json.loads(path.read_text())
        path.write_text(json.dumps({**body, "kind": "play", "folder": str(copy)}))
        done = remove(home, data, "--yes")
        assert done.returncode == 0, done.stdout + done.stderr
        assert gone(proc) and not copy.exists(), done.stdout
    finally:
        shutil.rmtree(copy, ignore_errors=True)
