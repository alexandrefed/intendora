"""Helpers for the connector's read tools of steps 5a2, 5a3 and 5a4. Written by the tester; the builder never edits tests/.

`make_world(tmp_path, ...)` gives a store loaded from a grid, one private-token connection (`Walker`) and the real app serving `/mcp`, whose service clock is a `MovableClock` the test moves.
It holds no assertion of its own.
"""

import json
from datetime import datetime, timedelta

from support_connector_serve import call_json, connect, live_app, refusal_in, run_client
from support_record_and_patch import LOADED_AT, NOW_MON

from conftest import day_grid, mod


class MovableClock:
    """The service clock: a callable returning an aware datetime that the test can move."""

    def __init__(self, start=NOW_MON):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now = self.now + timedelta(seconds=seconds)


class World:
    def __init__(self, store, live, token, connection_id, clock):
        self.store, self.live, self.token, self.connection_id, self.clock = store, live, token, connection_id, clock

    def call(self, name, arguments=None):
        return call_json(self.live, self.token, name, arguments or {})

    def refusal(self, name, arguments=None):
        """The error body a refused call carries (the one shape of 8.1); fails when the call was not refused."""

        async def go(client):
            try:
                await client.call_tool(name, arguments or {})
            except Exception as exc:  # noqa: BLE001
                return exc
            return None

        exc = run_client(self.live, self.token, go)
        assert exc is not None, f"{name} was not refused"
        assert self.token not in str(exc), "the token is in a refusal"
        return refusal_in(exc)

    def tools(self, token=None):
        return {t.name: t for t in run_client(self.live, token or self.token, lambda c: c.list_tools())}


def store_from(grid, path, reads_why=None):
    """A store holding `grid` (default the day grid), with the constraints of every slice."""
    store = mod("store").open_store(str(path))
    mod("loader").load_grid(store, grid if grid is not None else day_grid(), now=LOADED_AT)
    mod("schema").ensure(store)
    if reads_why is not None:
        store.query("MATCH (s:Settings {key: 'settings'}) SET s.ai_reads_why = $v RETURN s.key AS k", {"v": reads_why})
    return store


def make_world(tmp_path, grid=None, read_only=False, reads_why=None, name="store"):
    store = store_from(grid, tmp_path / name, reads_why)
    token, connection_id = connect(store, read_only=read_only)
    clock = MovableClock()
    live = live_app(store, clock=clock)
    return World(store, live, token, connection_id, clock)


def close_world(w):
    w.live.stop()
    w.store.close()


def normalised(value):
    """A result as JSON gives it back: dates as text, tuples as lists."""
    return json.loads(json.dumps(value, default=lambda v: v.isoformat() if hasattr(v, "isoformat") else str(v)))


def as_instant(value):
    """A stored or returned time as an aware datetime."""
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


# ---------------------------------------------------------------- slice 5a3: a grid with a Step under a Milestone under a related Goal, and two ways up
PURPOSE_TEXT = (
    "MARKER-PURPOSE-the-boat-is-why"  # planted on the centre goal; it must reach an AI only while the person lets it
)


def chain_grid():
    """The day grid plus: the Milestone `m-chain` under `g-a` (position 8), and the Step `s-chain` under `m-chain` AND under `g-b` (position 2): two paths to the centre.

    Reasons and their sources are written out so a test can compare them: person, suggested:system and not_yet_known ("Not yet known").
    """
    grid = day_grid()
    base = {"owner": "person", "important": False, "urgent": False}
    centre = next(n for n in grid["nodes"] if n["id"] == "g-centre")
    centre["purposes"] = {"for_me_counted": PURPOSE_TEXT}
    grid["nodes"] += [
        {
            "id": "m-chain",
            "type": "Milestone",
            "title": "Survey done",
            "test_of_done": "The surveyor has signed.",
            "target_date": "2027-03-01",
            **base,
        },
        {"id": "s-chain", "type": "Step", "title": "Book the surveyor", **base},
    ]

    def sup(frm, to, position, reason, source):
        return {
            "type": "SUPPORTS",
            "from": frm,
            "to": to,
            "reason": reason,
            "reason_source": source,
            "position": position,
            "rank": position,
        }

    grid["links"] += [
        sup("m-chain", "g-a", 8, "A signed survey lets the work start.", "person"),
        sup("s-chain", "m-chain", 1, "Nobody signs without a booking.", "suggested:system"),
        sup("s-chain", "g-b", 2, "Not yet known", "not_yet_known"),
    ]
    return grid


CHAIN_PATHS = {
    (
        ("s-chain", "m-chain", "Nobody signs without a booking.", "suggested:system"),
        ("m-chain", "g-a", "A signed survey lets the work start.", "person"),
        ("g-a", "g-centre", "g-a helps g-centre", "person"),
    ),
    (("s-chain", "g-b", "Not yet known", "not_yet_known"), ("g-b", "g-centre", "g-b helps g-centre", "person")),
}


def hops(paths):
    """The paths of a `goal_chain` answer as comparable tuples: `((from, to, reason, reason_source), ...)` for each path, as a set."""
    return {tuple((h["from"], h["to"], h["reason"], h["reason_source"]) for h in path) for path in paths}


# ---------------------------------------------------------------- slice 5a4: a grid for the traceability lists
def trace_grid():
    """`chain_grid` plus the Step `s-block` under `g-b` (position 4), which BLOCKS the Milestone `m-chain`.

    Links the lists must name: `s-chain -> g-b` (reason `Not yet known`, source not_yet_known), `s-chain -> m-chain` (source suggested:system). The test makes two more states with raw Cypher: a link with no
    reason (`h-b-only -> g-b`) and a Habit with no way up (`h-count2`).
    """
    grid = chain_grid()
    base = {"owner": "person", "important": False, "urgent": False}
    grid["nodes"].append({"id": "s-block", "type": "Step", "title": "Wait for the council", **base})
    grid["links"] += [
        {
            "type": "SUPPORTS",
            "from": "s-block",
            "to": "g-b",
            "reason": "The council decides first.",
            "reason_source": "person",
            "position": 4,
            "rank": 4,
        },
        {
            "type": "BLOCKS",
            "from": "s-block",
            "to": "m-chain",
            "reason": "No survey before the council answers.",
            "reason_source": "person",
        },
    ]
    return grid
