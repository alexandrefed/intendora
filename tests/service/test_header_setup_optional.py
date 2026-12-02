"""`header.setup.parts` entries carry `optional` (step 13d2; the part list `Setup questions` draws). Written by the tester; the builder never edits tests/.

Each entry is `{id, label, offered, kept}` (and `scope` for a part done for a goal) today; it gains exactly one key, `optional`, `true` or `false`, taken from the script's own `optional` for that part (`help` is the one optional part of script 2.0).
Nothing else in an entry changes. `test_header.py`'s exact entries are widened by that key and nothing more.
"""

import json
from pathlib import Path

import pytest
from support_record_and_patch import day_body
from support_setup_position import kept, loaded

SCRIPT = json.loads(
    (Path(__file__).resolve().parents[2] / "src" / "intendora" / "content" / "sessions-v2.json").read_text(
        encoding="utf-8"
    )
)
PARTS = {p["id"]: p for p in SCRIPT["sessions"]}
BASE = {"id", "label", "offered", "kept"}


@pytest.fixture
def store(tmp_path):
    s = loaded(tmp_path)
    yield s
    s.close()


def parts(store):
    return day_body(store)["header"]["setup"]["parts"]


def test_every_entry_has_one_more_key_optional_and_nothing_else_changes(store):
    kept(store, "centre", "ring", "start", "block:g-a")
    entries = parts(store)
    assert len(entries) > 6
    for entry in entries:
        assert set(entry) in (BASE | {"optional"}, BASE | {"optional", "scope"}), entry
        assert isinstance(entry["optional"], bool), entry


def test_optional_is_the_scripts_own_for_that_part(store):
    kept(store, "centre")
    entries = {p["id"]: p for p in parts(store) if "scope" not in p}
    assert (
        entries["help"]["optional"] is True and PARTS["help"]["optional"] is True
    )  # the one optional part, offered after the centre
    assert entries["ring"]["optional"] is False and PARTS["ring"]["optional"] is False  # the twin
    for part_id, entry in entries.items():
        assert entry["optional"] is PARTS[part_id]["optional"], part_id
    assert (
        entries["centre"]["kept"] is True and entries["centre"]["offered"] is False
    )  # the rest of the entry is as it was
