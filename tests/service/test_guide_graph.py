"""Setup rebuild T1, test 1 (SPEC section 1 decisions 1 to 5, section 3 "The guide graph"): the guide lives in Relate and that graph is the source. Written by the tester; the builder never edits tests/.

Names the builder implements (SPEC section 3 names the pieces; the module and the edit operation are the tester's reading, "derived"):
    intendora.model.SCHEMA_VERSION == 6, `schema.ensure` seeds the guide the first time (labels outside `:Node`: Guide, GuidePart, GuideQuestion, Path, StartingPoint, GuideMethod)
    intendora.ops.guide_graph.load(query) -> the script dict the evaluator takes; export(query) -> the same dict as byte-stable JSON text; seed(tx, script)
    intendora.ops.guide_graph.edit(store, body, *, actor, via, now=None, connection=None, centre=None)   body {key, field, value, idempotency_key}: one field of a guide question or part;
        one `guide_edited` event with before and after; refused `no_such_guide_node` / `a_guide_field_is_known` for an unknown key or field; a value equal to the stored one writes nothing
    `content.load_script()` and the AI's `read_session_script` serve the store's guide, so an edit shows at once.
Edges: `(:GuidePart)-[:ASKS {order}]->(:GuideQuestion)`, `(:Path {key})-[:STARTS {order}]->(:GuideQuestion)`.
"""

import json

import pytest
from support_store import blank_store, connect_who

from conftest import ROOT, mod
from intendora.ops import OpError
from script_v2_walk import approved_v2, walk

SEED_FILE = ROOT / "src" / "intendora" / "content" / "sessions.json"
PATH_KEYS = ["test_becomes_goal", "one_in_the_centre", "kept_as_it_is", "direction_and_dated_line"]
SQUARE_QUESTIONS = [
    "1.2",
    "1.4a",
    "4.1",
    "5.3",
    "5.6",
    "6.3",
    "6.5a",
    "6.9",
    "8.5",
]  # what fills the centre, ring, Milestone, Step, Habit, review day and look-at-grid setting (restored from 4bb58dda)


@pytest.fixture
def store(tmp_path):
    s = blank_store(tmp_path / "g")
    yield s
    s.close()


def rows(store, cypher, **params):
    return store.query(cypher, params)


def test_the_schema_version_is_6_and_a_new_store_holds_one_part_and_one_question_node_per_seed_entry(store):
    assert mod("model").SCHEMA_VERSION == 6
    seed = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    assert rows(store, "MATCH (g:Guide) RETURN count(g) AS n")[0]["n"] == 1
    assert rows(store, "MATCH (p:GuidePart) RETURN count(p) AS n")[0]["n"] == len(seed["sessions"])
    assert rows(store, "MATCH (q:GuideQuestion) RETURN count(q) AS n")[0]["n"] == len(list(walk(seed)))


def test_the_export_of_a_freshly_seeded_store_equals_the_seed_file_and_is_byte_stable(store):
    graph = mod("ops.guide_graph")
    first = graph.export(store.query)
    assert json.loads(first) == json.loads(SEED_FILE.read_text(encoding="utf-8"))
    assert graph.export(store.query) == first
    assert graph.load(store.query) == json.loads(first)


def test_an_edit_of_a_questions_why_shows_at_once_in_the_ais_read_is_recorded_and_shows_in_the_next_export(tmp_path):
    store = blank_store(tmp_path / "e")
    who = connect_who(store)
    try:
        new_why = "Because the person decides, and this is where they say what they want."
        old_why = next(q for _, q in walk(approved_v2()) if q["id"] == "1.1")["why"]
        edit = mod("ops.guide_graph").edit(
            store,
            {"key": "1.1", "field": "why", "value": new_why, "idempotency_key": "guide-edit-1"},
            actor=who.kw["actor"],
            via=who.kw["via"],
            connection=who.id,
        )
        step = mod("ops.setup_needs").read(
            store, {"actor": who.kw["actor"], "via": who.kw["via"], "connection": who.id}
        )["next"]
        assert new_why in step["say"] and old_why not in step["say"]
        events = rows(
            store,
            "MATCH (e:Event) WHERE e.kind = 'guide_edited' RETURN e.actor AS actor, e.before_json AS b, e.after_json AS a",
        )
        assert len(events) == 1 and events[0]["actor"] == who.kw["actor"]
        assert old_why in events[0]["b"] and new_why in events[0]["a"], "the event keeps the words before and after"
        exported = json.loads(mod("ops.guide_graph").export(store.query))
        assert next(q for _, q in walk(exported) if q["id"] == "1.1")["why"] == new_why
        assert edit
        # the allowed twin: the same value again writes nothing
        before = rows(store, "MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
        mod("ops.guide_graph").edit(
            store,
            {"key": "1.1", "field": "why", "value": new_why, "idempotency_key": "guide-edit-2"},
            actor=who.kw["actor"],
            via=who.kw["via"],
            connection=who.id,
        )
        assert rows(store, "MATCH (e:Event) RETURN count(e) AS n")[0]["n"] == before
    finally:
        store.close()


@pytest.mark.parametrize(("key", "field"), [("9.99", "why"), ("1.1", "no_such_field")])
def test_an_edit_of_an_unknown_question_or_field_is_refused_and_writes_nothing(store, key, field):
    before = rows(store, "MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    with pytest.raises(OpError):
        mod("ops.guide_graph").edit(
            store, {"key": key, "field": field, "value": "x", "idempotency_key": "k"}, actor="person", via="cli"
        )
    assert rows(store, "MATCH (e:Event) RETURN count(e) AS n")[0]["n"] == before
    mod("ops.guide_graph").edit(
        store,
        {"key": "1.1", "field": "why", "value": "A real why.", "idempotency_key": "k2"},
        actor="person",
        via="cli",
    )


def available_questions(store, path, *, centre_exists):
    """The questions a part still asks on `path`, as the setup's read filters them (queries/guide.py OPEN_QUESTIONS): once a centre exists no path's own
    (ADDS) question holds; before one exists the path's LEAVES_OUT go and only its own ADDS stay."""
    asked = {
        (r["part"], r["q"])
        for r in rows(store, "MATCH (p:GuidePart)-[:ASKS]->(q:GuideQuestion) RETURN p.key AS part, q.key AS q")
    }
    adds_of_any = {r["q"] for r in rows(store, "MATCH (:Path)-[:ADDS]->(q) RETURN q.key AS q")}
    adds = {r["q"] for r in rows(store, "MATCH (:Path {key: $k})-[:ADDS]->(q) RETURN q.key AS q", k=path)}
    left = {r["q"] for r in rows(store, "MATCH (:Path {key: $k})-[:LEAVES_OUT]->(q) RETURN q.key AS q", k=path)}
    if centre_exists:
        return {(part, q) for part, q in asked if q not in adds_of_any}
    return {(part, q) for part, q in asked if q not in left and (q not in adds_of_any or q in adds)}


def needs_links(store):
    return [
        (r["a"], r["b"])
        for r in rows(store, "MATCH (a:GuidePart)-[:NEEDS]->(b:GuidePart) RETURN a.key AS a, b.key AS b")
    ]


@pytest.mark.parametrize("centre_exists", [False, True])
@pytest.mark.parametrize("path", PATH_KEYS)
def test_each_paths_adds_and_leaves_out_leave_every_part_reachable_through_its_needs_links(store, path, centre_exists):
    parts = {r["k"] for r in rows(store, "MATCH (p:GuidePart) RETURN p.key AS k")}
    live = {part for part, _ in available_questions(store, path, centre_exists=centre_exists)}
    links = needs_links(store)
    assert {x for link in links for x in link} <= parts, "a NEEDS link names a part that does not exist"
    assert parts - live == set(), (
        f"{path}: no question is left to ask in {sorted(parts - live)}, so a part that needs them can never hold"
    )
    # no part waits on a part that waits on it: every NEEDS chain ends
    needed = {a: [b for x, b in links if x == a] for a in parts}
    for start in sorted(parts):
        seen, todo = set(), list(needed[start])
        while todo:
            part = todo.pop()
            assert part != start, f"{start} needs itself through its NEEDS links"
            if part not in seen:
                seen.add(part)
                todo += needed[part]


def test_a_part_whose_every_question_is_left_out_is_found_by_the_reachability_check(store):
    """The check itself can fail: leave out every question of the centre part and the part is no longer live."""
    leave = [r["q"] for r in rows(store, "MATCH (:GuidePart {key: 'centre'})-[:ASKS]->(q) RETURN q.key AS q")]
    store.query(
        "MATCH (p:Path {key: 'kept_as_it_is'}), (q:GuideQuestion) WHERE q.key IN $keys CREATE (p)-[:LEAVES_OUT]->(q) RETURN count(q) AS n",
        {"keys": leave},
    )
    live = {part for part, _ in available_questions(store, "kept_as_it_is", centre_exists=False)}
    assert "centre" not in live
    assert "centre" in {part for part, _ in available_questions(store, "one_in_the_centre", centre_exists=False)}, (
        "the other paths are untouched"
    )


@pytest.mark.parametrize("centre_exists", [False, True])
@pytest.mark.parametrize("path", PATH_KEYS)
def test_each_path_reaches_every_starting_square_and_setting(store, path, centre_exists):
    """The questions that fill the centre, ring, Milestone, Step, Habit, review day and look-at-grid setting are asked on every path, once their part's NEEDS are met."""
    asked = {
        r["q"]: r["part"]
        for r in rows(store, "MATCH (p:GuidePart)-[:ASKS]->(q:GuideQuestion) RETURN p.key AS part, q.key AS q")
    }
    live = available_questions(store, path, centre_exists=centre_exists)
    missing = [q for q in SQUARE_QUESTIONS if q in asked and (asked[q], q) not in live]
    unasked = [q for q in SQUARE_QUESTIONS if q not in asked]
    assert not unasked, f"no part asks {unasked}"
    if centre_exists:
        assert not missing, f"{path}: left out of the walk: {missing}"
    else:
        assert set(missing) <= {"1.2", "1.4a"}, (
            f"{path}: only the no-goal detour sets the centre's own questions aside, and they come back once a goal exists: {missing}"
        )
