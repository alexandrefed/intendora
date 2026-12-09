"""What comes next after a Goal or a Milestone: adding it, removing it, undoing each, and what the page may offer.

A follow-up is a node that waits (its FOLLOWS link points at the node it comes after; `placement_reason` and its source = why), with no link of any kind and no square.
Several wait in a chain, each behind the one before it; the first of them takes the freed position when the node is confirmed. The rules live once, in the
`why_not_*` functions: the operations raise what they return, and `read_node` turns them into the `offers_*` the page reads.
"""

import json

from intendora import model as m
from intendora import queries as q
from intendora.ops import Invalid, Refused, follows, history, nodes, record, run
from intendora.ops.events import append_event
from intendora.ops.links import source_for

CHAIN_LIMIT = 50
NOT_ADDED = "What comes next is added in the app, by the person."
NOT_CHANGED = "What comes next is changed in the app, by the person."
ONLY_GOAL = "Only a Goal or a Milestone comes after a Goal or a Milestone."
FOLLOW_TYPES = ("Goal", "Milestone")
CHANGE_FIELDS = {"Goal": ("title", "test_of_done"), "Milestone": ("title", "test_of_done", "target_date")}


def _is_node(labels):
    return any(t in labels for t in m.NODE_TYPES)


def why_not_add(typ, props):
    """The `Refused` that adding what comes next after this node would meet, or None. `typ` is the node's type, `props` what it stores."""
    if typ not in FOLLOW_TYPES:
        return Refused("only_a_goal_or_milestone_has_what_comes_next", ONLY_GOAL, "node_id")
    if props.get("archived_at") is not None:
        return Refused("that_node_is_already_archived", "This node is already archived.", "node_id")
    if props.get("status") == "achieved" or props.get("achieved_at") is not None:
        return Refused(
            "an_achieved_node_takes_nothing_new_after_it",
            "This is reached already. Add the next thing in the place it left.",
            "node_id",
        )
    if typ == "Goal" and m.lasting_pillar(props):  # GR37: only a finishing pillar is followed
        return Refused(
            "a_pillar_is_never_replaced",
            "A lasting pillar is never replaced, so nothing comes after it.",
            "node_id",
        )
    if typ == "Goal" and props.get("role") == "centre":
        return Refused(
            "the_centre_goal_is_followed_when_it_is_reached",
            "What comes after your main goal is chosen when it is reached.",
            "node_id",
        )
    return None


def is_placed(query, node_id):
    """Does any live link of any kind touch this node (a square on the grid, or a link of the layer)?"""
    return any(query(q.LIVE_LINKS_TOUCHING[t], {"id": node_id}) for t in nodes.MANAGED)


def why_not_change(query, node_id, props):
    """The `Refused` that changing or removing this follow-up would meet, or None: only a node that waits behind another, with no link of any kind."""
    if props.get("archived_at") is not None:
        return Refused("that_node_is_already_archived", "This node is already archived.", "node_id")
    if follows.predecessor_of(query, node_id) is None or is_placed(query, node_id):
        return Refused(
            "only_what_waits_to_come_next_is_changed_here",
            "Only something that waits to come next is changed here. A square on the grid is edited from its details.",
            "node_id",
        )
    return None


def chain_after(query, node_id):
    """The live nodes that wait after this one, in order (loop-safe, at most `CHAIN_LIMIT`): `[(id, type, props)]`."""
    out, seen, at = [], {node_id}, node_id
    while len(out) < CHAIN_LIMIT:
        rows = [r for r in query(q.SUCCESSORS_OF, {"id": at}) if _is_node(r["labels"])]
        if not rows or rows[0]["id"] in seen:
            break
        at = rows[0]["id"]
        seen.add(at)
        out.append((at, next(t for t in m.NODE_TYPES if t in rows[0]["labels"]), rows[0]["props"]))
    return out


def chain_end(query, node_id):
    """The id of the last node of the chain behind this one (the node itself when nothing waits behind it)."""
    chain = chain_after(query, node_id)
    return chain[-1][0] if chain else node_id


def chain_parent(query, node_id):
    """`(parent id, placed node id)` of the first node, walking back from this one (itself included), that holds a position; None when none does."""
    seen, at = set(), node_id
    while at is not None and at not in seen:
        seen.add(at)
        held = query(q.CONFIRM_POSITIONED_LINKS, {"id": at})
        if held:
            return held[0]["parent"], at
        rows = query(q.PREDECESSOR_OF, {"id": at})
        at = rows[0]["predecessor_id"] if rows else None
    return None


def _text(body, name, rule, words):
    value = body.get(name)
    if not isinstance(value, str) or not value.strip():
        raise Invalid(rule, words, name)
    return value.strip()


# ---------------------------------------------------------------- the operations
def add_successor(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Make one new Goal or Milestone (by default the type of `node_id`), waiting at the end of its chain, with the person's reason."""
    key = record.check_body(body, ("node_id", "title", "type", "fields", "reason"))
    if via != "web" or actor != "person":
        raise Refused("adding_what_comes_next_is_the_persons", NOT_ADDED, "node_id")
    node_id = record._required_text(body, "node_id")
    title = _text(body, "title", "a_title_is_not_empty", "A title cannot be empty.")
    reason = _text(body, "reason", "a_reason_cannot_be_empty", "What comes next needs a reason in words.")
    fields = body.get("fields", {})
    if not isinstance(fields, dict):
        raise Invalid("a_value_has_the_wrong_type", "'fields' is an object.", "fields")
    command = {"node_id": node_id, "title": title, "type": body.get("type"), "fields": fields, "reason": reason}

    def work(tx, ctx, _seen):
        typ, props = record._node(tx, node_id)
        refusal = why_not_add(typ, props)
        if refusal is not None:
            raise refusal
        new_type = body.get("type") or typ
        if new_type not in FOLLOW_TYPES:
            raise Refused("only_a_goal_or_milestone_has_what_comes_next", ONLY_GOAL, "type")
        parent = chain_parent(tx.query, node_id)
        if parent is not None:  # it takes a position under that parent one day: the pair has to be one the layer allows
            parent_type = record._node(tx, parent[0])[0]
            if parent_type not in m.SUPPORTS_PAIRS.get(new_type, ()):
                raise Refused(
                    "that_link_is_not_allowed_between_these_types",
                    f"A {new_type} cannot support a {parent_type}.",
                    "type",
                )
        wanted = nodes.clean_fields(new_type, fields)
        last = chain_end(tx.query, node_id)
        source = source_for(ctx.actor, reason, None, None, None, "reason")
        new_id, _made, event = nodes.make_node(
            tx, ctx, new_type, title,
            {**wanted, "predecessor_id": last, "placement_reason": reason, "placement_reason_source": source},
            op="add_successor", key=key, after={"command": command, "after_id": last},
        )  # fmt: skip
        return {"replayed": False, "node_id": new_id, "after_id": last}, [event]

    out = run.write(
        store, actor=actor, via=via, op="add_successor", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
    if out.get("ok") and out["result"].get(
        "replayed"
    ):  # a retry says which node the first call made, as the first answer did
        first = store.query(q.EVENT_BY_KEY, {"key": key})
        recorded = json.loads((first[0]["after_json"] if first else None) or "{}")
        out["result"] = {
            **out["result"],
            "node_id": (recorded.get("node") or {}).get("id"),
            "after_id": recorded.get("after_id"),
        }
    return out


def _without(props, *names):
    return {k: v for k, v in props.items() if k not in names}


def leave_chain(tx, ctx, node_id, props, *, archived_at=None):
    """The node lets go of its predecessor (archived too when `archived_at` is given) and the node behind it, if any, waits behind that
    predecessor instead: the chain closes up. The removed node lets go first, so `one_successor_per_node` holds at every statement.
    Returns `(predecessor id, {"id", "predecessor_id"} of the node that moved up or None)`."""
    predecessor = follows.predecessor_of(tx.query, node_id)
    behind = [r for r in tx.query(q.SUCCESSORS_OF, {"id": node_id}) if _is_node(r["labels"])]
    follows.end(tx, ctx, node_id)
    if archived_at is not None:
        tx.query(q.UPDATE_NODE, {"id": node_id, "props": {**props, "archived_at": archived_at}})
    moved = None
    if behind:
        moved = {"id": behind[0]["id"], "predecessor_id": predecessor}
        old = follows.end(tx, ctx, moved["id"]) or {}
        follows.put(
            tx, ctx, moved["id"], predecessor, reason=old.get("reason") or None, source=old.get("reason_source")
        )
    return predecessor, moved


def remove_in_tx(tx, ctx, node_id, props, *, key=None, command=None):
    """Take a waiting follow-up out of its chain: archived, its `predecessor_id` gone, the node behind it re-pointed at its predecessor.

    The one way a follow-up leaves its chain: `change_successor`'s remove and `archive_node` on a waiting node both come here. One event
    (`op` `change_successor`): before names the removed node and the one it waited behind, after the node that moved up (null when none did)."""
    at = ctx.clock()
    predecessor, moved = leave_chain(tx, ctx, node_id, props, archived_at=at)
    return append_event(
        tx, ctx, "change_successor", node_id=node_id, idempotency_key=key,
        before={"id": node_id, "predecessor_id": predecessor, "remove": True, "archived_at": at, "command": command},
        after=moved,
    )  # fmt: skip


def _changes(typ, props, fields, reason, actor, predecessor):
    """The node as it would be stored after this change, and the names that change (judged by the type's own rules)."""
    allowed = CHANGE_FIELDS[typ]
    wanted = {}
    for name, value in fields.items():
        if name not in allowed:
            raise Invalid("an_unknown_field_is_refused", f"'{name}' is not a field changed here.", f"fields.{name}")
        if name == "title":
            if not isinstance(value, str) or not value.strip():
                raise Invalid("a_title_is_not_empty", "A title cannot be empty.", "fields.title")
            wanted[name] = value.strip()
        else:
            wanted[name] = nodes._clean_value(typ, name, value)
    desired = {**props, **{k: v for k, v in wanted.items() if v is not None}}
    for name, value in wanted.items():
        if value is None:
            desired.pop(name, None)
    nodes._edit_rules(typ, {**desired, "predecessor_id": predecessor}, wanted, props["id"])
    if reason is not None:
        desired["placement_reason"] = reason
        desired["placement_reason_source"] = source_for(actor, reason, None, None, None, "reason")
    names = [
        k
        for k in (*wanted, *(("placement_reason", "placement_reason_source") if reason is not None else ()))
        if props.get(k) != desired.get(k)
    ]
    return desired, names


def change_successor(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Change a waiting follow-up's own fields or its reason, or (`remove: true`, alone) take it out of its chain."""
    key = record.check_body(body, ("node_id", "fields", "reason", "remove"))
    if via != "web" or actor != "person":
        raise Refused("changing_what_comes_next_is_the_persons", NOT_CHANGED, "node_id")
    node_id = record._required_text(body, "node_id")
    remove = body.get("remove") is True
    fields, reason = body.get("fields"), body.get("reason")
    if remove and (fields is not None or reason is not None):
        raise Refused("remove_alone", "Remove it, or change it, not both.", "remove")
    if not remove and fields is None and reason is None:
        raise Invalid("fields_are_needed", "Give the fields or the reason to change, or remove it.", "fields")
    if fields is not None and not isinstance(fields, dict):
        raise Invalid("a_value_has_the_wrong_type", "'fields' is an object.", "fields")
    if reason is not None:
        reason = _text(body, "reason", "a_reason_cannot_be_empty", "What comes next needs a reason in words.")
    command = {"node_id": node_id, "fields": fields, "reason": reason, "remove": remove}

    def work(tx, ctx, _seen):
        typ, props = record._node(tx, node_id)
        refusal = why_not_change(tx.query, node_id, props)
        if refusal is not None:
            raise refusal
        if remove:
            event = remove_in_tx(tx, ctx, node_id, props, key=key, command=command)
            return {"replayed": False, "node_id": node_id, "changed": True}, [event]
        predecessor = follows.predecessor_of(tx.query, node_id)
        desired, names = _changes(typ, props, fields or {}, reason, ctx.actor, predecessor)
        if not names:
            return {"replayed": False, "node_id": node_id, "changed": False}, []
        tx.query(q.UPDATE_NODE, {"id": node_id, "props": desired})
        if reason is not None:
            follows.put(
                tx, ctx, node_id, predecessor,
                reason=desired["placement_reason"], source=desired["placement_reason_source"],
            )  # fmt: skip
        event = append_event(
            tx, ctx, "change_successor", node_id=node_id, idempotency_key=key,
            before={"id": node_id, **{k: props.get(k) for k in names}, "command": command},
            after={k: desired.get(k) for k in names},
        )  # fmt: skip
        return {"replayed": False, "node_id": node_id, "changed": True}, [event]

    used = store.query(
        q.COMMAND_OF_KEY_FOLLOWUPS, {"key": key}
    )  # the command is on the event's before (its after is only what changed)
    if used and used[0]["op"] == "change_successor":
        stored = json.loads(used[0]["before_json"] or "{}").get("command")
        if stored != command:
            raise Refused(
                "this_key_was_used_for_another_command",
                "This key was already used for a different command. Use a new key for a new command.",
                "idempotency_key",
            )

    def same(_first):  # checked above against the event's before; the run compares the op
        return True

    return run.write(
        store, actor=actor, via=via, op="change_successor", idempotency_key=key, command=command, matches=same,
        work=work, now=now, connection=connection, centre=centre,
    )  # fmt: skip


# ---------------------------------------------------------------- undoing each
def _again():
    return Refused("this_was_changed_again_since", history.AGAIN, "event_id")


def _changed_since(tx, found, ids):
    """Has any of these nodes been changed by a later event that still stands?"""
    return bool(tx.query(q.LATER_CHANGES_ON_NODES, {"ids": [i for i in ids if i], "seq": found["seq"]}))


def check_reverse(tx, found):
    """Refuse (raise) what undoing this add, change or removal would refuse: what it made or touched changed since. Reads only. `tx` may be the store.

    Returns what the reversal needs: `(kind, before, after, the node's props)`."""
    after = json.loads(found["after_json"] or "null")
    before = json.loads(found["before_json"] or "null") or {}
    node_id = found["node_id"]
    rows = tx.query(q.NODE_BY_ID, {"id": node_id})
    props = rows[0]["props"] if rows else None
    if found["op"] == "add_successor":
        if (
            props is None
            or props.get("archived_at") is not None
            or follows.predecessor_of(tx.query, node_id) != (after or {}).get("after_id")
        ):
            raise _again()
        if chain_after(tx.query, node_id) or _changed_since(
            tx, found, [node_id]
        ):  # something waits behind it, or it changed: that first
            raise _again()
        return "add", before, after, props
    if before.get("remove"):
        if props is None or props.get("archived_at") is None or follows.predecessor_of(tx.query, node_id) is not None:
            raise _again()
        predecessor, moved = before.get("predecessor_id"), (after or {}).get("id")
        pred = tx.query(q.NODE_BY_ID, {"id": predecessor})
        if not pred or pred[0]["props"].get("archived_at") is not None:
            raise _again()
        waiting = [r["id"] for r in tx.query(q.SUCCESSORS_OF, {"id": predecessor}) if _is_node(r["labels"])]
        if waiting != ([moved] if moved else []) or _changed_since(tx, found, [node_id, predecessor, moved]):
            raise _again()
        return "remove", before, after, props
    if props is None or props.get("archived_at") is not None or _changed_since(tx, found, [node_id]):
        raise _again()
    if any(nodes._json_form(props.get(k)) != v for k, v in (after or {}).items()):
        raise _again()
    return "change", before, after, props


def reverse(tx, ctx, event_id, key):
    """Undo an add (archive what it made), a change (the old values back) or a removal (the node back between its neighbours): one compensating event."""
    found = tx.query(q.EVENT_FOR_REVERSAL, {"id": event_id})[0]
    kind, before, after, props = check_reverse(tx, found)
    node_id = found["node_id"]
    if kind == "add":  # nothing waits behind it (checked): archived and out of the chain, with this one event only
        tx.query(q.UPDATE_NODE, {"id": node_id, "props": {**props, "archived_at": ctx.clock()}})
        follows.end(tx, ctx, node_id)
    elif kind == "remove":
        predecessor, moved = before["predecessor_id"], (after or {}).get("id")
        if moved:  # the one that moved up goes back behind the node first, so the predecessor never has two successors
            follows.put(tx, ctx, moved, node_id)
        tx.query(q.UPDATE_NODE, {"id": node_id, "props": _without(props, "archived_at")})
        follows.put(tx, ctx, node_id, predecessor)
    else:
        typ = record._node(tx, node_id)[0]
        restored = {**props}
        for k in after or {}:
            if before.get(k) is None:
                restored.pop(k, None)
            elif k in CHANGE_FIELDS.get(typ, ()) and k != "title":
                restored[k] = nodes._clean_value(typ, k, before[k])
            else:
                restored[k] = before[k]
        tx.query(q.UPDATE_NODE, {"id": node_id, "props": restored})
    event = append_event(
        tx, ctx, "reverse_event", node_id=node_id, kind="undone", reverses=event_id, idempotency_key=key,
        after={"command": {"event_id": event_id}},
    )  # fmt: skip
    return [event]
