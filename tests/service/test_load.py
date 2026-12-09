"""Step 1: the loader writes a validated grid into a real Relate store.

Every test uses a throwaway store under tmp_path and the real relate-db. Expected numbers were counted by hand from
tests/fixtures/demo-grid.json (19 nodes; 14 SUPPORTS, 1 REQUIRES, 1 BLOCKS, 3 STEP_OF) and from build-grid.json
(27 nodes; 19 SUPPORTS, 3 STEP_OF; step 1b refreshed it).

Event contract (ruled by the coordinator, architecture 7.5 and 7.6): the loader appends exactly one `changed` event per
node (properties node_id, no link_id, and an ON link to the node), exactly one per SUPPORTS, REQUIRES or BLOCKS link
(property link_id), and exactly one for the Settings record (no node_id, no link_id, ON the Settings record). Meta gets
none. A STEP_OF link has no id, so it is recorded in its Step's event (no event of its own). The demo therefore writes
19 + 16 + 1 = 36 events, the build grid 27 + 19 + 1 = 47. `before_json` and `after_json` are JSON text holding the node's stored properties, `title` among them.
"""

import json
import re
import subprocess
import sys

import pytest
import relate

from conftest import DEMO, mod

SENTINEL = "sentinel-note-text-7731"


# ---------------------------------------------------------------- helpers
@pytest.fixture
def store(tmp_path):
    """An open store in tmp_path/store; closed at the end so a second connection can be tried."""
    s = mod("store").open_store(str(tmp_path / "store"))
    yield s
    s.close()


def q(store, cypher, **params):
    return store.query(cypher, params)


def one(store, cypher, **params):
    rows = q(store, cypher, **params)
    assert len(rows) == 1, rows
    return rows[0]


def count(store, match):
    return one(store, f"MATCH {match} RETURN count(*) AS c")["c"]


def load(store, data):
    return mod("loader").load_grid(store, data)


@pytest.fixture
def loaded(store, demo):
    load(store, demo)
    return store


def events(store):
    return q(
        store,
        "MATCH (e:Event) RETURN e.seq AS seq, e.kind AS kind, e.actor AS actor, e.via AS via, "
        "e.idempotency_key AS key, e.node_id AS node_id, e.link_id AS link_id, "
        "e.before_json AS before, e.after_json AS after, toString(e.at) AS at, toString(e.day) AS day ORDER BY e.seq",
    )


def node_events(store):
    return [e for e in events(store) if e["node_id"] and not e["link_id"]]


def settings_events(store):
    return [e for e in events(store) if not e["node_id"] and not e["link_id"]]


def link_events(store):
    return [e for e in events(store) if e["link_id"]]


def snapshot(store):
    return {
        "nodes": count(store, "(n:Node)"),
        "links": count(store, "()-[r]->() WHERE type(r) IN ['SUPPORTS','REQUIRES','BLOCKS','STEP_OF']"),
        "events": count(store, "(e:Event)"),
        "seq": one(store, "MATCH (m:Meta {key:'schema'}) RETURN m.seq AS s")["s"],
    }


def node_props(store, node_id):
    return one(store, "MATCH (n:Node {id:$id}) RETURN properties(n) AS p, keys(n) AS k", id=node_id)


def live_predecessor(store, node_id):
    """The id the node follows, read from its live FOLLOWS link (None when it follows nothing)."""
    rows = q(
        store,
        "MATCH (:Node {id:$id})-[r:FOLLOWS]->(p:Node) WHERE r.ended_at IS NULL RETURN p.id AS id",
        id=node_id,
    )
    return rows[0]["id"] if rows else None


def link_props(store, frm, to, type_="SUPPORTS"):
    return one(
        store,
        f"MATCH (a:Node {{id:$f}})-[r:{type_}]->(b:Node {{id:$t}}) RETURN properties(r) AS p, keys(r) AS k",
        f=frm,
        t=to,
    )


# ---------------------------------------------------------------- what is written
def test_loading_the_demo_creates_the_expected_counts_per_label(loaded):
    assert count(loaded, "(n:Node)") == 19
    assert count(loaded, "(n:Goal)") == 5
    assert count(loaded, "(n:Milestone)") == 4
    assert count(loaded, "(n:Quest)") == 1
    assert count(loaded, "(n:Step)") == 4
    assert count(loaded, "(n:Habit)") == 5
    assert (
        count(loaded, "(n:Node) WHERE NOT n:Goal AND NOT n:Milestone AND NOT n:Quest AND NOT n:Step AND NOT n:Habit")
        == 0
    )


def test_every_node_carries_node_and_exactly_its_type_label(loaded, demo):
    for n in demo["nodes"]:
        labels = one(loaded, "MATCH (x:Node {id:$id}) RETURN labels(x) AS l", id=n["id"])["l"]
        assert sorted(labels) == sorted(["Node", n["type"]]), (n["id"], labels)


def test_link_counts_by_type(loaded):
    assert count(loaded, "()-[r:SUPPORTS]->()") == 14
    assert count(loaded, "()-[r:REQUIRES]->()") == 1
    assert count(loaded, "()-[r:BLOCKS]->()") == 1
    assert count(loaded, "()-[r:STEP_OF]->()") == 3


def test_a_step_is_linked_to_its_quest_with_its_place(loaded):
    rows = q(
        loaded,
        "MATCH (s:Step)-[r:STEP_OF]->(q:Quest {id:'q-knife'}) RETURN s.id AS s, r.pos AS pos, r.quest_id AS qid ORDER BY r.pos",
    )
    assert [(r["s"], r["pos"], r["qid"]) for r in rows] == [
        ("s-buy-knife", 1, "q-knife"),
        ("s-watch-video", 2, "q-knife"),
        ("s-practice-cuts", 3, "q-knife"),
    ]


def test_a_habit_schedule_is_stored_flattened(loaded):
    daily = node_props(loaded, "h-cook-supper")
    assert daily["p"]["schedule_kind"] == "daily"
    assert "schedule_weekdays" not in daily["k"] and "schedule_nth" not in daily["k"]
    weekdays = node_props(loaded, "h-prep")["p"]
    assert weekdays["schedule_kind"] == "weekdays"
    assert weekdays["schedule_weekdays"] == ["monday", "thursday"]
    assert weekdays["mode"] == "time_slots" and weekdays["time_slots"] == ["morning", "evening"]
    monthly = node_props(loaded, "h-market")["p"]
    assert monthly["schedule_kind"] == "monthly"
    assert monthly["schedule_nth"] == 2 and monthly["schedule_weekday"] == "saturday"
    for habit in ("h-cook-supper", "h-prep", "h-market"):
        assert "schedule" not in node_props(loaded, habit)["k"]  # a map cannot be a property


def test_the_old_spelling_mode_slot_is_stored_as_time_slots(store, demo):
    next(n for n in demo["nodes"] if n["id"] == "h-prep")["mode"] = "slot"
    load(store, demo)
    assert node_props(store, "h-prep")["p"]["mode"] == "time_slots"


def test_a_supports_link_stores_parent_reason_position_rank_and_an_id(loaded):
    p = link_props(loaded, "g-pantry", "g-kitchen")
    assert p["p"]["parent_id"] == "g-kitchen"
    assert p["p"]["reason"] == "A pantry in order makes cooking quicker to start."
    assert p["p"]["position"] == 2 and p["p"]["rank"] == 2
    assert re.fullmatch(r"l-[a-z0-9]+", p["p"]["id"]), p["p"]["id"]
    assert "ended_at" not in p["k"]  # live: no end


def test_a_supports_link_with_a_null_position_has_no_position_property(loaded):
    p = link_props(loaded, "h-review", "g-kitchen")
    assert "position" not in p["k"]
    assert p["p"]["rank"] == 6 and p["p"]["parent_id"] == "g-kitchen"
    assert "ended_at" not in p["k"]


def test_every_link_with_a_reason_has_its_own_id(loaded):
    rows = q(
        loaded,
        "MATCH ()-[r]->() WHERE type(r) IN ['SUPPORTS','REQUIRES','BLOCKS'] RETURN r.id AS id, r.reason AS reason",
    )
    assert len(rows) == 16
    assert len({r["id"] for r in rows}) == 16
    assert all(r["reason"].strip() for r in rows)


def test_a_waiting_successor_is_stored_with_its_predecessor_and_no_supports_link(loaded):
    assert live_predecessor(loaded, "m-dinner-party-2") == "m-dinner-party"
    assert count(loaded, "(n:Node {id:'m-dinner-party-2'})-[r:SUPPORTS]->()") == 0


def test_tied_ranks_are_stored_as_given(loaded):
    assert (
        link_props(loaded, "g-pantry", "g-kitchen")["p"]["rank"]
        == link_props(loaded, "g-health", "g-kitchen")["p"]["rank"]
        == 2
    )


def test_owners_person_and_agent_are_stored(loaded):
    assert node_props(loaded, "g-kitchen")["p"]["owner"] == "person"
    assert node_props(loaded, "g-health")["p"]["owner"] == "agent:helper"


def test_the_amendment_fields_are_stored_in_their_stored_forms(loaded, demo):
    g = node_props(loaded, "g-kitchen")
    p, k = g["p"], g["k"]
    kitchen = next(n for n in demo["nodes"] if n["id"] == "g-kitchen")
    assert p["role"] == "centre"
    assert one(loaded, "MATCH (n:Node {id:'g-kitchen'}) RETURN toString(n.target_date) AS d")["d"] == "2027-03-31"
    assert json.loads(p["look_back_json"]) == kitchen["look_back"]
    assert "obstacles_json" not in p  # the plans are Obstacle nodes (ADR 0008)
    plans = one(
        loaded,
        "MATCH (o:Obstacle)-[:OBSTACLE_OF]->(:Goal {id:'g-kitchen'}) RETURN collect({when: o.when_words, i_will: o.i_will_words}) AS plans",
    )["plans"]
    assert sorted(plans, key=lambda x: x["when"]) == sorted(
        kitchen["obstacles"], key=lambda x: x["when"]
    )  # the plans are nodes: their order is not stored
    assert p["purpose_for_me_counted"] == kitchen["purposes"]["for_me_counted"]
    assert p["purpose_whose_goal"] == "mine" and p["purpose_my_part"] == "all of it"
    assert p["sentence_by_date"] == kitchen["purposes"]["sentence_by_date"]  # bare name, no purpose_ prefix
    assert "purpose_sentence_by_date" not in k
    wait = node_props(loaded, "m-dinner-party-2")
    assert wait["p"]["placement_reason"] == "A second dinner shows the first one was not luck."
    assert p["price_worth_it"] == "yes" and p["named_person"] == "a neighbour"
    assert p["sentence_for_others"] == kitchen["purposes"]["sentence_for_others"]
    for nested in ("purposes", "look_back", "obstacles"):
        assert nested not in k  # nested objects are flattened or stored as JSON text, never as a map
    assert node_props(loaded, "g-pantry")["p"]["title_original"] == "Un garde-manger en ordre"
    m = node_props(loaded, "m-cook-three")["p"]
    assert m["floor"] == "Two suppers." and m["stretch"] == "Four suppers."
    assert one(loaded, "MATCH (n:Node {id:'m-cook-three'}) RETURN toString(n.floor_date) AS d")["d"] == "2026-12-10"


def test_null_optional_node_fields_are_not_stored(loaded):
    assert not {"floor", "stretch", "target_date"} & set(node_props(loaded, "g-guests")["k"])


def test_settings_is_one_record_and_not_a_grid_node(loaded):
    s = one(loaded, "MATCH (s:Settings) RETURN properties(s) AS p, keys(s) AS k, labels(s) AS l")
    assert count(loaded, "(s:Settings)") == 1
    assert s["p"]["key"] == "settings" and s["l"] == ["Settings"]
    assert s["p"]["time_zone"] == "Europe/Lisbon" and s["p"]["day_start"] == "04:00"
    assert s["p"]["worst_day"] == ["h-cook-supper"]
    assert s["p"]["worst_day_note"] == "Toast and fruit still count as supper."
    assert s["p"]["agent_company"] == "weekly_review"
    assert not {"daily_time", "grid_time_and_place", "morning_sentence", "note"} & set(s["k"])


def test_day_start_defaults_to_0400_when_the_file_omits_it(store, demo):
    del demo["settings"]["day_start"]
    load(store, demo)
    assert one(store, "MATCH (s:Settings) RETURN s.day_start AS d")["d"] == "04:00"


def test_meta_holds_the_current_schema_version(loaded):
    assert count(loaded, "(m:Meta {key:'schema'})") == 1
    assert one(loaded, "MATCH (m:Meta {key:'schema'}) RETURN m.version AS v")["v"] == 7


def test_the_top_level_note_is_not_stored_anywhere(store, demo):
    demo["note"] = SENTINEL
    load(store, demo)
    everything = q(store, "MATCH (n) RETURN properties(n) AS p") + q(
        store, "MATCH ()-[r]->() RETURN properties(r) AS p"
    )
    text = json.dumps(everything, default=str)
    assert "A kitchen I cook in every day" in text  # the search can see stored text at all
    assert SENTINEL not in text


# ---------------------------------------------------------------- events
def test_each_node_and_each_link_gets_exactly_one_event(loaded, demo):
    ne = node_events(loaded)
    assert sorted(e["node_id"] for e in ne) == sorted(n["id"] for n in demo["nodes"])  # 19, one each
    le = link_events(loaded)
    link_ids = {
        r["id"]
        for r in q(loaded, "MATCH ()-[r]->() WHERE type(r) IN ['SUPPORTS','REQUIRES','BLOCKS'] RETURN r.id AS id")
    }
    assert len(le) == 16 and {e["link_id"] for e in le} == link_ids


def test_each_node_event_is_attached_to_its_node(loaded):
    assert count(loaded, "(e:Event)-[:ON]->(n:Node) WHERE e.node_id = n.id AND e.link_id IS NULL") == 19


def test_the_settings_record_gets_one_event_on_it_and_meta_gets_none(loaded):
    assert len(settings_events(loaded)) == 1
    assert count(loaded, "(e:Event)-[:ON]->(s:Settings)") == 1
    assert count(loaded, "(e:Event)-[:ON]->(m:Meta)") == 0
    assert len(events(loaded)) == len(node_events(loaded)) + len(link_events(loaded)) + 1  # nothing else is logged


def test_changing_a_setting_adds_exactly_one_event_on_the_settings_record(store, demo):
    load(store, demo)
    before = snapshot(store)
    demo["settings"]["time_zone"] = "Europe/Paris"
    load(store, demo)
    after = snapshot(store)
    assert after["events"] == before["events"] + 1 and after["seq"] == before["seq"] + 1
    new = [e for e in events(store) if e["seq"] > before["seq"]]
    assert len(new) == 1 and not new[0]["node_id"] and not new[0]["link_id"]
    assert (new[0]["kind"], new[0]["actor"], new[0]["via"]) == ("changed", "person", "loader")
    assert json.loads(new[0]["before"])["time_zone"] == "Europe/Lisbon"
    assert json.loads(new[0]["after"])["time_zone"] == "Europe/Paris"
    assert count(store, "(e:Event {seq:%d})-[:ON]->(s:Settings)" % new[0]["seq"]) == 1  # noqa: UP031


def test_every_event_is_changed_by_the_person_via_the_loader(loaded):
    evs = events(loaded)
    assert len(evs) == 36
    assert {e["kind"] for e in evs} == {"changed"}
    assert {e["actor"] for e in evs} == {"person"}
    assert {e["via"] for e in evs} == {"loader"}
    assert all(e["at"] and e["day"] for e in evs)


def test_event_seq_is_unique_strictly_increasing_and_has_no_gaps(loaded):
    seqs = [e["seq"] for e in events(loaded)]
    assert all(isinstance(s, int) for s in seqs)
    assert seqs == list(range(seqs[0], seqs[0] + len(seqs)))
    assert one(loaded, "MATCH (m:Meta {key:'schema'}) RETURN m.seq AS s")["s"] == seqs[-1]


def test_event_idempotency_keys_are_present_and_unique(loaded):
    keys = [e["key"] for e in events(loaded)]
    assert len(keys) == 36 and all(isinstance(k, str) and k for k in keys)
    assert len(set(keys)) == len(keys)


def test_a_created_nodes_event_holds_its_state_after_and_nothing_before(loaded):
    e = next(x for x in node_events(loaded) if x["node_id"] == "g-meals")
    assert not e["before"]
    assert json.loads(e["after"])["title"] == "Cooking suppers"


# ---------------------------------------------------------------- loading again
def test_loading_the_same_file_twice_adds_nothing(store, demo):
    load(store, demo)
    before = snapshot(store)
    assert before["nodes"] == 19 and before["links"] == 19 and before["events"] == 36
    load(store, demo)
    assert snapshot(store) == before
    assert count(store, "(s:Settings)") == 1 and count(store, "(m:Meta)") == 1


def test_changing_one_title_adds_exactly_one_changed_event_holding_old_and_new(store, demo):
    load(store, demo)
    before = snapshot(store)
    next(n for n in demo["nodes"] if n["id"] == "g-meals")["title"] = "Cooking supper every day"
    load(store, demo)
    after = snapshot(store)
    assert after["nodes"] == before["nodes"] and after["links"] == before["links"]
    assert after["events"] == before["events"] + 1
    new = [e for e in events(store) if e["seq"] > before["seq"]]
    assert len(new) == 1
    e = new[0]
    assert (e["kind"], e["actor"], e["via"], e["node_id"]) == ("changed", "person", "loader", "g-meals")
    assert json.loads(e["before"])["title"] == "Cooking suppers"
    assert json.loads(e["after"])["title"] == "Cooking supper every day"
    assert after["seq"] == before["seq"] + 1
    assert node_props(store, "g-meals")["p"]["title"] == "Cooking supper every day"
    load(store, demo)  # and loading that again is quiet
    assert snapshot(store) == after


# ---------------------------------------------------------------- a bad file writes nothing
def test_a_file_with_one_invalid_link_writes_nothing_to_a_new_store(store, demo):
    k = next(i for i, x in enumerate(demo["links"]) if x["type"] == "SUPPORTS" and x["from"] == "g-pantry")
    demo["links"][k]["reason"] = "  "
    with pytest.raises(mod("gridfile").GridFileInvalid) as err:
        load(store, demo)
    assert any(
        p["rule"] == "a_reason_cannot_be_empty" and p["path"] == f"links[{k}].reason" for p in err.value.problems
    )
    assert count(store, "(n:Node)") == 0
    assert count(store, "(e:Event)") == 0
    assert count(store, "(s:Settings)") == 0


def test_an_invalid_file_changes_nothing_in_a_store_that_already_holds_a_grid(store, demo):
    load(store, demo)
    before = snapshot(store)
    next(n for n in demo["nodes"] if n["id"] == "g-meals")["title"] = "A change that must not land"
    demo["links"][3]["reason"] = ""
    with pytest.raises(mod("gridfile").GridFileInvalid):
        load(store, demo)
    assert snapshot(store) == before
    assert node_props(store, "g-meals")["p"]["title"] == "Cooking suppers"


# ---------------------------------------------------------------- the database refuses on its own
def refuses(store, rule, cypher, **params):
    before = snapshot(store)
    with pytest.raises(relate.IntegrityError, match=rule):
        q(store, cypher, **params)
    assert snapshot(store) == before


def test_the_database_refuses_a_second_node_with_an_existing_id(loaded):
    refuses(
        loaded, "a_goal_has_one_id", "CREATE (:Node:Goal {id:'g-meals', title:'again'})"
    )  # the per-type constraint (lane 1): two nodes sharing an id stay impossible


def test_the_database_refuses_a_node_without_a_title_or_with_a_title_that_is_not_text(loaded):
    refuses(loaded, "a_node_needs_a_title", "CREATE (:Node:Goal {id:'g-new', role:'ring'})")
    refuses(loaded, "a_title_is_text", "CREATE (:Node:Goal {id:'g-new', title:5, role:'ring'})")


@pytest.mark.parametrize(
    "rule, create",
    [
        ("a_quest_needs_a_result", "CREATE (:Node:Quest {id:'q-new', title:'t'})"),
    ],
)
def test_the_database_refuses_a_node_missing_what_its_type_requires(loaded, rule, create):
    refuses(loaded, rule, create)


def test_the_database_allows_complete_nodes_and_a_goal_with_no_test_of_done(loaded):
    before = count(loaded, "(n:Node)")
    q(loaded, "CREATE (:Node:Milestone {id:'m-new', title:'t', test_of_done:'x', target_date:date('2027-01-01')})")
    q(loaded, "CREATE (:Node:Habit {id:'h-new', title:'t', minimum:'m'})")
    q(loaded, "CREATE (:Node:Quest {id:'q-new', title:'t', result:'r'})")
    q(loaded, "CREATE (:Node:Goal {id:'g-new', title:'a pillar has no test of done', role:'pillar'})")
    assert count(loaded, "(n:Node)") == before + 4


LINK = "MATCH (a:Node {id:'g-guests'}), (b:Node {id:'g-kitchen'}) CREATE (a)-[:%s {%s}]->(b)"


@pytest.mark.parametrize(
    "type_, rule",
    [
        ("SUPPORTS", "a_link_needs_a_reason"),
        ("REQUIRES", "a_requirement_needs_a_reason"),
        ("BLOCKS", "a_block_needs_a_reason"),
    ],
)
def test_the_database_refuses_a_link_without_a_reason(loaded, type_, rule):
    refuses(loaded, rule, LINK % (type_, "id:'l-bare', parent_id:'g-kitchen', position:7"))


def test_the_database_refuses_a_second_link_at_a_taken_parent_and_position(loaded):
    refuses(
        loaded,
        "one_node_per_position_under_a_parent",
        LINK % ("SUPPORTS", "id:'l-twin', reason:'r', parent_id:'g-kitchen', position:1, rank:1"),
    )


def test_the_database_allows_a_free_position_and_any_number_of_positionless_links(loaded):
    before = count(loaded, "()-[r:SUPPORTS]->()")
    q(loaded, LINK % ("SUPPORTS", "id:'l-free', reason:'r', parent_id:'g-kitchen', position:7, rank:1"))
    q(loaded, LINK % ("SUPPORTS", "id:'l-wait1', reason:'r', parent_id:'g-kitchen', rank:1"))
    q(loaded, LINK % ("SUPPORTS", "id:'l-wait2', reason:'r', parent_id:'g-kitchen', rank:1"))
    assert count(loaded, "()-[r:SUPPORTS]->()") == before + 3


def test_the_database_refuses_two_steps_at_one_place_in_a_quest_and_allows_a_free_one(loaded):
    step = "MATCH (s:Node {id:'s-clean-out'}), (q:Node {id:'q-knife'}) CREATE (s)-[:STEP_OF {quest_id:'q-knife', pos:%d}]->(q)"
    refuses(loaded, "one_step_per_place_in_a_quest", step % 1)
    before = count(loaded, "()-[r:STEP_OF]->()")
    q(loaded, step % 4)
    assert count(loaded, "()-[r:STEP_OF]->()") == before + 1


def test_the_database_refuses_a_second_successor_of_one_node_and_allows_a_new_one(loaded):
    q(loaded, "CREATE (:Node:Milestone {id:'m-next', title:'t', test_of_done:'x', target_date:date('2027-01-01')})")
    follows = (
        "MATCH (a:Node {id:'m-next'}), (b:Node {id:'%s'}) "
        "CREATE (a)-[:FOLLOWS {id:'l-next', after_id:'%s', follower_id:'m-next', reason:'r', reason_source:'person'}]->(b)"
    )
    refuses(loaded, "a_node_has_one_successor", follows % ("m-dinner-party", "m-dinner-party"))
    before = count(loaded, "()-[r:FOLLOWS]->()")
    q(loaded, follows % ("m-cook-three", "m-cook-three"))
    assert count(loaded, "()-[r:FOLLOWS]->()") == before + 1


# ---------------------------------------------------------------- the command line against a real store
def stored(path):
    s = mod("store").open_store(str(path))
    try:
        return (
            snapshot(s),
            count(s, "(m:Meta {key:'schema'})"),
            one(s, "MATCH (m:Meta {key:'schema'}) RETURN m.version AS v")["v"],
        )
    finally:
        s.close()


def test_load_writes_the_store_and_a_new_process_sees_it(cli, tmp_path):
    r = cli("load", DEMO, "--store", tmp_path / "s")
    assert r.returncode == 0, r.stdout + r.stderr
    snap, metas, version = stored(tmp_path / "s")
    assert snap["nodes"] == 19 and snap["links"] == 19 and snap["events"] == 36
    assert (metas, version) == (1, 7)  # schema version 2 (model.SCHEMA_VERSION), slice 2a


def test_loading_the_same_file_twice_from_the_command_line_changes_nothing(cli, tmp_path):
    assert cli("load", DEMO, "--store", tmp_path / "s").returncode == 0
    first, _, _ = stored(tmp_path / "s")
    r = cli("load", DEMO, "--store", tmp_path / "s")
    assert r.returncode == 0, r.stdout + r.stderr
    assert stored(tmp_path / "s")[0] == first


def test_load_refuses_a_bad_file_with_exit_2_and_writes_nothing(cli, demo, tmp_path):
    demo["links"][3]["reason"] = ""
    f = tmp_path / "bad.json"
    f.write_text(json.dumps(demo))
    r = cli("load", f, "--store", tmp_path / "s")
    out = r.stdout + r.stderr
    assert r.returncode == 2, out
    assert "links[3].reason" in out
    if (tmp_path / "s").exists():
        assert stored(tmp_path / "s")[0]["nodes"] == 0


HOLDER = (
    "import relate, sys\n"
    "db = relate.connect(sys.argv[1])\n"
    "print('ready', flush=True)\n"
    "sys.stdin.readline()\n"
    "db.close()\n"
)


def test_load_while_another_process_holds_the_store_exits_non_zero_telling_the_person_to_stop_it(cli, tmp_path):
    path = tmp_path / "s"
    holder = subprocess.Popen(
        [sys.executable, "-c", HOLDER, str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    try:
        assert holder.stdout.readline().strip() == "ready"
        r = cli("load", DEMO, "--store", path)
    finally:
        holder.stdin.write("\n")
        holder.stdin.flush()
        holder.wait(timeout=30)
    out = r.stdout + r.stderr
    assert r.returncode == 5, out  # architecture 8.1: unavailable, store locked
    assert "Stop" in out or "locked" in out, out


# ---------------------------------------------------------------- the project's own grid
def test_the_project_build_grid_loads_and_its_centre_is_the_flagged_node(store, build):
    load(store, build)
    assert count(store, "(n:Node)") == 27
    assert (count(store, "(n:Goal)"), count(store, "(n:Milestone)"), count(store, "(n:Quest)")) == (9, 7, 1)
    assert (count(store, "(n:Step)"), count(store, "(n:Habit)")) == (7, 3)
    assert count(store, "()-[r:SUPPORTS]->()") == 19 and count(store, "()-[r:STEP_OF]->()") == 3
    assert [r["id"] for r in q(store, "MATCH (n:Goal {role:'centre'}) RETURN n.id AS id")] == ["g-released"]
    assert node_props(store, "h-weekly")["p"]["role"] == "weekly_review"
    assert node_props(store, "h-monthly")["p"]["role"] == "monthly_revision"
    assert live_predecessor(store, "m-arch") == "m-ux"
    assert node_props(store, "m-arch")["p"]["owner"] == "agent:builder"
    assert "position" not in link_props(store, "h-weekly", "g-released")["k"]
    assert (
        link_props(store, "m-ux", "g-plan")["p"]["rank"]
        == link_props(store, "s-arch-review", "g-plan")["p"]["rank"]
        == 1
    )
    assert len(node_events(store)) == 27 and len(link_events(store)) == 19
    assert len(settings_events(store)) == 1 and len(events(store)) == 47
    s = one(store, "MATCH (s:Settings) RETURN properties(s) AS p, keys(s) AS k")
    assert s["p"]["time_zone"] == "Europe/Paris" and s["p"]["worst_day"] == ["h-record"]
    assert "daily_time" not in s["k"]


def test_the_project_build_grid_loaded_twice_changes_nothing(store, build):
    load(store, build)
    before = snapshot(store)
    load(store, build)
    assert snapshot(store) == before
