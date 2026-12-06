"""The first tool: the method guide, as the connector's AI reads it before it helps with anything."""

from intendora import content
from intendora.mcp import Tool
from intendora.ops import guide_graph, ids


def guide_body():
    """The guide after its frontmatter's closing `---` line."""
    return content.guide_body()


def read_method_guide(store, caller):
    del caller, store  # unused: the signature is fixed by its callers
    return {"guide": guide_body()}


def edit_guide(store, caller, key, field, words, why):
    """Change the words of one guide question or part, and record who, when and why. The owner reviews the diff before anything ships."""
    body = {"key": key, "field": field, "value": words, "why": why, "idempotency_key": ids.idempotency_key("guide")}
    return guide_graph.edit(store, body, actor=caller["actor"], via=caller["via"], connection=caller.get("connection"))


TOOLS = [
    Tool(
        name="read_method_guide",
        run=read_method_guide,
        title="Read the Intendora method guide",
        writes=False,
        annotations={"readOnlyHint": True, "openWorldHint": False},
        parameters={
            "type": "object",
            "properties": {},
            "required": [],
        },
    ),
    Tool(
        name="edit_guide",
        run=edit_guide,
        title="Change the words of a guide question or part",
        writes=True,
        annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
        parameters={
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "The id of the question or of the part."},
                "field": {
                    "type": "string",
                    "description": "The text field to change: text, why or ai_note of a question; title or purpose of a part.",
                },
                "words": {"type": "string", "description": "The new words."},
                "why": {"type": "string", "description": "Why the words change. Kept with who changed them and when."},
            },
            "required": ["key", "field", "words", "why"],
        },
    ),
]
