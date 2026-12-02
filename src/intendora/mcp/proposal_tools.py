"""The two proposal tools of the connector: `propose` and `read_proposals` (slice 5c4, Story 4.4).

A proposal waits for the person: it is in no square and no count until they confirm it in Intendora. Each tool calls its operation with the
caller the wrapper worked out; nothing here confirms anything.
"""

from intendora.mcp import Tool
from intendora.ops import proposals

_NODE = {
    "type": "object",
    "properties": {
        "handle": {
            "type": "string",
            "description": "A name for this node inside this call, so a link can point at it.",
        },
        "type": {"type": "string", "enum": ["Goal", "Milestone", "Quest", "Step", "Habit"]},
        "title": {"type": "string"},
        "suggested_reason": {
            "type": "string",
            "description": "Your suggested wording of why; the person writes their own when they confirm.",
        },
    },
    "required": ["type", "title"],
}
_LINK = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": ["SUPPORTS", "REQUIRES", "BLOCKS"]},
        "from": {"type": "string", "description": "A handle of this call, a stored node id or `proposal:<id>`."},
        "to": {"type": "string", "description": "A handle of this call, a stored node id or `proposal:<id>`."},
        "position": {"type": "integer", "description": "1 to 8 under the parent, for a SUPPORTS link."},
        "suggested_reason": {"type": "string"},
    },
    "required": ["type", "from", "to"],
}


def propose(store, caller, **arguments):
    """Suggest nodes and links for the person's grid, or one node for one empty square (`parent_id`, `position`, `type`, `title`, `reason`, `fields`: no session or question needed). They are Proposals: they wait, and appear in no square and no count until the person confirms them in Intendora. Then stop: do not go on while proposals wait. Tell the person `Confirm these in Intendora, then tell me to go on`. When they say to go on, read_proposals(batch_id, status: all) and build only on the ones that were confirmed."""
    given = {k: v for k, v in arguments.items() if v is not None}
    return proposals.propose(store, given, actor=caller["actor"], via=caller["via"], connection=caller["connection"])


def read_proposals(store, caller, batch_id=None, status="waiting"):
    """Read the proposals and what became of them: waiting by default, one batch with `batch_id`, any status with `status: all`. While proposals wait, stop: tell the person `Confirm these in Intendora, then tell me to go on`, and before you continue read_proposals(batch_id, status: all) and build only on the confirmed ones."""
    return proposals.read_proposals(
        store,
        batch_id=batch_id,
        status=status,
        actor=caller["actor"],
        via=caller["via"],
        connection=caller["connection"],
    )


TOOLS = [
    Tool(
        name="propose",
        run=propose,
        title="Propose nodes and links",
        writes=True,
        annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
        parameters={
            "type": "object",
            "properties": {
                "session": {
                    "type": ["integer", "string"],
                    "description": "The part of the setup, by its name in the script.",
                },
                "question": {"type": "string", "description": "The question's id, such as 5.2."},
                "scope": {"type": "string", "description": "`centre`, or the id of the goal the part is about."},
                "nodes": {"type": "array", "items": _NODE},
                "links": {"type": "array", "items": _LINK},
                "parent_id": {"type": "string", "description": "For one empty square: the id of the Goal it is under."},
                "position": {"type": "integer", "description": "For one empty square: its position, 1 to 8."},
                "type": {
                    "type": "string",
                    "enum": ["Goal", "Milestone", "Quest", "Step", "Habit"],
                    "description": "For one empty square: what to put there.",
                },
                "title": {"type": "string", "description": "For one empty square: its title."},
                "reason": {
                    "type": "string",
                    "description": "For one empty square: your suggested wording of why; the person writes their own when they confirm.",
                },
                "fields": {
                    "type": "object",
                    "description": "For one empty square: other fields of the node, such as test_of_done.",
                },
            },
            "required": [],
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
                    "enum": ["waiting", "confirmed", "rejected", "depends_on_rejected", "all"],
                    "default": "waiting",
                },
            },
        },
    ),
]
