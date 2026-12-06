"""The rules and traceability reads of the connector: `read_rules` and `read_traceability`.

Both only read, and neither takes a query or any search text: an AI reads the rules the store enforces, then writes. The method guide is
`read_method_guide` (m-split), unchanged. The result passes through the wrapper's one privacy filter like every other tool.
"""

from intendora.mcp import Tool
from intendora.ops import rules, traceability

_READ_ONLY = {"readOnlyHint": True, "openWorldHint": False}


def read_rules(store, caller):
    """Read the rules before you write: every rule the store enforces (what it tests and a sentence in plain words), the layer's own rules by the id a refusal carries, and the fact that a Done is an event, with the query that finds one."""
    del caller  # unused: the signature is fixed by its callers
    return rules.read_rules(store)


def read_traceability(store, caller, day=None, now=None):
    """Read the traceability lists by name, nothing graded: milestones that something blocks, links with no reason, a reason not yet known, a reason carried over or only suggested, and Dones of the day that trace to no goal."""
    return traceability.read_traceability(store, day=day, actor=caller["actor"], via=caller["via"], now=now)


TOOLS = [
    Tool(name="read_rules", run=read_rules, title="Read the rules", writes=False, annotations=_READ_ONLY),
    Tool(
        name="read_traceability",
        run=read_traceability,
        title="Read the traceability lists",
        writes=False,
        annotations=_READ_ONLY,
        parameters={
            "type": "object",
            "properties": {
                "day": {"type": "string", "description": "The day, written YYYY-MM-DD. Leave it out for today."}
            },
        },
    ),
]
