"""The parts that write the daily routine (slice keep-v2): `routine` (once per goal), `routine-after-a-week` and `quiet-day`.

`routine` makes the Habits of one goal: 6.1's list in order (a place in the list is the link's `rank`). An entry `{item: "draft:<key>"}` is a parked 5.1 item typed `repeated`: its title, its goal
(the part's scope) and its parked 5.r reason; an entry `{title}` is a Habit named here, its goal 6.n1 and its reason 6.n2. A Habit takes its handle from where it comes from: the `draft:<key>`,
`new:6.1.<place>` or `new:6.6.0`; the Habit keeps it (`setup_handle`) because the later parts (6.2, 6.8) name a Habit by it after the drafts are gone. A Habit without a minimum, without a
daily target of 1 or more, under a goal that is not a kept goal, or with no free place under its goal stays a draft with the others it was made from. On the first run only, 6.9 gives the
weekday of the two review Habits, made from the script's `creates`; their reasons are proposed and the person may rewrite them with a line keyed `creates|<role>`. 6.n3 `Make [Goal] live` makes
a finished, parked goal live. The used parked drafts are deleted here, since the engine consumes only this part's own.
"""

import json

from intendora import content
from intendora import model as m
from intendora import queries as q
from intendora.ops import Refused
from intendora.ops import settings as settings_mod
from intendora.ops import setup_position as position

from . import _v2 as v2

NO_ITEM = "its title"
NO_MINIMUM = "a minimum"
NO_TARGET = "a daily target"
NO_GOAL = "a kept goal to sit under"
NO_PLACE = "a free place under its goal"
SKIP = "Skip"
ACT_HANDLE = "new:6.6.0"
MAKE_LIVE = "make_live"
PER_HABIT = ("6.2", "6.3", "6.4", "6.5a", "6.5b", "6.n1", "6.n2", "6.n3")
HABIT_BY_HANDLE = "MATCH (h:Habit) WHERE h.setup_handle = $handle OR h.id = $handle RETURN h.id AS id ORDER BY h.id"
_text = v2.text
_list = v2.as_list


def _creates():
    part = position.part_of(content.load_script(), "routine")
    return (part or {}).get("creates") or []


def _parked_draft(tx, key):
    """`(value, found)` of a parked draft of the block: its value as stored, and whether the draft is there."""
    rows = tx.query(q.GET_DRAFT, {"key": key})
    if not rows:
        return None, False
    raw = rows[0]["props"].get("value_json")
    return (json.loads(raw) if isinstance(raw, str) else None), True


def _candidates(tx, drafts, h):
    """The Habits 6.1 lists, in order: `{handle, rank, title, source_key, found}` (`source_key` set for a parked 5.1 item)."""
    out = []
    for place, entry in enumerate(_list(h.answered(drafts, "6.1")), 1):
        if not isinstance(entry, dict):
            continue
        if _text(entry.get("item")) and str(entry["item"]).startswith("draft:"):
            key = entry["item"][len("draft:") :]
            value, found = _parked_draft(tx, key)
            out.append(
                {"handle": entry["item"], "rank": place, "title": _text(value), "source_key": key, "found": found}
            )
        elif _text(entry.get("title")):
            out.append(
                {
                    "handle": f"new:6.1.{place}",
                    "rank": place,
                    "title": entry["title"],
                    "source_key": None,
                    "found": True,
                }
            )
    return out


def _schedule(value):
    """The schedule 6.5b names, as the file shapes it; daily when there is none."""
    if isinstance(value, dict):
        kind = value.get("kind")
        if kind == "weekdays" and _list(value.get("weekdays")):
            return {"kind": "weekdays", "weekdays": list(value["weekdays"])}
        if kind == "monthly" and value.get("nth") is not None and value.get("weekday"):
            return {"kind": "monthly", "nth": value["nth"], "weekday": value["weekday"]}
    return {"kind": "daily"}


def _target(value):
    """`(daily_target, mode, time_slots)` of 6.5a, or None when there is no daily target of 1 or more."""
    if not isinstance(value, dict):
        return None
    target = value.get("daily_target")
    if isinstance(target, bool) or not isinstance(target, int) or target < 1:
        return None
    mode = "time_slots" if value.get("mode") in ("time_slots", "slot") else "count"
    slots = [s for s in _list(value.get("time_slots")) if isinstance(s, str)] if mode == "time_slots" else []
    return target, mode, slots


def _reason(h, drafts, handle, parked_value, parked_found):
    """`(reason, reason_source)`: the parked 5.r reason, else 6.n2, else `Not yet known`."""
    if parked_found:
        if _text(parked_value):
            return parked_value, "person"
        if h.is_marker(parked_value):
            return h.NOT_YET_KNOWN, "not_yet_known"
    said = _text(h.answered(drafts, "6.n2", handle))
    if said is not None:
        return said, "person"
    return h.NOT_YET_KNOWN, "not_yet_known"


def _goal(related, h, drafts, candidate):
    """The id and props of the kept goal the Habit sits under, or `(None, None)`."""
    if candidate["source_key"] is not None:
        goal = candidate["source_key"].split("|")[0]
    else:
        goal = _text(h.answered(drafts, "6.n1", candidate["handle"]))
    props = related.get(goal)
    return (goal, props) if props is not None else (None, None)


def _held(drafts, handle, missing, candidate, h):
    """What stays a draft for a Habit that is not written: its own drafts, and the list that names it when that is where its title lives."""
    keys = [k for k, v in drafts.items() if v["item"] == handle and v["question"] in PER_HABIT]
    if candidate["source_key"] is None:
        source = h.key("6.6", "0", h.scope) if handle == ACT_HANDLE else h.key("6.1", "0", h.scope)
        if source in drafts:
            keys.append(source)
    return {"key": keys[0] if keys else h.key("6.3", handle, h.scope), "missing": missing, "keys": keys}


def _make_habits(tx, ctx, drafts, h, candidates, *, first_rank=None):
    """The Habits of `candidates`: `(nodes, links, held, written, cleanup, make_live)`."""
    related = v2.related(tx)
    nodes_out, links, held, written, cleanup, make_live = [], [], [], {}, [], []
    taken = {}
    for candidate in candidates:
        handle = candidate["handle"]
        minimum = _text(h.answered(drafts, "6.3", handle))
        target = _target(h.answered(drafts, "6.5a", handle))
        goal, goal_props = _goal(related, h, drafts, candidate)
        title = candidate["title"]
        if title is None or not candidate["found"]:
            missing = NO_ITEM
        elif minimum is None:
            missing = NO_MINIMUM
        elif target is None:
            missing = NO_TARGET
        elif goal is None:
            missing = NO_GOAL
        else:
            missing = None
        place = None
        node_id = h.new_id("Habit", handle) if missing is None else None
        if missing is None:
            kept_link = v2._live_link_between(tx, node_id, goal)  # noqa: SLF001  (a Habit made by an earlier Keep keeps its square)
            if kept_link is not None and kept_link.get("position") is not None:
                place = kept_link["position"]
            else:
                used = {r["position"] for r in tx.query(q.KEEP_USED_POSITIONS, {"parent": goal})}
                place = h.lowest_free_position(goal, taken.get(goal, set()) | used)
            if place is None:
                missing = NO_PLACE
        if missing is not None:
            held.append(_held(drafts, handle, missing, candidate, h))
            continue
        taken.setdefault(goal, set()).add(place)
        daily_target, mode, slots = target
        written[handle] = node_id
        shape = {
            "id": node_id, "title": title, "minimum": minimum, "daily_target": daily_target, "mode": mode,
            "time_slots": slots, "schedule": _schedule(h.answered(drafts, "6.5b", handle)),
        }  # fmt: skip
        said = _text(h.answered(drafts, "6.4", handle))
        if said is not None:
            shape["when_where"] = said
        spec = v2.create_habit(tx, ctx, shape, handle)
        nodes_out.append(spec)
        parked_value, parked_found = None, False
        if candidate["source_key"] is not None:
            owner, _, item = candidate["source_key"].split("|")
            reason_key = f"{owner}|5.r|new:5.1.{item}"
            parked_value, parked_found = _parked_draft(tx, reason_key)
            cleanup += [candidate["source_key"], reason_key, f"{owner}|5.2|new:5.1.{item}"]
        reason, source = _reason(h, drafts, handle, parked_value, parked_found)
        rank = candidate["rank"] if first_rank is None else first_rank(goal)
        links.append(
            {
                "type": "SUPPORTS", "from": node_id, "to": goal, "reason": reason, "reason_source": source,
                "rank": rank, "position": place,
            }
        )  # fmt: skip
        choice = h.mapped("6.n3", h.answered(drafts, "6.n3", handle))
        if choice == MAKE_LIVE and goal_props.get("unfinished") is not True and not v2.is_live(goal_props):  # noqa: SIM102
            if goal not in make_live:
                make_live.append(goal)
    return nodes_out, links, held, written, cleanup, make_live


def _review_habits(h, lines, centre, weekday):
    """The two review Habits of the first run: their nodes and links, and the reasons proposed."""
    edits = {}
    for line in lines:
        key = str(line.get("key"))
        if key.startswith("creates|") and _text(line.get("value")):
            edits[key.split("|", 1)[1]] = line["value"]
    nodes_out, links, proposed = [], [], []
    for creates in _creates():
        role = creates["role"]
        schedule = creates["schedule"]
        if "from_question" in schedule:
            schedule = {"kind": "weekdays", "weekdays": [weekday]}
        node_id = h.new_id("Habit")
        nodes_out.append(
            {
                "id": node_id, "type": "Habit", "title": creates["title"], "minimum": creates["minimum"], "role": role,
                "daily_target": creates["daily_target"], "mode": creates["mode"], "schedule": schedule,
            }
        )  # fmt: skip
        said = edits.get(role)
        reason = said or creates["proposed_reason"]
        source = "person" if said else "suggested:system"
        links.append(
            {"type": "SUPPORTS", "from": node_id, "to": centre["id"], "reason": reason, "reason_source": source}
        )
        proposed.append({"key": f"creates|{role}", "text": reason, "source": source})
    return nodes_out, links, proposed


# ================================================================ routine
def build_routine(tx, ctx, drafts, lines, h):
    centre = h.centre()
    stored = (tx.query(q.GET_SETTINGS) or [{"props": {}}])[0]["props"]
    first_run = not any(str(k).startswith("routine:") for k in stored.get("setup_kept") or []) and not tx.query(
        q.ROLE_HABITS
    )  # a reopened first run makes no second pair of reviews
    weekday = None
    if first_run:
        weekday = _text(h.mapped("6.9", h.answered(drafts, "6.9")))
        if weekday is None:
            raise Refused(
                "the_review_weekday_is_needed", "Choose the day of the week you will look back over the week.", "6.9",
                "Answer 6.9 with a day of the week.",
            )  # fmt: skip
    seq = v2.seq_now(tx)
    nodes_out, links, held, written, cleanup, make_live = _make_habits(tx, ctx, drafts, h, _candidates(tx, drafts, h))
    proposed = []
    if first_run:
        review_nodes, review_links, proposed = _review_habits(h, lines, centre, weekday)
        nodes_out += review_nodes
        links += review_links
    nodes_out += [{"id": goal, "type": "Goal", "live": True} for goal in make_live]
    if (
        not first_run
    ):  # a weekday changed on a reopen moves the weekly review's schedule: an edit of that Habit, never a second one
        day = _text(h.mapped("6.9", h.answered(drafts, "6.9")))
        if day is not None:
            settings_mod.move_weekly_review(tx, ctx, day, v2.OP)
    if cleanup:
        h.forget_drafts(cleanup)
    v2.came_through(tx, drafts, seq)
    out = {"nodes": nodes_out, "links": links, "held_back": held, "proposed_reasons": proposed}
    worst = _worst_day_added(tx, drafts, h, written, stored)
    if worst:
        out["settings"] = worst
    return v2.merged(out, v2.advice(tx, ctx, make_live))


def _worst_day_added(tx, drafts, h, written, stored):
    """6.8 in the first sitting (brief 1): routine runs once per live goal, so this goal's ticked Habits are ADDED to `settings.worst_day` (a draft
    Habit's handle becomes the Habit this Keep made; one held back adds nothing) and another goal's stay; the note kept is the last one said."""
    worst = h.answered(drafts, "6.8")
    if not isinstance(worst, dict):
        return {}
    held = [str(x) for x in stored.get("worst_day") or []]
    ticked = [written.get(handle) or _habit_for(tx, handle) for handle in _list(worst.get("ticked"))]
    out = {}
    added = held + [x for x in dict.fromkeys(ticked) if x and x not in held]
    if added:
        out["worst_day"] = added
    if _text(worst.get("note")) is not None:
        out["worst_day_note"] = worst["note"]
    return out


# ================================================================ routine-after-a-week (6.2, 6.6, 6.7a)
def _habit_for(tx, handle):
    rows = tx.query(HABIT_BY_HANDLE, {"handle": handle})
    return rows[0]["id"] if rows else None


def build_routine_after_a_week(tx, ctx, drafts, lines, h):  # noqa: ARG001
    nodes_out, held, settings = [], [], {}
    for draft in drafts.values():
        if draft["question"] != "6.2":
            continue
        said = _text(draft["value"])
        if said is None:
            continue
        habit = _habit_for(tx, draft["item"])
        if habit is None:
            held.append({"key": draft["key"], "missing": "the Habit it belongs to", "keys": [draft["key"]]})
        else:
            nodes_out.append({"id": habit, "type": "Habit", "month_result": said})
    daily_time = _text(h.answered(drafts, "6.7a"))
    if daily_time is not None:
        settings["daily_time"] = daily_time
    sharpest = h.answered(drafts, "6.7c")
    if sharpest in m.SHARPEST_HOURS:  # Not yet known keeps nothing
        settings["sharpest_hours"] = sharpest
    links, make_live = [], []
    act = _text(h.answered(drafts, "6.6"))
    seq = v2.seq_now(tx)
    if act is not None and act != SKIP:
        candidate = {"handle": ACT_HANDLE, "rank": 1, "title": act, "source_key": None, "found": True}
        made, linked, lacks, _, _, make_live = _make_habits(
            tx, ctx, drafts, h, [candidate], first_rank=lambda goal: v2.next_rank(tx, goal)
        )
        nodes_out += made
        links += linked
        held += lacks
        nodes_out += [{"id": goal, "type": "Goal", "live": True} for goal in make_live]
    v2.came_through(tx, drafts, seq)
    return v2.merged(
        {"nodes": nodes_out, "links": links, "held_back": held, "settings": settings}, v2.advice(tx, ctx, make_live)
    )


# ================================================================ quiet-day (6.8)
def build_quiet_day(tx, ctx, drafts, lines, h):  # noqa: ARG001
    worst = h.answered(drafts, "6.8")
    settings = {}
    if isinstance(worst, dict):
        ids = [x for x in (_habit_for(tx, handle) for handle in _list(worst.get("ticked"))) if x]
        settings["worst_day"] = ids
        if _text(worst.get("note")) is not None:
            settings["worst_day_note"] = worst["note"]
    return {"settings": settings}


SESSIONS = {
    "routine": build_routine,
    "routine-after-a-week": build_routine_after_a_week,
    "quiet-day": build_quiet_day,
}
