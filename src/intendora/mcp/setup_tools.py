"""The tools of the setup: read where it stands, read every question, save one thing, remove one thing.

Each tool calls its operation with the caller the wrapper worked out: the connection, the actor `agent:<slug>` and the via `ai:<connection id>`.
What the AI saves is final at once; the main goal and where things sit change in the app, by the person.
"""

from intendora import model as m
from intendora.mcp import Tool
from intendora.ops import setup_needs, setup_save, setup_schema

_ANNOTATIONS = {"destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


def _caller(caller):
    return {"actor": caller["actor"], "via": caller["via"], "connection": caller["connection"]}


def read_setup(store, caller):
    """Where the person's setup stands, and where it starts when they say Set up my Intendora: their goals, Milestones, steps and Habits so far, what each still needs, and the next question."""
    return setup_needs.read(store, _caller(caller))


def read_setup_questions(store, caller):
    """Every question of the setup in the script's order, each with what it saves and whether it is open now or comes later: the whole map, to match notes the person handed over."""
    return {"ok": True, **setup_needs.questions(store, _caller(caller))}


def save(store, caller, **arguments):
    """Saves one goal, Milestone, step, Habit or note in the person's setup, or with items several in one go: all of them or none. Without an id it creates one; with an id it changes that one."""
    given = {k: v for k, v in arguments.items() if v is not None}
    out = setup_save.save(store, given, **_caller(caller))
    return {"ok": True, **out["result"]}


def remove(store, caller, id=None):
    """Removes a thing the person no longer wants, while the setup is going on."""
    out = setup_save.remove(store, {"id": id}, **_caller(caller))
    return {"ok": True, **out["result"]}


_FIELDS = "; ".join(
    f"for a {name}: " + ", ".join(f"{f.name} ({f.words})" for f in setup_schema.fields_of(name)) for name in m.SCHEMA
)

_ONE_THING = {
    "id": {"type": "string", "description": "The id of the thing to change. Left out, a new one is created."},
    "type": {"type": "string", "enum": list(m.SCHEMA), "description": "What a new thing is."},
    "fields": {"type": "object", "description": "The fields to set, in the person's words: " + _FIELDS + "."},
    "under": {"type": "string", "description": "The id of the thing it sits under."},
    "reason": {"type": "string", "description": "The person's words on why it sits under that thing."},
    "reason_words": {
        "type": "string",
        "description": "The person's own words the reason was drawn from, when the reason is worded for them.",
    },
    "square": {"type": "string", "description": "The name of the square it takes around its parent."},
}

TOOLS = [
    Tool(
        name="read_setup",
        run=read_setup,
        title="Read the setup",
        writes=False,
        annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    ),
    Tool(
        name="read_setup_questions",
        run=read_setup_questions,
        title="Read every setup question",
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
                **_ONE_THING,
                "items": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 12,
                    "description": "Several things in one save, written all together or not at all; a save with items holds nothing else. Each item has the properties of a single save.",
                    "items": {
                        "type": "object",
                        "properties": {
                            **_ONE_THING,
                            "fields": {"type": "object", "description": "As in a single save."},
                        },
                    },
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
