"""The four session tools of the connector: read the session, save a draft, open a session, pass the optional one (slice 5c).

Each tool calls its operation with the caller the wrapper worked out: the connection, the actor `agent:<slug>` and the via
`ai:<connection id>`. Nothing here makes a draft final; keeping a session happens in the app.
"""

from intendora.mcp import Tool
from intendora.ops import setup_read, setup_write

_SESSION = {"type": ["integer", "string"], "description": "The part of the setup, by its name in the script, such as centre, ring, start, block, routine, another-goal or first-day."}
_SCOPE = {"type": "string", "description": "`centre`, or the id of the goal the part is about (as the block part is)."}


def _schema(properties, required=()):
    return {"type": "object", "properties": properties, "required": list(required)}


def _given(arguments):
    """The arguments the caller sent, without the ones left empty."""
    return {k: v for k, v in arguments.items() if v is not None}


def read_session_script(store, caller, session=None, scope=None):
    """Where the setup starts, for example when the person says Set up my Intendora. Reads a part of the setup: its questions, the answers drafted so far, the next question and where it stands."""
    out = setup_read.read_session_script(
        store, actor=caller["actor"], via=caller["via"], connection=caller["connection"], session=session, scope=scope
    )
    # a question object reaches the AI exactly as the script file has it: what a question offers is named beside the questions
    offered = {}
    kept = []
    for question in out.get("questions") or []:
        if isinstance(question, dict) and "offered_items" in question:
            offered[question["id"]] = question["offered_items"]
            question = {k: v for k, v in question.items() if k != "offered_items"}
        kept.append(question)
    if offered:
        out = {**out, "questions": kept, "offered_items": offered}
    return out


def save_draft(store, caller, **arguments):
    """Save the person's answer to one question as a draft, in their own words, or a suggested wording, a skip or `That is all`."""
    return setup_write.save_draft(
        store, _given(arguments), actor=caller["actor"], via=caller["via"], connection=caller["connection"]
    )


def open_session(store, caller, session=None, scope=None):
    """Open a part of the setup and say where it stands."""
    return setup_write.open_session(
        store,
        _given({"session": session, "scope": scope}),
        actor=caller["actor"],
        via=caller["via"],
        connection=caller["connection"],
    )


def skip_session(store, caller, session=None):
    """Pass the optional help part, when the person chooses to pass it; nothing is recorded in it."""
    return setup_write.skip_session(
        store, _given({"session": session}), actor=caller["actor"], via=caller["via"], connection=caller["connection"]
    )


TOOLS = [
    Tool(
        name="read_session_script",
        run=read_session_script,
        title="Read the setup session and where it stands",
        writes=False,
        annotations={"readOnlyHint": True, "openWorldHint": False},
        parameters=_schema(
            {
                "session": {**_SESSION, "description": "The part to read, by name. Leave it out for the next part."},
                "scope": {**_SCOPE, "description": "For the block part, the id of the related goal. Leave it out for the others."},
            }
        ),
    ),
    Tool(
        name="save_draft",
        run=save_draft,
        title="Save an answer as a draft",
        writes=True,
        annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        parameters=_schema(
            {
                "session": _SESSION,
                "question": {"type": "string", "description": "The question's id, such as 1.4a."},
                "item": {"type": "string", "default": "0", "description": '"0" for one answer, "1" to "n" for a repeated one, or the thing named.'},
                "scope": {**_SCOPE, "default": "centre"},
                "value": {"description": "The person's answer, in the shape the question describes."},
                "suggestion": {"description": "Your own suggested wording; the person's answer stays separate from it."},
                "use_suggestion": {"type": "boolean", "description": "True when the person said in the chat to use your suggested wording."},
                "skip": {"type": "boolean", "description": "True to pass an optional question."},
                "that_is_all": {"type": "boolean", "description": "True when the person has nothing more to add to a repeated question."},
                "base_rev": {"type": "integer", "default": 0, "description": "The `rev` of the draft you last read; 0 when you did not read it."},
            },
            required=["question"],
        ),
    ),
    Tool(
        name="open_session",
        run=open_session,
        title="Open a setup session",
        writes=True,
        annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
        parameters=_schema({"session": _SESSION, "scope": _SCOPE}, required=["session"]),
    ),
    Tool(
        name="skip_session",
        run=skip_session,
        title="Pass the optional Session 7",
        writes=True,
        annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
        parameters=_schema({"session": _SESSION}, required=["session"]),
    ),
]
