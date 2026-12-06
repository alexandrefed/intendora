"""The chain and the two history reads of the connector: `goal_chain`, `read_history`, `read_reflections`.

All three only read. The result passes through the wrapper's one privacy filter like every other tool, so the centre's purposes
are on top of a chain only while the person lets an AI read their why.
"""

from intendora.mcp import Tool
from intendora.ops import chain, history, reflect
from intendora.ops.node_read import _plain

_READ_ONLY = {"readOnlyHint": True, "openWorldHint": False}
_DAY = "The day, written YYYY-MM-DD."


def goal_chain(store, caller, node_id):
    """Follow the chain from any square up to the centre Goal: every path, each hop with its reason and whose words the reason is, and the centre Goal's own fields, its purposes among them, on top."""
    del caller  # unused: the signature is fixed by its callers
    return chain.goal_chain(store, node_id)


def read_history(store, caller, node_id=None, day=None, page=1, include_note_shown=False):
    """Read the events of one node, of one day, or of everything, newest first, twenty to a page, each with a plain sentence of what happened. The events that only record what the page showed are left out unless include_note_shown is true."""
    del caller  # unused: the signature is fixed by its callers
    return history.read_history(store, node_id=node_id, day=day, page=page, include_note_shown=include_note_shown)


def read_reflections(store, caller, **days):
    """Read the person's morning lines (sleep, what went well, what to do differently) about each day from `from` to `to`, both included; the latest save for a day is its entry."""
    del caller  # unused: the signature is fixed by its callers
    return {"reflections": _plain(reflect.read_reflections(store, days.get("from"), days.get("to")))}


TOOLS = [
    Tool(
        name="goal_chain",
        run=goal_chain,
        title="Follow a square up to the centre goal",
        writes=False,
        annotations=_READ_ONLY,
        parameters={
            "type": "object",
            "properties": {"node_id": {"type": "string", "description": "The id of the square to start from."}},
            "required": ["node_id"],
        },
    ),
    Tool(
        name="read_history",
        run=read_history,
        title="Read the history",
        writes=False,
        annotations=_READ_ONLY,
        parameters={
            "type": "object",
            "properties": {
                "node_id": {
                    "type": "string",
                    "description": "Only the events of this node. Leave it out for every node.",
                },
                "day": {"type": "string", "description": f"Only the events of this day. {_DAY}"},
                "page": {"type": "integer", "minimum": 1, "description": "The page, from 1 (the newest events)."},
                "include_note_shown": {
                    "type": "boolean",
                    "description": "True to include the events that only record what the page showed. Default false.",
                },
            },
        },
    ),
    Tool(
        name="read_reflections",
        run=read_reflections,
        title="Read the morning lines",
        writes=False,
        annotations=_READ_ONLY,
        parameters={
            "type": "object",
            "properties": {
                "from": {"type": "string", "description": f"The first day, both ends included. {_DAY}"},
                "to": {"type": "string", "description": f"The last day. {_DAY}"},
            },
            "required": ["from", "to"],
        },
    ),
]
