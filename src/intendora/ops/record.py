"""Recording what was done, and undoing it: `record_event`, `reverse_event` and `mark_delivered` (architecture 8.2, 8.4).

Each takes the body a door received, checks its shape, then runs as one write through `run.write`: one transaction that
checks the rules, writes the state and one event, and returns the patch. The caller's own key is the event's key (AD-5).
`actor` and `via` are the door's, never the body's.
"""

from datetime import timedelta

from intendora import model as m
from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, events, run

NEVER_BY_THE_CALLER = ("actor", "via", "at", "day", "seq", "connection", "about_day")
RECORD_KINDS = ("done", "skipped", "planned_today", "extra")
REVERSIBLE = ("done", "skipped", "planned_today", "extra", "delivered", "acknowledged", "low_capacity")


def _fields(body, allowed):
    """Check who-and-when is not in the body, that every field is known, and return the idempotency key."""
    for name in NEVER_BY_THE_CALLER:
        if name in body:
            raise Invalid(
                "the_caller_never_sets_who_or_when",
                f"'{name}' is set by the service, not by the caller. Remove it.",
                name,
            )
    for name in body:
        if name != "idempotency_key" and name not in allowed:
            raise Invalid("an_unknown_field_is_refused", f"'{name}' is not a field of this command.", name)
    key = body.get("idempotency_key")
    if not isinstance(key, str) or not key.strip():
        raise Invalid(
            "a_command_needs_an_idempotency_key",
            "Send an idempotency_key: a new one for each command, the same one when you retry it.",
            "idempotency_key",
        )
    return key


def _text(body, name):
    value = body.get(name)
    if value is not None and not isinstance(value, str):
        raise Invalid(f"{name}_is_text", f"'{name}' is text.", name)
    return value


def _required_text(body, name):
    value = body.get(name)
    if not isinstance(value, str) or not value.strip():
        raise Invalid(f"{name}_is_needed", f"'{name}' is needed, as text.", name)
    return value


def _node(tx, node_id):
    rows = tx.query(q.NODE_BY_ID, {"id": node_id})
    if not rows:
        raise NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id")
    typ = next((t for t in m.NODE_TYPES if t in rows[0]["labels"]), None)
    return typ, rows[0]["props"]


check_body = _fields  # the shape check every write shares: no who or when, no unknown field, a key


def _state_for(tx, ctx, before, node_id, day=None):
    """A node's state for the rules: its square's when it has one, else computed by the day's own rules (None: waiting)."""
    from intendora.ops import day as day_mod

    on_grid = next((n for n in before["nodes"] if n["node_id"] == node_id), None)
    return on_grid or day_mod.node_state_of(tx.query, ctx, day or ctx.today(), node_id)


# ---------------------------------------------------------------- record_event
def record_event(store, body, *, actor, via, now=None, connection=None, centre=None):
    key = _fields(body, ("kind", "node_id", "time_slot", "note", "evidence", "done_yesterday"))
    late = body.get("done_yesterday", False)
    if not isinstance(late, bool):
        raise Invalid("done_yesterday_is_true_or_false", "done_yesterday is true or false.", "done_yesterday")
    kind = body.get("kind")
    if not isinstance(kind, str) or kind not in RECORD_KINDS:
        raise Invalid(
            "a_kind_is_done_skipped_planned_today_or_extra",
            "A kind is one of done, skipped, planned_today or extra.",
            "kind",
        )
    node_id = _required_text(body, "node_id")
    slot, note, evidence = _text(body, "time_slot"), _text(body, "note"), _text(body, "evidence")
    if slot is not None and kind not in ("done", "skipped"):
        raise Invalid("a_time_slot_goes_with_done_or_skipped", "A time slot is for a Done or a skip.", "time_slot")
    command = {"node_id": node_id, "kind": kind, "time_slot": slot, "done_yesterday": late}

    def work(tx, ctx, before):
        on_day = None  # the day the rules look at: today, or yesterday for a Done yesterday
        if late:
            if kind != "done":
                raise Invalid("done_yesterday_is_only_for_done", "Only a Done can be recorded for yesterday.", "kind")
            if (ctx.via or "").startswith("ai:"):
                raise Refused(
                    "nothing_is_recorded_for_an_earlier_day_through_an_ai",
                    "Nothing is recorded for an earlier day through an AI. Use the app or the command line.",
                    "done_yesterday",
                )
            from intendora.ops import day as day_mod

            on_day = ctx.today() - timedelta(days=1)
            before = day_mod.project(tx.query, ctx, on_day)  # yesterday's targets, not today's
        typ, props = _node(tx, node_id)
        if typ not in ("Quest", "Step", "Habit"):
            raise Invalid(
                "events_are_for_quests_steps_and_habits",
                "Only a Quest, a Step or a Habit takes Done, skip, plan for today or extra.",
                "node_id",
            )
        parked = Refused(
            "a_parked_or_archived_node_takes_no_events",
            "This square is parked or archived, so it takes no events.",
            "node_id",
        )
        if props.get("archived_at") is not None:
            raise parked
        explicit_step, rules_id = None, node_id
        if typ == "Step":
            quest_rows = tx.query(q.STEP_QUEST, {"id": node_id})
            if quest_rows:  # a Quest's own Step: judged through its Quest, like a Done sent for the Quest
                explicit_step, rules_id, typ = node_id, quest_rows[0]["quest"], "Quest"
        state = _state_for(tx, ctx, before, rules_id, on_day)
        if state is None:
            raise Refused(
                "a_node_waiting_for_its_turn_takes_no_events",
                "This node is waiting for its turn, so it takes no events yet.",
                "node_id",
            )
        if explicit_step is not None:
            if kind in ("planned_today", "extra"):
                explicit_step = None
            elif state["next_step"] is None or state["next_step"]["node_id"] != explicit_step:
                raise Refused(
                    "a_quest_takes_its_steps_in_order",
                    "Take this Quest's Steps in order: finish the first open Step first.",
                    "node_id",
                )
        if state["state"] == "parked":
            raise parked
        if typ == "Habit" and kind == "skipped" and slot is None:
            raise Invalid(
                "a_habit_skips_a_time_slot", "A Habit is skipped one time slot at a time. Name the slot.", "time_slot"
            )
        if slot is not None and slot not in [s["name"] for s in state["time_slots"]]:
            raise Refused(
                "that_time_slot_is_not_scheduled_today",
                f"'{slot}' is not one of this square's time slots today.",
                "time_slot",
            )
        if late and state["target"] == 0:
            raise Refused(
                "done_yesterday_needs_a_target_yesterday",
                "This square had nothing due yesterday, so a Done cannot be recorded for yesterday.",
                "node_id",
            )
        if kind == "planned_today":
            if state["target"] > 0:
                raise Refused("it_is_already_planned_today", "This square is already planned for today.", "kind")
        elif kind in ("done", "skipped") and state["target"] == 0:
            raise Refused(
                "a_resting_square_needs_plan_for_today_or_do_it_anyway",
                "This square is resting today. Plan it for today, or do it anyway.",
                "kind",
            )
        on = rules_id
        if typ == "Step" and kind == "done" and state["done_today"] >= 1:
            raise Refused(
                "a_step_is_done_once", "This Step is already done. Undo the last Done to change it.", "node_id"
            )
        if typ == "Quest" and kind in ("done", "skipped"):
            if state["next_step"] is None:
                raise Refused("a_quest_has_no_step_left", "Every Step of this Quest is already resolved.", "node_id")
            on = state["next_step"]["node_id"]  # choice 9: a Done sent for a Quest lands on its next Step
        if kind == "done" and typ in ("Step", "Quest") and tx.query(q.WAITING_AGENT_DONES_ON, {"id": on})[0]["n"] > 0:
            raise Refused(
                "this_step_already_has_work_waiting_for_acknowledgement",
                "An agent's Done on this Step is waiting for your acknowledgement. Acknowledge or reopen it first.",
                "node_id",
            )
        event = events.append_event(
            tx, ctx, "record_event", node_id=on, kind=kind, idempotency_key=key, time_slot=slot, note=note,
            evidence=evidence, after={"command": command},
            **({"day": on_day, "recorded_late": True} if late else {}),
        )  # fmt: skip
        return {"replayed": False, "event_id": event["id"], "node_id": on}, [event]

    return run.write(
        store, actor=actor, via=via, op="record_event", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


# ---------------------------------------------------------------- reverse_event
def _reopen_after_roll(tx, ctx, node_id):
    """8.4: a Step whose done the day roll had moved off its square is open again: it takes its old position back when that
    is still free, otherwise its link waits (`waiting: true`, no square, target 0). Returns the events written."""
    written = []
    for row in tx.query(q.LEFT_GRID_LINKS_OF_STEP, {"id": node_id}):
        link, parent = row["link"], row["parent"]
        was = link.get("position_was")
        kept = {k: v for k, v in link.items() if k not in ("position_was", "left_grid_on", "position")}
        free = (
            was is not None
            and tx.query(q.POSITION_TAKEN, {"parent": parent, "position": was, "child": node_id})[0]["n"] == 0
        )
        after = {**kept, "position": was, "waiting": False} if free else {**kept, "waiting": True}
        if tx.query(q.UPDATE_SUPPORTS_BY_ID, {"id": link["id"], "props": after})[0]["n"] != 1:
            raise NotFound("no_such_link", f"There is no link '{link['id']}'.", "event_id")
        written.append(
            events.append_event(
                tx,
                ctx,
                "reverse_event",
                node_id=node_id,
                link_id=link["id"],
                kind="changed",
                before={"id": link["id"], "position_was": was, "left_grid_on": link.get("left_grid_on")},
                after={"id": link["id"], "position": was if free else None, "waiting": not free},
            )  # fmt: skip
        )
    return written


def reverse_event(store, body, *, actor, via, now=None, connection=None, centre=None):
    key = _fields(body, ("event_id",))
    event_id = _required_text(body, "event_id")
    command = {"event_id": event_id}

    def work(tx, ctx, before):
        rows = tx.query(q.EVENT_FOR_UNDO, {"id": event_id})
        if not rows:
            raise NotFound("no_such_event", f"There is no event '{event_id}'.", "event_id")
        found = rows[0]
        if ctx.actor.startswith("agent:") and found["actor"] != ctx.actor:
            raise Refused(
                "an_agent_reverses_only_its_own_events",
                "An agent can undo only what it recorded itself. Ask the person to undo this one.",
                "event_id",
            )
        if found["kind"] == "undone":
            raise Refused("an_undo_cannot_be_undone", "Record it again instead.", "event_id")
        if found["reversed_by"] is not None:
            raise Refused("this_is_already_undone", "This was already undone.", "event_id")
        if found["kind"] not in REVERSIBLE or (found["node_id"] is None and found["kind"] != "low_capacity"):
            raise Refused(
                "that_kind_of_event_is_not_undone_here", "This kind of event cannot be undone here.", "event_id"
            )
        if found["kind"] == "delivered":
            tx.query(q.REMOVE_DELIVERED_AT, {"id": found["node_id"]})
        event = events.append_event(
            tx,
            ctx,
            "reverse_event",
            node_id=found["node_id"],
            kind="undone",
            reverses=event_id,
            idempotency_key=key,
            after={"command": command},
            on_settings=found["node_id"] is None,
        )  # fmt: skip  (a low_capacity mark is on Settings, so is its reversal)
        written = [event]
        if found["kind"] in ("done", "skipped"):
            written += _reopen_after_roll(tx, ctx, found["node_id"])
        return {"replayed": False, "event_id": event["id"], "node_id": found["node_id"]}, written

    return run.write(
        store, actor=actor, via=via, op="reverse_event", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


# ---------------------------------------------------------------- mark_delivered
def mark_delivered(store, body, *, actor, via, now=None, connection=None, centre=None):
    key = _fields(body, ("node_id",))
    node_id = _required_text(body, "node_id")
    command = {"node_id": node_id}

    def work(tx, ctx, before):
        typ, props = _node(tx, node_id)
        if typ != "Quest":
            raise Invalid("only_a_quest_is_delivered", "Only a Quest is marked delivered.", "node_id")
        if props.get("archived_at") is not None:
            raise Refused(
                "a_parked_or_archived_node_takes_no_events", "This Quest is archived, so it takes no events.", "node_id"
            )
        if props.get("delivered_at") is not None:
            raise Refused(
                "a_quest_is_delivered_once", "This Quest is already delivered. Undo it to change it.", "node_id"
            )
        tx.query(q.SET_DELIVERED_AT, {"id": node_id, "at": ctx.clock()})
        event = events.append_event(
            tx, ctx, "mark_delivered", node_id=node_id, kind="delivered", idempotency_key=key,
            after={"command": command},
        )  # fmt: skip
        return {"replayed": False, "event_id": event["id"], "node_id": node_id}, [event]

    return run.write(
        store, actor=actor, via=via, op="mark_delivered", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


OPERATIONS = {"record_event": record_event, "reverse_event": reverse_event, "mark_delivered": mark_delivered}
