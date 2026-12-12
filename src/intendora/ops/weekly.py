"""What an AI is handed to draft the coming week with the person: `guide.for_you.week`, read-only, once the setup is finished."""

from datetime import date, timedelta

from intendora import queries as q
from intendora.ops import rhythm, setup_needs
from intendora.ops.header import kept_for_later
from intendora.ops.setup_dates import date_words

DRAFT = (
    "In the weekly sitting, draft the coming week in one message: for each live pillar, Steps that together fit {fit}, each sized 5, 15, 30 or 60 and dated, their kept notes first, each under its nearest milestone. "
    "Read it back pillar by pillar; they keep, trim or swap. Save what they keep in one save with items. "
    "Nothing is saved before their yes, and nothing when they are not in the conversation."
)
RHYTHM_AFTER_DAYS = 14
PLANNING_OPS = ("apply_with_yes", "edit_node")
PLANNING_TOO_LONG = "Planning took about {planning} minutes this week, doing about {doing}. To make planning shorter: keep the drafted week as it is and change only what does not fit."


def _persons_dones(query, today, days):
    """`[(day, node id)]` of the person's effective Dones on `today` and the days before it, `days` days in all, the newest day first."""
    found = []
    for n in range(days):
        day = today - timedelta(days=n)
        found += [
            (day, r["id"])
            for r in query(q.PERSON_DONES_OF_DAY, {"day": day})
            if r["kind"] == "done" and r["actor"] == "person"
        ]
    return found


def _title_of(query, g, node_id):
    view = g.views.get(node_id)
    if view:
        return view.get("title")
    rows = query(q.NODE_BY_ID, {"id": node_id})
    return rows[0]["props"].get("title") if rows else None


def _open_milestones(query, g):
    """Each live Milestone not achieved or archived, with the Steps under it not yet done."""
    milestones = [
        v
        for v in g.of("Milestone")
        if v.get("status") != "achieved" and not v.get("archived_at") and not v.get("delivered_at")
    ]
    steps = {v["id"]: g.of("Step", under=v["id"]) for v in milestones}
    ids = sorted({s["id"] for found in steps.values() for s in found})
    done = {r["id"] for r in query(q.READINESS_EVENTS, {"ids": ids}) if r["kind"] == "done"} if ids else set()
    out = []
    for v in milestones:
        above = g.views.get(v.get("under")) or {}
        while above and above.get("role") != "pillar" and above.get("under"):
            above = g.views.get(above["under"]) or {}
        out.append(
            {
                "id": v["id"],
                "title": v.get("title"),
                "target_date": str(v["target_date"]) if v.get("target_date") else None,
                "pillar": above.get("title") if above.get("role") == "pillar" else None,
                "open_steps": [
                    {
                        "id": s["id"],
                        "title": s.get("title"),
                        "minutes": s.get("minutes"),
                        "due_date": str(s["due_date"]) if s.get("due_date") else None,
                    }
                    for s in steps[v["id"]]
                    if s["id"] not in done and not s.get("archived_at")
                ],
            }
        )
    return out


def _next_pillar(g, ready, minutes, days):
    """The first pillar in the ring's order that has no Step ready or is parked; `room` says the week's minutes are not all taken by the ready Steps."""
    by_id = {p["node_id"]: p for p in ready}
    left = minutes * (days or 7) - sum(p["minutes"] for p in ready) if minutes else 0
    for p in g.ring:
        if p.get("archived_at") or p.get("status") == "achieved":
            continue
        found = by_id.get(p["id"])
        if found is None or not found["steps"]:
            return {"node_id": p["id"], "title": p.get("title"), "parked": found is None, "room": left > 0}
    return None


def _planning_minutes(query, today):
    """Per day of the last seven, the span between the first and the last save an AI made, plus one minute, summed."""
    total = 0
    for n in range(7):
        at = [
            r["at"]
            for r in query(q.EVENTS_OF_DAY_WITH_TIME, {"day": today - timedelta(days=n)})
            if r["op"] in PLANNING_OPS and str(r["via"] or "").startswith("ai:")
        ]
        if at:
            total += int((max(at) - min(at)).total_seconds() // 60) + 1
    return total


def _doing_minutes(g, dones):
    """The sizes of the Steps the person marked Done (15 for a Step with no size)."""
    steps = [i for _day, i in dones if (g.views.get(i) or {}).get("type") == "Step"]
    return sum((g.views[i].get("minutes") or rhythm.DEFAULT_STEP_MINUTES) for i in steps)


def _rhythm_offer(g, today, dones):
    """The days the person came against the days planned, once, after two weeks."""
    planned = g.settings.get("days_a_week")
    done_on = g.settings.get("setup_complete_on")
    if (
        not isinstance(planned, int)
        or g.settings.get("rhythm_offer_declined_on")
        or not done_on
        or (today - _day(done_on)).days < RHYTHM_AFTER_DAYS
    ):
        return None
    came = len({d for d, _i in dones if (today - d).days < RHYTHM_AFTER_DAYS})
    about = (came + 1) // 2
    if about < 1 or about == planned:
        return None
    return f"These two weeks you came on about {about} days a week; the plan says {planned}. Make {about} the plan?"


def _day(value):
    return date.fromisoformat(str(value)[:10])


def _finish_line(g, today):
    """The monthly question on the main goal's dated line: in the first weekly sitting of a month, until answered that month."""
    centre = g.centre
    if (
        not centre
        or today.day > 7
        or not setup_needs._review_due(g, "weekly_review", today)
        or str(centre.get("finish_line_now_on") or "")[:7] == today.isoformat()[:7]
    ):
        return None
    test = centre.get("test_of_done") or centre.get("title")
    target = centre.get("target_date")
    by = f" by {date_words(str(target), centre.get('date_precision'))}" if target else ""
    return f"Your finish line: '{test}'{by}. Where is it today?"


def week(query, ctx, g):
    """The weekly sitting's packet, or None while the setup is not finished. Writes nothing."""
    if not g.settings.get("setup_complete_on"):
        return None
    today = ctx.today()
    minutes = rhythm.day_minutes(g.settings)
    days = g.settings.get("days_a_week") if isinstance(g.settings.get("days_a_week"), int) else None
    habit = next(iter(g.of("Habit", role="weekly_review")), None)
    weekdays = (habit or {}).get("schedule_weekdays") or []
    ready = rhythm.pillars_ready(query, today, minutes, query(q.LIVE_EDGES))
    dones = _persons_dones(query, today, RHYTHM_AFTER_DAYS)
    last_week = [(d, i) for d, i in dones if (today - d).days < 7]
    planning, doing = _planning_minutes(query, today), _doing_minutes(g, last_week)
    say = [
        line
        for line in (
            _rhythm_offer(g, today, dones),
            _finish_line(g, today),
            PLANNING_TOO_LONG.format(planning=planning, doing=doing) if doing > 0 and planning * 10 > doing else None,
        )
        if line
    ]
    return {
        "contract": {
            "minutes": minutes,
            "days_a_week": days,
            "review_day": weekdays[0] if weekdays else None,
        },
        "review_due_today": setup_needs._review_due(g, "weekly_review", today),
        "done_last_7_days": [{"day": d.isoformat(), "title": _title_of(query, g, i)} for d, i in last_week],
        "kept_notes": kept_for_later(query),
        "open_milestones": _open_milestones(query, g),
        "ready": ready,
        "next_pillar": _next_pillar(g, ready, minutes, days),
        "planning_minutes": planning,
        "doing_minutes": doing,
        "draft": DRAFT.format(fit=f"about {minutes} minutes on {days} days" if minutes and days else "their day"),
        "say": say,
    }
