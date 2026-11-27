"""Create, change or retire a SUPPORTS, REQUIRES or BLOCKS link, and record it (architecture 7.4 and 7.7).

The layer rules are enforced here, whoever calls: a refusal raises `Refused` and writes nothing.
"""

from intendora import model as m
from intendora import queries as q
from intendora.ops import Refused, ids
from intendora.ops.events import NothingMatched, append_event

MANAGED = {
    "SUPPORTS": ("parent_id", "reason", "reason_source", "rank", "position"),
    "REQUIRES": ("reason", "reason_source"),
    "BLOCKS": ("reason", "reason_source"),
}
RETIRED = ("ended_at", "position_was")


def link_properties(link):
    """The stored properties a file link carries. A null or missing rank or position is not stored.

    `reason_source` is stored only when the file gives it; otherwise `put_link` derives it from the reason.
    """
    props = {"reason": link["reason"]}
    if link.get("reason_source") is not None:
        props["reason_source"] = link["reason_source"]
    if link["type"] == "SUPPORTS":
        props["parent_id"] = link["to"]
        for key in ("rank", "position"):
            if link.get(key) is not None:
                props[key] = link[key]
    return props


def managed(typ, props):
    return {k: props[k] for k in MANAGED[typ] if k in props}


def needs_position_cleared(existing, desired):
    return existing is not None and "position" in existing and existing.get("position") != desired.get("position")


def clear_position(tx, from_id, to_id):
    if tx.query(q.CLEAR_POSITION, {"from_id": from_id, "to_id": to_id})[0]["n"] != 1:
        raise NothingMatched(f"the link {from_id} to {to_id} was not found")


def _type_of(tx, node_id):
    rows = tx.query(q.NODE_LABELS, {"id": node_id})
    if not rows:
        raise NothingMatched(f"the node {node_id} was not found")
    return next(t for t in m.NODE_TYPES if t in rows[0]["labels"])


def source_for(actor, reason, explicit, stored_reason, stored_source, path=""):
    """Whose words a reason is (AD-20), for a link or for a waiting successor's placement reason.

    A source never comes from the actor's own claim: what the file says is checked, and what it leaves out is derived
    from who is writing. An agent may not write `person` where the stored source is not already `person`.
    """
    if explicit is not None:
        if explicit == "person" and actor != "person" and stored_source != "person":
            raise Refused(
                "only_the_person_makes_a_reason_theirs", "Only the person can make a reason their own words.", path
            )
        return explicit
    if stored_source and stored_reason == reason:
        return stored_source  # the same words: whatever recorded their source stays
    if reason == m.NOT_YET_KNOWN:
        return "not_yet_known"
    return "person" if actor == "person" else f"suggested:{actor}"


def check_rules(tx, typ, from_id, to_id, desired):
    """The layer rules for one link. Raises Refused before anything is written."""
    where = f"links[{typ} {from_id}->{to_id}]"
    reason = desired.get("reason")
    if desired.get("reason_source") == m.NOT_ASKED and reason == "":
        pass  # a node nobody was asked a reason for carries none, and says so (the page shows no reason line)
    elif not isinstance(reason, str) or not reason.strip():
        raise Refused("a_reason_cannot_be_empty", "A link needs a reason in words.", where)
    from_type, to_type = _type_of(tx, from_id), _type_of(tx, to_id)
    if typ == "SUPPORTS":
        if to_type not in m.SUPPORTS_PAIRS.get(from_type, ()):
            raise Refused(
                "that_link_is_not_allowed_between_these_types", f"A {from_type} cannot support a {to_type}.", where
            )
    else:
        blocker_type = to_type if typ == "REQUIRES" else from_type
        if blocker_type == "Habit":
            raise Refused(
                "a_habit_cannot_be_a_blocker", "A Habit is never done, so it cannot block or be required.", where
            )
    position = desired.get("position")
    if position is None:
        return
    if isinstance(position, bool) or not isinstance(position, int) or not 1 <= position <= 8:
        raise Refused("a_position_is_1_to_8", "A position is 1 to 8.", where)
    args = {"parent": to_id, "child": from_id}
    if tx.query(q.LIVE_POSITIONED_CHILDREN, args)[0]["n"] >= 8:
        raise Refused(
            "a_parent_has_at_most_eight_positioned_children", "A parent has room for eight positioned children.", where
        )
    if tx.query(q.LIVE_CHILDREN_AT_POSITION, {**args, "position": position})[0]["n"]:
        raise Refused(
            "one_node_per_position_under_a_parent", f"Position {position} is already used under this parent.", where
        )


def put_link(tx, ctx, typ, from_id, to_id, desired, existing, op="load_link"):
    """Write the link when it is new or differs, with one `changed` event (named `op`) carrying its `link_id`. True when it wrote."""
    summary = {"type": typ, "from": from_id, "to": to_id}
    stored = existing or {}
    source = source_for(
        ctx.actor, desired["reason"], desired.get("reason_source"), stored.get("reason"), stored.get("reason_source"),
        f"links[{typ} {from_id}->{to_id}]",
    )  # fmt: skip
    desired = {**desired, "reason_source": source}
    if existing is None:
        check_rules(tx, typ, from_id, to_id, desired)
        props = {**desired, "id": ids.link_id(), "created_at": ctx.clock(), "created_by": ctx.actor}
        if typ == "SUPPORTS":
            props["waiting"] = False
        statement = q.CREATE_LINK[typ]
        before = None
    else:
        before_props = managed(typ, existing)
        retired = {k: existing[k] for k in RETIRED if k in existing}
        if before_props == desired and not retired:
            return False
        check_rules(tx, typ, from_id, to_id, desired)  # a returning link meets the rules again
        props = {**{k: v for k, v in existing.items() if k not in MANAGED[typ] and k not in RETIRED}, **desired}
        statement = q.UPDATE_LINK[typ]
        before = {**summary, "id": existing["id"], **before_props, **retired}
    if tx.query(statement, {"from_id": from_id, "to_id": to_id, "props": props})[0]["n"] != 1:
        raise NothingMatched(f"the nodes {from_id} and {to_id} were not found")
    append_event(
        tx,
        ctx,
        op,
        node_id=from_id,
        link_id=props["id"],
        before=before,
        after={**summary, "id": props["id"], **desired},
    )
    return True


def retire_link(tx, ctx, typ, from_id, to_id, existing, at):
    """End a link the file no longer lists: `ended_at`, and the position it held kept as `position_was`. Never deletes."""
    props = {k: v for k, v in existing.items() if k not in ("position", "pos")}
    props["ended_at"] = at
    if "position" in existing:
        props["position_was"] = existing["position"]
    if "pos" in existing:
        props["pos_was"] = existing["pos"]
    if tx.query(q.UPDATE_LINK[typ], {"from_id": from_id, "to_id": to_id, "props": props})[0]["n"] != 1:
        raise NothingMatched(f"the link {from_id} to {to_id} was not found")
    if typ == "STEP_OF":
        return  # a Step's place in its Quest is recorded in the Step's own event
    summary = {"type": typ, "from": from_id, "to": to_id, "id": existing["id"]}
    after = {**summary, **managed(typ, existing), "ended_at": at}
    after.pop("position", None)
    if "position" in existing:
        after["position_was"] = existing["position"]
    append_event(
        tx,
        ctx,
        "retire_link",
        node_id=from_id,
        link_id=existing["id"],
        before={**summary, **managed(typ, existing)},
        after=after,
        at=at,
    )
