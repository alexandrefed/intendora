"""The commands on a grid and its day: check, load, today, done, undo, the morning lines, tasks-check and the guide graph."""

import os
import pathlib
import sys

import relate

from intendora import client, gridfile, loader
from intendora.cli.common import (
    EXIT_CHECK_FAILED,
    EXIT_LOCKED,
    EXIT_REFUSED,
    _actor,
    _agent_or_stop,
    _fail,
    _open_for_commands,
    _print_problems,
    _Read,
    _read_valid,
    _run_command,
    _show,
)
from intendora.ops import day as day_ops
from intendora.ops import ids, record, reflect
from intendora.ops.events import NothingMatched
from intendora.ops.result import EXIT, error_body
from intendora.schema import StoreTooNew
from intendora.store import StoreLocked, open_store


def check(args):
    if _read_valid(args.file) is None:
        return EXIT_REFUSED
    print(f"{args.file}: valid")
    return 0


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
    except Exception as e:
        print(
            f"blind: the adapter could not read the tasks ({type(e).__name__}), so nothing was checked.",
            file=sys.stderr,
        )
        return EXIT["unreachable"]
    count = f"Checked {len(lines)} task{'s' if len(lines) != 1 else ''}: {len(lines) - failing} open, {failing} archived or missing."
    print("\n".join([*lines, count]) if lines else "No task points at a goal.")
    return EXIT_CHECK_FAILED if failing else 0


def guide_command(args):
    """`guide export` writes the store's guide graph as the script's JSON; `guide set` changes one question's or part's words and records why. In-process only."""
    from intendora.ops import OpError, guide_graph, ids

    actor = _agent_or_stop(args)
    if actor is None:
        return EXIT_REFUSED
    if not args.store:
        print("the_guide_needs_a_store: name the store folder with --store.", file=sys.stderr)
        return EXIT_REFUSED
    store = _open_for_commands(args)
    if store is None:
        print("the_store_is_in_use: Stop Intendora (Control-C), run this again, then start it again.", file=sys.stderr)
        return EXIT_LOCKED
    try:
        if args.guide_action == "export":
            text = guide_graph.export(store.query)
            if args.out:
                pathlib.Path(args.out).write_text(text, encoding="utf-8")
                return _show(args, {"ok": True, "path": args.out}, f"Wrote the guide to {args.out}.")
            sys.stdout.write(text)
            return 0
        try:
            body = {
                "key": args.question,
                "field": args.field,
                "value": args.text,
                "why": args.why,
                "idempotency_key": ids.idempotency_key("guide"),
            }
            result = guide_graph.edit(store, body, actor=actor, via="cli")
        except OpError as exc:
            return _fail(error_body(exc))
        return _show(
            args, {"ok": True, **result}, f"Changed {args.field} of {args.question}; the export now shows it as a diff."
        )
    finally:
        store.close()
