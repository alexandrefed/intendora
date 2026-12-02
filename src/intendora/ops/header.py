"""The day header (architecture 9.3): everything above the grid, computed on every read and never stored.

The header of a day comes from the day's own projection (counts, the reviews), the Settings (the strip, the setup line,
the marks), a few small named queries (what was marked through an AI, the Proposals waiting) and, for the two previous
days, today's links and schedules with the person's dones of those days: no other day is projected (A-21, finding 6).
"""

import json
from datetime import timedelta

from intendora import content, schedule
from intendora import queries as q
from intendora.ops import setup_position as position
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
def _parts(query, settings, script, next_part=None):
    """The list `Setup questions` draws, in the script's order: a part whose needs hold, or that is kept. A part for one goal has one entry per goal.

    The part the position's next step names (`next_part`) always has its row: a part that keeps nothing is `done` once it was opened, but the next step
    can name it again (the offer of another goal, after a second goal's routine), and the one rule is the next step's."""
    kept = position.kept_keys(settings)
    related = position._related(query)
    out = []

    def add(part, scope, text, is_kept):
        entry = {
            "id": part["id"],
            "label": text,
            "offered": not is_kept,
            "kept": is_kept,
            "optional": bool(part.get("optional")),
        }
        if scope is not None:
            entry["scope"] = scope
        out.append(entry)

    for part in position.sessions(script):
        sid = str(part["id"])
        if sid != "centre" and not position._holds(kept, "centre"):
            continue  # every other part is about what the centre goal makes possible
        if position.is_for_a_goal(part):
            for gid, props in related.items():
                text = f"{setup_read.label(sid, script)} · {props.get('title') or gid}"
                if f"{sid}:{gid}" in kept:
                    add(part, gid, text, True)
                elif position.missing(part, gid, settings, query) is None:
                    add(part, gid, text, False)
        elif part.get("repeat") == "per_moment":
            runs = sorted(int(k.split(":")[1]) for k in kept if k.startswith(sid + ":") and k.split(":")[1].isdigit())
            for n in runs:
                add(part, str(n), setup_read.label(sid, script), True)
            nxt = str((runs[-1] if runs else 0) + 1)
            if position.missing(part, nxt, settings, query) is None:
                add(part, nxt, setup_read.label(sid, script), False)
        elif position._holds(kept, sid):
            add(part, None, setup_read.label(sid, script), True)
        elif (sid == next_part or not position.is_done(part, settings)) and position.missing(
            part, "centre", settings, query
        ) is None:
            add(part, None, setup_read.label(sid, script), False)
    return out


def _setup(query, settings, today):
    """The setup line: where the person is, the label of the next session, and the open drafts waiting by session and scope.

    After the first sitting the next session is the part waiting at its moment (a morning theme from the day after), by the read's own rule."""
    script = content.load_script()
    offer = position.offer_question(position.loop_of(script)[1])
    offers = {}
    for row in query(q.ALL_DRAFTS) if offer else []:
        props = row["props"]
        if props["question"] == offer and props["scope"] == "centre" and props.get("value_json"):
            offers[props["item"]] = json.loads(props["value_json"])
    nxt = position.next_session(settings, script, offers)
    if nxt is None:
        waiting_now = setup_read.waiting_part(script, settings, query, today)
        nxt = waiting_now["id"] if waiting_now else None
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
        "parts": _parts(query, settings, script, nxt),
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
    pick = next((n for n in nodes if n.get("suggested_next")), None)
    if pick is None:
        return None
    rows = query(q.NODE_BY_ID, {"id": pick["node_id"]})
    minimum = rows[0]["props"].get("minimum") if rows else None
    return {"node_id": pick["node_id"], "title": pick["title"], "minimum": minimum or None}


def _revisit(query, settings):
    """The questions the person left `Not yet known` at the first sitting, in the order stored, each as `{question, text, session, scope}`: the script's
    words filled for the goal they are about (no `[placeholder]` left), the part that owns it and that part's scope.

    The monthly revision offers each once (Story 10.3); `note_shown(revisit_question)` removes it from `Settings.revisit_at_first_monthly`. The key is always
    there: an empty list says there is nothing extra to offer. A question the script does not have, or one whose words cannot be said yet (a value it
    names is not in the store), is left out, not guessed. Every question left to revisit today belongs to the centre's scope."""
    script = content.load_script()
    owned = {}
    for part in script["sessions"]:
        for x in [*part["questions"], *(y for b in part.get("branches", []) for y in b.get("questions", []))]:
            owned.setdefault(x["id"], (part["id"], x.get("text")))
    held, out = {}, []
    for qid in settings.get("revisit_at_first_monthly") or []:
        if qid not in owned:
            continue
        part_id, text = owned[qid]
        if part_id not in held:
            held[part_id] = setup_read.placeholders_in(query, str(part_id), "centre")[0]
        said = setup_read.fill_placeholders(text, held[part_id])
        if said is not None:
            out.append({"question": qid, "text": said, "session": part_id, "scope": "centre"})
    return out


def _morning_theme(setup):
    """`{session, label}` of the setup's next part when it is a morning theme (days 1 to 3, 04-daily-use.md), else None: the strip carries it."""
    nxt = setup.get("next_session")
    if nxt is None:
        return None
    part = next((p for p in content.load_script()["sessions"] if p["id"] == nxt), None)
    if part is None or part.get("moment") != "morning_day_1_to_3":
        return None
    return {"session": nxt, "label": setup.get("label"), "title": part.get("title")}


def header(query, ctx, day, projected):
    """The header fields of the header for `day`, given the projection of `day` (its `inputs` carry what the other days need)."""
    settings, nodes, inputs = ctx.settings, projected["nodes"], projected.get("inputs")
    worst = settings.get("worst_day") or []
    if inputs:  # noqa: SIM108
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
                "first_today": _first_today(query, nodes),
            }
        suggested = bool(
            worst
            and not low_active
            and iso(settings.get("low_capacity_suggestion_shown_day")) != iso(day)
            and _quiet(inputs, day - timedelta(days=1))
            and _quiet(inputs, day - timedelta(days=2))
        )
    setup = _setup(query, settings, ctx.today())
    if strip is not None:
        strip["setup_theme"] = _morning_theme(setup)
    waiting = query(q.PROPOSALS_WAITING)
    from intendora.ops.settings import PALETTES

    return {
        "nothing_scheduled": not any(n["target"] > 0 for n in nodes),
        "palette": settings.get("palette")
        if settings.get("palette") in PALETTES
        else "ember",  # the person's look, painted at load
        # what_mattered_done is about the person's today, whatever day is shown
        "what_mattered_done": bool(query(q.REWARD_ANY_TODAY, {"day": ctx.today()})),
        "morning_strip": strip,
        "marked_through_ai": _marked_through_ai(query, settings),
        "review_due_today": _reviews_due(query, day, inputs),
        "reviews_done_today": _reviews_done(query, day, inputs),
        "low_capacity": {
            "active": low_active,
            "list_empty": not worst,
            "worst_day_note": settings.get("worst_day_note"),
        },
        "low_capacity_suggested": suggested,
        "obstacle_plans": _obstacle_plans(ctx, inputs),
        "setup": setup,
        "revisit": _revisit(query, settings),
        "proposals_waiting": waiting[0]["n"] if waiting else 0,
        "agent_work_waiting": len(inputs["agent_work"] if inputs else waiting_rows(query)),
    }
