"""The node state carries `owner` (architecture 9.3: "person" or "agent:<name>", always present), also in what a connected AI reads. Written by the tester; the builder never edits tests/.

An owner's name is not private: the AI's read of the day through the connector's read filter (`view.ai_filter`) keeps `owner` on every node, whether the person lets AIs read the why (`ai_reads_why`) or not,
and it equals what the page reads and what the store holds (`person` for a node with no owner stored). The filter itself only drops the private keys, so a node's `owner` passes it (the first test, a must-allow
that is green already); what is red until the state carries the key are the two reads.
"""

import pytest
from support_connector_serve import call_json, connect, live_app, make_store
from support_record_and_patch import NOW_MON

from conftest import mod


def stored_owners(store):
    rows = store.query("MATCH (n:Node) RETURN n.id AS id, n.owner AS owner")
    return {r["id"]: (r["owner"] or "person") for r in rows}


@pytest.fixture
def world(tmp_path):
    made = []

    def make(reads_why):
        store = make_store(tmp_path / f"store-{len(made)}", reads_why=reads_why)
        token, _ = connect(store)
        live = live_app(store)
        made.append((live, store))
        return store, live, token

    yield make
    for live, store in reversed(made):
        live.stop()
        store.close()


def test_the_read_filter_does_not_drop_an_owner():
    node = {"node_id": "s-x", "owner": "agent:helper", "purpose_why": "private"}
    out = mod("view").ai_filter({"nodes": [node]}, False, [])
    assert out["nodes"][0].get("owner") == "agent:helper", out  # must-allow: an owner passes
    assert "purpose_why" not in out["nodes"][0], "must-refuse: the filter still drops what is private"


@pytest.mark.parametrize("reads_why", [False, True])
def test_every_node_of_the_ais_read_of_the_day_carries_its_owner(world, reads_why):
    store, live, token = world(reads_why)
    out = call_json(live, token, "read_day", {"date": "2026-12-07"})
    owners = stored_owners(store)
    assert out["nodes"], "the AI read no node"
    missing = [n["node_id"] for n in out["nodes"] if "owner" not in n]
    assert not missing, f"nodes read through the connector with no `owner`: {missing[:5]}"
    wrong = {
        n["node_id"]: (n["owner"], owners[n["node_id"]]) for n in out["nodes"] if n["owner"] != owners[n["node_id"]]
    }
    assert not wrong, f"owner differs from the store: {wrong}"
    assert all(n["owner"] == "person" or n["owner"].startswith("agent:") for n in out["nodes"]), (
        "an owner is `person` or `agent:<name>`"
    )


def test_the_page_and_the_ai_read_the_same_owner_for_each_node(world):
    store, live, token = world(None)
    ai = {n["node_id"]: n.get("owner") for n in call_json(live, token, "read_day", {"date": "2026-12-07"})["nodes"]}
    web = {
        n["node_id"]: n.get("owner")
        for n in mod("ops.day").read_day(store, actor="person", via="web", now=NOW_MON)["nodes"]
    }
    assert ai == web and all(v is not None for v in web.values()), (
        "the two reads disagree about who owns a node, or one has none"
    )
