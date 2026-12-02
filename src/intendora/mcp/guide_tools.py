"""The first tool: the method guide, as the connector's AI reads it before it helps with anything."""

from intendora import content
from intendora.mcp import Tool
from intendora.ops import NotFound


def guide_body():
    """The guide after its frontmatter's closing `---` line."""
    return content.guide_body()


def read_method_guide(store, caller, session=None):  # noqa: ARG001
    # the whole guide; with `session` (a part's name), only the guide sections that part names, each the guide's own words
    if session is None:
        return {"guide": guide_body()}
    from intendora.ops import setup_position as position

    part = position.part_of(content.load_script(), session)
    if part is None:
        raise NotFound("no_such_session", f"There is no part '{session}'.", "session")
    return {"method": content.method_for(part)}


TOOLS = [
    Tool(
        name="read_method_guide",
        run=read_method_guide,
        title="Read the Intendora method guide",
        writes=False,
        annotations={"readOnlyHint": True, "openWorldHint": False},
        parameters={
            "type": "object",
            "properties": {
                "session": {
                    "type": "string",
                    "description": "A part's name, for only the guide sections that part uses. Leave it out for the whole guide.",
                }
            },
            "required": [],
        },
    )
]
