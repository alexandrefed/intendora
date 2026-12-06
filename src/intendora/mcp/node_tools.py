"""The two node reads of the connector, `read_node` and `read_grid`, and the one write that hangs research on a goal, `attach_research`.

Both only read, and say what the page says for the same node: `read_node` is `ops.node_read.read_node`, `read_grid` is the body of
`ops.page_grid.page_grid`. An unknown id is the one refusal shape (`no_such_node`); a grid is centred on a Goal or a Milestone only.
The result passes through the wrapper's one privacy filter like every other tool.
"""

from intendora import queries as q
from intendora.mcp import Tool
from intendora.ops import Invalid, NotFound, node_read, page_grid, research_refs

_READ_ONLY = {"readOnlyHint": True, "openWorldHint": False}
_NODE_ID = {
    "type": "object",
    "properties": {"node_id": {"type": "string", "description": "The id of the node."}},
    "required": ["node_id"],
}


def read_node(store, caller, node_id, now=None):
    """Read one node of any kind: its own fields, every link that touches it with its reason and who wrote the reason, what has left its grid and what waits for a position under it."""
    return node_read.read_node(store, node_id, actor=caller["actor"], via=caller["via"], now=now)


def read_grid(store, caller, node_id=None, now=None):
    """Read the 9x9 grid centred on a Goal or a Milestone: its own block in the middle, the block of each child that has children around it, and the path up to the centre Goal."""
    del caller  # unused: the signature is fixed by its callers
    if (
        not isinstance(node_id, str) or not node_id
    ):  # a missing required argument is a refusal like the others, not an internal error
        raise Invalid("node_id_is_needed", "Say which node: node_id is required.", "node_id")
    found = store.query(q.NODE_BY_ID, {"id": node_id})
    if not found or found[0]["props"].get("archived_at") is not None:
        raise NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id")
    if not any(t in found[0]["labels"] for t in ("Goal", "Milestone")):
        raise Invalid(
            "a_grid_is_centred_on_a_goal_or_milestone", "A grid is centred on a Goal or a Milestone.", "node_id"
        )
    body = page_grid.page_grid(store, node_id, now=now)
    body.pop("ok", None)
    return body


def attach_research(
    store,
    caller,
    node_id=None,
    title=None,
    summary=None,
    sources=None,
    path=None,
    idempotency_key=None,
    now=None,
    **more,
):
    """Attach research to a goal. Use it when the person asks you for research on a goal. First save the full document as a file in the person's data folder, then call this with its title, a summary of at most 120 words, the sources (a link or a book, at least one) and the file's path inside the data folder (relative, no '..'). The goal then shows the reference, and anyone reading the goal gets the summary and the path."""
    body = {
        k: v
        for k, v in {
            "node_id": node_id,
            "title": title,
            "summary": summary,
            "sources": sources,
            "path": path,
            "idempotency_key": idempotency_key,
            **more,
        }.items()
        if v is not None
    }
    return research_refs.attach_research(
        store, body, actor=caller["actor"], via=caller["via"], now=now, connection=caller["connection"]
    )


_WRITE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}


TOOLS = [
    Tool(
        name="read_node",
        run=read_node,
        title="Read a node",
        writes=False,
        annotations=_READ_ONLY,
        parameters=_NODE_ID,
    ),
    Tool(
        name="read_grid",
        run=read_grid,
        title="Read a goal's grid",
        writes=False,
        annotations=_READ_ONLY,
        parameters=_NODE_ID,
    ),
    Tool(
        name="attach_research",
        run=attach_research,
        title="Attach research to a goal",
        writes=True,
        annotations=_WRITE,
        parameters={
            "type": "object",
            "properties": {
                "node_id": {"type": "string", "description": "The Goal the research is for."},
                "title": {"type": "string", "description": "A short title for the research."},
                "summary": {"type": "string", "description": "What the research found, in at most 120 words."},
                "sources": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "At least one: a link, or the name of a book with its chapter.",
                },
                "path": {
                    "type": "string",
                    "description": "Where the full document is saved, relative to the person's data folder, with no '..'.",
                },
                "idempotency_key": {
                    "type": "string",
                    "description": "A new key for each change, the same one when you retry it.",
                },
            },
            "required": ["node_id", "title", "summary", "sources", "path", "idempotency_key"],
        },
    ),
]
