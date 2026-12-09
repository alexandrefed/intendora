"""GR32: schema 5 carries a 0.3.1 store over with nothing lost: `ring` and `basic` become `pillar`, a pillar's test of done and date become a Note in the same words, `ongoing` goes, and the guide is replaced with every Note still linked to its question.

The store is shaped like the real one (invented words only): a centre with its line, seven goals around it, two holding a test of done, one of them `basic`, one `ongoing`; a Milestone with a Step under one; five Notes, two answering the Note question `4.o1`; Settings with a path and a start goal; a guide at version 2.0.0.
"""

import json

import pytest
from support_g_world import NOW  # noqa: F401  (keeps the shared support importable from this folder)
from test_startup_backup import make_store, meta_version, serve, spy  # noqa: F401

from conftest import mod

LINES = {"g-tools": ("Every tester has the tool", "2028-02-29"), "g-books": ("The first draft is read", "2028-04-30")}
PILLARS = ("g-tools", "g-books", "g-rest", "g-body", "g-craft", "g-money", "g-people")
PROPOSALS = {  # what a 0.3.1 AI proposed: two goals holding the old roles, one milestone
    "p-ring": {
        "type": "Goal",
        "title": "Sleep",
        "role": "ring",
        "ongoing": True,
        "parent_id": "g-centre",
        "position": 8,
    },
    "p-basic": {"type": "Goal", "title": "Money", "role": "basic", "parent_id": "g-centre", "position": 8},
    "p-milestone": {"type": "Milestone", "title": "Ship it", "parent_id": "g-tools", "position": 2},
}
BEFORE = "MATCH (n) WHERE n:Node OR n:Note OR n:Settings RETURN properties(n) AS p ORDER BY coalesce(n.id, n.key)"
LINKS = "MATCH (a)-[r:SUPPORTS]->(b) RETURN a.id AS a, b.id AS b, r.reason AS reason, r.position AS position ORDER BY a.id, b.id"


def goal(store, node_id, role, **props):
    store.query(
        "CREATE (n:Node:Goal) SET n = $p",
        {
            "p": {
                "id": node_id,
                "title": node_id.removeprefix("g-").title(),
                "important": False,
                "urgent": False,
                "owner": "person",
                "role": role,
                "said": node_id,
                **props,
            }
        },
    )


def link(store, a, b, position, reason):
    store.query(
        "MATCH (a:Node {id: $a}), (b:Node {id: $b}) CREATE (a)-[:SUPPORTS {reason: $r, position: $n, reason_source: 'person'}]->(b)",
        {"a": a, "b": b, "r": reason, "n": position},
    )


@pytest.fixture
def old(tmp_path):
    """A schema 4 store: the new code builds the empty store, then the old shapes are written into it."""
    s = mod("store").open_store(str(tmp_path / "store"))
    mod("schema").ensure(s)
    goal(
        s,
        "g-centre",
        "centre",
        test_of_done="One hundred people use it",
        target_date="2029-01-31",
        date_precision="month",
        told_as="a hundred users",
        why_theirs="I want to be useful",
    )
    for n, name in enumerate(PILLARS, 1):
        role = "basic" if name == "g-rest" else "ring"
        extra = {"ongoing": True} if name == "g-body" else {}
        if name in LINES:
            extra = {"test_of_done": LINES[name][0], "target_date": LINES[name][1]}
            if name == "g-books":
                extra["not_yet_known"] = ["target_date"]
        goal(s, name, role, **extra)
        link(s, name, "g-centre", n, f"Reason for {name}")
    s.query(
        "CREATE (n:Node:Milestone {id: 'm-first', title: 'First release', important: false, urgent: false, owner: 'person', test_of_done: 'It is out', target_date: date('2028-01-31'), said: 'First release'}) RETURN n.id"
    )
    s.query(
        "CREATE (n:Node:Step {id: 's-write', title: 'Write the notes', important: false, urgent: false, owner: 'person', said: 'Write the notes'}) RETURN n.id"
    )
    link(s, "m-first", "g-tools", 1, "It is the first line")
    link(s, "s-write", "m-first", 1, "It starts it")
    for n in range(1, 6):
        s.query(
            "CREATE (n:Note {id: $id, title: $t, said: $t, rev: 1}) RETURN n.id",
            {"id": f"n-{n}", "t": f"Note number {n} in their words"},
        )
    for n in (1, 2):
        s.query(
            "MATCH (n:Note {id: $id}), (g:GuideQuestion {key: '4.o1'}) CREATE (n)-[:ANSWERS]->(g)", {"id": f"n-{n}"}
        )
    for pid, payload in PROPOSALS.items():
        s.query(
            "CREATE (p:Proposal) SET p = $p RETURN p.id",
            {"p": {"id": pid, "kind": "node", "status": "waiting", "payload_json": json.dumps(payload)}},
        )
    s.query("MERGE (s:Settings {key: 'settings'}) SET s.path = 'many_things', s.start_goal = 'g-tools' RETURN s.key")
    s.query("MATCH (g:Guide {key: 'guide'}) SET g.version = '2.0.0'")
    s.query("MATCH (m:Meta {key: 'schema'}) SET m.version = 4")
    yield s
    s.close()


def counts(store):
    return store.query("MATCH (n) RETURN count(n) AS n")[0]["n"], store.query("MATCH ()-[r]->() RETURN count(r) AS n")[
        0
    ]["n"]


def test_a_store_shaped_like_a_real_one_is_carried_over_with_nothing_lost(old):
    before = {p["p"]["id"]: p["p"] for p in old.query("MATCH (n:Node) RETURN properties(n) AS p")}
    links = old.query(LINKS)
    settings = old.query("MATCH (s:Settings) RETURN properties(s) AS p")
    mod("schema").ensure(old)
    assert (
        old.query("MATCH (m:Meta {key: 'schema'}) RETURN m.version AS v")[0]["v"] == 7
    )  # GR37: schema 6 follows schema 5
    roles = old.query("MATCH (g:Goal) RETURN g.id AS id, g.role AS role")
    assert {r["id"] for r in roles if r["role"] == "pillar"} == set(PILLARS)
    assert not old.query("MATCH (g:Goal) WHERE g.role IN ['ring', 'basic'] RETURN g.id")
    assert not old.query("MATCH (g:Goal) WHERE g.ongoing IS NOT NULL RETURN g.id")
    notes = [r["t"] for r in old.query("MATCH (n:Note) WHERE NOT n.id STARTS WITH 'n-' RETURN n.title AS t")]
    assert len(notes) == 2
    for name, (line, date) in LINES.items():
        title = name.removeprefix("g-").title()
        assert any(title in t and line in t and date in t for t in notes), (name, notes)
        after = old.query("MATCH (g:Goal {id: $id}) RETURN properties(g) AS p", {"id": name})[0]["p"]
        assert (
            after["test_of_done"] == line and str(after["target_date"]) == date and after["lasting"] is False
        )  # GR37: schema 6 gives the line back
        assert "date_precision" not in after
        assert not {"target_date"} & set(after.get("not_yet_known") or [])
    for node_id, props in {k: v for k, v in before.items() if k not in LINES and k != "g-body"}.items():
        now = old.query("MATCH (n:Node {id: $id}) RETURN properties(n) AS p", {"id": node_id})[0]["p"]
        pillar = props.get("role") in ("ring", "basic")
        assert now == {**props, **({"role": "pillar", "lasting": True} if pillar else {})}, (
            node_id
        )  # GR37: a pillar with no kept line is lasting
    assert old.query(LINKS) == links
    assert old.query("MATCH (s:Settings) RETURN properties(s) AS p") == settings
    assert (
        old.query("MATCH (g:Guide {key: 'guide'}) RETURN g.version AS v")[0]["v"]
        == mod("content").packaged_script()["version"]
    )
    answering = old.query("MATCH (n:Note)-[:ANSWERS]->(g:GuideQuestion) RETURN n.id AS id, g.key AS key ORDER BY n.id")
    assert answering == [{"id": "n-1", "key": "4.o1"}, {"id": "n-2", "key": "4.o1"}]


def test_goal_proposals_holding_the_old_roles_are_migrated_and_other_proposals_stay(old):
    mod("schema").ensure(old)
    got = {
        r["id"]: json.loads(r["payload"])
        for r in old.query("MATCH (p:Proposal) RETURN p.id AS id, p.payload_json AS payload")
    }
    assert got["p-ring"] == {"type": "Goal", "title": "Sleep", "role": "pillar", "parent_id": "g-centre", "position": 8}
    assert got["p-basic"]["role"] == "pillar" and "ongoing" not in got["p-basic"]
    assert got["p-milestone"] == PROPOSALS["p-milestone"]
    assert {r["status"] for r in old.query("MATCH (p:Proposal) RETURN p.status AS status")} == {"waiting"}


def test_a_goal_proposal_for_a_pillar_with_a_line_keeps_the_words_in_a_note(old):
    old.query(
        "MATCH (p:Proposal {id: 'p-ring'}) SET p.payload_json = $j",
        {"j": json.dumps({**PROPOSALS["p-ring"], "test_of_done": "Eight hours a night", "target_date": "2027-06-30"})},
    )
    mod("schema").ensure(old)
    payload = json.loads(old.query("MATCH (p:Proposal {id: 'p-ring'}) RETURN p.payload_json AS j")[0]["j"])
    assert not {"test_of_done", "target_date"} & set(payload)
    notes = [r["t"] for r in old.query("MATCH (n:Note) RETURN n.title AS t")]
    assert any("Sleep" in t and "Eight hours a night" in t and "2027-06-30" in t for t in notes), notes


def test_a_second_ensure_changes_nothing(old):
    mod("schema").ensure(old)
    once = counts(old)
    mod("schema").ensure(old)
    assert counts(old) == once


def test_a_version_4_store_gets_one_backup_and_the_copy_reads_version_4(spy, tmp_path, demo, capsys):  # noqa: F811
    path = make_store(tmp_path / "store", demo, version=4)
    s = mod("store").open_store(str(path))
    try:
        s.query("MATCH (g:Goal) WHERE g.role = 'pillar' SET g.role = 'ring'")
        assert s.query("MATCH (g:Goal {role: 'ring'}) RETURN count(g) AS n")[0]["n"] > 0
    finally:
        s.close()
    code, text = serve(capsys, "--store", path)
    assert code == 0, text
    copies = [
        n for n in (tmp_path / "backups").iterdir() if n.name.endswith("before-migration-4-to-7")
    ]  # GR37: one backup before both migrations
    assert len(copies) == 1 and len(list((tmp_path / "backups").iterdir())) == 1
    assert meta_version(copies[0] / "store", read_only=True) == 4
    copy = mod("store").open_store(str(copies[0] / "store"), read_only=True)
    try:
        assert copy.query("MATCH (g:Goal {role: 'ring'}) RETURN count(g) AS n")[0]["n"] > 0
    finally:
        copy.close()
    assert meta_version(path) == 7
