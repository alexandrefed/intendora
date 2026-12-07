"""Step 1, review findings: reloading an EDITED file keeps the store and the event log true.

Each test loads demo-grid.json, then loads an edited copy of the parsed dict, and asserts the store AND the events.
Names the builder must provide: the refusal for a type change is the package's `GridFileInvalid` (raised by
`intendora.loader.load_grid`) carrying a problem with rule `a_node_type_never_changes` and path `nodes[i].type`; the
command exits 2 with that rule id in its output and no Python traceback. A load result has `.changed` (False when it
wrote nothing) and `.events`. Removal of nodes or links missing from the file is NOT tested here (decided in step 1b).
"""

import json

import pytest
import relate

from conftest import DEMO, mod


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "store"))
    yield s
    s.close()


@pytest.fixture
def loaded(store, demo):
    mod("loader").load_grid(store, demo)
    return store


def q(store, cypher, **params):
    return store.query(cypher, params)


def load(store, data):
    return mod("loader").load_grid(store, data)


def seq(store):
    return q(store, "MATCH (m:Meta {key:'schema'}) RETURN m.seq AS s")[0]["s"]


def event_count(store):
    return q(store, "MATCH (e:Event) RETURN count(e) AS c")[0]["c"]


def events_after(store, seq_before):
    return q(
        store,
        "MATCH (e:Event) WHERE e.seq > $s RETURN e.seq AS seq, e.kind AS kind, e.actor AS actor, e.via AS via, "
        "e.node_id AS node_id, e.link_id AS link_id, e.before_json AS before, e.after_json AS after ORDER BY e.seq",
        s=seq_before,
    )


def node(d, node_id):
    return next(n for n in d["nodes"] if n["id"] == node_id)


def link(d, frm, to):
    return next(x for x in d["links"] if x["type"] == "SUPPORTS" and x["from"] == frm and x["to"] == to)


def stored_link(store, frm, to):
    rows = q(
        store,
        "MATCH (a:Node {id:$f})-[r:SUPPORTS]->(b:Node {id:$t}) RETURN properties(r) AS p, keys(r) AS k",
        f=frm,
        t=to,
    )
    assert len(rows) == 1, rows
    return rows[0]


def parsed(text):
    return json.loads(text) if text else {}


def assert_quiet_reload(store, data):
    """Guard: loading the same (edited) file again says nothing changed and writes no event."""
    before_events, before_seq = event_count(store), seq(store)
    result = load(store, data)
    assert result.changed is False and result.events == 0
    assert event_count(store) == before_events and seq(store) == before_seq


# ---------------------------------------------------------------- 1. a position set to null
def test_a_position_set_to_null_is_cleared_and_recorded_as_one_changed_event(loaded, demo):
    start = seq(loaded)
    assert stored_link(loaded, "g-pantry", "g-kitchen")["p"]["position"] == 2
    link(demo, "g-pantry", "g-kitchen")["position"] = None
    result = load(loaded, demo)
    assert "position" not in stored_link(loaded, "g-pantry", "g-kitchen")["k"]
    new = events_after(loaded, start)
    assert len(new) == 1, new
    e = new[0]
    assert (e["kind"], e["actor"], e["via"]) == ("changed", "person", "loader")
    assert e["link_id"] == stored_link(loaded, "g-pantry", "g-kitchen")["p"]["id"]
    assert parsed(e["before"]).get("position") == 2
    assert parsed(e["after"]).get("position") is None
    assert result.changed is True and result.events == 1
    assert_quiet_reload(loaded, demo)


def test_the_command_does_not_say_nothing_changed_when_a_position_is_cleared(cli, demo, tmp_path):
    assert cli("load", DEMO, "--store", tmp_path / "s").returncode == 0
    link(demo, "g-pantry", "g-kitchen")["position"] = None
    f = tmp_path / "edited.json"
    f.write_text(json.dumps(demo))
    r = cli("load", f, "--store", tmp_path / "s")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "nothing changed" not in (r.stdout + r.stderr).lower()
    again = cli("load", f, "--store", tmp_path / "s")  # must-allow beside it: the same file again does say so
    assert again.returncode == 0 and "nothing changed" in (again.stdout + again.stderr).lower()


# ---------------------------------------------------------------- 2. a position moved to a free one
def test_a_position_moved_to_a_free_one_records_the_old_and_the_new(loaded, demo):
    start = seq(loaded)
    link(demo, "g-pantry", "g-kitchen")["position"] = 7  # 7 is free under the centre
    load(loaded, demo)
    assert stored_link(loaded, "g-pantry", "g-kitchen")["p"]["position"] == 7
    new = events_after(loaded, start)
    assert len(new) == 1, new
    assert new[0]["kind"] == "changed" and new[0]["link_id"]
    assert parsed(new[0]["before"]).get("position") == 2
    assert parsed(new[0]["after"]).get("position") == 7
    assert_quiet_reload(loaded, demo)


# ---------------------------------------------------------------- 3. two children swap positions (guard)
def test_two_children_swapping_positions_are_both_stored_with_two_events(loaded, demo):
    start = seq(loaded)
    meals, pantry = link(demo, "g-meals", "g-kitchen"), link(demo, "g-pantry", "g-kitchen")
    assert (meals["position"], pantry["position"]) == (1, 2)
    meals["position"], pantry["position"] = 2, 1
    load(loaded, demo)
    assert stored_link(loaded, "g-meals", "g-kitchen")["p"]["position"] == 2
    assert stored_link(loaded, "g-pantry", "g-kitchen")["p"]["position"] == 1
    new = events_after(loaded, start)
    assert len(new) == 2 and {e["kind"] for e in new} == {"changed"}
    assert_quiet_reload(loaded, demo)


def test_a_position_swap_records_each_links_old_and_new_position(loaded, demo):
    start = seq(loaded)
    meals, pantry = link(demo, "g-meals", "g-kitchen"), link(demo, "g-pantry", "g-kitchen")
    meals["position"], pantry["position"] = 2, 1
    load(loaded, demo)
    new = events_after(loaded, start)
    by_link = {e["link_id"]: e for e in new}
    meals_id = stored_link(loaded, "g-meals", "g-kitchen")["p"]["id"]
    pantry_id = stored_link(loaded, "g-pantry", "g-kitchen")["p"]["id"]
    assert set(by_link) == {meals_id, pantry_id}
    assert (
        parsed(by_link[meals_id]["before"]).get("position"),
        parsed(by_link[meals_id]["after"]).get("position"),
    ) == (1, 2)
    assert (
        parsed(by_link[pantry_id]["before"]).get("position"),
        parsed(by_link[pantry_id]["after"]).get("position"),
    ) == (2, 1)


# ---------------------------------------------------------------- 4 and 5. steps and quests
def step_links(store, step_id):
    return q(
        store,
        "MATCH (s:Step {id:$i})-[r:STEP_OF]->(qq:Node) RETURN qq.id AS quest, r.quest_id AS quest_id, r.pos AS pos",
        i=step_id,
    )


def test_a_step_moved_to_another_quest_keeps_exactly_one_step_of_link(loaded, demo):
    demo["nodes"].append(
        {"id": "q-spare", "type": "Quest", "title": "A spare quest", "important": False, "urgent": False,
         "owner": "person", "result": "Something delivered."}
    )  # fmt: skip
    demo["links"].append(
        {
            "type": "SUPPORTS",
            "from": "q-spare",
            "to": "g-kitchen",
            "reason": "Room for steps.",
            "position": 7,
            "rank": 9,
        }
    )
    next(x for x in demo["links"] if x["type"] == "STEP_OF" and x["step"] == "s-watch-video").update(
        quest="q-spare", pos=1
    )
    assert [r["quest"] for r in step_links(loaded, "s-watch-video")] == [
        "q-knife"
    ]  # before: one link, to the old quest
    load(loaded, demo)
    rows = step_links(loaded, "s-watch-video")
    assert [(r["quest"], r["quest_id"], r["pos"]) for r in rows] == [("q-spare", "q-spare", 1)]
    still = q(loaded, "MATCH (s:Step)-[r:STEP_OF]->(:Quest {id:'q-knife'}) RETURN s.id AS s ORDER BY s.id")
    assert [r["s"] for r in still] == ["s-buy-knife", "s-practice-cuts"]  # the others stay
    assert_quiet_reload(loaded, demo)


def test_two_steps_of_one_quest_swapping_their_places_load_and_are_stored_swapped(loaded, demo):
    links = {x["step"]: x for x in demo["links"] if x["type"] == "STEP_OF"}
    assert (links["s-buy-knife"]["pos"], links["s-watch-video"]["pos"]) == (1, 2)
    links["s-buy-knife"]["pos"], links["s-watch-video"]["pos"] = 2, 1
    load(loaded, demo)  # must not raise a raw IntegrityError
    assert [(r["quest"], r["pos"]) for r in step_links(loaded, "s-buy-knife")] == [("q-knife", 2)]
    assert [(r["quest"], r["pos"]) for r in step_links(loaded, "s-watch-video")] == [("q-knife", 1)]
    assert [(r["quest"], r["pos"]) for r in step_links(loaded, "s-practice-cuts")] == [("q-knife", 3)]
    assert_quiet_reload(loaded, demo)


# ---------------------------------------------------------------- 6. a node's type never changes
def retype(demo):
    n = node(demo, "s-clean-out")  # a Step that supports the pantry goal; a Habit may support a Goal too
    n.update(
        type="Habit", minimum="Open one jar.", daily_target=1, mode="count", time_slots=[], schedule={"kind": "daily"}
    )
    return next(i for i, x in enumerate(demo["nodes"]) if x["id"] == "s-clean-out")


def snapshot(store):
    return (
        q(store, "MATCH (n:Node) RETURN count(n) AS c")[0]["c"],
        q(store, "MATCH ()-[r]->() RETURN count(r) AS c")[0]["c"],
        event_count(store),
        seq(store),
    )


def test_a_changed_node_type_is_refused_and_nothing_is_written(loaded, demo):
    before = snapshot(loaded)
    assert before[0] == 19 and before[2] == 36
    idx = retype(demo)
    with pytest.raises(mod("gridfile").GridFileInvalid) as err:
        load(loaded, demo)
    assert any(
        p["rule"] == "a_node_type_never_changes" and p["path"] == f"nodes[{idx}].type" for p in err.value.problems
    ), err.value.problems
    assert snapshot(loaded) == before
    labels = q(loaded, "MATCH (n:Node {id:'s-clean-out'}) RETURN labels(n) AS l")[0]["l"]
    assert sorted(labels) == ["Node", "Step"]
    retype_back = json.loads(DEMO.read_text())  # must-allow beside it: the unedited file still loads, quietly
    assert load(loaded, retype_back).changed is False


def test_the_command_refuses_a_changed_node_type_with_exit_2_and_no_traceback(cli, demo, tmp_path):
    assert cli("load", DEMO, "--store", tmp_path / "s").returncode == 0
    retype(demo)
    f = tmp_path / "edited.json"
    f.write_text(json.dumps(demo))
    r = cli("load", f, "--store", tmp_path / "s")
    assert r.returncode == 2, r.stdout + r.stderr
    assert "a_node_type_never_changes" in r.stdout + r.stderr
    assert "Traceback" not in r.stderr
    s = mod("store").open_store(str(tmp_path / "s"))
    try:
        assert snapshot(s)[0] == 19 and snapshot(s)[2] == 36
    finally:
        s.close()


# ---------------------------------------------------------------- 7. a failure in the middle of a load
TITLES = {"g-meals": "Cooking suppers", "g-pantry": "Pantry in order", "m-shop-list": "A shopping list I trust"}


def poisoned(demo, store):
    """Edit the file so it renames three nodes (earlier statements) and adds a child at (g-kitchen, 7); then, behind the
    loader's back, a hand-made link takes (g-kitchen, 7) so the database refuses the new child's link. The validator
    cannot foresee it: the file alone is valid."""
    for node_id in TITLES:
        node(demo, node_id)["title"] = "Renamed " + node_id
    demo["nodes"].append(
        {"role": "later", "id": "g-late", "type": "Goal", "title": "A late goal", "important": False, "urgent": False, "owner": "person",
         "live": True, "test_of_done": "x"}
    )  # fmt: skip
    demo["links"].append(
        {"type": "SUPPORTS", "from": "g-late", "to": "g-kitchen", "reason": "r", "position": 7, "rank": 9}
    )
    assert mod("gridfile").validate(demo) == []
    store.query(
        "MATCH (a:Node {id:'m-dinner-party-2'}), (b:Node {id:'g-kitchen'}) "
        "CREATE (a)-[:SUPPORTS {id:'l-by-hand', reason:'by hand', parent_id:'g-kitchen', position:7, rank:9}]->(b)"
    )


def titles(store):
    rows = q(store, "MATCH (n:Node) WHERE n.id IN $ids RETURN n.id AS id, n.title AS t", ids=list(TITLES))
    return {r["id"]: r["t"] for r in rows}


def test_a_failure_in_the_middle_of_a_load_writes_nothing(loaded, demo):
    original = json.loads(DEMO.read_text())
    poisoned(demo, loaded)
    before = snapshot(loaded)
    with pytest.raises((relate.IntegrityError, mod("gridfile").GridFileInvalid)):
        load(loaded, demo)
    assert titles(loaded) == TITLES  # none of the three renames landed
    assert q(loaded, "MATCH (n:Node {id:'g-late'}) RETURN count(n) AS c")[0]["c"] == 0
    assert snapshot(loaded) == before  # same nodes, links, events and Meta.seq
    result = load(loaded, original)  # and the store is still in step with the original file
    assert result.changed is False and result.events == 0
    assert snapshot(loaded) == before


def test_the_command_fails_cleanly_when_the_database_refuses_mid_load(cli, demo, tmp_path):
    path = tmp_path / "s"
    assert cli("load", DEMO, "--store", path).returncode == 0
    s = mod("store").open_store(str(path))
    try:
        poisoned(demo, s)
        before = snapshot(s)
    finally:
        s.close()
    f = tmp_path / "edited.json"
    f.write_text(json.dumps(demo))
    r = cli("load", f, "--store", path)
    assert r.returncode != 0, r.stdout + r.stderr
    assert "Traceback" not in r.stderr
    s = mod("store").open_store(str(path))
    try:
        assert titles(s) == TITLES and snapshot(s) == before
    finally:
        s.close()
    again = cli("load", DEMO, "--store", path)
    assert again.returncode == 0 and "nothing changed" in (again.stdout + again.stderr).lower()


# ---------------------------------------------------------------- 8. guard on a plain edit
def test_a_plain_title_edit_then_the_same_file_again_is_quiet(loaded, demo):
    node(demo, "g-meals")["title"] = "Cooking supper every day"
    assert load(loaded, demo).events == 1
    assert_quiet_reload(loaded, demo)
