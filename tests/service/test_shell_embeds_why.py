"""GR43, direction C: the shell carries the way up to the main goal for each of today's counted squares, so the page's tray and why-column
ask the service for nothing. It sits in `data-why` on the shell's `main` element (a data attribute: the page has one JSON script and no
inline code). Each entry is the first path of the Why chain, compact: `{centre: {id, title}, path: [{to, title, reason, reason_source}]}`.
"""

import html as htmllib
import json
import re

import pytest
from starlette.testclient import TestClient
from support_record_and_patch import CLOCK_MON, LOADED_AT

from conftest import mod

ATTR = re.compile(r'<main\b[^>]*\bdata-why="([^"]*)"', re.I)
COUNTED = ("habit", "step", "quest", "milestone")


@pytest.fixture
def client(tmp_path, demo):
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, demo, now=LOADED_AT)
    app = mod("web.app").create_app(store, clock=CLOCK_MON)
    with TestClient(app, base_url="http://localhost") as c:
        yield c
    store.close()


def why_of(client, path="/app"):
    found = ATTR.findall(client.get(path).text)
    assert len(found) == 1, found
    return json.loads(htmllib.unescape(found[0]))


def test_each_counted_square_on_the_grid_has_its_chain_and_it_equals_the_services_own(client):
    why = why_of(client)
    day = client.get("/api/day").json()
    placed = {c["node_id"] for c in day["cells"] if c["node_id"]}
    counted = [
        n["node_id"]
        for n in day["nodes"]
        if n["node_id"] in placed
        and n["type"] in COUNTED
        and n["target"] > 0
        and n["state"] not in ("parked", "resting")
    ]
    assert counted, "the demo grid has counted squares"
    assert set(why) <= set(counted), "nothing but today's counted squares is embedded"
    assert why, "at least one counted square has a way up"
    for node_id, entry in why.items():
        chain = client.get(f"/api/chain?node={node_id}").json()
        assert entry["centre"] == {"id": chain["centre"]["id"], "title": chain["centre"]["title"]}
        assert entry["path"] == [
            {k: h.get(k) for k in ("to", "title", "reason", "reason_source")} for h in chain["paths"][0]
        ]
        assert entry["path"][-1]["to"] == entry["centre"]["id"], "the path ends at the main goal"


def test_a_goals_own_9x9_embeds_no_chain(client):  # must-refuse: only the overview's tray reads it
    day = client.get("/api/day").json()
    goal = next(n["node_id"] for n in day["nodes"] if n["type"] == "goal" and n["state"] == "goal")
    assert why_of(client, f"/app?centre={goal}") == {}


def test_the_attribute_cannot_break_out_of_the_page(client):
    text = client.get("/app").text
    assert ATTR.search(text) and "</script" not in ATTR.search(text).group(1).lower()
