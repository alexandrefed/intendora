"""The `intendora` command. A door: it parses arguments, calls the operations and turns the outcome into an exit code.

Exit codes (architecture 8.1): 0 done; 2 the file or the request is refused; 5 the store is held by another process.
"""

import argparse
import json
import os
import pathlib
import sys

import relate

from intendora import client, gridfile, loader, model, schema
from intendora.ops import OpError, ids, record, reflect
from intendora.ops import connections as connections_ops
from intendora.ops import backup as backup_ops
from intendora.ops import day as day_ops
from intendora.ops.events import NothingMatched
from intendora.ops.result import EXIT, error_body
from intendora.schema import StoreTooNew
from intendora.store import StoreLocked, open_store

EXIT_REFUSED = 2
EXIT_LOCKED = 5


def _print_problems(path, problems):
    print(
        f"{path}: the file is not valid ({len(problems)} problem{'s' if len(problems) != 1 else ''})", file=sys.stderr
    )
    for p in problems:
        print(f"  {p['path'] or '(file)'}  {p['rule']}  {p['message']}", file=sys.stderr)


def _read_valid(path):
    """The parsed file, or None after printing why it is refused."""
    try:
        data = gridfile.load_json(path)
    except OSError as e:
        print(f"{path}: cannot read the file ({e.strerror or e})", file=sys.stderr)
        return None
    except gridfile.GridFileInvalid as e:
        _print_problems(path, e.problems)
        return None
    problems = gridfile.validate(data)
    if problems:
        _print_problems(path, problems)
        return None
    return data


def check(args):
    if _read_valid(args.file) is None:
        return EXIT_REFUSED
    print(f"{args.file}: valid")
    return 0


def _actor(args, guarded=True):
    """Who acts: the person, or the agent named by `--agent` or INTENDORA_AGENT. Returns (actor, None) or (None, error).

    A Claude session (CLAUDECODE set and not empty) must name its agent, or say with `--as-person` that the words are the
    person's own. `guarded=False` leaves that rule out (a command that writes none of his data).
    """
    name = args.agent if args.agent is not None else os.environ.get("INTENDORA_AGENT") or None
    as_person = getattr(args, "as_person", False)
    if as_person and name is not None:
        return None, (
            "as_person_and_an_agent_cannot_both_be_given: --as-person says the words are the person's own, "
            "and an agent name says they are the agent's. Give one."
        )
    if name is None:
        if guarded and not as_person and os.environ.get("CLAUDECODE"):
            return None, (
                "a_claude_session_names_its_agent: this command acts on the person's data, and a Claude session "
                "must say which agent it is. Add --agent <name> (or set INTENDORA_AGENT), or --as-person if these "
                "are the person's own words."
            )
        return "person", None
    if not model.AGENT_NAME_FORM.match(name):
        return None, f"an_agent_name_is_lowercase_letters_digits_and_dashes: '{name}' is not a usable agent name."
    return f"agent:{name}", None


def load(args):
    actor, bad_name = _actor(args)
    if bad_name:
        print(bad_name, file=sys.stderr)
        return EXIT_REFUSED
    data = _read_valid(args.file)  # the whole file is checked before the store is touched
    if data is None:
        return EXIT_REFUSED
    try:
        store = open_store(args.store)
    except StoreLocked:
        print(
            "The service is using this store. Stop it first, then run this again.",
            file=sys.stderr,
        )
        return EXIT_LOCKED
    except (relate.Error, OSError) as e:
        print(f"Cannot open {args.store} as a store: {e}", file=sys.stderr)
        return EXIT_REFUSED
    try:
        result = loader.load_grid(store, data, retire_missing=args.retire_missing, actor=actor)
    except gridfile.GridFileInvalid as e:
        _print_problems(args.file, e.problems)
        return EXIT_REFUSED
    except StoreTooNew as e:
        print(str(e), file=sys.stderr)
        return EXIT_REFUSED
    except (relate.Error, NothingMatched) as e:
        print(f"{args.file}: the store refused the file and nothing was written: {e}", file=sys.stderr)
        return EXIT_REFUSED
    finally:
        store.close()
    if not result.changed:
        print(f"Nothing changed in {args.store}: 0 nodes, 0 links, 0 events written.")
    else:
        print(
            f"Loaded {args.file} into {args.store}: {result.nodes} nodes, {result.links} links, {result.events} events written."
        )
    return 0


# ---------------------------------------------------------------- the day-to-day commands (AD-16)
def _report(body):
    """Print a refusal as `rule: message` on stderr and return its exit code."""
    err = body["error"]
    text = f"{err['rule']}: {err['message']}"
    if err.get("fix"):
        text += f" {err['fix']}"
    print(text, file=sys.stderr)
    return EXIT.get(err["code"], EXIT["internal"])


def _not_answering(url, why):
    print(
        f"the_service_is_not_answering: nothing answered at {url} ({why}). Start it with `intendora serve`, "
        "or name a store folder with --store.",
        file=sys.stderr,
    )
    return EXIT["unreachable"]


def _open_for_commands(args):
    """The store opened in-process when --store names one nobody holds, else None (go through the service)."""
    if not args.store:
        return None
    try:
        store = open_store(args.store)
    except StoreLocked:
        return None
    try:
        schema.ensure(store)
    except BaseException:
        store.close()
        raise
    return store


def _run_command(args, actor, operation, body=None, read_path=None):
    """Run one command in-process or through the service. Returns (exit code, the success body or None)."""
    store = _open_for_commands(args)
    try:
        if store is not None:
            try:
                if read_path is not None:
                    return 0, {"ok": True, **read_path(store)}
                return 0, operation(store, body, actor=actor, via="cli")
            except Exception as exc:
                return _report(error_body(exc)), None
        url = args.url or os.environ.get("INTENDORA_URL") or client.DEFAULT_URL
        agent = actor.split(":", 1)[1] if actor.startswith("agent:") else None
        try:
            if read_path is not None:
                status, out = client.request(url, "GET", read_path.url_path, agent=agent)
            else:
                status, out = client.request(url, "POST", "/api/ops/" + operation.__name__, body, agent=agent)
        except client.NotAnswering as e:
            return _not_answering(url, e), None
        return (0, out) if out.get("ok") else (_report(out), None)
    finally:
        if store is not None:
            store.close()


class _Read:
    """A read that works in-process (called with the store) and through the service (its URL path)."""

    def __init__(self, fn, url_path):
        self.fn, self.url_path = fn, url_path

    def __call__(self, store):
        return self.fn(store)


def _agent_or_stop(args, guarded=True):
    actor, bad_name = _actor(args, guarded)
    if bad_name:
        print(bad_name, file=sys.stderr)
    return actor


def _show(args, body, line):
    print(json.dumps(body, default=str) if args.json else line)
    return 0


def today(args):
    actor = _agent_or_stop(args)
    if actor is None:
        return EXIT_REFUSED
    date_text = args.date
    path = "/api/day" + (f"?date={date_text}" if date_text else "")

    def read(store):
        return day_ops.read_day(store, actor=actor, via="cli", day=date_text)

    code, body = _run_command(args, actor, None, read_path=_Read(read, path))
    if code:
        return code
    due = [n for n in body["nodes"] if n["target"] > 0 and n["type"] in ("habit", "quest", "step")]
    lines = [f"Day {body['day']}: {sum(1 for n in due if n['level'] >= 1)} of {len(due)} squares done"]
    lines += [f"  {n['title']}: {n['badge']}" for n in due]
    return _show(args, body, "\n".join(lines))


def done(args):
    actor = _agent_or_stop(args)
    if actor is None:
        return EXIT_REFUSED
    body = {"kind": "done", "node_id": args.node_id, "idempotency_key": ids.idempotency_key("cli")}
    for field, value in (("time_slot", args.time_slot), ("note", args.note)):
        if value is not None:
            body[field] = value
    if args.yesterday:
        body["done_yesterday"] = True
    code, out = _run_command(args, actor, record.record_event, body)
    if code:
        return code
    event = out["events"][0]
    when = " for yesterday" if args.yesterday else ""
    waits = " It waits for acknowledgement." if actor.startswith("agent:") else ""
    return _show(args, out, f"Recorded done{when} on {args.node_id} (event {event['id']}).{waits}")


def undo(args):
    actor = _agent_or_stop(args)
    if actor is None:
        return EXIT_REFUSED
    body = {"event_id": args.event_id, "idempotency_key": ids.idempotency_key("cli")}
    code, out = _run_command(args, actor, record.reverse_event, body)
    if code:
        return code
    return _show(args, out, f"Undone: event {args.event_id}.")


def reflect_command(args):
    actor = _agent_or_stop(args)
    if actor is None:
        return EXIT_REFUSED
    body = {"idempotency_key": ids.idempotency_key("cli")}
    for field, value in (("sleep", args.sleep), ("went_well", args.went_well), ("differently", args.differently)):
        if value is not None:
            body[field] = value
    code, out = _run_command(args, actor, reflect.save_reflection, body)
    if code:
        return code
    line = "Saved the morning lines." if out["events"] else "Nothing to save."
    return _show(args, out, line)


# ---------------------------------------------------------------- backup, restore and export (AD-14, FR-39)
HELD_TEXT = "The service is using this store. Stop it first, then run this again."


def _fail(body):
    """Print a refusal and return its exit code; a service that is up but cannot do it is a refusal (2), not a crash."""
    code = _report(body)
    return EXIT_REFUSED if body["error"]["code"] == "unavailable" else code


def _through_the_service(args, actor, method, path, body=None):
    """(exit code, parsed body) of one request to the running service."""
    url = args.url or os.environ.get("INTENDORA_URL") or client.DEFAULT_URL
    agent = actor.split(":", 1)[1] if actor.startswith("agent:") else None
    try:
        status, out = client.request(url, method, path, body, agent=agent)
    except client.NotAnswering as e:
        return _not_answering(url, e), None
    return (0, out) if out.get("ok") else (_fail(out), None)


def backup_command(args):
    actor = _agent_or_stop(args, guarded=False)  # a backup writes none of his words
    if actor is None:
        return EXIT_REFUSED
    if args.keep is not None and args.keep < 1:
        print("keep_is_a_whole_number_of_one_or_more: keep is a whole number, 1 or more.", file=sys.stderr)
        return EXIT_REFUSED
    store = _open_for_commands(args)
    try:
        if store is not None:
            dest = args.backup_dir or pathlib.Path(args.store).absolute().parent / "backups"
            try:
                out = backup_ops.backup(store, dest, keep=args.keep or backup_ops.DEFAULT_KEEP, label=args.label)
            except Exception as exc:
                return _fail(error_body(exc))
        else:
            if args.backup_dir:
                print(
                    "the_running_service_keeps_its_own_backup_folder: the service was started with its own backup "
                    "folder; name it with `intendora serve --backup-dir`, not here.",
                    file=sys.stderr,
                )
                return EXIT_REFUSED
            body = {k: v for k, v in (("label", args.label), ("keep", args.keep)) if v is not None}
            code, out = _through_the_service(args, actor, "POST", "/api/backup", body)
            if code:
                return code
    finally:
        if store is not None:
            store.close()
    return _show(args, out, f"Backed up to {out['path']} ({out['counts']['events']} events).")


def restore_command(args):
    try:
        out = backup_ops.restore(args.folder, args.store)
    except StoreLocked:
        print(HELD_TEXT, file=sys.stderr)
        return EXIT_LOCKED
    except OpError as exc:
        return _fail(error_body(exc))
    kept = f" The store that was there is kept at {out['previous']}." if out["previous"] else ""
    return _show(args, out, f"Restored {args.folder} into {out['path']} ({out['counts']['events']} events).{kept}")


def export_command(args):
    actor = _agent_or_stop(args)
    if actor is None:
        return EXIT_REFUSED
    if actor.startswith("agent:"):
        print(
            "exporting_is_for_the_person: Only the person can export everything.",
            file=sys.stderr,
        )
        return EXIT_REFUSED
    out_dir = args.out_dir or (pathlib.Path(args.store).absolute().parent / "exports" if args.store else None)
    if out_dir is None:
        print(
            "an_export_needs_a_folder: name one with --out-dir (or --store, and it goes beside the store).",
            file=sys.stderr,
        )
        return EXIT_REFUSED
    store = _open_for_commands(args)
    try:
        try:
            if store is not None:
                document = backup_ops.export_all(store)
            else:
                code, document = _through_the_service(args, actor, "GET", "/api/export")
                if code:
                    return code
                document.pop("ok", None)
            result = backup_ops.write_export(document, out_dir, keep=args.keep)
        except Exception as exc:
            return _fail(error_body(exc))
    finally:
        if store is not None:
            store.close()
    return _show(args, result, f"Exported {len(document['events'])} events to {result['path']}.")


def connect_ai_command(args):
    """Make a private token for an AI and print it once, on its own line. In-process only: the service shows it on the page."""
    actor = _agent_or_stop(args)
    if actor is None:
        return EXIT_REFUSED
    if not args.store:
        print("connect_ai_needs_a_store: name the store folder with --store.", file=sys.stderr)
        return EXIT_REFUSED
    store = _open_for_commands(args)
    if store is None:
        print(HELD_TEXT, file=sys.stderr)
        return EXIT_LOCKED
    try:
        try:
            out = connections_ops.connect_ai(
                store, {"name": args.name, "read_only": args.read_only}, actor=actor, via="cli"
            )
        except Exception as exc:
            return _fail(error_body(exc))
    finally:
        store.close()
    token = out["result"]["token"]
    if args.json:
        print(json.dumps(out["result"]))
        return 0
    print(f"Connected {out['result']['connection']['name']}. Its token is shown once; keep it now:", file=sys.stderr)
    print(token)
    return 0


def serve(args):
    from intendora.ops import Invalid
    from intendora.web import app

    try:
        app.serve(
            args.store,
            args.host,
            args.port,
            args.label,
            args.allow_origin,
            args.allow_host,
            args.backup_dir,
            person_devices=args.person_device,
            connector_devices=args.connector_device,
            public_hosts=args.public_host,
        )
    except Invalid as e:  # a refusal of the request itself: the host
        print(f"{e.rule}: {e.message}", file=sys.stderr)
        return EXIT_REFUSED
    return 0


# ---------------------------------------------------------------- one command: start, and connect claude-code
DEFAULT_PORT = 8771
SERVICE_PORT_FILE = "service-port"
PORT_TRIES = 50


def _first_free_port(port):
    """(the first port at or after `port` that is free on this machine, the ports skipped as busy)."""
    import socket

    skipped = []
    for candidate in range(port, min(port + PORT_TRIES, 65536)):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", candidate))
            except OSError:
                skipped.append(candidate)
                continue
        return candidate, skipped
    return None, skipped


def _public_base(url):
    """The public address as `scheme://host[:port]`, or an `Invalid`: https and a host, nothing after it (http only on this machine)."""
    from urllib.parse import urlsplit

    from intendora.ops import Invalid

    rule = "a_public_url_is_https_and_a_host"
    words = "The public address is https and a host name, with no path, query or fragment, such as https://name.example.org."
    try:
        parts = urlsplit(url.strip())
        host, _port = parts.hostname, parts.port
    except ValueError:
        raise Invalid(rule, words, "public_url") from None
    local = host in ("127.0.0.1", "localhost")
    if parts.scheme not in ("https", "http") or (parts.scheme == "http" and not local) or not host:
        raise Invalid(rule, words, "public_url")
    if (
        parts.path not in ("", "/")
        or parts.query
        or parts.fragment
        or parts.username
        or parts.password
        or "?" in url
        or "#" in url
    ):
        raise Invalid(rule, words, "public_url")
    return f"{parts.scheme}://{parts.netloc}"


def start_command(args):
    import importlib.resources
    import threading
    import webbrowser

    from intendora import home as home_mod
    from intendora.ops import Invalid
    from intendora.web import app

    public_url = getattr(args, "public_url", None)
    public_base = None
    if public_url is not None:
        try:
            public_base = _public_base(public_url)
        except Invalid as e:
            print(f"{e.rule}: {e.message}", file=sys.stderr)
            return EXIT_REFUSED
    folder = home_mod.data_home()
    store_path = folder / ("demo-store" if args.demo else "store")
    is_new = not store_path.exists()
    folder.mkdir(parents=True, exist_ok=True)
    if args.demo and is_new:
        data = json.loads(
            importlib.resources.files("intendora").joinpath("demo", "ohtani-grid.json").read_text("utf-8")
        )
        store = open_store(store_path)
        try:
            schema.ensure(store)
            loader.load_grid(store, data, actor="person")
        finally:
            store.close()
    port, skipped = _first_free_port(args.port)
    if port is None:
        print(f"no_free_port: no port from {args.port} up is free. Name another with --port.", file=sys.stderr)
        return EXIT_REFUSED
    for busy in skipped:
        print(f"Port {busy} is busy, so Intendora uses port {port}.", flush=True)
    if args.demo:
        kind = "the demo chart (kept in its own store)" if is_new else "the demo store"
    else:
        kind = "a new, empty store" if is_new else "your store"
    public_port = own_signin = None
    if public_base is not None:
        from intendora.signin import OwnSignin

        public_port = args.public_port
        if public_port is None:
            public_port, _busy = _first_free_port(port + 1)
        elif public_port == port or _first_free_port(public_port)[0] != public_port:
            public_port = None
        if public_port is None:
            print("no_free_port: the public port is busy. Name another with --public-port.", file=sys.stderr)
            return EXIT_REFUSED
        own_signin = OwnSignin(
            base_url=public_base, state_dir=folder / ("signin-demo-store" if args.demo else "signin-store")
        )
    url = f"http://127.0.0.1:{port}/"
    print(f"Intendora starts with {kind} in {store_path}", flush=True)
    print(f"Page: {url}", flush=True)
    print("To connect an AI, run `intendora connect claude-code` (then paste the line it prints).", flush=True)
    print(f"The connector for AIs listens at {url}mcp", flush=True)
    if public_base is not None:
        print(f"Public address for cloud AIs: {public_base}/mcp", flush=True)
        print(
            f"Point your tunnel at http://127.0.0.1:{public_port} (only the connector and its sign-in answer there).",
            flush=True,
        )
        print("Name the connector Intendora.", flush=True)
        print("When your AI app opens the sign-in page, a one-time code appears here.", flush=True)
    print("Press Control-C to stop (the Control key, also on a Mac).", flush=True)
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    port_file = folder / SERVICE_PORT_FILE
    try:
        port_file.write_text(str(port))  # where `connect` finds this service; never a token
        extra = {"own_signin": own_signin, "public_port": public_port} if own_signin is not None else {}
        app.serve(str(store_path), "127.0.0.1", port, "Goal grid", [], [], None, announce=False, **extra)
    except KeyboardInterrupt:
        pass
    except Invalid as e:
        print(f"{e.rule}: {e.message}", file=sys.stderr)
        return EXIT_REFUSED
    finally:
        try:
            if port_file.read_text() == str(port):
                port_file.unlink()
        except OSError:
            pass
    return 0


def _running_service(folder):
    """The port of the service `start` runs from this folder, or None (a stale note is checked against /api/health)."""
    try:
        port = int((folder / SERVICE_PORT_FILE).read_text().strip())
    except (OSError, ValueError):
        return None
    try:
        status, body = client.request(f"http://127.0.0.1:{port}", "GET", "/api/health")
    except client.NotAnswering:
        return None
    return port if status == 200 and body.get("ok") else None


APP_NAMES = {
    "claude-code": "Claude Code",
    "claude-desktop": "Claude Desktop",
    "cursor": "Cursor",
    "vscode": "VS Code",
    "gemini-cli": "Gemini CLI",
}


def _make_token(args, label):
    """(token, base address) of a new private token named after the app; an int is the exit code when it cannot be made.

    Asks the running service when there is one (it holds the store), else opens the store itself.
    """
    from intendora import home as home_mod
    from intendora.ops import Refused

    folder = home_mod.data_home()
    folder.mkdir(parents=True, exist_ok=True)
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


def _app_snippet(app, url, token):
    """(JSON-able document, where it goes) for an app's own settings."""
    bearer = {"Authorization": f"Bearer {token}"}
    mcp = f"{url}/mcp"
    if app == "cursor":
        return {"mcpServers": {"intendora": {"url": mcp, "headers": bearer}}}, "~/.cursor/mcp.json"
    if app == "vscode":
        return {"servers": {"intendora": {"type": "http", "url": mcp, "headers": bearer}}}, ".vscode/mcp.json"
    if app == "gemini-cli":
        return {"mcpServers": {"intendora": {"httpUrl": mcp, "headers": bearer}}}, "~/.gemini/settings.json"
    return {
        "mcpServers": {
            "intendora": {
                "command": "npx",
                "args": ["-y", "mcp-remote", mcp, "--allow-http", "--header", f"Authorization:Bearer {token}"],
            }
        }
    }, "claude_desktop_config.json"


def connect_command(args):
    """`connect --list`, or `connect <app>`: print the app's own form on stdout; hints go to stderr and never carry the token."""
    if args.list or not args.app:
        for key, label in APP_NAMES.items():
            print(f"{key}\t{label}")
        return 0
    if args.app not in APP_NAMES:
        print(f"Unknown app '{args.app}'. Known apps: {', '.join(APP_NAMES)}.", file=sys.stderr)
        return 2
    made = _make_token(args, APP_NAMES[args.app])
    if isinstance(made, int):
        return made
    token, url = made
    if args.app == "claude-code":
        print(f'claude mcp add --transport http intendora {url}/mcp --header "Authorization: Bearer {token}"')
        print("Paste that line into a terminal, once. The token is shown only now.", file=sys.stderr)
        return 0
    doc, where = _app_snippet(args.app, url, token)
    print(json.dumps(doc, indent=2))
    print(f"Add that to {where} (merge it with what is there), then restart {APP_NAMES[args.app]}. The token is shown only now.", file=sys.stderr)
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv or argv[0].startswith("-") and argv[0] not in ("-h", "--help"):
        argv = ["start", *argv]  # no command: start
    ap = argparse.ArgumentParser(prog="intendora", description="Intendora: a goal grid.")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check", help="check a grid file; exit 0 valid, 2 not valid")
    p.add_argument("file")
    p.set_defaults(run=check)
    p = sub.add_parser("load", help="check a grid file, then load it into a store")
    p.add_argument("file")
    p.add_argument("--store", required=True, help="the store folder (created when missing)")
    p.add_argument(
        "--retire-missing",
        action="store_true",
        help="end the live nodes and links the store holds and the file does not list (nothing is deleted)",
    )
    p.add_argument("--agent", help="load as this agent (lowercase letters, digits and dashes), as INTENDORA_AGENT does")
    p.add_argument(
        "--as-person",
        action="store_true",
        help="load as the person, on purpose (a Claude session must name an agent or give this)",
    )
    p.set_defaults(run=load)
    p = sub.add_parser("serve", help="serve the read-only page from a store")
    p.add_argument("--store", default="./store")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8771)
    p.add_argument("--label", default="Goal grid", help="the page title")
    p.add_argument(
        "--allow-origin",
        action="append",
        default=[],
        help="another origin the service accepts writes from (repeatable)",
    )
    p.add_argument(
        "--allow-host",
        action="append",
        default=[],
        help="another host name the service answers to (repeatable); 127.0.0.1, localhost and --host are always served",
    )
    p.add_argument("--backup-dir", help="where POST /api/backup puts backups (default: `backups` beside the store)")
    p.add_argument(
        "--person-device",
        action="append",
        default=[],
        help="the address of a device that may open the grid through a proxy (repeatable); this machine is always served",
    )
    p.add_argument(
        "--connector-device",
        action="append",
        default=[],
        help="the address of a device that reaches only the connector's eight paths, as the VPS does through Serve (repeatable)",
    )
    p.add_argument(
        "--public-host",
        action="append",
        default=[],
        help="a host name served as the public name: only the connector's eight paths answer under it (repeatable)",
    )
    p.set_defaults(run=serve)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--url", help="the service address (default INTENDORA_URL, then http://127.0.0.1:8771)")
    common.add_argument("--store", help="run in-process on this store folder when nobody holds it")
    common.add_argument("--agent", help="act as this agent, as INTENDORA_AGENT does")
    common.add_argument(
        "--as-person",
        action="store_true",
        help="act as the person, on purpose (a Claude session must name an agent or give this)",
    )
    common.add_argument("--json", action="store_true", help="print the JSON result")
    p = sub.add_parser("today", parents=[common], help="show the day")
    p.add_argument("--date", help="YYYY-MM-DD (default: today)")
    p.set_defaults(run=today)
    p = sub.add_parser("done", parents=[common], help="record a Done")
    p.add_argument("node_id")
    p.add_argument("--time-slot")
    p.add_argument("--yesterday", action="store_true", help="record it for yesterday")
    p.add_argument("--note")
    p.set_defaults(run=done)
    p = sub.add_parser("undo", parents=[common], help="undo an event")
    p.add_argument("event_id")
    p.set_defaults(run=undo)
    p = sub.add_parser("reflect", parents=[common], help="write the morning lines about yesterday")
    p.add_argument("--sleep")
    p.add_argument("--went-well")
    p.add_argument("--differently")
    p.set_defaults(run=reflect_command)
    p = sub.add_parser("backup", parents=[common], help="copy the store, prove the copy opens, keep the newest")
    p.add_argument("--backup-dir", help="in-process only: where to put it (default: `backups` beside the store)")
    p.add_argument("--keep", type=int, help="how many unlabelled backups to keep (default 30)")
    p.add_argument("--label", help="a name for this backup, such as before-load; labelled backups are never thinned")
    p.set_defaults(run=backup_command)
    p = sub.add_parser("restore", help="put a backup in place of a store nobody holds; the old store is kept beside it")
    p.add_argument("folder", help="the backup folder (holds store/ and restore-check.json)")
    p.add_argument("--store", required=True, help="the store folder to restore into")
    p.add_argument("--json", action="store_true", help="print the JSON result")
    p.set_defaults(run=restore_command)
    p = sub.add_parser("export", parents=[common], help="write everything to one dated JSON file")
    p.add_argument("--out-dir", help="where the file goes (default: `exports` beside --store)")
    p.add_argument("--keep", type=int, default=8, help="how many export files to keep (default 8)")
    p.set_defaults(run=export_command)
    p = sub.add_parser("connect-ai", parents=[common], help="make a private token for an AI (shown once)")
    p.add_argument("--name", required=True, help="the AI's name, 1 to 40 characters")
    p.add_argument("--read-only", action="store_true", help="the AI may read but not write")
    p.set_defaults(run=connect_ai_command)
    p = sub.add_parser("start", help="start everything: the store, the page and the AI connector (the default)")
    p.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"the port to listen on (default {DEFAULT_PORT}; the next free one if busy)")
    p.add_argument("--no-browser", action="store_true", help="do not open the page in the browser")
    p.add_argument("--demo", action="store_true", help="use a separate demo store holding the demo chart")
    p.add_argument(
        "--public-url", help="the https address your tunnel gives, to let cloud AIs sign in with a one-time code"
    )
    p.add_argument(
        "--public-port", type=int, help="the port for the tunnel (default: the first free one after the local port)"
    )
    p.set_defaults(run=start_command)
    from intendora import share as share_mod

    share_mod.add_parser(sub)
    p = sub.add_parser("connect", help="print what connects an AI app (`connect --list` names the apps)")
    p.add_argument("app", nargs="?", help="claude-code, claude-desktop, cursor, vscode or gemini-cli")
    p.add_argument("--list", action="store_true", help="name the known apps")
    p.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"the port the service listens on (default {DEFAULT_PORT})")
    p.set_defaults(run=connect_command)
    args = ap.parse_args(argv)
    try:
        return args.run(args)
    except StoreLocked:
        print("The store is held by another process. Stop the service first.", file=sys.stderr)
        return EXIT_LOCKED
    except (relate.Error, OSError, StoreTooNew) as e:
        print(f"Cannot use the store: {e}", file=sys.stderr)
        return EXIT_REFUSED


def run():
    """The console entry point: exit with main's code."""
    sys.exit(main())


if __name__ == "__main__":
    run()
