"""`note_shown`: what the app shows once is recorded on the server, so no device asks again (architecture AD-21, 8.2).

One call is one transaction. A call that sets something new writes one `changed` event (op `note_shown`); a call that sets
nothing new writes nothing. The day is the person's day (the day start), never the calendar date.
"""

from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, run
from intendora.ops.events import NothingMatched, append_event
from intendora.ops.record import check_body

WHATS = (
    "morning_strip", "date_question", "research_question", "review_listing", "revisit_question", "low_capacity_suggestion",
)  # fmt: skip
NAMES_NOTHING = ("morning_strip", "low_capacity_suggestion")
SETTING_OF = {
    "morning_strip": "morning_strip_shown_day",
    "low_capacity_suggestion": "low_capacity_suggestion_shown_day",
}
NODE_PROP_OF = {
    "date_question": "date_question_for",
    "research_question": "date_question_for",
    "review_listing": "date_review_listed_for",
}


def _targets(body, what):
    targets = body.get("targets")
    if what in NAMES_NOTHING:
        if targets:
            raise Invalid("this_note_names_no_targets", f"'{what}' names nothing: leave 'targets' out.", "targets")
        return []
    if not isinstance(targets, list) or not targets or not all(isinstance(t, str) and t.strip() for t in targets):
        raise Invalid("targets_are_needed", f"'{what}' needs 'targets': a list of ids.", "targets")
    return list(dict.fromkeys(targets))


def _date_of(typ, props, what, node_id):
    """The date a node's note is kept for: its target date (a Milestone or Goal) or its due date (a Step)."""
    if what == "research_question":
        if typ != "Step" or props.get("due_date") is None:
            raise Refused(
                "a_research_question_is_about_a_step_with_a_due_date", "Only a Step with a due date.", "targets"
            )
        return props["due_date"]
    key = "due_date" if typ == "Step" else "target_date" if typ in ("Milestone", "Goal") else None
    if key is None or props.get(key) is None:
        raise Refused("that_node_has_no_date_to_note", f"This square ({node_id}) has no date to ask about.", "targets")
    return props[key]


def note_shown(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: C901
    key = check_body(body, ("what", "targets"))
    what = body.get("what")
    if not isinstance(what, str) or what not in WHATS:
        raise Invalid("a_what_is_one_of_the_six", f"'what' is one of: {', '.join(WHATS)}.", "what")
    targets = _targets(body, what)
    command = {"what": what, "targets": targets}

    def work(tx, ctx, _seen):
        if ctx.actor != "person":
            raise Refused("only_the_person_notes_what_was_shown", "The page notes this, for the person.", "what")
        before, after, on = {}, {}, None  # what changed, and the node the event sits on
        if what in SETTING_OF:
            prop, today = SETTING_OF[what], ctx.today()
            rows = tx.query(q.GET_SETTINGS)
            current = (rows[0]["props"] if rows else {}).get(prop)
            if current is None or str(current)[:10] != today.isoformat():
                before[prop], after[prop] = current, today
                if not tx.query(q.NOTE_SHOWN_SETTING[prop], {"value": today})[0]["n"]:
                    raise NothingMatched("the Settings record was not found")
        elif what == "revisit_question":
            rows = tx.query(q.GET_SETTINGS)
            current = list((rows[0]["props"] if rows else {}).get("revisit_at_first_monthly") or [])
            left = [x for x in current if x not in targets]
            if left != current:
                before["revisit_at_first_monthly"], after["revisit_at_first_monthly"] = current, left
                if not tx.query(q.NOTE_SHOWN_SETTING["revisit_at_first_monthly"], {"value": left})[0]["n"]:
                    raise NothingMatched("the Settings record was not found")
        else:
            prop = NODE_PROP_OF[what]
            for node_id in targets:
                rows = tx.query(q.NODE_BY_ID, {"id": node_id})
                if not rows:
                    raise NotFound("no_such_node", f"There is no node '{node_id}'.", "targets")
                typ = next(t for t in ("Goal", "Milestone", "Quest", "Step", "Habit") if t in rows[0]["labels"])
                props = rows[0]["props"]
                wanted = _date_of(typ, props, what, node_id)
                if props.get(prop) is not None and str(props[prop])[:10] == str(wanted)[:10]:
                    continue
                if not tx.query(q.NOTE_SHOWN_NODE[prop], {"id": node_id, "value": wanted})[0]["n"]:
                    raise NothingMatched(f"node {node_id} was not found")
                before[node_id], after[node_id] = props.get(prop), wanted
                on = on or node_id
            if before:
                before, after = {prop: before}, {prop: after}
        if not after:
            return {"replayed": False, "changed": False}, []
        event = append_event(
            tx, ctx, "note_shown", node_id=on, on_settings=on is None, idempotency_key=key,
            before=before, after={"command": command, "set": after},
        )  # fmt: skip
        return {"replayed": False, "changed": True}, [event]

    return run.write(
        store, actor=actor, via=via, op="note_shown", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
