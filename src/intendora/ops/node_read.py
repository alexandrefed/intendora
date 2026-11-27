"""One node and what touches it: its links, what has left its grid and what waits for a position (slice 2g).

This is the minimal `read_node` (choice 14); the full one comes with step 5a. It runs through `run.read`, so the day roll
has run first.
"""

from datetime import date, datetime

from intendora import model as m
from intendora import queries as q
from intendora.ops import NotFound, run

NO_RANK = 10**9


def _plain(value):
    """JSON-ready: dates and times as ISO text."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def read_node(store, node_id, *, actor="person", via="web", now=None):
    """`{node, links, left_grid: [ids], waiting: [ids]}`. Raises NotFound `no_such_node` for an unknown id."""

    def work(query, ctx):
        rows = query(q.NODE_BY_ID, {"id": node_id})
        if not rows:
            raise NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id")
        typ = next(t for t in m.NODE_TYPES if t in rows[0]["labels"])
        links = [
            {"type": t, "from": r["from_id"], "to": r["to_id"], **r["props"]}
            for t in m.LINK_TYPES
            for r in query(q.NODE_LINKS[t], {"id": node_id})
        ]
        left = sorted(
            query(q.LEFT_GRID_UNDER, {"parent": node_id}), key=lambda r: (str(r["link"]["left_grid_on"]), r["id"])
        )
        waiting = sorted(
            query(q.WAITING_UNDER, {"parent": node_id}),
            key=lambda r: (r["link"].get("rank") if r["link"].get("rank") is not None else NO_RANK, r["id"]),
        )
        return _plain(
            {
                "node": {"id": node_id, "type": typ, **rows[0]["props"]},
                "links": links,
                "left_grid": [r["id"] for r in left],
                "waiting": [r["id"] for r in waiting],
            }
        )

    return run.read(store, actor=actor, via=via, work=work, now=now)
