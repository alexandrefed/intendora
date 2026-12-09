"""The guided first run: `intendora` with no arguments on a terminal asks where it runs and which AI, then takes the shortest way.

Four ways follow the two answers: a local app (its settings written after one yes, then Intendora starts), an AI on the web (the
public-address engine of share.py, in this same terminal), an example (the demo) and, on a server or another computer, the address
question (Tailscale Funnel, ngrok or the person's own domain) or the private Tailscale route for an app on the person's own computer. What was set up is remembered in `connection.json`
in the data folder, so the next bare `intendora` asks nothing. Nothing is written before the last yes; Control-C leaves with nothing changed.
Every printed line is a constant of `guide_words`.
"""

import _thread
import argparse
import datetime
import getpass
import importlib
import json
import os
import pathlib
import shutil
import sys

from intendora import appconfig, service, share
from intendora import guide_words as words
from intendora import home as home_mod

try:  # loaded with the guide: every way through it ends by serving, and the page must not first be imported mid-run
    importlib.import_module("intendora.web.app")
except ImportError:  # a win32 run simulated on another OS: click wants msvcrt, which only Windows has
    _web_app = None

CONNECTION_FILE = "connection.json"
EXIT_STOPPED = 130
PLACES = ("here", "server", "network")
WEB_KEYS = ("chatgpt", "claude-web", "other-web")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
HERE_MENU = (
    ("chatgpt", "APP_CHATGPT"),
    ("claude-web", "APP_CLAUDE_WEB"),
    ("claude-desktop", "APP_CLAUDE_DESKTOP"),
    ("claude-code", "APP_CLAUDE_CODE"),
    ("cursor", "APP_CURSOR"),
    ("vscode", "APP_VSCODE"),
    ("gemini-cli", "APP_GEMINI_CLI"),
    ("other-web", "APP_OTHER_WEB"),
    ("none", "APP_NONE"),
)
REMOTE_MENU = (
    ("chatgpt", "APP_CHATGPT"),
    ("claude-web", "APP_CLAUDE_ANY"),
    ("claude-code", "APP_CLAUDE_CODE_REMOTE"),
    ("claude-desktop", "APP_CLAUDE_DESKTOP_REMOTE"),
    ("ide", "APP_IDE_REMOTE"),
    ("other-web", "APP_OTHER_WEB"),
    ("none", "APP_NONE"),
)


class StoppedError(Exception):
    """The person left at a question (Control-C or end of input): nothing has been written."""


def _cli():
    """The command module, imported when first needed (it is heavy, and detection must work without it)."""
    from intendora import cli

    return cli


def _say(text=""):
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


# ---------------------------------------------------------------- what is on this computer


def _app_folder(home, name):
    """The folder an app keeps its own files in, on this platform."""
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / name
    if sys.platform == "win32":
        return pathlib.Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / name
    return home / ".config" / name


def _claude_desktop_found(home):
    if _app_folder(home, "Claude").is_dir():
        return True
    local = os.environ.get("LOCALAPPDATA")
    return (
        sys.platform == "win32" and bool(local) and bool(list(pathlib.Path(local).glob(appconfig.WINDOWS_STORE_FOLDER)))
    )


def detect():
    """What this computer has, from HOME, PATH and the two ssh variables only: a bool per app, the absolute `npx`, `remote_shell`."""
    home = pathlib.Path(os.path.expanduser("~"))
    npx = shutil.which("npx")
    return {
        "claude-code": bool(shutil.which("claude")) or (home / ".claude.json").exists(),
        "claude-desktop": _claude_desktop_found(home),
        "cursor": bool(shutil.which("cursor")) or (home / ".cursor").is_dir(),
        "vscode": bool(shutil.which("code")) or _app_folder(home, "Code").is_dir(),
        "gemini-cli": bool(shutil.which("gemini")) or (home / ".gemini").is_dir(),
        "chatgpt": sys.platform == "darwin" and (home / "Library" / "Application Support" / "com.openai.chat").is_dir(),
        "npx": str(npx) if npx else None,
        "remote_shell": bool(os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY")),
    }


def default_place():
    return "server" if detect()["remote_shell"] else "here"


def app_menu(place):
    """[(key, found), ...] in the order the list is shown. On this computer what is found moves to the top, keeping the base order."""
    if place != "here":
        return [(key, False) for key, _label in REMOTE_MENU]
    found = detect()
    rows = [(key, bool(found.get(key))) for key, _label in HERE_MENU]
    return [row for row in rows if row[1]] + [row for row in rows if not row[1]]


# ---------------------------------------------------------------- the questions


def _read(prompt):
    try:
        return appconfig.read_line(prompt).strip()
    except (EOFError, KeyboardInterrupt) as e:
        raise StoppedError from e


def _yes(question):
    """A [Y/n] question: Return alone is yes; leaving it is a stop, not a No."""
    return _read(f"{question} ").lower() in ("", "y", "yes")


def _pick(question, labels, default):
    """Show a numbered list and read the number (Return alone picks the default); returns the 1-based number."""
    _say()
    _say(question)
    for number, label in enumerate(labels, start=1):
        _say(f"  {number}. {label}")
    prompt = words.PICK_PROMPT.format(default=default) + " "
    while True:
        answer = _read(prompt)
        if not answer:
            return default
        if answer.isdigit() and 1 <= int(answer) <= len(labels):
            return int(answer)
        _say(words.PICK_AGAIN)


def _ask_place():
    labels = [words.PLACE_HERE, words.PLACE_SERVER, words.PLACE_NETWORK]
    default = 2 if default_place() == "server" else 1
    return PLACES[_pick(words.Q_PLACE, labels, default) - 1]


def _ask_app(place):
    names = dict(HERE_MENU if place == "here" else REMOTE_MENU)
    menu = app_menu(place)
    labels = [getattr(words, names[key]) + (f" {words.FOUND_MARK}" if found else "") for key, found in menu]
    return menu[_pick(words.Q_APP, labels, 1) - 1][0]


# ---------------------------------------------------------------- connection.json


def _connection_path():
    return home_mod.data_home() / CONNECTION_FILE


def _valid(doc):
    return (
        isinstance(doc, dict)
        and doc.get("place") in PLACES
        and doc.get("route") in ("local", "public")
        and isinstance(doc.get("port"), int)
        and isinstance(doc.get("set_up_on"), str)
        and all(isinstance(doc.get(k), list) and all(isinstance(a, str) for a in doc[k]) for k in ("apps", "pending"))
    )


def read_connection():
    """What was remembered, or None when there is nothing or it does not parse (then the guide runs and replaces it)."""
    try:
        doc = json.loads(_connection_path().read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return doc if _valid(doc) else None


def _write_connection(doc):
    path = _connection_path()
    appconfig.write_atomic(path, (json.dumps(doc, indent=2) + "\n").encode("utf-8"), appconfig.NEW_FILE_MODE)
    return path


def _new_doc(place, route, port, apps=(), pending=(), address=None, **more):
    """What `connection.json` holds. `address` is the way the public route is reached (funnel, ngrok, tailnet, own-domain); local routes have none."""
    return {
        "version": 1,
        "place": place,
        "apps": list(apps),
        "pending": list(pending),
        "route": route,
        "port": port,
        "set_up_on": datetime.date.today().isoformat(),
        "address": address or "none",
        "service": "none",
        **more,
    }


def remembered_port(asked):
    """The port the apps' settings name when one was remembered and `connect` was not given another."""
    doc = read_connection()
    return doc["port"] if doc and asked == _cli().DEFAULT_PORT else asked


def set_service(kind):
    """Remember in `connection.json` how Intendora runs as a service (`systemd`, `launchd`, `none`); nothing else in the file changes."""
    doc = read_connection()
    if doc is not None and doc.get("service") != kind:
        doc["service"] = kind
        _write_connection(doc)


def add_app(app, changes):
    """`connect <app>` connected `app` for sure: add it to what was remembered (when something was), keeping the others."""
    doc = read_connection()
    if doc is None or (app in doc["apps"] and app not in doc["pending"]):
        return
    doc["apps"] = [*doc["apps"], *([] if app in doc["apps"] else [app])]
    doc["pending"] = [a for a in doc["pending"] if a != app]
    changes.append(words.CHANGED_CONNECTION.format(path=_write_connection(doc)))


def _when(day):
    try:
        moment = datetime.date.fromisoformat(day)
    except ValueError:
        return day
    return f"{moment.day} {MONTHS[moment.month - 1]} {moment.year}"


def _names(keys):
    return ", ".join(_cli().ALL_APPS.get(key, key) for key in keys)


# ---------------------------------------------------------------- the entry


def run(redo=False):
    """`intendora` on a terminal with no argument (the remembered start, else the questions), or `connect` with no app (always the questions)."""
    saved = None if redo else read_connection()
    try:
        return _remembered(saved) if saved else _first_run()
    except (StoppedError, KeyboardInterrupt):
        if share.CHANGES:  # something was written before the stop: say so, never "Nothing was changed"
            _say(words.CHANGED_HEAD)
            for line in share.CHANGES:
                _say(f"  {line}")
        else:
            _say(words.STOPPED)
        return EXIT_STOPPED


def _first_run():
    _say(words.G_INTRO)
    _say(words.G_WHERE_HINT)
    place = _ask_place()
    app = _ask_app(place)
    if app == "none":
        if place != "here" or detect()["remote_shell"]:
            _say(words.DEMO_ELSEWHERE)
            return 0
        return _demo()
    if place != "here":
        return remote_route(place, app)
    if app in WEB_KEYS:
        return _web(app, _new_doc(place, "public", _cli().DEFAULT_PORT))
    return _local(app)


# ---------------------------------------------------------------- a server, or another computer on the network


REMOTE_APPS = {
    "claude-code": ("Claude Code", "claude-code"),
    "claude-desktop": ("Claude Desktop", "claude-desktop"),
    "ide": ("Cursor, VS Code or Gemini CLI", "cursor"),
}
IDE_KEYS = ("cursor", "vscode", "gemini-cli")
APP_KEYS = {"ide": "cursor"}  # the key `connection.json` keeps for the menu's "ide" line
PUBLIC_PORT_FROM = 8781
ADDRESS_KINDS = ("funnel", "ngrok", "tailnet", "own-domain")


class _Remote:
    """What is said for an app on the person's own computer, in place of a web AI's steps: the command to run there, then the page line."""

    def __init__(self, app, tailnet):
        key = _remote_key(app)
        self.label, self.key = REMOTE_APPS[key]
        self.desktop, self.ide, self.tailnet = key == "claude-desktop", key == "ide", tailnet

    def steps(self, url):
        line = words.RUN_ON_YOUR_COMPUTER.format(app=self.label, key=self.key, url=url) + f" {words.UV_HINT}"
        if self.key == "claude-code":
            return [
                line,
                words.CC_ADD_LINE.format(url=url),
                words.CC_CODE_LINE,
                words.CURSOR_LINE.format(url=url),
                *([words.SAME_TAILNET] if self.tailnet else []),
            ]
        if self.desktop:
            line += f" {words.NODE_HINT}"
        if self.tailnet:
            line += f" {words.SAME_TAILNET}"
        return [line, *([words.IDE_OTHER_KEYS] if self.ide else [])]

    def after(self, url):
        return [words.AFTER_REMOTE_APP.format(app=self.label), words.PAGE_REMOTE.format(url=url)]


def _remote_key(app):
    return "ide" if app in IDE_KEYS else app


def _remote_for(app, tailnet):
    """The `_Remote` of an app that is not an AI on the web, else None."""
    return _Remote(app, tailnet) if _remote_key(app) in REMOTE_APPS else None


def remote_route(place, app):
    """A server or another computer: look at what is installed, then the address question, or the private tailnet route for an app of the person's own."""
    _say(words.LOOKING)
    if app == "claude-web":
        _say(words.TEAM_PLAN)
    ts = share.read_tailscale()
    if place == "network" and app not in WEB_KEYS:
        return _private_route(place, app, ts)
    return _address_route(place, app, ts)


def _private_route(place, app, ts):
    """Another computer, for an app on the person's own computer: `tailscale serve` for the same tailnet, or a public address when Tailscale cannot."""
    state = share.tailscale_blocker(ts, False, "serve", closing=False) if ts["ready"] else "missing"
    if state == "busy":
        return _cli().EXIT_REFUSED
    if state in ("free", "unknown"):
        doc = _new_doc(place, "public", _cli().DEFAULT_PORT, address="tailnet")
        return _run_engine(app, _WebMemory(app, doc, existed=home_mod.data_home().exists()), True, "serve", offer=True)
    if not _yes(words.NO_TAILNET):
        return 0
    return _address_route(place, app, ts, quiet=True)


def _address_menu(ts, quiet):
    """(the lines of question 3 with their found marks, the default): Funnel is the default only when it can really carry the address."""
    funnel = share.funnel_ready(ts, quiet)
    proxy = "Caddy" if shutil.which("caddy") else "nginx" if shutil.which("nginx") else None
    lines = [
        words.ADDR_FUNNEL + (f" {words.FOUND_TAILSCALE}" if funnel else ""),
        words.ADDR_NGROK + (f" {words.FOUND_NGROK}" if share.ngrok_found() else ""),
        words.ADDR_OWN + (f" {words.FOUND_PROXY.format(name=proxy)}" if proxy else ""),
    ]
    return lines, 1 if funnel else 2


def _address_route(place, app, ts, quiet=False):
    """Question 3: how the AI reaches Intendora. Funnel and ngrok force their tunnel; an own domain needs no tunnel."""
    lines, default = _address_menu(ts, quiet)
    choice = _pick(words.Q_ADDRESS, lines, default)
    if choice == 3:
        return _own_domain(place, app)
    kind = ("funnel", "ngrok")[choice - 1]
    doc = _new_doc(place, "public", _cli().DEFAULT_PORT, address=kind)
    return _run_engine(app, _WebMemory(app, doc, existed=home_mod.data_home().exists()), True, kind, offer=True)


def _ask_domain():
    while True:
        domain = _read(words.ASK_DOMAIN + " ")
        if share.HOST_NAME.match(domain):
            return domain
        _say(words.BAD_DOMAIN)


def _own_domain(place, app):
    """The person's own reverse proxy sends the domain to a port Intendora holds: no tunnel, and a wait until the domain answers."""
    domain = _ask_domain()
    port = _cli()._first_free_port(PUBLIC_PORT_FROM)[0]
    fill = {"domain": domain, "port": port}
    block = (words.PROXY_1, words.PROXY_2, words.PROXY_CADDY, words.PROXY_NGINX, words.PROXY_CERTBOT, words.PROXY_WAIT)
    _say("\n".join(line.format(**fill) for line in block))  # one write: a terminal shows the whole block at once
    doc = _new_doc(place, "public", _cli().DEFAULT_PORT, address="own-domain", domain=domain, public_port=port)
    memory = _WebMemory(app, doc, existed=home_mod.data_home().exists())
    hooks = _hooks(app, memory, steps=True, tailnet=False, offer=True)
    return _finished(hooks, share.run_own_domain(domain, port, memory.app, hooks, wait=True))


def _serving(call, *args, **kwargs):
    """Run what serves Intendora; a Control-C there is the normal way to stop it (the questions are over)."""
    try:
        return call(*args, **kwargs)
    except KeyboardInterrupt:
        return 0


def _demo_run():
    _say(words.DEMO_CHOSEN)
    return _cli().demo_command(argparse.Namespace(grid=None, port=_cli().DEFAULT_PORT, no_browser=False))


def _demo():
    return _serving(_demo_run)


# ---------------------------------------------------------------- the remembered start


def _remembered(doc, browser=True):
    """Run what `connection.json` says, with no question: `browser` is False for a service, which has no screen to open a page on."""
    _say(words.REMEMBERED.format(apps=_names(doc["apps"] or doc["pending"]) or "your AI", date=_when(doc["set_up_on"])))
    if doc["route"] == "public" and doc.get("address") in ADDRESS_KINDS:
        return _remembered_address(doc)
    if doc["route"] == "public":
        return _remembered_public(doc)
    return _remembered_local(doc, browser)


def _already_running(doc, port):
    """True (and said) when Intendora already runs on `port` from this data folder, as a service when `connection.json` says so."""
    if _cli()._running_service(home_mod.data_home()) != port:
        return False
    logs = {
        "systemd": words.LOG_COMMAND_LINUX,
        "launchd": words.LOG_COMMAND_MAC.format(log=home_mod.data_home() / "intendora.log"),
    }
    log = logs.get(doc.get("service"))
    _say(words.ALREADY_SERVICE.format(port=port, log=log) if log else words.ALREADY_RUNNING_PLAIN.format(port=port))
    return True


def _remembered_local(doc, browser=True):
    port = doc["port"]
    app = _names(doc["apps"][:1]) or "your AI"
    if _already_running(doc, port):
        return 0
    held = _cli()._hold_port(port)
    if held is None:
        _say(words.REMEMBERED_PORT_TAKEN.format(port=port, app=app))
        return _cli().EXIT_REFUSED
    now_send = [words.NOW_SEND.format(app=app), words.KEEP_OPEN]
    return _serving(_cli().start_command, _start_args(port, browser), held_port=(port, held, []), replacement=now_send)


def _remembered_public(doc):
    if _already_running(doc, doc["port"]):
        return 0
    pending = doc["pending"]
    if pending:
        _say(words.REMEMBERED_PENDING.format(app=_names(pending[:1])))
    app = pending[0] if pending else next((a for a in doc["apps"] if a in words.STEPS), "chatgpt")
    return _run_engine(app, _WebMemory(app, doc, existed=True), steps=bool(pending))


def _needs_asking(what):
    """Something would have to be asked, and a remembered start never asks: one plain line, exit 2, nothing started."""
    sys.stderr.write(words.REMEMBERED_NEEDS_ASKING.format(what=what) + "\n")
    return _cli().EXIT_REFUSED


def _remembered_address(doc):
    """A public route with its address remembered: the tunnel it names is forced, and a service never switches to another."""
    kind, pending = doc["address"], doc["pending"]
    if _already_running(doc, doc["port"]):
        return 0
    if kind == "ngrok" and not share.ngrok_settled():
        return _needs_asking("which ngrok address to use")
    domain, port = doc.get("domain"), doc.get("public_port")
    if kind == "own-domain" and not (
        isinstance(domain, str) and share.HOST_NAME.match(domain) and isinstance(port, int)
    ):
        return _needs_asking("which domain and port to use")
    if pending:
        _say(words.REMEMBERED_PENDING.format(app=_names(pending[:1])))
    app = pending[0] if pending else next(iter(doc["apps"]), "claude-code")
    memory = _WebMemory(app, doc, existed=True)
    hooks = _hooks(app, memory, steps=bool(pending), tailnet=kind == "tailnet")
    hooks.remembered = True
    if kind == "own-domain":
        return share.run_own_domain(domain, port, memory.app, hooks, wait=False)
    return _engine(app, hooks, {"funnel": "funnel", "ngrok": "ngrok", "tailnet": "serve"}[kind], memory)


def start_remembered(_args=None):
    """`start --remembered`, what a service runs: the saved route with no question; one plain line and exit 2 when it needs an answer."""
    doc = read_connection()
    if doc is None:
        return _needs_asking("nothing was saved here yet")
    try:
        return _remembered(doc, browser=False)
    except KeyboardInterrupt:
        return 0


def _start_args(port, browser=True):
    return argparse.Namespace(port=port, no_browser=not browser, demo=False, public_url=None, public_port=None)


# ---------------------------------------------------------------- an AI on the web


class _WebMemory:
    """What the web route writes into `connection.json`: pending from the address line, connected at "Connected"."""

    def __init__(self, app, doc, existed):
        self.app, self.doc, self.existed = APP_KEYS.get(app, app), doc, existed
        self.said = False
        self.addressed = self.connected = False

    def on_address(self, port):
        self.addressed = True
        doc = self.doc
        before = (doc["route"], doc["port"], list(doc["pending"]))
        doc["route"] = "public"
        doc["port"] = port or doc["port"]
        if self.app not in doc["apps"] and self.app not in doc["pending"]:
            doc["pending"].append(self.app)
        learned = before != (doc["route"], doc["port"], doc["pending"])  # nothing new learned: nothing rewritten
        if learned or not self.existed:
            self._write()

    def on_missing(self):
        """ngrok is not installed yet: remember the AI as pending, so the next `intendora` goes on at the ngrok sign-up, not at question 1."""
        if self.app not in self.doc["pending"] and self.app not in self.doc["apps"]:
            self.doc["pending"].append(self.app)
        self._write()

    def on_connected(self):
        self.connected = True
        doc = self.doc
        if self.app in doc["pending"] or self.app not in doc["apps"]:
            doc["pending"] = [a for a in doc["pending"] if a != self.app]
            doc["apps"] = [*doc["apps"], *([] if self.app in doc["apps"] else [self.app])]
            self._write()

    def _write(self):
        path = _write_connection(self.doc)
        share.note_change(words.CHANGED_CONNECTION.format(path=path))
        if not self.existed:
            share.note_change(words.CHANGED_DATA.format(path=home_mod.data_home()))


def _hooks(app, memory, steps, tailnet, offer=False):
    """The hooks of a web run; with `offer` (a server or another computer, first run) question 4 is asked after "Connected"."""
    remote = _remote_for(app, tailnet)
    if offer:
        return _ServiceHooks(app, memory, remote)
    return share.WebHooks(
        steps=steps,
        after=steps,
        on_address=memory.on_address,
        on_connected=memory.on_connected,
        remote=remote,
        on_ngrok_missing=memory.on_missing if memory.doc.get("address", "none") == "none" else None,
        awake=memory.doc["place"] == "here",
    )


def _engine(app, hooks, tunnel, memory=None):
    code = share.run_web(app, hooks, tunnel)
    if memory is not None and memory.addressed and not memory.connected and memory.app not in memory.doc["apps"]:
        _say(words.NOT_CONNECTED_YET.format(app=_cli().ALL_APPS.get(memory.app, memory.app)))
    return code


def _finished(hooks, code):
    """The exit code of a run; a yes to question 4 (the run was stopped for it) installs the service now, on the main thread."""
    return hooks.finish(code) if isinstance(hooks, _ServiceHooks) else code


def _run_engine(app, memory, steps, tunnel=None, offer=False):
    hooks = _hooks(app, memory, steps, tunnel == "serve", offer)
    return _finished(hooks, _engine(app, hooks, tunnel, memory))


class _Closing:
    """What share.py asks for the lines after "Connected": the app's own, then the page line, then question 4 (asked once they are printed)."""

    def __init__(self, hooks, remote):
        self.hooks, self.remote = hooks, remote

    def after(self, url):
        yield from (
            self.remote.after(url) if self.remote else [words.AFTER[self.hooks.app], words.PAGE_REMOTE.format(url=url)]
        )
        self.hooks.offer()


class _ServiceHooks(share.WebHooks):
    """The hooks of a first run on a server or another computer: at "Connected" the block of changes waits for the answer to question 4.

    On a yes the run is stopped the way Control-C stops it (the main thread is in share's `_watch`), and `finish` installs the service.
    """

    def __init__(self, app, memory, remote):
        super().__init__(steps=True, after=True, on_address=memory.on_address, remote=remote)
        self.app, self.memory, self.program, self.kept = app, memory, None, []
        self.on_connected = self._connected

    def _connected(self):
        self.memory.on_connected()
        self.kept = list(share.CHANGES)
        share.CHANGES.clear()  # share would print the block at once; here it comes after question 4
        self.remote = _Closing(self, self.remote)

    def offer(self):
        """Question 4 (on the reader thread of the start child): a yes finds the program and stops the run; anything else leaves it running."""
        try:
            if self._asked():
                return
        except StoppedError:
            _thread.interrupt_main()
            return
        _say_block(self.kept)

    def _asked(self):
        """True when the run is being stopped for the service."""
        if sys.platform == "win32":
            _say(words.SERVICE_WINDOWS)
        elif not service.manager_found():
            _say(words.SERVICE_SKIPPED.format(user=getpass.getuser()))
            _say(words.SERVICE_KEEP_RUNNING)
        elif not _yes(words.Q_SERVICE):
            _say(words.SERVICE_NO)
        else:
            self.program, problem = service.find_program()
            if self.program is None:
                _say(problem)
                return False
            _thread.interrupt_main()
            return True
        return False

    def finish(self, code):
        if self.program is None:
            return code
        kind, path, working = service.install(self.program, self.memory.doc["port"], _say)
        if working:
            set_service(kind)
        _say_block([*self.kept, words.CHANGED_SERVICE.format(path=path)])
        return 0 if working else _cli().EXIT_REFUSED


def _say_block(lines):
    """The "What Intendora changed" block, when something was written."""
    if lines:
        _say(words.CHANGED_HEAD)
        for line in lines:
            _say(f"  {line}")


def _web(app, doc):
    if app == "claude-web":
        _say(words.TEAM_PLAN)
    return _run_engine(app, _WebMemory(app, doc, existed=home_mod.data_home().exists()), steps=True)


# ---------------------------------------------------------------- a local app


class _Setup:
    """One local app being set up: its name, the port held for it, and whether a service of this data folder already runs."""

    def __init__(self, app):
        cli = _cli()
        self.app, self.label = app, cli.APP_NAMES[app]
        self.folder = home_mod.data_home()
        self.existed = self.folder.exists()
        self.running = cli._running_service(self.folder)
        self.held = (self.running, None, []) if self.running else cli._hold_free_port(cli.DEFAULT_PORT)
        self.port = self.held[0]
        self.args = argparse.Namespace(port=self.port, yes=False)
        self.changes = []

    def close(self):
        if self.held[1] is not None:
            self.held[1].close()


def _local(app):
    setup = _Setup(app)
    if setup.port is None:
        sys.stderr.write(f"no_free_port: no port from {_cli().DEFAULT_PORT} up is free.\n")
        return _cli().EXIT_REFUSED
    if app == "claude-code":
        return _local_claude_code(setup)
    place = appconfig.claude_desktop_place() if app in ("claude-desktop", "cursor") else None
    npx = detect()["npx"] if app == "claude-desktop" else None
    if (
        app == "claude-desktop" and place != "wsl" and not npx
    ):  # Windows needs Node.js too: the app starts it through cmd
        return _without_node(setup)
    return _local_file_app(setup, npx, place)


def _without_node(setup):
    """Claude Desktop needs Node.js (npx): offer the public address, or stop with nothing written."""
    setup.close()
    if _yes(words.NEED_NODE):
        return _web("claude-web", _new_doc("here", "public", _cli().DEFAULT_PORT))
    _say(words.NEED_NODE_NO)
    return 0


def _local_file_app(setup, npx, place):
    cli, app = _cli(), setup.app
    conn = cli._NewConnection(setup.args, app, npx, place)
    conn.placeholder_on_no = True  # a No makes no token: the guide makes one only after its last yes
    where = cli._app_snippet(app, "", "", npx=npx, place=place)[1]
    path = cli._app_file(app, where)
    if path is None or cli._on_the_windows_side(
        app, None if place == "windows" else place
    ):  # Windows itself is written
        return _print_only(setup, conn, where, place)
    try:
        code = cli._write_app_file(conn, path, False, True, setup.changes)
    except KeyboardInterrupt as e:
        raise StoppedError from e
    if code != 0 or not conn.connected:
        return _declined(setup, code)
    return _go_on(setup, app)


def _declined(setup, code):
    """A No (or a file that cannot be rewritten): nothing is connected and Intendora does not start."""
    if setup.changes:
        _say(words.CHANGED_HEAD)
        for line in setup.changes:
            _say(f"  {line}")
    setup.close()
    return code


def _print_only(setup, conn, where, place):
    """VS Code, and an app on the Windows side: the block is printed, nothing of the app's is written; Intendora still starts."""
    cli = _cli()
    doc = conn.made()
    if isinstance(doc, int):
        return doc
    if cli._on_the_windows_side(setup.app, place):
        cli._print_windows(setup.app, doc, True)
    else:
        _say(words.W_VSCODE)
        _say(json.dumps(doc, indent=2))
    setup.changes.append(words.CHANGED_NOT_WRITTEN.format(path=where))
    return _go_on(setup, None)


def _local_claude_code(setup):
    cli = _cli()
    exe = shutil.which("claude")
    if exe is None:
        return _claude_not_found(setup)
    if not _yes(words.CC_CONSENT):
        return cli._declined_claude_code(setup.args, replacing=False)
    replacing = cli._claude(exe, "mcp", "get", "intendora")[0] == 0
    if replacing and not _yes(words.CC_REPLACE):
        return cli._declined_claude_code(setup.args, replacing=True)
    code = cli._add_to_claude_code(setup.args, exe, replacing, setup.changes)
    if code != 0:
        setup.close()
        return code
    return _go_on(setup, "claude-code")


def _claude_not_found(setup):
    """No `claude` on the PATH: the scoped line to paste where Claude Code runs, then start as for a print-only app."""
    cli = _cli()
    made = cli._make_token(setup.args, setup.label)
    if isinstance(made, int):
        setup.close()
        return made
    _say(words.CC_NOT_ON_PATH)
    _say(cli._claude_code_line(made[1], made[0], scoped=True))
    return _go_on(setup, None)


def _go_on(setup, connected):
    """After a local app is set up: remember it, then serve (or say that a service of this folder already runs)."""
    doc = _new_doc("here", "local", setup.port, apps=[connected] if connected else [])
    setup.changes.append(words.CHANGED_CONNECTION.format(path=_write_connection(doc)))
    if not setup.existed:
        setup.changes.append(words.CHANGED_DATA.format(path=setup.folder))
    block = [words.CHANGED_HEAD, *[f"  {line}" for line in setup.changes]]
    if setup.running:
        for line in [*block, words.ALREADY_RUNNING.format(port=setup.port, app=setup.label)]:
            _say(line)
        return 0
    lines = [*block, words.NOW_SEND.format(app=setup.label), words.KEEP_OPEN]
    return _serving(_cli().start_command, _start_args(setup.port), held_port=setup.held, replacement=lines)
