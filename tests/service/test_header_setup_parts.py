"""Slice 12b7 (service half): `header.setup.parts`, the list the page draws `Setup questions` from. Written by the tester; the builder never edits tests/.

`header.setup.parts` is a list of `{id, label, offered, kept}`, built on the server from the same helpers that decide whether `open_session` is
allowed (`check_needs`) and whether a part is done (`is_done`, the `setup_kept` setting), in the script's order:
    absent    a part whose `needs` fail
    offered   true for a part whose needs hold and which is not kept
    kept      true if any run of it is kept (a kept part is listed, with `offered` false)
    scoped    a part about one goal (`block` and the like): one entry per goal that is offered or kept; `id` is the session id `open_session` takes
              (`block`) and `scope` is the goal's id (derived: `open_session` takes the two apart); `label` is the part's label plus the goal's title
The part ids, labels and needs are read from the script file, never typed. Must-refuse beside must-allow in every test.

Run:  uv run pytest -q tests/service/test_header_setup_parts.py
"""

import json
from pathlib import Path

import pytest
from support_keep_session import settings
from support_keepv2 import Sitting
from support_record_and_patch import CLOCK_MON, ORIGIN, day_body, new_key, post

SCRIPT = json.loads(
    (Path(__file__).resolve().parents[2] / "src" / "intendora" / "content" / "sessions-v2.json").read_text(
        encoding="utf-8"
    )
)
PARTS = {s["id"]: s for s in SCRIPT["sessions"]}
ORDER = list(PARTS)


def simple(part):
    """A part the tests can decide alone: its needs are only about other parts being kept (no goal in scope, no Habit, no repeat)."""
    needs = PARTS[part]["needs"]
    return set(needs) <= {"kept", "why", "note"} and not PARTS[part].get("repeat")


def offered(kept):
    return [
        i for i in PARTS if simple(i) and i not in kept and all(k in kept for k in PARTS[i]["needs"].get("kept", []))
    ]


def not_offered(kept):
    return [
        i
        for i in PARTS
        if simple(i) and i not in kept and any(k not in kept for k in PARTS[i]["needs"].get("kept", []))
    ]


def parts_of(store):
    return day_body(store)["header"]["setup"]["parts"]


def by_id(parts):
    return {p["id"]: p for p in parts if "scope" not in p}


@pytest.fixture
def sitting(tmp_path):
    s = Sitting(tmp_path / "sitting")
    yield s
    s.close()


def test_a_fresh_store_lists_only_the_first_part_and_it_is_offered(sitting):
    parts = parts_of(sitting.store)
    assert [p["id"] for p in parts] == ["centre"], parts  # must-refuse: no part whose needs fail
    assert set(parts[0]) >= {"id", "label", "offered", "kept"}
    assert parts[0]["label"] == PARTS["centre"]["label"]
    assert parts[0]["offered"] is True and parts[0]["kept"] is False  # must-allow


def test_after_the_centre_is_kept_it_is_listed_kept_and_the_parts_it_unlocks_are_offered(sitting):
    sitting.centre()
    parts = parts_of(sitting.store)
    ids = [p["id"] for p in parts]
    got = by_id(parts)
    assert got["centre"]["kept"] is True and got["centre"]["offered"] is False
    for part in offered({"centre"}):  # ring, the mornings, the cost part ...
        assert got[part]["offered"] is True and got[part]["kept"] is False, part
        assert got[part]["label"] == PARTS[part]["label"], part
    for gone in not_offered({"centre"}):
        assert gone not in ids, gone  # must-refuse: `start` needs the ring, `how-possible` the cost part
    assert "start" not in ids and "ring" in ids


def test_the_parts_come_in_the_scripts_order(sitting):
    sitting.centre()
    ids = [p["id"] for p in parts_of(sitting.store)]
    flat = [i for i in ids]
    assert flat == sorted(flat, key=ORDER.index), flat  # scoped entries of one part sit together at that part's place


def test_a_part_whose_needs_fail_is_absent_until_what_it_needs_is_kept_and_then_it_is_offered(sitting):
    sitting.centre()
    assert "start" not in [p["id"] for p in parts_of(sitting.store)]
    sitting.save("ring")
    sitting.keep("ring")
    got = by_id(parts_of(sitting.store))
    assert got["ring"]["kept"] is True and got["ring"]["offered"] is False
    assert got["start"]["offered"] is True and got["start"]["kept"] is False  # must-allow
    assert "ring" in got and "centre" in got


def test_a_part_about_one_goal_has_one_entry_per_goal_with_the_session_id_the_door_takes_and_the_goal_title(sitting):
    sitting.centre()
    sitting.save("ring")
    sitting.keep("ring")
    store = sitting.store
    related = {
        r["id"]: r["title"]
        for r in store.query(
            "MATCH (g:Goal) WHERE coalesce(g.centre, false) = false RETURN g.id AS id, g.title AS title"
        )
    }
    assert len(related) >= 3
    blocks = [p for p in parts_of(store) if p["id"] == "block"]
    assert {p["scope"] for p in blocks} == set(related), blocks  # one per goal, none for the centre
    assert len(blocks) == len(related)
    for p in blocks:
        assert p["label"].startswith(PARTS["block"]["label"]) and related[p["scope"]] in p["label"], p
        assert p["offered"] is True and p["kept"] is False, p
    assert all(isinstance(p["offered"], bool) and isinstance(p["kept"], bool) for p in parts_of(store))
    sitting.save("start")
    sitting.keep("start")
    sitting.save("block", scope="new:4.1.1")
    sitting.keep("block", scope=sitting.ids["new:4.1.1"])
    blocks = {p["scope"]: p for p in parts_of(store) if p["id"] == "block"}
    hull = sitting.ids["new:4.1.1"]
    assert blocks[hull]["kept"] is True and blocks[hull]["offered"] is False  # that goal's run is kept
    others = [p for g, p in blocks.items() if g != hull]
    assert others and all(
        p["offered"] is True and p["kept"] is False for p in others
    )  # twin: the other goals still offered


def test_the_patch_of_a_keep_carries_the_updated_list(tmp_path, client):
    sitting = Sitting(tmp_path / "patch")
    sitting.save("centre")
    from support_setup_drafts_and_tools import body, save

    save(sitting.store, body("1.4b", "Yes"))
    app = client(sitting.store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    before = by_id(app.get("/api/day").json()["header"]["setup"]["parts"])
    assert before["centre"]["offered"] is True and "ring" not in before
    r = post(
        app,
        "keep_session",
        {
            "session": "centre",
            "scope": "centre",
            "lines": [],
            "time_zone": "Europe/Lisbon",
            "idempotency_key": new_key(),
        },
    )
    assert r.status_code == 200, r.text
    parts = by_id(r.json()["patch"]["header"]["setup"]["parts"])
    assert parts["centre"]["kept"] is True and parts["centre"]["offered"] is False
    assert parts["ring"]["offered"] is True  # the part the Keep unlocked
    assert "start" not in parts  # must-refuse: still needs the ring
    assert "centre" in [str(k) for k in settings(sitting.store)["setup_kept"]]
    assert parts == by_id(app.get("/api/day").json()["header"]["setup"]["parts"])  # the patch and a fresh read agree
