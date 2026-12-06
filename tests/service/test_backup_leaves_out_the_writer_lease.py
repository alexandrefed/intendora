"""A backup carries no writer lease of the live store.

relate-db 1.5.0 names the lease `.relate.writer`; the backup still left out the 1.3.0 name, so a copy of a running store held the lease of
the store it was copied from.
"""

import os

from conftest import mod


def _store(tmp_path):
    st = mod("store").open_store(str(tmp_path / "s"))
    mod("schema").ensure(st)
    return st


def test_the_copy_of_a_running_store_has_no_writer_lease(tmp_path):
    store = _store(tmp_path)
    try:
        assert os.path.exists(tmp_path / "s" / ".relate.writer")  # the live store holds it
        out = mod("ops.backup").backup(store, tmp_path / "backups", now=None)
        folder = next(p for p in (tmp_path / "backups").iterdir() if p.is_dir())
        names = {p.name for p in folder.rglob("*")}
        assert ".relate.writer" not in names, f"the backup {folder.name} holds the live store's lease"
        assert out
    finally:
        store.close()
