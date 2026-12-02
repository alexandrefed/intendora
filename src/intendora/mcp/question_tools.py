"""The tools of slice 5b2: the daily question, the low-capacity day and the audits (Story 4.2).

`set_low_capacity` relays the person's own words (as `skip_session` does): the person, through this connection. The reads write
nothing; the audits only report and never undo a write.
"""

from intendora.mcp import Tool
from intendora.ops import audits, daily_question, low_capacity

_READ = {"readOnlyHint": True, "openWorldHint": False}
_WRITE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
_KEY = {
    "idempotency_key": {"type": "string", "description": "A new key for each change, the same one when you retry it."}
}


def read_daily_question(store, caller):  # noqa: ARG001
    """Read whether the person chose a daily question from you (`agent_company`) and the day it was last asked. Ask it only when `agent_company` is `daily_question` and it was not asked today."""
    return daily_question.read_daily_question(store)


def note_daily_question_asked(store, caller, idempotency_key=None, now=None):
    """Note that you asked today's question. It is refused when the person did not choose the daily question, and when it is already noted today."""
    body = {"idempotency_key": idempotency_key} if idempotency_key is not None else {}
    return daily_question.note_daily_question_asked(
        store, body, actor=caller["actor"], via=caller["via"], now=now, connection=caller["connection"]
    )


def set_low_capacity(store, caller, on=None, idempotency_key=None, now=None):
    """Mark today a low-capacity day (`on: true`) or switch it off (`on: false`), when the person tells you to. The day is marked even when their worst-day list is empty."""
    body = {"on": on, **({"idempotency_key": idempotency_key} if idempotency_key is not None else {})}
    return low_capacity.set_low_capacity(
        store, body, actor="person", via=caller["via"], now=now, connection=caller["connection"]
    )


def read_audits(store, caller, now=None):
    """Read what the audits found: empty reasons, a link naming the wrong parent, loops, odd labels, an event day that disagrees with its moment, events that belong to nothing, and nodes sharing a title. Each audit says what it found or that it found nothing; it names nodes and rules, never the person's words. An audit never undoes a write."""
    return audits.read_audits(store, actor=caller["actor"], via=caller["via"], now=now)


TOOLS = [
    Tool(
        name="read_daily_question",
        run=read_daily_question,
        title="Read the daily question",
        writes=False,
        annotations=_READ,
    ),
    Tool(
        name="note_daily_question_asked",
        run=note_daily_question_asked,
        title="Note the daily question asked",
        writes=True,
        annotations=_WRITE,
        parameters={"type": "object", "properties": _KEY, "required": ["idempotency_key"]},
    ),
    Tool(
        name="set_low_capacity",
        run=set_low_capacity,
        title="Set a low-capacity day",
        writes=True,
        annotations=_WRITE,
        parameters={
            "type": "object",
            "properties": {
                "on": {"type": "boolean", "description": "true to mark today, false to switch it off."},
                **_KEY,
            },
            "required": ["on", "idempotency_key"],
        },
    ),
    Tool(name="read_audits", run=read_audits, title="Read the audits", writes=False, annotations=_READ),
]
