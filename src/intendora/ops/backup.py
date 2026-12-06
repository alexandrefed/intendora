"""Backup, restore and export.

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
from datetime import UTC, date, datetime, time

from intendora import model, queries
from intendora.ops import Invalid, OpError, Refused, Unavailable
from intendora.ops.photo import images_dir_of
from intendora.store import open_store

CHECK_FILE = "restore-check.json"
FORMAT = "intendora-export/1"
GIB = 1024**3
CHECK_TIMEOUT = 120
EVENT_PAGE = 5000
DEFAULT_KEEP = 30
DATED = re.compile(r"^\d{8}T\d{6}Z$")
LABEL = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
KEPT = re.compile(
    r"^(\d{8}T\d{6}Z)(?:-([a-z0-9][a-z0-9-]{0,63}))?(\.part|\.failed)?$"
)  # a dated folder, its label and its state
KEEP_LABELLED = 3  # good copies kept per label
KEEP_BROKEN = 2  # `.failed` and `.part` copies kept per label (each kind)
MAX_MIGRATION_ATTEMPTS = 3
ATTEMPTS_FILE = "migration-attempts.json"
EXPORT_NAME = re.compile(r"^intendora-export-\d{8}\.json$")
LEASE_FILES = (
    ".relate.writer",
    ".cypherlite.writer",
)  # a copy carries no lease of the store it was copied from (relate-db 1.5.0, then 1.3.0)
LEGACY_MARKERS = (
    ".cypherlite.lock",
    ".cypherlite.writer",
)  # a store written by relate-db 1.3.0 or older, not yet adopted by 1.5.0
IMAGES = "images"  # the photos of the store, beside it as <store>-images, copied into a backup as images/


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
        "schema_version": meta[0]["version"],
        "seq": meta[0]["seq"],
    }


# ---------------------------------------------------------------- shared helpers
def _utc(now):
    now = now or datetime.now(UTC)
    return now.astimezone(UTC) if now.tzinfo else now.replace(tzinfo=UTC)


def _stamp(now):
    return _utc(now).strftime("%Y%m%dT%H%M%SZ")


def _tree_size(folder):
    total = 0
    for root, _dirs, files in os.walk(folder):
        for name in files:
            try:  # noqa: SIM105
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


def _photo_count(folder):
    """How many photos `folder` holds (a half-written `.part` file is not one); 0 when there is no such folder."""
    folder = pathlib.Path(folder)
    return sum(1 for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")) if folder.is_dir() else 0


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


def _write_private(path, data):
    """Write `data` to a file readable by its owner only (0600) from the moment it exists, whatever the umask (security review of 1 Dec, 2b)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)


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

    photos = images_dir_of(store.path)

    def copy_it(tx):
        size = _tree_size(store.path) + (_tree_size(photos) if photos.is_dir() else 0)
        free = shutil.disk_usage(_existing_ancestor(root)).free
        if free < 2 * size + GIB:
            raise Unavailable(
                "there_is_not_enough_disk_space_for_a_backup",
                f"A backup needs twice the store's size ({size} bytes) plus 1 GiB free; {free} bytes are free.",
                "backup_dir",
            )
        live = counts(tx.query)
        shutil.copytree(store.path, part / "store", ignore=_ignore_leases)
        if photos.is_dir():  # in the same job: a photo is written on this thread, so none lands inside the copy
            shutil.copytree(photos, part / IMAGES, ignore=shutil.ignore_patterns(".*"))
        return live, _photo_count(photos)

    live, live_photos = store.flushed(copy_it)
    try:
        copy = _check_copy(part / "store")
    except OpError:
        part.rename(failed)
        _thin_labelled(root)
        raise
    copy_photos = _photo_count(part / IMAGES)
    if copy != live or copy_photos != live_photos:
        _write_json(
            part / CHECK_FILE,
            {"ok": False, "at": _utc(now).isoformat(), "live": live, "copy": copy, "images": copy_photos},
        )
        part.rename(failed)
        _thin_labelled(root)
        raise Unavailable(
            "the_backup_did_not_open_the_same",
            f"The copy opened with {json.dumps(copy, sort_keys=True)} and {copy_photos} photos but the live store held "
            f"{json.dumps(live, sort_keys=True)} and {live_photos} photos. The copy was kept as {failed.name}.",
        )
    _write_json(
        part / CHECK_FILE, {"ok": True, "at": _utc(now).isoformat(), "live": live, "copy": copy, "images": copy_photos}
    )
    part.rename(final)
    _thin(root, keep)
    _thin_labelled(root)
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


def _thin_labelled(root):
    """Keep the newest `KEEP_LABELLED` good copies of each label and the newest `KEEP_BROKEN` `.failed` and `.part` ones; the unlabelled good ones are
    `_thin`'s. The newest good copy of a label is never removed, so a label is never left with no copy it had."""
    groups = {}
    for entry in sorted(root.iterdir()):
        found = KEPT.match(entry.name)
        if not (found and entry.is_dir()) or (found[2] is None and found[3] is None):
            continue
        state = found[3]
        if state is None:
            check = _read_check_file(entry)
            if check is None or check.get("ok") is not True:
                continue
        groups.setdefault((found[2], state), []).append(entry)
    for (label, state), entries in groups.items():
        keep = KEEP_LABELLED if state is None and label is not None else KEEP_BROKEN
        if state is None and label is None:
            continue
        for old in entries[: max(0, len(entries) - keep)]:
            shutil.rmtree(old)


def has_good(root, label):
    """True when `root` holds a good (checked, not `.part` or `.failed`) backup with this label."""
    root = pathlib.Path(root)
    if not root.is_dir():
        return False
    for entry in root.iterdir():
        found = KEPT.match(entry.name)
        if found and found[2] == label and found[3] is None and entry.is_dir():
            check = _read_check_file(entry)
            if check is not None and check.get("ok") is True:
                return True
    return False


# ---------------------------------------------------------------- a migration that keeps failing
class MigrationGivenUp(Invalid):
    """The store's update failed `MAX_MIGRATION_ATTEMPTS` times: the service stops with a success code, so its launcher does not start it again."""


def _attempts(root):
    try:
        data = json.loads((pathlib.Path(root) / ATTEMPTS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def migration_failures(root, pair):
    """How many times the update `pair` (such as `1-to-3`) has failed since it last worked."""
    found = _attempts(root).get(pair)
    return found if isinstance(found, int) else 0


def note_migration_failed(root, pair):
    path = pathlib.Path(root) / ATTEMPTS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(path, {pair: migration_failures(root, pair) + 1})


def clear_migration_failures(root):
    (pathlib.Path(root) / ATTEMPTS_FILE).unlink(missing_ok=True)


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
        _adopt(target)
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
    _restore_photos(folder, target, now)
    return {"ok": True, "path": str(target), "previous": str(previous) if previous else None, "counts": copy}


def _adopt(target):
    """A backup taken under relate-db 1.3.0 carries the old markers, and 1.5.0 refuses to open such a store read-only until a writable open has
    adopted it; the restored copy is nobody's yet, so it is opened writable once here, before the read-only check. Nothing else changes."""
    if any((target / name).exists() for name in LEGACY_MARKERS):
        try:
            open_store(str(target)).close()
        except Exception as e:  # any failure to open is reported as the check's own refusal
            raise Unavailable(
                "the_backup_could_not_be_checked", f"The restored copy could not be opened to adopt it ({e})."
            ) from e


def _restore_photos(folder, target, now):
    """Put the backup's photos at `<store>-images`; the folder that was there is set aside, never deleted. A backup without photos
    (taken before photos were backed up) leaves the photos as they are."""
    source = folder / IMAGES
    if not source.is_dir():
        return
    photos = images_dir_of(target)
    if photos.exists():
        aside = photos.parent / f"{photos.name}.before-restore-{_stamp(now)}"
        if aside.exists():
            raise Refused(
                "a_photo_folder_was_already_set_aside_under_this_name",
                f"There is already a folder '{aside.name}'. The store is restored; its photos are not.",
                fix="Move that folder away and run this again.",
            )
        photos.rename(aside)
    try:
        shutil.copytree(source, photos)
    except OSError as e:
        raise Refused(
            "the_backup_photos_could_not_be_copied_in",
            f"Copying the photos failed ({e}). The store is restored; its photos are not.",
            fix="Copy the backup's images folder to the store's -images folder by hand.",
        ) from e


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
            "obstacles": [dict(r) for r in query(queries.ALL_OBSTACLES)],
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
    _write_private(part, json.dumps(document, ensure_ascii=False).encode("utf-8"))
    part.replace(out / name)
    files = sorted(p for p in out.iterdir() if EXPORT_NAME.match(p.name) and p.is_file())
    removed = files[: max(0, len(files) - keep)]
    for old in removed:
        old.unlink()
    return {"ok": True, "path": str(out / name), "removed": [p.name for p in removed]}
