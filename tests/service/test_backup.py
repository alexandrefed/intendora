"""Slice 3b: the store's new abilities, the counts, the restore check, the backup (in-process, through the command line, through the
service). Written by the tester; the builder never edits tests/. The names the tests expect are in the docstring of `support_backup_restore_export.py`.

Items marked "derived" are the tester's own reading of the architecture (AD-14, 7.8, 12) and of the plan's binding rules, not a
line of the brief. Every refusal here has a twin that must stay allowed.
"""

import json
import pathlib
import subprocess
import sys
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import relate
from support_backup_restore_export import (
    CHECK_FILE,
    FOUR,
    GIB,
    ORIGIN,
    add_raw_events,
    at,
    clean_env,  # noqa: F401  (autouse)
    closed_day_store,
    code_of,
    dated,
    day_store,
    demo_store,
    extra_event,
    fingerprint,
    folder_counts,
    free_port,
    live_counts,
    names,
    read_check,
    rule_of,
    run,
    serving_with,
    stage_broken_check,
    stage_check,
    stage_disk,
    stage_slow_copy,
    stamp_of,
    tree_size,
)
from support_record_and_patch import CLOCK_MON

from conftest import mod

COUNT_KEYS = {"nodes", "links", "events", "constraints", "drafts", "schema_version", "seq"}


def backup_of(*a, **kw):
    return mod("ops.backup").backup(*a, **kw)


# ================================================================ Store: path, flushed, read-only
def test_a_store_keeps_the_folder_it_was_opened_on(tmp_path):
    s = mod("store").open_store(str(tmp_path / "kept"))
    try:
        assert pathlib.Path(s.path) == tmp_path / "kept"
    finally:
        s.close()


def test_flushed_runs_its_work_on_the_owner_thread_and_returns_what_the_work_returns(tmp_path):
    store = day_store(tmp_path)
    try:
        owner = store.transaction(lambda tx: threading.get_ident())  # noqa: ARG005
        seen = []

        def work(tx):
            seen.append(threading.get_ident())
            return tx.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]

        got = store.flushed(work)
        assert seen == [owner] and owner != threading.get_ident()
        assert got == live_counts(store)["nodes"] > 0
    finally:
        store.close()


def test_flushed_work_runs_with_autocommit_on_while_a_transaction_does_not(tmp_path):
    store = day_store(tmp_path)
    try:

        def boom(key):
            def work(tx):
                tx.query("CREATE (d:Draft {key: $key}) RETURN d.key AS key", {"key": key})
                raise RuntimeError("after the write")

            return work

        with pytest.raises(RuntimeError):
            store.flushed(boom("kept-by-autocommit"))
        with pytest.raises(RuntimeError):
            store.transaction(boom("rolled-back"))  # the twin: a transaction keeps nothing
        kept = store.query("MATCH (d:Draft) RETURN d.key AS key")
        assert [r["key"] for r in kept] == ["kept-by-autocommit"]
    finally:
        store.close()


def test_flushed_holds_off_a_write_until_its_work_is_done(tmp_path):
    store = day_store(tmp_path)
    try:
        started, order = threading.Event(), []

        def work(tx):  # noqa: ARG001
            started.set()
            threading.Event().wait(0.4)
            order.append("work ends")

        t = threading.Thread(target=lambda: store.flushed(work))
        t.start()
        assert started.wait(5)
        store.transaction(lambda tx: order.append("write runs"))  # noqa: ARG005
        t.join(5)
        assert order == ["work ends", "write runs"]
    finally:
        store.close()


def test_an_error_in_flushed_work_reaches_the_caller_and_the_store_still_answers(tmp_path):
    store = day_store(tmp_path)
    try:
        with pytest.raises(ZeroDivisionError):
            store.flushed(lambda tx: 1 / 0)  # noqa: ARG005
        assert store.flushed(lambda tx: tx.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]) > 0
    finally:
        store.close()


def test_a_read_only_store_reads_and_refuses_every_write_and_the_default_open_still_writes(tmp_path):
    path = closed_day_store(tmp_path)
    first = mod("store").open_store(str(path))  # opened writable, as before: reads fine
    before = live_counts(first)
    first.close()
    ro = mod("store").open_store(str(path), read_only=True)
    try:
        assert ro.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"] == before["nodes"] > 0
        with pytest.raises(relate.Error):
            ro.query("CREATE (d:Draft {key: 'no'}) RETURN d.key AS key")
        with pytest.raises(relate.Error):
            ro.transaction(lambda tx: tx.query("CREATE (d:Draft {key: 'no'}) RETURN d.key AS key"))
        assert ro.query("MATCH (d:Draft) RETURN count(d) AS n")[0]["n"] == 0
    finally:
        ro.close()
    rw = mod("store").open_store(str(path))  # the twin: no `read_only` argument writes
    try:
        rw.query("CREATE (d:Draft {key: 'yes'}) RETURN d.key AS key")
        assert rw.query("MATCH (d:Draft) RETURN count(d) AS n")[0]["n"] == 1
    finally:
        rw.close()


def test_a_read_only_open_of_a_folder_that_is_not_a_store_is_refused_and_creates_nothing(tmp_path):
    with pytest.raises(relate.Error):
        mod("store").open_store(str(tmp_path / "nothing-here"), read_only=True)
    assert not (tmp_path / "nothing-here").exists()


def test_a_read_only_open_changes_no_file_of_the_store(tmp_path):
    path = closed_day_store(tmp_path)
    before = fingerprint(path)
    ro = mod("store").open_store(str(path), read_only=True)
    ro.query("MATCH (n:Node) RETURN count(n) AS n")
    ro.close()
    assert fingerprint(path) == before and before


# ================================================================ counts
def test_counts_has_exactly_the_seven_keys_and_each_equals_a_count_worked_out_by_hand(tmp_path):
    store = demo_store(tmp_path)  # the demo grid holds all four kinds of link
    try:
        store.query("CREATE (d:Draft {key: 'one-draft'}) RETURN d.key AS key")
        got = mod("ops.backup").counts(store.query)
        want = live_counts(store)
        assert set(got) == COUNT_KEYS
        assert got == want
        for kind in FOUR:  # a count of SUPPORTS alone would be smaller than the sum
            assert store.query(f"MATCH ()-[r:{kind}]->() RETURN count(r) AS n")[0]["n"] > 0, kind
        assert want["links"] > store.query("MATCH ()-[r:SUPPORTS]->() RETURN count(r) AS n")[0]["n"]
        assert want["drafts"] == 1 and want["nodes"] > 0 and want["events"] > 0 and want["constraints"] > 0
        assert want["schema_version"] == mod("model").SCHEMA_VERSION and want["seq"] == want["events"]
    finally:
        store.close()


def test_counts_works_on_the_query_of_a_flushed_job_and_on_the_stores_own_query(tmp_path):
    store = day_store(tmp_path)
    try:
        counts = mod("ops.backup").counts
        assert store.flushed(lambda tx: counts(tx.query)) == counts(store.query) == live_counts(store)
    finally:
        store.close()


def test_counts_moves_with_the_store(tmp_path):
    store = day_store(tmp_path)
    try:
        before = mod("ops.backup").counts(store.query)
        extra_event(store, 1)
        after = mod("ops.backup").counts(store.query)
        assert (after["events"], after["seq"]) == (before["events"] + 1, before["seq"] + 1)
        assert after["nodes"] == before["nodes"]
    finally:
        store.close()


# ================================================================ the restore check (a child process)
def run_check(folder):
    return subprocess.run(
        [sys.executable, "-m", "intendora.restore_check", str(folder)], capture_output=True, text=True, timeout=60
    )


def test_the_restore_check_prints_the_counts_of_a_store_folder_as_json_and_changes_nothing(tmp_path):
    store = demo_store(tmp_path)
    store.query("CREATE (d:Draft {key: 'one-draft'}) RETURN d.key AS key")
    want = live_counts(store)
    store.flushed(lambda tx: None)  # noqa: ARG005
    store.close()
    before = fingerprint(tmp_path / "d")
    done = run_check(tmp_path / "d")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == want
    assert want["drafts"] == 1 and want["links"] > 0
    assert fingerprint(tmp_path / "d") == before  # a read-only open writes nothing


def test_the_restore_check_of_something_that_is_not_a_store_prints_one_line_and_exits_2(tmp_path):
    for target in (tmp_path / "missing", tmp_path):  # a path with nothing there, and a folder that is no store
        done = run_check(target)
        assert done.returncode == 2, (target, done.stdout, done.stderr)
        text = (done.stdout + done.stderr).strip()
        assert text and len(text.splitlines()) == 1 and "Traceback" not in text
    assert not (tmp_path / "missing").exists()
    twin = closed_day_store(tmp_path, "real")
    assert run_check(twin).returncode == 0


# ================================================================ backup, in-process
def test_a_backup_makes_one_dated_folder_with_a_store_and_an_ok_check_that_matches_the_live_store(tmp_path):
    store = demo_store(tmp_path)
    try:
        before = live_counts(store)
        paris = datetime(2026, 12, 9, 12, 30, 15, tzinfo=ZoneInfo("Europe/Paris"))
        out = backup_of(store, tmp_path / "backups", now=paris)
        folder = tmp_path / "backups" / "20261209T113015Z"  # the service clock, in UTC
        assert names(tmp_path / "backups") == ["20261209T113015Z"]  # no `.part` is left behind
        assert out["ok"] is True and pathlib.Path(out["path"]) == folder and out["counts"] == before
        assert (folder / "store").is_dir()
        chk = read_check(folder)
        assert set(chk) == {"ok", "at", "live", "copy", "images"} and chk["ok"] is True
        assert chk["live"] == chk["copy"] == before
        assert datetime.fromisoformat(chk["at"])
        assert chk["live"]["nodes"] == store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"] > 0
        assert chk["live"]["events"] == store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"] > 0
        assert folder_counts(folder / "store", read_only=True)["events"] == before["events"]  # the copy opens read-only
        assert live_counts(store) == before  # a backup writes no event and does not move seq
    finally:
        store.close()


def test_a_backup_of_a_store_that_has_been_written_to_carries_every_event(tmp_path):
    store = day_store(tmp_path)
    try:
        for i in range(5):
            extra_event(store, i)
        want = live_counts(store)
        out = backup_of(store, tmp_path / "b", now=at(2026, 12, 9))
        assert out["counts"] == want and read_check(out["path"])["copy"] == want
        assert folder_counts(pathlib.Path(out["path"]) / "store", read_only=True) == want
    finally:
        store.close()


def test_a_backup_of_a_store_with_thousands_of_events_passes_its_check_and_the_copy_has_them_all(tmp_path):
    store = day_store(tmp_path)  # the small twin of the box's 50,000-event check, so this logic runs on every machine
    try:
        add_raw_events(store, 6000)
        want = live_counts(store)
        assert want["events"] > 6000 and want["seq"] == want["events"]
        out = backup_of(store, tmp_path / "b", now=at(2026, 12, 9))
        assert out["counts"] == want == read_check(out["path"])["copy"]
        assert folder_counts(pathlib.Path(out["path"]) / "store", read_only=True) == want
    finally:
        store.close()


def test_a_label_goes_on_the_folder_name_and_a_label_that_could_leave_the_folder_is_refused(tmp_path):
    store = day_store(tmp_path)
    try:
        ok = backup_of(store, tmp_path / "b", label="before-migration-1-to-2", now=at(2026, 12, 9))
        assert pathlib.Path(ok["path"]).name == "20261209T030000Z-before-migration-1-to-2"
        ok = backup_of(store, tmp_path / "b", label="before-load", now=at(2026, 12, 10))
        assert pathlib.Path(ok["path"]).name == "20261210T030000Z-before-load"
        listing = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
        for bad in ("../evil", "a/b"):  # derived: a label is a piece of a folder name, never a path
            with pytest.raises(mod("ops").OpError) as raised:
                backup_of(store, tmp_path / "b", label=bad, now=at(2026, 12, 11))
            assert code_of(raised.value) in ("invalid", "refused"), bad
        assert sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*")) == listing  # nothing made, nothing escaped
    finally:
        store.close()


def test_the_check_runs_in_a_child_python_process_with_a_timeout(tmp_path, monkeypatch):
    store = day_store(tmp_path)
    try:
        calls = stage_check(monkeypatch)  # runs the real child and changes nothing it prints
        backup_of(store, tmp_path / "b", now=at(2026, 12, 9))
        checks = [c for c in calls if "intendora.restore_check" in c[0]]
        assert len(checks) == 1
        args, kw = checks[0]
        assert args[0] == sys.executable and args[1:3] == ["-m", "intendora.restore_check"]
        assert args[3].endswith(".part/store")
        assert kw.get("timeout") == 120
    finally:
        store.close()


def test_a_failed_check_keeps_a_failed_folder_raises_unavailable_and_says_both_counts(tmp_path, monkeypatch):
    store = day_store(tmp_path)
    try:
        before = live_counts(store)
        stage_check(monkeypatch, events=777)
        with pytest.raises(mod("ops").Unavailable) as raised:
            backup_of(store, tmp_path / "b", now=at(2026, 12, 9))
        assert rule_of(raised.value) == "the_backup_did_not_open_the_same"
        assert str(before["events"]) in raised.value.message and str(before["events"] + 777) in raised.value.message
        assert names(tmp_path / "b") == ["20261209T030000Z.failed"]  # kept; no plain folder, no `.part`
        failed = tmp_path / "b" / "20261209T030000Z.failed"
        if (failed / CHECK_FILE).exists():
            assert read_check(failed).get("ok") is not True  # a failed folder never reads as a good one
        assert live_counts(store) == before
    finally:
        store.close()


def test_a_check_that_could_not_run_leaves_no_good_folder_and_no_half_made_one(tmp_path, monkeypatch):
    store = day_store(tmp_path)  # derived: a copy nobody could open is not a backup
    try:
        stage_broken_check(monkeypatch)
        with pytest.raises(mod("ops").OpError):
            backup_of(store, tmp_path / "b", now=at(2026, 12, 9))
        left = names(tmp_path / "b")
        assert "20261209T030000Z" not in left and not [n for n in left if n.endswith(".part")]
    finally:
        store.close()


def test_a_failed_backup_deletes_no_older_backup(tmp_path, monkeypatch):
    store = day_store(tmp_path)
    try:
        for day in (1, 2):
            backup_of(store, tmp_path / "b", keep=5, now=at(2026, 1, day))
        stage_check(monkeypatch, events=1)
        with pytest.raises(mod("ops").Unavailable):
            backup_of(store, tmp_path / "b", keep=1, now=at(2026, 1, 3))  # keep=1 would thin the two, were it a success
        assert dated(tmp_path / "b") == ["20260101T030000Z", "20260102T030000Z"]
    finally:
        store.close()


def test_there_is_a_refusal_for_a_disk_that_is_too_full_and_a_twin_that_has_room(tmp_path, monkeypatch):
    store = day_store(tmp_path)
    try:
        store.flushed(lambda tx: None)  # noqa: ARG005
        size = tree_size(store.path)
        assert size > 0
        for free in (
            10,
            GIB + size // 2,
            GIB + size + size // 2,
            2 * size + GIB // 2,
        ):  # under twice the store plus 1 GiB, four ways
            stage_disk(monkeypatch, free)
            with pytest.raises(mod("ops").OpError) as raised:
                backup_of(store, tmp_path / "b", now=at(2026, 12, 9))
            assert rule_of(raised.value) == "there_is_not_enough_disk_space_for_a_backup", free
            assert not (tmp_path / "b").exists() or names(tmp_path / "b") == []  # no folder and no `.part`
        stage_disk(monkeypatch, 2 * size + GIB + 16 * 1024 * 1024)
        out = backup_of(store, tmp_path / "b", now=at(2026, 12, 9))
        assert out["ok"] is True and names(tmp_path / "b") == ["20261209T030000Z"]
    finally:
        store.close()


def test_retention_keeps_the_newest_good_unlabelled_folders_and_removes_nothing_else(tmp_path):
    store = day_store(tmp_path)
    b = tmp_path / "b"
    try:
        backup_of(store, b, label="before-load", now=at(2025, 12, 1))  # labelled: never thinned
        (b / "notes").mkdir()
        (b / "notes" / "keep-me.txt").write_text("a foreign folder")
        (b / "README.txt").write_text("a foreign file")
        (b / "20250101T000000Z.failed").mkdir()  # a failed backup is kept
        (b / "20250101T000000Z.failed" / "x").write_text("x")
        (b / "20250102T000000Z.part").mkdir()  # a half-made one from a crash
        (b / "20250103T000000Z").mkdir()  # dated but its check says it is not good
        (b / "20250103T000000Z" / CHECK_FILE).write_text(json.dumps({"ok": False}))
        (b / "20250104T000000Z").mkdir()  # dated but has no check at all
        (b / "20270101T000000Z").mkdir()  # dated, no check, NEWER than every real backup: it must not count as a keeper
        for day in (1, 2, 3):
            backup_of(store, b, keep=2, now=at(2026, 1, day))
        assert names(b) == sorted(
            [
                "20251201T030000Z-before-load",
                "20250101T000000Z.failed",
                "20250102T000000Z.part",
                "20250103T000000Z",
                "20250104T000000Z",
                "20270101T000000Z",
                "20260102T030000Z",
                "20260103T030000Z",
                "notes",
                "README.txt",
            ]  # fmt: skip
        )  # the first of three good ones is gone: two kept
        assert (b / "notes" / "keep-me.txt").read_text() == "a foreign folder"
        assert (b / "20250101T000000Z.failed" / "x").exists()
        for kept in ("20260102T030000Z", "20260103T030000Z"):
            assert read_check(b / kept)["ok"] is True
    finally:
        store.close()


def test_with_fewer_backups_than_keep_nothing_is_removed(tmp_path):  # the twin of the retention test
    store = day_store(tmp_path)
    try:
        for day in (1, 2, 3):
            backup_of(store, tmp_path / "b", keep=3, now=at(2026, 1, day))
        assert dated(tmp_path / "b") == ["20260101T030000Z", "20260102T030000Z", "20260103T030000Z"]
    finally:
        store.close()


def test_a_second_backup_in_the_same_second_never_destroys_the_first(tmp_path):
    store = day_store(
        tmp_path
    )  # derived from "nothing is deleted except..."; whether it raises or renames is not pinned
    try:
        first = backup_of(store, tmp_path / "b", now=at(2026, 12, 9))
        try:
            backup_of(store, tmp_path / "b", now=at(2026, 12, 9))
        except (mod("ops").OpError, OSError):
            pass
        folder = pathlib.Path(first["path"])
        assert read_check(folder)["ok"] is True and (folder / "store").is_dir()
    finally:
        store.close()


# ================================================================ no write interleaves
def test_writes_sent_while_the_copy_is_made_wait_for_it_and_land_after_it(tmp_path, monkeypatch):
    store = day_store(tmp_path)
    try:
        base = live_counts(store)
        entered = stage_slow_copy(monkeypatch, 0.6)
        outcome, errors = {}, []

        def make_backup():
            try:
                outcome["out"] = backup_of(store, tmp_path / "b", now=at(2026, 12, 9))
            except BaseException as e:  # reported below
                errors.append(e)

        def write(i):
            try:
                extra_event(store, i)
            except BaseException as e:
                errors.append(e)

        bt = threading.Thread(target=make_backup)
        bt.start()
        assert entered.wait(10), "the copy never started"
        writers = [threading.Thread(target=write, args=(i,)) for i in range(20)]
        for t in writers:
            t.start()
        for t in [bt, *writers]:
            t.join(60)
        assert errors == []
        folder = pathlib.Path(outcome["out"]["path"])
        copy = folder_counts(folder / "store", read_only=True)
        assert copy == base  # none of the twenty is in the copy: the owner thread was busy copying
        assert read_check(folder)["live"] == read_check(folder)["copy"] == base
        assert live_counts(store)["events"] == base["events"] + 20  # and none was lost or refused
    finally:
        store.close()


def test_twenty_writes_racing_a_backup_leave_a_copy_that_holds_together(tmp_path):
    store = day_store(tmp_path)
    try:
        start, errors, outcome = threading.Event(), [], {}

        def write(i):
            start.wait()
            try:
                extra_event(store, i)
            except BaseException as e:
                errors.append(e)

        def make_backup():
            start.wait()
            try:
                outcome["out"] = backup_of(store, tmp_path / "b", now=at(2026, 12, 9))
            except BaseException as e:
                errors.append(e)

        threads = [threading.Thread(target=write, args=(i,)) for i in range(20)] + [
            threading.Thread(target=make_backup)
        ]
        for t in threads:
            t.start()
        start.set()
        for t in threads:
            t.join(60)
        assert errors == []
        folder = pathlib.Path(outcome["out"]["path"])
        copy = folder_counts(folder / "store", read_only=True)
        top = rows_of(folder / "store", "MATCH (e:Event) RETURN max(e.seq) AS top")[0]["top"]
        assert copy["seq"] == top == copy["events"]  # Meta.seq, the highest event and the event count agree in the copy
        chk = read_check(folder)
        assert chk["ok"] is True and chk["live"] == chk["copy"] == copy
        assert live_counts(store)["events"] == live_counts(store)["seq"] >= copy["events"]
    finally:
        store.close()


def rows_of(path, cypher):
    s = mod("store").open_store(str(path), read_only=True)
    try:
        return s.query(cypher)
    finally:
        s.close()


# ================================================================ the command line, in-process
def test_backup_on_a_free_store_goes_to_the_backups_folder_beside_it_and_prints_the_result_as_json(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    r = run(capsys, "backup", "--store", path, "--json")
    assert r.code == 0, r.text
    body = r.json()
    assert body["ok"] is True
    folders = dated(tmp_path / "backups")
    assert len(folders) == 1 and pathlib.Path(body["path"]) == tmp_path / "backups" / folders[0]
    assert body["counts"] == read_check(body["path"])["live"] == folder_counts(path)


def test_backup_takes_a_label_and_a_backup_folder(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    r = run(capsys, "backup", "--store", path, "--backup-dir", tmp_path / "elsewhere", "--label", "before-load")
    assert r.code == 0, r.text
    assert [n for n in names(tmp_path / "elsewhere") if n.endswith("-before-load")]
    assert not (tmp_path / "backups").exists()


def test_backup_takes_a_keep_count(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    seed = day_store(tmp_path, "seed")
    try:
        for day in (1, 2, 3):
            backup_of(seed, tmp_path / "elsewhere", keep=9, now=at(2026, 1, day))
    finally:
        seed.close()
    r = run(capsys, "backup", "--store", path, "--backup-dir", tmp_path / "elsewhere", "--keep", "2")
    assert r.code == 0, r.text
    left = dated(tmp_path / "elsewhere")  # the new one (today's real date) and the newest of the three seeded
    assert len(left) == 2 and left[0] == "20260103T030000Z"


def test_backup_with_a_label_that_is_a_path_exits_2_and_makes_nothing(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    listing = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
    r = run(capsys, "backup", "--store", path, "--label", "../evil")
    assert r.code == 2, r.text
    assert sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*")) == listing
    assert run(capsys, "backup", "--store", path, "--label", "before-load").code == 0  # the twin


# ================================================================ the command line, through the service
def test_backup_on_a_held_store_goes_through_the_service_and_lands_in_its_own_backup_folder(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    with serving_with(path, tmp_path) as url:
        r = run(capsys, "backup", "--store", path, "--url", url, "--json")
        assert r.code == 0, r.text
        folders = dated(tmp_path / "backups")  # the default: the parent of the store, then `backups`
        assert len(folders) == 1 and r.json()["ok"] is True
        assert read_check(tmp_path / "backups" / folders[0])["ok"] is True
        r = run(capsys, "backup", "--url", url, "--label", "before-load")  # no --store at all: the service, too
        assert r.code == 0, r.text
        assert any(n.endswith("-before-load") for n in names(tmp_path / "backups"))


def test_naming_a_backup_folder_while_the_service_holds_the_store_exits_2_and_makes_nothing(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    with serving_with(path, tmp_path) as url:
        r = run(capsys, "backup", "--store", path, "--url", url, "--backup-dir", tmp_path / "mine")
        assert r.code == 2 and "the_running_service_keeps_its_own_backup_folder" in r.text
        assert not (tmp_path / "mine").exists() and not (tmp_path / "backups").exists()
        r = run(capsys, "backup", "--store", path, "--url", url)  # the twin: without it, the same command works
        assert r.code == 0, r.text


def test_the_service_started_with_a_backup_folder_uses_it(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    with serving_with(path, tmp_path, "--backup-dir", tmp_path / "chosen") as url:
        assert run(capsys, "backup", "--url", url).code == 0
    assert len(dated(tmp_path / "chosen")) == 1 and not (tmp_path / "backups").exists()


def test_a_service_that_is_not_answering_is_reported_not_a_traceback(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    store = mod("store").open_store(str(path))  # held by this process, so the command must try the service
    try:
        r = run(capsys, "backup", "--store", path, "--url", f"http://127.0.0.1:{free_port()}")
        assert r.code == 4 and "Traceback" not in r.text, r.text  # EXIT["unreachable"], as today's commands
    finally:
        store.close()


# ================================================================ the service: POST /api/backup
def app_for(client, store, tmp_path, **kw):
    kw.setdefault("allowed_origins", [ORIGIN])
    kw.setdefault("clock", CLOCK_MON)
    return client(store, backup_dir=str(tmp_path / "b"), **kw)


def post(c, body=None, origin=ORIGIN, **headers):
    h = ({"Origin": origin} if origin else {}) | headers
    return c.post("/api/backup", json={} if body is None else body, headers=h)


def test_a_post_makes_a_backup_named_from_the_service_clock_and_returns_its_result(tmp_path, client):
    store = day_store(tmp_path)
    try:
        before = live_counts(store)
        r = post(app_for(client, store, tmp_path))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ok"] is True and body["counts"] == before
        assert pathlib.Path(body["path"]) == tmp_path / "b" / stamp_of(CLOCK_MON)
        assert read_check(body["path"])["ok"] is True
        assert live_counts(store) == before  # no event, seq unmoved
    finally:
        store.close()


def test_a_post_with_the_command_line_header_and_no_origin_makes_a_backup_too(tmp_path, client):
    store = day_store(tmp_path)
    try:
        r = post(app_for(client, store, tmp_path), origin=None, **{"Intendora-Client": "cli"})
        assert r.status_code == 200 and len(dated(tmp_path / "b")) == 1
    finally:
        store.close()


def test_a_post_takes_a_label(tmp_path, client):
    store = day_store(tmp_path)
    try:
        r = post(app_for(client, store, tmp_path), {"label": "before-load"})
        assert r.status_code == 200, r.text
        assert pathlib.Path(r.json()["path"]).name == stamp_of(CLOCK_MON) + "-before-load"
    finally:
        store.close()


def test_a_keep_in_the_post_beats_the_apps_own(tmp_path, client):
    store = day_store(tmp_path)
    seed = day_store(tmp_path, "seed")
    try:
        for day in (1, 2, 3):
            backup_of(seed, tmp_path / "b", keep=9, now=at(2026, 1, day))
        r = post(app_for(client, store, tmp_path, keep=30), {"keep": 2})
        assert r.status_code == 200, r.text
        assert dated(tmp_path / "b") == ["20260103T030000Z", stamp_of(CLOCK_MON)]
    finally:
        store.close()
        seed.close()


def test_the_app_keep_is_the_default_when_the_request_names_none(tmp_path, client):
    store = day_store(tmp_path)
    seed = day_store(tmp_path, "seed")
    try:
        for day in (1, 2, 3):
            backup_of(seed, tmp_path / "b", keep=9, now=at(2026, 1, day))
        assert post(app_for(client, store, tmp_path, keep=2)).status_code == 200
        assert dated(tmp_path / "b") == ["20260103T030000Z", stamp_of(CLOCK_MON)]
    finally:
        store.close()
        seed.close()


@pytest.mark.parametrize(
    "body",
    [
        {"label": "../evil"},
        {"label": "a/b"},
        {"label": 5},
        {"keep": 0},
        {"keep": -1},
        {"keep": "3"},
        {"kepp": 2},
        [],
        "x",
    ],
)
def test_a_post_with_a_body_that_is_not_what_the_brief_allows_is_refused_and_makes_nothing(tmp_path, client, body):
    store = day_store(tmp_path)
    try:
        c = app_for(client, store, tmp_path)
        r = c.post("/api/backup", json=body, headers={"Origin": ORIGIN})  # derived: the body is {} or {label, keep}
        assert r.status_code == 422 and r.json()["ok"] is False, (r.status_code, r.text)
        assert not (tmp_path / "b").exists() or names(tmp_path / "b") == []
        assert post(c).status_code == 200  # the twin: {} still works on the same app
    finally:
        store.close()


def test_a_post_is_refused_without_a_backup_folder_configured(tmp_path, client):
    store = day_store(tmp_path)
    try:
        c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)  # no backup_dir
        r = post(c)
        assert r.status_code == 503 and r.json()["error"]["rule"] == "backups_are_not_configured"
    finally:
        store.close()


def test_a_post_from_another_origin_is_refused_and_one_from_this_app_is_not(tmp_path, client):
    store = day_store(tmp_path)
    try:
        c = app_for(client, store, tmp_path)
        r = post(c, origin="http://evil.example")
        assert r.status_code == 403 and r.json()["error"]["rule"] == "a_write_must_come_from_this_app"
        assert not (tmp_path / "b").exists() or names(tmp_path / "b") == []
        assert post(c).status_code == 200
    finally:
        store.close()


def test_a_get_to_the_backup_address_makes_no_backup(tmp_path, client):
    store = day_store(tmp_path)
    try:
        c = app_for(client, store, tmp_path)
        r = c.get("/api/backup", headers={"Origin": ORIGIN})
        assert r.status_code == 405 and not (tmp_path / "b").exists()
        assert post(c).status_code == 200
    finally:
        store.close()


def test_a_failed_check_over_http_is_the_unavailable_shape_and_keeps_the_failed_folder(tmp_path, client, monkeypatch):
    store = day_store(tmp_path)
    try:
        c = app_for(client, store, tmp_path)
        stage_check(monkeypatch, events=777)
        r = post(c)
        assert r.status_code == 503 and r.json()["error"]["rule"] == "the_backup_did_not_open_the_same"
        assert names(tmp_path / "b") == [stamp_of(CLOCK_MON) + ".failed"]
    finally:
        store.close()


def test_a_post_while_the_page_keeps_working(tmp_path, client):  # a backup does not stop the service answering
    store = day_store(tmp_path)
    try:
        c = app_for(client, store, tmp_path)
        assert post(c).status_code == 200
        assert c.get("/api/day").status_code == 200
        assert post(c, {"label": "again"}).status_code == 200
    finally:
        store.close()
