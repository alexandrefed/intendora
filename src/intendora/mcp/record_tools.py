"""The two write tools of the connector: `record_event` and `reverse_last`.

What the person reports through their AI is their own Done, so the square moves at once; what the AI did itself is the agent's
Done and waits for the person's harvest. Who is recorded is fixed here from the connection and `who_did_it`; the
caller never names an actor or a door.
"""

from intendora.mcp import Tool
from intendora.ops import Invalid, record, reverse_last

_WRITE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
WHO = ("person", "this_ai")


def record_event(store, caller, kind=None, node_id=None, who_did_it=None, idempotency_key=None, now=None, **more):
    """Record what happened on a Quest, Step or Habit square: a done, a skipped, a planned_today, an extra or a not_today (the person puts it off for today; it comes back tomorrow). Done is an event: it is written once, never edited, and the person can undo it. Say who did it: `person` for what the person told you they did (their square moves at once; record nothing as theirs that they did not say), `this_ai` for what you did yourself (it waits for the person to harvest it)."""
    if who_did_it not in WHO:
        raise Invalid("who_did_it_is_person_or_this_ai", "Say who did it: the person, or this AI.", "who_did_it")
    if "done_yesterday" in more:
        raise Invalid(
            "nothing_is_recorded_for_an_earlier_day_through_an_ai",
            "Nothing is recorded for an earlier day through an AI. Use the app or the command line.",
            "done_yesterday",
        )
    body = {
        k: v
        for k, v in {"kind": kind, "node_id": node_id, "idempotency_key": idempotency_key, **more}.items()
        if v is not None
    }
    actor = "person" if who_did_it == "person" else caller["actor"]
    return record.record_event(store, body, actor=actor, via=caller["via"], now=now, connection=caller["connection"])


def reverse_last_tool(store, caller, idempotency_key=None, now=None):
    """Undo the latest change you recorded through this connection. It never undoes an older one, another AI's, or the person's own; when the latest is already undone it says so."""
    body = {"idempotency_key": idempotency_key} if idempotency_key is not None else {}
    return reverse_last.reverse_last(
        store, body, actor=caller["actor"], via=caller["via"], now=now, connection=caller["connection"]
    )


TOOLS = [
    Tool(
        name="record_event",
        run=record_event,
        title="Record what happened",
        writes=True,
        annotations=_WRITE,
        parameters={
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["done", "skipped", "planned_today", "extra", "not_today"]},
                "node_id": {"type": "string", "description": "The Quest, Step or Habit the event is about."},
                "who_did_it": {
                    "type": "string",
                    "enum": list(WHO),
                    "description": "`person` when the person reported it to you; `this_ai` when you did it yourself.",
                },
                "idempotency_key": {
                    "type": "string",
                    "description": "A new key for each change, the same one when you retry it.",
                },
                "time_slot": {"type": "string"},
                "note": {"type": "string"},
                "evidence": {"type": "string", "description": "What shows it was done."},
            },
            "required": ["kind", "node_id", "who_did_it", "idempotency_key"],
        },
    ),
    Tool(
        name="reverse_last",
        run=reverse_last_tool,
        title="Undo my last change",
        writes=True,
        annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        parameters={
            "type": "object",
            "properties": {"idempotency_key": {"type": "string"}},
            "required": ["idempotency_key"],
        },
    ),
]
