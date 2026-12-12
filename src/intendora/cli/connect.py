"""`connect`: what each AI app gets, where it is written, and how the earlier keys of an app end."""

import datetime
import json
import os
import pathlib
import shutil
import subprocess
import sys

import relate

from intendora import appconfig, client, schema
from intendora import guide_words as words
from intendora.cli.common import EXIT_LOCKED, EXIT_REFUSED, _fail
from intendora.cli.start import _public_base, _running_service
from intendora.ops import OpError
from intendora.ops import connections as connections_ops
from intendora.schema import StoreTooNew
from intendora.store import StoreLocked, open_store

APP_NAMES = {
    "claude-code": "Claude Code",
    "claude-desktop": "Claude Desktop",
    "cursor": "Cursor",
    "vscode": "VS Code",
    "gemini-cli": "Gemini CLI",
}


WEB_APPS = {"chatgpt": "ChatGPT", "claude-web": "Claude on the web", "other-web": "Another AI on the web"}


ALL_APPS = {**APP_NAMES, **WEB_APPS}


def _make_token(args, label):
    """(token, base address) of a new private token named after the app; an int is the exit code when it cannot be made.

    Asks the running service when there is one (it holds the store), else opens the store itself.
    """
    from intendora import home as home_mod
    from intendora.ops import Refused

    folder = home_mod.data_home()
    home_mod.private_data_folder(folder)
    running = _running_service(folder)
    if running is not None:
        url = f"http://127.0.0.1:{running}"
        for n in range(1, 100):
            name = label if n == 1 else f"{label} {n}"
            try:
                status, out = client.request(url, "POST", "/api/ops/connect_ai", {"name": name, "read_only": False})
            except client.NotAnswering:
                break
            if out.get("ok"):
                return out["result"]["token"], url
            if out.get("error", {}).get("rule") != "an_ai_name_is_already_used":
                return _fail(out)
    try:
        store = open_store(folder / "store")
    except StoreLocked:
        print(
            "Intendora is running and holds the store. Stop it (Control-C), run this again, then start it again.",
            file=sys.stderr,
        )
        return EXIT_LOCKED
    try:
        schema.ensure(store)
        out = None
        for n in range(1, 100):
            name = label if n == 1 else f"{label} {n}"
            try:
                out = connections_ops.connect_ai(store, {"name": name, "read_only": False}, actor="person", via="cli")
                break
            except Refused as e:
                if e.rule != "an_ai_name_is_already_used":
                    raise
    finally:
        store.close()
    return out["result"]["token"], f"http://127.0.0.1:{args.port}"


def _is_of_app(name, label):
    """True for a name this command gives (`Cursor`, `Cursor 2`, ...)."""
    return name == label or (name.startswith(f"{label} ") and name[len(label) + 1 :].isdigit())


def _earlier_connections(label):
    """The ids of the live connections `connect` made for this app before (never anything else), or [] when they cannot be read."""
    from intendora import home as home_mod

    folder = home_mod.data_home()
    running = _running_service(folder)
    rows = []
    try:
        if running is not None:
            status, out = client.request(f"http://127.0.0.1:{running}", "GET", "/api/connections")
            rows = out.get("connections", []) if out.get("ok") else []
        else:
            store = open_store(folder / "store")
            try:
                rows = connections_ops.list_connections(store)
            finally:
                store.close()
    except (client.NotAnswering, StoreLocked, OSError, relate.Error, StoreTooNew):
        return []
    return [
        r["id"] for r in rows if r.get("kind") == "token" and not r.get("revoked_at") and _is_of_app(r["name"], label)
    ]


def _revoke_connections(ids):
    """Disconnect these connections (the records stay); returns the ids that could not be ended, so the caller can say so."""
    from intendora import home as home_mod

    if not ids:
        return []
    folder = home_mod.data_home()
    running = _running_service(folder)
    ended = []
    try:
        if running is not None:
            for found in ids:
                status, out = client.request(
                    f"http://127.0.0.1:{running}", "POST", "/api/ops/revoke_ai", {"connection_id": found}
                )
                if status == 200 and out.get("ok") is not False:
                    ended.append(found)
        else:
            store = open_store(folder / "store")
            try:
                for found in ids:
                    try:
                        connections_ops.revoke_ai(store, {"connection_id": found}, actor="person", via="cli")
                        ended.append(found)
                    except OpError:
                        pass
            finally:
                store.close()
    except (client.NotAnswering, StoreLocked, OSError, relate.Error, StoreTooNew):
        pass  # whatever was not ended before this is reported below
    return [i for i in ids if i not in ended]


def _tell_unrevoked(left, app):
    """Say plainly that an old key of this app still works, and where to end it."""
    if left:
        print(words.OLD_KEY_STILL_WORKS.format(app=app, count=len(left)), file=sys.stderr)


class _NewConnection:
    """The token for one app: made only once the last question is answered; the app's earlier connections end once the new entry is in."""

    def __init__(self, args, app, npx=None, place=None):
        self.args, self.app, self.npx, self.place = args, app, npx, place
        self.label = APP_NAMES[app]
        self.earlier = []
        self.connected = False  # the entry is in the app's settings
        self.placeholder_on_no = False  # a No prints the block with the placeholder and makes no token (the guide)
        self.tokenless = False  # the entry carries no token at all (`connect --to`): there is no placeholder to explain

    def _document(self, url, token):
        return _app_snippet(self.app, url, token, npx=self.npx, place=self.place)[0]

    def planning(self):
        """A document with a placeholder token, for what does not need a real one (where it goes, whether it replaces)."""
        return self._document("http://127.0.0.1", words.TOKEN_PLACEHOLDER)

    def placeholder(self):
        """The same, with the address the service has: what is printed after a No to a replacement, when no token is made."""
        return self._document(_service_url(self.args), words.TOKEN_PLACEHOLDER)

    def made(self):
        """The document with a new token, or an exit code when it cannot be made."""
        self.earlier = _earlier_connections(self.label)
        made = _make_token(self.args, self.label)
        return made if isinstance(made, int) else self._document(made[1], made[0])

    def retire_earlier(self):
        _tell_unrevoked(_revoke_connections(self.earlier), self.label)


def _service_url(args):
    from intendora import home as home_mod

    running = _running_service(home_mod.data_home())
    return f"http://127.0.0.1:{running if running is not None else args.port}"


MCP_REMOTE = "mcp-remote@0.16.6"  # pinned: npx must never fetch whatever version is newest when Claude Desktop starts


def _desktop_entry(mcp, token, npx, place):
    """Claude Desktop's entry: it reaches Intendora through `mcp-remote`, started by npx.

    The app is started from the Dock with a short PATH, so the command is the absolute npx that was found, with the PATH node needs.
    On Windows (and in WSL, for the Windows app) npx is a script: it is run through cmd.
    """
    # mcp-remote's own form: the header's value is read from the environment, so the token is not in a process listing
    args = ["-y", MCP_REMOTE, mcp, "--allow-http", "--header", "Authorization:${AUTH_HEADER}"]
    env = {"AUTH_HEADER": f"Bearer {token}"}
    if place in ("windows", "wsl"):
        return {"command": "cmd", "args": ["/c", "npx", *args], "env": env}
    if not npx:
        return {"command": "npx", "args": args, "env": env}
    return {"command": npx, "args": args, "env": {"PATH": f"{os.path.dirname(npx)}:/usr/bin:/bin", **env}}


def _app_snippet(app, url, token, npx=None, place=None):
    """(JSON-able document, where it goes) for an app's own settings."""
    bearer = {"Authorization": f"Bearer {token}"}
    mcp = f"{url}/mcp"
    if app == "cursor":
        return {"mcpServers": {"intendora": {"url": mcp, "headers": bearer}}}, "~/.cursor/mcp.json"
    if app == "vscode":
        return {"servers": {"intendora": {"type": "http", "url": mcp, "headers": bearer}}}, ".vscode/mcp.json"
    if app == "gemini-cli":
        return {"mcpServers": {"intendora": {"httpUrl": mcp, "headers": bearer}}}, "~/.gemini/settings.json"
    return {"mcpServers": {"intendora": _desktop_entry(mcp, token, npx, place)}}, "claude_desktop_config.json"


def _remote_snippet(app, address, npx=None, place=None):
    """(JSON-able document, where it goes) for an app that reaches an Intendora running elsewhere. No token: the app signs in at the address."""
    mcp = f"{address}/mcp"
    if app == "cursor":
        return {"mcpServers": {"intendora": {"url": mcp}}}, "~/.cursor/mcp.json"
    if app == "vscode":
        return {"servers": {"intendora": {"type": "http", "url": mcp}}}, ".vscode/mcp.json"
    if app == "gemini-cli":
        return {"mcpServers": {"intendora": {"httpUrl": mcp}}}, "~/.gemini/settings.json"
    args = ["-y", MCP_REMOTE, mcp]
    if place in ("windows", "wsl"):
        entry = {"command": "cmd", "args": ["/c", "npx", *args]}
    else:
        entry = {"command": npx, "args": args, "env": {"PATH": f"{os.path.dirname(npx)}:/usr/bin:/bin"}}
    return {"mcpServers": {"intendora": entry}}, "claude_desktop_config.json"


def _app_file(app, where):
    """The file Intendora writes for `app`, or None when it only prints (VS Code's settings are per project)."""
    if app == "claude-desktop":
        return appconfig.claude_desktop_path()
    if app == "vscode":
        return None
    return pathlib.Path(os.path.expanduser(where))


def _interactive():
    return sys.stdin.isatty() and sys.stdout.isatty()


def _hint(text, interactive):
    """Words around a printed block: on the screen with a person, on stderr when the block is piped on."""
    print(text, file=sys.stdout if interactive else sys.stderr, flush=True)


def _print_block(app, doc, where, interactive):
    print(json.dumps(doc, indent=2))
    if not interactive:
        print(
            f"Add that to {where} (merge it with what is there), then restart {APP_NAMES[app]}. The token is shown only now.",
            file=sys.stderr,
        )


def _say_changed(*lines):
    print(words.CHANGED_HEAD)
    for line in lines:
        print(f"  {line}")


def _decline(label, made, doc, placeholder, changes):
    """After a No: nothing is written; the block to add by hand, and what was changed (nothing)."""
    print(words.W_DECLINED.format(path=made.path, app=label))
    print(json.dumps(doc, indent=2))
    if placeholder:
        print(words.W_PLACEHOLDER)
    changes.append(words.CHANGED_NOTHING.format(path=made.path))
    return 0


def _not_plain_json(path, label, conn, yes):
    """A file that cannot be rewritten safely: the block to add by hand; a script that asked for the write (--yes) is told it failed."""
    doc = conn.made()
    if isinstance(doc, int):
        return doc
    print(words.W_NOT_JSON.format(path=path, app=label), file=sys.stderr if yes else sys.stdout)
    print(json.dumps(doc, indent=2))
    return 2 if yes else 0


def _write_app_file(conn, path, yes, interactive, changes):
    """Add Intendora to the app's own file after one yes; the token goes into that file and nowhere else. Returns the exit code.

    The lines for "What Intendora changed" are added to `changes` (the caller prints the block); `conn.connected` says the entry was written.

    The token is made after the last question, never before; a No to a replacement makes none.
    """
    app, label, now = conn.app, conn.label, datetime.datetime.now(datetime.UTC)
    try:
        made = appconfig.plan(path, conn.planning(), now)
    except appconfig.NotPlainJson:
        return _not_plain_json(path, label, conn, yes)
    if app == "claude-desktop":
        _hint(words.W_QUIT_FIRST, interactive)
    if not yes and not _consent_to_write(made):
        placeholder = (made.replaces or conn.placeholder_on_no) and not conn.tokenless
        doc = conn.placeholder() if placeholder else conn.made()
        return doc if isinstance(doc, int) else _decline(label, made, doc, placeholder, changes)
    doc = conn.made()
    if isinstance(doc, int):
        return doc
    try:
        appconfig.write(path, doc, now)
    except OSError as e:
        print(f"Could not write {made.path}: {e.strerror or e}. Add this to it yourself:", file=sys.stderr)
        print(json.dumps(doc, indent=2))
        return 1
    if made.replaces:
        conn.retire_earlier()
    print(words.W_DONE.format(app=label))
    print(words.RESTART[app])
    changes.append(_app_file_line(made))
    conn.connected = True
    return 0


def _app_file_line(made):
    """The line of "What Intendora changed" for a config file that was just written."""
    if made.exists:
        return words.CHANGED_APP_FILE.format(path=made.path, backup=made.backup)
    return words.CHANGED_APP_FILE_NEW.format(path=made.path)


def _consent_to_write(made):
    """The one question before a write; True on a yes."""
    if made.replaces:
        print(words.W_REPLACES)
    if made.exists:
        return appconfig.ask_yes(words.W_CONSENT.format(path=made.path, backup=made.backup))
    return appconfig.ask_yes(words.W_CONSENT_NEW.format(path=made.path))


def _claude_code_line(url, token, scoped=False):
    scope = " --scope user" if scoped else ""
    return f'claude mcp add --transport http{scope} intendora {url}/mcp --header "Authorization: Bearer {token}"'


def _claude(exe, *args, cwd=None):
    """Run `claude <args>` as an argument list (no shell, no terminal input: Claude Code fails on a tty as stdin); (exit code, first line of stderr)."""
    try:
        done = subprocess.run(
            [exe, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, cwd=cwd
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    first = done.stderr.strip().splitlines()
    return done.returncode, first[0] if first else ""


def _claude_code_add(exe, url, token):
    header = f"Authorization: Bearer {token}"
    return _claude(
        exe, "mcp", "add", "--transport", "http", "--scope", "user", "intendora", f"{url}/mcp", "--header", header
    )


def _print_claude_line(args, scoped=False, placeholder=False):
    """The line to paste, with a token made now (after the last question), or a placeholder when none is to be made."""
    if placeholder:
        print(_claude_code_line(_service_url(args), words.TOKEN_PLACEHOLDER, scoped))
        return 0
    made = _make_token(args, APP_NAMES["claude-code"])
    if isinstance(made, int):
        return made
    print(_claude_code_line(made[1], made[0], scoped))
    return 0


def _declined_claude_code(args, replacing):
    """After a No: nothing was changed; the line to paste carries the scope the question named."""
    print(words.CC_DECLINED)
    code = _print_claude_line(args, scoped=True, placeholder=replacing)
    if replacing:
        print(words.W_PLACEHOLDER)
    return code


def _add_to_claude_code(args, exe, replacing, changes):
    """Run `claude mcp add` (after `mcp remove` of the server of this name); the earlier connections of Claude Code end when it worked."""
    earlier = _earlier_connections(APP_NAMES["claude-code"])
    made = _make_token(args, APP_NAMES["claude-code"])
    if isinstance(made, int):
        return made
    token, url = made
    if replacing:
        _claude(exe, "mcp", "remove", "intendora", "--scope", "user")
    code, reason = _claude_code_add(exe, url, token)
    if code != 0:
        print(words.CC_FAILED.format(reason=reason or f"exit {code}"))
        print(_claude_code_line(url, token, scoped=True))
        return 1
    if replacing:
        _tell_unrevoked(_revoke_connections(earlier), APP_NAMES["claude-code"])
    print(words.W_DONE.format(app=APP_NAMES["claude-code"]))
    print(words.RESTART["claude-code"])
    changes.append(words.CHANGED_CLAUDE_CODE)
    return 0


def _connect_claude_code(args, interactive, changes):
    """Run `claude mcp add` after one yes (and a second when a server of this name is there); else print today's line."""
    yes, exe = args.yes, shutil.which("claude")
    if exe is None or not (yes or interactive):
        code = _print_claude_line(args)
        print("Paste that line into a terminal, once. The token is shown only now.", file=sys.stderr)
        return code
    if not yes and not appconfig.ask_yes(words.CC_CONSENT):
        return _declined_claude_code(args, replacing=False)
    replacing = _claude(exe, "mcp", "get", "intendora")[0] == 0
    if replacing and not yes and not appconfig.ask_yes(words.CC_REPLACE):
        return _declined_claude_code(args, replacing=True)
    return _add_to_claude_code(args, exe, replacing, changes)


def _find_node(args, interactive):
    """(npx path or None, an exit code or None) for Claude Desktop, which reaches Intendora through npx."""
    if appconfig.claude_desktop_place() in ("windows", "wsl"):
        return None, None
    npx = shutil.which("npx")
    if npx or not (interactive or args.yes):
        return npx, None
    if interactive and not args.yes and appconfig.ask_yes(words.NEED_NODE):
        args.app = "claude-web"
        from intendora import share as share_mod

        return None, share_mod.connect_web(args)
    print(words.NEED_NODE_NO, file=sys.stderr if args.yes else sys.stdout)
    return None, 2 if args.yes else 0


def _print_windows(app, doc, interactive):
    """An app that lives on the Windows side (Claude Desktop on Windows or in WSL, Cursor in WSL): the block, nothing written."""
    if app == "cursor":
        _hint(words.W_CURSOR_WSL_PRINT, interactive)
    else:
        appdata, store = appconfig.claude_desktop_windows_paths()
        template = words.W_WSL_PRINT if appconfig.claude_desktop_place() == "wsl" else words.W_WINDOWS_PRINT
        _hint(template.format(appdata_path=appdata, store_path=store), interactive)
    print(json.dumps(doc, indent=2))


def _on_the_windows_side(app, place):
    """True where the app reads a file that this computer's Intendora does not reach."""
    return (app == "claude-desktop" and place in ("windows", "wsl")) or (app == "cursor" and place == "wsl")


def _connect_local(args):
    """`connect <app>` for an app on this computer."""
    from intendora import guide

    app, interactive, changes = args.app, _interactive(), []
    npx = place = None
    if app in ("claude-desktop", "cursor"):
        place = appconfig.claude_desktop_place()
    if app == "claude-desktop":
        npx, stop = _find_node(args, interactive)
        if stop is not None:
            return stop
    args.port = guide.remembered_port(args.port)  # the apps' settings name the port the guide remembered
    if app == "claude-code":
        code = _connect_claude_code(args, interactive, changes)
        connected = words.CHANGED_CLAUDE_CODE in changes
    else:
        code, connected = _connect_app_file(args, app, npx, place, changes)
    if connected:
        guide.add_app(app, changes)
    if changes:
        _say_changed(*changes)
    return code


def _connect_app_file(args, app, npx, place, changes):
    """(exit code, connected) for an app whose settings are a file: written after a yes, or printed."""
    interactive = _interactive()
    conn = _NewConnection(args, app, npx, place)
    where = _app_snippet(app, "", "", npx=npx, place=place)[1]
    path = _app_file(app, where)
    if path is not None and not _on_the_windows_side(app, place) and (args.yes or interactive):
        code = _write_app_file(conn, path, args.yes, interactive, changes)
        return code, conn.connected
    doc = conn.made()
    if isinstance(doc, int):
        return doc, False
    if _on_the_windows_side(app, place):
        _print_windows(app, doc, interactive)
    elif path is None and interactive:
        _hint(words.W_VSCODE, True)
        print(json.dumps(doc, indent=2))
    else:
        _print_block(app, doc, where, interactive)
    return 0, False


class _RemoteConnection(_NewConnection):
    """The entry of an app that reaches an Intendora running elsewhere: the address only, never a token, and no store is touched."""

    def __init__(self, args, app, address, npx=None, place=None):
        super().__init__(args, app, npx, place)
        self.address = address
        self.tokenless = True

    def _document(self, _url, _token):
        return _remote_snippet(self.app, self.address, self.npx, self.place)[0]

    def made(self):
        return self._document("", "")

    def retire_earlier(self):
        """Nothing to end: no token was made here."""


def _to_checks(address):
    """An exit code when the address cannot be used from this computer (nothing is written, nothing is asked), else None.

    A `.ts.net` address needs Tailscale running here and is decided first, so the request's failure is never blamed for it.
    """
    from urllib.parse import urlsplit

    from intendora import share as share_mod

    if urlsplit(address).hostname.endswith(".ts.net") and not share_mod.read_tailscale(check_operator=False)["ready"]:
        print(words.TO_NOT_TAILNET.format(address=address), file=sys.stderr)
        return EXIT_REFUSED
    if not share_mod.address_answers(address):
        print(words.TO_NO_ANSWER.format(address=address), file=sys.stderr)
        return EXIT_REFUSED
    return None


def _to_claude_code(args, address, interactive, changes):
    """`claude mcp add` with the address and no header, after one yes (or --yes); the line is printed when there is no `claude` here."""
    exe = shutil.which("claude")
    line = f"claude mcp add --transport http --scope user intendora {address}/mcp"
    if exe is None or not (args.yes or interactive):
        print(line)
        print(words.TO_CLAUDE_CODE_AUTH)
        return 0
    if not args.yes and not appconfig.ask_yes(words.CC_CONSENT):
        print(words.CC_DECLINED)
        print(line)
        return 0
    replacing = _claude(exe, "mcp", "get", "intendora")[0] == 0
    if replacing and not args.yes and not appconfig.ask_yes(words.CC_REPLACE):
        print(words.CC_DECLINED)
        print(line)
        return 0
    if replacing:
        _claude(exe, "mcp", "remove", "intendora", "--scope", "user")
    code, reason = _claude(exe, "mcp", "add", "--transport", "http", "--scope", "user", "intendora", f"{address}/mcp")
    if code != 0:
        print(words.CC_FAILED.format(reason=reason or f"exit {code}"))
        print(line)
        return 1
    print(words.W_DONE.format(app=APP_NAMES["claude-code"]))
    print(words.RESTART["claude-code"])
    print(words.TO_CLAUDE_CODE_AUTH)
    changes.append(words.CHANGED_CLAUDE_CODE)
    return 0


def _to_print_only(conn, place, interactive):
    """VS Code (its settings are per project) and an app on the Windows side: the block is printed, nothing is written."""
    doc = conn.made()
    if _on_the_windows_side(conn.app, place):
        _print_windows(conn.app, doc, interactive)
    else:
        _hint(words.W_VSCODE, interactive)
        print(json.dumps(doc, indent=2))
    return 0


def _connect_to(args):
    """`connect <app> --to <address>`, run on the person's own computer: the app's settings for an Intendora that runs elsewhere."""
    app = args.app
    if app not in APP_NAMES:
        print("--to is for an app on this computer: " + ", ".join(APP_NAMES) + ".", file=sys.stderr)
        return EXIT_REFUSED
    from intendora.ops import Invalid

    try:
        address = _public_base(args.to)
    except Invalid as e:
        print(f"{e.rule}: {e.message}", file=sys.stderr)
        return EXIT_REFUSED
    stop = _to_checks(address)
    if stop is not None:
        return stop
    interactive, changes = _interactive(), []
    place = appconfig.claude_desktop_place() if app in ("claude-desktop", "cursor") else None
    npx = None
    if app == "claude-desktop" and place not in ("windows", "wsl"):
        npx = shutil.which("npx")
        if npx is None:
            print(words.NEED_NODE_NO, file=sys.stderr)
            return EXIT_REFUSED
    if app == "claude-code":
        code = _to_claude_code(args, address, interactive, changes)
    else:
        code = _to_app_file(args, address, npx, place, interactive, changes)
    if changes:
        _say_changed(*changes)
    return code


def _to_app_file(args, address, npx, place, interactive, changes):
    """The app's settings file with the address in it (after one yes, or --yes); printed where the file is not ours to write."""
    conn = _RemoteConnection(args, args.app, address, npx, place)
    where = _remote_snippet(args.app, address, npx, place)[1]
    path = _app_file(args.app, where)
    if path is None or _on_the_windows_side(args.app, place) or not (args.yes or interactive):
        return _to_print_only(conn, place, interactive)
    return _write_app_file(conn, path, args.yes, interactive, changes)


def _remove_claude_code():
    exe = shutil.which("claude")
    if exe is None:
        print(words.REMOVE_NOT_THERE.format(where="Claude Code (`claude` was not found)"))
        return 0
    if _claude(exe, "mcp", "get", "intendora")[0] != 0:
        print(words.REMOVE_NOT_THERE.format(where="Claude Code"))
        return 0
    code, reason = _claude(exe, "mcp", "remove", "intendora", "--scope", "user")
    if code != 0:
        print(words.REMOVE_FAILED.format(reason=reason or f"exit {code}"), file=sys.stderr)
        return 1
    print(words.REMOVE_DONE_CLAUDE_CODE)
    return 0


def _connect_remove(args):
    """`connect <app> --remove`: only Intendora's own entry goes, from the file the app reads, after a copy beside it."""
    if args.app == "claude-code":
        return _remove_claude_code()
    path = _app_file(args.app, _app_snippet(args.app, "", "")[1])
    if path is None:
        print(words.REMOVE_NOT_THERE.format(where="VS Code's settings, which Intendora never writes"))
        return 0
    try:
        backup = appconfig.remove(path)
    except appconfig.NotPlainJson as e:
        return _refuse(f"{e}. Nothing was changed.")
    if backup is None:
        print(words.REMOVE_NOT_THERE.format(where=path))
    else:
        print(words.REMOVE_DONE.format(path=path, backup=backup))
    return 0


def _refuse(text):
    print(text, file=sys.stderr)
    return EXIT_REFUSED


def connect_command(args):
    """`connect --list`, or `connect <app>`: connect the app (after one yes), or print what to add where.

    Without a terminal (and without --yes) it prints the app's own form on stdout and hints on stderr, as it always did; the token never reaches stderr.
    """
    from intendora import share as share_mod

    if args.check:
        from intendora.cli.check import check_command

        return check_command()
    if args.reset:
        return share_mod.connect_web(args)
    if args.to:
        return (
            _connect_to(args)
            if args.app
            else _refuse("--to names an address for an app: `connect <app> --to <address>`.")
        )
    if not args.app and not args.list and _interactive():
        from intendora import guide

        return guide.run(redo=True)
    if args.list or not args.app:
        for key, label in ALL_APPS.items():
            print(f"{key}\t{label}")
        return 0
    if args.app not in ALL_APPS:
        print(f"Unknown app '{args.app}'. Known apps: {', '.join(ALL_APPS)}.", file=sys.stderr)
        return 2
    if args.remove:
        return _refuse("--remove is for an app on this computer.") if args.app in WEB_APPS else _connect_remove(args)
    if args.app in WEB_APPS:
        return share_mod.connect_web(args)
    return _connect_local(args)
