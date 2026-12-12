"""Step 1b: what the loader stores and does (architecture section 23 items 12, review findings 4, 7, 8, and
the coordinator's `reason_source` on a link). Written by the tester; the builder never edits tests/.

Names the builder must implement:
    loader.load_grid(store, data, now=None, retire_missing=False)   (load_file takes the same parameter)
    command flag `intendora load FILE --store DIR --retire-missing`
    refusal without the flag: GridFileInvalid whose problems are rule `the_store_holds_things_this_file_lacks`, one per
        missing live node or link, the path naming its ids: `nodes[<id>]` for a node, a path holding the `from` and `to`
        ids (a STEP_OF: the step and quest ids) for a link
    retiring: a link gets `ended_at` (and `position_was` when it held a position, losing `position`; a STEP_OF keeps
        its `quest_id`, gets `pos_was` and loses `pos`); a node gets `archived_at`; one `changed` event each, same transaction
    constraints `there_is_one_settings_record` and `there_is_one_meta_record`; `Meta.app_version`; on SUPPORTS links
        `waiting` (false) and `reason_source`; REQUIRES and BLOCKS carry `reason_source` too
    exit codes: 0 done, 2 refused (also a store that is not a usable folder or was made by a newer app: 2 or 5), 5 locked
"""

import importlib.metadata
import json
import subprocess
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import relate

from conftest import BUILD, DEMO, DOUG, mini_grid, mod

RULE = "the_store_holds_things_this_file_lacks"
NOW = datetime(2026, 12, 1, 10, 0, tzinfo=ZoneInfo("Europe/Lisbon"))


# ---------------------------------------------------------------- helpers
@pytest.fixture
def store(tmp_path):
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


def load(store, data, **kw):
    return mod("loader").load_grid(store, data, **kw)


def snapshot(store):
    return {
        "nodes": count(store, "(n:Node)"),
        "links": count(store, "()-[r]->() WHERE type(r) IN ['SUPPORTS','REQUIRES','BLOCKS','STEP_OF']"),
        "events": count(store, "(e:Event)"),
        "seq": one(store, "MATCH (m:Meta {key:'schema'}) RETURN m.seq AS s")["s"],
    }


def events_after(store, seq):
    return q(store, "MATCH (e:Event) WHERE e.seq > $s RETURN e.seq AS seq, e.kind AS kind, e.node_id AS node_id, "
                    "e.link_id AS link_id, e.before_json AS before, e.after_json AS after, toString(e.at) AS at "
                    "ORDER BY e.seq", s=seq)  # fmt: skip


def node_props(store, node_id):
    return one(store, "MATCH (n:Node {id:$id}) RETURN properties(n) AS p, keys(n) AS k", id=node_id)


def link_props(store, frm, to, type_="SUPPORTS"):
    return one(store, f"MATCH (a:Node {{id:$f}})-[r:{type_}]->(b:Node {{id:$t}}) RETURN properties(r) AS p, keys(r) AS k",
               f=frm, t=to)  # fmt: skip


def parsed(text):
    return json.loads(text) if text else {}


def node(d, node_id):
    return next(n for n in d["nodes"] if n["id"] == node_id)


def link(d, frm, to, type_="SUPPORTS"):
    return next(x for x in d["links"] if x["type"] == type_ and x.get("from") == frm and x.get("to") == to)


def read(path):
    return json.loads(path.read_text())


# ---------------------------------------------------------------- A. both real grids, and the demo, load and reload quietly
FILES = [
    (DEMO, 19, 19, 36),
    (BUILD, 27, 22, 47),
    (DOUG, 52, 51, 104),
]  # nodes, links, events: recounted from the files


@pytest.mark.parametrize("path, nodes, links, events", FILES, ids=["demo", "build", "doug"])
def test_each_grid_loads_with_the_recounted_numbers_and_loads_again_quietly(store, path, nodes, links, events):
    result = load(store, read(path))
    snap = snapshot(store)
    assert (snap["nodes"], snap["links"], snap["events"]) == (nodes, links, events)
    assert result.events == events
    again = load(store, read(path))
    assert again.changed is False and again.events == 0
    assert snapshot(store) == snap


@pytest.mark.parametrize("path", [DEMO, BUILD, DOUG], ids=["demo", "build", "doug"])
def test_the_command_loads_each_grid_and_a_second_load_changes_nothing(cli, tmp_path, path):
    assert cli("load", path, "--store", tmp_path / "s").returncode == 0
    r = cli("load", path, "--store", tmp_path / "s")
    assert r.returncode == 0 and "nothing changed" in (r.stdout + r.stderr).lower(), r.stdout + r.stderr


def test_doug_grid_is_stored_as_the_file_says(store, doug):
    load(store, doug)
    labels = {t: count(store, f"(n:{t})") for t in ("Goal", "Milestone", "Quest", "Step", "Habit")}
    assert labels == {"Goal": 9, "Milestone": 7, "Quest": 0, "Step": 28, "Habit": 8}
    assert count(store, "()-[r:SUPPORTS]->()") == 51
    assert [r["id"] for r in q(store, "MATCH (n:Goal {role:'centre'}) RETURN n.id AS id")] == [
        "ship-my-estimate-checker"
    ]
    kept = node_props(store, "checkout-works-on-the")["p"]
    assert kept["daily_target"] == 3 and kept["test_of_done"].startswith("I paid $9")
    assert node_props(store, "ship-my-estimate-checker")["p"]["told_as"].startswith("Ship my estimate-checker app")
    assert node_props(store, "weekly-review")["p"]["role"] == "weekly_review"
    assert node_props(store, "monthly-revision")["p"]["role"] == "monthly_revision"


def test_the_build_grid_stores_its_monthly_revision_and_its_four_placement_reasons(store, build):
    load(store, build)
    h = node_props(store, "h-monthly")["p"]
    assert h["role"] == "monthly_revision" and h["schedule_kind"] == "monthly"
    assert (h["schedule_nth"], h["schedule_weekday"]) == (1, "monday")
    rows = q(store, "MATCH (n:Node) WHERE n.placement_reason IS NOT NULL RETURN n.id AS id ORDER BY n.id")
    assert [r["id"] for r in rows] == ["m-arch", "m-box", "m-done", "m-stories"]
    follows = q(
        store,
        "MATCH (:Node {id:'m-stories'})-[r:FOLLOWS]->(p:Node) WHERE r.ended_at IS NULL RETURN p.id AS id",
    )
    assert [r["id"] for r in follows] == ["m-arch"]  # a successor of a waiting successor


# ---------------------------------------------------------------- 12. what the loader stores
def test_a_placement_reason_is_a_node_property_only_when_the_file_gives_text(store, demo):
    load(store, demo)
    assert (
        node_props(store, "m-dinner-party-2")["p"]["placement_reason"]
        == "A second dinner shows the first one was not luck."
    )
    assert "placement_reason" not in node_props(store, "g-pantry")["k"]


@pytest.mark.parametrize("how", ["omitted", "null"])
def test_a_missing_or_null_placement_reason_is_not_stored(store, demo, how):
    if how == "omitted":
        del node(demo, "m-dinner-party-2")["placement_reason"]
    else:
        node(demo, "m-dinner-party-2")["placement_reason"] = None
    load(store, demo)
    assert "placement_reason" not in node_props(store, "m-dinner-party-2")["k"]


@pytest.mark.parametrize("old, new", [("A", "B"), (None, "B"), ("A", None)])
def test_changing_only_the_placement_reason_adds_exactly_one_changed_event_on_that_node(store, demo, old, new):
    node(demo, "m-dinner-party-2")["placement_reason"] = old
    load(store, demo)
    start = snapshot(store)
    node(demo, "m-dinner-party-2")["placement_reason"] = new
    load(store, demo)
    evs = events_after(store, start["seq"])
    assert len(evs) == 1 and (evs[0]["kind"], evs[0]["node_id"], evs[0]["link_id"]) == (
        "changed",
        "m-dinner-party-2",
        None,
    )
    assert parsed(evs[0]["before"]).get("placement_reason") == old
    assert parsed(evs[0]["after"]).get("placement_reason") == new
    assert snapshot(store)["events"] == start["events"] + 1
    load(store, demo)  # and the same file again is quiet
    assert snapshot(store)["events"] == start["events"] + 1


def test_sentence_by_date_whose_goal_expected_and_the_floor_date_on_the_centre_are_stored(store, demo):
    node(demo, "g-kitchen")["purposes"]["whose_goal"] = "expected"
    node(demo, "g-kitchen")["floor_date"] = "2027-02-01"
    load(store, demo)
    p = node_props(store, "g-kitchen")
    assert p["p"]["sentence_by_date"] == "By the end of March I cook supper at home on most evenings."
    assert "purpose_sentence_by_date" not in p["k"]
    assert p["p"]["purpose_whose_goal"] == "expected"
    assert one(store, "MATCH (n:Node {id:'g-kitchen'}) RETURN toString(n.floor_date) AS d")["d"] == "2027-02-01"


def test_a_null_sentence_by_date_is_not_stored(store, demo):
    node(demo, "g-kitchen")["purposes"]["sentence_by_date"] = None
    load(store, demo)
    assert "sentence_by_date" not in node_props(store, "g-kitchen")["k"]


def test_the_full_look_back_record_loads_back_exactly_as_the_file_has_it(store, demo):
    load(store, demo)
    stored = json.loads(node_props(store, "g-kitchen")["p"]["look_back_json"])
    assert stored == node(demo, "g-kitchen")["look_back"]
    assert set(stored) == {"successes", "setbacks", "habits_in_the_way", "closest_done", "likely_story",
                           "reference_case", "help_needed"}  # fmt: skip
    assert stored["successes"] == [{"what": "Two weeks of cooking before a trip.", "area": "daily_life"}]
    assert set(stored["setbacks"]) == {"what_happened", "differently"}


# ---------------------------------------------------------------- reason_source stored on the links (item 12 and the coordinator)
@pytest.mark.parametrize("path", [DEMO, BUILD, DOUG], ids=["demo", "build", "doug"])
def test_every_supports_link_stores_waiting_false_and_reason_source_person(store, path):
    load(store, read(path))
    rows = q(store, "MATCH ()-[r:SUPPORTS]->() RETURN r.id AS id, r.waiting AS w, r.reason_source AS s")
    assert rows and all(r["w"] is False for r in rows), rows
    # what each link says in the file: "person" by default, "suggested:system" on Doug's two review Habits, "not_yet_known" where Doug's AI saved a square without asking why
    said = [link.get("reason_source", "person") for link in read(path)["links"] if link["type"] == "SUPPORTS"]
    assert sorted(r["s"] for r in rows) == sorted(said), rows


def test_requires_and_blocks_links_carry_reason_source_person_too(store, demo):
    load(store, demo)
    assert link_props(store, "m-dinner-party", "m-cook-three", "REQUIRES")["p"]["reason_source"] == "person"
    assert link_props(store, "m-shop-list", "m-dinner-party", "BLOCKS")["p"]["reason_source"] == "person"


def test_the_text_not_yet_known_is_stored_as_not_yet_known_and_other_links_stay_person(store, demo):
    link(demo, "g-pantry", "g-kitchen")["reason"] = "Not yet known"
    load(store, demo)
    assert link_props(store, "g-pantry", "g-kitchen")["p"]["reason_source"] == "not_yet_known"
    assert link_props(store, "g-meals", "g-kitchen")["p"]["reason_source"] == "person"


def test_a_not_yet_known_reason_given_real_words_goes_back_to_person_with_one_event(store, demo):
    link(demo, "g-pantry", "g-kitchen")["reason"] = "Not yet known"
    load(store, demo)
    start = snapshot(store)
    link(demo, "g-pantry", "g-kitchen")["reason"] = "A pantry in order makes cooking quicker to start."
    load(store, demo)
    assert link_props(store, "g-pantry", "g-kitchen")["p"]["reason_source"] == "person"
    assert len(events_after(store, start["seq"])) == 1


@pytest.mark.parametrize("source", ["suggested:system", "suggested:agent:orchestrator", "person", "not_yet_known"])
def test_a_reason_source_given_in_the_file_is_stored_on_the_link(store, demo, source):
    entry = link(demo, "g-pantry", "g-kitchen")
    entry["reason_source"] = source
    if source == "not_yet_known":
        entry["reason"] = "Not yet known"
    load(store, demo)
    assert link_props(store, "g-pantry", "g-kitchen")["p"]["reason_source"] == source


def test_changing_only_the_reason_source_writes_exactly_one_changed_event_with_old_and_new(store, demo):
    load(store, demo)
    start = snapshot(store)
    link(demo, "g-pantry", "g-kitchen")["reason_source"] = "suggested:agent:orchestrator"
    result = load(store, demo)
    assert result.changed is True and result.events == 1
    evs = events_after(store, start["seq"])
    assert len(evs) == 1 and evs[0]["kind"] == "changed" and evs[0]["link_id"]
    assert evs[0]["link_id"] == link_props(store, "g-pantry", "g-kitchen")["p"]["id"]
    assert parsed(evs[0]["before"]).get("reason_source") == "person"
    assert parsed(evs[0]["after"]).get("reason_source") == "suggested:agent:orchestrator"
    again = load(store, demo)
    assert again.changed is False


def test_a_reason_source_and_waiting_set_by_other_means_survive_an_unchanged_reload(store, demo):
    """Derived: the file cannot say `waiting`, and a later step may write `carried:` or `suggested:` provenance. Reloading a
    file whose reason text did not change must not reset them, and must write nothing."""
    load(store, demo)
    q(store, "MATCH ()-[r:SUPPORTS {reason:'What I cook decides how I eat.'}]->() "
             "SET r.waiting = true, r.reason_source = 'carried:l-abc'")  # fmt: skip
    before = snapshot(store)
    assert load(store, demo).changed is False
    assert snapshot(store) == before
    p = link_props(store, "g-health", "g-kitchen")["p"]
    assert p["waiting"] is True and p["reason_source"] == "carried:l-abc"


# ---------------------------------------------------------------- D. constraints and Meta
def refuses(store, rule, cypher):
    before = snapshot(store)
    with pytest.raises(relate.IntegrityError, match=rule):
        q(store, cypher)
    assert snapshot(store) == before


def test_a_second_settings_record_is_refused_by_the_database(store, mini):
    load(store, mini)
    refuses(store, "there_is_one_settings_record", "CREATE (:Settings {key:'settings', time_zone:'Europe/Paris'})")
    assert count(store, "(s:Settings)") == 1


def test_a_second_meta_record_is_refused_by_the_database(store, mini):
    load(store, mini)
    refuses(store, "there_is_one_meta_record", "CREATE (:Meta {key:'schema', version:1, seq:0})")
    assert count(store, "(m:Meta)") == 1


def test_changing_the_settings_still_loads_with_both_constraints_in_place(store, mini):
    load(store, mini)
    mini["settings"]["time_zone"] = "Europe/Paris"
    assert load(store, mini).events == 1
    assert one(store, "MATCH (s:Settings) RETURN s.time_zone AS t")["t"] == "Europe/Paris"
    assert count(store, "(m:Meta)") == 1


def test_meta_holds_the_app_version_equal_to_the_package_version(store, mini):
    import intendora

    load(store, mini)
    stored = one(store, "MATCH (m:Meta {key:'schema'}) RETURN m.app_version AS a, m.version AS v")
    assert stored["a"] == intendora.__version__ == importlib.metadata.version("intendora")
    assert stored["v"] == mod("model").SCHEMA_VERSION


# ---------------------------------------------------------------- B. retiring what the file lacks (finding 4, the owner's decision)
def without(d, node_id):
    d["nodes"] = [n for n in d["nodes"] if n["id"] != node_id]
    d["links"] = [x for x in d["links"] if node_id not in (x.get("from"), x.get("to"), x.get("step"), x.get("quest"))]


def drop_link(d, frm, to, type_):
    d["links"] = [x for x in d["links"] if not (x["type"] == type_ and x.get("from") == frm and x.get("to") == to)]


def swap_habit(d):  # h-b leaves (place 2 under g-a), h-c takes the place
    h = dict(node(d, "h-b"), id="h-c", title="h-c")
    without(d, "h-b")
    d["nodes"].append(h)
    d["links"].append(
        {"type": "SUPPORTS", "from": "h-c", "to": "g-a", "reason": "h-c helps g-a", "position": 2, "rank": 1}
    )


def swap_step(d):  # s-two leaves (place 2 in q-a), s-two-b takes the place
    s = dict(node(d, "s-two"), id="s-two-b", title="s-two-b")
    without(d, "s-two")
    d["nodes"].append(s)
    d["links"].append({"type": "STEP_OF", "step": "s-two-b", "quest": "q-a", "pos": 2})


def stored_mini(store):
    load(store, mini_grid())
    return snapshot(store)


def test_a_file_that_lacks_a_stored_node_is_refused_listing_the_node_and_its_link_and_nothing_is_written(store):
    before = stored_mini(store)
    d = mini_grid()
    without(d, "g-lone")
    with pytest.raises(mod("gridfile").GridFileInvalid) as err:
        load(store, d, retire_missing=False)
    ps = err.value.problems
    assert len(ps) == 2 and {p["rule"] for p in ps} == {RULE}, ps  # one per missing thing: the node, its link
    assert sum(1 for p in ps if "g-lone" in p["path"] and "g-a" not in p["path"]) == 1
    assert sum(1 for p in ps if "g-lone" in p["path"] and "g-a" in p["path"]) == 1
    assert snapshot(store) == before
    assert "archived_at" not in node_props(store, "g-lone")["k"]
    assert "ended_at" not in link_props(store, "g-lone", "g-a")["k"]


def test_a_file_that_lacks_nothing_or_only_adds_is_not_refused_without_the_flag(store):
    stored_mini(store)
    assert load(store, mini_grid(), retire_missing=False).changed is False
    d = mini_grid()
    d["nodes"].append({"id": "g-new", "type": "Goal", "title": "g-new", "important": False, "urgent": False,
                       "owner": "person", "live": True, "role": "later", "test_of_done": "x"})  # fmt: skip
    d["links"].append({"type": "SUPPORTS", "from": "g-new", "to": "g-centre", "reason": "r", "position": 5, "rank": 1})
    assert load(store, d).changed is True


def test_retiring_a_missing_node_and_its_link_marks_them_and_deletes_nothing(store):
    before = stored_mini(store)
    d = mini_grid()
    without(d, "g-lone")
    result = load(store, d, retire_missing=True, now=NOW)
    after = snapshot(store)
    assert (after["nodes"], after["links"]) == (before["nodes"], before["links"])  # nothing deleted
    assert result.changed is True and result.events == 2 and after["events"] == before["events"] + 2
    n = node_props(store, "g-lone")
    assert n["p"]["archived_at"] is not None
    link_p = link_props(store, "g-lone", "g-a")
    assert link_p["p"]["ended_at"] is not None and link_p["p"]["position_was"] == 3 and "position" not in link_p["k"]
    evs = events_after(store, before["seq"])
    assert {e["kind"] for e in evs} == {"changed"}
    by_node = next(e for e in evs if not e["link_id"])
    by_link = next(e for e in evs if e["link_id"])
    assert by_node["node_id"] == "g-lone" and "archived_at" not in parsed(by_node["before"])
    assert "archived_at" in parsed(by_node["after"])
    assert by_link["link_id"] == link_p["p"]["id"] and "ended_at" not in parsed(by_link["before"])
    assert "ended_at" in parsed(by_link["after"]) and parsed(by_link["before"]).get("position") == 3
    assert one(store, "MATCH (n:Node {id:'g-lone'}) RETURN toString(n.archived_at) AS t")["t"] == by_node["at"]
    assert count(store, "(n:Node) WHERE n.archived_at IS NOT NULL") == 1  # nothing else was archived
    assert count(store, "()-[r]->() WHERE r.ended_at IS NOT NULL") == 1


def test_retiring_a_link_that_held_no_position_only_ends_it(store):
    before = stored_mini(store)
    d = mini_grid()
    drop_link(d, "m-a", "g-a", "REQUIRES")
    with pytest.raises(mod("gridfile").GridFileInvalid) as err:
        load(store, d)
    assert [p["rule"] for p in err.value.problems] == [RULE] and snapshot(store) == before
    assert "m-a" in err.value.problems[0]["path"] and "g-a" in err.value.problems[0]["path"]
    assert load(store, d, retire_missing=True).events == 1
    p = link_props(store, "m-a", "g-a", "REQUIRES")
    assert p["p"]["ended_at"] is not None and "position_was" not in p["k"]
    assert count(store, "(n:Node) WHERE n.archived_at IS NOT NULL") == 0


def test_a_retired_links_position_is_free_for_a_new_child_in_the_same_load(store):
    before = stored_mini(store)
    d = mini_grid()
    swap_habit(d)
    with pytest.raises(mod("gridfile").GridFileInvalid):  # beside it: without the flag the file is refused
        load(store, d)
    result = load(store, d, retire_missing=True)
    after = snapshot(store)
    assert after["nodes"] == before["nodes"] + 1 and after["links"] == before["links"] + 1  # never down
    assert result.events >= 4  # node h-c, link h-c, node h-b, link h-b at least
    taken = q(store, "MATCH (c:Node)-[r:SUPPORTS]->(:Node {id:'g-a'}) WHERE r.position = 2 RETURN c.id AS id")
    assert [r["id"] for r in taken] == ["h-c"]
    old = link_props(store, "h-b", "g-a")
    assert old["p"]["position_was"] == 2 and "position" not in old["k"] and old["p"]["ended_at"] is not None
    assert node_props(store, "h-b")["p"]["archived_at"] is not None


def test_a_removed_step_is_archived_and_its_place_in_the_quest_is_free_for_a_new_step(store):
    before = stored_mini(store)
    d = mini_grid()
    swap_step(d)
    with pytest.raises(mod("gridfile").GridFileInvalid):
        load(store, d)
    load(store, d, retire_missing=True)
    after = snapshot(store)
    assert after["nodes"] == before["nodes"] + 1 and after["links"] >= before["links"] + 1
    assert node_props(store, "s-two")["p"]["archived_at"] is not None
    old = link_props(store, "s-two", "q-a", "STEP_OF")
    assert old["p"]["ended_at"] is not None and old["p"]["pos_was"] == 2 and "pos" not in old["k"]
    new = q(store, "MATCH (s:Step {id:'s-two-b'})-[r:STEP_OF]->(:Quest {id:'q-a'}) RETURN r.pos AS pos")
    assert [r["pos"] for r in new] == [2]


@pytest.mark.parametrize("flag", [False, True])
def test_a_second_load_of_the_same_file_after_retiring_writes_nothing(store, flag):
    stored_mini(store)
    d = mini_grid()
    without(d, "g-lone")
    swap_habit(d)
    load(store, d, retire_missing=True)
    after = snapshot(store)
    again = load(store, d, retire_missing=flag)  # retired things are no longer live, so they are not listed again
    assert again.changed is False and again.events == 0
    assert snapshot(store) == after


def test_nothing_is_retired_when_a_later_statement_of_the_load_is_refused(store):
    stored_mini(store)
    d = mini_grid()
    without(d, "g-lone")
    d["nodes"].append({"id": "g-late", "type": "Goal", "title": "late", "important": False, "urgent": False,
                       "owner": "person", "live": True, "role": "later", "test_of_done": "x"})  # fmt: skip
    d["links"].append({"type": "SUPPORTS", "from": "g-late", "to": "g-centre", "reason": "r", "position": 7, "rank": 9})
    assert mod("gridfile").validate(d) == []
    q(store, "MATCH (a:Node {id:'m-spare'}), (b:Node {id:'g-centre'}) CREATE (a)-[:SUPPORTS "
             "{id:'l-by-hand', reason:'by hand', parent_id:'g-centre', position:7, rank:9}]->(b)")  # fmt: skip
    before = snapshot(store)
    with pytest.raises((relate.IntegrityError, mod("gridfile").GridFileInvalid)):
        load(store, d, retire_missing=True)
    assert snapshot(store) == before
    assert "archived_at" not in node_props(store, "g-lone")["k"]
    assert "ended_at" not in link_props(store, "g-lone", "g-a")["k"]


def test_the_command_refuses_missing_things_listing_each_id_and_retires_with_the_flag(cli, tmp_path):
    s = tmp_path / "s"
    first = tmp_path / "first.json"
    first.write_text(json.dumps(mini_grid()))
    assert cli("load", first, "--store", s).returncode == 0
    d = mini_grid()
    without(d, "g-lone")
    f = tmp_path / "edited.json"
    f.write_text(json.dumps(d))
    r = cli("load", f, "--store", s)
    out = r.stdout + r.stderr
    assert r.returncode == 2, out
    assert RULE in out and "g-lone" in out and "g-a" in out and "Traceback" not in r.stderr
    assert "nothing changed" not in out.lower()
    kept = mod("store").open_store(str(s))
    try:
        assert "archived_at" not in node_props(kept, "g-lone")["k"]  # nothing was written
    finally:
        kept.close()
    r = cli("load", f, "--store", s, "--retire-missing")
    assert r.returncode == 0, r.stdout + r.stderr
    again = cli("load", f, "--store", s, "--retire-missing")
    assert again.returncode == 0 and "nothing changed" in (again.stdout + again.stderr).lower()
    plain = cli("load", f, "--store", s)  # and without the flag, nothing live is missing any more
    assert plain.returncode == 0 and "nothing changed" in (plain.stdout + plain.stderr).lower()


def test_the_flag_on_a_file_that_lacks_nothing_changes_nothing(cli, tmp_path):
    f = tmp_path / "g.json"
    f.write_text(json.dumps(mini_grid()))
    assert cli("load", f, "--store", tmp_path / "s").returncode == 0
    r = cli("load", f, "--store", tmp_path / "s", "--retire-missing")
    assert r.returncode == 0 and "nothing changed" in (r.stdout + r.stderr).lower()


# ---------------------------------------------------------------- E. no command path prints a traceback (finding 8)
HOLDER = "import relate, sys\ndb = relate.connect(sys.argv[1])\nprint('ready', flush=True)\nsys.stdin.readline()\ndb.close()\n"


def run_load(cli, tmp_path, data, store_dir=None, *flags):
    f = tmp_path / "in.json"
    f.write_text(json.dumps(data))
    return cli("load", f, "--store", store_dir or tmp_path / "s", *flags)


def clean(r, code):
    out = r.stdout + r.stderr
    assert r.returncode == code, out
    assert "Traceback" not in r.stderr, r.stderr


def test_an_invalid_file_is_refused_with_exit_2_and_no_traceback(cli, tmp_path, mini):
    mini["links"][0]["reason"] = ""
    clean(run_load(cli, tmp_path, mini), 2)


def test_a_file_that_does_not_exist_is_refused_with_exit_2_and_no_traceback(cli, tmp_path):
    clean(cli("load", tmp_path / "nope.json", "--store", tmp_path / "s"), 2)


def test_a_changed_node_type_is_refused_with_exit_2_and_no_traceback(cli, tmp_path, mini):
    assert run_load(cli, tmp_path, mini).returncode == 0
    node(mini, "g-lone").update(type="Habit", minimum="m", daily_target=1, mode="count", time_slots=[],
                                schedule={"kind": "daily"})  # fmt: skip
    del node(mini, "g-lone")["test_of_done"]  # g-lone is not related to the centre, so it carries no `live`
    del node(mini, "g-lone")["role"]
    r = run_load(cli, tmp_path, mini)
    clean(r, 2)
    assert "a_node_type_never_changes" in r.stdout + r.stderr


def test_missing_things_without_the_flag_exit_2_with_no_traceback(cli, tmp_path, mini):
    assert run_load(cli, tmp_path, mini).returncode == 0
    without(mini, "g-lone")
    clean(run_load(cli, tmp_path, mini), 2)


def test_a_refusal_in_the_middle_of_a_load_exits_2_with_no_traceback_and_writes_nothing(cli, tmp_path, mini):
    assert run_load(cli, tmp_path, mini).returncode == 0
    s = mod("store").open_store(str(tmp_path / "s"))
    try:
        s.query("MATCH (a:Node {id:'m-spare'}), (b:Node {id:'g-centre'}) CREATE (a)-[:SUPPORTS "
                "{id:'l-by-hand', reason:'by hand', parent_id:'g-centre', position:7, rank:9}]->(b)")  # fmt: skip
        before = snapshot(s)
    finally:
        s.close()
    node(mini, "g-b")["title"] = "Renamed"
    mini["nodes"].append({"id": "g-late", "type": "Goal", "title": "late", "important": False, "urgent": False,
                          "owner": "person", "live": True, "role": "later", "test_of_done": "x"})  # fmt: skip
    mini["links"].append(
        {"type": "SUPPORTS", "from": "g-late", "to": "g-centre", "reason": "r", "position": 7, "rank": 9}
    )
    clean(run_load(cli, tmp_path, mini), 2)
    s = mod("store").open_store(str(tmp_path / "s"))
    try:
        assert snapshot(s) == before
    finally:
        s.close()


def test_a_store_held_by_another_process_exits_5_with_no_traceback(cli, tmp_path, mini):
    path = tmp_path / "s"
    holder = subprocess.Popen(
        [sys.executable, "-c", HOLDER, str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    try:
        assert holder.stdout.readline().strip() == "ready"
        r = run_load(cli, tmp_path, mini, path)
    finally:
        holder.stdin.write("\n")
        holder.stdin.flush()
        holder.wait(timeout=30)
    clean(r, 5)
    assert "Stop" in r.stdout + r.stderr or "locked" in r.stdout + r.stderr


def test_a_store_path_that_is_a_file_is_refused_cleanly(cli, tmp_path, mini):
    (tmp_path / "afile").write_text("x")
    r = run_load(cli, tmp_path, mini, tmp_path / "afile")
    assert r.returncode in (2, 5), r.stdout + r.stderr  # derived: the documented refused (2) or unavailable (5)
    assert "Traceback" not in r.stderr, r.stderr


def test_a_store_made_by_a_newer_app_is_refused_cleanly(cli, tmp_path, mini):
    assert run_load(cli, tmp_path, mini).returncode == 0
    db = relate.connect(str(tmp_path / "s"))
    try:
        db.execute("MATCH (m:Meta {key:'schema'}) SET m.version = 99")
    finally:
        db.close()
    r = run_load(cli, tmp_path, mini)
    assert r.returncode in (2, 5), r.stdout + r.stderr  # derived: unavailable ("too old", 8.1) or refused
    assert "Traceback" not in r.stderr, r.stderr
    assert "newer" in (r.stdout + r.stderr).lower()
