"""Create, change or retire a SUPPORTS, REQUIRES or BLOCKS link, and record it.

The layer rules are enforced here, whoever calls: a refusal raises `Refused` and writes nothing.
"""

import json

from intendora import model as m
from intendora import queries as q
from intendora.content import shapes
from intendora.ops import Invalid, NotFound, Refused, ids, run
from intendora.ops.events import NothingMatched, append_event

MANAGED = {
    "SUPPORTS": ("parent_id", "reason", "reason_source", "reason_words", "rank", "position"),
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
    if link["type"] == "SUPPORTS" and link.get("reason_words") is not None:
        props["reason_words"] = link["reason_words"]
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
    """Whose words a reason is, for a link or for a waiting successor's placement reason.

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
        check_no_loop(tx, from_id, to_id, where)
    else:
        blocker_type = to_type if typ == "REQUIRES" else from_type
        if blocker_type == "Habit":
            raise Refused(
                "a_habit_cannot_be_a_blocker", "A Habit is never done, so it cannot block or be required.", where
            )
    check_position(tx, from_id, to_id, desired, where)


def check_no_loop(tx, from_id, to_id, where):
    """No live chain of SUPPORTS leads back to the node (GR27: a node may support several goals, so there is no one-parent rule). Relate's constraints
    cannot follow a path, so every write of a SUPPORTS link meets this check here."""
    if from_id == to_id or tx.query(q.LIVE_WAY_UP, {"parent": to_id, "child": from_id})[0]["n"]:
        raise Refused(
            "a_link_never_closes_a_loop",
            "That would make a goal support itself through the goals it sits under.",
            where,
        )


LIVE_POSITIONS = (  # the squares under a parent that hold a child now
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $parent}) "
    "WHERE r.position IS NOT NULL AND r.ended_at IS NULL AND c.id <> $child RETURN r.position AS position"
)


def check_position(tx, from_id, to_id, desired, where):
    """The rules of a position: 1 to 8, at most eight positioned children, one node per position. Nothing to check without one."""
    position = desired.get("position")
    if position is None:
        return
    if isinstance(position, bool) or not isinstance(position, int) or not 1 <= position <= 8:
        raise Refused("a_position_is_1_to_8", "A position is 1 to 8.", where)
    args = {"parent": to_id, "child": from_id}
    if tx.query(q.LIVE_POSITIONED_CHILDREN, args)[0]["n"] >= 8:
        raise Refused(
            "a_parent_has_at_most_eight_positioned_children", "Some of these belong under a new middle Goal.", where
        )
    if tx.query(q.LIVE_CHILDREN_AT_POSITION, {**args, "position": position})[0]["n"]:
        raise Refused("one_node_per_position_under_a_parent", taken_position_message(tx.query, to_id, from_id), where)


def taken_position_message(query, parent_id, child_id=""):
    """The one sentence for a taken square, in plain words, with the free squares named (GR28). `query` is a store's or a transaction's."""
    used = {r["position"] for r in query(LIVE_POSITIONS, {"parent": parent_id, "child": child_id})}
    free = ", ".join(shapes.POSITION_NAMES[p - 1] for p in range(1, 9) if p not in used)
    if not free:
        return "This position is already used under this Goal, and every square of its block is taken."
    return f"This position is already used under this Goal. The free squares are {free}."


def put_link(tx, ctx, typ, from_id, to_id, desired, existing, op="load_link", waiting=False):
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
            props["waiting"] = waiting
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


# ---------------------------------------------------------------- edit_link
def edit_link(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Rewrite the reason of one SUPPORTS, REQUIRES or BLOCKS link by its id; the old words stay in the event."""
    from intendora.ops import record

    key = record.check_body(body, ("link_id", "reason"))
    if (
        actor != "person"
    ):  # a rewrite is the person's act; an agent proposes through `propose` and suggests, never rewrites
        raise Refused(PERSONS_RULE, "Only the person can rewrite a reason.", "reason")
    link_id = record._required_text(body, "link_id")
    reason = body.get("reason")
    if not isinstance(reason, str):
        raise Invalid("reason_is_needed", "'reason' is needed, as text.", "reason")
    if not reason.strip():
        raise Refused("a_reason_cannot_be_empty", "A link needs a reason in words.", "reason")
    command = {"link_id": link_id, "reason": reason}

    def matches(first):
        try:
            after = json.loads(first["after_json"] or "")
        except ValueError:
            return False
        return after.get("id") == link_id and after.get("reason") == reason

    def work(tx, ctx, _seen):
        for typ in MANAGED:
            rows = tx.query(q.LINK_BY_ID[typ], {"id": link_id})
            if rows and rows[0]["props"].get("ended_at") is None:
                break
        else:
            raise NotFound("no_such_link", f"There is no link '{link_id}'.", "link_id")
        from_id, to_id, stored = rows[0]["from_id"], rows[0]["to_id"], rows[0]["props"]
        explicit = "person" if ctx.actor == "person" and reason != m.NOT_YET_KNOWN else None
        source = source_for(ctx.actor, reason, explicit, stored.get("reason"), stored.get("reason_source"), "reason")
        if stored.get("reason") == reason and stored.get("reason_source") == source:
            return {"replayed": False, "link_id": link_id, "changed": False}, []
        props = {**stored, "reason": reason, "reason_source": source}
        if tx.query(q.UPDATE_LINK_BY_ID[typ], {"id": link_id, "props": props})[0]["n"] != 1:
            raise NothingMatched(f"the link {link_id} was not found")
        summary = {"type": typ, "from": from_id, "to": to_id, "id": link_id}
        event = append_event(
            tx, ctx, "edit_link", node_id=from_id, link_id=link_id, idempotency_key=key,
            before={**summary, "reason": stored.get("reason"), "reason_source": stored.get("reason_source")},
            after={**summary, "reason": reason, "reason_source": source}, why=reason,
        )  # fmt: skip
        return {"replayed": False, "link_id": link_id, "changed": True}, [event]

    return run.write(
        store, actor=actor, via=via, op="edit_link", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre, matches=matches,
    )  # fmt: skip


PERSONS_RULE = "only_the_person_makes_a_reason_theirs"
KEEPABLE = ("suggested:", "carried:")  # the sources whose words the person can make theirs as they stand


def keep_reason(store, body, *, actor, via, now=None, connection=None, centre=None):
    """`Use these words`: the person keeps a reason that is not yet theirs. The words stay, only `reason_source` becomes `person`,
    with one `changed` event holding the old and the new source. `link_id` names a link's reason, `node_id` a waiting successor's placement reason."""
    from intendora.ops import follows, record

    key = record.check_body(body, ("link_id", "node_id"))
    if actor != "person":
        raise Refused(PERSONS_RULE, "Only the person can make a reason their own words.", "link_id")
    link_id, node_id = body.get("link_id"), body.get("node_id")
    if (link_id is None) == (node_id is None):
        raise Invalid("name_a_link_or_a_node", "Say which link or square the reason is for.", "link_id")
    command = {"link_id": link_id} if link_id is not None else {"node_id": node_id}
    for name, value in command.items():
        if not isinstance(value, str) or not value.strip():
            raise Invalid(f"{name}_is_text", f"'{name}' is the id, as text.", name)

    def check(source, words, field):
        if source == "person":
            raise Refused("this_reason_is_already_the_persons", "This reason is already yours.", field)
        if (
            not (isinstance(source, str) and source.startswith(KEEPABLE))
            or not isinstance(words, str)
            or not words.strip()
        ):
            raise Refused("there_are_no_words_to_keep", "There are no suggested or carried words to keep here.", field)

    def work(tx, ctx, _seen):
        if link_id is not None:
            for typ in MANAGED:
                rows = tx.query(q.LINK_BY_ID[typ], {"id": link_id})
                if rows and rows[0]["props"].get("ended_at") is None:
                    break
            else:
                raise NotFound("no_such_link", f"There is no link '{link_id}'.", "link_id")
            stored = rows[0]["props"]
            check(stored.get("reason_source"), stored.get("reason"), "link_id")
            if (
                tx.query(q.UPDATE_LINK_BY_ID[typ], {"id": link_id, "props": {**stored, "reason_source": "person"}})[0][
                    "n"
                ]
                != 1
            ):
                raise NothingMatched(f"the link {link_id} was not found")
            held = {"reason": stored["reason"], "reason_source": stored["reason_source"]}
            kept = {"reason": stored["reason"], "reason_source": "person"}
            on = {"node_id": rows[0]["from_id"], "link_id": link_id}
        else:
            found = tx.query(q.NODE_BY_ID, {"id": node_id})
            if not found:
                raise NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id")
            props = found[0]["props"]
            check(props.get("placement_reason_source"), props.get("placement_reason"), "node_id")
            if not tx.query(q.UPDATE_NODE, {"id": node_id, "props": {**props, "placement_reason_source": "person"}}):
                raise NothingMatched(f"the node {node_id} was not found")
            follows.put(  # the link holds the same words while the node waits (nothing to do for a node that follows nothing)
                tx,
                ctx,
                node_id,
                follows.predecessor_of(tx.query, node_id),
                reason=props["placement_reason"],
                source="person",
            )
            held = {"reason": props["placement_reason"], "reason_source": props["placement_reason_source"]}
            kept = {
                "reason": props["placement_reason"],
                "reason_source": "person",
            }  # the event's shape is the same for a link and a placement reason (Data, 9.3)
            on = {"node_id": node_id}
        event = append_event(
            tx, ctx, "keep_reason", **on, idempotency_key=key, before=held, after={"command": command, **kept}
        )  # fmt: skip
        return {"replayed": False, **command, "changed": True}, [event]

    return run.write(
        store, actor=actor, via=via, op="keep_reason", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


# ---------------------------------------------------------------- the doors' own link operations
def check_for_door(tx, typ, from_id, to_id, desired):
    """`check_rules` for a person's or an agent's write: a used position names the field `position`."""
    try:
        if (
            typ == "SUPPORTS"
        ):  # the eight positions are judged first: a ninth child is the first thing the person is told
            check_position(tx, from_id, to_id, desired, f"links[{typ} {from_id}->{to_id}]")
        check_rules(tx, typ, from_id, to_id, desired)
    except Refused as refusal:
        if refusal.rule == "one_node_per_position_under_a_parent":
            raise Refused(refusal.rule, refusal.message, "position") from None
        raise


def _exists(tx, node_id):
    if not tx.query(q.NODE_BY_ID, {"id": node_id}):
        raise NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id")


def link(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Give two existing nodes a SUPPORTS, REQUIRES or BLOCKS link."""
    from intendora.ops import record

    key = record.check_body(body, ("type", "from_id", "to_id", "reason", "position", "waiting"))
    typ = body.get("type")
    if typ not in MANAGED:
        raise Invalid("a_link_is_supports_requires_or_blocks", "A link is SUPPORTS, REQUIRES or BLOCKS.", "type")
    from_id, to_id = record._required_text(body, "from_id"), record._required_text(body, "to_id")
    reason, position, waiting = body.get("reason"), body.get("position"), body.get("waiting", False)
    if not isinstance(reason, str):
        raise Invalid("reason_is_needed", "'reason' is needed, as text.", "reason")
    if not isinstance(waiting, bool):
        raise Invalid("waiting_is_true_or_false", "'waiting' is true or false.", "waiting")
    if waiting and position is not None:
        raise Invalid("a_waiting_link_has_no_position", "A waiting link takes no position.", "position")
    if typ != "SUPPORTS" and (waiting or position is not None):
        raise Invalid("only_a_supports_link_is_placed", "Only a SUPPORTS link has a position or waits.", "type")
    if from_id == to_id:
        raise Refused("a_node_cannot_link_to_itself", "A node cannot be linked to itself.", "to_id")
    command = {
        "type": typ,
        "from_id": from_id,
        "to_id": to_id,
        "reason": reason,
        "position": position,
        "waiting": waiting,
    }

    def work(tx, ctx, _seen):
        _exists(tx, from_id)
        _exists(tx, to_id)
        if tx.query(q.LIVE_LINK_OF_TYPE[typ], {"from_id": from_id, "to_id": to_id}):
            raise Refused("that_link_exists_already", "These two nodes are already linked this way.", "to_id")
        desired = {"reason": reason, "reason_source": source_for(ctx.actor, reason, None, None, None, "reason")}
        if typ == "SUPPORTS":
            desired["parent_id"] = to_id
            if position is not None:
                desired["position"] = position
        check_for_door(tx, typ, from_id, to_id, desired)
        link_id = ids.link_id()
        props = {**desired, "id": link_id, "created_at": ctx.clock(), "created_by": ctx.actor}
        if typ == "SUPPORTS":
            props["waiting"] = waiting
        if tx.query(q.CREATE_LINK[typ], {"from_id": from_id, "to_id": to_id, "props": props})[0]["n"] != 1:
            raise NothingMatched(f"the nodes {from_id} and {to_id} were not found")
        event = append_event(
            tx, ctx, "link", node_id=from_id, link_id=link_id, idempotency_key=key,
            after={"command": command, "type": typ, "from": from_id, "to": to_id, "id": link_id, **desired},
        )  # fmt: skip
        return {"replayed": False, "link_id": link_id}, [event]

    return run.write(
        store, actor=actor, via=via, op="link", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


def retire_link_op(store, body, *, actor, via, now=None, connection=None, centre=None):
    """End a link by its id: `ended_at` set, the position kept as `position_was`, the link itself kept."""
    from intendora.ops import record

    key = record.check_body(body, ("link_id",))
    link_id = record._required_text(body, "link_id")
    command = {"link_id": link_id}

    def work(tx, ctx, _seen):
        for typ in MANAGED:
            rows = tx.query(q.LINK_BY_ID[typ], {"id": link_id})
            if rows:
                break
        else:
            raise NotFound("no_such_link", f"There is no link '{link_id}'.", "link_id")
        stored, from_id, to_id = rows[0]["props"], rows[0]["from_id"], rows[0]["to_id"]
        if stored.get("ended_at") is not None:
            raise Refused("that_link_is_already_retired", "This link has already ended.", "link_id")
        at = ctx.clock()
        props = {k: v for k, v in stored.items() if k != "position"}
        props["ended_at"] = at
        if "position" in stored:
            props["position_was"] = stored["position"]
        if tx.query(q.UPDATE_LINK_BY_ID[typ], {"id": link_id, "props": props})[0]["n"] != 1:
            raise NothingMatched(f"the link {link_id} was not found")
        summary = {"type": typ, "from": from_id, "to": to_id, "id": link_id}
        event = append_event(
            tx, ctx, "retire_link", node_id=from_id, link_id=link_id, idempotency_key=key,
            before={**summary, **managed(typ, stored)},
            after={"command": command, **summary, **{k: v for k, v in managed(typ, stored).items() if k != "position"},
                   "ended_at": at, **({"position_was": stored["position"]} if "position" in stored else {})},
        )  # fmt: skip
        return {"replayed": False, "link_id": link_id}, [event]

    return run.write(
        store, actor=actor, via=via, op="retire_link", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


# ---------------------------------------------------------------- group some children under a new middle Goal (node group-middle)
def _new_goal_id(tx):
    import secrets

    while True:
        found = "g-" + "".join(secrets.choice(ids._ALPHABET) for _ in range(8))
        if not tx.query(q.NODE_BY_ID, {"id": found}):
            return found


def group_under(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    """Group two or more of a parent's positioned children under a new middle Goal, in one transaction.

    The middle Goal takes one of the positions the children free, with the person's reason (source `person`); each child's link moves
    under it with its own reason and source unchanged, at positions 1 to 8 in the order the children held; the old links end as
    `retire_link` ends them (`ended_at`, `position_was`) and stay as history. Only the person, in the app, groups.
    """
    from intendora.ops import record

    key = record.check_body(body, ("parent_id", "child_ids", "title", "reason"))
    if actor != "person" or via != "web" or connection is not None:
        raise Refused(
            "grouping_happens_in_the_app", "Grouping goals under a middle Goal is done by you, in the app.", "parent_id"
        )
    parent_id = record._required_text(body, "parent_id")
    raw = body.get("child_ids")
    if not isinstance(raw, list) or not all(isinstance(c, str) and c.strip() for c in raw):
        raise Invalid("child_ids_is_a_list_of_ids", "Choose the squares to put under it.", "child_ids")
    child_ids = list(dict.fromkeys(raw))
    if len(child_ids) < 2:
        raise Invalid("group_at_least_two", "Tick two or more to group under a new middle Goal.", "child_ids")
    title, reason = body.get("title"), body.get("reason")
    if not isinstance(title, str) or not title.strip():
        raise Invalid("a_title_is_not_empty", "The new Goal needs a name.", "title")
    if not isinstance(reason, str) or not reason.strip():
        raise Refused("a_reason_cannot_be_empty", "Say why it supports the Goal above it.", "reason")
    command = {"parent_id": parent_id, "child_ids": child_ids, "title": title, "reason": reason}

    def work(tx, ctx, _seen):
        _exists(tx, parent_id)
        held = []
        for child in child_ids:
            found = tx.query(q.LIVE_LINKS_BETWEEN, {"child": child, "parent": parent_id})
            link = found[0]["link"] if found else None
            if link is None or link.get("position") is None:
                raise Refused(
                    "a_child_to_group_is_a_positioned_child_of_the_parent",
                    f"'{child}' is not one of the squares around this Goal.",
                    "child_ids",
                )
            held.append((link["position"], child, link))
        held.sort(key=lambda t: t[0])
        at = ctx.clock()
        for _, _child, link in held:  # the old links end, keeping their position as history: the places are free again
            ended = {k: v for k, v in link.items() if k != "position"}
            ended["ended_at"], ended["position_was"] = at, link["position"]
            if tx.query(q.UPDATE_SUPPORTS_BY_ID, {"id": link["id"], "props": ended})[0]["n"] != 1:
                raise NothingMatched(f"the link {link['id']} was not found")
        middle = _new_goal_id(tx)
        props = {
            "id": middle, "title": title, "important": False, "urgent": False, "owner": "person", "unfinished": True,
            "created_at": at, "created_by": ctx.actor,
        }  # fmt: skip
        if not tx.query(q.CREATE_NODE["Goal"], {"props": props}):
            raise NothingMatched(f"node {middle} was not created")
        place = held[0][0]  # the lowest of the places the children freed
        middle_link = {
            "id": ids.link_id(), "parent_id": parent_id, "reason": reason, "reason_source": "person", "position": place,
            "waiting": False, "created_at": at, "created_by": ctx.actor,
        }  # fmt: skip
        check_for_door(tx, "SUPPORTS", middle, parent_id, middle_link)
        if (
            tx.query(q.CREATE_LINK["SUPPORTS"], {"from_id": middle, "to_id": parent_id, "props": middle_link})[0]["n"]
            != 1
        ):
            raise NothingMatched(f"the nodes {middle} and {parent_id} were not found")
        moved = []
        new_links = []
        for place_under, (_, child, link) in enumerate(held, 1):
            new = {
                "id": ids.link_id(), "parent_id": middle, "reason": link.get("reason"), "reason_source": link.get("reason_source"),
                "position": place_under, "waiting": False, "created_at": at, "created_by": ctx.actor,
            }  # fmt: skip
            if link.get("rank") is not None:
                new["rank"] = link["rank"]
            check_for_door(tx, "SUPPORTS", child, middle, new)
            if tx.query(q.CREATE_LINK["SUPPORTS"], {"from_id": child, "to_id": middle, "props": new})[0]["n"] != 1:
                raise NothingMatched(f"the nodes {child} and {middle} were not found")
            moved.append(
                {"child": child, "old_link": link["id"], "new_link": new["id"], "position_was": link["position"]}
            )
            new_links.append((child, new["id"]))
        first = append_event(
            tx, ctx, "group_under", node_id=middle, idempotency_key=key,
            after={"command": command, "middle": middle, "middle_link": middle_link["id"], "moved": moved},
        )  # fmt: skip
        written = [first]
        written.append(
            append_event(tx, ctx, "group_under", node_id=middle, link_id=middle_link["id"],
                         after={"type": "SUPPORTS", "from": middle, "to": parent_id, "id": middle_link["id"], "reason": reason,
                                "reason_source": "person", "position": place})
        )  # fmt: skip
        for item in moved:
            written.append(
                append_event(tx, ctx, "group_under", node_id=item["child"], link_id=item["old_link"],
                             before={"id": item["old_link"], "position": item["position_was"]},
                             after={"id": item["old_link"], "ended_at": at, "position_was": item["position_was"]})
            )  # fmt: skip
            written.append(
                append_event(tx, ctx, "group_under", node_id=item["child"], link_id=item["new_link"],
                             after={"type": "SUPPORTS", "from": item["child"], "to": middle, "id": item["new_link"]})
            )  # fmt: skip
        return {"replayed": False, "middle": middle, "moved": [m_["child"] for m_ in moved]}, written

    out = run.write(
        store, actor=actor, via=via, op="group_under", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
    if out.get("ok") and out["events"] and not (out.get("result") or {}).get("replayed"):
        out["undo"] = {"operation": "reverse_event", "event_id": out["events"][0]["id"]}
    return out


def check_reverse_group(tx, event_id):
    """Refuse (raise) what undoing this grouping would refuse; reads only; returns what the grouping recorded. `tx` may be the store."""
    from intendora.ops import history

    recorded = json.loads(tx.query(q.EVENT_AFTER_GROUP, {"id": event_id})[0]["after_json"] or "{}")
    if "moved" not in recorded:  # one of the grouping's link events: the grouping is undone by its first event
        raise Refused("that_kind_of_event_is_not_undone_here", "Undo the grouping itself.", "event_id")
    new_ids = [m_["new_link"] for m_ in recorded["moved"]]
    for link_id in [*new_ids, recorded["middle_link"]]:
        if not any(tx.query(q.LINK_BY_ID["SUPPORTS"], {"id": link_id})):
            raise Refused("this_was_changed_again_since", history.AGAIN, "event_id")
    return recorded


def reverse_group(tx, ctx, event_id, key):
    """Undo a grouping: the children's old links come back with their positions and reasons, and the middle Goal and its links go."""
    from intendora.ops import history

    recorded = check_reverse_group(tx, event_id)
    new_ids = [m_["new_link"] for m_ in recorded["moved"]]
    at = ctx.clock()
    history.end_links(tx, [*new_ids, recorded["middle_link"]], at)
    history.reopen_links(tx, [m_["old_link"] for m_ in recorded["moved"]])
    tx.query(q.CONFIRM_SET_ARCHIVED, {"id": recorded["middle"], "at": at})
    event = append_event(
        tx, ctx, "reverse_event", node_id=recorded["middle"], kind="undone", reverses=event_id, idempotency_key=key,
        after={"command": {"event_id": event_id}},
    )  # fmt: skip
    return [event]
