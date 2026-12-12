"""The record a running Intendora keeps of itself, so `intendora remove` can find and stop it without looking for it by name.

A start or a demo writes `running/<pid>.json` in its folder (the data folder, or the folder the demo's copy lives in) and takes it away
when it ends. The record holds the process id, the port, and the command line the process had, read back from the system. A process is
stopped only when it is alive and its command line is still exactly the recorded one.
"""

import contextlib
import json
import os
import pathlib
import signal
import subprocess
import sys
import time

FOLDER = "running"
STOP_WAIT = 10.0
STOP_STEP = 0.1
WINDOWS_QUERY = "(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine"


def command_of(pid):
    """The command line of the process `pid` as the system gives it, or None when there is no such process or it cannot be read."""
    if sys.platform == "win32":
        argv = ["powershell", "-NoProfile", "-Command", WINDOWS_QUERY.format(pid=int(pid))]
    elif sys.platform.startswith("linux"):
        try:
            raw = pathlib.Path(f"/proc/{int(pid)}/cmdline").read_bytes()
        except OSError:
            return None
        return raw.replace(b"\0", b" ").decode("utf-8", errors="replace").strip() or None
    else:
        argv = [
            "ps",
            "-p",
            str(int(pid)),
            "-o",
            "stat=",
            "-o",
            "command=",
        ]  # a process that has ended and is not yet collected shows as Z
    try:
        done = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    if sys.platform == "win32":
        return done.stdout.strip()
    state, _, command = done.stdout.strip().partition(" ")
    return None if state.startswith("Z") else command.strip() or None


@contextlib.contextmanager
def note(where, kind, port, **more):
    """Keep a record of this process in `<where>/running/` for as long as the block runs (never an error when it cannot be written)."""
    path = pathlib.Path(where) / FOLDER / f"{os.getpid()}.json"
    body = {"pid": os.getpid(), "kind": kind, "port": port, "command": command_of(os.getpid()), **more}
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.write_text(json.dumps(body), "utf-8")
    except OSError:
        path = None
    try:
        yield
    finally:
        if path is not None:
            with contextlib.suppress(OSError):
                path.unlink()


def records(folder):
    """(the record, its file) for each readable record in `<folder>/running/`; a file that is not a record is left out."""
    found = []
    for path in sorted((pathlib.Path(folder) / FOLDER).glob("*.json")):
        try:
            body = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(body, dict) and isinstance(body.get("pid"), int) and body["pid"] > 1:
            found.append((body, path))
    return found


def verdict(body):
    """'ours' (alive, and the command line is the recorded one), 'gone' (no such process), or 'unsure' (alive, but not shown to be Intendora's)."""
    now = command_of(body["pid"])
    if now is None:
        return "gone"
    return "ours" if body.get("command") and now == body["command"] else "unsure"


def stop(body):
    """Stop the verified process: ask it to end, wait, and force it only while it is still the same process. True when it is gone."""
    pid = body["pid"]
    with contextlib.suppress(OSError):
        os.kill(pid, signal.SIGTERM)
    end = time.monotonic() + STOP_WAIT
    while time.monotonic() < end:
        if verdict(body) != "ours":
            return verdict(body) == "gone"
        time.sleep(STOP_STEP)
    if verdict(body) == "ours" and hasattr(signal, "SIGKILL"):
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGKILL)
        time.sleep(0.5)
    return verdict(body) == "gone"
