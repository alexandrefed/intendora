"""Who takes a position the day roll freed (AD-17, architecture 7.4 "Successor placement").

The Step's own successor comes first, placed by the successor placement rule; otherwise the waiting link with the lowest
rank under the same parent; otherwise the position stays empty. Both run inside the roll's transaction and write one
event each, with the roll's context (actor `system`, via `day_start`).
"""

from intendora import model as m
from intendora import queries as q
from intendora.ops import Invalid, Refused, ids, run
from intendora.ops.events import NothingMatched, append_event
from intendora.ops.links import check_for_door, check_rules, managed

NO_RANK = 10**9


def _summary(link_id, parent_id, **more):
    return {"type": "SUPPORTS", "id": link_id, "to": parent_id, **more}


def place_successor(tx, ctx, successor_id, parent_id, position, old_link, *, op="roll_day", strict=False, reason=None):
    """Give `position` under `parent_id` to the successor of the node whose link was `old_link`. Returns the events written.

    `op` names the operation on the events. With `strict` a placement the rules refuse raises that refusal (a confirmation
    keeps nothing then) instead of returning []; `reason` is the person's new words for the link, which win over the
    successor's `placement_reason` (the placement reason still leaves the node).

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
    if reason is not None and reason.strip():
        source = "person"
    elif own:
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
        if strict:
            raise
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
    return [append_event(tx, ctx, op, node_id=successor_id, link_id=link["id"], kind=kind, before=before, after=after)]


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


# ---------------------------------------------------------------- moving, swapping and placing (step 10b1)
def _live_link(tx, node_id, parent_id):
    rows = tx.query(q.LIVE_LINKS_BETWEEN, {"child": node_id, "parent": parent_id})
    if not rows:
        raise Refused(
            "that_node_has_no_live_link_under_this_parent",
            "That square is not under this goal now.",
            "node_id",
        )
    return rows[0]["link"]


def _set_position(tx, link, **changes):
    props = {**link, **changes}
    if props.get("position") is None:
        props.pop("position", None)
    if tx.query(q.UPDATE_SUPPORTS_BY_ID, {"id": link["id"], "props": props})[0]["n"] != 1:
        raise NothingMatched(f"the link {link['id']} was not found")
    return props


def _required(body, name):
    from intendora.ops import record

    return record._required_text(body, name)


def move_position(store, body, *, actor, via, now=None, connection=None, centre=None):
    """The live link of a node under a parent takes another position, when it is free (architecture 8.2, Story 9.2)."""
    from intendora.ops import record

    key = record.check_body(body, ("node_id", "parent_id", "position"))
    node_id, parent_id = _required(body, "node_id"), _required(body, "parent_id")
    if "position" not in body:
        raise Invalid("position_is_needed", "Choose a square, 1 to 8.", "position")
    position = body["position"]
    command = {"node_id": node_id, "parent_id": parent_id, "position": position}

    def work(tx, ctx, _seen):
        link = _live_link(tx, node_id, parent_id)
        if link.get("position") is None:
            raise Refused("a_waiting_node_is_placed_not_moved", "This node has no position yet: place it.", "node_id")
        if link["position"] == position:
            return {"replayed": False, "link_id": link["id"], "changed": False}, []
        check_for_door(tx, "SUPPORTS", node_id, parent_id, {**managed("SUPPORTS", link), "position": position})
        _set_position(tx, link, position=position)
        event = append_event(
            tx, ctx, "move_position", node_id=node_id, link_id=link["id"], idempotency_key=key,
            before=_summary(link["id"], parent_id, position=link["position"]),
            after={"command": command, **_summary(link["id"], parent_id, position=position)},
        )  # fmt: skip
        return {"replayed": False, "link_id": link["id"], "changed": True}, [event]

    return run.write(
        store, actor=actor, via=via, op="move_position", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


def swap_positions(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Two nodes under one parent trade positions, in one transaction (architecture 8.2, Story 9.2)."""
    from intendora.ops import record

    key = record.check_body(body, ("node_id", "other_id", "parent_id"))
    node_id, other_id, parent_id = _required(body, "node_id"), _required(body, "other_id"), _required(body, "parent_id")
    if node_id == other_id:
        raise Invalid("a_swap_is_between_two_nodes", "Name two different nodes to swap.", "other_id")
    command = {"node_id": node_id, "other_id": other_id, "parent_id": parent_id}

    def work(tx, ctx, _seen):
        first, second = _live_link(tx, node_id, parent_id), _live_link(tx, other_id, parent_id)
        if first.get("position") is None or second.get("position") is None:
            raise Refused("only_placed_nodes_swap", "Both nodes need a position to swap.", "other_id")
        old_first, old_second = first["position"], second["position"]
        first = _set_position(tx, first, position=None)  # the pair (parent, position) is unique: one lets go first
        second = _set_position(tx, second, position=old_first)
        first = _set_position(tx, first, position=old_second)
        written = []
        for index, (mine, node, was, now_at) in enumerate(
            ((first, node_id, old_first, old_second), (second, other_id, old_second, old_first))
        ):
            written.append(
                append_event(
                    tx,
                    ctx,
                    "swap_positions",
                    node_id=node,
                    link_id=mine["id"],
                    idempotency_key=key if index == 0 else None,
                    before=_summary(mine["id"], parent_id, position=was),
                    after={
                        **({"command": command} if index == 0 else {}),
                        **_summary(mine["id"], parent_id, position=now_at),
                    },
                )  # fmt: skip
            )
        return {"replayed": False, "link_ids": [first["id"], second["id"]]}, written

    return run.write(
        store, actor=actor, via=via, op="swap_positions", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


def place_waiting(store, body, *, actor, via, now=None, connection=None, centre=None):
    """A waiting node takes a free position under its parent and stops waiting (architecture 8.2, Story 9.2)."""
    from intendora.ops import record

    key = record.check_body(body, ("node_id", "parent_id", "position"))
    node_id, parent_id = _required(body, "node_id"), _required(body, "parent_id")
    if "position" not in body:
        raise Invalid("position_is_needed", "Choose a square, 1 to 8.", "position")
    position = body["position"]
    command = {"node_id": node_id, "parent_id": parent_id, "position": position}

    def work(tx, ctx, _seen):
        link = _live_link(tx, node_id, parent_id)
        if link.get("waiting") is not True or link.get("position") is not None:
            raise Refused("only_a_waiting_node_is_placed", "This node is not waiting for a position.", "node_id")
        if tx.query(q.POSITION_TAKEN, {"parent": parent_id, "position": position, "child": node_id})[0]["n"]:
            raise Refused(  # a full parent has every position used: the person is told which one, not that it is too full
                "one_node_per_position_under_a_parent",
                "This position is already used under this Goal. Choose another position.",
                "position",
            )
        check_for_door(tx, "SUPPORTS", node_id, parent_id, {**managed("SUPPORTS", link), "position": position})
        _set_position(tx, link, position=position, waiting=False)
        event = append_event(
            tx, ctx, "place_waiting", node_id=node_id, link_id=link["id"], idempotency_key=key,
            before=_summary(link["id"], parent_id, waiting=True),
            after={"command": command, **_summary(link["id"], parent_id, position=position, waiting=False)},
        )  # fmt: skip
        return {"replayed": False, "link_id": link["id"]}, [event]

    return run.write(
        store, actor=actor, via=via, op="place_waiting", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
