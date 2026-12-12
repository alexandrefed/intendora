"""A copy of each committed demo store opens as it is. The `.relate.lock` and `.relate.writer` role markers in the store and its `wal` folder are part of the store: without them the database refuses to open it
("ambiguous legacy storage role"), so they stay tracked. The stores under demo/ are never opened in place: a copy is."""

import shutil

import pytest

from conftest import mod

ROOT_DEMO = __import__("pathlib").Path(__file__).resolve().parent.parent.parent / "demo"


@pytest.mark.parametrize("grid", ["build", "doug"])
def test_a_copy_of_the_committed_store_opens(tmp_path, grid):
    copy = tmp_path / "store"
    shutil.copytree(ROOT_DEMO / f"store-{grid}", copy)
    store = mod("store").open_store(str(copy))
    try:
        assert store.query("MATCH (n) RETURN count(n) AS n")[0]["n"] > 0
    finally:
        store.close()
