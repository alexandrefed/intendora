"""The processes of a connect run: Intendora's own start (the command, the port), the tunnel as a child, and the watching of both."""

import itertools
import json
import os
import re
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time

from intendora import guide_words as words
from intendora import seams
from intendora.share.base import (
    ACTIVE,
    DOMAIN_VARIABLE,
    EXIT_KEY_DEAD,
    EXIT_SETUP,
    EXIT_STOPPED,
    NGROK_BUSY,
    PAGE_PORT,
    PHONE_LINE,
    SAID_BY_SHARE,
    TOKEN_VARIABLE,
    say_changes,
    tell,
)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_words():
    named = seams.share_start_command()
    return shlex.split(named) if named else [sys.executable, "-m", "intendora.cli", "start"]


class Child:
    """A child process in its own process group, its output read by a thread that keeps the last lines."""

    def __init__(self, argv, env, on_line=None):
        self.proc = subprocess.Popen(
            argv,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            start_new_session=True,
        )
        self.tail = []
        self.born = time.time()
        self._on_line = on_line
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self):
        for raw in self.proc.stdout:
            line = raw.rstrip("\n")
            self.tail = [*self.tail[-19:], line]
            if self._on_line:
                self._on_line(line)

    def poll(self):
        return self.proc.poll()

    def settle(self):
        self._reader.join(timeout=2)

    def stop(self):
        if self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
            except OSError:
                pass
        self.settle()


def clean_env(*drop):
    return {k: v for k, v in os.environ.items() if k not in drop}


def _plain(line):
    """A line of a child's output as a person reads it: ngrok's JSON log lines become their error text or their message."""
    try:
        data = json.loads(line)
    except ValueError:
        return line
    text = str(data.get("err") or data.get("msg") or "") if isinstance(data, dict) else ""
    lines = text.strip().splitlines()
    return lines[0] if lines else line


_TOKEN_LINE = re.compile(r"(authtoken\s*[:=]\s*)\S+", re.IGNORECASE)


_TOKEN_SHAPED = re.compile(r"\b[0-9A-Za-z]{20,}_[0-9A-Za-z]{20,}\b|\bitd_[\w-]{20,}")


def _redact(text, secret=None):
    """A line a child printed, without any key in it: the one Intendora knows, an `authtoken:` value, anything shaped like a token."""
    if secret:
        text = text.replace(secret, "***")
    return _TOKEN_SHAPED.sub("***", _TOKEN_LINE.sub(r"\1***", text))


def _ended(tunnel, tunnel_name, secret):
    """The exit code when the tunnel ended on its own: a refused key, a busy account, or a stop with its last lines."""
    tunnel.settle()
    seen = "\n".join(tunnel.tail)
    if tunnel_name == "ngrok":
        if "ERR_NGROK_107" in seen:
            return EXIT_KEY_DEAD
        for code, plain in NGROK_BUSY.items():
            if code in seen:
                tell(plain, err=True)
                if code == "ERR_NGROK_108" and ACTIVE.hooks is not None and ACTIVE.hooks.remembered:
                    tell(words.BUSY_MAYBE_OURS, err=True)
                return EXIT_SETUP
    tell(f"{tunnel_name} stopped on its own, so Intendora is stopping too.", err=True)
    for line in tunnel.tail[-5:]:
        shown = _plain(line)
        tell(f"  {_redact(shown, secret)}", err=True)
    if tunnel_name == "ngrok":
        tell("If the token or the domain is wrong, run `intendora connect --reset` and start again.", err=True)
    return EXIT_STOPPED


def _stop_on_signals():
    """A terminate and, where there is one, a hangup (a dropped ssh) end the run like Control-C, so both children are stopped."""
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, signal.default_int_handler)


def watch(children, tunnel_name, secret=None):
    """Run until Control-C (exit 0) or until a child ends (stop the rest, exit non-zero). `children` is (start,) or (start, tunnel)."""
    start, *tunnels = children
    tunnel = tunnels[0] if tunnels else None
    _stop_on_signals()
    try:
        while True:
            if tunnel is not None and tunnel.poll() is not None:
                return _ended(tunnel, tunnel_name, secret)
            if start.poll() is not None:
                start.settle()
                also = f", so {tunnel_name} is stopping too" if tunnel is not None else ""
                tell(f"Intendora stopped on its own (exit {start.poll()}){also}.", err=True)
                return EXIT_STOPPED
            time.sleep(0.1)
    except KeyboardInterrupt:
        return 0
    finally:
        for child in children:
            child.stop()


class Run:
    """One start of Intendora and its tunnel: relays what the start says, and gives the address only once the tunnel is up.

    While `held` (the own-domain wait), what follows the start's address line is kept and said, in order, by `release()`.
    """

    def __init__(self, host, app, held=False):
        self.url = f"https://{host}"
        self.app = app
        self.up = threading.Event()  # ngrok's `started tunnel` line has come
        self.tunnel = None
        self.ngrok = False  # ngrok's interstitial page shows only on its own addresses
        self.announced = False
        self.told_what_next = False
        self.held, self._kept = held, []
        self._lock = threading.RLock()

    def on_tunnel_line(self, line):
        """ngrok's own JSON log: the tunnel is up when its `started tunnel` line comes, never after a fixed wait."""
        try:
            data = json.loads(line)
        except ValueError:
            return
        if isinstance(data, dict) and data.get("msg") == words.NGROK_STARTED_MSG:
            self.up.set()

    def _announce(self):
        hooks = ACTIVE.hooks
        remote = hooks.remote if hooks else None
        if remote is None:
            tell(f"Add a connector named Intendora in your AI app with this address: {self.url}/mcp")
        # The address is the line to copy: let a terminal show it on its own before the next line.
        time.sleep(0.15)
        if remote is not None:
            for line in remote.steps(self.url) if hooks.steps else ():
                tell(line)
        else:
            if hooks is None or hooks.steps:
                tell((words.STEPS_NGROK if self.ngrok else words.STEPS)[self.app].format(url=self.url))
            tell(PHONE_LINE.format(url=self.url))
        tell("Press Control-C to stop (the Control key, also on a Mac).")

    def on_start_line(self, line):
        if any(line.startswith(known) for known in SAID_BY_SHARE):
            return
        tell(line)
        with self._lock:
            if line.startswith("Page:") and not self.announced:
                self.announced = True
                self._later("page", line)
            elif line.startswith("Connected:") and not self.told_what_next:
                self.told_what_next = True
                self._later("connected", line)

    def _later(self, event, line):
        if self.held:
            self._kept.append((event, line))
        else:
            self._happen(event, line)

    def release(self):
        """The own-domain wait is over: say what was kept, in the order it came."""
        with self._lock:
            self.held, kept, self._kept = False, self._kept, []
            for event, line in kept:
                self._happen(event, line)

    def _happen(self, event, line):
        if event == "page":
            self._announce()
            self._tell_the_guide(line)
        else:
            self._connected()

    def _tell_the_guide(self, page_line):
        hooks = ACTIVE.hooks
        if hooks is not None and hooks.on_address:
            found = PAGE_PORT.search(page_line)
            hooks.on_address(int(found.group(1)) if found else None)

    def _connected(self):
        hooks = ACTIVE.hooks
        if hooks is None:
            tell(words.AFTER[self.app])
            return
        if hooks.on_connected:
            hooks.on_connected()
        say_changes()
        hooks.changes_said = True
        if hooks.after:
            lines = hooks.remote.after(self.url) if hooks.remote else [words.AFTER[self.app]]
            # lazily: question 4 follows the last line
            for line in itertools.chain(lines, [words.KEEP_AWAKE] if hooks.awake else []):
                tell(line)


def _tailscale_up(tunnel):
    """True when a Funnel started a moment ago is still running; its refusal is printed."""
    deadline = time.time() + 1.5
    while time.time() < deadline and tunnel.poll() is None:
        time.sleep(0.05)
    if tunnel.poll() is None:
        return True
    tunnel.settle()
    for line in tunnel.tail:
        tell(line, err=True)
    return False


def _await_ngrok(run, secret, on_started=None):
    """None once ngrok says `started tunnel`; else the exit code (the tunnel ended first, or Control-C: 0). Nothing of Intendora is started yet."""
    _stop_on_signals()
    try:
        while not run.up.is_set():
            if run.tunnel.poll() is not None:
                return _ended(run.tunnel, "ngrok", secret)
            time.sleep(0.05)
    except KeyboardInterrupt:
        return 0
    finally:
        if not run.up.is_set():
            run.tunnel.stop()
    if on_started:
        on_started()
    return None


def run_both(
    host, tunnel_argv, tunnel_env, tunnel_name, public_port, app, secret=None, tunnel_first=False, on_started=None
):
    run = Run(host, app)
    run.ngrok = tunnel_name == "ngrok"
    run.tunnel = Child(tunnel_argv, tunnel_env, run.on_tunnel_line)
    if tunnel_first and not _tailscale_up(run.tunnel):
        return EXIT_SETUP
    if tunnel_name == "ngrok":
        ended = _await_ngrok(run, secret, on_started)
        if ended is not None:
            return ended
    return watch((start_child(run, public_port), run.tunnel), tunnel_name, secret)


def start_child(run, public_port):
    """Intendora's own start, told the public address and the port the tunnel (or the person's reverse proxy) sends to."""
    argv = [*start_words(), "--public-url", run.url, "--public-port", str(public_port), "--no-browser"]
    return Child(argv, clean_env("NGROK_AUTHTOKEN", TOKEN_VARIABLE, DOMAIN_VARIABLE), run.on_start_line)
