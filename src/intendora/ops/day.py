"""The day read: today's 81 squares, each node's target, count and state, and the square to do next.

Events first: one statement returns the day's effective events together with the centre, the ring and their
positioned children, then a few small lookups add what the rules need (the live links, a Quest's Steps, how a Step was
resolved on an earlier day). Nothing derived is stored; the day is a parameter, never read from a server clock in Cypher.
"""

from datetime import date, timedelta

from intendora import model as m
from intendora import queries as q
from intendora import schedule, view
from intendora.day import day_start_at
from intendora.ops import Invalid, NotFound, rhythm, run, setup_needs
from intendora.ops import header as header_mod
from intendora.ops.agent_work import waiting_rows
from intendora.ops.context import Ctx
from intendora.ops.low_capacity import kept_target
from intendora.ops.readiness import readiness

PRIORITY_ORDER = {"iu": 0, "i": 1, "u": 2, "n": 3}
LATE = 10**9
HEADER_KEYS = (
    "nothing_scheduled", "morning_strip", "marked_through_ai", "review_due_today", "low_capacity",
    "low_capacity_suggested", "obstacle_plans", "setup", "proposals_waiting", "agent_work_waiting",
)  # fmt: skip


def parse_date(text):
    """`YYYY-MM-DD` and a real date, or Invalid `a_date_is_year_month_day`."""
    ok = isinstance(text, str) and len(text) == 10 and text[4] == "-" and text[7] == "-"
    if ok:
        try:
            return date.fromisoformat(text)
        except ValueError:
            ok = False
    raise Invalid("a_date_is_year_month_day", "A date is written YYYY-MM-DD, for example 2026-12-07.", "date")


def read_day(store, *, actor="person", via="web", day=None, now=None, centre=None):
    """The body of GET /api/day, in one read job. `centre` names a Goal or Milestone: its 9x9 instead of the centre Goal's."""

    def work(query, ctx):
        d = day if day is not None else ctx.today()
        if isinstance(d, str):
            d = parse_date(d)
        body = _body(query, ctx, d, check_centre(query, centre))
        if (
            ctx.via.startswith("ai:") and d == ctx.today()
        ):  # an AI that reads the day on a guided morning is handed what to start from
            morning = setup_needs.read_state(query, ctx)["guide"]["for_you"].get("morning")
            if morning:
                body = {**body, "guide": {"for_you": {"morning": morning}}}
        return body

    return run.read(store, actor=actor, via=via, work=work, now=now)


def _body(query, ctx, day, centre_id=None):
    projected = project(query, ctx, day)
    shown = project_around(query, ctx, day, centre_id, projected) if centre_id and not projected["empty"] else projected
    seq_rows = query(q.GET_SEQ)
    body = {
        "day": day.isoformat(),
        "seq": seq_rows[0]["seq"] if seq_rows else 0,
        "generated_at": ctx.clock().isoformat(),
        "next_day_start_at": day_start_at(day + timedelta(days=1), ctx.settings).isoformat(),
        "header": header_mod.header(query, ctx, day, projected),
        "cells": shown["cells"],
        "nodes": shown["nodes"],
        "pillars_ready": []
        if projected["empty"]
        else rhythm.pillars_ready(query, day, rhythm.day_minutes(ctx.settings), projected["inputs"]["edges"]),
    }
    if projected["empty"]:
        body["empty_reason"] = "setup_not_started"
    return body


# ---------------------------------------------------------------- the projection
def _offer_goal_grid(query, states, skip):
    """Adds `open_goal_grid`, right after `open_block`, to each Goal of `states` that has a grandchild (but not to `skip`)."""
    goals = [i for i, s in states.items() if s["type"] == "goal" and i not in skip]
    if not goals:
        return
    have = {r["id"] for r in query(q.GOALS_WITH_GRANDCHILD, {"ids": goals})}
    for node_id in goals:
        actions = states[node_id]["actions"]
        if node_id in have and "open_block" in actions and "open_goal_grid" not in actions:
            actions.insert(actions.index("open_block") + 1, "open_goal_grid")


def project(query, ctx, day, dones=None):
    """`{"cells": [81], "nodes": [states], "empty": bool, "inputs": ...}` for `day`; `query` runs Cypher (`store.query` or `tx.query`).

    `inputs` is what the header needs and the two previous days need (never sent to a client). `dones` is the person's
    dones of those two days when the caller has them already (a write whose events cannot have changed them).
    """
    rows = query(q.DAY_CELLS, {"day": day})
    if not rows:
        return {
            "cells": [{"cell": c, "node_id": None} for c in _all_cells()],
            "nodes": [],
            "empty": True,
            "inputs": None,
        }
    centre, events, placements, props, labels = _placements(rows[0])
    placed = {node_id for _cell, node_id, _rank, _pos in placements}
    types = {i: _type(labels[i]) for i in placed}
    agent_work = waiting_rows(query)  # the whole store, read once per projection (9.1 amended)
    waiting_on = _waiting_by_node(agent_work)

    quests = [i for i in placed if types[i] == "Quest"]
    steps_of = {}
    for r in query(q.QUEST_STEPS, {"ids": quests}) if quests else []:
        steps_of.setdefault(r["quest"], []).append({"node_id": r["step"], "title": r["title"]})
    steps_of.update(_milestone_items(query, [i for i in placed if types[i] == "Milestone"], day))
    step_ids = [i for i in placed if types[i] == "Step"] + [s["node_id"] for v in steps_of.values() for s in v]
    resolved_before = _resolved_before_day(query, step_ids, day)
    edges = query(q.LIVE_EDGES)
    live = _live_nodes(edges, centre["id"])

    today = {}  # node id -> effective events of the day
    for e in events:
        today.setdefault(e["id"], []).append(e)

    low_days = {
        header_mod.iso(r["day"])
        for r in query(q.LOW_CAPACITY_DAYS, {"d0": day, "d1": day - timedelta(days=1), "d2": day - timedelta(days=2)})
    }
    worst = frozenset(ctx.settings.get("worst_day") or [])
    low = header_mod.iso(day) in low_days
    week = _week_dones(query, [i for i in placed if types[i] == "Habit"], props, day)
    states, open_ids = {}, set()
    for node_id in sorted(placed):
        states[node_id], has_work = _state(
            node_id, props[node_id], types[node_id], centre["id"], live, today, steps_of, resolved_before, day,
            low=low, worst=worst, ack_event_id=_ack_event_id(waiting_on, node_id, types[node_id], steps_of),
            week_done=week.get(node_id),
        )  # fmt: skip
        if has_work:
            open_ids.add(node_id)
    owned = {
        s["node_id"] for m in placed if types[m] == "Milestone" for s in steps_of.get(m, [])
    }  # a Milestone's own Steps keep their planned order
    aside = {
        i for i, evs in today.items() if any(e["kind"] == "not_today" for e in evs)
    }  # "Not today" pressed: off the first place until tomorrow
    _mark_order(query, states, open_ids, placements, props, owned, day, aside)
    _name_pillars(query, states, edges, steps_of)
    _mark_habit_offer(query, states, props)
    rhythm.mark_minutes_and_fits(query, states, props, rhythm.day_minutes(ctx.settings))
    _mark_not_broken_down(query, states, ctx, day)
    for node_id, state in states.items():  # `Even just: [minimum]` on the square that is next, when it has a minimum
        if state.get("suggested_next") and props[node_id].get("minimum"):
            state["even_just"] = props[node_id]["minimum"]
    _offer_goal_grid(query, states, {centre["id"]})
    _limit_break_down(query, states)
    judged = [
        i
        for i, s in states.items()
        if s["type"] in ("goal", "milestone") and s["state"] in ("centre", "goal", "milestone")
    ]
    for node_id, is_ready in readiness(query, ctx, judged).items():
        states[node_id]["ready"] = is_ready
    inputs = {
        "props": props, "types": types, "live": live, "centre": centre, "low_days": low_days, "worst": worst,
        "dones": dones if dones is not None else header_mod.dones_of_days(query, day),
        "agent_work": agent_work, "today_done": _today_done(today), "edges": edges,
    }  # fmt: skip
    for entry in header_mod.yesterday_open(inputs, day):  # Done yesterday stays offered until the end of today
        actions = states[entry["node_id"]]["actions"]
        if "done_yesterday" not in actions:
            actions.insert(actions.index("details") if "details" in actions else len(actions), "done_yesterday")
    cells = {c: None for c in _all_cells()}
    for cell, node_id, _rank, _pos in placements:
        cells[cell] = node_id
    return {
        "cells": [{"cell": c, "node_id": n} for c, n in cells.items()],
        "nodes": [states[i] for i in sorted(states)],
        "empty": False,
        "inputs": inputs,
    }


def node_state_of(query, ctx, day, node_id):
    """The state of one node on `day` whether or not it has a square: the same `_state` rules the projection uses.

    None when the node is not live (a waiting successor, a link that waits, no link at all): it has no day to show.
    """
    centre_rows = query(q.PAGE_CENTRE)
    found = query(q.NODE_BY_ID, {"id": node_id})
    if not centre_rows or not found:
        return None
    centre_id = centre_rows[0]["id"]
    live = _live_nodes(query(q.LIVE_EDGES), centre_id)
    if node_id not in live:
        return None
    typ = _type(found[0]["labels"])
    steps_of, ids = {}, [node_id]
    if typ == "Quest":
        for r in query(q.QUEST_STEPS, {"ids": [node_id]}):
            steps_of.setdefault(r["quest"], []).append({"node_id": r["step"], "title": r["title"]})
        ids += [s["node_id"] for s in steps_of.get(node_id, [])]
    if typ == "Milestone":
        steps_of.update(_milestone_items(query, [node_id], day))
        ids += [s["node_id"] for s in steps_of.get(node_id, [])]
    today = {}
    for e in query(q.DAY_EVENTS_OF, {"ids": ids, "day": day}):
        today.setdefault(e["id"], []).append(e)
    step_ids = [node_id] if typ == "Step" else [s["node_id"] for s in steps_of.get(node_id, [])]
    resolved_before = _resolved_before_day(query, step_ids, day)
    low = bool(query(q.LOW_CAPACITY_MARK_ON, {"day": day}))
    ack = _ack_event_id(_waiting_by_node(waiting_rows(query)), node_id, typ, steps_of)
    week = _week_dones(query, [node_id] if typ == "Habit" else [], {node_id: found[0]["props"]}, day)
    state, _has_work = _state(
        node_id, found[0]["props"], typ, centre_id, live, today, steps_of, resolved_before, day,
        low=low, worst=frozenset(ctx.settings.get("worst_day") or []), ack_event_id=ack, week_done=week.get(node_id),
    )  # fmt: skip
    return state


# ---------------------------------------------------------------- agent work waiting, the day's Dones, the other centres
def _waiting_by_node(rows):
    """{node id: [(seq, event id)]} of the whole-store set of agent Dones that wait for acknowledgement."""
    out = {}
    for r in rows:
        out.setdefault(r["node_id"], []).append((r["seq"], r["event_id"]))
    return out


def _ack_event_id(waiting_on, node_id, typ, steps_of):
    """The oldest waiting event on the node, or for a Quest on it or on its Steps; None when nothing waits."""
    ids = [node_id] + ([s["node_id"] for s in steps_of.get(node_id, [])] if typ == "Quest" else [])
    found = [w for i in ids for w in waiting_on.get(i, [])]
    return min(found)[1] if found else None


def _today_done(today):
    """{node id: number of the day's effective Dones that count} for every node the day's events are on."""
    out = {}
    for node_id, events in today.items():
        n = sum(1 for e in events if _counts(e))
        if n:
            out[node_id] = n
    return out


def check_centre(query, centre):
    """The id of the Goal or Milestone a read or a write is centred on, or None for the centre Goal's own 9x9 (the default)."""
    if centre is None:
        return None
    found = query(q.NODE_BY_ID, {"id": centre}) if centre else []
    if not found or found[0]["props"].get("archived_at") is not None:
        raise NotFound("no_such_node", f"There is no node '{centre}' to centre the grid on.", "centre")
    if not any(t in found[0]["labels"] for t in ("Goal", "Milestone")):
        raise Invalid(
            "a_grid_is_centred_on_a_goal_or_milestone", "A grid is centred on a Goal or a Milestone.", "centre"
        )
    if found[0]["props"].get("role") == "centre":
        return None
    return centre


def project_around(query, ctx, day, centre_id, main):
    """`{"cells": [81], "nodes": [states]}` of the 9x9 around `centre_id` (a Goal or Milestone) on `day`.

    The rules are the main projection's: liveness and parked branches are judged from the centre Goal, waiting agent work comes
    from the one whole-store read, and a node that is also on the main sheet has exactly the state it has there.
    """
    rows = query(q.DAY_CELLS_AROUND, {"day": day, "centre": centre_id})
    if not rows:
        return {"cells": main["cells"], "nodes": main["nodes"]}
    _centre, events, placements, props, labels = _placements(rows[0])
    placed = {node_id for _cell, node_id, _rank, _pos in placements}
    types = {i: _type(labels[i]) for i in placed}
    inputs = main["inputs"]
    root = inputs["centre"]["id"]
    on_main = {n["node_id"]: n for n in main["nodes"]}

    quests = [i for i in placed if types[i] == "Quest"]
    steps_of = {}
    for r in query(q.QUEST_STEPS, {"ids": quests}) if quests else []:
        steps_of.setdefault(r["quest"], []).append({"node_id": r["step"], "title": r["title"]})
    steps_of.update(_milestone_items(query, [i for i in placed if types[i] == "Milestone" and i not in on_main], day))
    step_ids = [i for i in placed if types[i] == "Step"] + [s["node_id"] for v in steps_of.values() for s in v]
    resolved_before = _resolved_before_day(query, step_ids, day)
    today = {}
    for e in events:
        today.setdefault(e["id"], []).append(e)
    waiting_on = _waiting_by_node(inputs["agent_work"])
    low = header_mod.iso(day) in inputs["low_days"]
    week = _week_dones(query, [i for i in placed if types[i] == "Habit" and i not in on_main], props, day)
    states = {}
    for node_id in sorted(placed):
        if node_id in on_main:
            states[node_id] = on_main[node_id]  # one state per node, the same in every cell that shows it
            continue
        states[node_id], _has_work = _state(
            node_id, props[node_id], types[node_id], root, inputs["live"], today, steps_of, resolved_before, day,
            low=low, worst=inputs["worst"], ack_event_id=_ack_event_id(waiting_on, node_id, types[node_id], steps_of),
            week_done=week.get(node_id),
        )  # fmt: skip
    _mark_not_broken_down(query, states, ctx, day)  # the states taken from the main grid already carry it
    _mark_habit_offer(query, {i: s for i, s in states.items() if i not in on_main}, props)
    for node_id, state in list(states.items()):
        if node_id == centre_id and "open_goal_grid" in state["actions"]:  # a grid does not offer to open itself
            states[node_id] = {**state, "actions": [a for a in state["actions"] if a != "open_goal_grid"]}
    _offer_goal_grid(query, {i: s for i, s in states.items() if i not in on_main}, {centre_id})
    _limit_break_down(query, {i: s for i, s in states.items() if i not in on_main})
    judged = [
        i
        for i, s in states.items()
        if i not in on_main and s["type"] in ("goal", "milestone") and s["state"] in ("centre", "goal", "milestone")
    ]
    if judged:
        for node_id, is_ready in readiness(query, ctx, judged).items():
            states[node_id]["ready"] = is_ready
    for entry in header_mod.yesterday_open(inputs, day):
        state = states.get(entry["node_id"])
        if state is not None and entry["node_id"] not in on_main and "done_yesterday" not in state["actions"]:
            actions = state["actions"]
            actions.insert(actions.index("details") if "details" in actions else len(actions), "done_yesterday")
    cells = {c: None for c in _all_cells()}
    for cell, node_id, _rank, _pos in placements:
        cells[cell] = node_id
    return {
        "cells": [{"cell": c, "node_id": n} for c, n in cells.items()],
        "nodes": [states[i] for i in sorted(states)],
    }


def _milestone_items(query, milestones, day):
    """GR37: `{milestone id: [{"node_id", "title"}]}`: the Steps a Milestone's square works through, in planned order. Its own Steps and its
    Quests count, by position; a Quest's Steps follow in the Quest's own order. A Habit is not among them: its routine keeps its own square.
    A Step with a date comes by it: the one dated today, then an earlier one, then those with no date, then a later one, so the key names the Step
    the day is about whatever order they were saved in; a Step's place only breaks a tie."""
    if not milestones:
        return {}
    rows = query(q.MILESTONE_ITEMS, {"ids": milestones})
    quests = [r["child"] for r in rows if "Quest" in r["labels"]]
    steps = {}
    for r in query(q.QUEST_STEPS, {"ids": quests}) if quests else []:
        steps.setdefault(r["quest"], []).append({"node_id": r["step"], "title": r["title"]})
    out = {}
    dated = {}  # milestone id -> {step id: its date}
    for r in rows:
        if "Step" in r["labels"]:
            out.setdefault(r["milestone"], []).append({"node_id": r["child"], "title": r["title"]})
            if r.get("due"):
                dated.setdefault(r["milestone"], {})[r["child"]] = str(r["due"])[:10]
        elif "Quest" in r["labels"]:
            out.setdefault(r["milestone"], []).extend(steps.get(r["child"], []))
    today = day.isoformat()

    def when(step_id, due):  # the Step dated today, then an earlier one, then one with no date, then a later one
        if step_id not in due:
            return 2
        return 0 if due[step_id] == today else 1 if due[step_id] < today else 3

    for milestone, items in out.items():
        due = dated.get(milestone, {})
        items.sort(
            key=lambda s: (when(s["node_id"], due), due.get(s["node_id"], ""))
        )  # stable: ties keep the planned order
    return out


def _limit_break_down(query, states):
    """Only a goal Session 5 accepts as its scope (one of the goals around the centre) lists `break_down`: one query for the projection."""
    goals = [s for s in states.values() if s["type"] == "goal" and "break_down" in s["actions"]]
    if not goals:
        return
    related = {r["id"] for r in query(q.RELATED_GOALS_OF_THE_CENTRE)}
    for state in goals:
        if state["node_id"] not in related:
            state["actions"] = [a for a in state["actions"] if a != "break_down"]


def _mark_not_broken_down(query, states, ctx, day):
    """Each live Goal (never the centre: its block holds Goals) says whether nothing is under it yet: no Milestone and no Step. Nothing is stored; one query answers for them all.

    A waiting Goal other than the start goal also says `opens_on`, the ISO date of the first weekly review, until that day has passed."""
    goals = [
        i for i, s in states.items() if s["type"] == "goal" and s["state"] == "goal" and "not_broken_down" not in s
    ]
    if not goals:
        return
    broken = {r["id"] for r in query(q.GOALS_BROKEN_DOWN)}
    for i in goals:
        states[i]["not_broken_down"] = i not in broken
    waiting = [i for i in goals if states[i]["not_broken_down"] and i != ctx.settings.get("start_goal")]
    opens = _opening_day(query, ctx, day) if waiting else None
    for i in waiting if opens else ():
        states[i]["opens_on"] = opens.isoformat()


def _opening_day(query, ctx, day):
    """The day a waiting Goal opens (the first weekly review, as the setup's closing words name it), or None once `day` is past it or without a finished setup or a review Habit."""
    done = ctx.settings.get("setup_complete_on")
    habit = next((r["props"] for r in query(q.ROLE_HABITS) if r["props"].get("role") == "weekly_review"), None)
    if not done or habit is None:
        return None
    start = date.fromisoformat(str(done)[:10]) + timedelta(days=setup_needs.DAYS_ON["first_weekly_review"])
    opens = setup_needs.first_review_on(habit, start)
    return opens if opens and day <= opens else None


def _all_cells():
    return [f"{r}-{c}" for r in range(1, 10) for c in range(1, 10)]


def _type(label_list):
    return next(t for t in m.NODE_TYPES if t in label_list)


def _placements(row):
    """Who stands in which cell: [(cell, node id, rank, position)], plus the day's events and each node's properties."""
    centre = row["centre"]
    props, labels = {centre["id"]: centre}, {centre["id"]: row.get("centre_labels") or ["Node", "Goal"]}
    placements = [(view.cell_of(4, m.CENTRE_CELL), centre["id"], 0, 0)]
    seen = set()
    for r in row["rows"]:
        ring, rp = r["ring"], r["ring_position"]
        if ring is None or rp not in m.READING_INDEX:
            continue
        block = m.READING_INDEX[rp]
        props[ring], labels[ring] = r["ring_props"], r["ring_labels"]
        if ("ring", ring) not in seen:
            seen.add(("ring", ring))
            rank = r["ring_rank"] if r["ring_rank"] is not None else LATE
            placements.append((view.cell_of(4, block), ring, rank, rp))
            placements.append((view.cell_of(block, m.CENTRE_CELL), ring, rank, rp))
        child, cp = r["child"], r["child_position"]
        if child is None or cp not in m.READING_INDEX or (ring, child) in seen:
            continue
        seen.add((ring, child))
        props[child], labels[child] = r["child_props"], r["child_labels"]
        rank = r["child_rank"] if r["child_rank"] is not None else LATE
        placements.append((view.cell_of(block, m.READING_INDEX[cp]), child, rank, cp))
    return centre, row["ev"], placements, props, labels


def _live_nodes(edges, centre_id):
    """The nodes reachable from the centre through live links. A related Goal marked `live: false` is a parked branch."""
    below = {}
    for e in edges:
        below.setdefault(e["parent"], []).append(e)
    live, queue = {centre_id}, [centre_id]
    while queue:
        parent = queue.pop()
        for e in below.get(parent, []):
            if e["child"] in live:
                continue
            if parent == centre_id and "Goal" in e["child_labels"] and e["child_live"] is False:
                continue
            live.add(e["child"])
            queue.append(e["child"])
    return live


def _counts(event):
    """A done counts when the person made it, or when it was acknowledged as accepted."""
    return event["kind"] == "done" and (event["actor"] == "person" or event.get("ack") == "accepted")


def _resolved_before(rows):
    return {r["id"] for r in rows if _counts(r) or r["kind"] == "skipped"}


def _resolved_before_day(query, step_ids, day):
    """The Steps resolved on an earlier day than `day` (the day is kept here, not in the query: see `RESOLVED_ON_STEPS`)."""
    if not step_ids:
        return set()
    return _resolved_before([r for r in query(q.RESOLVED_ON_STEPS, {"ids": step_ids}) if r["day"] < day])


def _state(
    node_id,
    props,
    typ,
    centre_id,
    live,
    today,
    steps_of,
    resolved_before,
    day,
    low=False,
    worst=frozenset(),
    ack_event_id=None,
    week_done=None,
):
    node = {**props, "type": typ}
    events = list(today.get(node_id, []))
    next_step = None
    if typ in ("Quest", "Milestone"):
        steps = steps_of.get(node_id, [])
        for s in steps:
            kept = today.get(s["node_id"], [])
            events += (
                [e for e in kept if _counts(e) or e["kind"] == "skipped"] if typ == "Milestone" else kept
            )  # a Milestone's square moves only with what counts: work waiting on a Step leaves it as it was
        gone = {s["node_id"] for s in steps if s["node_id"] in resolved_before or _resolved_today(today, s["node_id"])}
        next_step = next((s for s in steps if s["node_id"] not in gone), None)
    done = _done_of(typ, props, events, next_step)
    skipped = sum(1 for e in events if e["kind"] == "skipped")
    planned = any(e["kind"] == "planned_today" for e in events)
    parked = node_id not in live
    time_slots = []
    if typ == "Habit":
        for name in _slot_names(props, day):
            mine = [e for e in events if e.get("slot") == name]
            status = (
                "done"
                if any(_counts(e) for e in mine)
                else "skipped"
                if any(e["kind"] == "skipped" for e in mine)
                else "pending"
            )
            time_slots.append({"name": name, "status": status})

    if typ in ("Goal", "Milestone"):
        target = 0
        state = _container_state(node_id, props, typ, centre_id, parked)
        target = _milestone_target(typ, props, state, next_step, done)
    else:
        if parked:
            target = 0
        elif typ == "Habit":
            target = schedule.habit_target(props, day, week_done)
        elif typ == "Quest":
            target = 0 if props.get("delivered_at") else int(props.get("daily_target", 1))
        else:  # a Step: 1 until it is done or skipped, and gone from the grid once it was resolved on an earlier day
            target = 0 if node_id in resolved_before else 1
        if not parked:  # a low-capacity day keeps only the worst-day Habits that are scheduled, at 1
            target = kept_target(typ, node_id, target, low, worst)
        if target == 0 and planned and not parked:
            target = 1
        state = "parked" if parked else "active" if target > 0 else "resting"

    waiting = (
        ack_event_id is not None
    )  # an agent's done that waits, on any day: the whole-store set decides (9.1 amended)
    through_ai = any(
        e["kind"] == "done" and e["actor"] == "person" and (e["via"] or "").startswith("ai:") for e in events
    )
    mine = [e for e in events if e["kind"] == "done" and e["actor"] == "person"]
    resolved = done + skipped if typ == "Step" else done  # a Step done or skipped today is resolved
    open_slot = any(t["status"] == "pending" for t in time_slots)  # the same facts that paint each slot's segment
    actions = _actions(
        typ,
        state,
        target,
        slot_mode=bool(time_slots),
        waiting=waiting,
        done=resolved,
        undo=bool(mine),
        open_slot=open_slot,
    )
    actions = _milestone_actions(typ, next_step, actions)
    if (
        typ == "Goal" and state == "goal" and "open_block" in actions
    ):  # a live related Goal: Session 5 runs on it, right after the keys that open it
        actions.insert(actions.index("open_block") + 1, "break_down")
    if typ in ("Goal", "Milestone") and state not in ("achieved", "parked") and not m.lasting_pillar(props):
        actions.insert(actions.index("details") if "details" in actions else len(actions), "confirm_achieved")
    from intendora.ops import successors  # here, not at the top: successors reaches history, which reads this module

    if (
        typ in ("Goal", "Milestone") and successors.why_not_add(typ, props) is None
    ):  # what comes next: offered by the rule `add_successor` raises
        actions.insert(actions.index("details") if "details" in actions else len(actions), "add_successor")
    ai_names = [
        e["via"][len("ai:") :]
        for e in events
        if e["kind"] == "done" and e["actor"] == "person" and (e.get("via") or "").startswith("ai:")
    ]
    ai_name = ai_names[-1] if ai_names else None
    undo_event_id = max(mine, key=lambda e: e["seq"])["eid"] if mine else None
    out = view.node_state(
        node, target=target, done_today=done, state=state, time_slots=time_slots, next_step=next_step,
        waiting_ack=waiting, through_ai=through_ai, goal_colour=props.get("colour"),
        actions=actions,
        ai_name=ai_name, undo_event_id=undo_event_id, ack_event_id=ack_event_id, seq=max((e["seq"] for e in events), default=0),
        icon=props.get("icon") or _ICON[typ],
        **_dates_of(props, typ, day, resolved),
    )  # fmt: skip
    if typ == "Habit":
        _habit_keys(out, props, state, day, week_done, done)
    _mark_put_off(out, today.get(node_id, []))
    has_work = state == "active" and target > done + skipped and not out.get("evening")
    return out, has_work  # and whether it still has work left


def _mark_put_off(out, events):
    """A square the person put off for the day: a day's event, never counted. It waits under "Also possible today" and is back tomorrow."""
    if any(e["kind"] == "not_today" for e in events):
        out["not_today"] = True


def _done_of(typ, props, events, next_step):
    """The Dones counted on a square today. A Milestone whose daily number is one names its next Step on its key: once a Step is done the key shows
    the one after it with that Step's own count, 0."""
    if typ == "Milestone" and next_step is not None and int(props.get("daily_target") or 1) <= 1:
        return 0
    return sum(1 for e in events if _counts(e))


def _dates_of(props, typ, day, resolved):
    """The dates a square shows: a Step's own (`later` when it is dated after the day and not done), a Milestone's finish line."""
    out = {}
    if typ == "Step" and props.get("due_date"):
        due = str(props["due_date"])[:10]
        out["due_date"] = due
        if due > day.isoformat() and not resolved:
            out["later"] = True
        elif due < day.isoformat() and not resolved:
            out["aged"] = True  # still open on a second day: the page offers two quiet choices under it
    if (typ == "Milestone" or props.get("role") == "centre") and props.get(
        "target_date"
    ):  # the main goal's date is said in Today's sentence
        out["target_date"] = str(props["target_date"])[:10]
        if props.get("date_precision"):
            out["date_precision"] = props["date_precision"]
    return out


def _habit_keys(out, props, state, day, week_done, done):
    """What only a Habit says: an evening one, a weekly count, and the days a resting one is scheduled (then it cannot be pressed)."""
    if props.get("evening") is True:
        out["evening"] = True  # asked the next morning: no work on its own day
    if props.get("schedule_kind") == "weekly" and week_done is not None:
        out["week"] = {"done": week_done + done, "count": int(props.get("schedule_per_week") or 1)}
    if state == "resting" and not schedule.scheduled_on(props, day) and schedule.days_words(props):
        out["rest_days"] = schedule.days_words(props)  # the days it is scheduled, in words
        out["actions"] = [a for a in out["actions"] if a not in ("plan_for_today", "do_it_anyway")]


def _mark_habit_offer(query, states, props):
    """A Step the AI heard come back, with no answer yet to the offer of a Habit and a place for one: the page offers the card in its sheet."""
    from intendora.ops.habit_offer import habit_home

    for node_id, state in states.items():
        p = props[node_id]
        if (
            state["type"] == "step"
            and p.get("comes_back") is True
            and not p.get("habit_offer_answered")
            and habit_home(query, node_id)
        ):
            state["habit_offer"] = True


def _week_dones(query, habit_ids, props, day):
    """{id: the person's counted Dones from Monday to the day before `day`} for the weekly Habits among `habit_ids`; {} when there are none."""
    weekly = [i for i in habit_ids if schedule.counts_by_the_week(props[i])]
    out = {i: 0 for i in weekly}
    if not weekly:
        return out
    for back in range(day.weekday(), 0, -1):  # Monday up to yesterday: none on a Monday
        for e in query(q.DAY_EVENTS_OF, {"ids": weekly, "day": day - timedelta(days=back)}):
            if _counts(e):
                out[e["id"]] += 1
    return out


def _milestone_target(typ, props, state, next_step, done):
    """GR37: a Milestone's square counts as a Quest's does: its daily number (1 when none) while it has a Step to do or one was done today."""
    if typ == "Milestone" and state == "milestone" and (next_step is not None or done > 0):
        return max(int(props.get("daily_target") or 1), 1)
    return 0


def _milestone_actions(typ, next_step, actions):
    """With no Step left a Milestone's square has nothing to do: Confirm reached is offered in place of Done."""
    return [a for a in actions if a != "done"] if typ == "Milestone" and next_step is None else actions


def _slot_names(habit, day):
    """The time slots shown for a Habit on `day`: a time-slots Habit's own, and the slots a count Habit also lists."""
    named = schedule.slots_on(habit, day)
    if not named and schedule.scheduled_on(habit, day):
        named = list(habit.get("time_slots") or [])
    return named


_ICON = {
    "Goal": "target",
    "Milestone": "flag",
    "Quest": "list-numbers",
    "Step": "check",
    "Habit": "repeat",
}  # Phosphor icons in the style of the others (1 Dec: a Quest is a series of steps in order; a Habit repeats)


def _resolved_today(today, step_id):
    return any(_counts(e) or e["kind"] == "skipped" for e in today.get(step_id, []))


def _container_state(node_id, props, typ, centre_id, parked):
    if node_id == centre_id:
        return "centre"
    if props.get("status") == "achieved":
        return "achieved"
    if parked:
        return "parked"
    return "goal" if typ == "Goal" else "milestone"


def _actions(typ, state, target, slot_mode, waiting=False, done=0, undo=False, open_slot=True):
    base = _base_actions(typ, state, target, slot_mode, waiting, done, open_slot)
    if typ == "Step" and done >= target > 0:
        base = [
            a for a in base if a not in ("done", "skip")
        ]  # a Step that is done or skipped looks resolved: nothing left to do or skip
    if undo and "undo" not in base:
        base.insert(base.index("done") + 1 if "done" in base else 0, "undo")
    return base


def _base_actions(typ, state, target, slot_mode, waiting, done, open_slot=True):
    tail = ["details", "why", "history"]
    if waiting and typ in ("Step", "Quest", "Habit") and state != "parked":
        rest = _actions(typ, state, target, slot_mode, done=done, open_slot=open_slot)
        if typ in ("Step", "Quest"):
            rest = [a for a in rest if a != "done"]  # `record_event` refuses it while work waits
        return ["acknowledge", *rest]
    if typ == "Goal":
        return ["open_block", *tail]
    if typ == "Milestone" and state == "milestone" and target > 0:
        return ["done", *tail]  # GR37: the next step of the Milestone's own Steps and Quests
    if typ == "Milestone" or state == "parked":
        return tail
    if target == 0:
        return ["plan_for_today", "do_it_anyway", *tail]
    if typ == "Quest":
        return ["done", "mark_delivered", *tail]
    if (
        slot_mode
    ):  # a slot already done or skipped today is not offered again: with every slot resolved only the reads are left
        return ["done", "skip_time_slot", *tail] if open_slot else tail
    if typ == "Habit":  # a Habit is skipped one time slot at a time: with no slot today it has nothing to skip
        return ["done", *tail]
    return ["done", "skip", *tail]


SLOT_ORDER = ("morning", "midday", "noon", "afternoon", "evening", "night")


def slot_rank(state):
    """Where a Habit's first time slot still to do falls in the day (0 morning ... ); a square with none sorts after every such Habit."""
    pending = [t["name"] for t in state.get("time_slots") or [] if t["status"] == "pending"]
    if not pending:
        return len(SLOT_ORDER) + 1
    name = str(pending[0]).strip().lower()
    return SLOT_ORDER.index(name) if name in SLOT_ORDER else len(SLOT_ORDER)


def _mark_order(query, states, open_ids, placements, props, owned, day, aside=frozenset()):  # noqa: C901 - one top-to-bottom ordering
    """Number the day's squares and mark the one that is next.

    Every placed square with a count today (an evening Habit has none) gets `day_order`, 1 first, done ones too so a Done renumbers
    nothing. The order is: priority; then a Habit's time slot still to do, slot by slot (morning, midday, evening), before every square without one; a Step whose date is due within seven days or has passed, the soonest first; the person's
    picked order; any later date; rank, position, id. A square that follows a square with work left says `waits_behind`. `suggested_next`
    is the lowest number that still has work and does not wait; `first_because` says on that square alone whether its date or its
    pick put it there. A Milestone's own Steps keep their planned order: no date, no pick.
    """
    best = {}
    for _cell, node_id, rank, position in placements:
        best[node_id] = min(best.get(node_id, (LATE, LATE)), (rank, position))
    counted = [i for i in best if states[i]["target"] > 0 and not states[i].get("evening")]
    if not counted:
        return
    soon = (day + timedelta(days=7)).isoformat()
    due = {i: None if i in owned else _due_text(states[i], props[i]) for i in counted}
    picked = {i: None if i in owned or states[i]["type"] != "step" else props[i].get("picked") for i in counted}
    near = {i: due[i] is not None and due[i] <= soon for i in counted}

    today = day.isoformat()

    def soonest(i):
        """Among the dates within the week: the one dated today first, then the leftovers (earlier dates), then the days ahead, each soonest first."""
        if not near[i]:
            return (3, "")
        return (0 if due[i] == today else 1 if due[i] < today else 2, due[i])

    def key(i):
        return (
            PRIORITY_ORDER[states[i]["priority"]],
            slot_rank(states[i]), soonest(i), picked[i] or LATE,
            due[i] or "9999-12-31", *best[i], i,
        )  # fmt: skip

    order = sorted(counted, key=key)
    behind = {r["from_id"]: r["to_id"] for r in query(q.LIVE_FOLLOWS)}
    for n, node_id in enumerate(order, 1):
        states[node_id]["day_order"] = n
        if behind.get(node_id) in open_ids:
            states[node_id]["waits_behind"] = behind[node_id]
    _hold_undated(states, order, open_ids, due, day, aside, picked)
    first = next(
        (i for i in order if i in open_ids and "waits_behind" not in states[i] and not _off_today(states[i])), None
    )
    if first is None:
        return
    states[first]["suggested_next"] = True
    mine = picked[first]
    earlier = [
        picked[i]
        for i in order
        if i in open_ids and i != first and picked[i] and states[i]["priority"] == states[first]["priority"]
    ]
    if mine and all(mine < other for other in earlier):  # why this one is first, said only when true
        states[first]["first_because"] = {"why": "picked", "order": mine}
    elif due[first]:
        states[first]["first_because"] = {"why": "due", "date": due[first]}


def _off_today(state):
    """A Step dated after today, an undated one Today leaves out, or a square put off for the day: none is raised."""
    return bool(state.get("later") or state.get("held") or state.get("not_today"))


def first_key(nodes):
    """The square whose key the page raises first on Today, from the day's own squares: the one the closing words and the morning line name, so they say what the person sees.

    It follows the tray (`tray.js`, `ordered`): the squares of the day that carry a count and are not resting, put off for the day, waiting for another square, held or dated later; their day order, lowest first, a square without a number after the numbered ones, an evening Habit last. A Milestone with a next Step counts, and is named by that Step (`next_step`), as its key is."""

    def rank(n):
        return 2 if n.get("evening") else 0 if isinstance(n.get("day_order"), int) else 1

    shown = [
        n
        for n in nodes
        if n["type"] in ("habit", "step", "quest", "milestone")
        and (n.get("target") or 0) > 0
        and n["state"] not in ("parked", "resting")
        and not n.get("later")
        and not n.get("held")
        and (n.get("done_today") or 0) < n["target"]
    ]
    shown.sort(key=lambda n: (rank(n), n["day_order"] if rank(n) == 0 else 0))
    return next((n for n in shown if not n.get("waits_behind") and not n.get("not_today")), None)


def _hold_undated(states, order, open_ids, due, day, aside=frozenset(), picked=None):
    """Today lists the open Steps dated today or yesterday; with none, it suggests exactly one open Step so it is never empty: the oldest Step
    whose day went by (it then carries no date), else the first undated one in the day's order; a Step put off for the day ("Not today") is
    skipped and stays listed, without its date. Every other waiting Step, undated or passed, is `held`: off Today, listed under its pillar's "Waiting, no day yet"."""
    today = day.isoformat()
    steps = [i for i in order if states[i]["type"] == "step"]
    stale_before = (day - timedelta(days=1)).isoformat()
    stale = sorted((i for i in steps if due[i] and due[i] < stale_before and i in open_ids), key=lambda i: (due[i], i))
    due_now = any(
        (due[i] or "9999") <= today for i in steps if i in open_ids and i not in stale
    )  # a Milestone's own Steps keep no date here, as in the order
    undated = [i for i in steps if not due[i] and i in open_ids]
    chosen = None
    if not due_now:
        chosen = next((i for i in [*stale, *undated] if "waits_behind" not in states[i] and i not in aside), None)
    # The day's total is fixed when the day starts: the Step that a Done lets Today suggest (it was not the one suggested before that Done) is
    # `released`: it shows as a key and can be done, but it is not counted in the day's total. A Step the person put on the day on purpose (a date of
    # today, a place in the day) is never the one suggested here, so it counts.
    gone = {
        i for i in steps if states[i]["done_today"] > 0 and i not in open_ids
    }  # the Steps a Done of today took off the open ones
    if gone:
        at_start = [i for i in steps if i in open_ids or i in gone]
        due_then = any((due[i] or "9999") <= today for i in at_start)
        stale_then = sorted((i for i in at_start if due[i] and due[i] < stale_before), key=lambda i: (due[i], i))
        undated_then = [i for i in at_start if not due[i]]
        chosen_then = None
        if not due_then:
            chosen_then = next(
                (i for i in [*stale_then, *undated_then] if "waits_behind" not in states[i] and i not in aside), None
            )
        for i in [c for c in (chosen, *gone) if c is not None]:
            dated = bool(due[i]) and due[i] >= stale_before
            if not dated and i != chosen_then and not (picked or {}).get(i):
                states[i]["released"] = True
    for i in [*stale, *undated]:
        if i == chosen or i in aside:
            for name in ("due_date", "later"):
                states[i].pop(name, None)
        else:
            states[i]["held"] = True
            for name in ("due_date", "aged", "later"):
                states[i].pop(name, None)


def _name_pillars(query, states, edges, steps_of):
    """A held Step says `pillar`: the title of the live pillar it hangs under (through its Quest when it is one's Step), for its row under
    "Waiting, no day yet"."""
    held = [i for i, s in states.items() if s["type"] == "step" and s.get("held")]
    if not held:
        return
    parents = {}
    for e in edges:
        parents.setdefault(e["child"], []).append(e["parent"])
    for quest, items in steps_of.items():
        for item in items:
            parents.setdefault(item["node_id"], []).append(quest)
    pillars = {r["id"]: r["title"] for r in query(q.LIVE_PILLARS)}
    for i in held:
        seen, queue = {i}, [i]
        while queue:
            at = queue.pop(0)
            if at in pillars:
                states[i]["pillar"] = pillars[at]
                break
            for up in parents.get(at, []):
                if up not in seen:
                    seen.add(up)
                    queue.append(up)


def _due_text(state, props):
    """A placed Step's real due date as YYYY-MM-DD text; None for any other square or an undated Step."""
    value = props.get("due_date") if state["type"] == "step" else None
    return str(value)[:10] if value else None


__all__ = ["Ctx", "check_centre", "node_state_of", "project", "project_around", "read_day"]
