"""The fixture the card tests share: the followups grid with a Milestone that has six Steps (so "and N more" shows), a Milestone with no Step, a Quest of two a day,
and sizes and days on two Steps. Not a test file."""

import json
import socket
import threading
import urllib.request
from contextlib import contextmanager

import pytest
from support_followups import followups_grid
from support_grid_pages import CLOCK, LOADED_AT, wait_until
from support_panel_and_notice_pages import with_milestone_steps

from conftest import mod

MORE_STEPS = [
    (f"s-more-{i}", f"A step number {i} toward the list") for i in range(1, 7)
]  # six Steps under `m-cook-three`
BARE = "m-bare-test"  # a Milestone with no Step


def sheets_grid():
    data = with_milestone_steps(followups_grid())
    base = {"important": False, "urgent": False, "owner": "person"}
    for pos, (node_id, title) in enumerate(MORE_STEPS, 1):
        data["nodes"].append({"id": node_id, "type": "Step", "title": title, **base})
        data["links"].append(
            {"type": "SUPPORTS", "from": node_id, "to": "m-cook-three", "reason": f"It builds the list ({pos}).", "position": pos + 1, "rank": 30 + pos}
        )  # fmt: skip
    data["nodes"].append(
        {
            "id": BARE,
            "type": "Milestone",
            "title": "A finish line with no step yet",
            "test_of_done": "Someone could check it",
            "target_date": "2027-02-01",
            **base,
        }
    )
    data["links"].append(
        {
            "type": "SUPPORTS",
            "from": BARE,
            "to": "g-health",
            "reason": "It is a finish line for health.",
            "position": 1,
            "rank": 40,
        }
    )
    for n in data["nodes"]:
        if n["id"] == "s-clean-out":
            n["minutes"] = 15
            n["due_date"] = "2026-12-07"
        if n["id"] == "s-x7":
            n["minutes"] = 5
    quest(data, base)
    return data


@contextmanager
def serve_sheets(tmp_path, *, done=()):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, sheets_grid(), now=LOADED_AT)
    rows = store.query(
        "MATCH (:Node {id:'h-plan-week'})-[r:SUPPORTS]->(:Node {id:'g-kitchen'}) SET r.waiting = true RETURN count(r) AS n"
    )
    assert rows[0]["n"] == 1
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    assert wait_until(lambda: server.started, 15), "the service did not start"
    for n, node_id in enumerate(done, 1):
        req = urllib.request.Request(
            f"{url}/api/ops/record_event", data=json.dumps({"kind": "done", "node_id": node_id, "idempotency_key": f"sheets-{n}"}).encode(),
            headers={"Content-Type": "application/json", "Origin": url},
        )  # fmt: skip
        assert json.load(urllib.request.urlopen(req)).get("ok") is True
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


QUEST = "q-sauce"
QUEST_STEPS = [
    ("s-sauce-1", "Make a white sauce"),
    ("s-sauce-2", "Make a tomato sauce"),
    ("s-sauce-3", "Make a pan sauce"),
]


def quest(data, base):
    """A Quest that wants two Steps a day (so its count reads `1 of 2 today`), with three Steps in order."""
    data["nodes"].append(
        {
            "id": QUEST,
            "type": "Quest",
            "title": "Learn three sauces",
            "result": "Three sauces I can make without a recipe",
            "daily_target": 2,
            **base,
        }
    )
    data["links"].append(
        {
            "type": "SUPPORTS",
            "from": QUEST,
            "to": "g-health",
            "reason": "Good sauces make eating well easy.",
            "position": 2,
            "rank": 50,
        }
    )
    for pos, (node_id, title) in enumerate(QUEST_STEPS, 1):
        data["nodes"].append({"id": node_id, "type": "Step", "title": title, **base})
        data["links"].append({"type": "STEP_OF", "step": node_id, "quest": QUEST, "pos": pos})
