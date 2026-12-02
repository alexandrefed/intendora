"""The low-capacity day (architecture 8.2 `set_low_capacity`, 8.4, A-27).

A day is marked low capacity by one `low_capacity` event on Settings, carrying that day. Nothing else is stored: the day
read applies the mark (`kept_target`), and reversing the event restores the full day. With an empty worst-day list the
day is still marked, and the banner says so.
"""

from intendora import queries as q
from intendora.ops import Invalid, Refused, run
from intendora.ops.events import append_event
from intendora.ops.record import check_body


def kept_target(typ, node_id, base, low, worst):
    """The target a node has on a day: `base` on an ordinary day; on a low-capacity day 1 for a worst-day Habit that is
    scheduled (`base` above 0), and 0 for everything else (Steps, Quests and role Habits included)."""
    if not low:
        return base
    return 1 if typ == "Habit" and base > 0 and node_id in worst else 0


def set_low_capacity(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Switch today's low-capacity mark on, or off (which reverses today's mark). Switching to what already holds writes nothing."""
    key = check_body(body, ("on",))
    on = body.get("on")
    if not isinstance(on, bool):
        raise Invalid("on_is_true_or_false", "'on' is true or false.", "on")
    if actor.startswith("agent:"):
        raise Refused("an_agent_does_not_set_the_low_capacity_day", "The low-capacity day is set by the person.", "on")
    command = {"on": on}

    def work(tx, ctx, before):  # noqa: ARG001
        marks = tx.query(q.LOW_CAPACITY_MARK_ON, {"day": ctx.today()})  # the marks nothing reverses, newest first
        if on == bool(marks):
            return {"replayed": False, "changed": False}, []
        if on:
            event = append_event(
                tx, ctx, "set_low_capacity", on_settings=True, kind="low_capacity", idempotency_key=key,
                after={"command": command},
            )  # fmt: skip
        else:
            event = append_event(
                tx, ctx, "set_low_capacity", on_settings=True, kind="undone", idempotency_key=key,
                reverses=marks[0]["id"], after={"command": command},
            )  # fmt: skip
        return {"replayed": False, "changed": True, "event_id": event["id"]}, [event]

    return run.write(
        store, actor=actor, via=via, op="set_low_capacity", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
