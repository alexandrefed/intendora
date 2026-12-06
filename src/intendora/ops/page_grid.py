"""The page's read: nine blocks of nine cells in reading order around one node (moved unchanged from the old server).

`page_grid(store, node_id=None)` reads after the day roll. It returns the centre's own block in the middle and, around it, the
block of each cell that has children, row by row, so the page draws what it is given. An unknown id raises NotFound (`no_such_node`).
"""

from intendora import model as m
from intendora import queries as q
from intendora.ops import NotFound, roll


def _type(labels):
    return next(t for t in m.NODE_TYPES if t in labels)


def _ref(row):
    return {"id": row["id"], "title": row["title"], "type": _type(row["labels"])}


def _node(store, node_id):
    rows = store.query(q.PAGE_NODE, {"id": node_id}) if node_id is not None else store.query(q.PAGE_CENTRE)
    if not rows:
        if node_id is None:
            raise NotFound("no_such_node", "There is no centre node in the store.", "node_id")
        raise NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id")
    return _ref(rows[0])


def _parent_id(store, node_id):
    rows = store.query(q.PAGE_PARENT, {"id": node_id})
    return rows[0]["id"] if rows else None


def _children(store, node_id):
    """The cells a node shows: its live SUPPORTS children that hold a position."""
    return store.query(q.PAGE_CHILDREN, {"id": node_id})


def _block(store, centre_ref):
    """One block of nine cells in reading order around a centre, or the empty block when there is no centre."""
    cells = [None] * 9
    if centre_ref is None:
        return {"centre": None, "cells": cells}
    kids = _children(store, centre_ref["id"])
    for k in kids:
        pos = int(k["position"])
        if pos in m.READING_INDEX:
            has = bool(_children(store, k["id"]))
            cells[m.READING_INDEX[pos]] = {**_ref(k), "reason": k["reason"], "position": pos, "has_children": has}
    cells[m.CENTRE_CELL] = {**centre_ref, "reason": None, "position": None, "has_children": bool(kids)}
    return {"centre": centre_ref, "cells": cells}


def page_grid(store, node_id=None, now=None):
    """The 9x9 around one node: the centre's own block in the middle and, around it, the block of each cell that has children.

    The day roll runs first (the only write this read may make), so a Step finished yesterday has left its square.
    """
    roll.roll_day(store, now=now)
    if node_id is None and not store.query(
        q.PAGE_CENTRE
    ):  # nobody has loaded a grid: say so as the day read does, never an error
        return {
            "ok": True,
            "empty_reason": "setup_not_started",
            "centre": None,
            "parent_id": None,
            "breadcrumb": [],
            "blocks": [],
        }
    centre = _node(store, node_id)
    middle = _block(store, centre)
    blocks = []
    for r in range(9):
        if r == m.CENTRE_CELL:
            blocks.append(middle)
            continue
        cell = middle["cells"][r]
        blocks.append(
            _block(store, {k: cell[k] for k in ("id", "title", "type")})
            if cell and cell["has_children"]
            else _block(store, None)
        )
    parent = _parent_id(store, centre["id"])
    crumbs, cur, seen = [centre["id"]], parent, {centre["id"]}
    while cur is not None and cur not in seen:
        crumbs.append(cur)
        seen.add(cur)
        cur = _parent_id(store, cur)
    return {"centre": centre, "parent_id": parent, "breadcrumb": crumbs[::-1], "blocks": blocks}
