"""Recording what was done, and undoing it: `record_event`, `reverse_event` and `mark_delivered`.

Each takes the body a door received, checks its shape, then runs as one write through `run.write`: one transaction that
checks the rules, writes the state and one event, and returns the patch. The caller's own key is the event's key.
`actor` and `via` are the door's, never the body's.
"""

from datetime import timedelta

from intendora import model as m
from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, events, run

NEVER_BY_THE_CALLER = ("actor", "via", "at", "day", "seq", "connection", "about_day")
RECORD_KINDS = ("done", "skipped", "planned_today", "extra", "not_today")
REVERSIBLE = ("done", "skipped", "planned_today", "extra", "not_today", "delivered", "acknowledged", "low_capacity")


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
            "Send the call again with `idempotency_key` set to a new string; reuse it only when you retry this same change.",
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
        raise NotFound(
            "no_such_node",
            f"There is no node '{node_id}'.",
            "node_id",
            "Call `read_grid` to find the id of the square, then send the call again with it.",
        )
    typ = next((t for t in m.NODE_TYPES if t in rows[0]["labels"]), None)
    return typ, rows[0]["props"]


check_body = _fields  # the shape check every write shares: no who or when, no unknown field, a key


def _state_for(tx, ctx, before, node_id, day=None):
    """A node's state for the rules: its square's when it has one, else computed by the day's own rules (None: waiting)."""
    from intendora.ops import day as day_mod

    on_grid = next((n for n in before["nodes"] if n["node_id"] == node_id), None)
    return on_grid or day_mod.node_state_of(tx.query, ctx, day or ctx.today(), node_id)


# ---------------------------------------------------------------- record_event
def _parked():
    return Refused(
        "a_parked_or_archived_node_takes_no_events",
        "This square is parked or archived, so it takes no events.",
        "node_id",
    )


def _record_command(body):
    """Check the body of `record_event` and return its key, command and the parts the write needs."""
    key = _fields(body, ("kind", "node_id", "time_slot", "note", "evidence", "done_yesterday"))
    late = body.get("done_yesterday", False)
    if not isinstance(late, bool):
        raise Invalid("done_yesterday_is_true_or_false", "done_yesterday is true or false.", "done_yesterday")
    kind = body.get("kind")
    if not isinstance(kind, str) or kind not in RECORD_KINDS:
        raise Invalid(
            "a_kind_is_done_skipped_planned_today_or_extra",
            "Record a Done, a skip, a plan for today or an extra.",
            "kind",
            "Send `kind` as one of: done, skipped, planned_today, extra, not_today.",
        )
    node_id = _required_text(body, "node_id")
    slot, note, evidence = _text(body, "time_slot"), _text(body, "note"), _text(body, "evidence")
    if slot is not None and kind not in ("done", "skipped"):
        raise Invalid(
            "a_time_slot_goes_with_done_or_skipped",
            "A time slot is for a Done or a skip.",
            "time_slot",
            "Leave `time_slot` out, or send kind `done` or `skipped`.",
        )
    command = {"node_id": node_id, "kind": kind, "time_slot": slot, "done_yesterday": late}
    return key, command, note, evidence


def _yesterday_view(tx, ctx, kind):
    """For a Done yesterday: the day the rules look at and that day's targets; refuse what cannot be recorded for it."""
    if kind != "done":
        raise Invalid(
            "done_yesterday_is_only_for_done",
            "Only a Done can be recorded for yesterday.",
            "kind",
            "Leave `done_yesterday` out, or send kind `done`.",
        )
    if (ctx.via or "").startswith("ai:"):
        raise Refused(
            "nothing_is_recorded_for_an_earlier_day_through_an_ai",
            "Nothing is recorded for an earlier day through an AI. Use the app or the command line.",
            "done_yesterday",
            "Do not retry: tell the person to record it for yesterday in Intendora.",
        )
    from intendora.ops import day as day_mod

    on_day = ctx.today() - timedelta(days=1)
    return on_day, day_mod.project(tx.query, ctx, on_day)  # yesterday's targets, not today's


def _eventful_node(tx, node_id):
    """The type of a node that takes events (a Quest, a Step or a Habit); refuse any other, and one that is archived."""
    typ, props = _node(tx, node_id)
    if typ not in ("Quest", "Step", "Habit", "Milestone"):
        raise Invalid(
            "events_are_for_quests_steps_and_habits",
            "Only a Quest, a Step, a Habit or a Milestone takes Done, skip, plan for today or extra.",
            "node_id",
            "Send the id of a Quest, Step, Habit or Milestone as `node_id`; `read_grid` shows the squares and their ids.",
        )
    if props.get("archived_at") is not None:
        raise _parked()
    return typ


def _judged_through(tx, node_id, typ):
    """(explicit step, id the rules judge, type judged): a Quest's own Step is judged through its Quest."""
    if typ == "Step":
        quest_rows = tx.query(q.STEP_QUEST, {"id": node_id})
        if quest_rows:  # judged through its Quest, like a Done sent for the Quest
            return node_id, quest_rows[0]["quest"], "Quest"
    return None, node_id, typ


def _check_step_in_order(kind, state, explicit_step):
    """A Done or a skip that names a Quest's Step must name its next open one; a plan or an extra names no Step."""
    if explicit_step is None or kind in ("planned_today", "extra", "not_today"):
        return
    if state["next_step"] is None or state["next_step"]["node_id"] != explicit_step:
        raise Refused(
            "a_quest_takes_its_steps_in_order",
            "Take this Quest's Steps in order: finish the first open Step first.",
            "node_id",
            f"Send the Done for the Quest's first open Step, {state['next_step']['node_id']}."
            if state.get("next_step")
            else "Read the Quest with `read_node` and send the Done for its first open Step.",
        )


def _check_milestone(typ, kind, state):
    """GR37: a Milestone's square takes a Done, which lands on its next Step; nothing else is written on it."""
    if typ != "Milestone":
        return
    if kind not in ("done", "not_today"):
        raise Refused(
            "a_milestone_takes_a_done_through_its_next_step",
            "A Milestone takes a Done, which counts its next Step.",
            "kind",
            "Send kind `done` (or `not_today`) for this Milestone.",
        )
    if kind == "done" and state["next_step"] is None:
        raise Refused(
            "a_milestone_has_no_step_left",
            "Every Step of this Milestone is already resolved: confirm it reached.",
            "node_id",
            "Tell the person every Step is resolved: they confirm the Milestone reached in Intendora.",
        )


def _check_slot(typ, kind, slot, state):
    if typ == "Habit" and kind == "skipped" and slot is None:
        raise Invalid(
            "a_habit_skips_a_time_slot",
            "A Habit is skipped one time slot at a time. Name the slot.",
            "time_slot",
            f"Send `time_slot` as one of: {', '.join(s['name'] for s in state['time_slots'])}.",
        )
    if slot is not None and slot not in [s["name"] for s in state["time_slots"]]:
        raise Refused(
            "that_time_slot_is_not_scheduled_today",
            f"'{slot}' is not one of this square's time slots today.",
            "time_slot",
            f"Send `time_slot` as one of: {', '.join(s['name'] for s in state['time_slots'])}.",
        )


RESTING_FIX = (
    "To plan it for today, call record_event with this node_id and kind `planned_today`, then send the Done again. "
    "To do it anyway, call record_event with this node_id and kind `extra` instead of the Done."
)
RESTING_MILESTONE_FIX = "An AI call cannot plan a Milestone for today or record an extra on it. Tell the person it is resting today and leave it."


def _check_target(kind, late, state, typ=None):
    if late and state["target"] == 0:
        raise Refused(
            "done_yesterday_needs_a_target_yesterday",
            "This square had nothing due yesterday, so a Done cannot be recorded for yesterday.",
            "node_id",
        )
    if kind == "planned_today":
        if state["target"] > 0:
            raise Refused(
                "it_is_already_planned_today",
                "This square is already planned for today.",
                "kind",
                "Nothing to send: it is planned. Send kind `done` when it is done.",
            )
    elif kind == "not_today" and state.get("not_today"):
        raise Refused("it_is_already_off_today", "This square is already off today.", "kind")
    elif kind in ("done", "skipped") and state["target"] == 0:
        raise Refused(
            "a_resting_square_needs_plan_for_today_or_do_it_anyway",
            "This square is resting today. Plan it for today, or do it anyway.",
            "kind",
            RESTING_MILESTONE_FIX if typ == "Milestone" else RESTING_FIX,
        )


def _landing_node(tx, typ, kind, state, rules_id):
    """The node the event is written on: a Done sent for a Quest lands on its next Step."""
    on = rules_id
    if typ == "Step" and kind == "done" and state["done_today"] >= 1:
        raise Refused(
            "a_step_is_done_once",
            "This Step is already done. Undo the last Done to change it.",
            "node_id",
            "Nothing more to send: it is done. To change it, call `reverse_last` if that Done was yours, or ask the person to undo it in History.",
        )
    if typ in ("Quest", "Milestone") and kind in ("done", "skipped"):
        if state["next_step"] is None:
            raise Refused("a_quest_has_no_step_left", "Every Step of this Quest is already resolved.", "node_id")
        on = state["next_step"]["node_id"]
    if (
        kind == "done"
        and typ in ("Step", "Quest", "Milestone")
        and tx.query(q.WAITING_AGENT_DONES_ON, {"id": on})[0]["n"] > 0
    ):
        raise Refused(
            "this_step_already_has_work_waiting_for_acknowledgement",
            "An agent's Done on this Step is waiting for your harvest. Harvest or reopen it first.",
            "node_id",
            "Leave it: the person harvests or reopens it in Intendora, then it takes another Done.",
        )
    return on


def _reward_earned(tx, ctx, before, rules_id, kind, late):
    """The reward of a Done the person makes, on the page or through their AI, else None; a Quest is judged as the Quest, not as its Step."""
    if kind == "done" and not late and ctx.actor == "person" and (ctx.via == "web" or ctx.via.startswith("ai:")):
        from intendora.ops import rewards

        return rewards.reward_for(tx, ctx, before, rules_id)
    return None


def record_event(store, body, *, actor, via, now=None, connection=None, centre=None):
    key, command, note, evidence = _record_command(body)
    node_id, kind, slot, late = command["node_id"], command["kind"], command["time_slot"], command["done_yesterday"]

    def work(tx, ctx, before):
        on_day = None  # the day the rules look at: today, or yesterday for a Done yesterday
        if late:
            on_day, before = _yesterday_view(tx, ctx, kind)
        typ = _eventful_node(tx, node_id)
        explicit_step, rules_id, typ = _judged_through(tx, node_id, typ)
        state = _state_for(tx, ctx, before, rules_id, on_day)
        if state is None:
            raise Refused(
                "a_node_waiting_for_its_turn_takes_no_events",
                "This node is waiting for its turn, so it takes no events yet.",
                "node_id",
            )
        _check_milestone(typ, kind, state)
        _check_step_in_order(kind, state, explicit_step)
        if state["state"] == "parked":
            raise _parked()
        _check_slot(typ, kind, slot, state)
        _check_target(kind, late, state, typ)
        on = _landing_node(tx, typ, kind, state, rules_id)
        earned = _reward_earned(tx, ctx, before, rules_id, kind, late)
        event = events.append_event(
            tx, ctx, "record_event", node_id=on, kind=kind, idempotency_key=key, time_slot=slot, note=note,
            evidence=evidence, after={"command": command, **({"matters": True, "reward": earned} if earned else {})},
            **({"day": on_day, "recorded_late": True} if late else {}),
        )  # fmt: skip
        said = [x for x in (earned["line"], earned["day_line"]) if x] if earned and ctx.via.startswith("ai:") else []
        return {
            "replayed": False, "event_id": event["id"], "node_id": on,
            **({"reward": earned} if earned else {}), **({"say": said} if said else {}),
        }, [event]  # fmt: skip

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


def _whole(tx, event_id):
    """The event with what it changed: `before_json`, `after_json` and the link it is on."""
    rows = tx.query(q.EVENT_FOR_REVERSAL, {"id": event_id})
    return rows[0] if rows else {}


def _refuse_settled(found):
    """Refuse an event that is never undone as it stands: a reversal (recorded again instead), one already undone, the day turning."""
    if found["kind"] in ("undone", "reopened"):  # a reversal is not reversed: it is recorded again
        raise Refused("an_undo_cannot_be_undone", "Record it again instead.", "event_id")
    if found["reversed_by"] is not None:
        raise Refused("this_is_already_undone", "This was already undone.", "event_id")
    if found["op"] == "roll_day":  # the day turning moved a finished Step off the grid: the Step was finished
        raise Refused(
            "the_day_turning_is_not_undone",
            "This happens on its own as the day turns, so it is not undone.",
            "event_id",
        )


def check_reversible(tx, event_id):
    """Refuse (raise) what `reverse_event` would refuse for the person, on the event as it stands; reads, never writes. `tx` may be the store.

    The one place the refusals live: `reverse_event` calls it before it writes, and the History read calls it for every row it lists (the
    sentence of the refusal is the row's `cannot_reverse`). Each kind's own check (`check_reverse*`, `check_undo`, `check_reopen`, `check_restore`)
    is the one its reversal calls before it writes."""
    from intendora.ops import history

    rows = tx.query(q.EVENT_FOR_REVERSAL, {"id": event_id})
    if not rows:
        raise NotFound("no_such_event", f"There is no event '{event_id}'.", "event_id")
    found = rows[0]
    _refuse_settled(found)
    kind, op = found["kind"], found["op"]
    if op in ("add_successor", "change_successor"):  # what comes next, added, changed or taken away
        from intendora.ops import successors

        successors.check_reverse(tx, found)
        return
    if kind == "proposed":  # a proposal waits; the person decides it
        raise Refused("that_kind_of_event_is_not_undone_here", "This kind of event cannot be undone here.", "event_id")
    if op == "decide_proposal" and kind in (
        "proposal_confirmed",
        "proposal_rejected",
        "changed",
    ):  # a decision on a proposal
        from intendora.ops import proposals

        proposals.check_reverse_decision(tx, event_id)
        return
    if op == "apply_with_yes":  # a yes in the chat: its node and link go together
        from intendora.ops import proposals

        proposals.check_reverse_yes(tx, found)
        return
    if op == "group_under":
        from intendora.ops import links

        links.check_reverse_group(tx, event_id)
        return
    if kind == "achieved" and op == "confirm_achieved":
        from intendora.ops import confirm

        confirm.check_reopen(tx, event_id)
        return
    if kind == "changed":
        from intendora.ops import swap as swap_mod

        swapped = swap_mod.recorded(found["after_json"])
        if swapped:
            swap_mod.check_reverse(tx, swapped)
            return
    answered = kind == "changed" and op == "answer_date_question"
    idea = kind == "changed" and op == "let_it_go"
    changed = kind == "changed" and not answered and not idea
    if changed and found["before_json"] is None:
        raise Refused("a_change_that_created_something_is_archived", history.CREATED, "event_id")
    restorable = changed and op in history.RESTORABLE_OPS
    if (kind not in REVERSIBLE and not answered and not restorable and not idea) or (
        found["node_id"] is None and kind != "low_capacity" and not restorable and not idea
    ):
        raise Refused("that_kind_of_event_is_not_undone_here", "This kind of event cannot be undone here.", "event_id")
    if restorable:
        history.check_restore(tx, found)


def reverse_event(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    key = _fields(body, ("event_id",))
    event_id = _required_text(body, "event_id")
    command = {"event_id": event_id}

    def work(tx, ctx, _before):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
        rows = tx.query(q.EVENT_FOR_UNDO_OF_ANSWER, {"id": event_id})
        if not rows:
            raise NotFound("no_such_event", f"There is no event '{event_id}'.", "event_id")
        found = rows[0]
        if ctx.actor.startswith("agent:") and found["actor"] != ctx.actor:
            raise Refused(
                "an_agent_reverses_only_its_own_events",
                "An agent can undo only what it recorded itself. Ask the person to undo this one.",
                "event_id",
            )
        check_reversible(tx, event_id)  # every refusal, in the one place the History read asks too
        from intendora.ops import links
        from intendora.ops import swap as swap_mod

        # One dispatch by what the recorded event is: a pasted answer's proposals, a decision on a proposal, a grouping,
        # a swap, or none of them (the other reverse paths follow). The branches exclude each other, so no event takes two.
        swapped = swap_mod.recorded(_whole(tx, event_id).get("after_json")) if found["kind"] == "changed" else None
        if found["op"] in (
            "add_successor",
            "change_successor",
        ):  # what comes next, added, changed or taken away: put back as it was
            from intendora.ops import successors

            written = successors.reverse(tx, ctx, event_id, key)
            return {"replayed": False, "event_id": written[0]["id"], "node_id": found["node_id"]}, written
        if found["op"] == "decide_proposal" and found["kind"] in ("proposal_confirmed", "proposal_rejected", "changed"):
            from intendora.ops import proposals  # a decision on a proposal: it waits again, and what it made goes

            written = proposals.reverse_decision(tx, ctx, event_id, key)
            return {"replayed": False, "event_id": written[0]["id"], "node_id": None}, written
        if found["op"] == "apply_with_yes":  # a yes in the chat: the node is archived and its link ended, as one undo
            from intendora.ops import proposals

            written = proposals.reverse_yes(tx, ctx, found, event_id, key)
            return {"replayed": False, "event_id": written[0]["id"], "node_id": found["node_id"]}, written
        if found["op"] == "group_under":  # the event that records a grouping puts it back as it was
            written = links.reverse_group(tx, ctx, event_id, key)
            return {"replayed": False, "event_id": written[0]["id"], "node_id": found["node_id"]}, written
        if found["kind"] == "achieved" and found["op"] == "confirm_achieved":  # a confirmation is put back as it was
            from intendora.ops import confirm

            written = confirm.reopen_in_tx(tx, ctx, event_id, key)
            return {"replayed": False, "event_id": written[0]["id"], "node_id": found["node_id"]}, written
        if swapped:  # the event that records a swap puts it back: the held link returns, the new node goes
            written = swap_mod.reverse(tx, ctx, event_id, key, swapped)
            return {"replayed": False, "event_id": written[0]["id"], "node_id": swapped["held"]}, written
        answered = (
            found["kind"] == "changed" and found["op"] == "answer_date_question"
        )  # 8.4: a `changed` event restores its `before_json`
        from intendora.ops import history

        changed = found["kind"] == "changed" and not answered
        if changed:  # every other `changed` event: what it restores is its own `before_json`
            found = {**found, **_whole(tx, event_id)}
        restorable = changed and found["op"] in history.RESTORABLE_OPS
        if found["kind"] == "delivered":
            tx.query(q.REMOVE_DELIVERED_AT, {"id": found["node_id"]})
        if answered or found["op"] == "answer_research":
            from intendora.ops import dates

            dates.restore_answer(tx, found)
        if restorable:  # 8.4: a `changed` event restoring `before_json`, op `reverse_event`
            node_id, link_id, was, now_is = history.restore_change(tx, found)
            event = events.append_event(
                tx, ctx, "reverse_event", node_id=node_id, link_id=link_id, kind="changed", reverses=event_id,
                idempotency_key=key, before=was, after={"command": command, **now_is}, on_settings=node_id is None,
            )  # fmt: skip
            return {"replayed": False, "event_id": event["id"], "node_id": node_id}, [event]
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

    def work(tx, ctx, _before):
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
