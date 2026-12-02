"""Acknowledging an agent's work (architecture 8.2, 7.6, AD-7): the person accepts it, or reopens the Step.

Only in the app. One `acknowledged` event on the Step, with an ACKNOWLEDGES link to the agent's done.
"""

from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, events, run
from intendora.ops.record import _fields, _text

OUTCOMES = {"accept": "accepted", "reopen": "reopened"}


def acknowledge(store, body, *, actor, via, now=None, connection=None, centre=None):
    key = _fields(body, ("event_id", "outcome", "note"))
    event_id, outcome, note = body.get("event_id"), body.get("outcome"), _text(body, "note")
    if not isinstance(event_id, str) or not event_id.strip():
        raise Invalid("event_id_is_needed", "'event_id' is needed, as text.", "event_id")
    if outcome not in OUTCOMES:
        raise Invalid("an_outcome_is_accept_or_reopen", "The outcome is accept or reopen.", "outcome")
    if via != "web" or actor != "person":
        raise Refused(
            "acknowledging_happens_in_the_app",
            "Acknowledging an agent's work happens in the app, by the person.",
            "event_id",
        )
    command = {"event_id": event_id, "outcome": outcome, "note": note}

    def work(tx, ctx, before):  # noqa: ARG001
        rows = tx.query(q.EVENT_FOR_UNDO, {"id": event_id})
        if not rows:
            raise NotFound("no_such_event", f"There is no event '{event_id}'.", "event_id")
        found = rows[0]
        if found["kind"] != "done" or not found["actor"].startswith("agent:") or found["node_id"] is None:
            raise Refused("only_an_agents_work_is_acknowledged", "Only an agent's Done is acknowledged.", "event_id")
        if found["reversed_by"] is not None:
            raise Refused("an_undone_done_is_not_acknowledged", "This Done was undone.", "event_id")
        if tx.query(q.ACKNOWLEDGEMENT_OF, {"id": event_id}):
            raise Refused("this_is_already_acknowledged", "This was already acknowledged.", "event_id")
        event = events.append_event(
            tx, ctx, "acknowledge", node_id=found["node_id"], kind="acknowledged", outcome=OUTCOMES[outcome],
            note=note, idempotency_key=key, acknowledges=event_id, after={"command": command},
        )  # fmt: skip
        return {"replayed": False, "event_id": event["id"], "node_id": found["node_id"]}, [event]

    return run.write(
        store, actor=actor, via=via, op="acknowledge", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


OPERATIONS = {"acknowledge": acknowledge}
