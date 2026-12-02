"""When a Goal or Milestone is ready to confirm (architecture 9.1, Readiness). Computed on every read, never stored (AD-4).

Two small named queries, then the rules in Python: the nodes beneath (live links, however they are placed), and how each
Step was resolved. Ready means at least one supporter counts and none is open.
"""

from intendora import queries as q


def _counts(event, seen):
    """A done counts when the person made it (through an AI only once seen), or when it was acknowledged as accepted."""
    if event["kind"] != "done":
        return False
    if event["ack"] == "accepted":
        return True
    if event["actor"] != "person":
        return False
    return not (event["via"] or "").startswith("ai:") or event["seq"] <= seen


def _how_resolved(events, seen):
    """`done`, `skipped` or `open` for a Step from its effective done and skipped events."""
    if any(_counts(e, seen) for e in events):
        return "done"
    return "skipped" if any(e["kind"] == "skipped" for e in events) else "open"


def _supporter(row, events, seen):
    """`done`, `open`, or None when it neither gates nor counts (skipped, ongoing, parked)."""
    labels, props = row["labels"], row["props"]
    if "Habit" in labels:
        return None
    if "Step" in labels:
        how = _how_resolved(events.get(row["id"], []), seen)
        return None if how == "skipped" else how
    if "Quest" in labels:
        if props.get("delivered_at") is not None:
            return "done"
        steps = [_how_resolved(events.get(s, []), seen) for s in row["steps"]]
        if not steps:
            return "open"
        live = [h for h in steps if h != "skipped"]
        if not live:
            return None  # every Step was skipped: nothing left to gate
        return "done" if all(h == "done" for h in live) else "open"
    if props.get("ongoing") or props.get("live") is False:  # a Goal or Milestone: ongoing or parked never gates
        return None
    return "done" if props.get("status") == "achieved" else "open"


def _load(query, ids, *, habits=False):
    """The supporters beneath `ids` (live links, however placed), each with its Quest's Steps, the events that decide them and
    the seen mark. Habits gate nothing, so their events are read only when `habits` asks."""
    rows = query(q.READINESS_SUPPORTERS, {"ids": ids}) if ids else []
    if not rows:
        return rows, {}, 0
    stored = query(q.GET_SETTINGS)
    seen = int((stored[0]["props"].get("ai_seen_through_seq") or 0) if stored else 0)
    steps_of = {}  # a child's live, positioned Steps (a Quest's), as the pattern comprehension used to return them
    for r in query(q.QUEST_STEPS, {"ids": sorted({r["id"] for r in rows})}):
        steps_of.setdefault(r["quest"], []).append(r["step"])
    for r in rows:
        r["steps"] = steps_of.get(r["id"], [])
    step_ids = sorted({s for r in rows for s in (*r["steps"], r["id"]) if habits or "Habit" not in r["labels"]})
    events = {}
    for e in query(q.READINESS_EVENTS, {"ids": step_ids}) if step_ids else []:
        events.setdefault(e["id"], []).append(e)
    return rows, events, seen


def supporters(query, ctx, node_id):  # noqa: ARG001
    """`[(row, verdict, counting_events)]` for what supports one node: `done`, `open`, or None when the supporter neither gates
    nor counts (a Habit, a skipped Step, an ongoing or parked Goal). `counting_events` are the done events that count for it
    (a Quest's are those of its Steps), so the confirmation sheet shows exactly what readiness weighs."""
    rows, events, seen = _load(query, [node_id], habits=True)
    out = []
    for r in rows:
        mine = [e for sid in (r["steps"] or [r["id"]]) for e in events.get(sid, [])]
        out.append((r, _supporter(r, events, seen), [e for e in mine if _counts(e, seen)]))
    return out


def readiness(query, ctx, node_ids):  # noqa: ARG001
    """`{id: bool}` for these Goals and Milestones (the caller leaves out parked and achieved squares)."""
    ids = sorted(set(node_ids))
    out = {i: False for i in ids}
    rows, events, seen = _load(query, ids)
    if not rows:
        return out
    verdicts = {}
    for r in rows:
        verdicts.setdefault(r["parent"], []).append(_supporter(r, events, seen))
        props = r["parent_props"]
        if props.get("ongoing") or props.get("status") == "achieved" or props.get("archived_at") is not None:
            verdicts[r["parent"]].append("open")
    for parent, seen_verdicts in verdicts.items():
        out[parent] = "done" in seen_verdicts and "open" not in seen_verdicts
    return out
