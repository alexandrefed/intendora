"""Step 9d: the grid and the helpers shared by test_confirm_sheet.py (browser) and test_node_read_confirm_sheet.py (service).
Written by the tester; the builder never edits tests/. Every id and word below is invented demo data.

`grid_9d()` is the demo grid (tests/fixtures/demo-grid.json) plus the nodes the confirmation sheet needs. The day is Monday
2026-12-07, 10:00 Europe/Lisbon (the demo's zone). What the demo already holds and the tests use:
  g-kitchen      the centre Goal, with a test of done, a floor and a stretch
  g-meals        a related Goal; m-cook-three (a Milestone with a floor and a stretch) is its position 1
  g-health       an ongoing Goal (never confirmed)
  m-dinner-party a Milestone whose successor m-dinner-party-2 carries a placement reason written by the person
Added here:
  Under m-cook-three (the Milestone the sheet is read for; not ready, it has open work):
    m-first       Milestone with no position, confirmed in `seed` on the day: evidence with a date
    h-lists       Habit under g-meals (position 8; GR24: a Habit hangs under a Goal), the person recorded it today
    m-shop-list   (demo) open Milestone; also supports g-pantry at position 3, so it is what stays
    s-open-step   Step, still open
    s-done-step   Step, done by the person today
    s-agent-wait  Step, an agent's done with a link, NOT acknowledged: agent work awaiting acknowledgement
    s-agent-ok    Step, an agent's done with a link, acknowledged: evidence
  Under g-pantry (positions 1 to 6):
    1 s-clean-out (demo)   2 m-carry, successor m-carry-next with NO placement reason (its reason would be carried)
    3 m-shop-list (the shared one)   4 m-solo, no successor   5 m-arch with the open Milestones m-arch-c1, m-arch-c2
    6 m-ready, its one Step s-ready done today (the ready diamond)
  Under g-health nothing is added. Under g-guests nothing is added.
  Under g-meals position 7 (4 holds the Habit h-market, GR24): g-sauce, a Goal that is not related to the centre (no `live`), with the successor g-sauce-next.
  Under g-meals position 5: m-keep with the open Milestone m-keep-c1 (the `keep` arm).
"""

import contextlib
import copy
import itertools
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

from conftest import mod

TZ = ZoneInfo("Europe/Lisbon")
CLOCK = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
DEMO = os.path.join(os.path.dirname(__file__), "fixtures", "demo-grid.json")
TODAY = "2026-12-07"

CARRY_REASON = "Sorting starts with a plan for the shelves."
PERSON_REASON = "A second dinner shows the first one was not luck."
AGENT_LINK = "https://example.test/notes/kitchen-week"
AGENT_LINK_OK = "https://example.test/notes/shelf-photos"

_keys = itertools.count(1)


def new_key():
    return f"nine-d-{next(_keys):05d}"


def grid_9d():
    with open(DEMO) as f:
        data = copy.deepcopy(json.load(f))
    base = {"important": False, "urgent": False, "owner": "person"}

    def milestone(node_id, title, **kw):
        return {
            "id": node_id,
            "type": "Milestone",
            "title": title,
            "test_of_done": f"{title} is true.",
            "target_date": "2027-02-01",
            **base,
            **kw,
        }

    def step(node_id, title):
        return {"id": node_id, "type": "Step", "title": title, **base}

    def sup(frm, to, position, reason=None, rank=1):
        return {
            "type": "SUPPORTS",
            "from": frm,
            "to": to,
            "reason": reason or f"{frm} helps {to}.",
            "position": position,
            "rank": rank,
        }

    data["nodes"] += [
        milestone("m-first", "First supper cooked"),
        {
            "id": "h-lists",
            "type": "Habit",
            "title": "Write the list",
            "minimum": "One line.",
            "daily_target": 1,
            "mode": "count",
            "time_slots": [],
            "schedule": {"kind": "daily"},
            **base,
        },
        step("s-open-step", "Buy a pan"),
        step("s-done-step", "Choose three recipes"),
        step("s-agent-wait", "Find a recipe book"),
        step("s-agent-ok", "Photograph the shelves"),
        milestone("m-carry", "Shelf plan agreed"),
        milestone("m-carry-next", "Shelves labelled", predecessor_id="m-carry"),
        milestone("m-solo", "Spice jars sorted"),
        milestone("m-arch", "Cupboards cleared"),
        milestone("m-arch-c1", "Top cupboard cleared"),
        milestone("m-arch-c2", "Bottom cupboard cleared"),
        milestone("m-ready", "Tins counted"),
        step("s-ready", "Count the tins"),
        {
            "id": "g-sauce",
            "type": "Goal",
            "title": "Mother sauces",
            "test_of_done": "I can make the five mother sauces without a recipe.",
            "floor": "Two sauces.",
            "stretch": "All five, for guests.",
            "role": "later",
            **base,
        },
        {
            "id": "g-sauce-next",
            "type": "Goal",
            "title": "Stocks and broths",
            "test_of_done": "I make my own stock every month.",
            "predecessor_id": "g-sauce",
            "placement_reason": "Sauces lead to stocks.",
            "placement_reason_source": "person",
            **base,
        },
        milestone("m-keep", "Pantry labels done"),
        milestone("m-keep-c1", "Label the flours"),
    ]
    data["links"] += [
        sup("m-first", "m-cook-three", None, rank=2),
        sup("h-lists", "g-meals", 8),
        sup("s-open-step", "m-cook-three", 3),
        sup("s-done-step", "m-cook-three", 4),
        sup("s-agent-wait", "m-cook-three", 5),
        sup("s-agent-ok", "m-cook-three", 6),
        sup("m-carry", "g-pantry", 2, CARRY_REASON),
        sup("m-shop-list", "g-pantry", 3, "A trusted list keeps the pantry in order."),
        sup("m-solo", "g-pantry", 4),
        sup("m-arch", "g-pantry", 5),
        sup("m-ready", "g-pantry", 6),
        sup("m-arch-c1", "m-arch", 1),
        sup("m-arch-c2", "m-arch", 2),
        sup("s-ready", "m-ready", 1),
        sup("g-sauce", "g-meals", 7),
        sup("m-keep", "g-meals", 5),
        sup("m-keep-c1", "m-keep", 1),
    ]
    return data


# ---------------------------------------------------------------- the service, over HTTP (the page's own door)
def post_op(url, operation, body, *, agent=None):
    """POST one operation. As the person in the page (an Origin) unless `agent` names an agent on the command line."""
    headers = {"Content-Type": "application/json"}
    headers.update({"Intendora-Agent": agent} if agent else {"Origin": url})
    request = urllib.request.Request(
        url + f"/api/ops/{operation}",
        data=json.dumps({**body, "idempotency_key": new_key()}).encode(),
        headers=headers,
    )
    try:
        return json.load(urllib.request.urlopen(request))
    except urllib.error.HTTPError as err:
        return json.load(err)


def get_json(url, path):
    with urllib.request.urlopen(url + path) as r:
        return json.load(r)


def seed(url):
    """The events that make the sheet worth reading. Every one is made through the service's own operations."""
    for node_id in ("h-lists", "s-done-step", "s-ready"):
        answer = post_op(url, "record_event", {"kind": "done", "node_id": node_id})
        assert answer["ok"] is True, answer
    answer = post_op(
        url, "record_event", {"kind": "done", "node_id": "s-agent-wait", "evidence": AGENT_LINK}, agent="helper"
    )
    assert answer["ok"] is True, answer
    answer = post_op(
        url, "record_event", {"kind": "done", "node_id": "s-agent-ok", "evidence": AGENT_LINK_OK}, agent="helper"
    )
    assert answer["ok"] is True, answer
    event_id = next(e["id"] for e in answer["events"] if e["kind"] == "done")
    answer = post_op(url, "acknowledge", {"event_id": event_id, "outcome": "accept"})
    assert answer["ok"] is True, answer
    answer = post_op(url, "confirm_achieved", {"node_id": "m-first", "outcome": "yes"})
    assert answer["ok"] is True, answer


def live_link(url, child, parent):
    """The live SUPPORTS link from `child` to `parent`, read through the service, or None."""
    links = get_json(url, f"/api/node/{child}")["links"]
    live = [
        k
        for k in links
        if k["type"] == "SUPPORTS" and k["from"] == child and k["to"] == parent and not k.get("ended_at")
    ]
    return live[0] if live else None


def snapshot(url, ids):
    """Everything the tests compare for 'nothing changed': the day, and the read of each named node."""
    return {"day": get_json(url, "/api/day"), "nodes": {i: get_json(url, f"/api/node/{i}") for i in ids}}


def unchanged(before, after, message="something changed"):
    """`after` equals `before` in everything, with one allowance: opening a sheet on a kind of square for the first time records that the person has met that kind.

    Each such note adds one kind to the header's `met` list and moves the day's sequence counter by exactly one. Any other write, or a counter that moves more than the new kinds, fails.
    """
    met_before, met_after = before["day"]["header"].get("met") or [], after["day"]["header"].get("met") or []
    added = [kind for kind in met_after if kind not in met_before]
    assert set(met_before) <= set(met_after), f"{message}: a kind was dropped from what the person has met"
    assert after["day"]["seq"] - before["day"]["seq"] == len(added), (
        f"{message}: the counter moved by {after['day']['seq'] - before['day']['seq']} for {len(added)} new kind(s) met"
    )

    def rest(snap):
        day = {k: v for k, v in snap["day"].items() if k != "seq"}
        day["header"] = {k: v for k, v in day["header"].items() if k != "met"}
        return {**snap, "day": day}

    assert rest(after) == rest(before), message


@contextlib.contextmanager
def serve_9d(tmp_path):
    """The grid, loaded into a fresh store, served on a free port with the day's clock fixed; `seed` has run. Yields the url."""
    import pytest

    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, grid_9d(), now=LOADED_AT)
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "the service did not start"
    try:
        seed(url)
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()
