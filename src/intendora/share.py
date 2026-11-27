"""`intendora share`: start Intendora in its own sign-in mode and a tunnel to it, and watch both.

The tunnel is ngrok (a free account and one static domain) or, with `--tailscale`, Tailscale Funnel. Both are
driven as child processes. The ngrok token reaches ngrok through its environment only: never a command line,
never Intendora's environment, never the terminal.
"""

import getpass
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time

from intendora import home as home_mod

EXIT_SETUP = 2
EXIT_STOPPED = 1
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
)
NGROK_HELP = (
    "ngrok is not installed. Install it, then run `intendora share` again:\n"
    "  macOS or Linux (Homebrew): brew install ngrok\n"
    "  Windows: winget install ngrok.ngrok\n"
    "  Anywhere else: ngrok.com/download"
)


def _say(text, err=False):
    print(text, file=sys.stderr if err else sys.stdout, flush=True)


def _setup_path():
    return home_mod.data_home() / SETUP_FILE


def _read_saved():
    try:
        data = json.loads(_setup_path().read_text("utf-8"))
    except (OSError, ValueError):
        return None
    token, domain = data.get("ngrok_authtoken"), data.get("ngrok_domain")
    return (token, domain) if isinstance(token, str) and isinstance(domain, str) and token and domain else None


def _save(token, domain):
    path = _setup_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"ngrok_authtoken": token, "ngrok_domain": domain}, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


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
        print(prompt, end="", flush=True)
        line = sys.stdin.readline()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        print(flush=True)
    return line


def _ask():
    """The first run on a terminal: where to get the two values, then ask for them (the token is not echoed)."""
    _say("Intendora shares through ngrok. You need two things from a free ngrok account:")
    _say("  1. Your authtoken: dashboard.ngrok.com/get-started/your-authtoken")
    _say("  2. Your free static domain: dashboard.ngrok.com/domains (it looks like quiet-otter-17.ngrok-free.app)")
    token = _read_hidden("ngrok authtoken (not shown): ").strip()
    domain = input("ngrok domain: ").strip()
    return token, domain


def _setup(args):
    """(token, domain, to_save) or an exit code when the setup cannot be had."""
    token, domain = os.environ.get(TOKEN_VARIABLE), os.environ.get(DOMAIN_VARIABLE)
    to_save = args.save
    if not (token and domain):
        saved = _read_saved()
        if saved:
            token, domain = saved
            to_save = False
        elif sys.stdin.isatty():
            token, domain = _ask()
            to_save = True
        else:
            _say(
                f"share_needs_setup: no ngrok setup is saved. Set {TOKEN_VARIABLE} and {DOMAIN_VARIABLE}, "
                "or run `intendora share` in a terminal to be asked.",
                err=True,
            )
            return EXIT_SETUP
    if not token:
        _say("ngrok_authtoken: the authtoken cannot be empty.", err=True)
        return EXIT_SETUP
    if not HOST_NAME.match(domain):
        _say(
            "ngrok_domain: the domain is a bare host name such as quiet-otter-17.ngrok-free.app "
            "(no https://, no slash, no spaces).",
            err=True,
        )
        return EXIT_SETUP
    return token, domain, to_save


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


def _watch(children, tunnel_name, secret=None):
    """Run until Control-C (exit 0) or until a child ends (stop the rest, exit non-zero)."""
    start, tunnel = children
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        while True:
            if tunnel.poll() is not None:
                tunnel.settle()
                _say(f"{tunnel_name} stopped on its own, so Intendora is stopping too.", err=True)
                for line in tunnel.tail[-5:]:
                    _say(f"  {line.replace(secret, '***') if secret else line}", err=True)
                if tunnel_name == "ngrok":
                    _say("If the token or the domain is wrong, run `intendora share --reset` and start again.", err=True)
                return EXIT_STOPPED
            if start.poll() is not None:
                start.settle()
                _say(f"Intendora stopped on its own (exit {start.poll()}), so {tunnel_name} is stopping too.", err=True)
                return EXIT_STOPPED
            time.sleep(0.1)
    except KeyboardInterrupt:
        return 0
    finally:
        for child in children:
            child.stop()


def _run_both(host, tunnel_argv, tunnel_env, tunnel_name, public_port, secret=None, tunnel_first=False):
    url = f"https://{host}"
    announced = threading.Event()
    lock = threading.Lock()

    def on_start_line(line):
        if any(line.startswith(known) for known in SAID_BY_SHARE):
            return
        with lock:
            _say(line)
            if line.startswith("Page:") and not announced.is_set():
                announced.set()
                # Say the address only once the tunnel has stayed up for a moment (a refused token ends it at once).
                while tunnel_box and time.time() < tunnel_box[0].born + 1.0 and tunnel_box[0].poll() is None:
                    time.sleep(0.05)
                if tunnel_box and tunnel_box[0].poll() is not None:
                    return
                _say(f"Add a connector named Intendora in your AI app with this address: {url}/mcp")
                _say("Press Control-C to stop (the Control key, also on a Mac).")

    start_argv = [*_start_words(), "--public-url", url, "--public-port", str(public_port), "--no-browser"]
    start_env = _clean_env("NGROK_AUTHTOKEN", TOKEN_VARIABLE, DOMAIN_VARIABLE)
    tunnel = None
    tunnel_box = []
    if tunnel_first:
        tunnel = _Child(tunnel_argv, tunnel_env)
        deadline = time.time() + 1.5
        while time.time() < deadline and tunnel.poll() is None:
            time.sleep(0.05)
        if tunnel.poll() is not None:
            tunnel.settle()
            for line in tunnel.tail:
                _say(line, err=True)
            return EXIT_SETUP
    if tunnel is None:
        tunnel = _Child(tunnel_argv, tunnel_env)
    tunnel_box.append(tunnel)
    start = _Child(start_argv, start_env, on_start_line)
    return _watch((start, tunnel), tunnel_name, secret)


def _tailscale(args):
    exe = shutil.which("tailscale")
    if not exe:
        _say("tailscale is not installed: install Tailscale (tailscale.com/download), sign in, then run again.", err=True)
        return EXIT_SETUP
    try:
        out = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=20)
        name = json.loads(out.stdout)["Self"]["DNSName"].rstrip(".")
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        _say("tailscale does not give this machine's name: is Tailscale running and signed in?", err=True)
        return EXIT_SETUP
    port = _free_port()
    return _run_both(name, [exe, "funnel", str(port)], _clean_env(), "Tailscale Funnel", port, tunnel_first=True)


def _ngrok(args):
    exe = shutil.which("ngrok")
    if not exe:
        _say(NGROK_HELP, err=True)
        return EXIT_SETUP
    got = _setup(args)
    if isinstance(got, int):
        return got
    token, domain, to_save = got
    if to_save:
        _save(token, domain)
    port = _free_port()
    env = _clean_env(TOKEN_VARIABLE, DOMAIN_VARIABLE)
    env["NGROK_AUTHTOKEN"] = token
    return _run_both(domain, [exe, "http", f"--url={domain}", f"127.0.0.1:{port}"], env, "ngrok", port, secret=token)


def share_command(args):
    if args.reset:
        try:
            _setup_path().unlink()
            _say("Forgot the saved ngrok setup.")
        except FileNotFoundError:
            _say("No ngrok setup was saved.")
        return 0
    return _tailscale(args) if args.tailscale else _ngrok(args)


def add_parser(sub):
    p = sub.add_parser("share", help="start Intendora and a tunnel to it, so a cloud AI can connect")
    p.add_argument("--reset", action="store_true", help="forget the saved ngrok setup and stop")
    p.add_argument("--save", action="store_true", help="keep the ngrok setup given by the environment")
    p.add_argument("--tailscale", action="store_true", help="use Tailscale Funnel instead of ngrok")
    p.set_defaults(run=share_command)
    return p


__all__ = ["add_parser", "share_command"]
