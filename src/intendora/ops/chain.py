"""The chain from a square up to the centre Goal: every path, with each hop's reason and whose words it is (architecture 8.2 `goal_chain`).

A read only. The centre Goal comes with its own fields on top of the answer, its purposes among them; the connector's one privacy
filter takes them out while the person keeps their why from an AI.
"""

from intendora import queries as q
from intendora.ops import NotFound
from intendora.ops.node_read import _plain

MAX_PATHS = 50  # the most paths the answer holds; a real chain has a handful
SAFETY_PATHS = 2000  # the walk stops collecting here, so a tangled grid cannot run away; the answer's order and MAX_PATHS come after


def _up(store, node_id, centre_id, trail, found):
    """Collect every path from `node_id` up to the centre, as `(hops, judged)`, until SAFETY_PATHS. A loop is never followed.
    The order of the answer and MAX_PATHS are applied afterwards, to all that was collected (see `_ordered`)."""
    if len(found) >= SAFETY_PATHS:
        return
    for row in store.query(q.CHAIN_UP_PLACED, {"id": node_id}):
        parent = row["parent"]
        if parent in {hop["from"] for hop, _ in trail} or parent == node_id:
            continue  # a loop is never followed
        hop = {
            "from": node_id,
            "to": parent,
            "title": row["title"],
            "type": "SUPPORTS",
            "reason": row["reason"],
            "reason_source": row["reason_source"],
        }
        placed = row["position"] is not None and not row["waiting"]
        step = (hop, (placed, row["position"], row["link_id"], row["through"]))
        if parent == centre_id:
            found.append([*trail, step])
        else:
            _up(store, parent, centre_id, [*trail, step], found)


def _ordered(found):
    """One fixed order: (0) a path whose first hop goes to a Milestone or a Quest first (the chain runs through the thing's own Milestone, Story 7.9),
    (1) a path whose every hop is placed first, (2) fewer hops, (3) the hop positions from the asked node upward, (4) the link ids.
    Then the answer is cut to MAX_PATHS."""

    def key(path):
        judged = [j for _, j in path]
        return (
            not judged[0][3],
            not all(placed for placed, _, _, _ in judged),
            len(path),
            [10**9 if position is None else position for _, position, _, _ in judged],
            [str(link_id) for _, _, link_id, _ in judged],
        )

    return [[hop for hop, _ in path] for path in sorted(found, key=key)[:MAX_PATHS]]


def goal_chain(store, node_id):
    """`{node_id, centre, paths}`: each path is a list of hops from the asked node to the centre Goal; the centre has none."""
    if not isinstance(node_id, str) or not store.query(q.NODE_BY_ID, {"id": node_id}):
        raise NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id")
    rows = store.query(q.CHAIN_CENTRE)
    centre = {"id": rows[0]["id"], **rows[0]["props"]} if rows else None
    paths = []
    if centre is not None and node_id != centre["id"]:
        _up(store, node_id, centre["id"], [], paths)
        paths = _ordered(paths)
    return _plain({"node_id": node_id, "centre": centre, "paths": paths})
