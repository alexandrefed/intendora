"""A failed migration must not fill the disk (tasks 3586d9f4 and ea635d86): one backup per version pair, thinned labelled, failed and part copies,
and no endless restart loop.

The launchd job restarts on a failing exit about every ten seconds. Each start used to take another full backup before the migration and
every `.failed` or `.part` copy stayed for ever.
"""

import pathlib
from datetime import UTC, datetime
from unittest import mock

import pytest
from support_backup_restore_export import names
from test_startup_backup import make_store, serve

from conftest import mod

LABEL = "before-migration-1-to-4"


@pytest.fixture
def listening(monkeypatch):
    """The service starts without listening: `uvicorn.run` does nothing."""
    monkeypatch.setattr(mod("web.app").uvicorn, "run", lambda *_args, **_kw: None)


def stamp(day):
    return datetime(2026, 12, day, 3, 0, 0, tzinfo=UTC)


def backup_folders(store_path):
    return [n for n in names(pathlib.Path(store_path).parent / "backups") if n.endswith(LABEL)]


def test_a_failed_migration_retried_five_times_leaves_one_backup(listening, tmp_path, demo, capsys, monkeypatch):
    s = make_store(tmp_path / "store", demo, version=1)
    real = mod("schema").ensure

    def failing(store):
        raise RuntimeError("the migration broke")

    monkeypatch.setattr(mod("schema"), "ensure", failing)
    codes = [serve(capsys, "--store", s)[0] for _ in range(5)]
    assert len(backup_folders(s)) == 1, backup_folders(s)
    assert not [n for n in names(pathlib.Path(s).parent / "backups") if n.endswith((".failed", ".part"))]
    assert codes[0] != 0 and codes[1] != 0 and codes[2] != 0, codes
    assert codes[3] == 0 and codes[4] == 0, (
        f"after three failures the service stops with an exit code the launcher will not restart: {codes}"
    )
    monkeypatch.setattr(mod("schema"), "ensure", real)


def test_the_stop_says_what_happened_and_does_not_try_again(listening, tmp_path, demo, capsys, monkeypatch):
    s = make_store(tmp_path / "store", demo, version=1)
    monkeypatch.setattr(mod("schema"), "ensure", mock.Mock(side_effect=RuntimeError("broke")))
    for _ in range(3):
        serve(capsys, "--store", s)
    code, out = serve(capsys, "--store", s)
    assert code == 0 and "failed 3 times" in out and "version 1 to" in out, out
    assert mod("schema").ensure.call_count == 3, "the fourth start did not try the migration again"


def test_a_different_version_pair_is_tried_again_and_a_good_run_clears_the_count(
    listening, tmp_path, demo, capsys, monkeypatch
):
    s = make_store(tmp_path / "store", demo, version=1)
    real = mod("schema").ensure
    monkeypatch.setattr(mod("schema"), "ensure", mock.Mock(side_effect=RuntimeError("broke")))
    serve(capsys, "--store", s)
    monkeypatch.setattr(mod("schema"), "ensure", real)
    assert serve(capsys, "--store", s)[0] == 0  # the twin: the migration works, the store is served
    assert not (pathlib.Path(s).parent / "backups" / "migration-attempts.json").exists()


def make_labelled(root, store, label, days):
    for d in days:
        mod("ops.backup").backup(store, root, label=label, now=stamp(d))


def test_thinning_keeps_the_newest_good_copies_of_each_label_and_the_newest_failed_ones(tmp_path, demo):
    store = mod("store").open_store(str(tmp_path / "store"))
    try:
        mod("loader").load_grid(store, demo)
        root = tmp_path / "b"
        make_labelled(root, store, LABEL, range(1, 7))
        make_labelled(root, store, "before-load", [1, 2])
        for d in (1, 2, 3, 4):
            (root / f"2026120{d}T040000Z-{LABEL}.failed").mkdir()
            (root / f"2026120{d}T040000Z-{LABEL}.part").mkdir()
        mod("ops.backup").backup(store, root, label=LABEL, now=stamp(7))
        left = names(root)
        good = [n for n in left if n.endswith(LABEL) and not n.endswith((".failed", ".part"))]
        assert good == [f"2026120{d}T030000Z-{LABEL}" for d in (5, 6, 7)], good  # the newest three
        assert [n for n in left if n.endswith(".failed")] == [f"2026120{d}T040000Z-{LABEL}.failed" for d in (3, 4)]
        assert [n for n in left if n.endswith(".part")] == [f"2026120{d}T040000Z-{LABEL}.part" for d in (3, 4)]
        assert [n for n in left if n.endswith("before-load")] == [f"2026120{d}T030000Z-before-load" for d in (1, 2)]
    finally:
        store.close()


def test_thinning_never_removes_the_only_good_copy(tmp_path, demo):
    store = mod("store").open_store(str(tmp_path / "store"))
    try:
        mod("loader").load_grid(store, demo)
        root = tmp_path / "b"
        make_labelled(root, store, LABEL, [1])
        for d in range(2, 8):
            (root / f"2026120{d}T040000Z-{LABEL}.failed").mkdir()
        mod("ops.backup").backup(store, root, label="before-load", now=stamp(9))
        assert f"20261201T030000Z-{LABEL}" in names(root)
    finally:
        store.close()


def test_has_good_ignores_a_failed_or_part_copy(tmp_path, demo):
    store = mod("store").open_store(str(tmp_path / "store"))
    try:
        mod("loader").load_grid(store, demo)
        root = tmp_path / "b"
        (root / f"20261201T030000Z-{LABEL}.failed").mkdir(parents=True)
        assert mod("ops.backup").has_good(root, LABEL) is False
        make_labelled(root, store, LABEL, [2])
        assert mod("ops.backup").has_good(root, LABEL) is True
    finally:
        store.close()


def test_an_old_copy_from_an_earlier_series_does_not_stand_in_for_a_backup_of_todays_data(
    listening, tmp_path, demo, capsys, monkeypatch
):
    """A store restored from an older copy, then used, then updated: the weeks-old labelled copy exists, but no update has failed yet, so today's data is copied."""
    s = make_store(tmp_path / "store", demo, version=1)
    held = mod("store").open_store(str(s))
    try:
        old_copy = mod("ops.backup").backup(held, pathlib.Path(s).parent / "backups", label=LABEL, now=stamp(1))["path"]
    finally:
        held.close()
    assert pathlib.Path(old_copy).is_dir()
    monkeypatch.setattr(mod("schema"), "ensure", mock.Mock(side_effect=RuntimeError("broke")))
    serve(capsys, "--store", s)
    assert len(backup_folders(s)) == 2, backup_folders(s)  # the old one and a new one
    serve(capsys, "--store", s)
    assert len(backup_folders(s)) == 2, "the second try of the same series takes no third copy"
