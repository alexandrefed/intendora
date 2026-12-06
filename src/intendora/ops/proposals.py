"""`propose` and `read_proposals`: what an AI suggests for one empty square waits for the person, in no square and no count.

A proposal is a `:Proposal` service record, never a `:Node`, with one `proposed` event on it. Confirming happens in the app only."""

import dataclasses
import json
import secrets

from intendora import gridfile
from intendora import model as m
from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, ids, run
from intendora.ops.events import NothingMatched, append_event, to_json
from intendora.ops.ids import _ALPHABET, event_id, idempotency_key
from intendora.ops.ids import event_id as event_id_
from intendora.ops.record import _fields

NODE_FIELDS = frozenset(set(m.COMMON_KEYS) - {"id", "type"}) | {k for keys in m.TYPE_KEYS.values() for k in keys}
STATUSES = (*m.PROPOSAL_STATUSES, "all")


def _new_id(prefix):
    return f"{prefix}-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))


def _text(value, path, rule, what):
    if not isinstance(value, str) or not value.strip():
        raise Invalid(rule, f"{what} is text that is not empty.", path)
    return value


def _decode(props):
    """One stored proposal as a door shows it: its JSON decoded, the keys that are not set left out."""
    out = {k: v for k, v in props.items() if k != "payload_json" and v is not None}
    out["payload"] = json.loads(props.get("payload_json") or "{}")
    return out


def _node_payload(item, i, base="nodes"):
    path = f"{base}[{i}]"
    if not isinstance(item, dict):
        raise Invalid("a_node_is_an_object", "Each node must be an object.", path)
    kind = item.get("type")
    if kind not in m.NODE_TYPES:
        raise Invalid("a_node_type_is_known", "A node is a Goal, Milestone, Quest, Step or Habit.", f"{path}.type")
    _text(item.get("title"), f"{path}.title", "a_node_needs_a_title", "A title")
    unknown = sorted(set(item) - NODE_FIELDS - {"type", "handle", "suggested_reason"})
    if unknown:
        raise Invalid(
            "a_field_is_one_the_file_knows", f"'{unknown[0]}' is not a field of a node.", f"{path}.{unknown[0]}"
        )
    reason = item.get("suggested_reason")
    if reason is not None:
        _text(reason, f"{path}.suggested_reason", "a_reason_cannot_be_empty", "A reason")
    return {k: v for k, v in item.items() if k not in ("handle", "suggested_reason")}


# ---------------------------------------------------------------- the event
def _proposed_event(tx, ctx, proposal, key=None):
    """One `proposed` event ON the proposal, with the next `seq`; the event of a service record, so not `append_event`. Returns its id."""
    seq = tx.query(q.NEXT_SEQ)[0]["seq"]
    at = ctx.clock()
    props = {
        "id": event_id(),
        "seq": seq,
        "kind": "proposed",
        "op": "propose",
        "at": at,
        "day": ctx.day(at),
        "actor": ctx.actor,
        "via": ctx.via,
        "idempotency_key": key or idempotency_key("ev"),
        "after_json": to_json({"proposal": proposal["id"], "batch_id": proposal["batch_id"], "kind": proposal["kind"]}),
    }
    if not tx.query(q.CREATE_EVENT_ON_PROPOSAL, {"target": proposal["id"], "props": props}):
        raise NothingMatched(f"the event of {proposal['id']} found nothing to attach to")
    return props["id"]


# ---------------------------------------------------------------- the two operations
SQUARE_FIELDS = ("parent_id", "position", "type", "title", "reason", "fields")


def _is_square_form(body):
    """A body for one empty square: it names a parent and carries neither a part (`session`) nor a question."""
    return body.get("session") is None and body.get("question") is None and "parent_id" in body


def _is_square(found, payload=None):
    """A stored proposal made for one empty square: no part, and a payload that names its parent."""
    payload = json.loads(found.get("payload_json") or "{}") if payload is None else payload
    return not found.get("session") and bool(payload.get("parent_id"))


def _square_proposal(tx, ctx, body):
    """One waiting proposal for one empty square outside the setup. Nothing is placed: the person keeps it, and the placement rules run then."""
    for name in body:
        if name not in SQUARE_FIELDS:
            raise Invalid("an_unknown_field_is_refused", f"'{name}' is not a field of a proposal for a square.", name)
    parent, place, fields = body.get("parent_id"), body.get("position"), body.get("fields") or {}
    _text(parent, "parent_id", "parent_id_is_an_id", "`parent_id`")
    problem = gridfile.position_problem(place, "position")
    if problem:
        raise Invalid(problem[1], problem[2], problem[0])
    if not isinstance(fields, dict):
        raise Invalid("a_value_has_the_wrong_type", "'fields' is an object.", "fields")
    payload = _node_payload({**fields, "type": body.get("type"), "title": body.get("title")}, 0, "square")
    reason = body.get("reason")
    if reason is not None:
        _text(reason, "reason", "a_reason_cannot_be_empty", "A reason")
    found = tx.query(q.NODE_BY_ID, {"id": parent})
    if not found:
        raise NotFound("no_such_node", f"There is no node '{parent}'.", "parent_id")
    parent_type = next((lab for lab in found[0]["labels"] if lab in m.NODE_TYPES), None)
    if parent_type not in m.SUPPORTS_PAIRS.get(payload["type"], ()):
        raise Invalid(
            "that_link_is_not_allowed_between_these_types",
            f"A {payload['type']} cannot support a {parent_type}.",
            "type",
        )
    props = {
        "id": _new_id("p"),
        "kind": "node",
        "payload_json": to_json({**payload, "parent_id": parent, "position": place}),
        "batch_id": _new_id("b"),
        "proposed_by": ctx.actor,
        "via": ctx.via,
        "created_at": ctx.clock().isoformat(),
        "status": "waiting",
    }
    if reason:
        props["suggested_reason"] = reason
    tx.query(q.CREATE_PROPOSAL, {"props": props})
    _proposed_event(tx, ctx, props)
    return {
        "ok": True,
        "result": {"batch_id": props["batch_id"], "proposals": [{k: props[k] for k in ("id", "kind", "status")}]},
    }


def propose(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Store what an AI suggests for one empty square (`parent_id`, `position`, `type`, `title`, `reason`, `fields`) as a waiting proposal with one `proposed` event; no square and no count moves."""
    del centre  # unused: the signature is fixed by its callers
    if not _is_square_form(body):
        raise Invalid(
            "a_proposal_names_a_square", "Propose for one empty square: say which Goal it is under.", "parent_id"
        )
    return run.service_write(
        store,
        actor=actor,
        via=via,
        connection=connection,
        work=lambda tx, ctx: _square_proposal(tx, ctx, body),
        now=now,
    )


def read_proposals(store, *, batch_id=None, status="waiting", actor, via, now=None, connection=None):
    """The proposals, oldest first: the waiting ones by default, one batch when `batch_id` names it, any status with `status: all`."""
    if status not in STATUSES:
        raise Invalid("a_status_is_one_the_proposals_have", f"A status is one of {', '.join(STATUSES)}.", "status")

    def work(query, _ctx):
        found = [r["props"] for r in query(q.LIST_PROPOSALS)]
        kept = [
            p
            for p in found
            if (batch_id is None or p.get("batch_id") == batch_id) and status in ("all", p.get("status"))
        ]
        return {"proposals": [_decode(p) for p in kept]}

    return run.read(store, actor=actor, via=via, work=work, now=now, connection=connection)


# ---------------------------------------------------------------- the person decides
DECISIONS = ("confirm", "edit", "reject")
# what a node needs before it can be made, by type: the field and the words the person is told ("This stays a draft until it has ...")
REQUIRED_TO_MAKE = {
    "Milestone": (("test_of_done", "a test of done"), ("target_date", "a date")),
    "Quest": (("result", "a result"),),
}


def _decided_event(tx, ctx, proposal_id, kind, key, command, extra=None):
    """One `proposal_confirmed` or `proposal_rejected` event ON the proposal, with the next `seq` and the call's key.
    `extra` is what undoing the decision needs (it rides in the event, never in the proposal)."""
    at = ctx.clock()
    props = {
        "id": event_id(), "seq": tx.query(q.NEXT_SEQ)[0]["seq"], "kind": kind, "op": "decide_proposal", "at": at,
        "day": ctx.day(at), "actor": ctx.actor, "via": ctx.via, "idempotency_key": key,
        "after_json": to_json({"command": command, "proposal": proposal_id, **(extra or {})}),
    }  # fmt: skip
    if not tx.query(q.CREATE_EVENT_ON_PROPOSAL, {"target": proposal_id, "props": props}):
        raise NothingMatched(f"the event of {proposal_id} found nothing to attach to")
    return props


def _edit_waiting(tx, ctx, found, fields, key, command):
    """`edit`: change what a waiting proposal will create. It stays waiting and writes no node."""
    from intendora.ops import nodes as nodes_mod

    payload = json.loads(found.get("payload_json") or "{}")
    allowed = (nodes_mod.editable_fields(payload.get("type")) - {"id", "type"}) | {
        "position"
    }  # the person may move it before keeping it
    for name in fields:
        if name not in allowed:
            raise Invalid(
                "an_unknown_field_is_refused", f"'{name}' is not a field this proposal carries.", f"fields.{name}"
            )
    after = dict(payload)
    for name, value in fields.items():
        if name == "position":
            problem = gridfile.position_problem(value, "fields.position")
            if problem:
                raise Invalid(problem[1], problem[2], problem[0])
        else:
            nodes_mod.clean_fields(payload["type"], {name: value}, title=True)  # the file's rules for the field
        after[name] = value
    tx.query(q.UPDATE_PROPOSAL, {"id": found["id"], "props": {"payload_json": to_json(after)}})
    at = ctx.clock()
    props = {
        "id": event_id(), "seq": tx.query(q.NEXT_SEQ)[0]["seq"], "kind": "changed", "op": "decide_proposal", "at": at,
        "day": ctx.day(at), "actor": ctx.actor, "via": ctx.via, "idempotency_key": key,
        "before_json": to_json({k: payload.get(k) for k in fields}),
        "after_json": to_json({"command": command, "proposal": found["id"], **{k: after[k] for k in fields}}),
    }  # fmt: skip
    if not tx.query(q.CREATE_EVENT_ON_PROPOSAL, {"target": found["id"], "props": props}):
        raise NothingMatched(f"the event of {found['id']} found nothing to attach to")
    return {"replayed": False, "proposal_id": found["id"], "status": "waiting", "undoable": True}, [props]


def _confirm_into_the_grid(tx, ctx, found, text, source, fields):
    """A confirmed proposal for one empty square makes its node and the node's SUPPORTS link, through the same code as `Add here`.

    Returns `(result id, events written)`. A node missing a field the proposal could not carry is refused with `This stays a draft until it has ...`.
    """
    from intendora.ops import links as links_mod
    from intendora.ops import nodes as nodes_mod

    payload = json.loads(found.get("payload_json") or "{}")
    parent_id = payload["parent_id"]
    seq0 = tx.query(q.GET_SEQ)[0]["seq"]
    typ = payload.get("type")
    wanted = {k: v for k, v in payload.items() if k not in ("type", "title", "position", "successor", "parent_id")}
    wanted.update(fields or {})
    clean = nodes_mod.clean_fields(typ, wanted)
    for name, words in REQUIRED_TO_MAKE.get(typ, ()):
        if name not in clean:
            raise Refused("this_stays_a_draft_until_it_is_whole", f"This stays a draft until it has {words}.", "fields")
    if typ == "Goal" and not (clean.get("test_of_done") or clean.get("ongoing")):
        raise Refused(
            "this_stays_a_draft_until_it_is_whole", "This stays a draft until it has a test of done.", "fields"
        )
    if typ == "Habit" and "minimum" not in clean:  # the store holds no Habit without one: it says so
        clean["minimum"] = m.NOT_YET_KNOWN
        clean["not_yet_known"] = ["minimum"]
    node_id, _props, _event = nodes_mod.make_node(
        tx, ctx, typ, payload["title"], clean, op="decide_proposal", after={"proposal": found["id"]}
    )
    tx.query(q.SET_AI_SUGGESTED, {"id": node_id})  # it came from an AI (the reward arc reads it)
    link = {"parent_id": parent_id, "reason": text, "reason_source": source}
    if payload.get("position") is not None:
        link["position"] = payload["position"]
    links_mod.check_for_door(tx, "SUPPORTS", node_id, parent_id, link)
    links_mod.put_link(tx, ctx, "SUPPORTS", node_id, parent_id, link, None, op="decide_proposal")
    rows = tx.query(q.EVENTS_SINCE_ANY_REOPEN, {"seq": seq0})
    return node_id, [{k: r[k] for k in ("id", "seq", "kind", "day", "node_id")} for r in rows]


@dataclasses.dataclass
class _Decision:
    """A decision on a proposal, once its shape has been checked."""

    key: str
    pid: str
    decision: str
    typed: object
    suggested: object
    fields: object
    command: dict


def _decision_request(body, actor, via):
    """Check who decides and the shape of the body; return the decision with the command that is recorded."""
    key = _fields(body, ("proposal_id", "decision", "reason", "use_suggested_reason", "fields"))
    if via != "web" or actor != "person":
        raise Refused(
            "deciding_a_proposal_happens_in_the_app", "Confirming or rejecting a proposal happens in the app, by the person.",
            "decision",
        )  # fmt: skip
    pid, decision = body.get("proposal_id"), body.get("decision")
    if not isinstance(pid, str) or not pid.strip():
        raise Invalid("proposal_id_is_needed", "'proposal_id' is needed, as text.", "proposal_id")
    if decision not in DECISIONS:
        raise Invalid("a_decision_is_confirm_or_reject", "The decision is confirm, edit or reject.", "decision")
    fields = body.get("fields")
    if fields is not None and (not isinstance(fields, dict) or not fields):
        raise Invalid("fields_are_a_list_of_names_and_values", "Say what to set on it.", "fields")
    if decision == "edit" and not fields:
        raise Invalid("an_edit_names_what_to_change", "Say which fields to change.", "fields")
    typed, suggested = _decision_reason(body, decision)
    command = {"proposal_id": pid, "decision": decision}
    if typed:
        command["reason"] = typed
    if suggested:
        command["use_suggested_reason"] = True
    if fields:
        command["fields"] = fields
    return _Decision(key, pid, decision, typed, suggested, fields, command)


def _decision_reason(body, decision):
    """The reason the person typed (or None) and whether they chose the suggested words; a confirmation needs exactly one."""
    reason, suggested = body.get("reason"), body.get("use_suggested_reason")
    if reason is not None and not isinstance(reason, str):
        raise Invalid("reason_is_text", "'reason' is text.", "reason")
    if suggested is not None and not isinstance(suggested, bool):
        raise Invalid(
            "use_suggested_reason_is_true_or_false", "'use_suggested_reason' is true or false.", "use_suggested_reason"
        )
    typed = reason.strip() if isinstance(reason, str) and reason.strip() else None
    if decision == "confirm":
        if suggested and typed:
            raise Invalid("one_reason_not_two", "Use the suggested words or type your own, not both.", "reason")
        if not suggested and typed is None:
            raise Invalid(
                "a_confirmation_needs_a_reason", "Say why, in your own words, or use the suggested ones.", "reason"
            )
    return typed, suggested


def _waiting_proposal(tx, pid):
    rows = tx.query(q.GET_PROPOSAL, {"id": pid})
    if not rows:
        raise NotFound("no_such_proposal", f"There is no proposal '{pid}'.", "proposal_id")
    found = rows[0]["props"]
    if found.get("status") != "waiting":
        raise Refused(
            "this_proposal_is_already_decided",
            f"This proposal is {found.get('status')}, so it cannot be decided now.",
            "proposal_id",
        )
    return found


def _reject_proposal(tx, ctx, d, at):
    patch = {"status": "rejected", "decided_at": at}
    if d.typed:
        patch["decision_reason"] = d.typed
    tx.query(q.UPDATE_PROPOSAL, {"id": d.pid, "props": patch})
    event = _decided_event(tx, ctx, d.pid, "proposal_rejected", d.key, d.command)
    return {"replayed": False, "proposal_id": d.pid, "status": "rejected", "undoable": True}, [event]


def _confirmed_words(found, d):
    """(the reason's words, where they came from); refuse a request for the suggested words when there are none."""
    text = found.get("suggested_reason") if d.suggested else d.typed
    if not isinstance(text, str) or not text.strip():
        raise Refused(
            "there_are_no_words_to_use", "This proposal came with no suggested words.", "use_suggested_reason"
        )
    return text, f"suggested:{found['proposed_by']}" if d.suggested else "person"


def _confirm_proposal(tx, ctx, found, d, at):
    text, source = _confirmed_words(found, d)
    result_id, made = _confirm_into_the_grid(tx, ctx, found, text, source, d.fields)
    tx.query(
        q.UPDATE_PROPOSAL,
        {
            "id": d.pid,
            "props": {
                "status": "confirmed",
                "decided_at": at,
                "result_id": result_id,
                "reason": text,
                "reason_source": source,
            },
        },
    )
    event = _decided_event(tx, ctx, d.pid, "proposal_confirmed", d.key, d.command, {"undo": {"made": result_id}})
    done = {"replayed": False, "proposal_id": d.pid, "status": "confirmed", "result_id": result_id, "undoable": True}
    return done, [event, *made]


def _decide_work(tx, ctx, d):
    found = _waiting_proposal(tx, d.pid)
    at = ctx.clock().isoformat()
    if d.decision == "edit":
        return _edit_waiting(tx, ctx, found, d.fields, d.key, d.command)
    if d.decision == "reject":
        return _reject_proposal(tx, ctx, d, at)
    return _confirm_proposal(tx, ctx, found, d, at)


def decide_proposal(store, body, *, actor, via, now=None, connection=None, centre=None):
    """The person confirms a waiting proposal with their own reason, or rejects it. Only in the app. Confirmed, it makes the node and its link."""
    d = _decision_request(body, actor, via)
    out = run.write(
        store, actor=actor, via=via, op="decide_proposal", idempotency_key=d.key, command=d.command,
        work=lambda tx, ctx, _before: _decide_work(tx, ctx, d), now=now, connection=connection, centre=centre,
    )  # fmt: skip
    if out.get("ok") and (out.get("result") or {}).get("undoable") and out["events"]:
        out["undo"] = {"operation": "reverse_event", "event_id": out["events"][0]["id"]}  # one undo for the decision
    return out


# ---------------------------------------------------------------- a yes in the chat
YES_FIELDS = ("type", "title", "parent_id", "reason", "yes", "fields", "position")
WAITS_FOR_THE_SETUP = "During the setup, confirm this in the app. A yes in the chat works once the setup is ready."


def setup_ready_at(tx):
    """The day the setup was finished (`Settings.setup_complete_on`), or None while it is not."""
    rows = tx.query("MATCH (s:Settings {key: 'settings'}) RETURN s.setup_complete_on AS at")
    return rows[0]["at"] if rows else None


def _yes_command(body):
    for name, rule, words in (
        ("title", "a_title_is_not_empty", "A title cannot be empty."),
        ("reason", "reason_is_needed", "A reason is needed: the person's own words on why."),
        ("yes", "the_persons_yes_is_quoted", "Quote the person's own yes, in their words."),
    ):
        if not isinstance(body.get(name), str) or not body[name].strip():
            raise Invalid(rule, words, name)
    typ = body.get("type")
    if not isinstance(typ, str) or typ not in m.NODE_TYPES:
        raise Invalid(
            "a_type_is_goal_milestone_quest_step_or_habit", "A node is a Goal, Milestone, Quest, Step or Habit.", "type"
        )
    if not isinstance(body.get("parent_id"), str) or not body["parent_id"].strip():
        raise Invalid("parent_id_is_needed", "Say which square it goes under: 'parent_id'.", "parent_id")
    fields = body.get("fields", {})
    if not isinstance(fields, dict):
        raise Invalid("a_value_has_the_wrong_type", "'fields' is an object.", "fields")
    position = body.get("position")
    if position is not None and (isinstance(position, bool) or not isinstance(position, int) or not 1 <= position <= 8):
        raise Invalid("a_position_is_1_to_8", "A position is a whole number from 1 to 8.", "position")
    return json.loads(to_json({"type": typ, "title": body["title"], "parent_id": body["parent_id"], "fields": fields,
                               "position": position, "reason": body["reason"], "yes": body["yes"].strip(),
                               "confirmed_in": "chat"}))  # fmt: skip


def apply_with_yes(store, body, *, actor, via, now=None, connection=None, centre=None):
    """After the setup, the person said yes in the chat to `Shall I add X under Y, because Z?`: the node and its SUPPORTS link are written at once.

    Recorded as the person's (the reason is theirs, `reason_source: person`), through the AI that asked (`via`), with the yes quoted on the one
    `apply_with_yes` event that holds the node and the link; `undo` reverses that event, taking both away. Refused while the setup is not ready."""
    from intendora.ops import links as links_mod
    from intendora.ops import nodes as nodes_mod

    key = _fields(body, YES_FIELDS)
    command = _yes_command(body)

    def work(tx, ctx, _seen):
        if setup_ready_at(tx) is None:
            raise Refused("a_yes_in_the_chat_waits_for_the_setup", WAITS_FOR_THE_SETUP, "yes")
        parent_id, position = command["parent_id"], command["position"]
        parent = tx.query(q.NODE_BY_ID, {"id": parent_id})
        if not parent:
            raise NotFound("no_such_node", f"There is no node '{parent_id}'.", "parent_id")
        if position is None:
            used = {r["position"] for r in tx.query(q.KEEP_USED_POSITIONS, {"parent": parent_id})}
            position = next((p for p in range(1, 9) if p not in used), None)
            if position is None:
                raise Refused(
                    "the_eight_positions_are_full", "Some of these belong under a new middle Goal.", "position"
                )
        wanted = nodes_mod.clean_fields(command["type"], command["fields"])
        node_id, props, _none = nodes_mod.make_node(
            tx, ctx, command["type"], command["title"], wanted, op="apply_with_yes", record=False
        )
        desired = {"parent_id": parent_id, "reason": command["reason"], "reason_source": "person", "position": position}
        links_mod.check_for_door(tx, "SUPPORTS", node_id, parent_id, desired)
        link_id = ids.link_id()
        link = {**desired, "id": link_id, "waiting": False, "created_at": ctx.clock(), "created_by": ctx.actor}
        if tx.query(q.CREATE_LINK["SUPPORTS"], {"from_id": node_id, "to_id": parent_id, "props": link})[0]["n"] != 1:
            raise NothingMatched(f"the nodes {node_id} and {parent_id} were not found")
        event = append_event(
            tx, ctx, "apply_with_yes", node_id=node_id, link_id=link_id, idempotency_key=key,
            after={"command": command, "node": props, "type": "SUPPORTS", "from": node_id, "to": parent_id,
                   "id": link_id, **desired},
        )  # fmt: skip
        return {"replayed": False, "node_id": node_id, "link_id": link_id}, [event]

    out = run.write(
        store, actor=actor, via=via, op="apply_with_yes", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
    if out.get("ok") and out.get("events"):
        out["undo"] = {
            "operation": "reverse_event",
            "event_id": out["events"][0]["id"],
        }  # one tap takes the node and its link away
    return out


def check_reverse_yes(tx, found):
    """Refuse what undoing a yes in the chat would refuse: the node already gone, or something now built under it. Reads only."""
    node = tx.query(q.NODE_BY_ID, {"id": found["node_id"]}) if found["node_id"] else []
    if not node or node[0]["props"].get("archived_at") is not None:
        raise Refused("this_was_changed_again_since", history_ops().AGAIN, "event_id")
    if tx.query(q.LIVE_SUPPORT_CHILDREN, {"id": found["node_id"]})[0]["n"]:
        raise Refused(
            "a_node_with_live_children_is_archived_after_them",
            "Something now supports this. Move or archive that first.",
            "event_id",
        )


def history_ops():
    from intendora.ops import history

    return history


def reverse_yes(tx, ctx, found, event_id, key):
    """Undo a yes in the chat: the node is archived and its link ended together (the way `archive_node` does), recorded as one `undone` event."""
    from intendora.ops import nodes as nodes_mod

    check_reverse_yes(tx, found)
    nodes_mod.archive_in_tx(tx, ctx, found["node_id"])
    return [
        append_event(
            tx, ctx, "reverse_event", node_id=found["node_id"], kind="undone", reverses=event_id,
            idempotency_key=key, after={"command": {"event_id": event_id}, "of": "apply_with_yes"},
        )
    ]  # fmt: skip


def check_reverse_decision(tx, event_id):
    """Refuse (raise) what undoing this decision would refuse: not the decision itself, the proposal gone, or its state changed since.
    Reads only; returns `(event record, what it recorded, the proposal's props, its undo notes)`. `tx` may be the store."""
    from intendora.ops import history

    rec = tx.query(q.EVENT_RECORD, {"id": event_id})[0]
    after = json.loads(rec["after_json"] or "{}")
    if (
        "command" not in after or "proposal" not in after
    ):  # one of the node's or link's own events: the decision is the one to undo
        raise Refused("that_kind_of_event_is_not_undone_here", "Undo the decision itself.", "event_id")
    found = tx.query(q.GET_PROPOSAL, {"id": after["proposal"]})
    if not found:
        raise NotFound("no_such_proposal", f"There is no proposal '{after['proposal']}'.", "event_id")
    current = found[0]["props"]
    undo = after.get("undo")
    if rec["kind"] == "proposal_confirmed" and (not undo or current.get("status") != "confirmed"):
        raise Refused("this_was_changed_again_since", history.AGAIN, "event_id")
    if rec["kind"] == "proposal_rejected" and current.get("status") != "rejected":
        raise Refused("this_was_changed_again_since", history.AGAIN, "event_id")
    return rec, after, current, undo


def reverse_decision(tx, ctx, event_id, key):
    """Undo one decision on a proposal: it waits again, and what the decision made goes with it (the node is archived, the link ended)."""
    from intendora.ops import history

    rec, after, current, undo = check_reverse_decision(tx, event_id)
    pid = after["proposal"]
    at = ctx.clock()
    if rec["kind"] == "proposal_confirmed":
        made = undo["made"]
        for kind in links_kinds():
            for row in tx.query(q.LIVE_LINKS_TOUCHING[kind], {"id": made}):
                history.end_links(tx, [row["props"]["id"]], at)
        tx.query(q.CONFIRM_SET_ARCHIVED, {"id": made, "at": at})
        tx.query(q.PROPOSAL_WAITS_AGAIN, {"id": pid})
    elif rec["kind"] == "proposal_rejected":
        tx.query(q.PROPOSAL_WAITS_AGAIN, {"id": pid})
    else:  # an edit: the payload takes its old values back
        before = json.loads(rec["before_json"] or "{}")
        payload = {**json.loads(current.get("payload_json") or "{}"), **before}
        for name in [k for k, v in before.items() if v is None]:
            payload.pop(name, None)
        tx.query(q.UPDATE_PROPOSAL, {"id": pid, "props": {"payload_json": to_json(payload)}})
    props = {
        "id": event_id_(), "seq": tx.query(q.NEXT_SEQ)[0]["seq"], "kind": "undone", "op": "reverse_event", "at": at,
        "day": ctx.day(at), "actor": ctx.actor, "via": ctx.via, "idempotency_key": key,
        "after_json": to_json({"command": {"event_id": event_id}, "proposal": pid}),
    }  # fmt: skip
    if not tx.query(q.CREATE_EVENT_ON_PROPOSAL, {"target": pid, "props": props}):
        raise NothingMatched(f"the event of {pid} found nothing to attach to")
    if tx.query(q.LINK_EVENT_TO_EVENT["REVERSES"], {"from_id": props["id"], "to_id": event_id})[0]["n"] != 1:
        raise NothingMatched(f"the event {event_id} was not found")
    return [props]


def links_kinds():
    return ("SUPPORTS", "REQUIRES", "BLOCKS")
