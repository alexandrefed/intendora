"""Step 7b adds three fields to `ops.node_read.read_node`, and the connector's `read_node` (step 5a2) returns the same result: `successors`, `titles` and `carried_from`. Written by the tester; the builder never edits tests/.

What each field is (the node's own words, read as the contract; "derived" marks the tester's reading where they leave a gap):
    successors     `[{id, title, placement_reason, placement_reason_source}]`: the live nodes whose `predecessor_id` is this node, by id; a successor with no placement reason of its own has both reason fields `None`
    titles         `{id: title}` for every id the result names: the node itself, both ends of each of its links, the ids of `left_grid` and of `waiting`, and its predecessor; and for nothing else (derived: a successor
                   is named with its own title in `successors`, so it is not added here)
    carried_from   `{link id: title}` for each link of the node whose `reason_source` is `carried:<old link id>`: the title of the node the OLD link started from, which is the store's answer for that link id,
                   not simply the node's current predecessor
The grid is step 9c's (`support_confirm_achieved.confirm_grid`: a Milestone chain `m-b` -> `m-b-next` whose successor has no reason of its own, so the reason is carried when the person confirms); successions are made by the real
`confirm_achieved`. Titles are made different from ids so a title read from the wrong place shows.
With `ai_reads_why` off the connector's answer keeps the three fields and carries no private key; the tool is checked when it is in the connector of this base (step 5a2), the filter it uses is checked always.
"""

import importlib.util
import json

import pytest
from support_confirm_achieved import NEXT_REASON, confirm, live_supports, open_confirm
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, good

from conftest import mod

TITLES = {
    "g-centre": "The whole chart",
    "g-b": "Sand and sail",
    "m-a": "First Milestone",
    "m-next": "Second Milestone",
    "m-b": "Chain one",
    "m-b-next": "Chain two",
    "m-b-next2": "Chain three",
    "g-x1": "Left the grid",
    "g-x2": "Waiting its turn",
}


FOLLOW = (
    "MATCH (a:Node {id:$f}), (b:Node {id:$t}) CREATE (a)-[:FOLLOWS {id:$lid, after_id:$t, follower_id:$f, reason:$r, "
    "reason_source:'person'}]->(b)"
)


@pytest.fixture
def store(tmp_path):
    s = open_confirm(tmp_path / "s")
    for node_id, title in TITLES.items():
        if node_id != "m-b-next2":
            s.query("MATCH (n:Node {id: $id}) SET n.title = $t RETURN n.id AS id", {"id": node_id, "t": title})
    s.query(
        "CREATE (n:Node:Milestone {id: 'm-b-next2', title: $t, test_of_done: 'x', target_date: '2027-03-01', important: false, urgent: false, "
        "owner: 'person'}) RETURN n.id AS id",
        {"t": TITLES["m-b-next2"]},
    )
    s.query(FOLLOW, {"f": "m-b-next2", "t": "m-b-next", "lid": "l-follow-b2", "r": "It comes next."})
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


def read(store, node_id):
    return json.loads(json.dumps(mod("ops.node_read").read_node(store, node_id, now=NOW_MON), default=str))


def named(result):
    """Every id the result names, apart from its successors."""
    ids = {result["node"]["id"], *result["left_grid"], *result["waiting"]}
    for link in result["links"]:
        ids.update((link["from"], link["to"]))
    if result["node"].get("predecessor_id"):
        ids.add(result["node"]["predecessor_id"])
    return ids


def title_of(store, node_id):
    return store.query("MATCH (n:Node {id: $id}) RETURN n.title AS t", {"id": node_id})[0]["t"]


def carried_links(result):
    return [link for link in result["links"] if str(link.get("reason_source") or "").startswith("carried:")]


# ---------------------------------------------------------------- successors
def test_successors_give_each_ones_id_title_and_placement_reason_with_its_source(store):
    out = read(store, "m-a")
    assert out["successors"] == [
        {
            "id": "m-next",
            "title": TITLES["m-next"],
            "placement_reason": NEXT_REASON,
            "placement_reason_source": "person",
        }
    ], out["successors"]


def test_a_successor_with_no_reason_of_its_own_has_both_reason_fields_empty_but_present(store):
    (one,) = read(store, "m-b")["successors"]
    assert set(one) == {"id", "title", "placement_reason", "placement_reason_source"}
    assert (one["id"], one["title"], one["placement_reason"], one["placement_reason_source"]) == (
        "m-b-next",
        TITLES["m-b-next"],
        None,
        None,
    )


def test_a_node_nobody_follows_has_no_successors_and_every_node_read_has_the_three_fields(store):  # the twin
    out = read(store, "m-d")
    assert out["successors"] == [] and out["carried_from"] == {}
    assert {"successors", "titles", "carried_from"} <= set(out)
    assert all({"successors", "titles", "carried_from"} <= set(read(store, n)) for n in ("g-centre", "h-a", "s-one"))


def test_an_archived_successor_is_not_listed(store):
    store.query("MATCH (n:Node {id: 'm-next'}) SET n.archived_at = datetime('2026-12-01T10:00:00Z') RETURN n.id AS id")
    assert read(store, "m-a")["successors"] == []


# ---------------------------------------------------------------- titles
def with_left_and_waiting(store):
    """Two children of g-b off its places: one that left the grid, one that waits (what the roll and a full block leave behind)."""
    store.query(
        "MATCH (:Node {id: 'g-x1'})-[r:SUPPORTS]->(:Node {id: 'g-b'}) SET r.position = null, r.left_grid_on = date('2026-12-01') RETURN count(r) AS n"
    )
    store.query(
        "MATCH (:Node {id: 'g-x2'})-[r:SUPPORTS]->(:Node {id: 'g-b'}) SET r.position = null, r.waiting = true RETURN count(r) AS n"
    )


def test_titles_cover_every_id_the_result_names_and_nothing_more(store):
    with_left_and_waiting(store)
    out = read(store, "g-b")
    assert out["left_grid"] == ["g-x1"] and out["waiting"] == ["g-x2"], "the setup did not make the two states"
    assert set(out["titles"]) == named(out), sorted(set(out["titles"]) ^ named(out))
    for node_id, title in out["titles"].items():
        assert title == title_of(store, node_id), (node_id, title)
    assert out["titles"]["g-x1"] == TITLES["g-x1"] and out["titles"]["g-x2"] == TITLES["g-x2"]


def test_the_predecessor_and_both_ends_of_a_link_are_named_but_a_successor_is_not(store):
    out = read(store, "m-next")  # waits behind m-a: no link of its own yet, only its predecessor
    assert out["node"]["predecessor_id"] == "m-a" and out["links"] == []
    assert out["titles"] == {"m-next": TITLES["m-next"], "m-a": TITLES["m-a"]}, out["titles"]
    follow = read(store, "m-a")  # the twin: m-next follows m-a, and is not one of the ids m-a's own result names
    assert "m-next" not in follow["titles"] and set(follow["titles"]) == named(follow)
    assert {"m-a", "g-centre", "g-a"} <= set(follow["titles"]), "both ends of each link are named"
    assert follow["titles"]["g-centre"] == TITLES["g-centre"]


def test_a_node_with_nothing_around_it_names_only_itself(store):
    store.query(
        "CREATE (n:Node:Step {id: 's-alone', title: 'Alone', important: false, urgent: false, owner: 'person'}) RETURN n.id AS id"
    )
    assert read(store, "s-alone")["titles"] == {"s-alone": "Alone"}


# ---------------------------------------------------------------- carried_from
def test_after_one_succession_the_carried_link_names_the_node_it_was_carried_from(mon, store):
    good(confirm(mon, "m-b"))
    out = read(store, "m-b-next")
    (link,) = carried_links(out)
    old = link["reason_source"].split(":", 1)[1]
    asked = store.query("MATCH (a:Node)-[r {id: $id}]->(:Node) RETURN a.id AS id, a.title AS title", {"id": old})
    assert [a["id"] for a in asked] == ["m-b"], "the setup is not what the test thinks it is"
    assert out["carried_from"] == {link["id"]: TITLES["m-b"]}, out["carried_from"]


def test_after_two_successions_the_link_names_the_node_the_link_it_points_at_started_from(mon, store):
    good(confirm(mon, "m-b"))
    good(confirm(mon, "m-b-next"))
    out = read(store, "m-b-next2")
    (link,) = carried_links(out)
    old = link["reason_source"].split(":", 1)[1]
    (asked,) = store.query("MATCH (a:Node)-[r {id: $id}]->(:Node) RETURN a.title AS title", {"id": old})
    assert asked["title"] == TITLES["m-b-next"], "the second carry points at the link of the first successor"
    assert out["carried_from"] == {link["id"]: asked["title"]}, out["carried_from"]
    first = read(store, "m-b-next")  # the twin: the first successor's own carried link still names the first node
    (first_link,) = [x for x in carried_links(first)]
    assert first["carried_from"][first_link["id"]] == TITLES["m-b"]


def test_a_carried_link_names_what_the_store_says_even_when_the_predecessor_is_another_node(mon, store):
    good(confirm(mon, "m-b"))
    store.query("MATCH (:Node {id: 'm-b-next'})-[r:FOLLOWS]->(:Node) DELETE r")
    store.query(FOLLOW, {"f": "m-b-next", "t": "m-d", "lid": "l-follow-moved", "r": "It moved."})
    # the predecessor is no longer the node the link came from
    out = read(store, "m-b-next")
    assert out["node"]["predecessor_id"] == "m-d"
    (link,) = carried_links(out)
    assert out["carried_from"] == {link["id"]: TITLES["m-b"]}, "it named the predecessor, not the link's own from-node"


def test_only_carried_links_are_in_carried_from(mon, store):
    assert read(store, "m-a")["carried_from"] == {}
    good(confirm(mon, "m-b"))
    out = read(store, "m-b-next")
    assert len(out["links"]) >= 1 and set(out["carried_from"]) == {link["id"] for link in carried_links(out)}
    assert live_supports(store, "m-b-next", "g-b")  # the twin: the node does hold its link, and it is the carried one


# ---------------------------------------------------------------- with the switch off: the connector's read_node
PRIVATE_MARK = "MARKER-PRIVATE-purpose-text"


def private_everywhere(value):
    """Every key anywhere in a result that the AI filter keeps from an AI while the switch is off, and every string leaf holding the marker."""
    view = mod("view")
    found = []

    def walk(item):
        if isinstance(item, dict):
            for key, inner in item.items():
                if (
                    key in view.PRIVATE_KEYS
                    or key in view.ALWAYS_REMOVED
                    or (isinstance(key, str) and key.startswith("purpose_"))
                ):
                    found.append(key)
                walk(inner)
        elif isinstance(item, list):
            for inner in item:
                walk(inner)
        elif isinstance(item, str) and PRIVATE_MARK in item:
            found.append(item)

    walk(value)
    return found


def plant(store):
    store.query(
        "MATCH (n:Node {id: 'm-b-next'}) SET n.purpose_for_me_counted = $m, n.look_back_json = $j RETURN n.id AS id",
        {"m": PRIVATE_MARK, "j": json.dumps({"successes": [PRIVATE_MARK]})},
    )


def test_the_filter_the_connector_uses_keeps_the_three_fields_and_drops_what_is_private(mon, store):
    good(confirm(mon, "m-b"))
    plant(store)
    person = read(store, "m-b-next")
    assert private_everywhere(person), "the setup planted nothing the filter would drop"
    filtered = mod("view").ai_filter(person, False, set())
    assert private_everywhere(filtered) == [], private_everywhere(filtered)
    for field in ("successors", "titles", "carried_from"):
        assert filtered[field] == person[field], field
    assert filtered["carried_from"], "the carried title was lost with the private keys"
    kept_on = mod("view").ai_filter(person, True, set())  # the twin: with the switch on the person's words reach the AI
    assert private_everywhere(kept_on)


CONNECTOR = importlib.util.find_spec("intendora.mcp.node_tools") is not None


@pytest.mark.skipif(not CONNECTOR, reason="the connector's read_node is step 5a2; it is not in this base")
@pytest.mark.parametrize("switch", [False, True])
def test_the_connectors_read_node_carries_the_three_fields_and_with_the_switch_off_no_private_key(tmp_path, switch):
    from support_connector_serve import call_json, connect, live_app

    from conftest import mod as m

    store = open_confirm(tmp_path / "live")
    try:
        store.query("MATCH (s:Settings {key: 'settings'}) SET s.ai_reads_why = $v RETURN s.key AS k", {"v": switch})
        store.query("MATCH (n:Node {id: 'm-a'}) SET n.title = 'First Milestone' RETURN n.id AS id")
        plant_on = "m-next"
        store.query(
            "MATCH (n:Node {id: $id}) SET n.purpose_for_me_counted = $m RETURN n.id AS id",
            {"id": plant_on, "m": PRIVATE_MARK},
        )
        token, _cid = connect(store)
        live = live_app(store, clock=CLOCK_MON)
        try:
            out = call_json(live, token, "read_node", {"node_id": plant_on})
        finally:
            live.stop()
        expected = json.loads(json.dumps(m("ops.node_read").read_node(store, plant_on, now=NOW_MON), default=str))
        for field in ("successors", "titles", "carried_from"):
            assert out[field] == expected[field], field
        assert (private_everywhere(out) == []) is (not switch), private_everywhere(out)
    finally:
        store.close()
