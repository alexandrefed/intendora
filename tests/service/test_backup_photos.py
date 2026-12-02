"""Photos travel with the nightly backup (night follow-up, node night-followups-photo-backup, 1 Dec). Written by the lead.

A photo lives in `<store>-images` beside the store (ops/photo.py). The backup copies that folder as `images/` in the same flushed job as the store, so
no upload lands inside the copy, and `restore-check.json` says how many photos the copy holds (`images`). A store with no photo folder backs up as
before (no `images/`, `images: 0`). A restore puts the photos back at `<store>-images`; the folder that was there is set aside as
`<store>-images.before-restore-<stamp>`, never deleted. A backup taken before this change holds no `images/`, and restoring it leaves the photos alone.
"""

import json
import pathlib
from datetime import UTC, datetime

import pytest
from support_record_and_patch import open_loaded

from conftest import mod

JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xd2\xcf \xff\xd9"
OTHER = JPEG[:-2] + b"\x00\xff\xd9"
AT = datetime(2026, 12, 9, 3, 0, tzinfo=UTC)
LATER = datetime(2026, 12, 9, 4, 0, tzinfo=UTC)


def photo(store, node_id, data=JPEG):
    return mod("ops.photo").set_node_image(store, node_id, data, "image/jpeg", actor="person", via="web")["result"][
        "image"
    ]


def images(folder):
    folder = pathlib.Path(folder)
    return {p.name: p.read_bytes() for p in folder.iterdir()} if folder.is_dir() else {}


def check_of(folder):
    return json.loads((pathlib.Path(folder) / "restore-check.json").read_text(encoding="utf-8"))


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


def test_a_backup_holds_the_photos_and_its_check_counts_them(store, tmp_path):
    name = photo(store, "g-a")
    out = mod("ops.backup").backup(store, tmp_path / "b", now=AT)
    assert images(pathlib.Path(out["path"]) / "images") == {name: JPEG}  # must-match: the photo, byte for byte
    assert check_of(out["path"])["images"] == 1


def test_a_store_with_no_photos_backs_up_as_before(store, tmp_path):
    out = mod("ops.backup").backup(store, tmp_path / "b", now=AT)
    assert out["ok"] is True and not (pathlib.Path(out["path"]) / "images").exists()
    assert check_of(out["path"])["images"] == 0


def test_a_restore_brings_the_photos_back_and_sets_the_old_folder_aside(tmp_path):
    s = open_loaded(tmp_path / "s")
    try:
        first = photo(s, "g-a")
        out = mod("ops.backup").backup(s, tmp_path / "b", now=AT)
        second = photo(s, "g-b", OTHER)
    finally:
        s.close()
    done = mod("ops.backup").restore(out["path"], tmp_path / "s", now=LATER)
    assert done["ok"] is True
    assert images(tmp_path / "s-images") == {first: JPEG}  # must-match: the photos of the backup, not the later one
    aside = tmp_path / "s-images.before-restore-20261209T040000Z"
    assert images(aside) == {first: JPEG, second: OTHER}  # nothing deleted


def test_restoring_a_backup_without_photos_leaves_the_photos_alone(tmp_path):
    s = open_loaded(tmp_path / "s")
    try:
        out = mod("ops.backup").backup(s, tmp_path / "b", now=AT)
        name = photo(s, "g-a")
    finally:
        s.close()
    mod("ops.backup").restore(out["path"], tmp_path / "s", now=LATER)
    assert images(tmp_path / "s-images") == {name: JPEG}
    assert not (tmp_path / "s-images.before-restore-20261209T040000Z").exists()
