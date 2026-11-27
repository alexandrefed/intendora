"""relate-db 1.3.0: a store written by relate-db 1.2.0 still opens, reads and backs up under the installed 1.3.0.

Written by the tester; the builder never edits tests/. The 1.2.0 store is written by a real relate-db 1.2.0 in a subprocess.
"""

import pathlib
import shutil
import subprocess
import textwrap

import pytest

from intendora import schema
from intendora.ops import backup as backup_mod
from intendora.store import Store

SCRIPT = textwrap.dedent(
    """
    import sys
    import relate

    db = relate.connect(sys.argv[1])
    cur = db.cursor()
    cur.execute("CREATE (:Goal {id:'g1', title:'Sail the Wren'})")
    db.commit()
    db.close()
    """
)


@pytest.fixture
def old_store(tmp_path):
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is not on PATH, so a relate-db 1.2.0 store cannot be written")
    script = tmp_path / "write_old_store.py"
    script.write_text(SCRIPT)
    path = tmp_path / "old-store"
    done = subprocess.run(
        [uv, "run", "-q", "--no-project", "--with", "relate-db==1.2.0", "python", "-I", str(script), str(path)],
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr
    assert path.exists()
    return path


GOALS = "MATCH (g:Goal) RETURN g.id AS id, g.title AS title"


def test_the_store_was_really_written_by_the_old_library_and_this_environment_is_new(old_store):
    import importlib.metadata

    assert importlib.metadata.version("relate-db") == "1.3.0"
    assert (old_store / ".relate").exists() or any(old_store.iterdir())


def test_an_old_store_reads_read_only_with_its_data_intact(old_store):
    store = Store(old_store, read_only=True)
    try:
        assert store.query(GOALS) == [{"id": "g1", "title": "Sail the Wren"}]
    finally:
        store.close()


def test_an_old_store_opens_as_writer_reads_and_takes_a_write(old_store):
    store = Store(old_store)
    try:
        assert store.query(GOALS) == [{"id": "g1", "title": "Sail the Wren"}]
        store.transaction(lambda tx: tx.query("CREATE (:Goal {id:'g2', title:'Mend the sail'})"))
        rows = sorted(store.query(GOALS), key=lambda r: r["id"])
        assert rows == [{"id": "g1", "title": "Sail the Wren"}, {"id": "g2", "title": "Mend the sail"}]
    finally:
        store.close()
    again = Store(old_store, read_only=True)
    try:
        assert len(again.query(GOALS)) == 2  # the write survived a close and reopen
    finally:
        again.close()


def test_a_backup_of_an_old_store_leaves_out_the_lease_file_and_opens_with_the_data(old_store, tmp_path):
    store = Store(old_store)
    try:
        schema.ensure(store)  # the app's own startup on an old store: its Meta record, constraints and index
        assert (old_store / ".cypherlite.writer").exists(), "the live writer holds its lease file"
        result = backup_mod.backup(store, tmp_path / "backups", label="relate-13")
    finally:
        store.close()
    copy = pathlib.Path(result["path"]) / "store"
    assert result["ok"] is True
    assert copy.is_dir()
    assert not (copy / ".cypherlite.writer").exists()
    assert (copy / "manifest.json").exists()
    reopened = Store(copy, read_only=True)
    try:
        assert reopened.query(GOALS) == [{"id": "g1", "title": "Sail the Wren"}]
    finally:
        reopened.close()
