"""Research the person asks for, attached to a goal as a reference.

A reference is a title, a short summary, its sources and the path of the full document in the person's data folder. The AI
attaches it; every read of the goal returns it. It is a `:ResearchRef` record beside the goal, never a `:Node`, so no grid count
or audit counts it; the write is one `changed` event on the goal (op `attach_research`), so History shows who attached it and when.
"""

import json
from pathlib import PurePosixPath, PureWindowsPath

from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, events, ids, run
from intendora.ops.record import check_body

MAX_SUMMARY_WORDS = 120
FIELDS = ("node_id", "title", "summary", "sources", "path")


def _text(body, name, rule, message):
    value = body.get(name)
    if not isinstance(value, str) or not value.strip():
        raise Invalid(rule, message, name)
    return value.strip()


def _sources(body):
    value = body.get("sources")
    if not isinstance(value, list) or not all(isinstance(s, str) for s in value):
        raise Invalid("a_reference_needs_a_source", "Give the sources as a list of text.", "sources")
    kept = [s.strip() for s in value if s.strip()]
    if not kept:
        raise Invalid(
            "a_reference_needs_a_source", "Give at least one source: a link or the name of a book.", "sources"
        )
    return kept


def _path(body):
    value = body.get("path")
    if not isinstance(value, str) or not value.strip():
        raise Invalid(
            "a_path_stays_in_the_data_folder", "Give the path of the saved document, inside the data folder.", "path"
        )
    text = value.strip()
    parts = PurePosixPath(text.replace("\\", "/")).parts
    if (
        PurePosixPath(text).is_absolute()
        or PureWindowsPath(text).is_absolute()
        or text.startswith("~")
        or ".." in parts
    ):
        raise Refused(
            "a_path_stays_in_the_data_folder",
            "The path must be relative and stay inside the data folder: no leading slash and no '..'.",
            "path",
        )
    return text


def attach_research(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Attach one reference to a Goal. Refused (nothing written): another node type, no summary or one over 120 words, no source,
    a path that leaves the data folder."""
    key = check_body(body, FIELDS)
    node_id = _text(body, "node_id", "node_id_is_needed", "Say which goal the research is for.")
    title = _text(body, "title", "a_reference_needs_a_title", "Give the reference a title.")
    summary = _text(body, "summary", "a_reference_needs_a_summary", "Give a short summary of what the research found.")
    if len(summary.split()) > MAX_SUMMARY_WORDS:
        raise Invalid(
            "a_summary_is_at_most_120_words",
            "Keep the summary to 120 words; the full text goes in the saved document.",
            "summary",
        )
    sources = _sources(body)
    path = _path(body)
    command = {"node_id": node_id, "title": title, "summary": summary, "sources": sources, "path": path}

    def work(tx, ctx, before):
        del before  # the handler's signature is fixed; these are unused here
        rows = tx.query(q.NODE_BY_ID, {"id": node_id})
        if not rows:
            raise NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id")
        if "Goal" not in rows[0]["labels"]:
            raise Refused(
                "research_attaches_to_a_goal", "Research is attached to a goal, not to another kind of node.", "node_id"
            )
        event = events.append_event(
            tx, ctx, "attach_research", node_id=node_id, idempotency_key=key, after={"command": command}
        )
        tx.query(
            q.CREATE_RESEARCH_REF,
            {
                "props": {
                    "id": "r-" + ids.event_id()[2:],
                    "node_id": node_id,
                    "seq": event["seq"],
                    "title": title,
                    "summary": summary,
                    "sources_json": json.dumps(sources, ensure_ascii=False),
                    "path": path,
                    "added_by": ctx.actor,
                    "at": event["at"],
                }
            },
        )
        return {"replayed": False, "node_id": node_id, "path": path}, [event]

    return run.write(
        store, actor=actor, via=via, op="attach_research", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


def references_of(query, node_id):
    """The references of a goal, newest first: `[{title, summary, sources, path, added_by, at}]`."""
    return [
        {
            "title": r["props"]["title"],
            "summary": r["props"]["summary"],
            "sources": json.loads(r["props"]["sources_json"]),
            "path": r["props"]["path"],
            "added_by": r["props"]["added_by"],
            "at": r["props"]["at"],
        }
        for r in query(q.RESEARCH_REFS_OF, {"id": node_id})
    ]
