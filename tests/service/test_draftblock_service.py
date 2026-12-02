"""The draft block, the service half: the read side that feeds it, and the promise that no grid read returns a draft.
Written by the tester; the builder never edits tests/. The screen is the shell's: tests/browser/test_setup_keep_app.py and
tests/browser/test_setup_sitting_b_app.py.

What stays: the script read carries the drafts the block is drawn from, no grid read returns a draft, and the grid reads do not change when the
places are answered. The checks that read the old page's module files (`draftblock_12b4.js` and its stylesheet) retired with those files; the copy
of this file as it was is in `_retired-20261129/`.
"""

import json

import pytest
from support_keepv2 import TITLES, Sitting, entries, save_entries
from support_record_and_patch import CLOCK_MON
from support_setup_drafts_and_tools import body, read, save

from conftest import ROOT

STATIC = ROOT / "src" / "intendora" / "web" / "static"


def ring_waiting(path, with_places=True):
    """The centre is kept and the `ring` drafts wait; `with_places=False` leaves 4.6 (the places) unanswered."""
    sitting = Sitting(path)
    sitting.save("centre")
    save(sitting.store, body("1.4b", "Yes"))
    sitting.keep("centre")
    ring = [e for e in entries("ring") if with_places or e["id"] != "4.6"]
    save_entries(sitting.store, ring, {}, sitting.who)
    return sitting.store


@pytest.fixture
def store(tmp_path):
    s = ring_waiting(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def store_no_places(tmp_path):
    s = ring_waiting(tmp_path / "s2", with_places=False)
    yield s
    s.close()


# ---------------------------------------------------------------- the read side: no grid read returns a draft
def _drafts_of(store):
    out = read(store, "ring", "centre")
    return out["drafts"]


def test_the_script_read_carries_the_drafts_the_block_is_drawn_from(store):
    drafts = _drafts_of(store)
    places = [d for d in drafts if d["question"] == "4.6"]
    assert len(places) == 1 and places[0]["value"] == {"new:4.1.1": 2, "new:4.1.4": 3, "new:4.2.1": 8}, drafts
    titles = {d["value"] for d in drafts if d["question"] == "4.1"}
    assert set(TITLES.values()) - {TITLES["new:4.2.1"]} <= titles, titles


def test_no_grid_read_returns_a_draft(client, store):
    c = client(store, clock=CLOCK_MON)
    drafts = _drafts_of(store)
    secrets = [d["key"] for d in drafts] + [d["value"] for d in drafts if isinstance(d["value"], str)]
    secrets += [h for h in ("new:4.1.1", "new:4.1.4", "new:4.2.1")]
    for path in ("/api/day", "/api/grid"):
        r = c.get(path)
        assert r.status_code == 200, (path, r.text)
        text = json.dumps(r.json())
        for s in secrets:
            assert s not in text, f"{path} returned a draft: {s!r}"
    cells = {x["cell"]: x["node_id"] for x in c.get("/api/day").json()["cells"]}
    assert [n for cell, n in cells.items() if n and cell != "5-5"] == [], "drafts put no square around the centre"


def test_the_grid_reads_do_not_change_when_the_places_are_answered(client, tmp_path):
    """Must-allow twin: the occupied cells of the day read are the same with and without the places draft (ids differ per store)."""
    with_places, without = ring_waiting(tmp_path / "a"), ring_waiting(tmp_path / "b", with_places=False)
    try:
        occupied = []
        for st in (with_places, without):
            cells = client(st, clock=CLOCK_MON).get("/api/day").json()["cells"]
            occupied.append(sorted(x["cell"] for x in cells if x["node_id"]))
        assert occupied[0] == occupied[1] == ["5-5"], occupied
    finally:
        with_places.close()
        without.close()
