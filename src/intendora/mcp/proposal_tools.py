"""The proposal tools of the connector: `propose`, `read_proposals` and, after the setup, `apply_with_yes`.

A proposal waits for the person: it is in no square and no count until they confirm it in Intendora. Each tool calls its operation with the
caller the wrapper worked out; nothing here confirms anything.
"""

from intendora.mcp import Tool
from intendora.ops import proposals


def propose(store, caller, **arguments):
    """One node for one empty square, as a proposal. It waits, and appears in no square and no count until the person confirms it in Intendora. `read_proposals` shows what became of it. During the setup, what the person has said yes to is saved with save at once, never proposed; a later milestone is saved after the one before it."""
    given = {k: v for k, v in arguments.items() if v is not None}
    return proposals.propose(store, given, actor=caller["actor"], via=caller["via"], connection=caller["connection"])


def read_proposals(store, caller, batch_id=None, status="waiting"):
    """The proposals and what became of them: the waiting ones by default, one batch with `batch_id`, any status with `status: all`."""
    return proposals.read_proposals(
        store,
        batch_id=batch_id,
        status=status,
        actor=caller["actor"],
        via=caller["via"],
        connection=caller["connection"],
    )


def apply_with_yes(store, caller, **arguments):
    """After the setup only: writes one change at once, recorded as the person's and shown in History with a one-tap undo. It needs `type`, `title`, `parent_id`, `reason` (their why) and `yes` (their own words, quoted, saying yes to adding the title under that square for that reason). During the setup it is refused: the person confirms in the app."""
    given = {k: v for k, v in arguments.items() if v is not None}
    return proposals.apply_with_yes(store, given, actor="person", via=caller["via"], connection=caller["connection"])


TOOLS = [
    Tool(
        name="propose",
        run=propose,
        title="Propose one node for an empty square",
        writes=True,
        annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
        parameters={
            "type": "object",
            "properties": {
                "parent_id": {"type": "string", "description": "the id of the Goal it is under."},
                "position": {"type": "integer", "description": "its position, 1 to 8."},
                "type": {
                    "type": "string",
                    "enum": ["Goal", "Milestone", "Quest", "Step", "Habit"],
                    "description": "what to put there.",
                },
                "title": {"type": "string", "description": "its title."},
                "reason": {
                    "type": "string",
                    "description": "your suggested wording of why; the person writes their own when they confirm.",
                },
                "fields": {
                    "type": "object",
                    "description": "other fields of the node, such as test_of_done.",
                },
            },
            "required": [],
        },
    ),
    Tool(
        name="apply_with_yes",
        run=apply_with_yes,
        title="Add one change after a yes in the chat",
        writes=True,
        annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
        parameters={
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": ["Goal", "Milestone", "Quest", "Step", "Habit"]},
                "title": {"type": "string", "description": "X in `Shall I add X under Y, because Z?`."},
                "parent_id": {"type": "string", "description": "Y: the id of the square it goes under."},
                "reason": {"type": "string", "description": "Z: why, in the person's words."},
                "yes": {"type": "string", "description": "The person's own yes, quoted."},
                "fields": {"type": "object", "description": "Other fields of the node, such as test_of_done."},
                "position": {"type": "integer", "description": "1 to 8; left out, the next free place."},
            },
            "required": ["type", "title", "parent_id", "reason", "yes"],
        },
    ),
    Tool(
        name="read_proposals",
        run=read_proposals,
        title="Read the proposals",
        writes=False,
        annotations={"readOnlyHint": True, "openWorldHint": False},
        parameters={
            "type": "object",
            "properties": {
                "batch_id": {"type": "string"},
                "status": {
                    "type": "string",
                    "enum": ["waiting", "confirmed", "rejected", "all"],
                    "default": "waiting",
                },
            },
        },
    ),
]
