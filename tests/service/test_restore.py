"""Slice 3b: `intendora restore`, offline only. Written by the tester; the builder never edits tests/.

The drill of the plan ("Decisions" 4), in tests: take a backup, record one more Done, close the store, restore. The four PASS
conditions are each a test below: the counts printed equal the backup's `copy`; the store no longer holds the last Done;
`<store>.before-restore-<stamp>` exists and still holds it; nothing was deleted.
Items marked "derived" are the tester's own reading; "tester's choice" marks a name the brief left open.
"""

import json
import pathlib
import shutil

import pytest
from support_backup_restore_export import (
    CHECK_FILE,
    HELD,
    at,
    clean_env,  # noqa: F401  (autouse)
    day_store,
    extra_event,
    files_under,
    fingerprint,
    folder_counts,
    live_counts,
    read_check,
    run,
    serving_with,
    stage_check,
)

from conftest import mod

NOT_A_BACKUP = "this_is_not_a_backup_folder"


def made(tmp_path, after=1):
    """(store path, backup folder, counts at the backup): a store with some events, backed up, then `after` more Dones, closed."""
    store = day_store(tmp_path)
    try:
        for i in range(3):
            extra_event(store, i)
        out = mod("ops.backup").backup(store, tmp_path / "b", now=at(2026, 12, 9))
        at_backup = live_counts(store)
        for j in range(after):
            extra_event(store, 100 + j)
    finally:
        store.close()
    return tmp_path / "s", pathlib.Path(out["path"]), at_backup


def before_restore(tmp_path, name="s"):
    return sorted(tmp_path.glob(f"{name}.before-restore-*"))


def relocated(tmp_path, rel, old, new):  # noqa: ARG001
    """Where a file of the old store is expected after the store folder was renamed."""
    return rel.replace(old + "/", new + "/", 1) if rel.startswith(old + "/") else rel


# ================================================================ the drill
def test_restore_puts_the_backup_in_place_and_keeps_the_old_store_beside_it(tmp_path, capsys):
    path, folder, at_backup = made(tmp_path)
    assert folder_counts(path)["events"] == at_backup["events"] + 1
    listing, backup_prints = files_under(tmp_path), fingerprint(folder)
    r = run(capsys, "restore", folder, "--store", path, "--json")
    assert r.code == 0, r.text
    assert r.json()["ok"] is True  # tester's choice: --json prints the result with `ok`
    assert r.json()["counts"] == read_check(folder)["copy"]  # tester's choice: and the copy's counts, under `counts`
    assert folder_counts(path) == at_backup  # 1: the store is the backup's; 2: the last Done is gone from it
    (old,) = before_restore(tmp_path)  # 3: the old store is kept beside it...
    assert folder_counts(old)["events"] == at_backup["events"] + 1  # ...and still holds the last Done
    after = files_under(tmp_path)  # 4: nothing was deleted
    for rel in listing:
        assert relocated(tmp_path, rel, "s", old.name) in after, f"{rel} was deleted"
    assert fingerprint(folder) == backup_prints  # the backup itself is not touched


def test_restore_without_json_prints_something_and_exits_0(tmp_path, capsys):
    path, folder, _ = made(tmp_path)
    r = run(capsys, "restore", folder, "--store", path)
    assert r.code == 0 and r.out.strip(), r.text


def test_a_restored_store_opens_for_writing_and_carries_on_numbering(tmp_path, capsys):
    path, folder, at_backup = made(tmp_path)
    assert run(capsys, "restore", folder, "--store", path).code == 0
    store = mod("store").open_store(str(path))  # the copy carries no lease that stops a writer
    try:
        out = extra_event(store, 999)
        assert out["events"][0]["seq"] == at_backup["seq"] + 1
        assert live_counts(store)["events"] == at_backup["events"] + 1
    finally:
        store.close()


def test_restore_into_a_place_with_no_store_makes_one_and_no_before_restore_folder(tmp_path, capsys):
    _, folder, at_backup = made(tmp_path)
    target = tmp_path / "fresh"
    r = run(capsys, "restore", folder, "--store", target)
    assert r.code == 0, r.text
    assert folder_counts(target) == at_backup and before_restore(tmp_path, "fresh") == []


def test_two_restores_a_moment_apart_keep_both_old_stores(tmp_path):
    path, folder, at_backup = made(tmp_path)
    restore = mod("ops.backup").restore
    restore(folder, path, now=at(2026, 12, 10))
    store = mod("store").open_store(str(path))
    extra_event(store, 500)
    extra_event(store, 501)
    store.close()
    restore(folder, path, now=at(2026, 12, 11))
    olds = before_restore(tmp_path)
    assert len(olds) == 2
    assert sorted(folder_counts(o)["events"] for o in olds) == [at_backup["events"] + 1, at_backup["events"] + 2]
    assert folder_counts(path) == at_backup


def test_a_second_restore_in_the_same_second_never_destroys_the_first_old_store(tmp_path):
    path, folder, at_backup = made(tmp_path)  # derived from "it never deletes"; raising or renaming is not pinned
    restore = mod("ops.backup").restore
    restore(folder, path, now=at(2026, 12, 10))
    (first,) = before_restore(tmp_path)
    store = mod("store").open_store(str(path))
    extra_event(store, 500)
    store.close()
    try:
        restore(folder, path, now=at(2026, 12, 10))
    except (mod("ops").OpError, OSError):
        pass
    assert first.is_dir() and folder_counts(first)["events"] == at_backup["events"] + 1


# ================================================================ held store: nothing moves
def test_restore_on_a_store_this_process_holds_exits_5_with_the_exact_sentence_and_moves_nothing(tmp_path, capsys):
    path, folder, at_backup = made(tmp_path)
    holder = mod("store").open_store(str(path))
    try:
        listing = sorted(p.name for p in tmp_path.iterdir())
        r = run(capsys, "restore", folder, "--store", path)
        assert r.code == 5 and r.err.strip() == HELD, r.text
        assert sorted(p.name for p in tmp_path.iterdir()) == listing and before_restore(tmp_path) == []
        assert live_counts(holder)["events"] == at_backup["events"] + 1  # the holder still has its store, in its place
    finally:
        holder.close()
    assert run(capsys, "restore", folder, "--store", path).code == 0  # the twin: free again, the same command works


def test_restore_while_the_service_holds_the_store_exits_5_and_moves_nothing(tmp_path, capsys):
    path, folder, at_backup = made(tmp_path)
    with serving_with(path, tmp_path) as url:
        listing = sorted(p.name for p in tmp_path.iterdir() if not p.name.endswith(".log"))
        r = run(capsys, "restore", folder, "--store", path)
        assert r.code == 5 and r.err.strip() == HELD, r.text
        assert sorted(p.name for p in tmp_path.iterdir() if not p.name.endswith(".log")) == listing
        assert run(capsys, "today", "--url", url, "--json").code == 0  # the service still answers from its own store


# ================================================================ not a backup folder
def _empty(tmp_path):
    (tmp_path / "empty").mkdir()
    return tmp_path / "empty"


def _store_without_check(tmp_path, folder):
    target = tmp_path / "no-check"
    target.mkdir()
    shutil.copytree(folder / "store", target / "store")
    return target


def _check_not_ok(tmp_path, folder):
    target = tmp_path / "not-ok"
    target.mkdir()
    shutil.copytree(folder / "store", target / "store")
    (target / CHECK_FILE).write_text(json.dumps({**read_check(folder), "ok": False}))
    return target


def _check_but_no_store(tmp_path, folder):
    target = tmp_path / "no-store"
    target.mkdir()
    (target / CHECK_FILE).write_text((folder / CHECK_FILE).read_text())
    return target


def _a_bare_store(
    tmp_path,  # noqa: ARG001
    folder,  # noqa: ARG001
):  # what `<store>.before-restore-<stamp>` is: a store folder, with no check beside it
    return folder / "store"


CASES = {
    "an empty folder": lambda t, f: _empty(t),  # noqa: ARG005
    "a store and no check file": _store_without_check,
    "a check file that says ok false": _check_not_ok,
    "an ok check file and no store": _check_but_no_store,
    "a bare store folder": _a_bare_store,
}


@pytest.mark.parametrize("case", list(CASES))
def test_a_folder_that_is_not_a_backup_is_refused_with_exit_2_and_nothing_moves(tmp_path, capsys, case):
    path, folder, _ = made(tmp_path)
    bad = CASES[case](tmp_path, folder)
    listing = sorted(p.name for p in tmp_path.iterdir())
    r = run(capsys, "restore", bad, "--store", path)
    assert r.code == 2 and NOT_A_BACKUP in r.text, (r.code, r.text)
    assert sorted(p.name for p in tmp_path.iterdir()) == listing and before_restore(tmp_path) == []
    assert run(capsys, "restore", folder, "--store", path).code == 0  # the twin: the real backup folder is taken


def test_a_failed_backup_folder_cannot_be_restored(tmp_path, capsys, monkeypatch):
    store = day_store(tmp_path)
    try:
        with monkeypatch.context() as staged:
            stage_check(staged, events=777)
            with pytest.raises(mod("ops").Unavailable):
                mod("ops.backup").backup(store, tmp_path / "b", now=at(2026, 12, 9))
    finally:
        store.close()
    (failed,) = [p for p in (tmp_path / "b").iterdir() if p.name.endswith(".failed")]
    target = tmp_path / "t"
    r = run(capsys, "restore", failed, "--store", target)
    assert r.code == 2 and NOT_A_BACKUP in r.text and not target.exists()


def test_a_folder_that_does_not_exist_is_refused_with_exit_2(tmp_path, capsys):
    path, _, _ = made(tmp_path)
    listing = sorted(p.name for p in tmp_path.iterdir())
    r = run(capsys, "restore", tmp_path / "nowhere", "--store", path)
    assert r.code == 2, r.text
    assert sorted(p.name for p in tmp_path.iterdir()) == listing


# ================================================================ the restore check after the copy
def test_a_restore_that_does_not_open_the_same_exits_2_and_leaves_both_folders(tmp_path, capsys, monkeypatch):
    path, folder, at_backup = made(tmp_path)
    calls = stage_check(
        monkeypatch, events=5
    )  # the copy, once in place, opens with other counts than the backup's `copy`
    r = run(capsys, "restore", folder, "--store", path)
    assert r.code == 2, r.text
    assert len([c for c in calls if "intendora.restore_check" in c[0]]) == 1
    (old,) = before_restore(tmp_path)  # both folders are left: the old store...
    assert folder_counts(old)["events"] == at_backup["events"] + 1
    assert path.is_dir() and (folder / "store").is_dir()  # ...and the copy that did not match; the backup is untouched


def test_a_backup_whose_own_check_file_disagrees_with_its_store_is_not_restored_silently(tmp_path, capsys):
    path, folder, at_backup = made(tmp_path)
    chk = read_check(folder)
    chk["copy"]["events"] += 1  # the file claims a store that the folder does not hold
    (folder / CHECK_FILE).write_text(json.dumps(chk))
    r = run(capsys, "restore", folder, "--store", path)
    assert r.code == 2, r.text  # derived: the comparison is with the backup's `copy` counts, as the brief says
    (old,) = before_restore(tmp_path)  # nothing was removed: the old store is kept, with its last Done
    assert folder_counts(old)["events"] == at_backup["events"] + 1
    assert (folder / "store").is_dir() and path.is_dir()
