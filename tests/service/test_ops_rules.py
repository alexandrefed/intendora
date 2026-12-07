"""Step 1b, review finding 5: the layer rules hold when the operations are called directly.

The functions are the ones step 1 created: `intendora.ops.links.put_link(tx, ctx, typ, from_id, to_id, desired,
existing)` and `intendora.ops.nodes.put_node(tx, ctx, desired, typ, existing)`. They had no refusal error, so this file
asserts a new one: `intendora.ops.Refused` (an Exception) with attributes `.rule` (the rule id) and `.message` (plain
text). Every refusal writes nothing. Each must-refuse has a must-allow twin.

Seam the builder must keep: when a load hits an ops refusal in the middle of its transaction, `load_grid` raises
`GridFileInvalid` (a problem whose `rule` is the ops rule), never a bare `Refused`, so the command exits 2.

Direction of REQUIRES and BLOCKS (read from the fixture's own reason texts): `a REQUIRES b` means a needs b, so the
blocker is `to`; `a BLOCKS b` means a stands in b's way, so the blocker is `from`. A Habit may be blocked, never block.
"""

import importlib
import json

import pytest

from conftest import mini_grid, mod
from intendora.ops.context import Ctx


def refused_class():
    cls = getattr(importlib.import_module("intendora.ops"), "Refused", None)
    if cls is None:
        pytest.fail("intendora.ops.Refused is not defined: the operations layer has no refusal error yet")
    return cls


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "store"))
    yield s
    s.close()


@pytest.fixture
def loaded(store):
    mod("loader").load_grid(store, mini_grid())
    return store


def ctx():
    return Ctx(actor="person", via="loader", settings={"time_zone": "Europe/Lisbon", "day_start": "04:00"})


def state(store):
    one = lambda c: store.query(c)[0]["c"]  # noqa: E731
    return (
        one("MATCH (n:Node) RETURN count(n) AS c"),
        one("MATCH ()-[r]->() RETURN count(r) AS c"),
        one("MATCH (e:Event) RETURN count(e) AS c"),
        store.query("MATCH (m:Meta {key:'schema'}) RETURN m.seq AS c")[0]["c"],
    )


def put_link(store, typ, frm, to, reason="a real reason", position=None, rank=1):
    link = {"type": typ, "from": frm, "to": to, "reason": reason, "position": position, "rank": rank}
    desired = mod("ops.links").link_properties(link)
    return store.transaction(lambda tx: mod("ops.links").put_link(tx, ctx(), typ, frm, to, desired, None))


def must_refuse(store, rule, call):
    before = state(store)
    with pytest.raises(refused_class()) as err:
        call()
    assert err.value.rule == rule, (err.value.rule, err.value.message)
    assert isinstance(err.value.message, str) and err.value.message.strip()
    assert state(store) == before  # nothing was written


def stored_props(store, node_id):
    return store.query("MATCH (n:Node {id:$i}) RETURN properties(n) AS p", {"i": node_id})[0]["p"]


def file_node(node_id):
    return next(n for n in mini_grid()["nodes"] if n["id"] == node_id)


def put_node(store, node, existing=None):
    nodes = mod("ops.nodes")
    return store.transaction(lambda tx: nodes.put_node(tx, ctx(), nodes.node_properties(node), node["type"], existing))


# ---------------------------------------------------------------- the reason
@pytest.mark.parametrize("reason", ["", "   ", "\t\n"])
@pytest.mark.parametrize(
    "typ, frm, to", [("SUPPORTS", "m-spare", "g-a"), ("REQUIRES", "g-a", "g-b"), ("BLOCKS", "g-b", "g-a")]
)
def test_a_link_with_an_empty_or_blank_reason_is_refused(loaded, typ, frm, to, reason):
    must_refuse(loaded, "a_reason_cannot_be_empty", lambda: put_link(loaded, typ, frm, to, reason=reason))


def test_a_link_with_a_short_reason_is_allowed(loaded):
    assert put_link(loaded, "SUPPORTS", "m-spare", "g-a", reason="x") is True


# ---------------------------------------------------------------- the position
@pytest.mark.parametrize("position", [0, 9, -1])
def test_a_position_outside_1_to_8_is_refused(loaded, position):
    must_refuse(
        loaded, "a_position_is_1_to_8", lambda: put_link(loaded, "SUPPORTS", "s-one", "m-spare", position=position)
    )


@pytest.mark.parametrize("position", [1, 8])
def test_the_edges_of_the_range_are_allowed(loaded, position):
    assert (
        put_link(
            loaded,
            "SUPPORTS",
            "s-one" if position == 1 else "h-b",
            "m-spare" if position == 1 else "g-centre",
            position=position,
        )
        is True
    )


def test_a_taken_position_under_a_parent_is_refused_and_a_free_one_allowed(loaded):
    must_refuse(loaded, "one_node_per_position_under_a_parent",
                lambda: put_link(loaded, "SUPPORTS", "m-spare", "g-centre", position=1))  # fmt: skip
    assert put_link(loaded, "SUPPORTS", "m-spare", "g-centre", position=5) is True


def test_a_ninth_positioned_child_is_refused_and_the_eighth_is_allowed(loaded):
    for i, position in enumerate((5, 6, 7, 8), start=1):  # g-centre holds 1 to 4
        assert put_link(loaded, "SUPPORTS", f"g-x{i}", "g-centre", position=position) is True
    must_refuse(loaded, "a_parent_has_at_most_eight_positioned_children",
                lambda: put_link(loaded, "SUPPORTS", "g-lone", "g-centre", position=3))  # fmt: skip
    # positionless children never count against the eight (A-11)
    assert put_link(loaded, "SUPPORTS", "g-lone", "g-centre", position=None) is True


# ---------------------------------------------------------------- allowed pairs
@pytest.mark.parametrize("frm, to", [("s-one", "q-a"), ("g-a", "h-a"), ("g-a", "m-a")])
def test_a_supports_pair_that_is_not_allowed_is_refused(loaded, frm, to):
    must_refuse(loaded, "that_link_is_not_allowed_between_these_types", lambda: put_link(loaded, "SUPPORTS", frm, to))


def test_a_step_supporting_a_milestone_is_allowed(loaded):
    assert put_link(loaded, "SUPPORTS", "s-one", "m-a") is True


# ---------------------------------------------------------------- a Habit is never the blocker
@pytest.mark.parametrize("typ, frm, to", [("REQUIRES", "m-a", "h-a"), ("BLOCKS", "h-a", "m-a")])
def test_a_habit_as_the_blocker_is_refused(loaded, typ, frm, to):
    must_refuse(loaded, "a_habit_cannot_be_a_blocker", lambda: put_link(loaded, typ, frm, to))


@pytest.mark.parametrize("typ, frm, to", [("REQUIRES", "h-a", "m-a"), ("BLOCKS", "m-a", "h-a")])
def test_a_habit_that_is_the_one_blocked_is_allowed(loaded, typ, frm, to):
    assert put_link(loaded, typ, frm, to) is True


# ---------------------------------------------------------------- the successor chain
def test_a_successor_loop_is_refused(loaded):
    node = {**file_node("m-a"), "predecessor_id": "m-next"}  # m-next already waits behind m-a
    must_refuse(loaded, "a_successor_chain_cannot_loop", lambda: put_node(loaded, node, stored_props(loaded, "m-a")))


def test_a_node_cannot_be_its_own_predecessor(loaded):
    node = {**file_node("m-a"), "predecessor_id": "m-a"}
    must_refuse(loaded, "a_successor_chain_cannot_loop", lambda: put_node(loaded, node, stored_props(loaded, "m-a")))


def test_a_new_successor_at_the_end_of_the_chain_is_allowed(loaded):
    node = {**file_node("m-next"), "id": "m-third", "title": "m-third", "predecessor_id": "m-next"}
    assert put_node(loaded, node) is True


# ---------------------------------------------------------------- the seam with the loader
def poisoned(mini, store):
    """A file that is valid on its own but asks for (g-centre, 7), which a hand-made link already holds."""
    mini["nodes"].append({"role": "later", "id": "g-late", "type": "Goal", "title": "late", "important": False, "urgent": False,
                          "owner": "person", "live": True, "test_of_done": "x"})  # fmt: skip
    mini["links"].append(
        {"type": "SUPPORTS", "from": "g-late", "to": "g-centre", "reason": "r", "position": 7, "rank": 9}
    )
    for n in mini["nodes"]:
        if n["id"] == "g-b":
            n["title"] = "Renamed"
    assert mod("gridfile").validate(mini) == []
    store.query(
        "MATCH (a:Node {id:'m-spare'}), (b:Node {id:'g-centre'}) "
        "CREATE (a)-[:SUPPORTS {id:'l-by-hand', reason:'by hand', parent_id:'g-centre', position:7, rank:9}]->(b)"
    )


def test_a_refusal_in_the_middle_of_a_load_is_a_grid_file_invalid_and_writes_nothing(loaded):
    data = mini_grid()
    poisoned(data, loaded)
    before = state(loaded)
    with pytest.raises(mod("gridfile").GridFileInvalid) as err:
        mod("loader").load_grid(loaded, data)
    assert any(p["rule"] == "one_node_per_position_under_a_parent" for p in err.value.problems), err.value.problems
    assert state(loaded) == before
    assert stored_props(loaded, "g-b")["title"] == "g-b"  # the rename that came first was not kept


def test_the_unedited_file_still_loads_quietly_beside_it(loaded):
    assert mod("loader").load_grid(loaded, mini_grid()).changed is False


def test_a_file_with_a_habit_as_the_blocker_is_refused_by_the_command_with_exit_2(cli, tmp_path):
    data = mini_grid()
    data["links"].append({"type": "REQUIRES", "from": "m-a", "to": "h-a", "reason": "x"})
    f = tmp_path / "g.json"
    f.write_text(json.dumps(data))
    r = cli("load", f, "--store", tmp_path / "s")
    assert r.returncode == 2, r.stdout + r.stderr
    assert "a_habit_cannot_be_a_blocker" in r.stdout + r.stderr and "Traceback" not in r.stderr
