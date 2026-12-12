"""`intendora remove`: find everything Intendora put on this computer, say it, and take it away: nothing else.

`look` reads and changes nothing; `show` prints what `look` found; `execute` does it, in an order that cannot leave a half-running install
(the service that would restart a process goes first, then the processes, then the AI apps' entries, then the folders). A process is found only through
the records Intendora keeps of itself (`running.py`), a folder is deleted only by the names Intendora gives its own files, and an entry in an AI app's
file only when it is recognised as Intendora's.
"""

import contextlib
import dataclasses
import getpass
import importlib.util
import json
import os
import pathlib
import shlex
import shutil
import sys
import tempfile

from intendora import appconfig, demo, running, service
from intendora import home as home_mod

# What Intendora makes inside its data folder. Nothing else in the folder is ever deleted.
DATA_ENTRIES = (
    "store",  # the grid of the person's own
    "store-images",
    "backups",
    "exports",
    "demo",  # the copy `intendora demo` makes when installed
    "demo-store",  # `intendora start --demo`
    "demo-store-images",
    "signin-store",
    "signin-demo-store",
    "signin-codes.log",
    "connection.json",
    "share.json",
    "service-port",
    "intendora.log",
    "intendora.log.1",
    running.FOLDER,
    home_mod.MARKER,
)
DATA_PREFIXES = ("store.before-restore-",)  # the store `restore` put aside
VAR_ENTRIES = (
    "demo-store",
    "demo-store-images",
    running.FOLDER,
)  # what a demo leaves in a folder that is not the data folder
BACKUP_MARK = ".before-intendora-"
STOP_WORD = "remove"
UNREADABLE = "unreadable"  # `own_grid` when the store could not be opened: no question is asked then
DEMO_ENTRY = "intendora-demo"

WHAT = {
    "store": "your grid",
    "store-images": "the photos of your grid",
    "backups": "backups of your grid",
    "exports": "exports of your grid",
    "demo": "the demo's copy",
    "demo-store": "the demo's copy",
    "demo-store-images": "the demo's photos",
    "signin-store": "the phones signed in",
    "signin-demo-store": "the demo's phones signed in",
    "signin-codes.log": "the sign-in codes' log",
    "connection.json": "how your AI was connected",
    "share.json": "the saved ngrok setup",
    "service-port": "the note of the port",
    "intendora.log": "the service's log",
    "intendora.log.1": "the service's older log",
    running.FOLDER: "the notes of running processes",
    home_mod.MARKER: "the mark that the folder is Intendora's",
}


def _run(argv):
    return service._run(argv)


def _claude_exe():
    return shutil.which("claude")


def _claude(exe, *args, cwd=None):
    from intendora.cli import connect

    return connect._claude(exe, *args, cwd=cwd)


@dataclasses.dataclass
class Item:
    path: pathlib.Path
    what: str
    size: int


@dataclasses.dataclass
class Process:
    body: dict
    verdict: str  # running.verdict: ours, unsure


@dataclasses.dataclass
class AppFile:
    label: str
    path: pathlib.Path
    state: str  # ours, foreign, unreadable
    copies: list


@dataclasses.dataclass
class Report:
    folder: pathlib.Path
    refusal: str | None = None
    items: list = dataclasses.field(default_factory=list)  # in the data folder
    var_items: list = dataclasses.field(default_factory=list)  # in a demo folder that is not the data folder
    var_folder: pathlib.Path | None = None
    strangers: list = dataclasses.field(default_factory=list)  # in the data folder, not Intendora's: left in place
    processes: list = dataclasses.field(default_factory=list)
    service: tuple | None = None  # (kind, path, ours, written-for)
    files: list = dataclasses.field(default_factory=list)
    claude: list = dataclasses.field(default_factory=list)  # (entry name, project folder or None for the user scope)
    own_grid: str | None = None
    by_hand: list = dataclasses.field(default_factory=list)  # (what, the exact line)
    left_alone: list = dataclasses.field(default_factory=list)  # sentences: found, not Intendora's to touch
    unrecorded_port: int | None = None

    def quiet(self):
        """True when there is nothing at all to say: nothing found, nothing left in place."""
        return self.nothing() and not self.strangers and not self.left_alone

    def nothing(self):
        return not (
            self.items
            or self.var_items
            or self.processes
            or self.service
            or self.files
            or self.claude
            or self.by_hand
            or self.unrecorded_port
        )


# ---------------------------------------------------------------------------------------------------------------- looking


def _size(path):
    if path.is_symlink() or not path.exists():
        return 0
    if path.is_file():
        return path.stat().st_size
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            with contextlib.suppress(OSError):
                total += os.lstat(os.path.join(root, name)).st_size
    return total


def human(size):
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1000 or unit == "GB":
            return f"{size} bytes" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1000
    return ""


def _unsafe(path):
    """A reason this folder must never be deleted from, or None: the home directory, a folder that holds it, a root."""
    real = path.resolve()
    home = pathlib.Path(os.path.expanduser("~")).resolve()
    if real == home or real in home.parents or len(real.parts) <= 1:
        return f"{real} is your home folder or a root, which is never Intendora's data folder."
    return None


def _relate_store(path):
    """True for a folder that is a Relate store (what every Intendora store is), not just a folder with that name."""
    return (path / "manifest.json").is_file() and (path / ".relate.lock").exists()


def _connection_file(path):
    """True for the file the guide writes: a JSON object that names its route and its apps."""
    try:
        body = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(body, dict) and "route" in body and "apps" in body


def _looks_like_intendoras(real):
    """A folder made before the marker existed: it holds a Relate store where Intendora keeps one, or the guide's own file."""
    stores = (real / "store", real / "demo-store", real / "demo" / "demo-store")
    return any(_relate_store(s) for s in stores) or _connection_file(real / "connection.json")


def _refusal(folder):
    unsafe = _unsafe(folder)
    if unsafe:
        return unsafe
    real = folder.resolve()
    if not real.exists():
        return None
    if not real.is_dir():
        return f"{real} is not a folder."
    if (real / home_mod.MARKER).is_file() or _looks_like_intendoras(real):
        return None
    return f"{real} is not Intendora's: it has no {home_mod.MARKER} file and no store or connection file of Intendora's. Nothing was touched."


def _count_squares(folder):
    """The squares in the grid of your own, or None when the store could not be read (it may be in use)."""
    from intendora import queries
    from intendora.store import open_store

    try:
        store = open_store(str(folder / "store"), read_only=True)
    except Exception:  # a held, newer or damaged store: it is then taken for a grid of your own
        return None
    try:
        return int(store.query(queries.COUNT_NODES)[0]["n"])
    except Exception:
        return None
    finally:
        store.close()


def _own_grid(real):
    """Why this data folder holds something of the person's own (a sentence), or None when it holds only what a demo made."""
    if (real / "store").is_dir():
        squares = _count_squares(real)
        if squares is None:
            return UNREADABLE
        if squares:
            return f"a grid of your own ({squares} squares)"
    for entry in real.iterdir():
        kept = entry.name.startswith("store.before-restore-") or (
            entry.name in ("backups", "exports") and entry.is_dir() and any(entry.iterdir())
        )
        if kept:
            return "backups or exports of a grid"
    return None


def _items(folder, names, prefixes=()):
    found = []
    for entry in sorted(folder.iterdir()):
        if entry.name in names or entry.name.startswith(prefixes):
            what = WHAT.get(entry.name, "the store put aside by a restore")
            found.append(Item(entry, what, _size(entry)))
    return found


def _processes(folders):
    """(the processes the records name that are alive, the folders of `demo --play` copies the records name)."""
    found, play = [], []
    for folder in folders:
        for body, _file in running.records(folder):
            verdict = running.verdict(body)
            if verdict != "gone":
                found.append(Process(body, verdict))
            copy = pathlib.Path(str(body.get("folder", "")))
            if body.get("kind") == "play" and _is_a_play_copy(copy):
                play.append(Item(copy, "the play copy of Doug's grid", _size(copy)))
    return found, play


def _is_a_play_copy(path):
    """True for the temporary folder `demo --play` makes: in the system's temporary folder, under its own name."""
    if not (path.name.startswith(demo.PLAY_PREFIX) and path.is_dir() and not path.is_symlink()):
        return False
    return path.resolve().parent == pathlib.Path(tempfile.gettempdir()).resolve()


def _is_ours(entry):
    """True for the entry `connect` writes: an address ending in /mcp, as a url or as an argument of the program that reaches it."""
    if not isinstance(entry, dict):
        return False
    texts = [entry.get("url"), entry.get("httpUrl"), *(entry.get("args") or [])]
    return any(isinstance(t, str) and t.rstrip("/").endswith("/mcp") for t in texts)


def _app_files():
    home = pathlib.Path(os.path.expanduser("~"))
    return (
        ("Claude Desktop", appconfig.claude_desktop_path()),
        ("Cursor", home / ".cursor" / "mcp.json"),
        ("Gemini CLI", home / ".gemini" / "settings.json"),
    )


def _look_at_apps(r):
    for label, path in _app_files():
        copies = sorted(path.parent.glob(f"{path.name}{BACKUP_MARK}*")) if path.parent.is_dir() else []
        state = None
        if path.is_file():
            try:
                found = appconfig.entry(path)
            except appconfig.NotPlainJson:
                found = None
                if "intendora" in path.read_text("utf-8", errors="replace"):
                    r.by_hand.append(
                        (
                            f"{label}: {path} is not plain JSON, so it was not touched",
                            'open it and delete its "intendora" entry yourself',
                        )
                    )
            state = None if found is None else ("ours" if _is_ours(found) else "foreign")
        if state or copies:
            r.files.append(AppFile(label, path, state or "none", copies))
    _look_at_claude_code(r)


def _loopback_mcp(entry):
    """True for an entry whose address is on this computer and ends in /mcp: what the demo's play line adds."""
    url = entry.get("url") if isinstance(entry, dict) else None
    return (
        isinstance(url, str)
        and url.rstrip("/").endswith("/mcp")
        and url.startswith(("http://127.0.0.1", "http://localhost"))
    )


def _quoted(text):
    return f'"{text}"' if sys.platform == "win32" else shlex.quote(str(text))


def _look_at_claude_code(r):
    path = pathlib.Path(os.path.expanduser("~")) / ".claude.json"
    try:
        doc = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(doc, dict):
        return
    scopes = [(None, doc.get("mcpServers"))] + [
        (project, body.get("mcpServers"))
        for project, body in (doc.get("projects") or {}).items()
        if isinstance(body, dict)
    ]
    for project, servers in scopes:
        if not isinstance(servers, dict):
            continue
        for name, recognised in ((appconfig.NAME, _is_ours), (DEMO_ENTRY, _loopback_mcp)):
            if name not in servers:
                continue
            if recognised(servers[name]) and (project is None or pathlib.Path(project).is_dir()):
                r.claude.append((name, project))
            elif recognised(servers[name]):
                r.by_hand.append(
                    (
                        f"Claude Code has the entry `{name}` for {project}, a folder that is not there any more",
                        f"cd {_quoted(project)} && claude mcp remove {name} --scope local (once that folder is there again)",
                    )
                )
            else:
                r.left_alone.append(
                    f"Claude Code's entry `{name}`{'' if project is None else f' for {project}'} is not one Intendora recognises"
                )


def look():
    """Everything Intendora put on this computer, as a `Report`. Reads, never changes."""
    folder = home_mod.data_home()
    r = Report(folder=folder, refusal=_refusal(folder))
    if r.refusal:
        return r
    real = folder.resolve()
    var = demo.var_folder()
    scan = [real]
    if real.is_dir():
        r.items = _items(real, DATA_ENTRIES, DATA_PREFIXES)
        known = {i.path.name for i in r.items}
        r.strangers = [e for e in sorted(real.iterdir()) if e.name not in known]
        r.own_grid = _own_grid(real)
    if var.exists() and not _inside(var, real):
        if _unsafe(var):
            r.by_hand.append(
                (
                    f"the demo folder {var} is a home folder or a root, so it was not touched",
                    "look inside it for demo-store and demo-store-images",
                )
            )
        else:
            r.var_folder, r.var_items = var, _items(var.resolve(), VAR_ENTRIES)
            scan.append(var.resolve())
    elif var.exists():
        scan.append(var.resolve())
    r.processes, play = _processes(scan)
    r.var_items += [i for i in play if i.path not in {v.path for v in r.var_items}]
    r.service = service.find()
    _look_at_apps(r)
    r.unrecorded_port = _unrecorded_port(real, {p.body.get("port") for p in r.processes})
    return r


def _inside(path, folder):
    return path.resolve() == folder or folder in path.resolve().parents


def _answering(folder):
    from intendora.cli.start import _running_service

    return _running_service(folder)


def _unrecorded_port(real, recorded):
    """The port of an Intendora that answers here but is in no record (a start of version 1.0.0, say), else None."""
    port = _answering(real) if real.is_dir() else None
    return None if port is None or port in recorded else port


# ---------------------------------------------------------------------------------------------------------------- saying


def _where_service(r):
    kind, path, ours, written_for = r.service
    if not ours:
        return None, f"{path} is named like Intendora's service but is not Intendora's: left alone."
    if written_for.resolve() != r.folder.resolve():
        return None, f"The service in {path} was made for another data folder ({written_for}): left alone."
    return (kind, path), None


def _show_running(r, say):
    say("\nRunning now:")
    for p in r.processes:
        body = p.body
        port = f", port {body['port']}" if body.get("port") else ""
        if p.verdict == "ours":
            say(f"  - process {body['pid']}: Intendora ({body.get('kind', 'start')}{port}). It will be stopped.")
        else:
            say(f"  - process {body['pid']}{port}: it cannot be shown to be Intendora's. It will not be touched.")
    if r.unrecorded_port:
        say(
            f"  - something answers on port {r.unrecorded_port} with no record Intendora keeps, so it cannot be stopped from here."
            " The folders will be kept until you stop it."
        )


def _show_apps(r, say):
    say("\nAI apps (Intendora's own entry only; every other line of each file stays):")
    for name, project in r.claude:
        where = "" if project is None else f" for the folder {project}"
        say(f"  - Claude Code: the entry `{name}`{where}, taken out by Claude Code itself.")
    for f in r.files:
        if f.state == "ours":
            say(f"  - {f.label}: the entry `intendora` in {f.path}.")
        elif f.state == "foreign":
            say(f"  - {f.label}: {f.path} has an entry named intendora that Intendora did not write (left alone).")
        for copy in f.copies:
            say(f"  - {f.label}: the copy Intendora made when it connected, {copy.name}, in {copy.parent}.")


def show(r, say):
    """Print what was found and what would be done."""
    if r.refusal:
        return
    if r.quiet():
        say("Nothing of Intendora was found on this computer.")
        return
    say("This is what Intendora put on this computer.")
    if r.processes or r.unrecorded_port:
        _show_running(r, say)
    if r.service:
        found, note = _where_service(r)
        say("\nThe service that starts Intendora again after a restart:")
        say(f"  - {found[0]}, {found[1]}. It will be stopped and deleted." if found else f"  - {note}")
    if r.files or r.claude:
        _show_apps(r, say)
    if r.items or r.var_items:
        say("\nFolders and files (deleted, with what is inside):")
        for item in [*r.items, *r.var_items]:
            say(f"  - {item.path}: {item.what}, {human(item.size)}")
    if r.strangers:
        say(f"\nNot Intendora's, so left where they are in {r.folder}: {', '.join(e.name for e in r.strangers)}.")
    for sentence in r.left_alone:
        say(f"\n{sentence}: left alone.")
    if r.by_hand:
        say("\nIntendora cannot do these for you; the line after each finishes it:")
        for what, line in r.by_hand:
            say(f"  - {what}: {line}")


# ---------------------------------------------------------------------------------------------------------------- doing


@dataclasses.dataclass
class Outcome:
    removed: list = dataclasses.field(default_factory=list)
    failed: list = dataclasses.field(default_factory=list)  # (what, the line that finishes it)
    notes: list = dataclasses.field(default_factory=list)  # (what, a line the person may want): not a failure
    held: bool = False  # a process that is Intendora's could not be stopped


def _delete(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _hand_delete(path):
    if sys.platform == "win32":
        return f'rmdir /s /q "{path}"' if path.is_dir() else f'del /f /q "{path}"'
    return f"rm -r {shlex.quote(str(path))}"


def _remove_service(r, out):
    if not r.service:
        return
    found, _note = _where_service(r)
    if not found:
        return
    if service.remove(lambda _text: None) == service.REMOVED:
        out.removed.append(f"the service ({found[1]})")
        if sys.platform == "linux" and service.linger_on(getpass.getuser()):
            out.notes.append(
                (
                    "your system keeps your services running after you log out (Intendora's questions turn that on when it is off, and keep no record of whether they did)",
                    "loginctl disable-linger",
                )
            )
    else:
        out.failed.append((f"the service in {found[1]}", "intendora service --remove"))


def _stop_processes(r, out):
    for p in r.processes:
        if p.verdict != "ours" or running.verdict(p.body) != "ours":
            continue
        if running.stop(p.body):
            out.removed.append(f"stopped process {p.body['pid']}")
        else:
            out.held = True
            stop = f"taskkill /PID {p.body['pid']} /F" if sys.platform == "win32" else f"kill {p.body['pid']}"
            out.failed.append((f"process {p.body['pid']} did not stop", stop))


def _remove_entries(r, out):
    """Take Intendora's entry out of each AI app. Returns True when every one went, so the copies made on the way can go too."""
    clean = True
    for name, project in r.claude:
        scope = "user" if project is None else "local"
        line = ("" if project is None else f"cd {_quoted(project)} && ") + f"claude mcp remove {name} --scope {scope}"
        exe = _claude_exe()
        if exe is None or _claude(exe, "mcp", "remove", name, "--scope", scope, cwd=project)[0] != 0:
            out.failed.append((f"Claude Code's entry `{name}`", line))
            clean = False
        else:
            out.removed.append(f"the entry `{name}` in Claude Code")
    made = []
    for f in r.files:
        if f.state != "ours":
            continue
        try:
            backup = appconfig.remove(f.path, only_if=_is_ours)
        except (appconfig.NotPlainJson, OSError) as e:
            out.failed.append((f"{f.label}'s entry ({e})", f'open {f.path} and delete its "intendora" entry'))
            clean = False
            continue
        if backup is not None:
            made.append(backup)
            out.removed.append(f"the entry in {f.label}")
    return clean, made


def _remove_items(r, out):
    top = [i for i in [*r.items, *r.var_items] if i.path.name != home_mod.MARKER]
    marker = [i for i in r.items if i.path.name == home_mod.MARKER]
    for item in [*top, *marker]:
        try:
            _delete(item.path)
        except OSError:
            out.failed.append((f"{item.path}", _hand_delete(item.path)))
        else:
            out.removed.append(f"{item.path} ({item.what}, {human(item.size)})")
    for empty in (r.folder, r.var_folder):
        if empty is not None and empty.is_dir() and (empty == r.folder or empty.name == "var"):
            with contextlib.suppress(OSError):  # something that is not Intendora's is in it: it stays
                empty.rmdir()


def execute(r):
    """Do it. Returns an `Outcome`."""
    out = Outcome()
    _remove_service(r, out)
    _stop_processes(r, out)
    clean, made = _remove_entries(r, out)
    left = _unrecorded_port(r.folder.resolve(), ()) if r.unrecorded_port else None
    if left:
        out.held = True
        out.failed.append(
            (
                f"something still answers on port {left}, and Intendora has no record of it to stop it by",
                "stop it with Control-C in the terminal it runs in (or `intendora service --remove` if it is the service), then run `intendora remove` again",
            )
        )
    if out.held:
        out.failed.append(
            (
                "the folders were kept, because Intendora is still running",
                "stop it, then run `intendora remove` again",
            )
        )
    else:
        _remove_items(r, out)
    if clean:
        for f in r.files:
            for copy in [*f.copies, *(c for c in made if c.parent == f.path.parent)]:
                try:
                    copy.unlink(missing_ok=True)
                except OSError:
                    out.failed.append((f"the copy {copy}", _hand_delete(copy)))
    return out


# ---------------------------------------------------------------------------------------------------------------- the package


def _package():
    """(how Intendora was run, the lines that drop the downloaded program). The program cannot delete itself while it runs."""
    here = pathlib.Path(__file__).resolve()
    if here.parent.parent.name == "src" and (here.parents[2] / "pyproject.toml").is_file():
        return "source", [
            f"Intendora was run from a copy of the source: delete that folder, {here.parents[2]}, and the environment uv made inside it goes too."
        ]
    prefix = pathlib.Path(sys.prefix).resolve()

    def under(argv):
        code, out, _ = _run(argv)
        found = out.strip().splitlines()[0] if code == 0 and out.strip() else ""
        return bool(found) and prefix.is_relative_to(pathlib.Path(found).resolve())

    if under(["uv", "tool", "dir"]):
        return "uv-tool", ["uv tool uninstall intendora"]
    if under(["uv", "cache", "dir"]):
        lines = ["uv cache clean intendora"]
        code, out, _ = _run(["uv", "tool", "list"])
        if code == 0 and any(line.startswith("intendora ") for line in out.splitlines()):
            lines.append("uv tool uninstall intendora")  # a service made from a `uvx` run installs it as a tool
        return "uvx", lines
    if "pipx" in prefix.parts:
        return "pipx", ["pipx uninstall intendora"]
    if importlib.util.find_spec("pip") is None:  # an environment made by uv has no pip
        return "pip", [f"uv pip uninstall --python {_quoted(sys.executable)} intendora"]
    return "pip", [f"{_quoted(sys.executable)} -m pip uninstall intendora"]


# ---------------------------------------------------------------------------------------------------------------- what stays


BROWSER = (
    "Your browser keeps the page's saved settings and its offline copy for the address 127.0.0.1; "
    "clear the site data for 127.0.0.1 in the browser's settings."
)
VSCODE = (
    "VS Code: Intendora only prints the block for a project's .vscode/mcp.json and never writes it. "
    'If you pasted it into a project, delete the "intendora" entry from that file.'
)
UV_STAYS = (
    "uv itself, the Python versions uv downloaded (`uv python dir` shows where) and the other packages uv downloaded "
    "for Intendora stay in uv's cache. `uv cache prune` removes unused cache entries and cached environments, and "
    "`uv cache clean` empties uv's whole cache, for all your projects."
)
UVX_ENVIRONMENT = (
    "The environment uvx made is disposable and, uv's documentation says, goes with a full `uv cache clean`."
)


def leftovers(how):
    """The sentences naming what `remove` does not take away, true for the way Intendora was run."""
    found = [VSCODE, BROWSER]
    if how in ("uvx", "uv-tool", "source"):
        found.append(UV_STAYS)
    if how == "uvx":
        found.append(UVX_ENVIRONMENT)
    return found
