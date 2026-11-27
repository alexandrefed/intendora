"""The first tool: the method guide, as the connector's AI reads it before it helps with anything."""

from intendora import content
from intendora.mcp import Tool


def guide_body():
    """The guide after its frontmatter's closing `---` line."""
    lines = content.guide_text().split("\n")
    if lines and lines[0] == "---" and "---" in lines[1:]:
        lines = lines[lines.index("---", 1) + 1 :]
    return "\n".join(lines).lstrip("\n")


def read_method_guide(store, caller):
    return {"guide": guide_body()}


TOOLS = [
    Tool(
        name="read_method_guide",
        run=read_method_guide,
        title="Read the Intendora method guide",
        writes=False,
        annotations={"readOnlyHint": True, "openWorldHint": False},
    )
]
