"""Backup, restore and export (architecture AD-14, FR-39, NFR-3).

A backup is one job on the store's owner thread: flush, measure, then copy the store folder, so no write lands inside the
copy. The copy is opened read-only by a child process (`python -m intendora.restore_check`), and only when it holds the same
counts as the live store is it kept under its dated name. A restore never destroys the store that was there: it is renamed.
The weekly export reads everything into one JSON-able document that does not depend on the database's own format.
"""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, time, timezone

from intendora import model, queries
from intendora.ops import Invalid, OpError, Refused, Unavailable
from intendora.store import open_store

CHECK_FILE = "restore-check.json"
FORMAT = "intendora-export/1"
GIB = 1024**3
CHECK_TIMEOUT = 120
EVENT_PAGE = 5000
DEFAULT_KEEP = 30
DATED = re.compile(r"^\d{8}T\d{6}Z$")
LABEL = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
EXPORT_NAME = re.compile(r"^intendora-export-\d{8}\.json$")
LEASE_FILES = (".cypherlite.writer",)  # a copy carries no lease of the store it was copied from


# ---------------------------------------------------------------- counts
def counts(query):
    """The seven numbers a backup is compared by. `query` is `Store.query` or the `tx.query` of a job."""
    one = lambda cypher: query(cypher)[0]["n"]  # noqa: E731
    meta = query(queries.META_VERSION_AND_SEQ)
    if not meta:
        raise Unavailable("this_is_not_an_intendora_store", "This folder holds no Intendora store.")
    return {
        "nodes": one(queries.COUNT_NODES),
        "links": sum(one(cypher) for cypher in queries.COUNT_LINKS.values()),
        "events": one(queries.COUNT_EVENTS),
        "constraints": len(query(queries.SHOW_CONSTRAINTS)),
        "drafts": one(queries.COUNT_DRAFTS),
        "schema_version": meta[0]["version"],
        "seq": meta[0]["seq"],
    }


# ---------------------------------------------------------------- shared helpers
def _utc(now):
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)


def _stamp(now):
    return _utc(now).strftime("%Y%m%dT%H%M%SZ")


def _tree_size(folder):
    total = 0
    for root, _dirs, files in os.walk(folder):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def _existing_ancestor(path):
    path = pathlib.Path(path).absolute()
    while not path.exists() and path != path.parent:
        path = path.parent
    return path


def _ignore_leases(_folder, names):
    return [n for n in names if n in LEASE_FILES]


def _check_copy(folder):
    """The counts a child process reads from the store folder `folder`, opened read-only. Raises Unavailable if it cannot."""
    try:
        done = subprocess.run(
            [sys.executable, "-m", "intendora.restore_check", str(folder)],
            capture_output=True,
            text=True,
            timeout=CHECK_TIMEOUT,
        )
    except (subprocess.TimeoutExpired, OSError) as e:
        raise Unavailable("the_backup_could_not_be_checked", f"The copy could not be opened to check it ({e}).") from e
    if done.returncode != 0:
        why = (done.stderr or done.stdout or "no reason given").strip().splitlines()
        raise Unavailable(
            "the_backup_could_not_be_checked", f"The copy could not be opened to check it: {why[0] if why else ''}"
        )
    try:
        return json.loads(done.stdout)
    except ValueError as e:
        raise Unavailable("the_backup_could_not_be_checked", "The check of the copy printed no counts.") from e


def _write_json(path, body):
    pathlib.Path(path).write_text(json.dumps(body, indent=2, sort_keys=True), encoding="utf-8")


def _read_check_file(folder):
    try:
        data = json.loads((pathlib.Path(folder) / CHECK_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _validated_keep(keep):
    if isinstance(keep, bool) or not isinstance(keep, int) or keep < 1:
        raise Invalid("keep_is_a_whole_number_of_one_or_more", "keep is a whole number, 1 or more.", "keep")


# ---------------------------------------------------------------- backup
def backup(store, backup_dir, *, keep=DEFAULT_KEEP, label=None, now=None):
    """Copy the store into `<backup_dir>/<UTC stamp>[-<label>]`, prove the copy opens with the same counts, thin old ones.

    Returns `{ok, path, counts}`. A copy that does not open the same is kept as `<name>.failed` and raises Unavailable.
    Writes no event and does not move `seq`.
    """
    if label is not None and not (isinstance(label, str) and LABEL.match(label)):
        raise Invalid(
            "a_backup_label_is_lowercase_letters_digits_and_dashes",
            "A label is part of a folder name: lowercase letters, digits and dashes.",
            "label",
        )
    _validated_keep(keep)
    name = _stamp(now) + (f"-{label}" if label else "")
    root = pathlib.Path(backup_dir)
    final, part, failed = root / name, root / f"{name}.part", root / f"{name}.failed"
    for taken in (final, part, failed):
        if taken.exists():
            raise Refused(
                "a_backup_with_this_name_already_exists",
                f"There is already a folder '{taken.name}'. Nothing was changed.",
                "label",
                "Wait a second, or use another label.",
            )

    def copy_it(tx):
        size = _tree_size(store.path)
        free = shutil.disk_usage(_existing_ancestor(root)).free
        if free < 2 * size + GIB:
            raise Unavailable(
                "there_is_not_enough_disk_space_for_a_backup",
                f"A backup needs twice the store's size ({size} bytes) plus 1 GiB free; {free} bytes are free.",
                "backup_dir",
            )
        live = counts(tx.query)
        shutil.copytree(store.path, part / "store", ignore=_ignore_leases)
        return live

    live = store.flushed(copy_it)
    try:
        copy = _check_copy(part / "store")
    except OpError:
        part.rename(failed)
        raise
    if copy != live:
        _write_json(part / CHECK_FILE, {"ok": False, "at": _utc(now).isoformat(), "live": live, "copy": copy})
        part.rename(failed)
        raise Unavailable(
            "the_backup_did_not_open_the_same",
            f"The copy opened with {json.dumps(copy, sort_keys=True)} but the live store held "
            f"{json.dumps(live, sort_keys=True)}. The copy was kept as {failed.name}.",
        )
    _write_json(part / CHECK_FILE, {"ok": True, "at": _utc(now).isoformat(), "live": live, "copy": copy})
    part.rename(final)
    _thin(root, keep)
    return {"ok": True, "path": str(final), "counts": live}


def _thin(root, keep):
    """Remove the oldest good unlabelled backup folders beyond `keep`. Nothing else is ever removed."""
    good = []
    for entry in sorted(root.iterdir()):
        if DATED.match(entry.name) and entry.is_dir():
            check = _read_check_file(entry)
            if check is not None and check.get("ok") is True:
                good.append(entry)
    for old in good[: max(0, len(good) - keep)]:
        shutil.rmtree(old)


# ---------------------------------------------------------------- restore
def restore(folder, store_path, *, now=None):
    """Put the store of the backup `folder` at `store_path`. Offline only: raises StoreLocked when the store is held.

    The store that was there is renamed to `<store_path>.before-restore-<stamp>`, never deleted. Returns
    `{ok, path, previous, counts}`.
    """
    folder, target = pathlib.Path(folder), pathlib.Path(store_path)
    check = _read_check_file(folder)
    if (
        check is None
        or check.get("ok") is not True
        or not isinstance(check.get("copy"), dict)
        or not (folder / "store").is_dir()
    ):
        raise Invalid(
            "this_is_not_a_backup_folder",
            f"{folder} is not a backup folder: it needs a store folder and a restore-check.json that says ok.",
            "folder",
        )
    previous = None
    if target.exists():
        held = open_store(str(target))  # raises StoreLocked before anything is renamed
        held.close()
        previous = target.parent / f"{target.name}.before-restore-{_stamp(now)}"
        if previous.exists():
            raise Refused(
                "a_store_was_already_set_aside_under_this_name",
                f"There is already a folder '{previous.name}'. Nothing was changed.",
                fix="Wait a second and run this again.",
            )
        target.rename(previous)
    try:
        shutil.copytree(folder / "store", target, ignore=_ignore_leases)
    except OSError as e:
        raise Refused(
            "the_backup_could_not_be_copied_in", f"Copying the backup failed ({e}).", fix=_undo_hint(previous, target)
        ) from e
    try:
        copy = _check_copy(target)
    except OpError as e:
        raise Refused(e.rule, e.message, fix=_undo_hint(previous, target)) from e
    if copy != check["copy"]:
        raise Refused(
            "the_restored_store_did_not_open_the_same",
            f"The restored store opened with {json.dumps(copy, sort_keys=True)} but the backup says "
            f"{json.dumps(check['copy'], sort_keys=True)}.",
            fix=_undo_hint(previous, target),
        )
    return {"ok": True, "path": str(target), "previous": str(previous) if previous else None, "counts": copy}


def _undo_hint(previous, target):
    if previous is None:
        return f"Nothing was set aside; the copy that did not match is at {target}."
    return f"Your old store is untouched at {previous}; the copy that did not match is at {target}."


# ---------------------------------------------------------------- export
def _plain(value):
    """JSON-able: dates and times as ISO text, containers recursively, anything else unknown as text."""
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_plain(v) for v in value]
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def export_all(store, *, now=None):
    """Everything in the store as one document. It is read in one job, so what it holds is one moment of the store."""

    def read(tx):
        query = tx.query
        top = query(queries.GET_SEQ)
        top = (top[0]["seq"] if top else 0) or 0
        nodes = [{"id": r["id"], "labels": r["labels"], "props": r["props"]} for r in query(queries.ALL_NODES)]
        links = [
            {"type": kind, "from": r["from_id"], "to": r["to_id"], "props": r["props"]}
            for kind in model.LINK_TYPES
            for r in query(queries.ALL_LINKS[kind])
        ]
        events, after = [], 0
        while True:
            page = query(queries.EXPORT_EVENTS_PAGE, {"after": after, "top": top, "limit": EVENT_PAGE})
            events.extend(r["props"] for r in page)
            if len(page) < EVENT_PAGE:
                break
            after = page[-1]["props"]["seq"]
        settings = query(queries.GET_SETTINGS)
        return {
            "format": FORMAT,
            "exported_at": _utc(now).isoformat(),
            "seq": top,
            "nodes": nodes,
            "links": links,
            "events": events,
            "settings": settings[0]["props"] if settings else {},
            "drafts": [r["props"] for r in query(queries.ALL_DRAFTS)],
            "proposals": [r["props"] for r in query(queries.ALL_PROPOSALS)],
        }

    return _plain(store.flushed(read))


def write_export(document, out_dir, *, keep=8, now=None):
    """Write `document` to `<out_dir>/intendora-export-<YYYYMMDD>.json` (first as `.part`), then keep the newest `keep` files
    named like it. Nothing else in the folder is touched. Returns `{ok, path, removed}`."""
    _validated_keep(keep)
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    name = f"intendora-export-{_utc(now):%Y%m%d}.json"
    part = out / (name + ".part")
    part.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    part.replace(out / name)
    files = sorted(p for p in out.iterdir() if EXPORT_NAME.match(p.name) and p.is_file())
    removed = files[: max(0, len(files) - keep)]
    for old in removed:
        old.unlink()
    return {"ok": True, "path": str(out / name), "removed": [p.name for p in removed]}
