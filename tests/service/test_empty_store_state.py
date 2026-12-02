"""Slice 3f: an empty store shows an empty state, never an error (the service half). Written by the tester; the builder never edits tests/.

The fault (25 Nov): on a store nobody has loaded, `GET /api/day` says `empty_reason: "setup_not_started"` but `GET /api/grid` answered
the error "There is no node 'None'", and the page printed it. What the builder implements, derived from how `/api/day` already says it:

    GET /api/grid on an empty store -> 200, {"ok": true, "empty_reason": "setup_not_started", "centre": null, ...}
        no node is named anywhere in it; blocks, if present, hold no node; the breadcrumb is empty.
    GET /api/grid on a loaded store  -> a `centre` with its title and NO `empty_reason` key (as /api/day does: the key is absent).
    GET /api/grid/<unknown id>       -> still refused: 404, rule `no_such_node`, field `node_id`, on a loaded store AND on an empty one.

Each must-allow sits beside a must-refuse. Tests marked GUARD pass today.
"""

import json

import pytest

from conftest import mod


@pytest.fixture
def empty(tmp_path):
    s = mod("store").open_store(str(tmp_path / "empty"))
    mod("schema").ensure(s)
    yield s
    s.close()


@pytest.fixture
def loaded(tmp_path, demo):
    s = mod("store").open_store(str(tmp_path / "loaded"))
    mod("loader").load_grid(s, demo)
    yield s
    s.close()


def node_ids_in(value):
    """Every `id` or `node_id` string anywhere in a JSON body: an empty store must name no node."""
    found = []
    if isinstance(value, dict):
        for k, v in value.items():
            if k in ("id", "node_id") and v is not None:
                found.append(v)
            found += node_ids_in(v)
    elif isinstance(value, list):
        for v in value:
            found += node_ids_in(v)
    return found


# ---------------------------------------------------------------- the empty store
def test_grid_on_an_empty_store_answers_200_with_the_setup_has_not_started(client, empty):
    r = client(empty).get("/api/grid")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and body["empty_reason"] == "setup_not_started", body


def test_grid_on_an_empty_store_has_no_centre_and_names_no_node(client, empty):
    body = client(empty).get("/api/grid").json()
    assert "centre" in body and body["centre"] is None, "centre must be present and null on an empty store"
    assert node_ids_in(body) == [], node_ids_in(body)


def test_grid_on_an_empty_store_carries_no_error_and_no_word_none(client, empty):
    r = client(empty).get("/api/grid")
    body = r.json()
    assert "error" not in body
    assert "None" not in r.text and "no node" not in r.text.lower()


def test_an_unknown_id_is_still_refused_on_an_empty_store(client, empty):  # must-refuse beside the empty-allow above
    r = client(empty).get("/api/grid/g-nothing")
    assert r.status_code == 404, r.text
    err = r.json()["error"]
    assert err["rule"] == "no_such_node" and err["field"] == "node_id"


def test_agent_work_on_an_empty_store_is_an_empty_list(client, empty):  # GUARD
    r = client(empty).get("/api/agent_work")
    assert r.status_code == 200 and r.json()["ok"] is True and r.json()["items"] == []


def test_day_on_an_empty_store_still_says_setup_not_started(client, empty):  # GUARD
    r = client(empty).get("/api/day")
    body = r.json()
    assert r.status_code == 200 and body["ok"] is True and body["empty_reason"] == "setup_not_started"
    assert len(body["cells"]) == 81 and body["nodes"] == []


def test_the_empty_reads_leave_the_store_as_it_was(client, empty):  # derived: a read writes nothing
    before = empty.query("MATCH (n) RETURN count(n) AS n")
    c = client(empty)
    for _ in range(3):
        c.get("/api/grid")
        c.get("/api/day")
    assert empty.query("MATCH (n) RETURN count(n) AS n") == before


# ---------------------------------------------------------------- the loaded store (twins)
def test_grid_on_a_loaded_store_has_a_centre_with_its_title_and_no_empty_reason(client, loaded, demo):
    r = client(loaded).get("/api/grid")
    assert r.status_code == 200, r.text
    body = r.json()
    centre = next(n for n in demo["nodes"] if n.get("centre"))
    assert body["centre"]["id"] == centre["id"] and body["centre"]["title"] == centre["title"]
    assert "empty_reason" not in body, "a store with a grid carries no empty_reason, as /api/day does"
    assert len(body["blocks"]) == 9  # the shape the page draws is unchanged


def test_day_and_grid_say_empty_the_same_way(client, empty, loaded):  # the two reads agree, both ways
    for store, empty_expected in ((empty, True), (loaded, False)):
        c = client(store)
        d, g = c.get("/api/day").json(), c.get("/api/grid").json()
        assert (d.get("empty_reason") == "setup_not_started") is empty_expected
        assert (g.get("empty_reason") == "setup_not_started") is empty_expected


def test_an_unknown_id_is_still_refused_on_a_loaded_store(client, loaded):
    r = client(loaded).get("/api/grid/g-nothing")
    assert r.status_code == 404, r.text
    err = r.json()["error"]
    assert err["rule"] == "no_such_node" and err["field"] == "node_id"


def test_a_known_id_still_gets_its_own_grid(client, loaded, demo):  # GUARD
    centre = next(n for n in demo["nodes"] if n.get("centre"))
    r = client(loaded).get("/api/grid/" + centre["id"])
    assert r.status_code == 200 and r.json()["centre"]["id"] == centre["id"]
    assert json.dumps(r.json()["blocks"])  # drawn from real blocks
