"""Shared helpers for the checks of slice 4b, the service: Intendora kept running after logout and restart (plan sections 1b, 8, 9, 10).

Built on support_guide_first_run.py (slice 2): the same world (throwaway HOME and INTENDORA_HOME, a PATH that is only the stub folder), the same
pseudo-terminal, the same words-by-name. What this file adds, all inside that world:

HARD RULE of this slice's checks: no test and no stub ever calls the real `systemctl`, `loginctl`, `launchctl` or `uv`, and nothing is written under
the real ~/Library/LaunchAgents or ~/.config/systemd. HOME is a throwaway folder and PATH is only the stub folder, so a child can only reach the
stubs below. Each stub records every call as one JSON line in `<bin>/<name>.calls` ({"argv", and the state of the world at that moment:
"unit_exists", "plist_exists", "foreground_stopped"}); `w.calls(name)` reads them. A `sudo` stub records and refuses, and the world fails a
check that ever called it: nothing here is run with sudo.

`service_world(tmp_path, **scenario)`  a guided() world (Tailscale found, no ngrok: the address is Tailscale Funnel) plus the stubs
    systemctl   --user show-environment   exits scenario `sysd_env` (0, or 1 for "no user service manager")
                --user daemon-reload / enable --now intendora / disable --now intendora / is-active / restart / stop
                `enable --now` exits `enable_exit`; when it works a stand-in for Intendora starts to answer GET /api/health with 200 {"ok": true}
                on the port in `<data>/connection.json` ("port"), unless `health` is "never" (nothing ever answers) or "gated" (it answers once
                the file `<bin>/health.gate` exists: `w.open_health_gate()`); `disable --now` stops it
    loginctl    show-user <user> -p Linger  prints "Linger=<scenario linger>" ("no" or "yes"); enable-linger exits `enable_linger_exit`
    launchctl   bootstrap exits `launchctl_exit` (and, when it works, the same health stand-in answers); bootout stops it
    uv          `cache dir` prints `uv_cache_dir` (a folder that is NOT where this Python lives, so "not run from uv's cache"; `w.run_from_uv_cache()`
                points it at an ancestor of sys.prefix, so "run from uv's cache");
                `tool install ...` exits `uv_install_exit` (stderr `uv_install_stderr`) and, when it works, writes the program ~/.local/bin/intendora
    intendora   a program on PATH (what `shutil.which("intendora")` finds); it does nothing
`w.terminal_on(platform, *args, **env)`  the guide on a pseudo-terminal with sys.platform set to "linux", "darwin" or "win32" once everything
    is imported. THE SEAM THE BUILDER MUST PROVIDE: the code of this slice reads `sys.platform` when it runs, never when it is imported (a
    module-level constant would ignore the setting), and reads the user's name with `getpass.getuser()` (the world sets USER and LOGNAME to
    "svcuser"). `w.plain_on(platform, *args)` is the same without a terminal.
`service_world(..., program=False)`     no `intendora` program on PATH (and uv's cache is elsewhere): nothing for a service to run
`w.svc(**keys)`                          change scenario keys later; `w.unit_path`, `w.plist_path`, `w.user`
`reach_connected(t, place)`              the questions up to and including "Connected" (place 2 or 3, ChatGPT, Tailscale Funnel as the address).
    This is the route of slice 4a seen from outside: the one place a 4a change of wording or order has to be followed in this file.
`mutating(w, name)`                      the recorded calls of a stub that change something (read-only verbs left out)

Environment seam: INTENDORA_SERVICE_HEALTH_WAIT is the number of seconds the guide waits for /api/health after starting the service (default 20,
the plan's number); a check that must see the wait run out sets it to 2 so that the suite does not stand still for 20 s. No other wait is added.
"""

import contextlib
import json
import os
import pathlib
import re
import shlex
import sys

from support_guide import GuideTerminal, run_plain, squash, word
from support_guide_first_run import choose, guided, wait_for_menu
from support_onecmd import free_port
from support_share import stop_leftovers, wait_until

SOON = 25
USER = "svcuser"
CONNECTED = "Connected: ChatGPT (chatgpt.com). Disconnect it any time on the page, under Connected AIs."
DESCRIPTION = "Intendora (set up by `intendora`; remove it with `intendora service --remove`)"
READ_ONLY = {"show-environment", "is-active", "status", "show", "cat", "show-user", "is-enabled", "list-units"}

HEALTH_SERVER = """
import http.server, json, pathlib, sys, threading, time
port, stop, gate = int(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
BORN = time.time()


def over():
    return stop.exists() or time.time() - BORN > 300


while gate and not pathlib.Path(gate).exists():
    if over():
        sys.exit(0)
    threading.Event().wait(0.05)


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        ok = self.path == "/api/health"
        body = json.dumps({"ok": True, "store": "store.db", "rehearsal": False, "seq": 0, "setup_complete": False} if ok else {}).encode()
        self.send_response(200 if ok else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


server = http.server.HTTPServer(("127.0.0.1", port), Handler)
server.timeout = 0.1
while not over():
    server.handle_request()
"""

PRELUDE = """#!__PY__
import json, os, pathlib, subprocess, sys
here = pathlib.Path(__file__).resolve().parent
args = sys.argv[1:]
scn = json.loads((here / "service.scenario.json").read_text())


def record():
    state = {
        "unit_exists": pathlib.Path(scn["unit_path"]).exists(),
        "plist_exists": pathlib.Path(scn["plist_path"]).exists(),
        "foreground_stopped": (pathlib.Path(scn["start_folder"]) / "start.stopped").exists(),
    }
    with open(here / "__NAME__.calls", "a") as f:
        f.write(json.dumps({"argv": args, **state}) + "\\n")


def serve_health():
    if scn["health"] == "never":
        return
    try:
        port = int(json.loads((pathlib.Path(scn["data"]) / "connection.json").read_text())["port"])
    except (OSError, ValueError, KeyError) as e:
        (here / "health.errors").write_text("no port to answer on: " + repr(e))
        return
    gate = str(here / "health.gate") if scn["health"] == "gated" else ""
    subprocess.Popen(
        [sys.executable, scn["health_server"], str(port), str(here / "health.stop"), gate],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )


def stop_health():
    (here / "health.stop").write_text("stop")
"""

SYSTEMCTL = """
record()
sub = args[1:] if args[:1] == ["--user"] else args
if sub[:1] == ["show-environment"]:
    sys.exit(scn["sysd_env"])
if sub[:1] == ["enable"]:
    if scn["enable_exit"]:
        print("Failed to enable unit: Access denied", file=sys.stderr)
        sys.exit(scn["enable_exit"])
    (here / "unit.active").write_text("active")
    serve_health()
if sub[:1] == ["disable"]:
    stop_health()
    (here / "unit.active").unlink(missing_ok=True)
if sub[:1] == ["is-active"]:
    state = scn["is_active"] or ("active" if (here / "unit.active").exists() else "inactive")
    print(state)
    sys.exit(0 if state == "active" else 3)
sys.exit(0)
"""

LOGINCTL = """
record()
if args[:1] == ["show-user"]:
    print(scn["linger"] if "--value" in args else "Linger=" + scn["linger"])
    sys.exit(0)
if args[:1] == ["enable-linger"] and scn["enable_linger_exit"]:
    print("Could not enable linger: Access denied", file=sys.stderr)
sys.exit(scn["enable_linger_exit"] if args[:1] == ["enable-linger"] else 0)
"""

LAUNCHCTL = """
record()
if args[:1] == ["bootstrap"]:
    if scn["launchctl_exit"]:
        print("Bootstrap failed: 5: Input/output error", file=sys.stderr)
        sys.exit(scn["launchctl_exit"])
    serve_health()
if args[:1] == ["bootout"]:
    stop_health()
sys.exit(0)
"""

UV = """
if args[:1] == ["--version"]:
    print("uv 0.9.0")
    sys.exit(0)
record()
if args[:2] == ["cache", "dir"]:
    print(scn["uv_cache_dir"])
    sys.exit(0)
if args[:2] == ["tool", "install"]:
    if scn["uv_install_exit"]:
        print(scn["uv_install_stderr"], file=sys.stderr)
        sys.exit(scn["uv_install_exit"])
    target = pathlib.Path(scn["home"]) / ".local" / "bin" / "intendora"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("#!" + sys.executable + "\\nimport sys\\nsys.exit(0)\\n")
    target.chmod(0o755)
sys.exit(0)
"""

SUDO = """
record()
sys.exit(1)
"""

PROGRAM = "#!__PY__\nimport sys\nsys.exit(0)\n"


def _stub(folder, name, body):
    path = folder / name
    path.write_text((PRELUDE + body).replace("__PY__", sys.executable).replace("__NAME__", name))
    path.chmod(0o755)


def as_platform_all(platform, *args):
    """The command line of `intendora <args>` run as if on `platform`; sys.platform is set once everything the CLI needs is imported.

    Like support_guide.as_platform, with this slice's modules imported first and `main()` reading sys.argv (so an empty command line is the
    guide, exactly as `intendora` typed in a terminal).
    """
    code = (
        "import importlib, sys, subprocess, shutil, asyncio, pathlib, tempfile, json, socket, threading, getpass, plistlib\n"
        "for m in ('intendora.cli', 'intendora.share', 'intendora.appconfig', 'intendora.guide_words', 'intendora.guide', 'intendora.service'):\n"
        "    try:\n        importlib.import_module(m)\n    except ImportError:\n        pass\n"
        "import urllib.request\n"
        "urllib.request.install_opener(urllib.request.build_opener())\n"
        "urllib.request.getproxies = lambda: {}\n"
        "urllib.request.proxy_bypass = lambda host: 0\n"
        "import os\n"
        "_which, _real = shutil.which, sys.platform\n"
        "def _posix_which(cmd, mode=os.F_OK | os.X_OK, path=None):\n"
        "    # the stubs have no .exe: look for them as a POSIX shell does, whatever platform the run pretends to be\n"
        "    sys.platform = _real\n"
        "    try:\n        return _which(cmd, mode, path)\n    finally:\n        sys.platform = "
        + repr(platform)
        + "\n"
        "shutil.which = _posix_which\n"
        f"sys.platform = {platform!r}\n"
        f"sys.argv = ['intendora', *{list(args)!r}]\n"
        "from intendora.cli import main\n"
        "sys.exit(main())\n"
    )
    return [sys.executable, "-c", code]


@contextlib.contextmanager
def service_world(tmp_path, systemctl=True, program=True, **scenario):
    """A guided world on which the service stubs stand; `scenario` overrides the defaults of `defaults` below."""
    with guided(tmp_path, ngrok=False) as w:
        helper = tmp_path / "svc-helper"
        helper.mkdir()
        (helper / "health_server.py").write_text(HEALTH_SERVER)
        elsewhere = tmp_path / "uv-cache-elsewhere"
        elsewhere.mkdir()
        w.user = USER
        w.unit_path = w.home / ".config" / "systemd" / "user" / "intendora.service"
        w.plist_path = w.home / "Library" / "LaunchAgents" / "org.intendora.plist"
        keys = {
            "unit_path": str(w.unit_path),
            "plist_path": str(w.plist_path),
            "start_folder": str(w.start_folder),
            "data": str(w.data),
            "home": str(w.home),
            "health_server": str(helper / "health_server.py"),
            "sysd_env": 0,
            "enable_exit": 0,
            "health": "ok",
            "is_active": None,
            "linger": "no",
            "enable_linger_exit": 0,
            "launchctl_exit": 0,
            "uv_cache_dir": str(elsewhere),
            "uv_install_exit": 0,
            "uv_install_stderr": "",
        }
        keys.update(scenario)
        scenario_file = w.bin / "service.scenario.json"
        scenario_file.write_text(json.dumps(keys))

        def svc(**more):
            keys.update(more)
            scenario_file.write_text(json.dumps(keys))

        w.svc = svc
        w.run_from_uv_cache = lambda: svc(uv_cache_dir=str(pathlib.Path(sys.prefix).resolve().parent))
        w.program = w.bin / "intendora"
        if program:  # False: no `intendora` on PATH at all
            w.program.write_text(PROGRAM.replace("__PY__", sys.executable))
            w.program.chmod(0o755)
        for name, body in (("loginctl", LOGINCTL), ("launchctl", LAUNCHCTL), ("uv", UV), ("sudo", SUDO)):
            _stub(w.bin, name, body)
        if systemctl:
            _stub(w.bin, "systemctl", SYSTEMCTL)

        # every world serves on its own port: the fake start's Page line names 8771, and under -n 4 another worker's health stand-in would answer
        port = free_port()
        own = tmp_path / "startstub-own"
        own.mkdir()
        script = own / "fake_start.py"
        script.write_text((w.start_folder / "fake_start.py").read_text().replace("127.0.0.1:8771", f"127.0.0.1:{port}"))
        script.chmod(0o755)
        w.start_folder = own
        keys["start_folder"] = str(own)
        scenario_file.write_text(json.dumps(keys))
        w.page_port = port
        start_command = shlex.join([sys.executable, str(script)])
        original = w.env

        def env(**more):
            e = original(**more)
            e["INTENDORA_SHARE_START_COMMAND"] = start_command
            e.update(USER=USER, LOGNAME=USER)
            for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "SUDO_USER"):
                e.pop(name, None)
            return e

        w.env = env
        terminals = []

        def terminal_on(platform, *args, **more):
            t = GuideTerminal(w.env(**more), argv=as_platform_all(platform, *args), cwd=w.project)
            terminals.append(t)
            return t

        w.terminal_on = terminal_on
        w.plain_on = lambda platform, *args, **more: run_plain(
            w.env(**more), argv=as_platform_all(platform, *args), cwd=w.project
        )
        w.open_health_gate = lambda: (w.bin / "health.gate").write_text("open")
        try:
            yield w
            assert w.calls("sudo") == [], "something was run with sudo"
        finally:
            (w.bin / "health.stop").write_text("stop")
            for t in terminals:
                with contextlib.suppress(BaseException):
                    t.close()
            stop_leftovers(own)


def reach_connected(t, place="PLACE_SERVER"):
    """Answer the questions of place 2 (or 3) for ChatGPT through Tailscale Funnel, and wait for "Connected"."""
    t.asked(word("G_INTRO"))
    choose(t, "Q_PLACE", place)
    choose(t, "Q_APP", "APP_CHATGPT")
    items, _default = wait_for_menu(t, "Q_ADDRESS")
    wanted = squash(word("ADDR_FUNNEL"))
    number = next(n for n, label in items if squash(label).startswith(wanted))
    t.send(str(number))
    t.asked(CONNECTED)


def mutating(w, name):
    """The recorded calls of stub `name` that change something (the read-only verbs are left out)."""
    found = []
    for call in w.calls(name):
        verbs = [a for a in call["argv"] if not a.startswith("-")]
        if verbs and verbs[0] in READ_ONLY:
            continue
        found.append(call)
    return found


def argvs(calls):
    return [c["argv"] for c in calls]


def chunks(name):
    """The fixed pieces of constant `name` between its {placeholders}, white space squashed, empty ones dropped."""
    import importlib

    template = getattr(importlib.import_module("intendora.guide_words"), name)
    return [squash(piece) for piece in re.split(r"\{[^}]*\}", template) if squash(piece)]


def says(text, name, **fill):
    """True when the constant `name` is on the screen: filled when `fill` is given, else its fixed pieces in order."""
    flat = squash(text)
    if fill:
        return squash(word(name, **fill)) in flat
    at = 0
    for piece in chunks(name):
        found = flat.find(piece, at)
        if found < 0:
            return False
        at = found + len(piece)
    return True


def assert_says(text, name, **fill):
    assert says(text, name, **fill), f"not said: {name}\n--- output ---\n{squash(text)}"


def assert_not_said(text, name, **fill):
    assert not says(text, name, **fill), f"said, and must not be: {name}\n--- output ---\n{squash(text)}"


def unit_lines(text):
    """{section: [(key, value), ...]} of a systemd unit text."""
    sections, current = {}, None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = sections.setdefault(line[1:-1], [])
        elif "=" in line and current is not None:
            key, value = line.split("=", 1)
            current.append((key.strip(), value.strip()))
    return sections


def unit_value(text, section, key):
    values = [v for k, v in unit_lines(text).get(section, []) if k == key]
    assert len(values) == 1, f"[{section}] {key}= appears {len(values)} times in:\n{text}"
    return values[0]


def foreign_unit(program):
    """A unit that Intendora did not write: another Description."""
    return f"[Unit]\nDescription=My own other service\n\n[Service]\nExecStart={program} run\n\n[Install]\nWantedBy=default.target\n"


def our_unit(program, data=None):
    """A unit as the plan prints it, written by hand here so that `remove` is checked apart from the builder's own text function."""
    env = f"Environment=INTENDORA_HOME={data}\n" if data else ""
    return (
        f"[Unit]\nDescription={DESCRIPTION}\nStartLimitIntervalSec=60\n\n[Service]\nType=simple\n"
        f"ExecStart={program} start --remembered\n{env}UMask=0077\nRestart=on-failure\nRestartSec=5\n"
        "MemoryHigh=768M\nMemoryMax=1G\nNoNewPrivileges=yes\n\n[Install]\nWantedBy=default.target\n"
    )


def tree_bytes(folder):
    return {str(p): p.read_bytes() for p in sorted(pathlib.Path(folder).rglob("*")) if p.is_file()}


def stopped_foreground(w):
    return (w.start_folder / "start.stopped").exists()


def called(w, name, first, *rest):
    """The recorded calls of `name` whose argv holds `first` (and `rest`) in order, ignoring a leading --user."""
    found = []
    for call in w.calls(name):
        argv = [a for a in call["argv"] if a != "--user"]
        if argv[: 1 + len(rest)] == [first, *rest]:
            found.append(call)
    return found


def wait_for_call(w, name, first, *rest, timeout=SOON):
    assert wait_until(lambda: called(w, name, first, *rest), timeout), (
        f"{name} {first} was never called: {w.calls(name)}"
    )
    return called(w, name, first, *rest)


def uid():
    return os.getuid()


__all__ = [n for n in dir() if not n.startswith("_")]
