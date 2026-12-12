"""The day header: everything above the grid, computed on every read and never stored.

The header of a day comes from the day's own projection (counts, the reviews), the Settings (the strip, the marks), a few small named queries (what was marked through an AI, the Proposals waiting) and, for the two previous
days, today's links and schedules with the person's dones of those days: no other day is projected.
"""

import logging
from datetime import date, timedelta

from intendora import queries as q
from intendora import schedule
from intendora.ops import obstacles, rhythm, setup_needs
from intendora.ops.agent_work import waiting_rows
from intendora.ops.low_capacity import kept_target

ROLES = ("monthly_revision", "weekly_review")  # the order the reviews run in: the monthly revision first


def _after_setup(query, settings, first_day):
    """Quiet days count from the day the setup finished; a grid loaded whole (no setup in it) from its start; a setup still going on, never."""
    done = settings.get("setup_complete_on")
    if done:
        return iso(first_day) > iso(done)
    return not query(q.SETUP_GOING_ON)[0]["n"]


def _strip_due(query, settings, yesterday):
    """The morning strip is due from the second morning after the setup began, finished or not."""
    began = settings.get("path_kept_on")
    if not settings.get("setup_complete_on") and began and query(q.SETUP_GOING_ON)[0]["n"]:
        return iso(yesterday) > iso(began)
    return _after_setup(query, settings, yesterday)


def _morning_after_setup(settings, day):
    """The setup began on an earlier day than `day`: yesterday may hold things that were scheduled and are still open."""
    began = settings.get("path_kept_on") or settings.get("setup_complete_on")
    return bool(began) and iso(day) > iso(began)


def _guided(query, day, nodes, inputs):
    """On the two mornings after the day the first thing was saved (the goal or anything under it), whatever the setup's state:
    `{yesterday_done: up to three titles of the person's own Dones of yesterday, first: the title the day suggests}`; else None, also when there is nothing to name."""
    if not inputs:
        return None
    began = query(q.FIRST_SAVED_DAY)[0]["day"]
    if not began or (day - date.fromisoformat(began)).days not in (1, 2):
        return None
    done = inputs["dones"].get(iso(day - timedelta(days=1)), {})
    titles = [
        rows[0]["props"].get("title") for rows in (query(q.NODE_BY_ID, {"id": i}) for i in list(done)[:3]) if rows
    ]
    from intendora.ops import day as day_ops  # a top-level import is a cycle: day imports this module

    pick = day_ops.first_key(nodes)  # the key the page raises first
    first = pick and (pick.get("next_step") or pick)["title"]
    titles = [t for t in titles if t]
    return {"yesterday_done": titles, "first": first} if titles or first else None


MORNING_REMINDER = "Start from this: say what they did yesterday in one line, name today's one thing, then ask the one open question. Do not restart the setup."


def _handover_due(query, ctx, day, inputs, finished):
    """On a guided morning the person is sent to their AI while setup questions are open or some pillar has fewer than two days of steps ready."""
    if not finished:
        return True
    ready = rhythm.pillars_ready(query, day, rhythm.day_minutes(ctx.settings), inputs["edges"])
    return any(isinstance(p.get("days"), int) and p["days"] < 2 for p in ready)


def morning_for_ai(query, ctx, still_missing):
    """What an AI is handed on the two guided mornings, by the header's own rule (`_guided`): what the person did yesterday, the one thing for today, what is still missing, one reminder. None on any other day. Writes nothing."""
    day = ctx.today()
    began = query(q.FIRST_SAVED_DAY)[0]["day"]
    if not began or (day - date.fromisoformat(began)).days not in (1, 2):
        return None
    from intendora.ops.day import project  # day.py imports this module

    projected = project(query, ctx, day)
    line = _guided(query, day, projected["nodes"], projected.get("inputs"))
    if not line:
        return None
    return {
        "yesterday_done": line["yesterday_done"],
        "today": line["first"],
        "still_missing": still_missing,
        "reminder": MORNING_REMINDER,
    }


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


LOG = logging.getLogger("intendora.errors")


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
            out.append(
                {
                    "node_id": node_id,
                    "title": props.get("title"),
                    **({"evening": True} if props.get("evening") is True else {}),
                }
            )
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
def _setup_line(query, ctx):
    """The Home card's setup line: the next question the page and the AI read, and whether the setup is finished."""
    needs = setup_needs.read_state(query, ctx)
    # The test _after_setup uses: a grid loaded whole (a centre, no saved words, no path) has no setup in it; a store with no centre yet is still at the start of one.
    going = ctx.settings.get("setup_complete_on") or query(q.SETUP_GOING_ON)[0]["n"] or not query(q.PAGE_CENTRE)
    demo = any(r["a"] is not None for r in query(q.DEMO_ANCHOR_DAY))
    return {
        "next": needs["next"]
        if going and not demo
        else None,  # a demo is a grid opened to look at: no part of the setup is offered on it, on any day
        "finished": needs["finished"],
        "tomorrow": ctx.settings.get("grid_time_and_place") or None,  # the words saved for the first-day question
        "complete": bool(ctx.settings.get("setup_complete_on")),  # the not-set-up line shows while this is false
        "demo": demo,  # a copy of a committed demo store: its finished setup is not one just finished
        "ai_connected": any(not r["props"].get("revoked_at") for r in query(q.LIST_CONNECTIONS)),  # which words it says
    }


def _obstacle_plans(query, ctx, inputs):
    """The centre's `When ___, I will ___` lines: the web reader only, never an AI or an agent."""
    if ctx.via != "web" or ctx.actor != "person" or not inputs:
        return []
    return obstacles.plans_of(query, inputs["centre"]["id"])


def _ai_name(query, via, names):
    """The name the person gave the AI behind `via` (`ai:<connection id>`), as History shows it; a via that names no connection keeps its own words."""
    key = (via or "")[len("ai:") :]
    if key not in names:
        rows = query(q.GET_CONNECTION, {"id": key}) if key else []
        names[key] = (rows[0]["props"].get("name") if rows else None) or key
    return names[key]


def _marked_through_ai(query, settings):
    seen = int(settings.get("ai_seen_through_seq") or 0)
    names = {}  # one read per connection, however many Dones it marked
    return [
        {
            "event_id": r["event_id"],
            "seq": r["seq"],
            "node_id": r["node_id"],
            "connection_name": _ai_name(query, r["via"], names),
            "title": r["title"],  # the node's own title, on today's grid or off it
            "at": r["at"].isoformat() if hasattr(r["at"], "isoformat") else str(r["at"]),
        }
        for r in query(q.MARKED_THROUGH_AI_TITLED, {"seen": seen})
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
            due.append((ROLES.index(role), node_id, {"node_id": node_id, "title": props.get("title"), "role": role}))
    return [entry for _rank, _id, entry in sorted(due, key=lambda t: t[:2])]


def _reviews_done(query, day, inputs):
    """The roles (`monthly_revision`, `weekly_review`) of the review Habits scheduled today that are done, so the page can say a finished review is
    finished, also after a reload. Same Habits and same arithmetic as `_reviews_due`, the other side of it."""
    if not inputs:
        return []
    done = []
    for r in query(q.ROLE_HABITS):
        props, node_id = r["props"], r["id"]
        role = props.get("role")
        target = schedule.habit_target(props, day)
        if (
            role in ROLES
            and node_id in inputs["live"]
            and target > 0
            and inputs["today_done"].get(node_id, 0) >= target
        ):
            done.append((ROLES.index(role), role))
    return [role for _rank, role in sorted(done)]


def _first_today(query, nodes):
    """`{node_id, title, minimum}` of the square the day suggests next (minimum null when it has none), or None."""
    from intendora.ops import day as day_ops  # a top-level import is a cycle: day imports this module

    pick = day_ops.first_key(nodes)
    if pick is None:
        return None
    rows = query(q.NODE_BY_ID, {"id": pick["node_id"]})
    minimum = rows[0]["props"].get("minimum") if rows else None
    return {"node_id": pick["node_id"], "title": (pick.get("next_step") or pick)["title"], "minimum": minimum or None}


def kept_for_later(query):
    """The words of the Notes the person's talk left aside, read-only on the page."""
    return [r["title"] for r in query(q.KEPT_NOTES) if r["title"]]


def header(query, ctx, day, projected):
    """The header fields of the header for `day`, given the projection of `day` (its `inputs` carry what the other days need)."""
    settings, nodes, inputs = ctx.settings, projected["nodes"], projected.get("inputs")
    worst = settings.get("worst_day") or []
    # with no centre there are no projection inputs: the mark is still on Settings
    low_active = iso(day) in inputs["low_days"] if inputs else bool(query(q.LOW_CAPACITY_MARK_ON, {"day": day}))
    strip = None
    suggested = False
    if inputs:
        open_yesterday = yesterday_open(inputs, day)
        if iso(settings.get("morning_strip_shown_day")) != iso(day) and (
            _strip_due(query, settings, day - timedelta(days=1))  # no card about days before the setup finished...
            or (
                open_yesterday and _morning_after_setup(settings, day)
            )  # ...unless yesterday held an open scheduled Habit
        ):
            strip = {
                "yesterday_open": open_yesterday,
                "morning_sentence": settings.get("morning_sentence"),
                "grid_time_and_place": settings.get("grid_time_and_place"),
                "first_today": _first_today(query, nodes),
            }
        suggested = bool(
            worst
            and not low_active
            and iso(settings.get("low_capacity_suggestion_shown_day")) != iso(day)
            and _quiet(inputs, day - timedelta(days=1))
            and _quiet(inputs, day - timedelta(days=2))
            and _after_setup(query, settings, day - timedelta(days=2))
        )
    waiting = query(q.PROPOSALS_WAITING)
    from intendora.ops.settings import PALETTES

    setup = _setup_line(query, ctx)
    line = _guided(query, day, nodes, inputs)

    return {
        "day_minutes": rhythm.day_minutes(settings),
        "nothing_scheduled": not any(n["target"] > 0 for n in nodes),
        "palette": settings.get("palette")
        if settings.get("palette") in PALETTES
        else "ember",  # the person's look, painted at load
        # what_mattered_done is about the person's today, whatever day is shown
        "what_mattered_done": bool(query(q.REWARD_ANY_TODAY, {"day": ctx.today()})),
        "met": list(settings.get("met") or ()),
        "morning_strip": strip,
        **({"guided": line} if line else {}),
        **({"morning_ai": True} if line and _handover_due(query, ctx, day, inputs, setup["finished"]) else {}),
        "marked_through_ai": _marked_through_ai(query, settings),
        "review_due_today": _reviews_due(query, day, inputs),
        "reviews_done_today": _reviews_done(query, day, inputs),
        "low_capacity": {
            "active": low_active,
            "list_empty": not worst,
            "worst_day_note": settings.get("worst_day_note"),
        },
        "low_capacity_suggested": suggested,
        "obstacle_plans": _obstacle_plans(query, ctx, inputs),
        "setup": setup,
        "kept_for_later": kept_for_later(query),
        "proposals_waiting": waiting[0]["n"] if waiting else 0,
        "agent_work_waiting": len(inputs["agent_work"] if inputs else waiting_rows(query)),
    }
