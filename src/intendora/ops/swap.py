"""One swap: the node that holds a position under a parent steps aside and waits, so another can take the position (Keep's 5.6 and `create_node`).

The holder's link keeps its id, reason and reason source; it loses its position and `waiting` becomes true. The event that records a swap
carries `swap: {held, link_id, position, new}`, so that `reverse_event` can put it back: `reverse` restores that link (same id, its position,
not waiting) and archives the new node, as one compensating event.
"""

import json

from intendora import queries as q
from intendora.ops import Refused
from intendora.ops import links as links_mod
from intendora.ops.events import NothingMatched, append_event

AGAIN = "Reverse the later change first."


def demote_holder(tx, parent_id, position):
    """Send the holder of `position` under `parent_id` to wait. Returns `{held, link_id, position}`, or None when nobody holds it."""
    found = tx.query(q.HOLDER_OF_POSITION_FULL_BLOCK, {"parent": parent_id, "position": position})
    if not found:
        return None
    child, link = found[0]["id"], found[0]["link"]
    stored = {k: v for k, v in link.items() if k != "position"}
    stored["waiting"] = True
    desired = {**links_mod.managed("SUPPORTS", stored), "parent_id": parent_id}
    links_mod.check_rules(tx, "SUPPORTS", child, parent_id, desired)  # the same rules every write of a link passes
    if tx.query(q.UPDATE_SUPPORTS_BY_ID, {"id": link["id"], "props": stored})[0]["n"] != 1:
        raise NothingMatched(f"the link {link['id']} was not found")
    return {"held": child, "link_id": link["id"], "position": position}


def with_new(demoted, new_id):
    """What the recording event holds about the swap: the demoted link and the node that took its place."""
    return {**demoted, "new": new_id}


def write_event(tx, ctx, op, demoted, new_id):
    """The one event of a swap made outside `create_node` (Keep's 5.6): on the held node, with the link it demoted."""
    return append_event(
        tx, ctx, op, node_id=demoted["held"], link_id=demoted["link_id"], kind="changed",
        before={"id": demoted["link_id"], "position": demoted["position"], "waiting": False},
        after={"id": demoted["link_id"], "position": None, "waiting": True, "swap": with_new(demoted, new_id)},
    )  # fmt: skip


def recorded(after_json):
    """The swap an event records, or None."""
    try:
        swap = json.loads(after_json or "{}").get("swap")
    except (ValueError, AttributeError):
        return None
    return swap if isinstance(swap, dict) and "held" in swap and "new" in swap else None


def check_reverse(tx, swap):
    """Refuse (raise) what undoing this swap would refuse: the held link or the new node changed since. Reads only; returns `(stored, parent_id)`.

    `tx` may be the store."""
    held = tx.query(q.LINK_BY_ID_10A1["SUPPORTS"], {"id": swap["link_id"]})
    if not held or held[0]["props"].get("ended_at") is not None or held[0]["props"].get("waiting") is not True:
        raise Refused("this_was_changed_again_since", AGAIN, "event_id")
    stored, parent_id = held[0]["props"], held[0]["to_id"]
    new_link = tx.query(q.LIVE_LINKS_BETWEEN, {"child": swap["new"], "parent": parent_id})
    new = tx.query(q.NODE_BY_ID, {"id": swap["new"]})
    if not new_link or not new or new[0]["props"].get("archived_at") is not None:
        raise Refused("this_was_changed_again_since", AGAIN, "event_id")
    return stored, parent_id


def reverse(tx, ctx, event_id, key, swap):
    """Undo a swap: the held link is back at its position, the new node and its links go. Refused when either changed since."""
    stored, parent_id = check_reverse(tx, swap)
    from intendora.ops import nodes

    nodes.archive_in_tx(tx, ctx, swap["new"])  # the one way a node is archived; the position it held is free now
    restored = {k: v for k, v in stored.items() if k != "waiting"}
    restored["position"] = swap["position"]
    restored["waiting"] = False
    links_mod.check_for_door(
        tx, "SUPPORTS", swap["held"], parent_id, {**links_mod.managed("SUPPORTS", restored), "parent_id": parent_id}
    )  # a position put back must still be free, and the eight still the eight
    tx.query(q.UPDATE_SUPPORTS_BY_ID, {"id": swap["link_id"], "props": restored})
    return [
        append_event(
            tx, ctx, "reverse_event", node_id=swap["held"], link_id=swap["link_id"], kind="undone", reverses=event_id,
            idempotency_key=key, after={"command": {"event_id": event_id}},
        )
    ]  # fmt: skip
