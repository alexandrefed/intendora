"""The person's minutes and the day's size: which squares fit them, and the days of steps ready under each live pillar."""

from intendora import model as m
from intendora import queries as q

DEFAULT_STEP_MINUTES = 15


def day_minutes(settings):
    """The minutes the person gives on an ordinary day, from `daily_time` as `HH:MM`; None when it is words, missing or 00:00."""
    text = settings.get("daily_time")
    if not isinstance(text, str) or not m.CLOCK_FORM.match(text):
        return None
    return int(text[:2]) * 60 + int(text[3:]) or None


def mark_minutes_and_fits(query, states, props, minutes):
    """Gives each Step square its stored size (a Milestone or Quest square its next Step's), then, when the person's `minutes` are known, says `fits`.

    Walks the squares in `day_order`, leaving out any put off for the day (`not_today`: it never fits and costs nothing), and a Step dated after today (`later`) costs nothing of today's minutes: a Habit costs nothing, a Step with no size 15; the first always fits; a later one fits when what is
    used plus its cost is within `minutes`, and only a square that fits is used up.
    """
    sizes = {i: props[i].get("minutes") for i, s in states.items() if s["type"] == "step"}
    nexts = {
        i: s["next_step"]["node_id"]
        for i, s in states.items()
        if s["type"] in ("milestone", "quest") and s.get("next_step")
    }
    if nexts:
        sizes.update({r["id"]: r["minutes"] for r in query(q.STEP_MINUTES, {"ids": sorted(set(nexts.values()))})})
    for node_id, state in states.items():
        size = sizes.get(node_id) if state["type"] == "step" else sizes.get(nexts.get(node_id))
        if size:
            state["minutes"] = size
    for state in states.values():
        if state.get("not_today"):
            state["fits"] = (
                False  # put off for the day: it waits under "Also possible today", whatever the minutes, and spends none
            )
    if minutes is None:
        return
    used = 0
    ordered = sorted(
        (s for s in states.values() if "day_order" in s and not s.get("not_today")), key=lambda s: s["day_order"]
    )
    for n, state in enumerate(ordered):
        waits = state.get("later")  # dated after today: it waits under Coming up and spends none of today's minutes
        cost = 0 if state["type"] == "habit" or waits else state.get("minutes", DEFAULT_STEP_MINUTES)
        state["fits"] = n == 0 or used + cost <= minutes
        if state["fits"]:
            used += cost


def pillars_ready(query, day, minutes, edges):
    """Per live pillar, `{node_id, title, steps, minutes, days}`: the Steps below it not resolved before `day`, their minutes (15 with no size), the days they last."""
    from intendora.ops.day import _resolved_before_day  # day.py imports this module

    pillars = query(q.LIVE_PILLARS)
    if not pillars:
        return []
    below = {}
    for e in edges:
        below.setdefault(e["parent"], []).append(e)
    found = {}
    for pillar in pillars:
        steps, quests, seen, queue = [], [], {pillar["id"]}, [pillar["id"]]
        while queue:
            for e in below.get(queue.pop(), []):
                if e["child"] not in seen:
                    seen.add(e["child"])
                    queue.append(e["child"])
                    if "Step" in e["child_labels"]:
                        steps.append(e["child"])
                    elif "Quest" in e["child_labels"]:
                        quests.append(e["child"])
        found[pillar["id"]] = (steps, quests)
    every_quest = sorted({i for _steps, quests in found.values() for i in quests})
    of_quest = {}
    for r in query(q.QUEST_STEPS, {"ids": every_quest}) if every_quest else []:
        of_quest.setdefault(r["quest"], []).append(r["step"])
    owned = {
        p: list(dict.fromkeys(steps + [s for qid in quests for s in of_quest.get(qid, [])]))
        for p, (steps, quests) in found.items()
    }
    every_step = sorted({s for steps in owned.values() for s in steps})
    gone = _resolved_before_day(query, every_step, day)
    size = {r["id"]: r["minutes"] for r in query(q.STEP_MINUTES, {"ids": every_step})} if every_step else {}
    out = []
    for pillar in pillars:
        left = [s for s in owned[pillar["id"]] if s not in gone]
        total = sum(size.get(s) or DEFAULT_STEP_MINUTES for s in left)
        days = total // minutes if minutes else len(left)
        out.append(
            {"node_id": pillar["id"], "title": pillar["title"], "steps": len(left), "minutes": total, "days": days}
        )
    return out
