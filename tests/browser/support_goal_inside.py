"""Shared pieces of the browser tests of a Goal placed inside another Goal (`test_goal_inside_page.py`). Written by the tester; the
builder never edits tests/. Not a test file. It builds on `support_grid_pages` and `support_panel_and_notice_pages` (the same grid, server, finger).

The grid is the 7b/7c/7d grid (`edit_grid(demo_grid())`) plus one Goal, `g-inside` (`Knife skills`), supporting `g-meals` at position 4
(positions 1 to 3 of `g-meals` are taken in the demo). With `grandchild=True` it also has a Milestone `m-inside` at its position 1 and a
Step `s-inside` under that Milestone, so the server itself offers `Open this pillar's grid` for it.

Cells are the projection's `"<row>-<col>"` of the 9x9. On the nested 9x9 centred on `g-inside`, its 3x3 is block 5 and its first
position is the cell `4-4` (the eight positions run clockwise from the block's top left).
"""

import copy
import json
import socket
import threading
import urllib.request
from contextlib import contextmanager

import pytest
from support_grid_pages import LOADED_AT, at_view, demo_grid, edit_grid, tap, wait_until
from support_writes import persons_writes

from conftest import mod

INSIDE = "g-inside"
INSIDE_TITLE = "Knife skills"
INSIDE_REASON = "Supper goes faster with good cuts"
STILL_SUPPORTS = "Something still supports this node. Move or archive that first."
NEED_REASON = "Say how this helps before you add it."
# the clockwise positions from a block's top left, as (row, column) offsets
CLOCKWISE = {1: (0, 0), 2: (0, 1), 3: (0, 2), 4: (1, 2), 5: (2, 2), 6: (2, 1), 7: (2, 0), 8: (1, 0)}


def inside_grid(grandchild=False):
    data = edit_grid(demo_grid())
    data = copy.deepcopy(data)
    base = {"important": False, "urgent": False, "owner": "person"}
    data["nodes"].append(
        {
            "role": "later",
            "id": INSIDE,
            "type": "Goal",
            "title": INSIDE_TITLE,
            "test_of_done": "I dice an onion in a minute",
            **base,
        }
    )
    for link in data[
        "links"
    ]:  # GR24: the demo's Habit h-market holds position 4 of g-meals; this fixture's own goal needs it, so the Habit moves to the last square
        if link.get("from") == "h-market" and link.get("to") == "g-meals":
            link["position"], link["rank"] = 8, 8
    data["links"].append(
        {"type": "SUPPORTS", "from": INSIDE, "to": "g-meals", "reason": INSIDE_REASON, "position": 4, "rank": 4}
    )
    if grandchild:
        data["nodes"].append(
            {
                "id": "m-inside", "type": "Milestone", "title": "Dice an onion cleanly",
                "test_of_done": "An onion diced in under two minutes", "target_date": "2027-01-15", **base,
            }
        )  # fmt: skip
        data["nodes"].append({"id": "s-inside", "type": "Step", "title": "Sharpen the chef's knife", **base})
        data["links"].append(
            {
                "type": "SUPPORTS", "from": "m-inside", "to": INSIDE,
                "reason": "A clean dice is the first sign of the skill", "position": 1, "rank": 1,
            }
        )  # fmt: skip
        data["links"].append(
            {
                "type": "SUPPORTS", "from": "s-inside", "to": "m-inside",
                "reason": "A dull knife makes every cut slow", "position": 1, "rank": 1,
            }
        )  # fmt: skip
    return data


@contextmanager
def serve_inside(tmp_path, grandchild=False):
    """The demo grid with `g-inside` placed inside `g-meals`; yields the URL (see the module docstring)."""
    uvicorn = pytest.importorskip("uvicorn")
    from support_grid_pages import CLOCK

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, inside_grid(grandchild), now=LOADED_AT)
    rows = store.query(
        "MATCH (:Node {id:'h-plan-week'})-[r:SUPPORTS]->(:Node {id:'g-kitchen'}) SET r.waiting = true RETURN count(r) AS n"
    )
    assert rows[0]["n"] == 1
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: CLOCK)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    assert wait_until(lambda: server.started, 15), "the service did not start"
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


def read_node(url, node_id):
    return json.load(urllib.request.urlopen(f"{url}/api/node/{node_id}"))


def to_overview(page, phone=True):
    """Back to the main 9x9 from a panel, a block or a nested grid, as a person does."""
    if page.locator('[role="dialog"]:visible').count():
        page.keyboard.press("Escape")
        assert wait_until(lambda: page.locator('[role="dialog"]:visible').count() == 0)
    if page.locator('[data-view="overview"][data-centre]:visible').count():
        tap(page, page.get_by_role("button", name="Back"), phone)
    elif page.locator('[data-view="block"]:visible').count():
        tap(page, page.locator("[data-action=overview]").first, phone)
    at_view(page, "overview")
    assert page.locator('[data-view="overview"][data-centre]').count() == 0


def travel_to_block(page, node_id, phone=True, centre=None):
    """Press a Goal that has a 3x3 on the grid shown (on the overview): the press travels to its block."""
    scope = '[data-view="overview"]' + (f'[data-centre="{centre}"]' if centre else "")
    tap(page, page.locator(f'{scope} [data-node="{node_id}"]').first, phone)
    at_view(page, "block")


def travel_to_block_at(page, cell, centre, phone=True):
    """Press the square at `cell` of the nested overview centred on `centre` (a block's own Goal): its 3x3 opens."""
    tap(page, page.locator(f'[data-view="overview"][data-centre="{centre}"] [data-cell="{cell}"]'), phone)
    at_view(page, "block")


class Sent:
    """What the page sends: the person's writes (never `note_shown`) and its reads of the day, from the moment it is made."""

    def __init__(self, page):
        self.requests = []
        page.on("request", lambda request: self.requests.append(request))

    def writes(self, operation=None):
        out = persons_writes(self.requests)
        if operation:
            out = [r for r in out if r.url.split("?")[0].endswith(f"/api/ops/{operation}")]
        return out

    def day_reads(self):
        return [r.url for r in self.requests if r.method == "GET" and "/api/day" in r.url]


def one_key(page, action):
    """How many keys of the open panel carry `data-action=<action>`."""
    return page.locator(f'[role="dialog"] button[data-action="{action}"]').count()


def cell_of(block_origin, position):
    r0, c0 = block_origin
    dr, dc = CLOCKWISE[position]
    return f"{r0 + dr}-{c0 + dc}"


def block5_cell(position):
    """The cell of `position` in the centre 3x3 (block 5) of a 9x9."""
    return cell_of((4, 4), position)
