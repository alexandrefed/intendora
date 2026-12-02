"""`intendora connect <web AI>` (and its old name `intendora share`): start Intendora in its own sign-in mode and a tunnel to it, and watch both.

With no flag, connect picks the tunnel itself: the ngrok setup Intendora remembers, else the person's Tailscale Funnel,
else the ngrok account already on this computer, else the first run of ngrok. `--ngrok` and `--tailscale` force one.
Both tunnels are driven as child processes. The ngrok token reaches ngrok through its environment only: never a
command line, never Intendora's environment, never the terminal.
"""

import argparse
import datetime
import functools
import getpass
import json
import os
import pathlib
import re
import select
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types
import urllib.error
import urllib.request

from intendora import appconfig
from intendora import guide_words as words
from intendora import home as home_mod

EXIT_SETUP = 2
EXIT_STOPPED = 1
EXIT_KEY_DEAD = (
    -107
)  # not an exit code: `_watch` says ngrok refused the key (ERR_NGROK_107); the caller asks for a new one
PRIVATE_NGROK_CONFIG = 'version: "3"\n'  # all the settings ngrok reads when Intendora supplies the key
NGROK_FLOOR = (3, 16, 0)  # `--url` does not exist below this ngrok
TAILSCALE_APP_BINARY = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"  # the Mac app's own command
TAILSCALE_APP_VARIABLE = "INTENDORA_TAILSCALE_APP_BINARY"  # names another command, read at each call (checks use it)
DETECT_TIMEOUT = 5  # seconds a detection command may take
CHECK_BASE_VARIABLE = (
    "INTENDORA_ADDRESS_CHECK_BASE"  # test-only: asks this base in place of https://<host> (read at each call)
)
SLOW_VARIABLE = "INTENDORA_PROXY_SLOW_AFTER"  # test-only: seconds before PROXY_SLOW (default SLOW_AFTER)
SLOW_AFTER = 60
WAIT_STEP = 2  # seconds between two asks of the own domain
CHECK_PATH = "/.well-known/oauth-protected-resource/mcp"
SETUP_FILE = "share.json"
START_COMMAND_VARIABLE = "INTENDORA_SHARE_START_COMMAND"
TOKEN_VARIABLE = "INTENDORA_NGROK_AUTHTOKEN"
DOMAIN_VARIABLE = "INTENDORA_NGROK_DOMAIN"
HOST_NAME = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$", re.IGNORECASE)
# Lines of Intendora's own start that share replaces with its own words.
SAID_BY_SHARE = (
    "Point your tunnel at",
    "Public address for cloud AIs",
    "Name the connector",
    "When your AI app opens",
    "Press Control-C",
    "To connect an AI",
    "The connector for AIs",
    "On your phone",
)
PHONE_LINE = (
    "On your phone, open {url}/ and sign in with the code this terminal shows; then add it to your home screen."
)
SAY_NGROK_SAVED = "Using ngrok (the setup Intendora saved)"
SAY_TAILSCALE = "Using your Tailscale (Funnel): the address stays the same every time"
SAY_NGROK_OWN = "Using your ngrok account; Intendora gets its own address on it"
SAY_EASIEST = (
    "No Tailscale or ngrok is set up yet. ngrok is the easiest stable option: "
    "a free account gives you one address that never changes."
)
SAY_ALREADY_TAILSCALE = "Already use Tailscale? Start it and run it again."
SAY_FUNNEL_OFF = (
    "Tailscale Funnel is not switched on for your tailnet yet. Open this link once, switch it on, then run it again:"
)
SAY_TAILNET = "Using your Tailscale privately: only your own devices can open the address"
SAY_PORT_BUSY = (
    "Tailscale already serves something on port 443 of this computer, so Funnel is not used: it would replace it."
)
SAY_TAILSCALE_NOT_READY = "Tailscale is not running or not signed in. Start it and sign in, then run it again."
SAY_NGROK_BUSY = (
    "Your ngrok account is already in use by another program (the free plan allows one at a time). "
    "Stop it, or use Tailscale: intendora connect --tailscale"
)
SAY_DOMAIN_BUSY = "That ngrok address is already in use by another tunnel. Stop it, or use Tailscale."
# ngrok's own error codes that mean "another tunnel", not "your setup is wrong".
NGROK_BUSY = {"ERR_NGROK_108": SAY_NGROK_BUSY, "ERR_NGROK_334": SAY_DOMAIN_BUSY}
NGROK_INSTALL = (
    "  macOS or Linux (Homebrew): brew install ngrok\n"
    "  Windows: winget install ngrok.ngrok\n"
    "  Anywhere else: ngrok.com/download"
)
NGROK_HELP = f"ngrok is not installed. Install it, then run it again:\n{NGROK_INSTALL}"
NEEDS_SETUP = "share_needs_setup: no ngrok {what} is saved. Set {token} and {domain}, or run `intendora connect` in a terminal to be asked."
BAD_DOMAIN = (
    "ngrok_domain: the domain is a bare host name such as quiet-otter-17.ngrok-free.dev "
    "(no https://, no slash, no spaces)."
)
AUTHTOKEN_LINE = re.compile(r"^(\s*authtoken\s*:\s*)(\S+)", re.MULTILINE)
CHANGES = []  # (text) of each file this run wrote, said at the end
PAGE_PORT = re.compile(r"Page: http://127\.0\.0\.1:(\d+)/")


class WebHooks:
    """What the guide asks of a web run: whether to print the app's steps and closing line, and two callbacks.

    `on_address(port)` is called when the address has been printed (the port is the one the start child serves), `on_connected()` when
    the start child says "Connected". With hooks given, the "What Intendora changed" block is printed at "Connected", before the closing line.
    `remote` (an app on the person's own computer) has `steps(url)` and `after(url)`, the lines to say in place of a web AI's; `remembered`
    says the run was started from `connection.json` (a busy ngrok may then be one of our own earlier runs).
    """

    def __init__(self, steps=True, after=True, on_address=None, on_connected=None, remote=None, remembered=False):
        self.steps, self.after = steps, after
        self.on_address, self.on_connected = on_address, on_connected
        self.remote, self.remembered = remote, remembered
        self.changes_said = False


ACTIVE = types.SimpleNamespace(hooks=None)  # the WebHooks of the run in progress, or None (`connect <web app>` as such)


def _say(text, err=False):
    print(text, file=sys.stderr if err else sys.stdout, flush=True)


def _note_change(text):
    if text not in CHANGES:
        CHANGES.append(text)


note_change = _note_change  # the name the guide uses for the lines it adds to the block


def _setup_path():
    return home_mod.data_home() / SETUP_FILE


def _read_saved():
    try:
        data = json.loads(_setup_path().read_text("utf-8"))
    except (OSError, ValueError):
        return None
    token, domain = data.get("ngrok_authtoken"), data.get("ngrok_domain")
    return (token, domain) if isinstance(token, str) and isinstance(domain, str) and token and domain else None


def _read_saved_domain():
    """The domain alone, kept for an ngrok account that was already on this computer."""
    try:
        domain = json.loads(_setup_path().read_text("utf-8")).get("ngrok_domain")
    except (OSError, ValueError, AttributeError):
        return None
    return domain if isinstance(domain, str) and HOST_NAME.match(domain) else None


def _save_domain(domain):
    path = _setup_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"ngrok_domain": domain}), "utf-8")
    os.chmod(path, 0o600)
    _note_change(words.CHANGED_SHARE.format(path=path))


def _save(token, domain):
    path = _setup_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"ngrok_authtoken": token, "ngrok_domain": domain}, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    _note_change(words.CHANGED_SHARE.format(path=path))


def _read_hidden(prompt):
    """Read one line without echo. Unlike getpass it does not throw away what was typed ahead on the terminal."""
    try:
        import termios

        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
    except (ImportError, OSError, ValueError):
        return getpass.getpass(prompt)
    new = list(old)
    new[3] &= ~termios.ECHO
    try:
        termios.tcsetattr(fd, termios.TCSADRAIN, new)
        print(prompt, end="", flush=True)  # noqa: T201
        try:
            line = appconfig.read_line()
        except EOFError:
            line = ""
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        print(flush=True)  # noqa: T201
    return line


def _ask(easiest=False):
    """The first run on a terminal: where to get the two values, then ask for them (the token is not echoed)."""
    if easiest:
        _say(SAY_EASIEST)
        _say(SAY_ALREADY_TAILSCALE)
    for line in (words.N1, words.N2, words.N3, words.N4):
        _say(line)
    token = _read_hidden("ngrok authtoken (not shown): ").strip()
    domain = appconfig.read_line("ngrok domain: ").strip()
    return token, domain


def _setup(args, easiest=False):
    """(token, domain, to_save, place) or an exit code when the setup cannot be had.

    `place` says where a key that ngrok refuses is replaced: "saved" (Intendora's own share.json) or None (it came from the environment).
    """
    token, domain = os.environ.get(TOKEN_VARIABLE), os.environ.get(DOMAIN_VARIABLE)
    to_save, place = args.save, "saved" if args.save else None
    if not (token and domain):
        saved = _read_saved()
        if saved:
            token, domain = saved
            to_save, place = False, "saved"
        elif sys.stdin.isatty():
            token, domain = _ask(easiest)
            to_save, place = True, "saved"
        else:
            _say(NEEDS_SETUP.format(what="setup", token=TOKEN_VARIABLE, domain=DOMAIN_VARIABLE), err=True)
            return EXIT_SETUP
    if not token:
        _say("ngrok_authtoken: the authtoken cannot be empty.", err=True)
        return EXIT_SETUP
    if not HOST_NAME.match(domain):
        _say(BAD_DOMAIN, err=True)
        return EXIT_SETUP
    return token, domain, to_save, place


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_words():
    named = os.environ.get(START_COMMAND_VARIABLE)
    return shlex.split(named) if named else [sys.executable, "-m", "intendora.cli", "start"]


class _Child:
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


def _clean_env(*drop):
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
                _say(plain, err=True)
                if code == "ERR_NGROK_108" and ACTIVE.hooks is not None and ACTIVE.hooks.remembered:
                    _say(words.BUSY_MAYBE_OURS, err=True)
                return EXIT_SETUP
    _say(f"{tunnel_name} stopped on its own, so Intendora is stopping too.", err=True)
    for line in tunnel.tail[-5:]:
        shown = _plain(line)
        _say(f"  {_redact(shown, secret)}", err=True)
    if tunnel_name == "ngrok":
        _say("If the token or the domain is wrong, run `intendora connect --reset` and start again.", err=True)
    return EXIT_STOPPED


def _stop_on_signals():
    """A terminate and, where there is one, a hangup (a dropped ssh) end the run like Control-C, so both children are stopped."""
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    if hasattr(signal, "SIGHUP"):
        signal.signal(signal.SIGHUP, signal.default_int_handler)


def _watch(children, tunnel_name, secret=None):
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
                _say(f"Intendora stopped on its own (exit {start.poll()}){also}.", err=True)
                return EXIT_STOPPED
            time.sleep(0.1)
    except KeyboardInterrupt:
        return 0
    finally:
        for child in children:
            child.stop()


class _Run:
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
            _say(f"Add a connector named Intendora in your AI app with this address: {self.url}/mcp")
        # The address is the line to copy: let a terminal show it on its own before the next line.
        time.sleep(0.15)
        if remote is not None:
            for line in remote.steps(self.url) if hooks.steps else ():
                _say(line)
        else:
            if hooks is None or hooks.steps:
                _say((words.STEPS_NGROK if self.ngrok else words.STEPS)[self.app].format(url=self.url))
            _say(PHONE_LINE.format(url=self.url))
        _say("Press Control-C to stop (the Control key, also on a Mac).")

    def on_start_line(self, line):
        if any(line.startswith(known) for known in SAID_BY_SHARE):
            return
        _say(line)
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
            _say(words.AFTER[self.app])
            return
        if hooks.on_connected:
            hooks.on_connected()
        _say_changes()
        hooks.changes_said = True
        if hooks.after:
            lines = hooks.remote.after(self.url) if hooks.remote else [words.AFTER[self.app]]
            for line in lines:
                _say(line)


def _tailscale_up(tunnel):
    """True when a Funnel started a moment ago is still running; its refusal is printed."""
    deadline = time.time() + 1.5
    while time.time() < deadline and tunnel.poll() is None:
        time.sleep(0.05)
    if tunnel.poll() is None:
        return True
    tunnel.settle()
    for line in tunnel.tail:
        _say(line, err=True)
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


def _run_both(
    host, tunnel_argv, tunnel_env, tunnel_name, public_port, app, secret=None, tunnel_first=False, on_started=None
):
    run = _Run(host, app)
    run.ngrok = tunnel_name == "ngrok"
    run.tunnel = _Child(tunnel_argv, tunnel_env, run.on_tunnel_line)
    if tunnel_first and not _tailscale_up(run.tunnel):
        return EXIT_SETUP
    if tunnel_name == "ngrok":
        ended = _await_ngrok(run, secret, on_started)
        if ended is not None:
            return ended
    return _watch((_start_child(run, public_port), run.tunnel), tunnel_name, secret)


def _start_child(run, public_port):
    """Intendora's own start, told the public address and the port the tunnel (or the person's reverse proxy) sends to."""
    argv = [*_start_words(), "--public-url", run.url, "--public-port", str(public_port), "--no-browser"]
    return _Child(argv, _clean_env("NGROK_AUTHTOKEN", TOKEN_VARIABLE, DOMAIN_VARIABLE), run.on_start_line)


def address_answers(address):
    """True when `address` (an https base; or the test seam's base) answers 200 on the connector's well-known path, in DETECT_TIMEOUT seconds."""
    base = os.environ.get(CHECK_BASE_VARIABLE) or address
    try:
        with urllib.request.urlopen(base + CHECK_PATH, timeout=DETECT_TIMEOUT) as answer:
            return answer.status == 200
    except (OSError, ValueError, urllib.error.URLError):
        return False


def _return_pressed(stop, seconds):
    """True when a line is typed within `seconds` (read without blocking, so the wait can end by itself); False after a stop or the time."""
    end = time.monotonic() + seconds
    can_read = os.name == "posix" and sys.stdin.isatty()
    while time.monotonic() < end and not stop.is_set():
        if can_read and select.select([sys.stdin.fileno()], [], [], 0.2)[0]:
            os.read(sys.stdin.fileno(), 4096)
            return True
        if not can_read:
            stop.wait(0.2)
    return False


def _wait_for_domain(run, domain, stop):
    """Ask the own domain every WAIT_STEP seconds until it answers or Return is pressed; explain once after the slow threshold; then release the run."""
    slow_after = float(os.environ.get(SLOW_VARIABLE) or SLOW_AFTER)
    began, explained = time.monotonic(), False
    while not stop.is_set():
        if address_answers(f"https://{domain}"):
            _say(words.PROXY_OK)
            break
        if not explained and time.monotonic() - began >= slow_after:
            explained = True
            _say(words.PROXY_SLOW)
        if _return_pressed(stop, WAIT_STEP):
            _say(words.PROXY_SKIPPED)
            break
    if not stop.is_set():
        run.release()


def run_own_domain(domain, public_port, app, hooks, wait):
    """Intendora with no tunnel: the person's own reverse proxy sends `https://<domain>` to `public_port`.

    With `wait` the domain is asked until it answers (or Return skips the check) before the app's steps are said; a remembered start does not wait.
    """
    CHANGES.clear()
    ACTIVE.hooks = hooks
    stop = threading.Event()
    try:
        run = _Run(domain, app, held=wait)
        start = _start_child(run, public_port)
        if wait:
            threading.Thread(target=_wait_for_domain, args=(run, domain, stop), daemon=True).start()
        code = _watch((start,), "")
        if not hooks.changes_said:
            _say_changes()
        return code
    finally:
        stop.set()
        ACTIVE.hooks = None


def _funnel_state(exe, env=None, kind="funnel"):
    """'free', 'busy' (443 already served), 'off' (Funnel not switched on, with its link), 'denied' (this user may not) or 'unknown'.

    `kind` is "funnel" or "serve": the two read the same way.
    """
    try:
        out = subprocess.run([exe, kind, "status"], capture_output=True, text=True, timeout=DETECT_TIMEOUT, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown", None
    text = out.stdout + out.stderr
    if out.returncode != 0 and re.search(r"access denied|--operator", text, re.IGNORECASE):
        return "denied", None
    if out.returncode != 0:
        if re.search(r"not enabled|to enable", text, re.IGNORECASE):
            link = re.search(r"https://\S+", text)
            return "off", link.group(0) if link else "https://login.tailscale.com/admin/machines"
        return "unknown", None
    for found in re.finditer(r"https://[^\s/:]+(?::(\d+))?", text):
        if (found.group(1) or "443") == "443":
            return "busy", None
    return "free", None


def _tailscale_program():
    """(the program, the environment to run it in): `tailscale` on the PATH, else on a Mac the app's own command (it runs as a command line when asked)."""
    exe = shutil.which("tailscale")
    if exe:
        return exe, None
    app = os.environ.get(TAILSCALE_APP_VARIABLE) or TAILSCALE_APP_BINARY
    if sys.platform == "darwin" and os.path.exists(app):
        return app, {**os.environ, "TAILSCALE_BE_CLI": "1"}
    return None, None


def _funnel_allowed(me):
    """True or False when the status names this computer's capabilities, None when it does not say."""
    caps = me.get("CapMap") if isinstance(me, dict) else None
    if not isinstance(caps, dict):
        return None
    return any(key == "funnel" or key.endswith("/cap/funnel") for key in caps)


def _operator(exe, env):
    """On Linux, False when this user may not change Tailscale's serve settings (needs `sudo tailscale set --operator=<user>` once), else True.

    `status --json` carries no operator field (read on a real Linux server, 1 Dec), so this asks `serve status` and takes its refusal.
    """
    return _funnel_state(exe, env, "serve")[0] != "denied"


def read_tailscale(check_operator=True):
    """The one `tailscale status --json` of a run, as a dict: exe, env, name, ready, funnel_allowed, https_on, operator (None when unknown or not asked)."""
    exe, env = _tailscale_program()
    info = {
        "exe": exe,
        "env": env,
        "name": None,
        "ready": False,
        "funnel_allowed": None,
        "https_on": None,
        "operator": None,
    }
    if not exe:
        return info
    try:
        out = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=DETECT_TIMEOUT, env=env)
        data = json.loads(out.stdout)
        info["name"] = data["Self"]["DNSName"].rstrip(".")
        info["ready"] = data.get("BackendState") == "Running"
        info["funnel_allowed"] = _funnel_allowed(data["Self"])
        if "CertDomains" in data:
            info["https_on"] = bool(data["CertDomains"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired):
        info["name"], info["ready"] = None, False
    if info["ready"] and check_operator and sys.platform.startswith("linux"):
        info["operator"] = _operator(exe, env)
    return info


def _operator_line():
    try:
        user = getpass.getuser()
    except (KeyError, OSError):
        user = "<user>"
    return words.TS_NEEDS_OPERATOR.format(user=user)


def _tailscale_missing(info, forced, kind="funnel", quiet=False, closing=True):
    """True (and the plain lines said) when Tailscale cannot carry the address: Funnel not allowed (funnel only), HTTPS off, no operator.

    `closing` adds what happens next (a forced run: run it again; an automatic one: ngrok is used this time); the guide, which decides that itself, leaves it out.
    """
    say = (lambda *_a, **_k: None) if quiet else _say
    if kind == "funnel" and info["funnel_allowed"] is False:
        say(words.TS_FUNNEL_NOT_ALLOWED, err=forced)
        say(f"  {words.TS_FUNNEL_LINK}", err=forced)
    elif info["https_on"] is False:
        say(words.TS_HTTPS_OFF, err=forced)
    elif info["operator"] is False:
        say(_operator_line(), err=forced)
        return True
    else:
        return False
    if closing:
        say(words.TS_RUN_AGAIN if forced else words.TS_NGROK_THIS_TIME, err=forced)
    return True


def tailscale_blocker(info, forced, kind="funnel", quiet=False, closing=True):
    """What stands between this computer's Tailscale and the address, the plain line for it said: 'free', 'unknown' (443 not readable),
    'missing' (not allowed, HTTPS off, no operator), 'denied', 'off' (Funnel not switched on) or 'busy' (443 taken)."""
    say = (lambda *_a, **_k: None) if quiet else _say
    if _tailscale_missing(info, forced, kind, quiet, closing):
        return "missing"
    state, link = _funnel_state(info["exe"], info["env"], kind)
    if state == "denied":
        say(_operator_line(), err=forced)
    elif state == "off":
        say(f"{SAY_FUNNEL_OFF}\n  {link}", err=True)
    elif state == "busy":
        say(SAY_PORT_BUSY if kind == "funnel" else words.TS_SERVE_BUSY, err=forced)
    return state


def _tailscale(forced, app, kind="funnel"):
    """An exit code when Tailscale decided the run, or None to go on to ngrok (only when not forced). `kind` "serve" is the private tailnet route."""
    info = read_tailscale()
    exe = info["exe"]
    if not exe:
        if forced:
            _say(
                "tailscale is not installed: install Tailscale (tailscale.com/download), sign in, then run again.",
                err=True,
            )
            return EXIT_SETUP
        return None
    if not info["ready"]:
        if forced:
            _say(SAY_TAILSCALE_NOT_READY, err=True)
            return EXIT_SETUP
        return None
    state = tailscale_blocker(info, forced, kind)
    if state == "off":
        return EXIT_SETUP
    if state in ("missing", "denied", "busy") or (state == "unknown" and not forced):
        return EXIT_SETUP if forced else None
    _say(SAY_TAILSCALE if kind == "funnel" else SAY_TAILNET)
    port = _free_port()
    tunnel_env = {**_clean_env(), "TAILSCALE_BE_CLI": "1"} if info["env"] else _clean_env()
    name = "Tailscale Funnel" if kind == "funnel" else "Tailscale serve"
    return _run_both(info["name"], [exe, kind, str(port)], tunnel_env, name, port, app, tunnel_first=True)


def funnel_ready(info, quiet=False):
    """True when Funnel can carry the address now; otherwise the one plain line for what is missing is said (none for a Tailscale not there)."""
    return bool(info["ready"]) and tailscale_blocker(info, False, "funnel", quiet, closing=False) == "free"


def _ngrok_config(exe):
    """The path of ngrok's own settings when they are valid and hold an authtoken (the token itself is never read out), else None."""
    try:
        out = subprocess.run([exe, "config", "check"], capture_output=True, text=True, timeout=DETECT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = re.search(r"at (.+?)\s*$", out.stdout.strip(), re.MULTILINE)
    if out.returncode != 0 or not found:
        return None
    path = pathlib.Path(found.group(1))
    try:
        text = path.read_text("utf-8")
    except OSError:
        return None
    return path if re.search(r"^\s*authtoken\s*:\s*\S+", text, re.MULTILINE) else None


def _remembered():
    """Intendora's own ngrok setup: both values in the environment or in share.json."""
    return bool(os.environ.get(TOKEN_VARIABLE) and os.environ.get(DOMAIN_VARIABLE)) or _read_saved() is not None


def _ngrok_too_old(exe):
    """The version text of an ngrok older than the floor, else None (a version that cannot be read is let through)."""
    try:
        out = subprocess.run([exe, "version"], capture_output=True, text=True, timeout=DETECT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", out.stdout + out.stderr)
    if not found or tuple(int(n) for n in found.groups()) >= NGROK_FLOOR:
        return None
    return found.group(0)


def _ngrok_config_writer(path, token):
    """The step to run once ngrok has accepted `token`: ask once (K6) whether to put it on ngrok's own `authtoken:` line, and write it after a yes."""
    real = appconfig.resolve(path)

    def offer():
        now = datetime.datetime.now(datetime.UTC)
        backup = appconfig.backup_path(real, now)
        if not appconfig.ask_yes(words.K6.format(path=real, backup=backup)):
            _say(words.K7)
            return
        try:
            changed, count = AUTHTOKEN_LINE.subn(lambda m: m.group(1) + token, real.read_text("utf-8"), count=1)
            if not count:
                _say(words.K7)
                return
            made = appconfig.make_backup(real, now)
            appconfig.write_atomic(real, changed.encode("utf-8"), stat.S_IMODE(real.stat().st_mode) or 0o600)
        except OSError:
            _say(words.K7)
            return
        _note_change(words.CHANGED_NGROK.format(path=real, backup=made))

    return offer


def _new_key_keeper(token, domain, place):
    """What keeps the new key where the dead one was, to run once ngrok has accepted it: share.json, or ngrok's own file (after a yes)."""
    if place == "saved":
        return lambda: _save(token, domain)
    return None if place is None else _ngrok_config_writer(place, token)


def _then(*steps):
    """One hook that runs each of `steps` that is not None, or None when there is none."""
    steps = [step for step in steps if step is not None]
    return (lambda: [step() for step in steps][-1]) if steps else None


def _start_ngrok(exe, domain, token, app, on_started=None):
    """One run of Intendora and ngrok. The key reaches ngrok through its environment only: never an argument, never a file.

    ngrok 3 prefers the authtoken of its own config file over NGROK_AUTHTOKEN, so a key Intendora supplies would lose to a dead key saved there.
    With a key, ngrok is therefore given `--config=` a private file (this run's alone, mode 0600, `version: "3"` and nothing else) that is removed when the run ends.
    """
    port = _free_port()
    env = _clean_env(TOKEN_VARIABLE, DOMAIN_VARIABLE)
    argv = [exe, "http", f"--url={domain}", "--log=stdout", "--log-format=json", f"127.0.0.1:{port}"]
    if not token:
        return _run_both(domain, argv, env, "ngrok", port, app, secret=token, on_started=on_started)
    env["NGROK_AUTHTOKEN"] = token
    with tempfile.TemporaryDirectory(prefix="intendora-ngrok-") as private:  # made 0700
        config = pathlib.Path(private) / "ngrok.yml"
        config.touch(mode=0o600)
        config.write_text(PRIVATE_NGROK_CONFIG, "utf-8")
        argv.insert(2, f"--config={config}")
        return _run_both(domain, argv, env, "ngrok", port, app, secret=token, on_started=on_started)


def _replace_dead_key(exe, domain, place, app, typed=False, keep=None):
    """ngrok refused the key (ERR_NGROK_107): ask for the current one on a terminal, try the tunnel once more, keep the key once it works."""
    _say(words.K1_TYPED if typed else words.K1, err=True)
    if not sys.stdin.isatty():
        _say(words.K5, err=True)
        return EXIT_SETUP
    _say(words.K2)
    token = _read_hidden(words.K3 + " ").strip()
    if not token:
        _say("ngrok_authtoken: the authtoken cannot be empty.", err=True)
        return EXIT_SETUP
    keeper = _new_key_keeper(token, domain, place)
    code = _start_ngrok(exe, domain, token, app, on_started=_then(None if place == "saved" else keep, keeper))
    if code == EXIT_KEY_DEAD:
        _say(words.K1_TYPED, err=True)
        _say(words.K4, err=True)
        return EXIT_SETUP
    return code


def _ngrok_run(exe, domain, token, place, app, typed=False, keep=None):
    """`keep` saves what was typed this run; it runs only once ngrok says `started tunnel`, so a stop before leaves nothing written."""
    code = _start_ngrok(exe, domain, token, app, on_started=keep)
    return _replace_dead_key(exe, domain, place, app, typed, keep) if code == EXIT_KEY_DEAD else code


def _ngrok_own_account(exe, config, app):
    """The ngrok account already on this computer: ask for the static domain once, remember it."""
    _say(SAY_NGROK_OWN)
    domain = _read_saved_domain()
    keep = None
    if not domain:
        if not sys.stdin.isatty():
            _say(NEEDS_SETUP.format(what="domain", token=TOKEN_VARIABLE, domain=DOMAIN_VARIABLE), err=True)
            return EXIT_SETUP
        _say(words.STATIC_DOMAIN)
        domain = appconfig.read_line("ngrok domain: ").strip()
        if not HOST_NAME.match(domain):
            _say(BAD_DOMAIN, err=True)
            return EXIT_SETUP
        keep = functools.partial(_save_domain, domain)
    return _ngrok_run(exe, domain, None, config, app, keep=keep)


def _ngrok(args, auto=False):
    exe = shutil.which("ngrok")
    if not exe:
        _say(NGROK_HELP, err=True)
        return EXIT_SETUP
    old = _ngrok_too_old(exe)
    if old:
        _say(words.NGROK_TOO_OLD.format(version=old), err=True)
        _say(NGROK_INSTALL, err=True)
        return EXIT_SETUP
    config = None if _remembered() else _ngrok_config(exe)
    if config:
        return _ngrok_own_account(exe, config, args.app)
    remembered = _remembered()
    if remembered:
        _say(SAY_NGROK_SAVED)
    got = _setup(args, easiest=auto and not remembered)
    if isinstance(got, int):
        return got
    token, domain, to_save, place = got
    keep = functools.partial(_save, token, domain) if to_save else None
    return _ngrok_run(exe, domain, token, place, args.app, typed=to_save, keep=keep)


def _remembered_domain_on_account():
    exe = shutil.which("ngrok")
    return bool(exe and _read_saved_domain() and _ngrok_config(exe))


def ngrok_found():
    """True when an ngrok that can run Intendora's tunnel has an account on this computer (or Intendora has its own saved setup)."""
    exe = shutil.which("ngrok")
    return bool(exe and not _ngrok_too_old(exe) and (_remembered() or _ngrok_config(exe)))


def ngrok_settled():
    """True when a remembered ngrok route can run with no question: both saved values, or the saved domain on the account here."""
    return _remembered() or _remembered_domain_on_account()


def _reset():
    try:
        _setup_path().unlink()
        _say("Forgot the saved ngrok setup.")
    except FileNotFoundError:
        _say("No ngrok setup was saved.")
    return 0


def _say_changes():
    """What this run wrote, and how to undo each (nothing is printed when it wrote nothing)."""
    if CHANGES:
        _say(words.CHANGED_HEAD)
        for line in CHANGES:
            _say(f"  {line}")


def _route(args):
    if getattr(args, "private", False):
        return _tailscale(True, args.app, "serve")
    if args.tailscale:
        return _tailscale(True, args.app)
    if args.ngrok or _remembered() or _remembered_domain_on_account():
        return _ngrok(args)
    chosen = _tailscale(False, args.app)
    return _ngrok(args, auto=True) if chosen is None else chosen


def connect_web(args):
    """`connect chatgpt` (also claude-web, other-web): the address, the AI's steps, the sign-in code, in one terminal."""
    CHANGES.clear()
    if args.reset:
        return _reset()
    code = _route(args)
    if ACTIVE.hooks is None or not ACTIVE.hooks.changes_said:
        _say_changes()
    return code


def run_web(app, hooks, tunnel=None):
    """The guide's way into the engine, with its hooks; returns the exit code.

    With no `tunnel` it is `connect <app>` with no flag. "funnel", "ngrok" and "serve" (Tailscale for the person's own devices only) force that one.
    """
    args = argparse.Namespace(
        app=app,
        tailscale=tunnel == "funnel",
        ngrok=tunnel == "ngrok",
        private=tunnel == "serve",
        reset=False,
        save=False,
    )
    ACTIVE.hooks = hooks
    try:
        return connect_web(args)
    finally:
        ACTIVE.hooks = None


def share_command(args):
    """The old name of `connect chatgpt`: says it was renamed, then does the same."""
    _say(words.SHARE_RENAMED, err=True)
    args.app = "chatgpt"
    return connect_web(args)


def add_flags(parser):
    """The tunnel flags, shared by `connect` and the hidden `share`."""
    parser.add_argument("--reset", action="store_true", help="forget the saved ngrok setup and stop")
    parser.add_argument("--save", action="store_true", help="keep the ngrok setup given by the environment")
    way = parser.add_mutually_exclusive_group()
    way.add_argument("--tailscale", action="store_true", help="use Tailscale Funnel (no other way is tried)")
    way.add_argument("--ngrok", action="store_true", help="use ngrok (no other way is tried)")


def add_parser(sub):
    """`share`, kept as a hidden name for `connect chatgpt`."""
    p = sub.add_parser("share")  # no `help`: argparse then leaves it out of the list of commands
    add_flags(p)
    p.set_defaults(run=share_command)
    return p


__all__ = ["add_flags", "add_parser", "connect_web", "share_command"]
