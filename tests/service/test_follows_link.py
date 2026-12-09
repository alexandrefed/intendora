"""GR52: what comes next is a FOLLOWS link in the graph, found through the link and not through a node property.

Written by the tester; the builder never edits tests/. Every test here is red on the base because the FOLLOWS link does not exist yet.

THE CONTRACT (derived from the brief, decisions 1 to 11).
The next item follows the one before it by `(next)-[:FOLLOWS]->(before)`, same direction as SUPPORTS. A live link holds `id`, `after_id` (the id it follows), `follower_id` (its own `from` id),
`reason`, `reason_source`, `created_at`, `created_by`. An ended link has `ended_at`, and `after_id`/`follower_id` are renamed `after_id_was`/`follower_id_was`; a link is ended, never deleted.
The store refuses a second live link with one `after_id` (a_node_has_one_successor), a second with one `follower_id` (a_node_follows_one_node) and one with no `reason` (what_comes_next_needs_a_reason).
No node keeps a `predecessor_id` property; `read_node` still answers `node.predecessor_id` when the node follows something. The link stays live after the follower takes the square.
`ops.follows.put(tx, ctx, node_id, predecessor_id, reason=None, source=None)` refuses a loop (a_successor_chain_cannot_loop) and a second follower (one_successor_per_node).
Schema 6 to 7 (`schema.ensure`) turns every `predecessor_id` property into a live link (an archived node's into an ended one), takes the words from `placement_reason`, else from the node's `replaced` event, else "" with `not_asked`.
The demo grid: `m-dinner-party` (Milestone at `g-kitchen` position 5) with `m-dinner-party-2` waiting behind it with a placement reason; `m-cook-three` a Milestone with nothing after it.
"""

import json

import pytest
import relate
from support_backup_restore_export import demo_store
from support_record_and_patch import CLOCK_MON, ORIGIN, good, new_key

from conftest import DEMO, mod

FIRST, SECOND, THIRD = "m-dinner-party", "m-dinner-party-2", "m-cook-three"
MILESTONE = {"test_of_done": "Eight guests, and nobody left hungry.", "target_date": "2027-05-30"}
SECOND_REASON = "A second dinner shows the first one was not luck."


@pytest.fixture
def store(tmp_path):
    s = demo_store(tmp_path)
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def grid():
    return json.loads(DEMO.read_text())


def node_file(data, node_id):
    return next(n for n in data["nodes"] if n["id"] == node_id)


def door(c, name, body, key=None):
    return c.post(f"/api/ops/{name}", json={**body, "idempotency_key": key or new_key()}, headers={"Origin": ORIGIN})


def add(c, node_id, title, reason, fields=None):
    return door(
        c, "add_successor", {"node_id": node_id, "title": title, "reason": reason, "fields": fields or MILESTONE}
    )


def change(c, node_id, **body):
    return door(c, "change_successor", {"node_id": node_id, **body})


def confirm(c, node_id):
    return good(door(c, "confirm_achieved", {"node_id": node_id, "outcome": "yes"}))


def made(body):
    return body["result"]["node_id"]


def links(store, follower=None):
    """Every FOLLOWS link as `{from, to, **props}`, live and ended, optionally only those that start at `follower`."""
    rows = store.query("MATCH (a:Node)-[r:FOLLOWS]->(b:Node) RETURN a.id AS frm, b.id AS to, properties(r) AS p")
    return [{"from": r["frm"], "to": r["to"], **r["p"]} for r in rows if follower in (None, r["frm"])]


def live(store, follower=None):
    return [link for link in links(store, follower) if link.get("ended_at") is None]


def ended(store, follower=None):
    return [link for link in links(store, follower) if link.get("ended_at") is not None]


def only_live(store, follower):
    got = live(store, follower)
    assert len(got) == 1, got
    return got[0]


def scalar(store, cypher, **params):
    return store.query(cypher, params)[0]["c"]


def events(store):
    return scalar(store, "MATCH (e:Event) RETURN count(e) AS c")


def seq(store):
    return scalar(store, "MATCH (m:Meta {key:'schema'}) RETURN m.seq AS c")


def position_of(store, node_id):
    return store.query(
        "MATCH (:Node {id:$id})-[r:SUPPORTS]->(:Node) WHERE r.ended_at IS NULL RETURN r.position AS p, r.reason AS reason",
        {"id": node_id},
    )


def with_predecessor_property(store):
    return scalar(store, "MATCH (n:Node) WHERE n.predecessor_id IS NOT NULL RETURN count(n) AS c")


def refuses(store, rule, cypher, **params):
    before = len(links(store))
    with pytest.raises(relate.IntegrityError, match=rule):
        store.query(cypher, params)
    assert len(links(store)) == before  # nothing was written


def new_follow(follower, to, after=None, **props):
    """A Cypher CREATE of one FOLLOWS link, by the store's own statement."""
    body = {
        "id": f"l-{follower}",
        "after_id": after or to,
        "follower_id": follower,
        "reason": "r",
        "reason_source": "person",
        **props,
    }
    body = {k: v for k, v in body.items() if v is not None}
    text = ", ".join(f"{k}: '{v}'" for k, v in body.items())
    return f"MATCH (a:Node {{id:'{follower}'}}), (b:Node {{id:'{to}'}}) CREATE (a)-[:FOLLOWS {{{text}}}]->(b)"


# ---------------------------------------------------------------- 1 loading makes the link and stores no property
def test_loading_the_demo_makes_one_live_link_with_the_files_words_and_no_predecessor_property(store):
    got = live(store)
    assert [(link["from"], link["to"]) for link in got] == [(SECOND, FIRST)]
    link = got[0]
    stored = store.query("MATCH (n:Node {id:$id}) RETURN n.placement_reason_source AS s", {"id": SECOND})[0]["s"]
    assert link["reason"] == node_file(grid(), SECOND)["placement_reason"] == SECOND_REASON
    assert link["reason_source"] == stored and stored
    assert link["after_id"] == FIRST and link["follower_id"] == SECOND
    assert link["id"] and link["created_at"] is not None
    assert with_predecessor_property(store) == 0


# ---------------------------------------------------------------- 2 confirming hands the square through the link
def test_confirming_the_first_gives_its_square_to_the_one_the_link_names_and_the_link_stays(mon, store):
    link = only_live(store, SECOND)
    square = position_of(store, FIRST)
    assert len(square) == 1 and square[0]["p"] is not None
    assert position_of(store, SECOND) == []  # waiting: no square yet
    confirm(mon, FIRST)
    placed = position_of(store, SECOND)
    assert len(placed) == 1 and placed[0]["p"] == square[0]["p"]
    assert placed[0]["reason"] == SECOND_REASON
    after = only_live(store, SECOND)
    assert (after["id"], after["reason"], after["reason_source"]) == (link["id"], link["reason"], link["reason_source"])


# ---------------------------------------------------------------- 3 the link decides, not a property
def test_with_the_link_gone_nothing_takes_the_freed_square(mon, store):
    assert len(live(store, SECOND)) == 1  # the link existed before the test removes it
    store.query("MATCH ()-[r:FOLLOWS]->() DELETE r")
    assert links(store) == []
    confirm(mon, FIRST)
    assert position_of(store, SECOND) == []
    assert (
        scalar(
            store,
            "MATCH (:Node)-[r:SUPPORTS]->(:Node {id:'g-kitchen'}) WHERE r.position = 5 AND r.ended_at IS NULL RETURN count(r) AS c",
        )
        == 0
    )


# ---------------------------------------------------------------- 4 loading again writes nothing
def test_loading_the_same_file_twice_writes_nothing_and_keeps_the_link_id(store):
    before = (events(store), seq(store), only_live(store, SECOND)["id"])
    mod("loader").load_grid(store, grid())
    assert (events(store), seq(store), only_live(store, SECOND)["id"]) == before
    assert len(links(store)) == 1


# ---------------------------------------------------------------- 5 a file that drops the chain ends the link
def test_a_file_that_no_longer_names_the_predecessor_ends_the_link(store):
    data = grid()
    node = node_file(data, SECOND)
    node.pop("predecessor_id")
    node.pop("placement_reason")
    data["links"].append(
        {
            "type": "SUPPORTS",
            "from": SECOND,
            "to": "g-kitchen",
            "reason": "It has a square of its own now.",
            "position": 7,
            "rank": 5,
        }
    )
    old = only_live(store, SECOND)
    mod("loader").load_grid(store, data)
    assert live(store) == []
    [gone] = ended(store, SECOND)
    assert gone["id"] == old["id"] and gone["ended_at"] is not None
    assert (gone["after_id_was"], gone["follower_id_was"]) == (FIRST, SECOND)
    assert "after_id" not in gone and "follower_id" not in gone
    assert mod("ops.node_read").read_node(store, FIRST)["successors"] == []
    assert with_predecessor_property(store) == 0


# ---------------------------------------------------------------- 6 the app's what-comes-next form makes and changes the link
def test_adding_what_comes_next_makes_a_link_with_the_persons_reason_and_changing_it_changes_the_link(mon, store):
    new = made(good(add(mon, THIRD, "Cook for four", "Because cooking for three comes first.")))
    link = only_live(store, new)
    assert (link["to"], link["after_id"], link["follower_id"]) == (THIRD, THIRD, new)
    assert (link["reason"], link["reason_source"]) == ("Because cooking for three comes first.", "person")
    assert with_predecessor_property(store) == 0
    good(change(mon, new, reason="Four is the next honest test."))
    again = only_live(store, new)
    assert (again["id"], again["reason"], again["reason_source"]) == (
        link["id"],
        "Four is the next honest test.",
        "person",
    )
    assert store.query("MATCH (n:Node {id:$id}) RETURN n.placement_reason AS r", {"id": new})[0]["r"] == again["reason"]


# ---------------------------------------------------------------- 7 removing a middle follower closes the chain with links, and reversing puts it back
def test_removing_a_middle_follower_closes_the_chain_and_reversing_reopens_the_old_links(mon, store):
    a = made(good(add(mon, FIRST, "Dinner for eight", "Eight is a table.")))
    b = made(good(add(mon, FIRST, "Dinner for ten", "Ten is a party.")))
    link_a, link_b = only_live(store, a), only_live(store, b)
    assert (link_a["to"], link_b["to"]) == (SECOND, a)
    removal = good(change(mon, a, remove=True))
    assert [link["id"] for link in ended(store, a)] == [link_a["id"]] and live(store, a) == []
    closed = only_live(store, b)
    assert (closed["to"], closed["reason"]) == (SECOND, "Ten is a party.")
    good(door(mon, "reverse_event", {"event_id": removal["events"][0]["id"]}))
    back_a, back_b = only_live(store, a), only_live(store, b)
    assert (back_a["id"], back_a["to"]) == (link_a["id"], SECOND)
    assert (back_b["id"], back_b["to"]) == (link_b["id"], a)
    assert back_b["reason"] == "Ten is a party."
    assert closed["id"] in [link["id"] for link in ended(store, b)]  # b's link to the second is ended again


# ---------------------------------------------------------------- 8 the deep dive shows the link
def test_the_deep_dive_lists_the_link_with_its_reason(mon):
    entry = None
    for page in range(1, 11):
        got = mon.get(f"/api/graph?page={page}")
        if got.status_code != 200 or not got.json().get("nodes"):
            break
        for node in got.json()["nodes"]:
            if node["id"] == SECOND:
                entry = [link for link in node["links"] if link["type"] == "FOLLOWS"]
    assert entry is not None, "the node was not in the deep dive"
    assert len(entry) == 1 and entry[0]["to"] == FIRST and entry[0]["reason"] == SECOND_REASON


# ---------------------------------------------------------------- 9 the node read still names the predecessor, from the link
def test_the_node_read_answers_the_predecessor_from_the_link_and_lists_no_follows_entry(mon, store):
    assert [link["to"] for link in live(store, SECOND)] == [FIRST]  # the answer below comes from this link
    got = mon.get(f"/api/node/{SECOND}")
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["node"]["predecessor_id"] == FIRST
    assert [link for link in body["links"] if link["type"] == "FOLLOWS"] == []
    plain = mon.get(f"/api/node/{FIRST}").json()
    assert "predecessor_id" not in plain["node"]
    assert [s["id"] for s in plain["successors"]] == [SECOND]  # the chain answer is the same


# ---------------------------------------------------------------- 10 the operation refuses a loop and a second follower, and allows a free place
def ctx_of(store):
    return mod("ops.context").context_for(store.query, "person", "web")


def put(store, node_id, predecessor, **kw):
    ctx = ctx_of(store)
    return store.transaction(lambda tx: mod("ops.follows").put(tx, ctx, node_id, predecessor, **kw))


def test_a_loop_and_a_second_follower_are_refused_and_a_free_place_is_allowed(store):
    refused = mod("ops").Refused
    before = links(store)
    with pytest.raises(refused) as loop:
        put(store, FIRST, SECOND, reason="A loop.", source="person")
    assert loop.value.rule == "a_successor_chain_cannot_loop"
    with pytest.raises(refused) as itself:
        put(store, THIRD, THIRD, reason="Itself.", source="person")
    assert itself.value.rule == "a_successor_chain_cannot_loop"
    with pytest.raises(refused) as second:
        put(store, THIRD, FIRST, reason="A second follower.", source="person")
    assert second.value.rule == "one_successor_per_node"
    assert links(store) == before  # nothing written
    assert put(store, THIRD, "g-health", reason="A free place.", source="person") is True  # twin
    assert only_live(store, THIRD)["to"] == "g-health"


# ---------------------------------------------------------------- 11 the store backs the rules
def test_the_store_refuses_a_second_follower_of_one_node_and_allows_a_free_one(store):
    refuses(store, "a_node_has_one_successor", new_follow(THIRD, FIRST))
    store.query(new_follow("m-shop-list", THIRD))  # twin: nothing follows m-cook-three yet
    assert len(live(store, "m-shop-list")) == 1


def test_the_store_refuses_one_node_following_two_and_allows_it_once(store):
    refuses(store, "a_node_follows_one_node", new_follow(SECOND, THIRD))
    store.query(new_follow(THIRD, "g-health"))
    assert len(live(store, THIRD)) == 1


def test_the_store_refuses_a_link_with_no_reason_and_allows_an_empty_one(store):
    refuses(store, "what_comes_next_needs_a_reason", new_follow(THIRD, "g-health", reason=None))
    store.query(new_follow(THIRD, "g-health", reason=""))  # an empty string is the "never asked" convention
    assert only_live(store, THIRD)["reason"] == ""


# ---------------------------------------------------------------- migration 6 to 7
C_WORDS = "C's words"
ODD, ARCHIVED = "m-shop-list", "g-guests"


@pytest.fixture
def old_store(mon, store):
    """A schema 6 shaped store: the follower of a reached node is placed (its words moved to a `replaced` event), a third waits, links are properties."""
    confirm(mon, FIRST)
    c = made(good(add(mon, SECOND, "Dinner for ten", C_WORDS)))
    store.query("MATCH (a:Node)-[r:FOLLOWS]->(b:Node) WHERE r.ended_at IS NULL SET a.predecessor_id = b.id")
    store.query("MATCH ()-[r:FOLLOWS]->() DELETE r")
    store.query(f"MATCH (n:Node {{id:'{ODD}'}}) SET n.predecessor_id = '{THIRD}'")  # words exist nowhere
    store.query(
        f"MATCH (n:Node {{id:'{ARCHIVED}'}}) SET n.predecessor_id = 'g-pantry', n.archived_at = '2026-12-01T00:00:00+00:00'"
    )
    store.query("MATCH (m:Meta {key:'schema'}) SET m.version = 6")
    assert with_predecessor_property(store) == 4 and links(store) == [] and c
    return store


def version(store):
    return scalar(store, "MATCH (m:Meta {key:'schema'}) RETURN m.version AS c")


def test_migrating_makes_one_live_link_per_property_with_the_recovered_words(old_store):
    mod("schema").ensure(old_store)
    assert version(old_store) == 7 and with_predecessor_property(old_store) == 0
    second = only_live(old_store, SECOND)
    assert (second["to"], second["reason"], second["reason_source"]) == (
        FIRST,
        SECOND_REASON,
        "person",
    )  # from its `replaced` event
    [c] = [link for link in live(old_store) if link["to"] == SECOND]
    assert (c["reason"], c["reason_source"], c["after_id"], c["follower_id"]) == (C_WORDS, "person", SECOND, c["from"])
    assert len({link["id"] for link in live(old_store)}) == len(live(old_store))


def test_a_follower_whose_words_exist_nowhere_gets_an_empty_reason_marked_not_asked(old_store):
    mod("schema").ensure(old_store)
    odd = only_live(old_store, ODD)
    assert (odd["to"], odd["reason"], odd["reason_source"]) == (THIRD, "", "not_asked")


def test_an_archived_node_gets_an_ended_link_and_leaves_its_predecessor_free(old_store):
    mod("schema").ensure(old_store)
    assert live(old_store, ARCHIVED) == []
    [gone] = ended(old_store, ARCHIVED)
    assert (gone["after_id_was"], gone["follower_id_was"]) == ("g-pantry", ARCHIVED)
    assert "after_id" not in gone and "follower_id" not in gone
    assert scalar(old_store, "MATCH ()-[r:FOLLOWS]->() WHERE r.after_id = 'g-pantry' RETURN count(r) AS c") == 0


def test_migrating_again_changes_nothing(old_store):
    mod("schema").ensure(old_store)
    first = (seq(old_store), events(old_store), sorted(links(old_store), key=lambda link: link["id"]))
    assert len(first[2]) == 4  # four former properties, so the comparison below is not of two empty lists
    mod("schema").ensure(old_store)
    assert (seq(old_store), events(old_store), sorted(links(old_store), key=lambda link: link["id"])) == first
    assert version(old_store) == 7


def test_migrating_writes_no_event(old_store):
    before = (events(old_store), seq(old_store))
    mod("schema").ensure(old_store)
    assert version(old_store) == 7 and (events(old_store), seq(old_store)) == before
