"""What the parts of script 2.0 share when they are kept: the related goals as they stand, a goal finished and made live, the advice that comes once, a goal or Habit made in the build.

A node a build makes itself (a related Goal with `unfinished`, a Habit with the handle it was named by) is created here with `nodes.put_node`, because the engine writes only the keys of
the grid file; the build then returns the same node by its id with one more field, so the engine's own write counts it as written and records the change.
"""

from intendora import queries as q
from intendora.ops import nodes

OP = "keep_session"
THRESHOLD = 3  # the advice line is for the fourth live goal
ADVICE = "few_at_a_time"
LIVE_RELATED = (
    "MATCH (g:Goal)-[r:SUPPORTS]->(c:Goal {centre: true}) "
    "WHERE r.ended_at IS NULL AND g.archived_at IS NULL AND g.live = true RETURN g.id AS id"
)
MAX_RANK = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $parent}) WHERE r.ended_at IS NULL AND r.rank IS NOT NULL "
    "RETURN max(r.rank) AS top"
)
SET_LEVERAGE = (
    "MATCH (:Node {id: $child})-[r:SUPPORTS]->(:Node {id: $parent}) WHERE r.ended_at IS NULL "
    "SET r.leverage = $leverage RETURN count(r) AS n"
)
NO_TEST = "a test of done or the ongoing mark"


def text(value):
    return value if isinstance(value, str) and value.strip() else None


def as_list(value):
    return value if isinstance(value, list) else []


def related(tx):
    """`{goal id: props}` of the goals that support the centre, in rank order."""
    return {r["id"]: r["props"] for r in tx.query(q.RELATED_GOALS_OF_THE_CENTRE)}


def is_unfinished(props):
    """A related goal that has no test of done and no ongoing mark yet holds its square and is not live."""
    return props.get("unfinished") is True or (not props.get("test_of_done") and not props.get("ongoing"))


def is_live(props):
    return props.get("live") is True


def next_rank(tx, parent):
    rows = tx.query(MAX_RANK, {"parent": parent})
    top = rows[0]["top"] if rows else None
    return (top or 0) + 1


def finish(spec, answer):
    """Give a goal spec its test of done, or the ongoing mark for the answer `ongoing`, and clear `unfinished`."""
    if answer == "ongoing":
        spec["ongoing"] = True
    else:
        spec["test_of_done"] = answer
    spec["unfinished"] = False
    return spec


def made_live(h, drafts, goal_id, props, item=None, scope=None):
    """`(spec, held)`: the spec that makes one related goal live (with its 4.4 when it is unfinished), or the held-back entry saying what it lacks."""
    spec = {"id": goal_id, "type": "Goal", "live": True}
    if not is_unfinished(props):
        if props.get("unfinished") is True:
            spec["unfinished"] = False
        return spec, None
    answer = text(h.answered(drafts, "4.4", item or goal_id, scope))
    if answer is None:
        key = h.key("4.4", item or goal_id, scope or h.scope)
        return None, {"key": key, "missing": NO_TEST, "keys": [key] if key in drafts else []}
    return finish(spec, answer), None


def advice(tx, ctx, newly_live, parked=()):
    """`{say_once, settings}` when this Keep makes a fourth goal live and the line has not been said yet, else `{}`; no Keep is ever refused for the number."""
    if not newly_live:
        return {}
    stored = (tx.query(q.GET_SETTINGS) or [{"props": {}}])[0]["props"]
    if stored.get("few_at_a_time_said_on") is not None:
        return {}
    live = {r["id"] for r in tx.query(LIVE_RELATED)}
    after = (live | set(newly_live)) - set(parked)
    if len(after) <= THRESHOLD or set(newly_live) <= live:
        return {}
    return {"say_once": ADVICE, "settings": {"few_at_a_time_said_on": ctx.today().isoformat()}}


def merged(out, extra):
    """Add `advice`'s `say_once` and settings to a build's result."""
    if extra.get("say_once"):
        out["say_once"] = extra["say_once"]
        out["settings"] = {**(out.get("settings") or {}), **extra["settings"]}
    return out


def create_goal(tx, ctx, goal_id, title, handle=None):
    """A related Goal as `Keep` makes it, with no test of done. Returns the spec the engine writes on top (`unfinished`), so the change is counted and recorded."""
    if tx.query(
        q.NODE_BY_ID, {"id": goal_id}
    ):  # a part kept again: the goal it made is edited (its title), not made again
        return {"id": goal_id, "type": "Goal", "title": title}
    nodes.put_node(tx, ctx, nodes.node_properties({"id": goal_id, "type": "Goal", "title": title}), "Goal", None, op=OP)
    spec = {"id": goal_id, "type": "Goal", "unfinished": True}
    if handle is not None:
        spec["setup_handle"] = handle  # the later parts name the goal by it while a draft still does
    return spec


def seq_now(tx):
    return tx.query(q.GET_SEQ)[0]["seq"]


def came_through(tx, drafts, seq):
    """The AI name on the events a build wrote itself since `seq`, as the engine puts it on the rest (the names of the drafts the build read)."""
    names = sorted({n for d in drafts.values() for n in d["came_through"]})
    if names:
        for event in tx.query(q.KEEP_EVENTS_SINCE, {"seq": seq}):
            tx.query(q.KEEP_SET_CAME_THROUGH, {"id": event["id"], "names": names})


def flatten_schedule(schedule):
    """The four stored fields of a Habit's schedule."""
    schedule = schedule or {"kind": "daily"}
    out = {"schedule_kind": schedule["kind"]}
    if schedule["kind"] == "weekdays":
        out["schedule_weekdays"] = list(schedule["weekdays"])
    if schedule["kind"] == "monthly":
        out["schedule_nth"] = schedule.get("nth") if schedule.get("nth") is not None else 1
        out["schedule_weekday"] = schedule.get("weekday") or "monday"
    return out


def _live_link_between(tx, child, parent):
    """The live SUPPORTS link of `child` under `parent`, or None."""
    rows = tx.query(q.KEEP_SUPPORTS_BETWEEN, {"from_id": child, "to_id": parent})
    return next((r["props"] for r in rows if r["props"].get("ended_at") is None), None)


def create_habit(tx, ctx, shape, handle):
    """A Habit as `Keep` makes it (a Habit cannot exist without its minimum, so it is made whole). Returns the spec the engine writes on top: the handle the Habit was named by
    (`draft:<key>`, `new:6.1.<p>`, `new:6.6.0`), which a later part (6.2, 6.8) uses to find it once the drafts are gone."""
    if tx.query(q.NODE_BY_ID, {"id": shape["id"]}):  # a part kept again: the Habit it made is edited, not made again
        edit = {k: v for k, v in shape.items() if k not in ("schedule", "id")}
        return {"id": shape["id"], "type": "Habit", **edit, **flatten_schedule(shape.get("schedule"))}
    nodes.put_node(tx, ctx, nodes.node_properties({"type": "Habit", **shape}), "Habit", None, op=OP)
    return {"id": shape["id"], "type": "Habit", "setup_handle": handle}
