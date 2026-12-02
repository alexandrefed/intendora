"""16c, what the deep dive screen reads: the whole graph in pages, one node's history, the audits (Story 11.3; FR-44; FR-39). Written by the tester; the builder never edits tests/.

SAID PLAINLY: the page cannot get these today. `read_history` and `read_audits` exist as operations (`ops/history.py`, `ops/audits.py`, the connector's reads) but have no door the page can call, and `read_graph` does not exist. Names (derived; the build-graph node 16c lists `ops/graph.py` and nothing more):
    intendora.ops.graph.read_graph(store, *, actor="person", via="web", page=1, now=None) -> {nodes, page, page_size, total}, with `PAGE_SIZE` a module constant; `page` a whole number from 1 (`a_page_is_a_whole_number_from_1`, as `read_history`)
        each node: `{id, type, title, parent_id, position, links: [{type, to, reason, reason_source}]}`; `parent_id` is where the node sits (the target of its live SUPPORTS link that holds the lowest position, else any live SUPPORTS target; none for the centre goal);
        the order is the grouping the screen shows: a parent, then its children in position order (positionless ones after them), each followed by its own children; so a node never comes before its parent and the pages are slices of that one order;
        `links` are the live outgoing links (an ended link is history, not a link); `total` is the number of nodes; the pages together hold each node once.
    GET /api/graph?page=N          -> `{"ok": true, ...read_graph}` for the person in the app
    GET /api/history?node_id=X&page=N  -> `{"ok": true, ...read_history}`, and GET /api/audits -> `{"ok": true, ...read_audits}`.
Each must-refuse sits beside its allowed twin.
"""

import pytest
from support_backup_restore_export import demo_store
from support_record_and_patch import CLOCK_MON, ORIGIN, good, record

from conftest import mod
from intendora.ops import OpError


@pytest.fixture
def store(tmp_path):
    s = demo_store(tmp_path)
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def graph(store, **kw):
    return mod("ops.graph").read_graph(store, **kw)


def all_pages(store, monkeypatch, size):
    module = mod("ops.graph")
    monkeypatch.setattr(module, "PAGE_SIZE", size)
    first = module.read_graph(store, page=1)
    pages = [first]
    while len(pages) * size < first["total"]:
        pages.append(module.read_graph(store, page=len(pages) + 1))
    return pages


def test_a_bad_page_is_refused_beside_the_first_page(store):
    for bad in (0, -1, "1", True, 1.5):
        with pytest.raises(OpError) as raised:
            graph(store, page=bad)
        assert raised.value.rule == "a_page_is_a_whole_number_from_1", bad
    assert graph(store, page=1)["page"] == 1  # the twin


def test_the_pages_together_hold_every_node_once_and_a_parent_comes_before_its_children(store, monkeypatch):
    pages = all_pages(store, monkeypatch, 5)
    assert len(pages) == 4 and [p["page"] for p in pages] == [1, 2, 3, 4]  # 19 nodes, 5 a page
    assert all(p["total"] == 19 and p["page_size"] == 5 for p in pages)
    ids = [n["id"] for p in pages for n in p["nodes"]]
    assert len(ids) == 19 and len(set(ids)) == 19
    assert len(pages[-1]["nodes"]) == 4
    for n in (n for p in pages for n in p["nodes"]):
        if n["parent_id"] is not None:
            assert ids.index(n["parent_id"]) < ids.index(n["id"]), n["id"]
    assert graph(store, page=99)["nodes"] == []  # past the end: nothing, not a refusal (the twin of the bad page)


def test_each_node_names_its_parent_its_position_and_its_live_links_with_their_reasons(store):
    nodes = {n["id"]: n for n in graph(store)["nodes"]}
    assert len(nodes) == 19  # one page holds the demo grid at the real page size
    assert nodes["g-kitchen"]["parent_id"] is None
    clean = nodes["s-clean-out"]
    assert (clean["type"], clean["title"], clean["parent_id"], clean["position"]) == (
        "Step",
        "Clear out the shelf of expired jars",
        "g-pantry",
        1,
    )
    own = [(k["type"], k["to"], k["reason"]) for k in clean["links"]]
    assert own == [("SUPPORTS", "g-pantry", "The shelf has to be empty before it is sorted.")]
    assert clean["links"][0]["reason_source"]  # who the reason is from is carried
    assert [(k["type"], k["to"]) for k in nodes["m-dinner-party"]["links"] if k["type"] != "SUPPORTS"] == [
        ("REQUIRES", "m-cook-three")
    ]
    children = [n["id"] for n in graph(store)["nodes"] if n["parent_id"] == "g-kitchen"]
    assert children[:6] == [
        "g-meals",
        "g-pantry",
        "g-health",
        "g-guests",
        "m-dinner-party",
        "q-knife",
    ]  # position order, the positionless after


def test_the_web_doors_answer_what_the_operations_do(page, store):
    graph_door = page.get("/api/graph?page=1")
    assert graph_door.status_code == 200, graph_door.text
    assert graph_door.json()["ok"] is True and graph_door.json()["nodes"] == graph(store)["nodes"]
    good(record(page, "done", "s-clean-out"))  # one event to read
    ops_history = mod("ops.history").read_history(store, node_id="s-clean-out")
    door = page.get("/api/history?node_id=s-clean-out&page=1")
    assert door.status_code == 200, door.text
    assert door.json()["events"] == ops_history["events"] and door.json()["total"] == ops_history["total"] >= 1
    assert page.get("/api/history?node_id=no-such-node").status_code in (404, 422)  # refused beside the allowed read
    audits = page.get("/api/audits")
    assert audits.status_code == 200, audits.text
    names = [a["name"] for a in audits.json()["audits"]]
    assert names == [a["name"] for a in mod("ops.audits").read_audits(store)["audits"]] and names
