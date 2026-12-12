"""Backup, restore and the two exports."""

import pathlib
import sys

from intendora.cli.common import (
    EXIT_LOCKED,
    EXIT_REFUSED,
    HELD_TEXT,
    _agent_or_stop,
    _fail,
    _open_for_commands,
    _show,
    _through_the_service,
)
from intendora.ops import OpError
from intendora.ops import backup as backup_ops
from intendora.ops.result import error_body
from intendora.store import StoreLocked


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
            dest = args.backup_dir or pathlib.Path(args.store).resolve().parent / "backups"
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
    out_dir = args.out_dir or (pathlib.Path(args.store).resolve().parent / "exports" if args.store else None)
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


def notes_command(args):
    """Write what the store holds as one Markdown file the person can hand to their AI (the notes file)."""
    import datetime

    from intendora import export_obsidian as guard
    from intendora import notes_file

    actor = _agent_or_stop(args)
    if actor is None:
        return EXIT_REFUSED
    if actor.startswith("agent:"):
        print("exporting_is_for_the_person: Only the person can write the notes file.", file=sys.stderr)
        return EXIT_REFUSED
    store = _open_for_commands(args)
    if store is None:
        print(
            HELD_TEXT if args.store else "notes_need_a_store: name the store folder with --store.",
            file=sys.stderr,
        )
        return EXIT_LOCKED if args.store else EXIT_REFUSED
    try:
        try:
            today = datetime.date.today()
            target = (
                pathlib.Path(args.out).resolve()
                if args.out
                else (pathlib.Path(args.store).resolve().parent / "exports" / f"intendora-notes-{today.isoformat()}.md")
            )
            guard._refuse_unsafe(store, target.parent)
            text = notes_file.notes_markdown(store, today=today)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
            result = {"ok": True, "path": str(target), "characters": len(text)}
        except Exception as exc:
            return _fail(error_body(exc))
    finally:
        store.close()
    return _show(args, result, f"Wrote your notes to {result['path']}. Hand that file to your AI when you set up.")
