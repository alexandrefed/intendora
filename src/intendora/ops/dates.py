"""The two answers to what the app asks once about a passed date: `answer_date_question` and `answer_research`.

Only the person in the app answers. Each answer sets `date_question_for` (the date the question was asked for), so the page never asks again,
and writes one event, which `reverse_event` takes back: an `answer_date_question` is a `changed` event restoring its `before_json`; the
`done` of an `answer_research` also removes `decision_answer` and leaves `date_question_for` where it is.
"""

from datetime import date

from intendora import model as m
from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, run
from intendora.ops.events import NothingMatched, append_event
from intendora.ops.record import _node, _required_text, _text, check_body

DATE_ANSWERS = ("change_plan", "redate", "shrink", "drop", "rethink")
RESEARCH_ANSWERS = ("yes", "no")
OP_DATE, OP_RESEARCH = "answer_date_question", "answer_research"


def _only_the_person(actor, via, what):
    if via != "web" or actor != "person":
        raise Refused("this_answer_is_the_persons", f"Answering {what} happens in the app, by the person.", "answer")


def _day(value):
    return str(value)[:10]


def _put(tx, node_id, props):
    if not tx.query(q.UPDATE_NODE, {"id": node_id, "props": props}):
        raise NothingMatched(f"node {node_id} was not found")


def _answered_for(tx, node_id, asked_for):
    """Has this date's question been answered, and the answer not taken back? Read from the answer events of the node: `date_question_for` only says it was asked."""
    import json

    for row in tx.query(q.DATE_ANSWERS_OF_NODE, {"id": node_id}):
        if row["reversed_by"] is not None:
            continue
        try:
            given = (json.loads(row["after_json"] or "{}").get("set") or {}).get("date_question_for")
        except ValueError:
            continue
        if given is not None and _day(given) == _day(asked_for):
            return True
    return False


def answer_date_question(store, body, *, actor, via, now=None, connection=None, centre=None):
    key = check_body(body, ("node_id", "answer", "reason", "date"))
    _only_the_person(actor, via, "a date question")
    node_id = _required_text(body, "node_id")
    answer = body.get("answer")
    if not isinstance(answer, str) or answer not in DATE_ANSWERS:
        raise Invalid(
            "an_answer_is_change_plan_redate_shrink_drop_or_rethink",
            f"An answer is one of {', '.join(DATE_ANSWERS)}.",
            "answer",
        )
    reason, new_date = _text(body, "reason"), body.get("date")
    reason = reason.strip() if reason is not None else None
    if answer == "redate":
        if not reason:
            raise Invalid("a_redate_needs_a_reason", "Say why the date moves.", "reason")
        try:
            moved = date.fromisoformat(new_date) if isinstance(new_date, str) and len(new_date) == 10 else None
        except ValueError:
            moved = None
        if moved is None:
            raise Invalid("a_redate_needs_a_date", "Give the new date as YYYY-MM-DD.", "date")
    elif new_date is not None:
        raise Invalid("only_a_redate_has_a_date", "Only a redate carries a date.", "date")
    command = {"node_id": node_id, "answer": answer, "reason": reason, "date": new_date}

    def work(tx, ctx, _before):
        typ, props = _node(tx, node_id)
        if typ not in ("Goal", "Milestone") or props.get("target_date") is None or props.get("archived_at") is not None:
            raise Refused("that_node_has_no_date_to_ask_about", "This square has no date to ask about.", "node_id")
        if answer == "rethink" and props.get("role") != "centre":
            raise Refused("rethink_is_for_the_centre_goal_only", "Rethink is for the centre Goal only.", "answer")
        asked_for = props["target_date"]
        if _answered_for(tx, node_id, asked_for):
            raise Refused(
                "this_question_is_already_answered_for_this_date", "This date was already answered.", "node_id"
            )
        at = ctx.clock()
        changes = {"date_question_for": asked_for}
        if answer == "redate":
            changes["target_date"] = moved
        elif answer == "drop":
            changes["archived_at"] = at
        undo_to = {k: props.get(k) for k in changes}
        _put(tx, node_id, {**props, **changes})
        event = append_event(
            tx, ctx, OP_DATE, node_id=node_id, kind="changed", idempotency_key=key, note=reason, at=at,
            before=undo_to or None, after={"command": command, "set": changes},
        )  # fmt: skip
        return {"replayed": False, "node_id": node_id, "answer": answer}, [event]

    return run.write(
        store, actor=actor, via=via, op=OP_DATE, idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


def answer_research(store, body, *, actor, via, now=None, connection=None, centre=None):
    key = check_body(body, ("node_id", "answer", "note"))
    _only_the_person(actor, via, "a research question")
    node_id = _required_text(body, "node_id")
    answer, note = body.get("answer"), _text(body, "note")
    if not isinstance(answer, str) or answer not in RESEARCH_ANSWERS:
        raise Invalid("an_answer_is_yes_or_no", "The answer is yes or no.", "answer")
    command = {"node_id": node_id, "answer": answer}

    def work(tx, ctx, _before):
        typ, props = _node(tx, node_id)
        if typ != "Step" or not props.get("decision"):
            raise Refused("not_a_research_step", "This is not a step with a decision to make.", "node_id")
        if props.get("due_date") is None or props.get("archived_at") is not None:
            raise Refused(
                "a_research_question_is_about_a_step_with_a_due_date", "Only a Step with a due date.", "node_id"
            )
        if props.get("decision_answer") is not None:
            raise Refused("this_research_step_is_already_answered", "This Step already has its answer.", "node_id")
        _put(tx, node_id, {**props, "decision_answer": answer, "date_question_for": props["due_date"]})
        event = append_event(
            tx, ctx, OP_RESEARCH, node_id=node_id, kind="done", idempotency_key=key, note=note,
            after={"command": command, "set": {"decision_answer": answer, "date_question_for": props["due_date"]}},
        )  # fmt: skip
        return {"replayed": False, "node_id": node_id, "answer": answer}, [event]

    return run.write(
        store, actor=actor, via=via, op=OP_RESEARCH, idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


def restore_answer(tx, found):
    """Take back an answer of this module on its node (called by `reverse_event`): a `changed` event puts back its `before_json`; the `done`
    of `answer_research` removes `decision_answer` and keeps `date_question_for`."""
    import json
    from datetime import datetime

    rows = tx.query(q.NODE_BY_ID, {"id": found["node_id"]})
    if not rows:
        raise NotFound("no_such_node", f"There is no node '{found['node_id']}'.", "event_id")
    props = dict(rows[0]["props"])
    if found["op"] == OP_RESEARCH:
        props.pop("decision_answer", None)
    else:
        for name, value in (json.loads(found["before_json"] or "{}") or {}).items():
            if value is None:
                props.pop(name, None)
            elif name == "archived_at":
                props[name] = datetime.fromisoformat(value)
            elif name in m.DATE_KEYS:
                props[name] = date.fromisoformat(str(value)[:10])
            else:
                props[name] = value  # a word such as `date_precision`
    _put(tx, found["node_id"], props)


OPERATIONS = {OP_DATE: answer_date_question, OP_RESEARCH: answer_research}
