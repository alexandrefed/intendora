"""Step 1b, found by hand: a file that lists a node the store holds as archived revives it.

Load A; load B (A minus one child and its links) with retire_missing; load A again. The node comes back (`archived_at`
removed, one `changed` event whose before_json holds the old `archived_at`), and the retired link comes back as the SAME
link (same id, `ended_at` and `position_was` removed, position as the file says, one `changed` event), never as a
second link between the same two nodes. A returning position that another live child holds is refused before any write
with rule `one_node_per_position_under_a_parent` (GridFileInvalid; the command exits 2 with no traceback).
"""

import json
import re

import pytest
from test_loader_stores import (
    count,
    events_after,
    link_props,
    node_props,
    parsed,
    q,
    snapshot,
    without,
)

from conftest import mini_grid, mod


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "store"))
    yield s
    s.close()


RULE = "one_node_per_position_under_a_parent"


def load(store, data, **kw):
    return mod("loader").load_grid(store, data, **kw)


def retired_then_back(store, remove):
    """Load A, retire `remove` with B, return (A's snapshot, the stored link ids before, B's snapshot)."""
    load(store, mini_grid())
    first = snapshot(store)
    b = mini_grid()
    without(b, remove)
    load(store, b, retire_missing=True)
    return first, snapshot(store)


def test_a_retired_child_listed_again_is_revived_with_its_same_link(store):
    first, _ = retired_then_back(store, "g-lone")
    old_link = link_props(store, "g-lone", "g-a")["p"]
    assert old_link["ended_at"] is not None
    start = snapshot(store)
    result = load(store, mini_grid())
    assert "archived_at" not in node_props(store, "g-lone")["k"]
    assert count(store, "(:Node {id:'g-lone'})-[r:SUPPORTS]->(:Node {id:'g-a'})") == 1  # never a second link
    p = link_props(store, "g-lone", "g-a")
    assert p["p"]["id"] == old_link["id"]
    assert p["p"]["position"] == 3 and "ended_at" not in p["k"] and "position_was" not in p["k"]
    assert result.events == 2
    evs = events_after(store, start["seq"])
    assert len(evs) == 2 and {e["kind"] for e in evs} == {"changed"}
    node_ev = next(e for e in evs if not e["link_id"])
    link_ev = next(e for e in evs if e["link_id"])
    assert node_ev["node_id"] == "g-lone" and "archived_at" in parsed(node_ev["before"])
    assert "archived_at" not in parsed(node_ev["after"])
    assert link_ev["link_id"] == old_link["id"] and "ended_at" in parsed(link_ev["before"])
    after = snapshot(store)
    assert (after["nodes"], after["links"]) == (first["nodes"], first["links"])


def test_reloading_the_revived_file_once_more_writes_nothing(store):
    retired_then_back(store, "g-lone")
    load(store, mini_grid())
    before = snapshot(store)
    again = load(store, mini_grid())
    assert again.changed is False and again.events == 0 and snapshot(store) == before


def test_a_step_retired_out_of_a_quest_and_brought_back_has_its_place_again(store):
    first, _ = retired_then_back(store, "s-two")
    old = link_props(store, "s-two", "q-a", "STEP_OF")["p"]
    assert old.get("pos_was") == 2
    start = snapshot(store)
    load(store, mini_grid())
    assert "archived_at" not in node_props(store, "s-two")["k"]
    assert count(store, "(:Node {id:'s-two'})-[r:STEP_OF]->(:Node {id:'q-a'})") == 1
    p = link_props(store, "s-two", "q-a", "STEP_OF")
    assert p["p"]["pos"] == 2 and "pos_was" not in p["k"] and "ended_at" not in p["k"]
    evs = [e for e in events_after(store, start["seq"]) if e["node_id"] == "s-two"]
    assert len(evs) == 1 and "archived_at" in parsed(evs[0]["before"]) and "archived_at" not in parsed(evs[0]["after"])
    after = snapshot(store)
    assert (after["nodes"], after["links"]) == (first["nodes"], first["links"])
    before = snapshot(store)
    assert load(store, mini_grid()).changed is False and snapshot(store) == before


def hand_taken(store):
    """After g-lone is retired, a hand-made live link takes its old place (g-a, 3). The file that brings g-lone back does
    not list that link, so nothing in the load frees the place."""
    q(store, "MATCH (a:Node {id:'g-x1'}), (b:Node {id:'g-a'}) CREATE (a)-[:SUPPORTS "
             "{id:'l-by-hand', reason:'by hand', parent_id:'g-a', position:3, rank:9}]->(b)")  # fmt: skip
    return mini_grid()


def test_a_returning_position_that_another_live_child_holds_is_refused_before_any_write(store):
    retired_then_back(store, "g-lone")
    d = hand_taken(store)
    before = snapshot(store)
    with pytest.raises(mod("gridfile").GridFileInvalid) as err:
        load(store, d)
    assert any(p["rule"] == RULE and re.fullmatch(r"links\[\d+\]", p["path"]) for p in err.value.problems), (
        err.value.problems
    )
    assert snapshot(store) == before
    assert "archived_at" in node_props(store, "g-lone")["k"]  # nothing was revived


def test_the_command_refuses_a_returning_position_that_is_taken_with_exit_2(cli, tmp_path):
    s = tmp_path / "s"
    f = tmp_path / "a.json"
    f.write_text(json.dumps(mini_grid()))
    assert cli("load", f, "--store", s).returncode == 0
    b = mini_grid()
    without(b, "g-lone")
    f.write_text(json.dumps(b))
    assert cli("load", f, "--store", s, "--retire-missing").returncode == 0
    held = mod("store").open_store(str(s))
    try:
        d = hand_taken(held)
    finally:
        held.close()
    f.write_text(json.dumps(d))
    r = cli("load", f, "--store", s)
    assert r.returncode == 2, r.stdout + r.stderr
    assert RULE in r.stdout + r.stderr and "Traceback" not in r.stderr


def test_guard_a_node_never_archived_is_untouched_by_an_unchanged_reload(store):
    load(store, mini_grid())
    before = snapshot(store)
    assert load(store, mini_grid()).events == 0 and snapshot(store) == before
