"""Who takes a position the day roll freed (AD-17, architecture 7.4 "Successor placement").

The Step's own successor comes first, placed by the successor placement rule; otherwise the waiting link with the lowest
rank under the same parent; otherwise the position stays empty. Both run inside the roll's transaction and write one
event each, with the roll's context (actor `system`, via `day_start`).
"""

from intendora import model as m
from intendora import queries as q
from intendora.ops import Refused, ids
from intendora.ops.events import NothingMatched, append_event
from intendora.ops.links import check_rules

NO_RANK = 10**9


def _summary(link_id, parent_id, **more):
    return {"type": "SUPPORTS", "id": link_id, "to": parent_id, **more}


def place_successor(tx, ctx, successor_id, parent_id, position, old_link):
    """Give `position` under `parent_id` to the successor of the Step whose link was `old_link`. Returns the events written.

    An existing positionless link to the parent is reused (choice 18). With a `placement_reason` the link takes it and its
    source and both leave the node, in one `replaced` event; without one the old link's reason is carried. Nothing is
    written, and [] is returned, when the successor already holds a position under the parent or the pair is not allowed.
    """
    found = tx.query(q.NODE_BY_ID, {"id": successor_id})
    if not found:
        return []
    props = found[0]["props"]
    live = [row["link"] for row in tx.query(q.LIVE_LINKS_BETWEEN, {"child": successor_id, "parent": parent_id})]
    if any(link.get("position") is not None for link in live):
        return []
    existing = live[0] if live else None
    text = props.get("placement_reason")
    own = isinstance(text, str) and bool(text.strip())
    if own:
        reason = text
        source = props.get("placement_reason_source") or "suggested:system"
    elif existing is not None and existing.get("reason"):
        reason, source = existing["reason"], existing.get("reason_source") or f"carried:{old_link['id']}"
    else:
        reason, source = old_link["reason"], f"carried:{old_link['id']}"
    desired = {"parent_id": parent_id, "reason": reason, "reason_source": source, "position": position}
    try:
        check_rules(tx, "SUPPORTS", successor_id, parent_id, desired)
    except Refused:
        return []  # a successor that cannot sit here must not stop the roll: the position goes to the waiting node
    rank = (existing or {}).get("rank", old_link.get("rank"))
    if existing is None:
        link = {**desired, "id": ids.link_id(), "waiting": False, "created_at": ctx.clock(), "created_by": ctx.actor}
        if rank is not None:
            link["rank"] = rank
        if (
            tx.query(q.CREATE_LINK["SUPPORTS"], {"from_id": successor_id, "to_id": parent_id, "props": link})[0]["n"]
            != 1
        ):
            raise NothingMatched(f"the nodes {successor_id} and {parent_id} were not found")
        before_link = None
    else:
        link = {**existing, **desired, "waiting": False}
        if tx.query(q.UPDATE_SUPPORTS_BY_ID, {"id": existing["id"], "props": link})[0]["n"] != 1:
            raise NothingMatched(f"the link {existing['id']} was not found")
        before_link = {"id": existing["id"], "waiting": existing.get("waiting"), "reason": existing.get("reason")}
    after = _summary(link["id"], parent_id, reason=reason, reason_source=source, position=position)
    if own:
        before = {"placement_reason": text, "placement_reason_source": props.get("placement_reason_source")}
        if before_link is not None:
            before["link"] = before_link
        if tx.query(q.REMOVE_PLACEMENT_REASON, {"id": successor_id})[0]["n"] != 1:
            raise NothingMatched(f"the node {successor_id} was not found")
        kind = "replaced"
    else:
        before, kind = ({"link": before_link} if before_link else None), "changed"
    return [
        append_event(
            tx, ctx, "roll_day", node_id=successor_id, link_id=link["id"], kind=kind, before=before, after=after
        )
    ]


def take_by_waiting(tx, ctx, parent_id, position):
    """Give `position` to the waiting link with the lowest rank under `parent_id` (ties: the lower node id)."""
    rows = tx.query(q.WAITING_UNDER, {"parent": parent_id})
    if not rows:
        return []
    pick = min(rows, key=lambda r: (r["link"].get("rank") if r["link"].get("rank") is not None else NO_RANK, r["id"]))
    link = {**pick["link"], "position": position, "waiting": False}
    if tx.query(q.UPDATE_SUPPORTS_BY_ID, {"id": link["id"], "props": link})[0]["n"] != 1:
        raise NothingMatched(f"the link {link['id']} was not found")
    return [
        append_event(
            tx,
            ctx,
            "roll_day",
            node_id=pick["id"],
            link_id=link["id"],
            kind="changed",
            before={"id": link["id"], "waiting": True},
            after=_summary(link["id"], parent_id, position=position, waiting=False),
        )  # fmt: skip
    ]


def fill(tx, ctx, step_id, parent_id, position, old_link):
    """Fill a freed position: the Step's own successor first, otherwise the waiting node. Returns the events written."""
    for row in tx.query(q.SUCCESSORS_OF, {"id": step_id}):
        if not any(t in row["labels"] for t in m.NODE_TYPES):
            continue
        written = place_successor(tx, ctx, row["id"], parent_id, position, old_link)
        if written:
            return written
    return take_by_waiting(tx, ctx, parent_id, position)
