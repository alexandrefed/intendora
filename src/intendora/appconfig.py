"""Adding Intendora to another program's settings without harming them.

One safe way to write a file that another program owns: resolve a symlink first, parse before touching anything, keep a dated copy
beside the file, change only Intendora's own entry, and replace the file in one step with its mode kept. `plan` says what `write` would do;
neither runs a program or asks a question.
"""

import contextlib
import dataclasses
import datetime
import json
import os
import pathlib
import select
import shutil
import stat
import sys
import tempfile

NEW_FILE_MODE = 0o600  # a file made here holds a token
NAME = "intendora"
WINDOWS_STORE_FOLDER = "Packages/Claude_*/LocalCache/Roaming/Claude/claude_desktop_config.json"


PRIVATE_MODE = 0o600  # the most any file that holds a token may keep: owner read and write, nobody else


class NotPlainJsonError(ValueError):
    """The file is not JSON a program can safely rewrite (comments, a trailing comma, or an unexpected shape)."""


NotPlainJson = NotPlainJsonError  # the name the callers and the tests use


@dataclasses.dataclass
class Plan:
    path: pathlib.Path  # the real file: a symlink is resolved to its target
    exists: bool
    replaces: bool  # an `intendora` entry is already there
    backup: pathlib.Path | None  # where the copy goes (only when the file exists)


def resolve(path):
    return pathlib.Path(os.path.realpath(path))


def stamp(now=None):
    moment = now or datetime.datetime.now(datetime.UTC)
    return moment.astimezone(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")


def backup_path(real, now=None):
    """The copy's name: dated to the second, and the next free one when that name is taken (two runs in one second keep both copies)."""
    base = f"{real.name}.before-intendora-{stamp(now)}"
    target, n = real.with_name(base), 1
    while target.exists():
        n += 1
        target = real.with_name(f"{base}-{n}")
    return target


def make_backup(real, now=None):
    """Copy `real` to its dated backup beside it; returns the backup's path.

    The copy keeps the original's mode only as far as it is private (`mode & 0o600`): a file that holds a token never has a readable twin.
    """
    target = backup_path(real, now)
    shutil.copy2(real, target)
    os.chmod(target, stat.S_IMODE(os.stat(real).st_mode) & PRIVATE_MODE)
    return target


def write_atomic(real, data, mode):
    """Write `data` (bytes) to `real` through a temporary file in the same folder, then replace; nothing is left on failure."""
    real.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=real.parent, prefix=f"{real.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(name, mode)
        os.replace(name, real)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(name)
        raise


def _read(real):
    """The parsed document of an existing file, or {} when there is none; NotPlainJson when it cannot be rewritten safely."""
    if not real.exists():
        return {}
    try:
        doc = json.loads(real.read_text("utf-8"))
    except ValueError as e:  # includes a decode error
        raise NotPlainJsonError(f"{real} is not plain JSON: {e}") from e
    if not isinstance(doc, dict):
        raise NotPlainJsonError(f"{real} does not hold a JSON object")
    return doc


def _merged(doc, snippet):
    (key, entries), *_ = snippet.items()
    servers = doc.get(key, {})
    if not isinstance(servers, dict):
        raise NotPlainJsonError(f"`{key}` is not an object")
    return {**doc, key: {**servers, NAME: entries[NAME]}}, NAME in servers


def plan(path, snippet, now=None):
    """What `write` would do with `path`; writes nothing. Raises NotPlainJson when the file cannot be rewritten safely."""
    real = resolve(path)
    doc = _read(real)
    _, replaces = _merged(doc, snippet)
    exists = real.exists()
    return Plan(real, exists, replaces, backup_path(real, now) if exists else None)


def write(path, snippet, now=None):
    """Add `snippet`'s `intendora` entry to the file at `path` (made when missing); returns what was done."""
    made = plan(path, snippet, now)
    merged, _ = _merged(_read(made.path), snippet)
    mode = stat.S_IMODE(made.path.stat().st_mode) & PRIVATE_MODE if made.exists else NEW_FILE_MODE
    if made.exists:
        make_backup(made.path, now)
    write_atomic(made.path, (json.dumps(merged, indent=2, ensure_ascii=False) + "\n").encode("utf-8"), mode)
    return made


def entry(path):
    """Intendora's own entry in the file at `path` (a dict), or None when there is no file or no entry. NotPlainJson when it cannot be read safely."""
    doc = _read(resolve(path))
    return next((v[NAME] for v in doc.values() if isinstance(v, dict) and NAME in v and _is_servers_key(doc, v)), None)


def remove(path, now=None, only_if=None):
    """Take Intendora's own entry out of the file at `path`, after a backup beside it; returns the backup's path, or None when there was no entry (nothing is touched then).

    `only_if(entry)` may refuse an entry that is not recognised as Intendora's: nothing is touched then either.
    """
    real = resolve(path)
    doc = _read(real)
    servers = next((v for v in doc.values() if isinstance(v, dict) and NAME in v and _is_servers_key(doc, v)), None)
    if servers is None or (only_if is not None and not only_if(servers[NAME])):
        return None
    mode = stat.S_IMODE(real.stat().st_mode) & PRIVATE_MODE
    backup = make_backup(real, now)
    del servers[NAME]
    write_atomic(real, (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8"), mode)
    return backup


def _is_servers_key(doc, value):
    return any(doc.get(k) is value for k in ("mcpServers", "servers"))


def claude_desktop_path():
    """Claude Desktop's own settings file on this platform (on Windows the Microsoft Store copy when that is the one installed)."""
    home = pathlib.Path(os.path.expanduser("~"))
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    if sys.platform == "win32":
        roaming = pathlib.Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "Claude"
        local = os.environ.get("LOCALAPPDATA")
        store = sorted(pathlib.Path(local).glob(WINDOWS_STORE_FOLDER)) if local and not roaming.is_dir() else []
        return (
            store[0] if store else roaming / "claude_desktop_config.json"
        )  # Claude from the Microsoft Store keeps its own copy
    return home / ".config" / "Claude" / "claude_desktop_config.json"


def claude_desktop_place(proc_version="/proc/version"):
    """'mac', 'windows', 'wsl' or 'linux'. WSL is where Intendora prints Claude Desktop's block and writes nothing; the guide writes the Windows file itself."""
    if sys.platform == "darwin":
        return "mac"
    if sys.platform == "win32":
        return "windows"
    if os.environ.get("WSL_DISTRO_NAME"):
        return "wsl"
    try:
        text = pathlib.Path(proc_version).read_text("utf-8", errors="replace")
    except OSError:
        return "linux"
    return "wsl" if "microsoft" in text.lower() else "linux"


def claude_desktop_windows_paths(environ=None):
    """(the roaming file, the Microsoft Store file) as text; a folder that is not found is named by its pattern."""
    env = os.environ if environ is None else environ
    appdata = env.get("APPDATA")
    roaming = (
        f"{appdata}/Claude/claude_desktop_config.json" if appdata else "%APPDATA%\\Claude\\claude_desktop_config.json"
    )
    local = env.get("LOCALAPPDATA")
    if local:
        found = sorted(pathlib.Path(local).glob(WINDOWS_STORE_FOLDER))
        if found:
            return roaming, str(found[0])
    store = "%LOCALAPPDATA%\\Packages\\Claude_<id>\\LocalCache\\Roaming\\Claude\\claude_desktop_config.json"
    return roaming, store


def read_line(prompt=""):
    """One line from the terminal, as `input` gives it, but Control-C always stops it.

    `input` blocks in a read; a Control-C that lands just after the prompt is written, before the read starts, is only noted by Python
    and the read then waits for a line that nobody is going to type. Here the wait is a poll, so the note is acted on within a moment.
    Without a terminal (or on Windows) it is `input`. End of input raises EOFError.
    """
    if os.name != "posix" or not sys.stdin.isatty():
        return input(prompt)
    sys.stdout.write(prompt)
    sys.stdout.flush()
    fd, data = sys.stdin.fileno(), b""
    while not data.endswith(b"\n"):
        if not select.select([fd], [], [], 0.25)[0]:
            continue
        chunk = os.read(fd, 1)
        if not chunk:
            if data:
                break
            raise EOFError
        data += chunk
    return data.decode("utf-8", errors="replace").rstrip("\r\n")


def ask_yes(question):
    """Ask a [Y/n] question on the terminal: Return alone is yes; anything but yes is no; no input is no."""
    try:
        answer = read_line(f"{question} ")
    except EOFError:
        return False
    return answer.strip().lower() in ("", "y", "yes")
