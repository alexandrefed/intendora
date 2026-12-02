"""Shared helpers for the `intendora share` checks: stub executables, a child process, a terminal for the first run.

The stubs
---------
`make_bin(tmp_path, ngrok=..., tailscale=...)` writes fake `ngrok` / `tailscale` programs into a folder that is the
whole PATH of the child, so the real ones are never reached. Each stub appends one JSON line per call to
`<bin>/<name>.calls` with {"argv": [...], "env": {...the variables the checks care about...}, "pid": N}.
The stub's mode comes from the variable STUB_MODE (read from the child's environment):
    ngrok:      "run" (default; runs until it is stopped, then writes `<bin>/ngrok.stopped`),
                "badtoken" (prints one error line on stderr and exits 1), "exits" (prints nothing, exits 1 after 0.3 s)
    tailscale:  "run" (default; `status --json` prints the name, `funnel <port>` runs until stopped),
                "nofunnel" (`funnel` prints that Funnel is not enabled and exits 1)
A call whose first argument is `version` or `--version` prints a version and exits 0 at once.

The fake start (the seam)
-------------------------
The variable INTENDORA_SHARE_START_COMMAND holds the command (shell-quoted words) that `share` runs INSTEAD OF
`python -m intendora.cli start`; share appends `--public-url <url> --public-port <N> --no-browser`.
`make_start(tmp_path, ...)` writes a fake one that records its argv in `<dir>/start.calls`, prints what the real
`start` prints in own sign-in mode, then a sign-in code line, and on SIGINT/SIGTERM writes `<dir>/start.stopped`.
Its mode comes from START_STUB_MODE: "run" (default) or "fails" (prints one line and exits 3 after 0.3 s).
"""

import contextlib
import fcntl
import json
import os
import pathlib
import re
import shlex
import signal
import subprocess
import sys
import termios
import threading
import time

from support_onecmd import ROOT, child_env, command

CODE_LINE = "Sign-in code for ChatGPT (chatgpt.com): K7QM-3XRD (works once, for 10 minutes)"
# Built at run time from pieces, so nothing in this folder looks like a real key.
TOKEN = "tok" + "_" + "-".join(["x7Qm", "pL2z", "9TfA", "Kd4w"])
DOMAIN = "quiet-otter-17.ngrok-free.app"
TS_NAME = "mybox.tail1234.ts.net"

NGROK_SRC = """#!{py}
import json, os, signal, sys, time, pathlib
here = pathlib.Path(__file__).resolve().parent
STARTED, MAX_LIFE = time.time(), 600  # a stub whose parent is gone (adopted by init) or that is 10 minutes old ends itself
args = sys.argv[1:]
if args[:1] in (["version"], ["--version"]):
    print("ngrok version 3.39.13"); sys.exit(0)
with open(here / "ngrok.calls", "a") as f:
    f.write(json.dumps({{"argv": args, "pid": os.getpid(), "env": {{k: os.environ.get(k) for k in ("NGROK_AUTHTOKEN", "NGROK_API_KEY")}}}}) + "\\n")
mode = os.environ.get("STUB_MODE", "run")
JSON = "--log-format=json" in args
if mode == "badtoken":
    text = "ERR_NGROK_105: The authtoken you specified does not look like a proper ngrok authtoken."
    print(json.dumps({{"lvl": "eror", "msg": "command failed", "err": text}}) if JSON else text, file=None if JSON else sys.stderr, flush=True)
    sys.exit(1)
if mode == "exits":
    time.sleep(0.3); sys.exit(1)
def stop(*_):
    (here / "ngrok.stopped").write_text("stopped")
    sys.exit(0)
signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
url = next((a.split("=", 1)[1] for a in args if a.startswith("--url=")), "")
print(json.dumps({{"lvl": "info", "msg": "started tunnel", "url": "https://" + url.replace("https://", "")}}) if JSON else "Session Status online", flush=True)
while True:
    time.sleep(0.1)
    if os.getppid() == 1 or time.time() - STARTED > MAX_LIFE:
        sys.exit(0)
"""

TAILSCALE_SRC = """#!{py}
import json, os, signal, sys, time, pathlib
here = pathlib.Path(__file__).resolve().parent
STARTED, MAX_LIFE = time.time(), 600  # a stub whose parent is gone (adopted by init) or that is 10 minutes old ends itself
args = sys.argv[1:]
if args[:1] in (["version"], ["--version"]):
    print("1.80.0"); sys.exit(0)
with open(here / "tailscale.calls", "a") as f:
    f.write(json.dumps({{"argv": args, "pid": os.getpid(), "env": {{}}}}) + "\\n")
if args[:1] == ["status"]:
    print(json.dumps({{"Self": {{"DNSName": "{name}."}}, "BackendState": "Running"}})); sys.exit(0)
mode = os.environ.get("STUB_MODE", "run")
if args[:1] == ["funnel"]:
    if mode == "nofunnel":
        print("Funnel is not enabled on your tailnet.", file=sys.stderr, flush=True); sys.exit(1)
    def stop(*_):
        (here / "tailscale.stopped").write_text("stopped")
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
    print("Available on the internet", flush=True)
    while True:
        time.sleep(0.1)
        if os.getppid() == 1 or time.time() - STARTED > MAX_LIFE:
            sys.exit(0)
sys.exit(0)
"""

START_SRC = """#!{py}
import json, os, signal, sys, time, pathlib
here = pathlib.Path(__file__).resolve().parent
STARTED, MAX_LIFE = time.time(), 600  # a stub whose parent is gone (adopted by init) or that is 10 minutes old ends itself
args = sys.argv[1:]
with open(here / "start.calls", "a") as f:
    f.write(json.dumps({{"argv": args, "pid": os.getpid(), "env": {{k: os.environ.get(k) for k in ("NGROK_AUTHTOKEN", "INTENDORA_NGROK_AUTHTOKEN")}}}}) + "\\n")
def value(flag):
    for i, a in enumerate(args):
        if a == flag: return args[i + 1]
        if a.startswith(flag + "="): return a.split("=", 1)[1]
url = value("--public-url"); port = value("--public-port")
def stop(*_):
    (here / "start.stopped").write_text("stopped")
    sys.exit(0)
signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
print("Intendora starts with a store in somewhere", flush=True)
print("Page: http://127.0.0.1:8771/", flush=True)
print(f"Public address for cloud AIs: {{url}}/mcp", flush=True)
print(f"Point your tunnel at http://127.0.0.1:{{port}} (only the connector and its sign-in answer there).", flush=True)
print("Name the connector Intendora.", flush=True)
print("When your AI app opens the sign-in page, a one-time code appears here.", flush=True)
print("Press Control-C to stop (the Control key, also on a Mac).", flush=True)
if os.environ.get("START_STUB_MODE") == "fails":
    time.sleep(0.3); print("start_failed: the store is held by another process.", flush=True); sys.exit(3)
time.sleep(0.4)
print("{code}", flush=True)
print("Connected: " + os.environ.get("START_STUB_AI", "ChatGPT (chatgpt.com)") + ". Disconnect it any time on the page, under Connected AIs.", flush=True)
while True:
    time.sleep(0.1)
    if os.getppid() == 1 or time.time() - STARTED > MAX_LIFE:
        sys.exit(0)
"""


def end_group(proc):
    """Unconditionally end `proc` and everything it started: its whole process group gets SIGKILL, then it is reaped.

    The tunnel stubs and the fake start are children of `share`, in the group `share` leads (each child is started in its own session, so the
    group id is the child's pid). Killing the group, not the one pid, is what leaves no stub behind when `share` itself is killed.
    """
    with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
        os.killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(subprocess.TimeoutExpired, OSError):
        proc.wait(timeout=10)


def _write(path, text):
    path.write_text(text)
    path.chmod(0o755)


def make_bin(tmp_path, ngrok=True, tailscale=False):
    """A folder that is the child's whole PATH, with the stubs asked for. Returns the folder."""
    folder = tmp_path / "bin"
    folder.mkdir(exist_ok=True)
    if ngrok:
        _write(folder / "ngrok", NGROK_SRC.format(py=sys.executable))
    if tailscale:
        _write(folder / "tailscale", TAILSCALE_SRC.format(py=sys.executable, name=TS_NAME))
    return folder


def make_start(tmp_path):
    """The fake start; returns (folder, the value for INTENDORA_SHARE_START_COMMAND)."""
    folder = tmp_path / "startstub"
    folder.mkdir(exist_ok=True)
    script = folder / "fake_start.py"
    script.write_text(START_SRC.format(py=sys.executable, code=CODE_LINE))
    script.chmod(0o755)
    return folder, shlex.join([sys.executable, str(script)])


def calls(folder, name):
    path = pathlib.Path(folder) / f"{name}.calls"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main_call(folder, name, first):
    """The recorded call whose first argument is `first` (the one that runs, not a version probe)."""
    found = [c for c in calls(folder, name) if c["argv"][:1] == [first]]
    return found[0] if found else None


def flag_value(argv, flag):
    for i, a in enumerate(argv):
        if a == flag and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(flag + "="):
            return a.split("=", 1)[1]
    return None


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def wait_until(test, timeout=60, step=0.1):
    end = time.time() + timeout
    while time.time() < end:
        value = test()
        if value:
            return value
        time.sleep(step)
    return None


def share_env(home, bin_folder, start_command=None, **more):
    """The child's environment: PATH is only the stub folder (the real ngrok or tailscale can never be reached)."""
    env = child_env(home, PATH=str(bin_folder), **more)
    for key in ("INTENDORA_NGROK_AUTHTOKEN", "INTENDORA_NGROK_DOMAIN", "NGROK_AUTHTOKEN"):
        env.pop(key, None)
    env["INTENDORA_TAILSCALE_APP_BINARY"] = str(
        pathlib.Path(home) / "no-tailscale-app"
    )  # the real Tailscale app on a Mac is never reached
    env.update(more)
    if start_command:
        env["INTENDORA_SHARE_START_COMMAND"] = start_command
    return env


class Share:
    """`intendora share ...` in a child process; `.lines` fills as it prints (stderr merged in)."""

    def __init__(self, env, *args):
        self.proc = subprocess.Popen(
            command("share", *args),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=ROOT,
            start_new_session=True,  # its own group: `end_group` reaches the stubs it started
            preexec_fn=lambda: signal.signal(
                signal.SIGINT, signal.SIG_DFL
            ),  # see Terminal: a backgrounded suite hands down an ignored SIGINT
        )
        self.lines = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            self.lines.append(line.rstrip("\n"))

    @property
    def text(self):
        return "\n".join(self.lines)

    def wait_for(self, pattern, timeout=60):
        rx = re.compile(pattern)

        def seen():
            if any(rx.search(ln) for ln in self.lines):
                return True
            if self.proc.poll() is not None:  # it ended: give the reader a moment, then stop waiting
                time.sleep(0.3)
                return any(rx.search(ln) for ln in self.lines) or None
            return False

        end = time.time() + timeout
        while time.time() < end:
            value = seen()
            if value is not False:
                return bool(value)
            time.sleep(0.1)
        return False

    def interrupt(self, timeout=60):
        self.proc.send_signal(signal.SIGINT)
        return self.proc.wait(timeout=timeout)

    def finish(self, timeout=60):
        code = self.proc.wait(timeout=timeout)
        time.sleep(0.2)
        return code

    def kill(self):
        """Stop the share this object started: Control-C first so it stops its own children, then, always, the whole group."""
        try:
            if self.proc.poll() is None:
                self.proc.send_signal(signal.SIGINT)
                try:  # noqa: SIM105
                    self.proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            end_group(self.proc)


def run_share(env, *args, timeout=90):
    """A share that is expected to end on its own: returns the finished process (text output, no terminal).

    Started in its own session, and its whole group is ended whatever happens (a timeout, an interrupt of the suite), so no stub outlives it.
    """
    proc = subprocess.Popen(
        command("share", *args),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=ROOT,
        start_new_session=True,
    )
    try:
        out, err = proc.communicate(timeout=timeout)
    except BaseException:
        end_group(proc)
        raise
    finally:
        end_group(proc)
    return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)


class Terminal:
    """`intendora share` on a pseudo-terminal, so the first run can ask (getpass needs a controlling terminal)."""

    def __init__(self, env, *args):
        master, slave = os.openpty()

        def become_the_terminal_owner():
            # A suite started in the background (`nohup ... &`, a job runner) inherits SIGINT as IGNORED, and Python then installs no Ctrl-C handler:
            # `intendora share` would never see the interrupt the test sends. The child gets the default back, whatever the suite was launched with.
            signal.signal(signal.SIGINT, signal.SIG_DFL)
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        self.proc = subprocess.Popen(
            command("share", *args),
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,
            cwd=ROOT,
            preexec_fn=become_the_terminal_owner,
        )
        os.close(slave)
        self.master = master
        self.out = ""
        self.sent = []

    def _pump(self, timeout):
        import select

        end = time.time() + timeout
        while time.time() < end:
            ready, _, _ = select.select([self.master], [], [], 0.1)
            if ready:
                try:
                    chunk = os.read(self.master, 4096)
                except OSError:
                    return
                if not chunk:
                    return
                self.out += chunk.decode("utf-8", errors="replace")
                return

    def read_until(self, pattern, timeout=60):
        rx = re.compile(pattern, re.IGNORECASE)
        end = time.time() + timeout
        while time.time() < end:
            if rx.search(self.out):
                return True
            self._pump(0.2)
            if self.proc.poll() is not None and not rx.search(self.out):
                self._pump(0.3)
                return bool(rx.search(self.out))
        return False

    def echo_is_off(self):
        """True while the terminal does not echo what is typed (read from the terminal's own settings)."""
        try:
            return not termios.tcgetattr(self.master)[3] & termios.ECHO
        except termios.error:
            return False

    def wait_for_echo_off(self, timeout=60):
        return bool(wait_until(self.echo_is_off, timeout))

    def wait_for_exit(self, timeout=60):
        return wait_until(lambda: self.proc.poll() is not None, timeout) is not None

    def send(self, text):
        self.sent.append(text)
        os.write(self.master, (text + "\n").encode())

    def interrupt(self, timeout=60):
        self.proc.send_signal(signal.SIGINT)
        return self.proc.wait(timeout=timeout)

    def close(self):
        try:
            if self.proc.poll() is None:
                self.proc.send_signal(signal.SIGINT)
                try:  # noqa: SIM105
                    self.proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            end_group(self.proc)  # the share leads its own session (setsid above): its group is its pid
            with contextlib.suppress(OSError):
                os.close(self.master)


def files_holding(folder, needle):
    """Every file under `folder` whose bytes contain `needle`."""
    hits = []
    for path in pathlib.Path(folder).rglob("*"):
        if path.is_file() and needle.encode() in path.read_bytes():
            hits.append(str(path))
    return hits


__all__ = [n for n in dir() if not n.startswith("_")]


def stopped(folder, name, first=None):
    """True once every recorded call of stub `name` (optionally only those whose first argument is `first`) is gone.

    A process that was stopped before it got as far as recording itself leaves no call: that counts as stopped.
    """
    found = [c for c in calls(folder, name) if first is None or c["argv"][:1] == [first]]
    return all(not alive(c["pid"]) for c in found)


def stop_leftovers(*folders):
    """Last resort at the end of a check: end any stub process this check's own stubs recorded and that is still alive."""
    for folder in folders:
        for path in pathlib.Path(folder).glob("*.calls"):
            for line in path.read_text().splitlines():
                with contextlib.suppress(ValueError, OSError, KeyError):
                    pid = json.loads(line)["pid"]
                    if alive(pid):
                        os.kill(pid, signal.SIGKILL)
