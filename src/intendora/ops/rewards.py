"""Rewards: only a Done of what matters earns one.

What matters: on a low-capacity day, a Habit of the worst-day list; otherwise a square on a live goal marked important; and with
nothing marked important anywhere, the first-ranked thing under each live goal. A Done that matters may carry a friendly line, the
Milestone it moves forward and the day's closing sentence, which comes only on the Done of the day's first square when that square is marked important. The Milestone and the sentence come once a day.

The line: the first Done that matters each day always gets one; after it a draw below the file's
`base_probability_after_first` does; never more than `daily_max` a day. The special moments (the first Done ever, a low-capacity day,
late night, early morning, the first of the day) fire whatever the draw, up to that cap, tried in that order, and one whose lines are
all used gives way to the next. Otherwise an arc's next step that is due comes before the pool. A line is never shown again within
`repeat_guard_days` of a kept Done that showed it (an undone Done gives it back); on a low-capacity day only `safe_on_low_day` lines
are drawn; `min_seen` waits for that many lines shown; a `weekday` line comes only on its day; an arc that requires
`ai_suggested` comes only on a Done of a node that came from an AI, or of one under such a goal. The lines are data
(`content/reward_lines.json`), read each time; nothing here knows a line. Each reward carries `line_id`, kept in the Done's event,
which is the chooser's whole memory.

`draw` and `pick` are the two places chance enters; a test puts its own in their place.
"""

import datetime
import json
import random
from pathlib import Path

from intendora import queries as q

POOL_FILE = Path(__file__).resolve().parents[1] / "content" / "reward_lines.json"
DEFAULTS = {"repeat_guard_days": 180, "daily_max": 3, "base_probability_after_first": 0.35}
WINDOWS = {"late_night": (22, 4), "early_morning": (4, 7)}  # a time line's hours when the line names none
DAY_LINE = "That was what mattered today. The rest is extra."


def draw():
    """A number in [0, 1)."""
    return random.random()


def pick(entries):
    """One entry of those offered."""
    return random.choice(entries)


def _file():
    try:
        data = json.loads(POOL_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _entries(group):
    group = [group] if isinstance(group, dict) else group if isinstance(group, list) else []
    return [
        e
        for e in group
        if isinstance(e, dict) and isinstance(e.get("id"), str) and isinstance(e.get("text"), str) and e["text"].strip()
    ]


def _in_window(window, hour):
    if not window:
        return True
    start, end = window
    return start <= hour < end if start < end else hour >= start or hour < end


def _stored(rows):
    out = []
    for row in rows:
        try:
            out.append(json.loads(row["after_json"] or "{}").get("reward") or {})
        except ValueError:
            out.append({})
    return out


def matters(tx, ctx, seen, node_id):
    """True when a Done of `node_id` is a Done of what matters today."""
    inputs = seen.get("inputs") if seen else None
    if not inputs:
        return False
    if ctx.today().isoformat() in {str(d)[:10] for d in inputs["low_days"]}:
        return node_id in inputs["worst"]
    if node_id not in inputs["live"]:
        return False
    if tx.query(q.REWARD_ANY_IMPORTANT)[0]["n"]:
        found = tx.query(q.NODE_BY_ID, {"id": node_id})
        return bool(found and found[0]["props"].get("important"))
    for row in tx.query(q.REWARD_RANK_FIRST, {"id": node_id}):
        if row["better"] == 0 and "Goal" in row["labels"] and row["parent"] in inputs["live"]:
            return True
    return False


def _came_from_an_ai(tx, node_id):
    """True when `node_id`, or a node it supports up its chain, carries `ai_suggested`."""
    seen, level = {node_id}, [node_id]
    while level:
        for cur in level:
            rows = tx.query(q.AI_SUGGESTED_OF, {"id": cur})
            if rows and rows[0]["tagged"] is True:
                return True
        nxt = []
        for cur in level:
            for row in tx.query(q.REWARD_UP, {"id": cur}):
                if row["id"] not in seen:
                    seen.add(row["id"])
                    nxt.append(row["id"])
        level = nxt
    return False


def _nearest_milestone(tx, node_id):
    """The title of the nearest Milestone `node_id` supports, going up one level at a time; None when there is none."""
    seen, level = {node_id}, [node_id]
    while level:
        nxt = []
        for cur in level:
            for row in tx.query(q.REWARD_UP, {"id": cur}):
                if row["id"] in seen:
                    continue
                seen.add(row["id"])
                if "Milestone" in row["labels"]:
                    return row["title"]
                nxt.append(row["id"])
        level = nxt
    return None


def _shown(tx):
    """`[(line_id or text, day)]` of every line a kept Done that mattered showed, oldest first."""
    out = []
    for row, reward in zip(rows := tx.query(q.REWARD_ALL), _stored(rows), strict=True):
        if reward.get("line"):
            out.append((reward.get("line_id") or reward["line"], datetime.date.fromisoformat(str(row["day"])[:10])))
    return out


def choose(tx, ctx, *, today, first_ever, low_day, tagged=False):
    """The entry `{id, text, ...}` of the line this Done shows, or None."""
    data = _file()
    if data is None:
        return None
    config = {**DEFAULTS, **(data.get("config") or {})}
    if sum(1 for r in today if r.get("line")) >= config["daily_max"]:
        return None
    on_day = ctx.today()
    shown = _shown(tx)
    recent = {key for key, day in shown if (on_day - day).days < config["repeat_guard_days"]}
    seen = len(shown)

    hour = ctx.clock().hour
    weekday = on_day.strftime(
        "%a"
    ).lower()  # the person's day (the day-start setting decides it), the day this Done is recorded for

    def fresh(e):
        # a line that names a weekday or a time of day comes only on that weekday and in those hours
        return (
            e["id"] not in recent
            and e["text"] not in recent
            and (not low_day or e.get("safe_on_low_day") is True)
            and e.get("weekday") in (None, weekday)
            and _in_window(e.get("time_window"), hour)
        )

    special = data.get("special") or {}
    moments = [
        m
        for m, now in (
            ("first_done", first_ever),
            ("worst_day", low_day),
            ("late_night", True),
            ("early_morning", True),
            ("first_of_day", not today),
        )
        if now
    ]
    for moment in moments:
        offered = [
            e
            for e in _entries(special.get(moment))
            if fresh(e) and _in_window(e.get("time_window") or WINDOWS.get(moment), hour)
        ]
        if offered:
            return pick(offered)
    if today and draw() >= config["base_probability_after_first"]:
        return None
    due = []
    for arc in data.get("arcs") or []:
        steps = _entries(arc.get("steps"))
        told = {s["id"] for s in steps} & {key for key, _ in shown}
        nxt = next((s for s in steps if s["id"] not in told), None)
        if nxt is None or seen < (arc.get("min_seen") or 0) or not fresh(nxt):
            continue
        if arc.get("requires_tag") is not None and not (arc["requires_tag"] == "ai_suggested" and tagged):
            continue  # the one tag the store keeps is `ai_suggested`
        if low_day and arc.get("safe_on_low_day") is not True:
            continue
        last = max((day for key, day in shown if key in told), default=None)
        if last is not None and (on_day - last).days < (arc.get("min_days_between") or 0):
            continue
        due.append(nxt)
    if due:
        return pick(due)
    offered = [e for e in _entries(data.get("pool")) if fresh(e) and seen >= (e.get("min_seen") or 0)]
    return pick(offered) if offered else None


def reached_line():
    """The text of one line for the moment a Goal or Milestone is reached, drawn like a first Done's; None when the file has none."""
    offered = _entries(((_file() or {}).get("special") or {}).get("reached"))
    return pick(offered)["text"] if offered else None


def reward_for(tx, ctx, seen, node_id):
    """`{line, line_id, milestone, day_line}` for a Done of `node_id` about to be written, or None when it does not matter."""
    today = _stored(tx.query(q.REWARD_TODAY, {"day": ctx.today()}))
    first = any(n.get("suggested_next") and n["node_id"] == node_id for n in seen.get("nodes") or [])
    found = tx.query(q.NODE_BY_ID, {"id": node_id}) if first else []
    marked = bool(found and found[0]["props"].get("important"))
    day_line = first and marked and not any(r.get("day_line") for r in today)
    first_ever = not tx.query(
        q.REWARD_EVER_DONE
    )  # the very first Done of the store's life: an Undo does not give it back, so a redo is never the first
    counts = matters(
        tx, ctx, seen, node_id
    )  # the closing sentence needs a Done that matters, and a first square the person marked
    if not counts and not first_ever:
        return None
    low_days = ((seen or {}).get("inputs") or {}).get("low_days") or []
    low_day = ctx.today().isoformat() in {str(d)[:10] for d in low_days}
    tagged = _came_from_an_ai(tx, node_id)
    entry = choose(tx, ctx, today=today, first_ever=first_ever, low_day=low_day, tagged=tagged)
    if not counts:  # a first Done of a square nobody marked as what matters: his sentence, and nothing else
        return {
            "line": entry["text"] if entry else None,
            "line_id": entry["id"] if entry else None,
            "milestone": None,
            "day_line": None,
        }
    named = any(r.get("milestone") for r in today)
    return {
        "line": entry["text"] if entry else None,
        "line_id": entry["id"] if entry else None,
        "milestone": None if named else _nearest_milestone(tx, node_id),
        "day_line": DAY_LINE if day_line else None,
    }
