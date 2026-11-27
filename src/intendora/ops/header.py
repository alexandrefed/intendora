"""The day header (architecture 9.3): everything above the grid, computed on every read and never stored.

The header of a day comes from the day's own projection (counts, the reviews), the Settings (the strip, the setup line,
the marks), a few small named queries (what was marked through an AI, the Proposals waiting) and, for the two previous
days, today's links and schedules with the person's dones of those days: no other day is projected (A-21, finding 6).
"""

import json
from datetime import timedelta

from intendora import content
from intendora import queries as q
from intendora import schedule
from intendora.ops import setup_position_5c as position
from intendora.ops import setup_read
from intendora.ops.agent_work import waiting_rows
from intendora.ops.low_capacity import kept_target

ROLES = ("monthly_revision", "weekly_review")  # the order the reviews run in: the monthly revision first


def iso(value):
    """`YYYY-MM-DD` of a stored date or of its ISO text (the marks of the Settings may hold either)."""
    return None if value is None else str(value)[:10]


# ---------------------------------------------------------------- the two previous days
def dones_of_days(query, day):
    """`{iso day: {node id: number of the person's effective dones}}` for the two days before `day`."""
    days = {iso(day - timedelta(days=n)): {} for n in (1, 2)}
    rows = [r for n in (1, 2) for r in query(q.PERSON_DONES_OF_DAY, {"day": day - timedelta(days=n)})]
    for r in rows:
        mine = days.get(iso(r["day"]))
        if mine is not None and r["kind"] == "done" and r["actor"] == "person":
            mine[r["id"]] = mine.get(r["id"], 0) + 1
    return days


def _target_on(typ, props, node_id, on_day, inputs):
    """What a live node's target was or is on `on_day`, from today's links and schedules (a Habit or a Quest)."""
    if typ == "Habit":
        base = schedule.habit_target(props, on_day)
    elif typ == "Quest":
        base = 0 if props.get("delivered_at") else int(props.get("daily_target", 1))
    else:
        return 0
    return kept_target(typ, node_id, base, iso(on_day) in inputs["low_days"], inputs["worst"])


def yesterday_open(inputs, day):
    """The live Habits that had a target above 0 yesterday and stayed below it: `[{node_id, title}]`."""
    yesterday = day - timedelta(days=1)
    done = inputs["dones"][iso(yesterday)]
    out = []
    for node_id in sorted(inputs["props"]):
        if inputs["types"][node_id] != "Habit" or node_id not in inputs["live"]:
            continue
        props = inputs["props"][node_id]
        if done.get(node_id, 0) < _target_on("Habit", props, node_id, yesterday, inputs):
            out.append({"node_id": node_id, "title": props.get("title")})
    return out


def _quiet(inputs, on_day):
    """A day is quiet when some live node had a target above 0 and the person made no effective Done that day."""
    if sum(inputs["dones"][iso(on_day)].values()) > 0:
        return False
    return any(
        _target_on(inputs["types"][i], inputs["props"][i], i, on_day, inputs) > 0
        for i in inputs["props"]
        if i in inputs["live"]
    )


# ---------------------------------------------------------------- the fields
def _setup(query, settings):
    """The setup line: where the person is, the label of the next session, and the open drafts waiting by session and scope."""
    script = content.load_script()
    offer = position.offer_question(position.loop_of(script)[1])
    offers = {}
    for row in query(q.ALL_DRAFTS) if offer else []:
        props = row["props"]
        if props["question"] == offer and props["scope"] == "centre" and props.get("value_json"):
            offers[props["item"]] = json.loads(props["value_json"])
    nxt = position.next_session(settings, script, offers)
    waiting = sorted(
        (
            {"session": position.as_session(r["session"]), "scope": r["scope"], "count": r["n"]}
            for r in query(q.OPEN_DRAFT_COUNTS)
        ),
        key=lambda w: (str(w["session"]), w["scope"]),
    )
    return {
        "complete": settings.get("setup_complete_on") is not None,
        "next_session": nxt,
        "label": setup_read.label(nxt, script) if nxt is not None else None,
        "drafts_waiting": waiting,
    }


def _obstacle_plans(ctx, inputs):
    """The centre's `When ___, I will ___` lines: the web reader only, never an AI or an agent (B3)."""
    if ctx.via != "web" or ctx.actor != "person" or not inputs:
        return []
    text = inputs["centre"].get("obstacles_json")
    try:
        plans = json.loads(text) if text else []
    except ValueError:
        return []
    return [{"when": p.get("when"), "i_will": p.get("i_will")} for p in plans if isinstance(p, dict)]


def _marked_through_ai(query, settings):
    seen = int(settings.get("ai_seen_through_seq") or 0)
    return [
        {
            "event_id": r["event_id"],
            "node_id": r["node_id"],
            "connection_name": (r["via"] or "")[len("ai:") :],
            "at": r["at"].isoformat() if hasattr(r["at"], "isoformat") else str(r["at"]),
        }
        for r in query(q.MARKED_THROUGH_AI, {"seen": seen})
        if r["kind"] == "done" and r["actor"] == "person"
    ]


def _reviews_due(query, day, inputs):
    """The live role Habits scheduled today and not yet done, positioned or not, the monthly revision first (a low-capacity day does not move them)."""
    if not inputs:
        return []
    due = []
    for r in query(q.ROLE_HABITS):
        props, node_id = r["props"], r["id"]
        role = props.get("role")
        target = schedule.habit_target(props, day)
        if role in ROLES and node_id in inputs["live"] and inputs["today_done"].get(node_id, 0) < target:
            due.append((ROLES.index(role), node_id, {"node_id": node_id, "title": props.get("title")}))
    return [entry for _rank, _id, entry in sorted(due, key=lambda t: t[:2])]


def header(query, ctx, day, projected):
    """The ten fields of the header for `day`, given the projection of `day` (its `inputs` carry what the other days need)."""
    settings, nodes, inputs = ctx.settings, projected["nodes"], projected.get("inputs")
    worst = settings.get("worst_day") or []
    if inputs:
        low_active = iso(day) in inputs["low_days"]
    else:  # no centre, so no projection inputs: the mark is still on Settings
        low_active = bool(query(q.LOW_CAPACITY_MARK_ON, {"day": day}))
    strip = None
    suggested = False
    if inputs:
        if iso(settings.get("morning_strip_shown_day")) != iso(day):
            strip = {
                "yesterday_open": yesterday_open(inputs, day),
                "morning_sentence": settings.get("morning_sentence"),
                "grid_time_and_place": settings.get("grid_time_and_place"),
            }
        suggested = bool(
            worst
            and not low_active
            and iso(settings.get("low_capacity_suggestion_shown_day")) != iso(day)
            and _quiet(inputs, day - timedelta(days=1))
            and _quiet(inputs, day - timedelta(days=2))
        )
    waiting = query(q.PROPOSALS_WAITING)
    return {
        "nothing_scheduled": not any(n["target"] > 0 for n in nodes),
        "morning_strip": strip,
        "marked_through_ai": _marked_through_ai(query, settings),
        "review_due_today": _reviews_due(query, day, inputs),
        "low_capacity": {
            "active": low_active,
            "list_empty": not worst,
            "worst_day_note": settings.get("worst_day_note"),
        },
        "low_capacity_suggested": suggested,
        "obstacle_plans": _obstacle_plans(ctx, inputs),
        "setup": _setup(query, settings),
        "proposals_waiting": waiting[0]["n"] if waiting else 0,
        "agent_work_waiting": len(inputs["agent_work"] if inputs else waiting_rows(query)),
    }
