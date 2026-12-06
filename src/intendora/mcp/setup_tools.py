"""The three tools of the setup: read where it stands, save one thing, remove one thing.

Each tool calls its operation with the caller the wrapper worked out: the connection, the actor `agent:<slug>` and the via `ai:<connection id>`.
What the AI saves is final at once; the main goal and where things sit change in the app, by the person.
"""

from intendora import model as m
from intendora.mcp import Tool
from intendora.ops import setup_needs, setup_save

_ANNOTATIONS = {"destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def _caller(caller):
    return {"actor": caller["actor"], "via": caller["via"], "connection": caller["connection"]}


def read_setup(store, caller):
    """Where the person's setup stands, and where it starts when they say Set up my Intendora: their goals, Milestones, steps and Habits so far, what each still needs, and the next question."""
    return setup_needs.read(store, _caller(caller))


def save(store, caller, **arguments):
    """Saves one goal, Milestone, step, Habit or note in the person's setup. Without an id it creates one; with an id it changes that one."""
    given = {k: v for k, v in arguments.items() if v is not None}
    out = setup_save.save(store, given, **_caller(caller))
    return {"ok": True, **out["result"]}


def remove(store, caller, id=None):
    """Removes a thing the person no longer wants, while the setup is going on."""
    out = setup_save.remove(store, {"id": id}, **_caller(caller))
    return {"ok": True, **out["result"]}


_FIELDS = "; ".join(
    f"for a {name}: " + ", ".join(f"{f.name} ({f.words})" for f in row.fields) for name, row in m.SCHEMA.items()
)

TOOLS = [
    Tool(
        name="read_setup",
        run=read_setup,
        title="Read the setup",
        writes=False,
        annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    ),
    Tool(
        name="save",
        run=save,
        title="Save one thing in the setup",
        writes=True,
        annotations={"readOnlyHint": False, **_ANNOTATIONS},
        parameters={
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "description": "The id of the thing to change. Left out, a new one is created.",
                },
                "type": {"type": "string", "enum": list(m.SCHEMA), "description": "What a new thing is."},
                "fields": {
                    "type": "object",
                    "description": "The fields to set, in the person's words: " + _FIELDS + ".",
                },
                "under": {"type": "string", "description": "The id of the thing it sits under."},
                "reason": {"type": "string", "description": "The person's words on why it sits under that thing."},
                "square": {"type": "string", "description": "The name of the square it takes around its parent."},
                "answers": {
                    "type": "string",
                    "description": "For a note: the number of the question it answers, as `next` gave it.",
                },
            },
            "required": [],
        },
    ),
    Tool(
        name="remove",
        run=remove,
        title="Remove a thing",
        writes=True,
        annotations={"readOnlyHint": False, **_ANNOTATIONS},
        parameters={
            "type": "object",
            "properties": {"id": {"type": "string", "description": "The id of the thing to remove."}},
            "required": ["id"],
        },
    ),
]
