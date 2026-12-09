"""The FOLLOWS link: what comes next, from the next node to the one it follows, with the person's reason (GR52).
A node has at most one live link each way; a link is ended (never deleted), and ended links keep their words."""

from intendora import model as m
from intendora import queries as q
from intendora.ops import Refused, ids
from intendora.ops.events import NothingMatched
from intendora.ops.links import source_for

_ENDED_NAMES = {"after_id": "after_id_was", "follower_id": "follower_id_was"}


def predecessor_of(query, node_id):
    """The id of the node this one follows now, or None. `query` is a store's or a transaction's."""
    rows = query(q.PREDECESSOR_OF, {"id": node_id})
    return rows[0]["predecessor_id"] if rows else None


def _write(tx, link_id, props):
    if tx.query(q.UPDATE_FOLLOWS_BY_ID, {"id": link_id, "props": props})[0]["n"] != 1:
        raise NothingMatched(f"the link {link_id} was not found")


def end(tx, ctx, node_id):
    """End the node's live FOLLOWS link, if it has one. Returns the link's properties as they were, or None."""
    live = tx.query(q.LIVE_FOLLOWS_OF, {"id": node_id})
    if not live:
        return None
    link = live[0]["link"]
    ended = {k: v for k, v in link.items() if k not in _ENDED_NAMES}
    ended.update({_ENDED_NAMES[k]: link[k] for k in _ENDED_NAMES if k in link})
    _write(tx, link["id"], {**ended, "ended_at": ctx.clock()})
    return link


def _loops(query, node_id, predecessor_id):
    from intendora.ops import successors

    seen, at = set(), predecessor_id
    for _ in range(successors.CHAIN_LIMIT):
        if at is None or at in seen:
            return False
        if at == node_id:
            return True
        seen.add(at)
        at = predecessor_of(query, at)
    return False


def put(tx, ctx, node_id, predecessor_id, reason=None, source=None):
    """Make the node follow `predecessor_id` (None: it follows nothing). Returns True when it wrote."""
    live = tx.query(q.LIVE_FOLLOWS_OF, {"id": node_id})
    if predecessor_id is None:
        if live:
            end(tx, ctx, node_id)
            return True
        return False
    words = reason if isinstance(reason, str) and reason.strip() else None
    if words is not None:
        source = source or source_for(ctx.actor, words, None, None, None, "reason")
    if live and live[0]["to_id"] == predecessor_id:
        link = live[0]["link"]
        if words is not None and (words, source) != (link.get("reason"), link.get("reason_source")):
            _write(tx, link["id"], {**link, "reason": words, "reason_source": source})
            return True
        return False
    where = f"nodes[{node_id}]"
    if predecessor_id == node_id or _loops(tx.query, node_id, predecessor_id):
        raise Refused("a_successor_chain_cannot_loop", "This node is its own ancestor in the chain.", where)
    if any(r["id"] != node_id for r in tx.query(q.SUCCESSORS_OF, {"id": predecessor_id})):
        raise Refused("one_successor_per_node", f"'{predecessor_id}' already has a successor.", where)
    if live:
        end(tx, ctx, node_id)
    if words is None:
        ended = tx.query(q.ENDED_FOLLOWS_BETWEEN, {"id": node_id, "to": predecessor_id})
        if ended:
            link = ended[0]["link"]
            reopened = {k: v for k, v in link.items() if k not in ("ended_at", "after_id_was", "follower_id_was")}
            _write(tx, link["id"], {**reopened, "after_id": predecessor_id, "follower_id": node_id})
            return True
        found = tx.query(q.NODE_BY_ID, {"id": node_id})
        own = (found[0]["props"] if found else {}).get("placement_reason")
        if isinstance(own, str) and own.strip():
            words = own
            source = found[0]["props"].get("placement_reason_source") or source_for(
                ctx.actor, own, None, None, None, "reason"
            )
        else:
            words, source = "", m.NOT_ASKED
    props = {
        "id": ids.link_id(),
        "after_id": predecessor_id,
        "follower_id": node_id,
        "reason": words,
        "reason_source": source,
        "created_at": ctx.clock(),
        "created_by": ctx.actor,
    }
    made = tx.query(q.CREATE_LINK["FOLLOWS"], {"from_id": node_id, "to_id": predecessor_id, "props": props})
    if made[0]["n"] != 1:
        raise NothingMatched(f"the node {node_id} or {predecessor_id} was not found")
    return True
