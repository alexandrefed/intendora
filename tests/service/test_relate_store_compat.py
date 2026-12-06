"""relate-db 1.5.0: a store written by relate-db 1.3.0 opens, takes writes, backs up and restores under the installed 1.5.0.

The 1.3.0 store is written by a real relate-db 1.3.0 in a subprocess, with the app's own schema statements, so it is what the box holds today.
What 1.5.0 changed for us (probed before this file was written): a store carries `.relate.lock` / `.relate.writer` markers; a 1.3.0 store
(`.cypherlite.*` markers) is adopted in place at its first WRITABLE open, and a READ-ONLY open of a store not yet adopted is refused. The service
opens its store writable before anything else, so the live store is adopted at the first start. A backup taken under 1.3.0 is not, and the restore
check opens the restored copy read-only: so a restore adopts the copy first. The adoption is one-way: relate-db 1.3.0 refuses an adopted store
("explicit offline migration required"), so going back past this upgrade means restoring the backup taken before it.
"""

import json
import pathlib
import shutil
import subprocess
import textwrap

import pytest

from intendora import model, schema
from intendora.ops import backup as backup_mod
from intendora.store import Store

SCRIPT = textwrap.dedent(
    """
    import json, sys
    import relate

    db = relate.connect(sys.argv[1])
    cur = db.cursor()
    for statement, params in json.loads(sys.argv[2]):
        cur.execute(statement, params or {})
        db.commit()
    db.close()
    """
)
GOALS = "MATCH (g:Goal) RETURN g.id AS id, g.title AS title"
LEGACY = (".cypherlite.lock", ".cypherlite.writer")


@pytest.fixture
def old_store(tmp_path):
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is not on PATH, so a relate-db 1.3.0 store cannot be written")
    script = tmp_path / "write_old_store.py"
    script.write_text(SCRIPT)
    path = tmp_path / "old-store"
    statements = [[s, None] for s in schema.DDL]
    statements += [
        [schema.META, {"version": model.SCHEMA_VERSION}],
        ["CREATE (:Goal {id:'g1', title:'Sail the Wren', role:'ring'})", None],
    ]
    done = subprocess.run(
        [
            uv,
            "run",
            "-q",
            "--no-project",
            "--with",
            "relate-db==1.3.0",
            "python",
            "-I",
            str(script),
            str(path),
            json.dumps(statements),
        ],
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr
    return path


def counts_of(path):
    store = Store(path)
    try:
        return backup_mod.counts(store.query)
    finally:
        store.close()


def test_the_store_was_written_by_1_3_0_and_this_environment_is_1_5_0(old_store):
    import importlib.metadata

    assert importlib.metadata.version("relate-db") == "1.5.0"
    assert (old_store / ".cypherlite.lock").exists()  # must-match: the old library's own marker


def test_an_old_store_opens_writable_reads_and_takes_a_write(old_store):
    store = Store(old_store)
    try:
        assert store.query(GOALS) == [{"id": "g1", "title": "Sail the Wren"}]
        store.transaction(lambda tx: tx.query("CREATE (:Goal {id:'g2', title:'Mend the sail', role:'ring'})"))
    finally:
        store.close()
    again = Store(old_store, read_only=True)
    try:
        assert len(again.query(GOALS)) == 2  # the write survived a close and reopen
    finally:
        again.close()


def test_the_first_writable_open_adopts_the_store_and_then_it_reads_read_only(old_store):
    Store(old_store).close()
    names = {p.name for p in old_store.iterdir()}
    assert ".relate.lock" in names and not names & set(LEGACY)
    store = Store(old_store, read_only=True)
    try:
        assert store.query(GOALS) == [{"id": "g1", "title": "Sail the Wren"}]
    finally:
        store.close()


def test_the_live_store_backs_up_and_the_copy_opens_read_only(old_store, tmp_path):
    store = Store(old_store)
    try:
        schema.ensure(store)
        result = backup_mod.backup(store, tmp_path / "backups", label="relate-15")
    finally:
        store.close()
    copy = pathlib.Path(result["path"]) / "store"
    assert result["ok"] is True
    reopened = Store(copy, read_only=True)
    try:
        assert reopened.query(GOALS) == [{"id": "g1", "title": "Sail the Wren"}]
    finally:
        reopened.close()


def test_a_backup_taken_under_1_3_0_restores_under_1_5_0(old_store, tmp_path):
    folder = tmp_path / "backups" / "20261130T004500Z"
    shutil.copytree(
        old_store, folder / "store", ignore=shutil.ignore_patterns(".cypherlite.writer")
    )  # as the 1.3.0 backup copied it
    twin = tmp_path / "twin"
    shutil.copytree(old_store, twin)
    expected = counts_of(twin)
    check = {"ok": True, "at": "2026-11-30T00:45:00+00:00", "live": expected, "copy": expected}
    (folder / "restore-check.json").write_text(json.dumps(check), encoding="utf-8")
    done = backup_mod.restore(folder, tmp_path / "s")
    assert done["ok"] is True and done["counts"] == expected  # must-match
    store = Store(tmp_path / "s", read_only=True)
    try:
        assert store.query(GOALS) == [{"id": "g1", "title": "Sail the Wren"}]
    finally:
        store.close()
    assert (folder / "store" / ".cypherlite.lock").exists(), "the backup itself is left as it was"
