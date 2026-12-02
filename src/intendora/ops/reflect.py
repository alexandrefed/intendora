"""The morning lines: `save_reflection` and `read_reflections` (architecture Appendix C, B1).

A save writes one `reflection` event on Settings about the person's yesterday, holding exactly the lines kept. A later
save about the same day writes another event; the highest `seq` is that day's entry and earlier events stay in History.
"""

import json
from datetime import timedelta

from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, events, run
from intendora.ops.day import parse_date
from intendora.ops.record import check_body

LINES = ("sleep", "went_well", "differently")


def _lines(body):
    """The lines kept: text, trimmed, and only those that say something."""
    kept = {}
    for name in LINES:
        value = body.get(name)
        if value is None:
            continue
        if not isinstance(value, str):
            raise Invalid(f"{name}_is_text", f"'{name}' is text.", name)
        if value.strip():
            kept[name] = value.strip()
    return kept


def save_reflection(store, body, *, actor, via, now=None, connection=None, centre=None):
    key = check_body(body, LINES)
    kept = _lines(body)

    def work(tx, ctx, before):  # noqa: ARG001
        about = ctx.today() - timedelta(days=1)
        if not kept and not tx.query(q.REFLECTION_ON_DAY, {"day": about}):
            return {"replayed": False, "saved": False}, []  # nothing to say and nothing to replace
        event = events.append_event(
            tx, ctx, "save_reflection", on_settings=True, kind="reflection", about_day=about, after=kept,
            idempotency_key=key,
        )  # fmt: skip
        return {"replayed": False, "saved": True, "about_day": about.isoformat()}, [event]

    def same(first):
        try:
            return json.loads(first["after_json"] or "null") == kept
        except ValueError:
            return False

    return run.write(
        store, actor=actor, via=via, op="save_reflection", idempotency_key=key, work=work, now=now,
        connection=connection, centre=centre, matches=same,
    )  # fmt: skip


def read_reflections(store, from_day, to_day):
    """The latest entry for each day from `from_day` to `to_day`, both included: `[{about_day, sleep, ..., event_id}]`."""
    latest = {}
    for r in store.query(q.REFLECTIONS_BETWEEN, {"from_day": parse_date(from_day), "to_day": parse_date(to_day)}):
        latest[str(r["about_day"])[:10]] = r  # ordered by seq: the last one of a day wins
    out = []
    for day in sorted(latest):
        lines = json.loads(latest[day]["after_json"] or "{}")
        out.append({"about_day": day, **{n: lines.get(n) for n in LINES}, "event_id": latest[day]["id"]})
    return out


# ---------------------------------------------------------------- a pause after a reached Goal or Milestone (excellence brief 4)
PAUSE_LINES = ("went_well", "differently")


def save_pause(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Keep what went well and what the person would do differently as one reflection on the Goal or Milestone; both empty, nothing.

    It is the person's own, never a count: no square, colour or review reads it; History shows it."""
    key = check_body(body, ("node_id", *PAUSE_LINES))
    node_id = body.get("node_id")
    if not isinstance(node_id, str) or not node_id:
        raise Invalid("a_pause_names_its_goal", "Say which goal or milestone the pause is for.", "node_id")
    kept = {}
    for name in PAUSE_LINES:
        value = body.get(name)
        if value is not None and not isinstance(value, str):
            raise Invalid("a_pause_line_is_text", "Each line of the pause is text.", name)
        if isinstance(value, str) and value.strip():
            kept[name] = value.strip()
    if actor != "person":
        raise Refused("only_the_person_writes_a_pause", "Only you write a pause, in your app.", "node_id")

    def work(tx, ctx, _before):
        rows = tx.query(q.NODE_BY_ID, {"id": node_id})
        if not rows:
            raise NotFound("no_such_node", "That goal was not found.", "node_id")
        if not ({"Goal", "Milestone"} & set(rows[0]["labels"])):
            raise Refused(
                "a_pause_is_for_a_goal_or_a_milestone", "A pause follows a goal or a milestone you reached.", "node_id"
            )
        if not kept:
            return {"replayed": False, "saved": False}, []  # leaving both lines empty records nothing
        event = events.append_event(
            tx, ctx, "save_pause", node_id=node_id, kind="reflection", after=kept, idempotency_key=key
        )  # fmt: skip
        return {"replayed": False, "saved": True, "node_id": node_id}, [event]

    return run.write(
        store, actor=actor, via=via, op="save_pause", idempotency_key=key, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
