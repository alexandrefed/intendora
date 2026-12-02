"""`propose` and `read_proposals`: what an AI suggests waits for the person, in no square and no count (slice 5c4; Story 4.4; architecture 8.2, 8.3).

A proposal is a `:Proposal` service record, never a `:Node` (AD-8). One call makes one batch: a record for each node and each link, and one
`proposed` event on each record, in one transaction. A link names its two ends by a handle of the same call, a stored node id or `proposal:<id>`;
a handle is stored as `proposal:<id>` and the link `depends_on` that proposal. Confirming happens in the app only.
"""

import dataclasses
import json
import secrets
from datetime import timedelta

from intendora import content, gridfile
from intendora import model as m
from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, run
from intendora.ops import setup_position as position
from intendora.ops.events import NothingMatched, to_json
from intendora.ops.ids import _ALPHABET, event_id, idempotency_key
from intendora.ops.ids import event_id as event_id_
from intendora.ops.record import _fields
from intendora.ops.setup_write import _index, _is_ai, _session_key, _session_of, _settings, _write_draft

WAITS_FOR_SESSION_4 = "session_4"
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


# ---------------------------------------------------------------- the checks before the write
def check_question(tx, ctx, body, ai, kinds=("save_and_propose",)):
    """The question's own rules; returns `(session, question, scope)`. `kinds` are the answer kinds that may be proposed for."""
    script = content.load_script()
    qid = body.get("question")
    index = _index(script)
    if qid not in index:
        raise NotFound("no_such_question", f"There is no question '{qid}'.", "question")
    owner, question, _ = index[qid]
    named = _session_of(script, body["session"]) if body.get("session") is not None else None
    session = named or owner or script["sessions"][0]
    asked_also = qid in ((session.get("asks_also") or {}).get("questions") or [])
    if owner is not None and not asked_also and owner["id"] != session["id"]:
        raise Invalid(
            "a_question_belongs_to_its_session",
            f"Question {qid} belongs to the part '{owner['id']}', not '{session['id']}'.",
            "session",
            f"Send session {owner['id']}.",
        )
    scope = body.get("scope") or "centre"
    if not isinstance(scope, str):
        raise Invalid("a_scope_is_text", "Say which goal: the centre goal, or one of the goals around it.", "scope")
    if not position.is_for_a_goal(session) and session.get("repeat") != "per_moment":
        scope = "centre"
    if position.is_for_a_goal(session):
        position.check_goal_scope(tx.query, scope)
    if question.get("ai") not in kinds:
        raise Refused(
            "an_ai_cannot_propose_here",
            f"{qid} takes the person's own words, so an AI proposes nothing for it.",
            "question",
            "Ask the person, and save what they say.",
        )
    reads_why = True if ctx.settings.get("ai_reads_why") is None else bool(ctx.settings.get("ai_reads_why"))
    if ai and not reads_why and qid in content.private_questions(script):
        raise Refused(
            "this_answer_is_kept_from_ais",
            "The person keeps the answers to this question from AIs.",
            "question",
            "The person writes it in the app.",
        )
    if (
        question.get("brainstorm_first")
        and tx.query(q.PERSON_DRAFTS_OF_QUESTION_SCOPE, {"question": qid, "scope": scope})[0]["n"] == 0
    ):
        raise Refused(
            "the_person_answers_first",
            f"The person answers {qid} in their own words before an AI proposes anything for it.",
            "question",
            "Ask the person for their own list first, and save it as they say it.",
        )
    return session, question, scope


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


def _handles(nodes):
    handles = {}
    for i, item in enumerate(nodes):
        handle = item.get("handle") if isinstance(item, dict) else None
        if handle is None:
            continue
        _text(handle, f"nodes[{i}].handle", "a_handle_is_text", "A handle")
        if handle in handles:
            raise Invalid("a_handle_is_used_once", f"The handle '{handle}' is used twice.", f"nodes[{i}].handle")
        handles[handle] = i
    return handles


class _Ends:
    """What a link's end names: a handle of this call, a proposal of an earlier call or a stored node."""

    def __init__(self, tx, handles, proposal_ids, payloads):
        self.tx, self.handles, self.proposal_ids, self.payloads = tx, handles, proposal_ids, payloads

    def resolve(self, ref, path):
        """`(reference as stored, node type, proposal id or None)`."""
        if not isinstance(ref, str) or not ref:
            raise Invalid("a_link_must_name_a_known_node", "A link end names a node, a handle or a proposal.", path)
        if ref in self.handles:
            i = self.handles[ref]
            return f"proposal:{self.proposal_ids[i]}", self.payloads[i]["type"], self.proposal_ids[i]
        if ref.startswith("proposal:"):
            rows = self.tx.query(q.GET_PROPOSAL, {"id": ref[len("proposal:") :]})
            props = rows[0]["props"] if rows else None
            if props is None or props.get("kind") != "node" or props.get("status") not in ("waiting", "confirmed"):
                raise Invalid(
                    "a_link_must_name_a_known_node", f"'{ref}' is not a proposed node that can still be used.", path
                )
            return ref, json.loads(props["payload_json"]).get("type"), props["id"]
        found = self.tx.query(q.NODE_BY_ID, {"id": ref})
        if not found:
            raise Invalid("a_link_must_name_a_known_node", f"There is no node or handle '{ref}'.", path)
        labels = [lab for lab in found[0]["labels"] if lab in m.NODE_TYPES]
        return ref, labels[0] if labels else None, None


def _link_payload(tx, ends, item, i, taken):
    path = f"links[{i}]"
    if not isinstance(item, dict):
        raise Invalid("a_link_is_an_object", "Each link must be an object.", path)
    kind = item.get("type")
    if kind not in m.LINK_TYPES:
        raise Invalid("a_link_type_is_known", "A link is SUPPORTS, REQUIRES, BLOCKS or STEP_OF.", f"{path}.type")
    unknown = sorted(set(item) - {"type", "from", "to", "position", "suggested_reason"})
    if unknown:
        raise Invalid(
            "a_field_is_one_the_file_knows", f"'{unknown[0]}' is not a field of a link.", f"{path}.{unknown[0]}"
        )
    source, source_type, source_proposal = ends.resolve(item.get("from"), f"{path}.from")
    target, target_type, target_proposal = ends.resolve(item.get("to"), f"{path}.to")
    if source == target:
        raise Invalid("a_link_cannot_join_a_node_to_itself", "A link needs two different nodes.", path)
    if kind == "SUPPORTS" and target_type not in m.SUPPORTS_PAIRS.get(source_type, ()):
        raise Invalid(
            "that_link_is_not_allowed_between_these_types", f"A {source_type} cannot support a {target_type}.", path
        )
    reason = item.get("suggested_reason")
    if reason is not None:
        _text(reason, f"{path}.suggested_reason", "a_reason_cannot_be_empty", "A reason")
    payload = {"type": kind, "from": source, "to": target}
    place = item.get("position")
    if place is not None:
        if kind != "SUPPORTS":
            raise Invalid(
                "only_a_supports_link_has_a_position", "Only a SUPPORTS link has a position.", f"{path}.position"
            )
        problem = gridfile.position_problem(place, f"{path}.position")
        if problem:
            raise Invalid(problem[1], problem[2], problem[0])
        if (target, place) in taken or (
            target_proposal is None
            and tx.query(q.LIVE_CHILDREN_AT_POSITION, {"parent": target, "position": place, "child": ""})[0]["n"]
        ):
            raise Invalid(
                "one_node_per_position_under_a_parent",
                f"Position {place} is already used under this parent.",
                f"{path}.position",
            )
        taken.add((target, place))
        payload["position"] = place
    return payload, reason, sorted({p for p in (source_proposal, target_proposal) if p})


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


def propose(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: ARG001
    """Store what an AI suggests as waiting proposals of one batch, with one `proposed` event each; no square and no count moves.
    The square form (`parent_id`, `position`, `type`, `title`, `reason`, `fields`) needs no part and no question and waits the same way."""
    ai = _is_ai(actor, via)

    def work(tx, ctx):
        if _is_square_form(body):
            return _square_proposal(tx, ctx, body)
        nodes, links = body.get("nodes") or [], body.get("links") or []
        if not isinstance(nodes, list) or not isinstance(links, list):
            raise Invalid("nodes_and_links_are_lists", "The proposed squares and links come as lists.", "nodes")
        session, question, scope = check_question(tx, ctx, body, ai)
        if not nodes and not links:
            raise Invalid("a_proposal_names_something", "Propose at least one node or one link.", "nodes")
        waits = question["id"] in m.SESSION_3_CANDIDATE_QUESTIONS
        if waits and links:
            raise Invalid(
                "a_candidate_of_session_3_has_no_link",
                "A candidate from Session 3 is a node alone: the related goals it would support are not kept yet.",
                "links",
                "Propose the node and leave the links out.",
            )
        handles = _handles(nodes)
        payloads = [_node_payload(item, i) for i, item in enumerate(nodes)]
        proposal_ids = [_new_id("p") for _ in nodes]
        batch = _new_id("b")
        stamp = ctx.clock().isoformat()
        common = {"batch_id": batch, "proposed_by": ctx.actor, "via": ctx.via, "created_at": stamp, "status": "waiting"}
        common |= {"session": str(session["id"]), "scope": scope, "question": question["id"]}
        made = []
        for i, item in enumerate(nodes):
            props = {"id": proposal_ids[i], "kind": "node", "payload_json": to_json(payloads[i]), **common}
            if item.get("suggested_reason"):
                props["suggested_reason"] = item["suggested_reason"]
            if waits:
                props["waits_for"] = WAITS_FOR_SESSION_4
            made.append(props)
        ends, taken = _Ends(tx, handles, proposal_ids, payloads), set()
        for i, item in enumerate(links):
            payload, reason, depends = _link_payload(tx, ends, item, i, taken)
            props = {"id": _new_id("p"), "kind": "link", "payload_json": to_json(payload), **common}
            if reason:
                props["suggested_reason"] = reason
            if depends:
                props["depends_on"] = depends
            made.append(props)
        for n, props in enumerate(made):
            props["created_at"] = (
                ctx.clock() + timedelta(microseconds=n)
            ).isoformat()  # oldest first is the order they were made in
            tx.query(q.CREATE_PROPOSAL, {"props": props})
            _proposed_event(tx, ctx, props)
        listed = [
            {k: v for k, v in p.items() if k in ("id", "kind", "status", "waits_for", "depends_on")} for p in made
        ]
        return {"ok": True, "result": {"batch_id": batch, "proposals": listed}}

    return run.service_write(store, actor=actor, via=via, connection=connection, work=work, now=now)


def read_proposals(
    store, *, batch_id=None, status="waiting", session=None, question=None, actor, via, now=None, connection=None
):
    """The proposals, oldest first: the waiting ones by default, one batch when `batch_id` names it, any status with `status: all`.
    `session` and `question` keep only the proposals made for that part and that question."""
    if status not in STATUSES:
        raise Invalid("a_status_is_one_the_proposals_have", f"A status is one of {', '.join(STATUSES)}.", "status")

    def work(query, ctx):  # noqa: ARG001
        found = [r["props"] for r in query(q.LIST_PROPOSALS)]
        kept = [
            p
            for p in found
            if (batch_id is None or p.get("batch_id") == batch_id)
            and status in ("all", p.get("status"))
            and (session is None or p.get("session") == str(session))
            and (question is None or p.get("question") == str(question))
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


def _confirmed_as_draft(tx, ctx, found, session, question, reason, source):
    """The draft of the proposal's session that a confirmed proposal becomes, written through the path every draft takes; returns its key.
    Nothing reaches the grid until Keep. Only `reason_source` and the reason tell it from one the person typed."""
    scope = found.get("scope") or "centre"
    draft_key = f"{scope}|{question['id']}|{found['id']}"
    value = json.loads(found.get("payload_json") or "{}")
    _write_draft(tx, ctx, session, question, draft_key, (scope, found["id"]), "value", value, 0, ctx.actor, ctx.via)
    tx.query(
        q.UPDATE_DRAFT,
        {"key": draft_key, "props": {"reason": reason, "reason_source": source, "proposal_id": found["id"]}},
    )
    return draft_key


def _edit_waiting(tx, ctx, found, fields, key, command):
    """`edit`: change what a waiting proposal will create. It stays waiting and writes no node."""
    from intendora.ops import nodes as nodes_mod

    payload = json.loads(found.get("payload_json") or "{}")
    square = _is_square(found, payload)
    if "from" in payload:  # a link proposal carries its place; its words are the person's at confirming
        allowed = {"position"}
    else:
        allowed = nodes_mod.editable_fields(payload.get("type")) - {"id", "type"}
        if square:
            allowed = allowed | {
                "position"
            }  # a square proposal still names its square, and the person may move it before keeping it
    for name in fields:
        if name not in allowed:
            raise Invalid(
                "an_unknown_field_is_refused", f"'{name}' is not a field this proposal carries.", f"fields.{name}"
            )
    after = dict(payload)
    for name, value in fields.items():
        if "from" in payload or (square and name == "position"):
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


def _confirm_into_the_grid(tx, ctx, found, text, source, fields, parent_id):  # noqa: C901
    """Outside a session a confirmed proposal makes what it proposes: the node, or the link between the nodes it names.

    Returns `(result_id, events written)`, made through the same node and link code as any other write (`nodes.make_node`, `links.put_link`).
    A node missing a field the block could not carry is refused with `This stays a draft until it has ...`; a candidate that waits for the
    related Goals (`waits_for`) needs the parent the person chose and gets its link to it.
    """
    from intendora.ops import links as links_mod
    from intendora.ops import nodes as nodes_mod

    payload = json.loads(found.get("payload_json") or "{}")
    square = _is_square(
        found, payload
    )  # made for one empty square: it names its parent and position, and is kept through the same placement check as `Add here`
    if square:
        parent_id = payload["parent_id"]
    seq0 = tx.query(q.GET_SEQ)[0]["seq"]

    def written(first=()):  # noqa: ARG001
        """Every event written since this decision began (the node's and the link's), as the write result lists them."""
        rows = tx.query(q.EVENTS_SINCE_10D, {"seq": seq0})
        return [{k: r[k] for k in ("id", "seq", "kind", "day", "node_id")} for r in rows]

    if "from" in payload:  # a link
        frm, to, kind = payload["from"], payload["to"], payload["type"]
        for end in (frm, to):
            if str(end).startswith(("proposal:", "draft:")):
                raise Refused(
                    "confirm_the_node_first", "Confirm the proposed node this link joins first.", "proposal_id"
                )
        desired = (
            {"parent_id": to, "reason": text, "reason_source": source}
            if kind == "SUPPORTS"
            else {"reason": text, "reason_source": source}
        )
        if payload.get("position") is not None and kind == "SUPPORTS":
            desired["position"] = payload["position"]
        if kind == "SUPPORTS":
            links_mod.check_for_door(tx, kind, frm, to, desired)
        links_mod.put_link(tx, ctx, kind, frm, to, desired, None, op="decide_proposal")
        link_id = tx.query(q.LIVE_LINK_OF_TYPE_10B1[kind], {"from_id": frm, "to_id": to})[0]["id"]
        return link_id, written()
    typ = payload.get("type")
    if found.get("waits_for") and not parent_id:
        raise Refused(
            "choose_the_parent_first", "Choose the goal this belongs under before confirming it.", "parent_id"
        )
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
    if (
        typ == "Habit" and "minimum" not in clean
    ):  # the store holds no Habit without one: it says so, as every unknown field does
        clean["minimum"] = m.NOT_YET_KNOWN
        clean["not_yet_known"] = ["minimum"]
    if found.get("waits_for") or square:
        parent = tx.query(q.NODE_BY_ID, {"id": parent_id})
        if not parent or "Goal" not in parent[0]["labels"]:
            raise Refused("the_parent_is_a_goal", "Choose a goal to put it under.", "parent_id")
    node_id, _props, _event = nodes_mod.make_node(
        tx, ctx, typ, payload["title"], clean, op="decide_proposal", after={"proposal": found["id"]}
    )
    tx.query(q.SET_AI_SUGGESTED, {"id": node_id})  # it came from an AI (decision 0016: the reward arc reads it)
    if found.get("waits_for") or square:
        used = {r["position"] for r in tx.query(q.KEEP_USED_POSITIONS, {"parent": parent_id})}
        place = payload.get("position") if square else next((p for p in range(1, 9) if p not in used), None)
        link = {"parent_id": parent_id, "reason": text, "reason_source": source}
        if place is not None:
            link["position"] = place
        links_mod.check_for_door(tx, "SUPPORTS", node_id, parent_id, link)
        # with no free place it waits, exactly as a node added with `waiting: true` does: the link is kept, no position
        links_mod.put_link(
            tx, ctx, "SUPPORTS", node_id, parent_id, link, None, op="decide_proposal", waiting=place is None
        )
    return node_id, written()


@dataclasses.dataclass
class _Decision:
    """A decision on a proposal, once its shape has been checked."""

    key: str
    pid: str
    decision: str
    typed: object
    suggested: object
    fields: object
    parent_id: object
    command: dict


def _decision_request(body, actor, via):
    """Check who decides and the shape of the body; return the decision with the command that is recorded."""
    key = _fields(body, ("proposal_id", "decision", "reason", "use_suggested_reason", "fields", "parent_id"))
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
    fields, parent_id = body.get("fields"), body.get("parent_id")
    if fields is not None and (not isinstance(fields, dict) or not fields):
        raise Invalid("fields_are_a_list_of_names_and_values", "Say what to set on it.", "fields")
    if parent_id is not None and (not isinstance(parent_id, str) or not parent_id.strip()):
        raise Invalid("parent_id_is_an_id", "Choose the goal this belongs under.", "parent_id")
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
    if parent_id:
        command["parent_id"] = parent_id
    return _Decision(key, pid, decision, typed, suggested, fields, parent_id, command)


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
    depended = []
    for row in tx.query(q.PROPOSALS_BUILT_ON, {"id": d.pid}):
        tx.query(q.UPDATE_PROPOSAL, {"id": row["props"]["id"], "props": {"status": "depends_on_rejected"}})
        depended.append(row["props"]["id"])
    event = _decided_event(tx, ctx, d.pid, "proposal_rejected", d.key, d.command, {"undo": {"depended": depended}})
    return {"replayed": False, "proposal_id": d.pid, "status": "rejected", "undoable": True}, [event]


def _confirmed_words(found, d):
    """(the reason's words, where they came from); refuse a request for the suggested words when there are none."""
    text = found.get("suggested_reason") if d.suggested else d.typed
    if not isinstance(text, str) or not text.strip():
        raise Refused(
            "there_are_no_words_to_use", "This proposal came with no suggested words.", "use_suggested_reason"
        )
    return text, f"suggested:{found['proposed_by']}" if d.suggested else "person"


def _confirm_where(tx, ctx, found, d, text, source):
    """Make what was confirmed: in the grid when it is for one empty square or its part is kept, else a draft of its part.
    Returns (result id, events made)."""
    if _is_square(found):  # made for one empty square, outside the setup: it is placed now, or refused like `Add here`
        return _confirm_into_the_grid(tx, ctx, found, text, source, d.fields, d.parent_id)
    script = content.load_script()
    session = _session_of(script, found.get("session"))
    kept = {str(k) for k in (_settings(tx) or {}).get("setup_kept") or []}
    if _session_key(session, found.get("scope") or "centre") in kept:
        return _confirm_into_the_grid(tx, ctx, found, text, source, d.fields, d.parent_id)
    question = _index(script)[found["question"]][1]
    return "draft:" + _confirmed_as_draft(tx, ctx, found, session, question, text, source), []


def _rewrite_dependents(tx, pid, result_id):
    """Every waiting proposal that named this one as `proposal:<id>` now names what it became. Returns their ids."""
    token = f"proposal:{pid}"
    rewrote = []
    for row in tx.query(q.LIST_PROPOSALS):
        other = row["props"]
        if other["id"] != pid and other.get("status") == "waiting" and token in (other.get("payload_json") or ""):
            payload = other["payload_json"].replace(token, result_id)
            tx.query(q.UPDATE_PROPOSAL, {"id": other["id"], "props": {"payload_json": payload}})
            rewrote.append(other["id"])
    return rewrote


def _confirm_proposal(tx, ctx, found, d, at):
    text, source = _confirmed_words(found, d)
    result_id, made = _confirm_where(tx, ctx, found, d, text, source)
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
    rewrote = _rewrite_dependents(tx, d.pid, result_id)
    outside = not result_id.startswith("draft:")
    extra = None
    if outside:
        kind = json.loads(found.get("payload_json") or "{}").get("from") and "link" or "node"
        extra = {"undo": {"made": result_id, "kind": kind, "rewrote": rewrote}}
    event = _decided_event(tx, ctx, d.pid, "proposal_confirmed", d.key, d.command, extra)
    done = {"replayed": False, "proposal_id": d.pid, "status": "confirmed", "result_id": result_id}
    if outside:
        done["undoable"] = True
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
    """The person confirms a waiting proposal with their own reason, or rejects it (Story 7.3). Only in the app.

    Confirmed during a part that is not yet kept, it becomes a draft of that part and never a node or a link; every waiting proposal
    that named it as `proposal:<id>` then names its `result_id`. Rejected, the proposals that build on it become `depends_on_rejected`."""
    d = _decision_request(body, actor, via)
    out = run.write(
        store, actor=actor, via=via, op="decide_proposal", idempotency_key=d.key, command=d.command,
        work=lambda tx, ctx, _before: _decide_work(tx, ctx, d), now=now, connection=connection, centre=centre,
    )  # fmt: skip
    if out.get("ok") and (out.get("result") or {}).get("undoable") and out["events"]:
        out["undo"] = {"operation": "reverse_event", "event_id": out["events"][0]["id"]}  # one undo for the decision
    return out


def check_reverse_decision(tx, event_id):
    """Refuse (raise) what undoing this decision would refuse: not the decision itself, the proposal gone, or its state changed since.
    Reads only; returns `(event record, what it recorded, the proposal's props, its undo notes)`. `tx` may be the store."""
    from intendora.ops import history

    rec = tx.query(q.EVENT_RECORD_10D, {"id": event_id})[0]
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
        if undo["kind"] == "link":
            history.end_links(tx, [made], at)
        else:
            for kind in links_kinds():
                for row in tx.query(q.LIVE_LINKS_TOUCHING_10B1[kind], {"id": made}):
                    history.end_links(tx, [row["props"]["id"]], at)
            tx.query(q.ARCHIVE_NODE_10B1, {"id": made, "at": at})
        for other_id in undo.get("rewrote", []):
            other = tx.query(q.GET_PROPOSAL, {"id": other_id})
            if other:
                text = other[0]["props"].get("payload_json") or ""
                tx.query(
                    q.UPDATE_PROPOSAL,
                    {"id": other_id, "props": {"payload_json": text.replace(made, f"proposal:{pid}")}},
                )
        tx.query(q.PROPOSAL_WAITS_AGAIN_10D, {"id": pid})
    elif rec["kind"] == "proposal_rejected":
        for other_id in (undo or {}).get("depended", []):
            tx.query(q.UPDATE_PROPOSAL, {"id": other_id, "props": {"status": "waiting"}})
        tx.query(q.PROPOSAL_WAITS_AGAIN_10D, {"id": pid})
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
