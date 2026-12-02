"""The four session tools of the connector: read the session, save a draft, open a session, pass the optional one (slice 5c).

Each tool calls its operation with the caller the wrapper worked out: the connection, the actor `agent:<slug>` and the via
`ai:<connection id>`. Nothing here makes a draft final; keeping a session happens in the app.
"""

from intendora import content
from intendora.mcp import Tool
from intendora.ops import OpError, setup_read, setup_write

_SESSION = {
    "type": ["integer", "string"],
    "description": "The part of the setup, by its name in the script, such as centre, ring, start, block, routine (the Habits of one goal), another-goal or first-day.",
}
_SCOPE = {"type": "string", "description": "`centre`, or the id of the goal the part is about (as the block part is)."}


def _schema(properties, required=()):
    return {"type": "object", "properties": properties, "required": list(required)}


def _given(arguments):
    """The arguments the caller sent, without the ones left empty."""
    return {k: v for k, v in arguments.items() if v is not None}


# the part's fields the AI is served beside a step: what the part is for, what is good enough, who decides, what an AI may do, its time and moment
PART_FOR_THE_AI = frozenset(
    {
        "id",
        "label",
        "title",
        "purpose",
        "minutes",
        "optional",
        "moment",
        "scope",
        "repeat",
        "keep",
        "good_enough",
        "person_decides",
        "ai_may",
        "ends_setup",
    }
)
STEP = (
    "why",
    "question",
    "how",
    "answer_shape",
    "ai",
    "position",
)  # one step: the current question and what the AI needs for it


def _file_question(qid):
    """The question's own object from the script file (a part's questions, its branches', and the captures), or None."""
    if qid is None:
        return None
    script = content.load_script()
    for part in script["sessions"]:
        for question in [*part["questions"], *[x for b in part.get("branches", []) for x in b.get("questions", [])]]:
            if question["id"] == qid:
                return question
    return next((x for x in script.get("captures", []) if x["id"] == qid), None)


def _step(out):
    """The step a whole-part read names: `{why, question, how, answer_shape, ai, position}`; at the end of a part, question None and empty how."""
    position = out.get("position") or {}
    question = _file_question(position.get("question_id"))
    return {
        "why": question.get("why") if question else None,
        "question": question,
        "how": content.how_for(question),
        "answer_shape": question.get("answer_shape") if question else None,
        "ai": question.get("ai") if question else None,
        "ai_note": question.get("ai_note") if question else None,
        "position": position,
    }


def _whole(store, caller, session=None, scope=None):
    return setup_read.read_session_script(
        store, actor=caller["actor"], via=caller["via"], connection=caller["connection"], session=session, scope=scope
    )


def read_session_script(store, caller, session=None, scope=None):
    """Where the setup starts, for example when the person says Set up my Intendora. Answers the current step of a part alone: why it is asked,
    the question, how to ask it (the guide's own words), the shape of the answer and where it stands; save_draft then carries the next step."""
    out = _whole(store, caller, session, scope)
    if "position" not in out:  # nothing waits (the setup done, or nothing at its moment): said as the read says it
        return {k: v for k, v in out.items() if k not in ("questions", "method")}
    step = _step(out)
    qid = (step["question"] or {}).get("id")
    served = next((x for x in out.get("questions") or [] if isinstance(x, dict) and x.get("id") == qid), None)
    extra = {}
    if served is not None and "offered_items" in served:  # what this question offers, beside it (6.1's items)
        extra["offered_items"] = {qid: served["offered_items"]}
    rest = {k: v for k, v in out.items() if k not in ("questions", "method", "position")}
    if isinstance(
        rest.get("session"), dict
    ):  # what steers the AI in this part; its questions, branches and the page's notes are not pushed
        rest["session"] = {k: v for k, v in rest["session"].items() if k in PART_FOR_THE_AI}
    return {**rest, **extra, **step}


def _next_step(store, caller, arguments):
    try:
        return _step(_whole(store, caller, arguments.get("session"), arguments.get("scope")))
    except OpError:
        return None


def save_draft(store, caller, **arguments):
    """Save the person's answer to one question as a draft, in their own words, or a suggested wording, a skip or `That is all`."""
    # the answer carries the next step (`next`, the same fields a read gives); a refusal names the same step again (`detail.step`)
    given = _given(arguments)
    try:
        saved = setup_write.save_draft(
            store, given, actor=caller["actor"], via=caller["via"], connection=caller["connection"]
        )
    except OpError as exc:
        step = _next_step(store, caller, given)
        if step is not None:  # the six fields of the step exactly; its note beside it
            exc.detail = {**(exc.detail or {}), "step": {k: step[k] for k in STEP}, "ai_note": step.get("ai_note")}
        raise
    nxt = _next_step(store, caller, given)
    return {**saved, "next": nxt} if nxt is not None else saved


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
                "scope": {
                    **_SCOPE,
                    "description": "For the block part, the id of the related goal. Leave it out for the others.",
                },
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
                "item": {
                    "type": "string",
                    "default": "0",
                    "description": '"0" for one answer, "1" to "n" for a repeated one, or the thing named.',
                },
                "scope": {**_SCOPE, "default": "centre"},
                "value": {"description": "The person's answer, in the shape the question describes."},
                "suggestion": {
                    "description": "Your own suggested wording; the person's answer stays separate from it."
                },
                "use_suggestion": {
                    "type": "boolean",
                    "description": "True when the person said in the chat to use your suggested wording.",
                },
                "skip": {"type": "boolean", "description": "True to pass an optional question."},
                "that_is_all": {
                    "type": "boolean",
                    "description": "True when the person has nothing more to add to a repeated question.",
                },
                "base_rev": {
                    "type": "integer",
                    "default": 0,
                    "description": "The `rev` of the draft you last read; 0 when you did not read it.",
                },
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
