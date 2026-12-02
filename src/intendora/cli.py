"""The `intendora` command. A door: it parses arguments, calls the operations and turns the outcome into an exit code.

Exit codes (architecture 8.1): 0 done; 2 the file or the request is refused; 5 the store is held by another process.
"""

import argparse
import datetime
import json
import os
import pathlib
import shutil
import subprocess
import sys

import relate

from intendora import appconfig, client, gridfile, loader, model, schema
from intendora import guide_words as words
from intendora.ops import OpError, ids, record, reflect
from intendora.ops import backup as backup_ops
from intendora.ops import connections as connections_ops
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


# ---------------------------------------------------------------- tasks-check (FR-40, Story 4.6)
EXIT_CHECK_FAILED = 1


def _goal_state(url, agent, goal_id):
    """`open`, `archived` or `missing` for a goal the notes name, asked of the running service."""
    from urllib.parse import quote

    status, out = client.request(url, "GET", f"/api/node/{quote(goal_id, safe='')}", agent=agent)
    if status == 404:
        return "missing"
    if not out.get("ok"):
        raise client.NotAnswering(f"{status}: {out.get('error', {}).get('rule', 'refused')}")
    return "archived" if out["node"].get("archived_at") is not None else "open"


def tasks_check(args):
    """List the tasks of a notes folder whose goal reference points at an archived or missing node; exit 1 when any does."""
    from intendora import adapters

    actor = _agent_or_stop(args)
    if actor is None:
        return EXIT_REFUSED
    if bool(args.adapter_file) == bool(args.adapter):
        print("name_one_adapter: give --adapter (with --path) or --adapter-file, one of the two.", file=sys.stderr)
        return EXIT_REFUSED
    if args.adapter_file:
        try:
            notes = adapters.load_file(args.adapter_file)
        except adapters.AdapterFileError as e:
            print(f"an_adapter_file_must_load: {e}", file=sys.stderr)
            return EXIT_REFUSED
    else:
        found = adapters.adapter_class(args.adapter)
        if found is None:
            print(
                f"an_adapter_is_a_known_one: '{args.adapter}' is not an adapter. Known: {', '.join(adapters.KNOWN)}.",
                file=sys.stderr,
            )
            return EXIT_REFUSED
        if not args.path:
            print("a_notes_folder_is_named: --adapter needs --path.", file=sys.stderr)
            return EXIT_REFUSED
        folder = pathlib.Path(args.path)
        if not folder.is_dir():
            print(f"a_notes_folder_must_exist: there is no folder '{args.path}'.", file=sys.stderr)
            return EXIT_REFUSED
        notes = found(folder)
    url = args.url or os.environ.get("INTENDORA_URL") or client.DEFAULT_URL
    agent = actor.split(":", 1)[1] if actor.startswith("agent:") else None
    lines, failing = [], 0
    try:
        for ref in notes.refs():
            pointed = notes.goal_of(ref)
            if pointed is None:
                continue
            state = _goal_state(url, agent, pointed[0])
            failing += state != "open"
            lines.append(f"{ref} -> {pointed[0]}: " + ("open" if state == "open" else f"failing ({state})"))
    except client.NotAnswering as e:
        print(
            f"could not check: nothing usable answered at {url} ({e}). Start it with `intendora serve`.",
            file=sys.stderr,
        )
        return EXIT["unreachable"]
    except Exception as e:  # noqa: BLE001 - what an adapter raises means it could not read its source: blind, never a pass
        print(
            f"blind: the adapter could not read the tasks ({type(e).__name__}), so nothing was checked.",
            file=sys.stderr,
        )
        return EXIT["unreachable"]
    count = f"Checked {len(lines)} task{'s' if len(lines) != 1 else ''}: {len(lines) - failing} open, {failing} archived or missing."
    print("\n".join([*lines, count]) if lines else "No task points at a goal.")
    return EXIT_CHECK_FAILED if failing else 0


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


def export_obsidian_command(args):
    """Write one Markdown note per node (and a README) into the folder the person names: the Obsidian export (Story 11.3)."""
    from intendora import export_obsidian as obsidian

    actor = _agent_or_stop(args)
    if actor is None:
        return EXIT_REFUSED
    if actor.startswith("agent:"):
        print("exporting_is_for_the_person: Only the person can export everything.", file=sys.stderr)
        return EXIT_REFUSED
    if not args.out_dir:
        print("an_export_needs_a_folder: name one with --out-dir.", file=sys.stderr)
        return EXIT_REFUSED
    store = _open_for_commands(args)
    if store is None:
        print(
            HELD_TEXT if args.store else "export_obsidian_needs_a_store: name the store folder with --store.",
            file=sys.stderr,
        )
        return EXIT_LOCKED if args.store else EXIT_REFUSED
    try:
        try:
            result = obsidian.export_obsidian(store, args.out_dir)
        except Exception as exc:
            return _fail(error_body(exc))
    finally:
        store.close()
    return _show(args, result, f"Exported {result['files']} notes to {result['path']}.")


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


def _hold_port(port):
    """A listening socket on this machine's `port`, held from now on (nobody can take the port), or None when it is busy."""
    import socket

    sock = socket.socket()
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))
        sock.listen(128)  # listening at once: a bound socket that does not listen can be shared on some systems
    except OSError:
        sock.close()
        return None
    return sock


def _hold_free_port(port):
    """(the first port at or after `port` that is free, the socket that holds it, the ports skipped as busy).

    The socket stays open and is handed to the server, so the port reported is the port served.
    """
    skipped = []
    for candidate in range(port, min(port + PORT_TRIES, 65536)):
        sock = _hold_port(candidate)
        if sock is None:
            skipped.append(candidate)
            continue
        return sock.getsockname()[1], sock, skipped
    return None, None, skipped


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


def start_command(args, held_port=None, replacement=None):  # noqa: C901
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
    home_mod.private_data_folder(folder)
    if args.demo:  # the same fresh, date-moved copy of the Ohtani demo that `intendora demo --grid ohtani` serves
        from intendora import demo as demo_mod

        try:
            store_path = demo_mod.make_copy("ohtani", demo_mod.today_for("ohtani"), folder)
        except ValueError as e:
            print(f"bad_today: {e}", file=sys.stderr)
            return EXIT_REFUSED
        except FileNotFoundError as e:
            print(f"no_demo_store: {e}", file=sys.stderr)
            return EXIT_REFUSED
        demo_mod.ACTIVE = {"var": folder}
    port, held, skipped = held_port or _hold_free_port(args.port)  # the guide may hand over a socket it already holds
    if port is None:
        print(f"no_free_port: no port from {args.port} up is free. Name another with --port.", file=sys.stderr)
        return EXIT_REFUSED
    for busy in skipped:
        print(f"Port {busy} is busy, so Intendora uses port {port}.", flush=True)
    if args.demo:
        kind = "the demo chart (a fresh copy, kept in its own store)"
    else:
        kind = "a new, empty store" if is_new else "your store"
    public_port = own_signin = public_held = None
    if public_base is not None:
        from intendora.signin import OwnSignin

        public_port = args.public_port
        if public_port is None:
            public_port, public_held, _busy = _hold_free_port(port + 1)
        elif public_port != port:
            public_held = _hold_port(public_port)
            if public_held is None:
                public_port = None
        else:
            public_port = None
        if public_port is None:
            held.close()
            print("no_free_port: the public port is busy. Name another with --public-port.", file=sys.stderr)
            return EXIT_REFUSED
        own_signin = OwnSignin(
            base_url=public_base, state_dir=folder / ("signin-demo-store" if args.demo else "signin-store")
        )
    url = f"http://127.0.0.1:{port}/"
    print(f"Intendora starts with {kind} in {store_path}", flush=True)
    print(f"Page: {url}", flush=True)
    if replacement is None:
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
        print(f"On your phone, open {public_base}/ and sign in once with the code that appears here.", flush=True)
    if replacement is None:
        print("Press Control-C to stop (the Control key, also on a Mac).", flush=True)
    else:  # the guide has connected an AI: its lines come last and stand in for the two lines above
        for line in replacement:
            print(line, flush=True)
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    port_file = folder / SERVICE_PORT_FILE
    try:
        port_file.write_text(str(port))  # where `connect` finds this service; never a token
        extra = {"own_signin": own_signin, "public_port": public_port, "phones": True} if own_signin is not None else {}
        app.serve(
            str(store_path), "127.0.0.1", port, "Intendora", [], [], None, announce=False,
            page_socket=held, public_socket=public_held, **({"demo": "ohtani"} if args.demo else {}), **extra,
        )  # fmt: skip
    except KeyboardInterrupt:
        pass
    except Invalid as e:
        print(f"{e.rule}: {e.message}", file=sys.stderr)
        return EXIT_REFUSED
    finally:
        if args.demo:
            demo_mod.ACTIVE = None
        for sock in (held, public_held):  # the server closes them when it stops; one that never served is closed here
            if sock is not None:
                sock.close()
        try:
            if port_file.read_text() == str(port):
                port_file.unlink()
        except OSError:
            pass
    return 0


def start_entry(args):
    """`start`: the route saved in connection.json when asked for with --remembered, else Intendora with what the flags say."""
    if args.remembered:
        from intendora import guide

        return guide.start_remembered(args)
    return start_command(args)


def service_command(_args):
    """`service --remove`: stop and delete the service that the guide installed; the data folder is never touched."""
    from intendora import guide, service

    if service.remove(print) == service.REMOVED:
        guide.set_service("none")
    return 0


def demo_command(args):
    from intendora import demo

    return demo.demo_command(args)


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
    """Disconnect these connections (the records stay); a connection that cannot be reached is left as it is."""
    from intendora import home as home_mod

    if not ids:
        return
    folder = home_mod.data_home()
    running = _running_service(folder)
    try:
        if running is not None:
            for found in ids:
                client.request(f"http://127.0.0.1:{running}", "POST", "/api/ops/revoke_ai", {"connection_id": found})
            return
        store = open_store(folder / "store")
        try:
            for found in ids:
                connections_ops.revoke_ai(store, {"connection_id": found}, actor="person", via="cli")
        finally:
            store.close()
    except (client.NotAnswering, StoreLocked, OSError, relate.Error, StoreTooNew):
        return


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
        _revoke_connections(self.earlier)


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


def _claude(exe, *args):
    """Run `claude <args>` as an argument list (no shell); (exit code, first line of stderr)."""
    try:
        done = subprocess.run([exe, *args], capture_output=True, text=True, timeout=60)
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
        _revoke_connections(earlier)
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


def _refuse(text):
    print(text, file=sys.stderr)
    return EXIT_REFUSED


def connect_command(args):
    """`connect --list`, or `connect <app>`: connect the app (after one yes), or print what to add where.

    Without a terminal (and without --yes) it prints the app's own form on stdout and hints on stderr, as it always did; the token never reaches stderr.
    """
    from intendora import share as share_mod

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
    if args.app in WEB_APPS:
        return share_mod.connect_web(args)
    return _connect_local(args)


def _phone_line(row):
    return f"{row['id']}  {row['label']}  signed in {row['signed_in_at'][:10]}, last used {row['last_used_at'][:10]}"


def phones_command(args):
    """`phones`: list the phones signed in, or sign one (`--sign-out ID`) or all of them (`--sign-out-all`) out.

    With the service running it goes through the service's own local API (it holds the sessions); otherwise it works on the sign-in
    folder as it is, and never sweeps a record away.
    """
    from intendora import home as home_mod
    from intendora.signin import phone_page

    folder = home_mod.data_home()
    asked = {"all": True} if args.sign_out_all else {"id": args.sign_out} if args.sign_out else None
    running = None if args.demo else _running_service(folder)
    if running is not None:
        url = f"http://127.0.0.1:{running}"
        try:
            if asked is None:
                status, out = client.request(url, "GET", "/api/phones")
            else:
                status, out = client.request(url, "POST", "/api/phones/sign-out", asked)
        except client.NotAnswering as e:
            print(f"Intendora did not answer: {e}", file=sys.stderr)
            return EXIT_REFUSED
        if not out.get("ok"):
            error = out.get("error", {})
            print(f"{error.get('rule', 'something_went_wrong')}: {error.get('message', '')}", file=sys.stderr)
            return EXIT_REFUSED
        rows, signed_out = out.get("phones", []), out.get("signed_out")
    else:
        keeper = phone_page.folder_phones(folder / ("signin-demo-store" if args.demo else "signin-store"))
        rows, signed_out = [], None
        if asked is None:
            if keeper is not None:
                import asyncio

                rows = phone_page.listing_rows(asyncio.run(keeper.listing()))
        else:
            import asyncio

            if asked.get("all"):
                signed_out = asyncio.run(keeper.revoke_all()) if keeper is not None else 0
            elif keeper is not None and asyncio.run(keeper.revoke(asked["id"])):
                signed_out = 1
            else:
                print(f"no_such_phone: No phone '{asked['id']}' is signed in.", file=sys.stderr)
                return EXIT_REFUSED
    if asked is None:
        print("\n".join(_phone_line(r) for r in rows) if rows else "No phone is signed in.")
    elif asked.get("all"):
        print(f"Signed out {signed_out} phone{'' if signed_out == 1 else 's'}.")
    else:
        print(f"Signed out {asked['id']}.")
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv and _interactive():  # a bare `intendora` on a terminal: the guide, or the remembered start
        from intendora import guide

        return guide.run()
    if not argv or argv[0].startswith("-") and argv[0] not in ("-h", "--help"):
        argv = ["start", *argv]  # no command: start
    ap = argparse.ArgumentParser(
        prog="intendora",
        usage="intendora [command]",
        description=words.H1,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="command", required=True, metavar="command", help=argparse.SUPPRESS, prog="intendora")
    p = sub.add_parser("check", description="check a grid file; exit 0 valid, 2 not valid")
    p.add_argument("file")
    p.set_defaults(run=check)
    p = sub.add_parser("load", description="check a grid file, then load it into a store")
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
    p = sub.add_parser("serve", description="serve the read-only page from a store")
    p.add_argument("--store", default="./store")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8771)
    p.add_argument("--label", default="Intendora", help="the page title")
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
    p = sub.add_parser("today", parents=[common], description="show the day")
    p.add_argument("--date", help="YYYY-MM-DD (default: today)")
    p.set_defaults(run=today)
    p = sub.add_parser("done", parents=[common], description="record a Done")
    p.add_argument("node_id")
    p.add_argument("--time-slot")
    p.add_argument("--yesterday", action="store_true", help="record it for yesterday")
    p.add_argument("--note")
    p.set_defaults(run=done)
    p = sub.add_parser("undo", parents=[common], description="undo an event")
    p.add_argument("event_id")
    p.set_defaults(run=undo)
    p = sub.add_parser(
        "tasks-check",
        parents=[common],
        description="list the tasks in a notes folder that point at an archived or missing goal",
    )
    p.add_argument("--adapter", help="the kind of notes folder (obsidian); needs --path")
    p.add_argument("--path", help="the notes folder")
    p.add_argument(
        "--adapter-file", help="a Python file that defines the class Adapter (your own task store); loaded only now"
    )
    p.set_defaults(run=tasks_check)
    p = sub.add_parser("reflect", parents=[common], description="write the morning lines about yesterday")
    p.add_argument("--sleep")
    p.add_argument("--went-well")
    p.add_argument("--differently")
    p.set_defaults(run=reflect_command)
    p = sub.add_parser("backup", parents=[common], description="copy the store, prove the copy opens, keep the newest")
    p.add_argument("--backup-dir", help="in-process only: where to put it (default: `backups` beside the store)")
    p.add_argument("--keep", type=int, help="how many unlabelled backups to keep (default 30)")
    p.add_argument("--label", help="a name for this backup, such as before-load; labelled backups are never thinned")
    p.set_defaults(run=backup_command)
    p = sub.add_parser(
        "restore", description="put a backup in place of a store nobody holds; the old store is kept beside it"
    )
    p.add_argument("folder", help="the backup folder (holds store/ and restore-check.json)")
    p.add_argument("--store", required=True, help="the store folder to restore into")
    p.add_argument("--json", action="store_true", help="print the JSON result")
    p.set_defaults(run=restore_command)
    p = sub.add_parser("export", parents=[common], description="write everything to one dated JSON file")
    p.add_argument("--out-dir", help="where the file goes (default: `exports` beside --store)")
    p.add_argument("--keep", type=int, default=8, help="how many export files to keep (default 8)")
    p.set_defaults(run=export_command)
    p = sub.add_parser(
        "export-obsidian",
        parents=[common],
        description="write one Markdown note per node, linked, into a folder you name",
    )
    p.add_argument(
        "--out-dir", required=False, help="the folder the notes go in (never inside the store or a repository)"
    )
    p.set_defaults(run=export_obsidian_command)
    p = sub.add_parser("connect-ai", parents=[common], description="make a private token for an AI (shown once)")
    p.add_argument("--name", required=True, help="the AI's name, 1 to 40 characters")
    p.add_argument("--read-only", action="store_true", help="the AI may read but not write")
    p.set_defaults(run=connect_ai_command)
    p = sub.add_parser("start", description="start everything: the store, the page and the AI connector (the default)")
    p.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"the port to listen on (default {DEFAULT_PORT}; the next free one if busy)",
    )
    p.add_argument("--no-browser", action="store_true", help="do not open the page in the browser")
    p.add_argument("--demo", action="store_true", help="use a separate demo store holding the demo chart")
    p.add_argument(
        "--remembered",
        action="store_true",
        help="run the route saved in connection.json with no question (what a service runs)",
    )
    p.add_argument(
        "--public-url", help="the https address your tunnel gives, to let cloud AIs sign in with a one-time code"
    )
    p.add_argument(
        "--public-port", type=int, help="the port for the tunnel (default: the first free one after the local port)"
    )
    p.set_defaults(run=start_entry)
    p = sub.add_parser("service", description="the service the questions installed (`service --remove` takes it away)")
    p.add_argument("--remove", action="store_true", required=True, help="stop the service and delete its file")
    p.set_defaults(run=service_command)
    p = sub.add_parser(
        "demo", description="run a copy of a demo chart with its dates moved to today (for a first look)"
    )
    p.add_argument(
        "--grid",
        choices=("build", "ohtani"),
        default=None,
        help="the chart to show, build or ohtani; without it the browser opens the entry screen, which starts on build",
    )
    p.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"the port to listen on (default {DEFAULT_PORT}; the next free one if busy)",
    )
    p.add_argument("--no-browser", action="store_true", help="do not open the page in the browser")
    p.set_defaults(run=demo_command)
    from intendora import share as share_mod

    share_mod.add_parser(sub)
    p = sub.add_parser("phones", description="list the phones signed in, or sign one out")
    p.add_argument("--demo", action="store_true", help="the demo chart's phones")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--sign-out", metavar="ID", help="sign the phone with this id out")
    group.add_argument("--sign-out-all", action="store_true", help="sign every phone out")
    p.set_defaults(run=phones_command)
    p = sub.add_parser("connect", description="connect an AI app to Intendora (`connect --list` names the apps)")
    p.add_argument(
        "app",
        nargs="?",
        help="claude-code, claude-desktop, cursor, vscode, gemini-cli, chatgpt, claude-web or other-web",
    )
    p.add_argument("--list", action="store_true", help="name the known apps")
    p.add_argument(
        "--to",
        metavar="ADDRESS",
        help="the https address of an Intendora that runs on another machine (run this on your own computer)",
    )
    p.add_argument("--yes", action="store_true", help="answer yes to the question before a write (for a script)")
    share_mod.add_flags(p)
    p.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help=f"the port the service listens on (default {DEFAULT_PORT})"
    )
    p.set_defaults(run=connect_command)
    args = ap.parse_args(argv)
    try:
        return args.run(args)
    except KeyboardInterrupt:
        print(f"\n{words.STOPPED}", file=sys.stderr)
        return 130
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
