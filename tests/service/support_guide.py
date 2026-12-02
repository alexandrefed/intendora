"""Shared helpers for the `intendora connect` checks (slice 1 of the guided first run): a world, a terminal, stubs, the words.

The world
---------
`guide_world(tmp_path)` is a context manager. It makes four folders under `tmp_path`:
    home      HOME of the child: where an app's own config goes (`~/.cursor/mcp.json`, Claude Desktop's file ...)
    data      INTENDORA_HOME of the child: the store, `share.json`; never a place for an app's config
    project   the child's working folder (so a file written "in the project" would be seen here)
    bin       the child's whole PATH: only the stubs asked for, so the real `claude`, `npx`, `ngrok`, `tailscale` are never reached
Stubs written into `bin` (each appends one JSON line per call to `<bin>/<name>.calls`):
    npx         exits 0 (it only has to exist: Claude Desktop reaches Intendora through it)
    claude      `mcp get <n>` exits scenario.get_exit, `mcp remove` exits scenario.remove_exit, `mcp add` prints scenario.add_stderr on
                stderr and exits scenario.add_exit; the scenario is `claude.scenario.json` (written by `claude_scenario`)
    ngrok, tailscale   the auto stubs of support_share_auto.py (scenario via `world.scenario(...)`)
The fake start of support_share.make_start stands in for `start` on the web route.

The words
---------
Every text the person reads is a constant of `intendora.guide_words` (the owner can veto each one); tests ask for it by name through
`word(name, **fill)`, which imports the module only when a test runs (a missing module fails that test, not the collection).
"""

import contextlib
import fcntl
import json
import os
import pathlib
import re
import select
import signal
import subprocess
import sys
import termios
import threading

from support_onecmd import ROOT, Running, command, free_port
from support_share import (
    Share,
    Terminal,
    calls,
    end_group,
    make_start,
    share_env,
    stop_leftovers,
    wait_until,
)
from support_share_auto import make_auto_bin, set_scenario

NEW_KEY = (
    "new" + "_" + "-".join(["Pq4v", "Lm8z", "2WcR", "Ts6k"])
)  # built at run time: nothing here looks like a real key
OLD_KEY = "old" + "_" + "-".join(["Hd3n", "Yb7x", "5GfE", "Ja9u"])
SOON = 25  # a line that never comes is a failure after this many seconds, not 60

APP_LABELS = {
    "claude-desktop": "Claude Desktop",
    "cursor": "Cursor",
    "gemini-cli": "Gemini CLI",
    "vscode": "VS Code",
    "claude-code": "Claude Code",
}
RESTART_WORD = {
    "claude-desktop": "RESTART_CLAUDE_DESKTOP",
    "cursor": "RESTART_CURSOR",
    "gemini-cli": "RESTART_GEMINI_CLI",
    "vscode": "RESTART_VSCODE",
    "claude-code": "RESTART_CLAUDE_CODE",
}

NPX_SRC = "#!{py}\nimport json, pathlib, sys\nwith open(pathlib.Path(__file__).resolve().parent / 'npx.calls', 'a') as f:\n    f.write(json.dumps({{'argv': sys.argv[1:]}}) + '\\n')\n"
CLAUDE_SRC = """#!{py}
import json, pathlib, sys
here = pathlib.Path(__file__).resolve().parent
args = sys.argv[1:]
if args[:1] in (["--version"], ["version"]):
    print("1.0.0"); sys.exit(0)
with open(here / "claude.calls", "a") as f:
    f.write(json.dumps({{"argv": args}}) + "\\n")
scn = json.loads((here / "claude.scenario.json").read_text())
store = here / "claude.store.json"
if args[:2] == ["mcp", "get"]:
    if scn["get_exit"] == 0 and store.exists():
        entry = json.loads(store.read_text())
        print("intendora:\\n  Scope: User config (available in all your projects)\\n  Type: http\\n  URL: " + entry["url"] + "\\n  Headers:\\n    " + entry["header"])
    sys.exit(scn["get_exit"])
if args[:2] == ["mcp", "remove"]:
    if scn["remove_exit"] == 0:
        store.unlink(missing_ok=True)
    sys.exit(scn["remove_exit"])
if args[:2] == ["mcp", "add"]:
    if "--header" in args and scn["add_exit"] == 0:
        store.write_text(json.dumps({{"url": next(a for a in args if a.startswith("http")), "header": args[args.index("--header") + 1]}}))
    if scn["add_stderr"]:
        print(scn["add_stderr"], file=sys.stderr)
    sys.exit(scn["add_exit"])
sys.exit(0)
"""


def word(name, **fill):
    """The constant `name` of `intendora.guide_words`, filled, and checked to be a real text (a test never passes on an empty one)."""
    import importlib

    value = getattr(importlib.import_module("intendora.guide_words"), name)
    assert isinstance(value, str) and value.strip(), f"guide_words.{name} is not a text: {value!r}"
    return value.format(**fill) if fill else value


def squash(text):
    """The text with every run of white space (a pseudo-terminal's \\r\\n too) as one space: layout does not matter, words do."""
    return " ".join(text.split())


def words_regex(text):
    """A pattern that finds `text` whatever the white space between its words."""
    return r"\s+".join(re.escape(w) for w in text.split())


def template_regex(name, **groups):
    """A pattern for the constant `name` with each {placeholder} named in `groups` caught (non-greedy) and the others left as they are."""
    import importlib

    template = getattr(importlib.import_module("intendora.guide_words"), name)
    pattern = re.escape(template).replace(r"\ ", r"\s+").replace("\\\n", r"\s+")
    for key in groups:
        pattern = pattern.replace(re.escape("{" + key + "}"), f"(?P<{key}>.+?)")
    return pattern


def in_order(text, *parts):
    """True when each of `parts` is found in `text` after the one before it (white space does not matter); the failing part is named."""
    flat, at = squash(text), 0
    for part in parts:
        found = flat.find(squash(part), at)
        assert found >= 0, f"missing, or out of order: {squash(part)[:160]!r}\n--- output ---\n{flat}"
        at = found + len(squash(part))
    return True


class GuideTerminal(Terminal):
    """`intendora <args>` on a pseudo-terminal in `cwd`; stdout and stderr share the screen, as they do for a person."""

    def __init__(self, env, *args, cwd=None, argv=None):
        master, slave = os.openpty()

        def become_the_terminal_owner():
            signal.signal(signal.SIGINT, signal.SIG_DFL)  # a backgrounded suite hands down an ignored SIGINT
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        self.proc = subprocess.Popen(
            argv or command(*args),
            env=env,
            stdin=slave,
            stdout=slave,
            stderr=slave,  # what the person sees is both streams on one screen
            cwd=cwd or ROOT,
            preexec_fn=become_the_terminal_owner,
        )
        self.slave = slave  # kept open: on macOS what a process wrote just before it ended is lost once the last slave end closes
        self.master = master
        self.out = ""
        self.sent = []
        self._more = threading.Event()
        self._stopped = False
        self._reader = threading.Thread(target=self._read_forever, daemon=True)
        self._reader.start()

    def _read_forever(self):
        """Read the terminal as it is written, so a process never waits for us to drain it and nothing is lost when it ends."""
        while not self._stopped:
            try:
                ready, _, _ = select.select([self.master], [], [], 0.1)
                if not ready:
                    continue
                chunk = os.read(self.master, 4096)
            except (OSError, ValueError):
                return
            if not chunk:
                return
            self.out += chunk.decode("utf-8", errors="replace")
            self._more.set()

    def _pump(self, timeout):
        self._more.wait(timeout)
        self._more.clear()

    @property
    def text(self):
        return self.out.replace("\r", "")

    def wait_for_words(self, text, timeout=SOON):
        return self.read_until(words_regex(text), timeout)

    def asked(self, text, timeout=SOON):
        assert self.wait_for_words(text, timeout), f"never said: {squash(text)[:160]!r}\n--- output ---\n{self.text}"

    def close(self):
        self._stopped = True
        self._reader.join(timeout=1)
        super().close()
        with contextlib.suppress(OSError):
            os.close(self.slave)

    def drain(self):
        """Wait until the terminal has been quiet for a moment (an ended process has said everything it will say)."""
        while self._more.wait(0.2):
            self._more.clear()

    def finish(self, timeout=SOON):
        assert self.wait_for_exit(timeout), f"it did not end:\n{self.text}"
        self.drain()
        return self.proc.returncode


class Streamed(Share):
    """`intendora <args>` in a child process with no terminal; `.lines` fills as it prints (stderr merged in), like Share but for any command."""

    def __init__(self, env, *args):
        self.proc = subprocess.Popen(
            command(*args),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=ROOT,
            start_new_session=True,
            preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL),
        )
        self.lines = []
        threading.Thread(target=self._read, daemon=True).start()


def run_plain(env, *args, cwd=None, timeout=60, argv=None):
    """A command with no terminal at all (stdin is nothing): the finished process, text output."""
    proc = subprocess.Popen(
        argv or command(*args),
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=cwd or ROOT,
        start_new_session=True,
    )
    try:
        out, err = proc.communicate(timeout=timeout)
    finally:
        end_group(proc)
    return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)


def as_platform(platform, *args):
    """The command line of `intendora <args>` run as if on `platform` (sys.platform is set once everything the CLI needs is imported).

    A Windows or WSL run cannot be had on this machine; what the CLI does there is a function of sys.platform (and /proc/version or
    WSL_DISTRO_NAME), so the check sets that and nothing else. The modules of this slice are imported first when they exist.
    """
    code = (
        "import importlib, sys, subprocess, shutil, asyncio, pathlib, tempfile, json, socket, threading\n"
        "for m in ('intendora.cli', 'intendora.share', 'intendora.appconfig', 'intendora.guide_words'):\n"
        "    try:\n        importlib.import_module(m)\n    except ImportError:\n        pass\n"
        "import urllib.request\n"
        "urllib.request.install_opener(urllib.request.build_opener())  # built now: its Windows branches read the registry and the cert store\n"
        "urllib.request.getproxies = lambda: {}\n"
        "urllib.request.proxy_bypass = lambda host: 0\n"
        f"sys.platform = {platform!r}\n"
        "from intendora.cli import main\n"
        f"sys.exit(main({list(args)!r}))\n"
    )
    return [sys.executable, "-c", code]


def claude_desktop_file(home):
    """Where Claude Desktop's own file is, for the platform the suite runs on (the unit test pins every platform)."""
    if sys.platform == "darwin":
        return pathlib.Path(home) / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    return pathlib.Path(home) / ".config" / "Claude" / "claude_desktop_config.json"


def app_file(home, app):
    return {
        "claude-desktop": claude_desktop_file(home),
        "cursor": pathlib.Path(home) / ".cursor" / "mcp.json",
        "gemini-cli": pathlib.Path(home) / ".gemini" / "settings.json",
    }[app]


def entry_of(app, doc):
    """(address, token) of Intendora's own entry in an app's document; fails with the app's name when the shape is wrong."""
    servers = doc["mcpServers"]
    mine = servers["intendora"]
    if app == "cursor":
        return mine["url"], mine["headers"]["Authorization"].removeprefix("Bearer ")
    if app == "gemini-cli":
        return mine["httpUrl"], mine["headers"]["Authorization"].removeprefix("Bearer ")
    assert os.path.isabs(mine["command"]) and os.path.basename(mine["command"]) == "npx", mine
    address = next(a for a in mine["args"] if a.startswith("http"))
    if "AUTH_HEADER" in mine.get(
        "env", {}
    ):  # follow-up 3: the token is in the app's environment, not in a process listing
        return address, mine["env"]["AUTH_HEADER"].removeprefix("Bearer ")
    header = next(a for a in mine["args"] if a.startswith("Authorization:"))
    return address, re.sub(r"^Authorization:\s*Bearer\s+", "", header)


def json_after(text, marker):
    """The first JSON document printed after `marker` (a terminal's output with other lines around it)."""
    start = text.index(marker) + len(marker)
    brace = text.index("{", start)
    doc, _ = json.JSONDecoder().raw_decode(text[brace:])
    return doc


def first_json(text):
    """The first JSON document in `text` that holds an `mcpServers` or `servers` object (a terminal's output has other lines around it)."""
    decoder = json.JSONDecoder()
    at = text.find("{")
    while at >= 0:
        try:
            doc, _ = decoder.raw_decode(text[at:])
        except ValueError:
            doc = None
        if isinstance(doc, dict) and ("mcpServers" in doc or "servers" in doc):
            return doc
        at = text.find("{", at + 1)
    raise AssertionError(f"no JSON block in:\n{text}")


def files_under(folder):
    return sorted(p for p in pathlib.Path(folder).rglob("*") if p.is_file())


def tree(folder):
    """Every file and folder under `folder`, as relative names: what a check compares before and after."""
    return sorted(str(p.relative_to(folder)) for p in pathlib.Path(folder).rglob("*"))


@contextlib.contextmanager
def guide_world(tmp_path, npx=True, claude=True, ngrok=True, tailscale=True):
    home, data, project = tmp_path / "home", tmp_path / "data", tmp_path / "project"
    for folder in (home, data, project):
        folder.mkdir()
    bin_folder = make_auto_bin(tmp_path, ngrok=ngrok, tailscale=tailscale)
    for name, wanted, source in (("npx", npx, NPX_SRC), ("claude", claude, CLAUDE_SRC)):
        if wanted:
            path = bin_folder / name
            path.write_text(source.format(py=sys.executable))
            path.chmod(0o755)
    start_folder, start_command = make_start(tmp_path)
    started = []

    class World:
        pass

    w = World()
    w.tmp, w.home, w.data, w.project, w.bin = tmp_path, home, data, project, bin_folder
    w.start_folder, w.start_command = start_folder, start_command

    def env(**more):
        e = share_env(data, bin_folder, start_command, HOME=str(home), **more)
        if "WSL_DISTRO_NAME" not in more:
            e.pop("WSL_DISTRO_NAME", None)  # this machine is not WSL, whatever the suite was started from
        return e

    w.env = env
    w.scenario = lambda **kw: set_scenario(bin_folder, tmp_path, **kw)
    w.claude_scenario = lambda get_exit=1, remove_exit=0, add_exit=0, add_stderr="": (
        bin_folder / "claude.scenario.json"
    ).write_text(
        json.dumps({"get_exit": get_exit, "remove_exit": remove_exit, "add_exit": add_exit, "add_stderr": add_stderr})
    )
    w.claude_scenario()

    def service(port=None):
        """A real `intendora start` on `port` (a free one when none is given), in this world's data folder; returns (its port)."""
        run = Running(data, "start", "--no-browser", "--port", str(port or free_port()), HOME=str(home))
        started.append(run)
        return run.wait_for_page()

    def terminal(*args, **more):
        t = GuideTerminal(w.env(**more), *args, cwd=project)
        started.append(t)
        return t

    def terminal_as(platform, *args, **more):
        t = GuideTerminal(w.env(**more), argv=as_platform(platform, *args), cwd=project)
        started.append(t)
        return t

    def share(*args, **more):
        s = Streamed(w.env(**more), *args)
        started.append(s)
        return s

    w.service, w.terminal, w.terminal_as, w.share = service, terminal, terminal_as, share
    w.plain = lambda *args, **more: run_plain(w.env(**more), *args, cwd=project)
    w.calls = lambda name: calls(bin_folder, name)
    w.claude_calls = lambda: [c["argv"] for c in calls(bin_folder, "claude") if c["argv"][:1] == ["mcp"]]
    try:
        yield w
    finally:
        for s in started:
            with contextlib.suppress(BaseException):  # go on to the next one; every group is ended in its own finally
                s.kill() if hasattr(s, "kill") else s.close()
        stop_leftovers(bin_folder, start_folder)


def ngrok_http_calls(w):
    return [c for c in w.calls("ngrok") if c["argv"][:1] == ["http"]]


def funnel_runs(w):
    return [c for c in w.calls("tailscale") if c["argv"][:1] == ["funnel"] and "status" not in c["argv"]]


def wait_for_http_calls(w, count=1, timeout=SOON):
    return wait_until(lambda: len(ngrok_http_calls(w)) >= count, timeout)


__all__ = [n for n in dir() if not n.startswith("_")]
