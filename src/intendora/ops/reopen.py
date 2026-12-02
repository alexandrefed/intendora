"""`reopen_session`: a kept part of the setup becomes drafts again, and keeping it a second time edits what was kept (architecture 8.3, line 714).

Only the person in the app reopens. The part leaves `Settings.setup_kept`, and each answer Keep consumed comes back as a draft with its
original key, valued from the node or link it was kept on as it is NOW: an edit made in the grid since shows in the draft. One `changed`
event on the Settings records it, with the keys of the drafts it wrote, so `reverse_event` can put the part back as kept and take the drafts
away. Keeping again changes the same nodes: a Keep finds the goals it made by their `setup_handle`, and writes only what differs.
"""

import json
from datetime import date

from intendora import content
from intendora import model as m
from intendora import queries as q
from intendora.ops import Refused, run
from intendora.ops import setup_position as position
from intendora.ops.events import append_event
from intendora.ops.keep import _session_key
from intendora.ops.record import _fields
from intendora.ops.setup_write import _get_draft, _session_of, _settings, _write_draft

OP = "reopen_session"
# the parts whose Keep writes on nodes it can find again (the centre, or the ring's goals by `setup_handle`); the others make nodes a second
# Keep would make again, so they are not reopened until their build edits what it made
CENTRE_LIKE = ("centre", "morning-1", "morning-2", "morning-3", "cost-and-obstacles", "how-possible", "two-weeks-in")
RING_LIKE = (
    "start",
    "next-goals",
    "what-waits",
    "month-choice",
    "quiet-day",
    "after-this-goal",
)  # they only edit what the ring made
MAKERS = (
    "help",
    "routine-after-a-week",
    "ring-check",
    "ongoing-target",
    "routine",
    "next-step-unclear",
    "block",
)  # their builds give what they make a handle, so a second Keep edits it
REOPENABLE = (*CENTRE_LIKE, "ring", *RING_LIKE, *MAKERS)
_AS_TITLE = ("1.1", "1.1b")  # two answers share the centre's title: they come back as they were kept


def _norm(value):
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, list):
        return [_norm(v) for v in value]
    return value


def _unmap(table, value):
    """The answer a stored value came from: the choice its `value_map` entry stands for, or the value itself."""
    reverse = {v: k for k, v in (table or {}).items()}
    if isinstance(value, list):
        return [reverse.get(v, v) if isinstance(v, str) else v for v in value]
    return reverse.get(value, value) if isinstance(value, str) else value


def _map(table, value):
    if not table:
        return value
    if isinstance(value, list):
        return [table.get(v, v) if isinstance(v, str) else v for v in value]
    return table.get(value, value) if isinstance(value, str) else value


def _stored_at(props, path):
    """The value a script path holds on a node, or None."""
    if path.startswith("purposes."):
        return props.get(m.purpose_property(path[len("purposes.") :]))
    if path.startswith("look_back."):
        held = json.loads(props.get("look_back_json") or "{}")
        for part in path[len("look_back.") :].split("."):
            held = held.get(part) if isinstance(held, dict) else None
        return held
    return props.get(path)


# ---------------------------------------------------------------- the answers as they stand now
def _refresh_centre_like(tx, rows, questions):
    centre = tx.query(q.KEEP_CENTRE)
    if not centre:
        return
    props = centre[0]["props"]
    for row in rows:
        question = questions.get(row["question"]) or {}
        stored = (question.get("stores") or "").split(",")[0].strip()
        if (
            row["question"] in _AS_TITLE
            or not stored
            or "[" in stored
            or stored.startswith("settings.")
            or row["item"] != "0"
        ):
            continue
        if row["status"] == "skipped" or row["value"] is None or isinstance(row["value"], dict):
            continue
        current = _norm(_stored_at(props, stored))
        if current is None or current == _norm(_map(question.get("value_map"), row["value"])):
            continue
        row["value"] = _unmap(question.get("value_map"), current)


def _goal(tx, handle, cache):
    if handle not in cache:
        found = tx.query(q.GOAL_BY_SETUP_HANDLE, {"handle": handle})
        node = tx.query(q.NODE_BY_ID, {"id": found[0]["id"]}) if found else None
        cache[handle] = (found[0]["id"], node[0]["props"]) if node else None
    return cache[handle]


def _refresh_ring(tx, rows):
    centre = tx.query(q.KEEP_CENTRE)
    if not centre:
        return
    centre_id, cache = centre[0]["props"]["id"], {}

    def link_of(goal_id):
        found = tx.query(q.KEEP_SUPPORTS_BETWEEN, {"from_id": goal_id, "to_id": centre_id})
        return found[0]["props"] if found else None

    for row in rows:
        qid, value = row["question"], row["value"]
        if row["status"] == "skipped" or value is None:
            continue
        if qid == "4.1" and isinstance(value, str):
            goal = _goal(tx, f"new:4.1.{row['item']}", cache)
            if goal and goal[1].get("title"):
                row["value"] = goal[1]["title"]
        elif qid == "4.2" and isinstance(value, list):
            fresh = []
            for place, entry in enumerate(value, 1):
                goal = _goal(tx, f"new:4.2.{place}", cache) if isinstance(entry, dict) and entry.get("title") else None
                fresh.append({**entry, "title": goal[1]["title"]} if goal and goal[1].get("title") else entry)
            row["value"] = fresh
        elif qid == "4.3" and isinstance(value, str):
            goal = _goal(tx, row["item"], cache)
            link = link_of(goal[0]) if goal else None
            if link and link.get("reason_source") != "not_yet_known" and link.get("reason"):
                row["value"] = link["reason"]
        elif qid == "4.6" and isinstance(value, dict):
            places = {}
            for handle in value:
                goal = _goal(tx, handle, cache)
                link = link_of(goal[0]) if goal else None
                if link and link.get("position") is not None:
                    places[handle] = link["position"]
            if places and places != value:
                row["value"] = {**value, **places}


def kept_record(tx, kept_key):
    """What the latest Keep of this part recorded on its event (`answers`, and `made`: setup handle -> node id), or None when there is none."""
    script = content.load_script()
    for row in tx.query(q.KEEP_EVENTS_REOPEN):
        recorded = json.loads(row["after_json"] or "{}")
        command = recorded.get("command") or {}
        part = position.part_of(script, str(command.get("keep")))
        if part is not None and _session_key(part, command.get("scope") or "centre") == kept_key:
            return recorded
    return None


def was_kept(tx, kept_key):
    """The answers the latest Keep of this part consumed (`[{key, question, item, ...}]`), or None when no Keep recorded any."""
    return (kept_record(tx, kept_key) or {}).get("answers")


def _refresh_help(tx, rows, kept_key):
    """7.2's request is the title of the Step the Keep made for it."""
    made = (kept_record(tx, kept_key) or {}).get("made") or {}
    step = _props_of(tx, made.get("new:7.2.0"))
    for row in rows:
        if row["question"] == "7.2" and step and step.get("title") and isinstance(row["value"], str):
            row["value"] = step["title"]


def _refresh_routine(tx, rows, questions):
    """6.9 is the weekday of the weekly review as that Habit's schedule holds it now."""
    weekly = next((r["props"] for r in tx.query(q.ROLE_HABITS) if r["props"].get("role") == "weekly_review"), None)
    days = (weekly or {}).get("schedule_weekdays") or []
    for row in rows:
        if row["question"] == "6.9" and days and row["status"] != "skipped":
            row["value"] = _unmap((questions.get("6.9") or {}).get("value_map"), days[0])


def _goal_id(tx, item):
    """The goal an item names: a setup handle (`new:4.1.1`) as the ring kept it, or an id."""
    if isinstance(item, str) and item.startswith("new:"):
        found = tx.query(q.GOAL_BY_SETUP_HANDLE, {"handle": item})
        return found[0]["id"] if found else None
    return item


def _props_of(tx, node_id):
    found = tx.query(q.NODE_BY_ID, {"id": node_id}) if node_id else []
    return found[0]["props"] if found else None


# what-waits keeps a line on each waiting goal: 4.8 the reason it waits, 4.8b the least kept up for it (brief 3)
WAITING_LINES = {"4.8": "parked_reason", "4.8b": "parked_floor"}


def _refresh_later(tx, rows, sid):
    """The answers of the parts that only edit what the ring made, as the grid holds them now (an answer nothing holds is left as kept)."""
    centre = tx.query(q.KEEP_CENTRE)
    centre_id = centre[0]["props"]["id"] if centre else None
    settings = _settings(tx) or {}
    for row in rows:
        qid, value = row["question"], row["value"]
        if row["status"] == "skipped" or value is None:
            continue
        if sid == "start" and qid == "4.7" and isinstance(value, dict):
            goal = _goal_id(tx, value.get("item"))
            link = (
                tx.query(q.KEEP_SUPPORTS_BETWEEN, {"from_id": goal, "to_id": centre_id}) if goal and centre_id else []
            )
            leverage = link[0]["props"].get("leverage") if link else None
            if leverage and leverage != m.NOT_YET_KNOWN and leverage != value.get("because"):
                row["value"] = {**value, "because": leverage}
        elif sid == "start" and qid == "4.4" and isinstance(value, str):
            props = _props_of(tx, _goal_id(tx, row["item"]))
            if props:
                current = "ongoing" if props.get("ongoing") else props.get("test_of_done")
                if current and current != value:
                    row["value"] = current
        elif sid == "next-goals" and qid == "4.5" and isinstance(value, list):
            live = [r["id"] for r in tx.query(q.RELATED_GOALS_OF_THE_CENTRE) if r["props"].get("live") is True]
            if set(live) != set(value):
                row["value"] = [x for x in value if x in live] + [x for x in live if x not in value]
        elif sid == "what-waits" and qid in WAITING_LINES and isinstance(value, str):
            held = (_props_of(tx, row["item"]) or {}).get(WAITING_LINES[qid])
            if held and held != value:
                row["value"] = held
        elif sid == "quiet-day" and qid == "6.8" and isinstance(value, dict):
            worst = [str(x) for x in settings.get("worst_day") or []]
            fresh = dict(value)
            if worst:
                fresh["ticked"] = worst
            if settings.get("worst_day_note"):
                fresh["note"] = settings["worst_day_note"]
            row["value"] = fresh


# ---------------------------------------------------------------- the operation
def reopen_session(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Bring a kept part back as drafts. Refused for an agent or an AI, for a part that is not kept, and for one whose Keep cannot yet be repeated."""
    key = _fields(body, ("session", "scope"))
    if actor != "person" or via != "web" or connection is not None:
        raise Refused("reopening_happens_in_the_app", "Reopening a kept part happens in Intendora, by you.", "session")
    sid = str(body.get("session")).strip()
    script = content.load_script()
    part = _session_of(script, sid)
    scope = body.get("scope") or "centre"
    if part.get("repeat") == "per_moment" and not body.get("scope"):
        scope = "1"
    kept_key = _session_key(part, scope)
    command = {"session": sid, "scope": scope}
    questions = {qn["id"]: qn for qn in content.questions(script, sid)}

    def work(tx, ctx, _before):
        stored = _settings(tx) or {}
        kept = [str(k) for k in stored.get("setup_kept") or []]
        if kept_key not in kept:
            raise Refused(
                "this_part_is_not_kept", f"The part '{sid}' is not kept, so there is nothing to reopen.", "session"
            )
        if sid not in REOPENABLE:
            raise Refused("this_part_cannot_be_reopened_yet", f"The part '{sid}' is kept for good for now.", "session")
        snapshot = was_kept(tx, kept_key)
        if snapshot is None:
            raise Refused(
                "this_part_was_kept_before_it_could_be_reopened",
                f"The part '{sid}' was kept before its answers were recorded for reopening.",
                "session",
            )
        rows = [dict(r) for r in snapshot]
        if sid == "ring":
            _refresh_ring(tx, rows)
        elif sid in CENTRE_LIKE or sid == "help":
            _refresh_centre_like(tx, rows, questions)
            if sid == "help":
                _refresh_help(tx, rows, kept_key)
        elif sid in RING_LIKE:
            _refresh_later(tx, rows, sid)
        elif sid == "routine":
            _refresh_routine(tx, rows, questions)
        written = []
        for row in rows:
            if _get_draft(tx, row["key"]) is not None:
                continue  # a draft already there is the person's own, newer than what was kept
            question = questions.get(row["question"]) or {"id": row["question"]}
            kind = "skip" if row["status"] == "skipped" else "value"
            _write_draft(
                tx,
                ctx,
                part,
                question,
                row["key"],
                (row["scope"], row["item"]),
                kind,
                row["value"],
                0,
                "person",
                ctx_via(ctx),
            )
            written.append(row["key"])
        index = kept.index(kept_key)
        left = [k for k in kept if k != kept_key]
        tx.query(q.UPDATE_SETTINGS, {"props": {**stored, "setup_kept": left}})
        event = append_event(
            tx, ctx, OP, on_settings=True, kind="changed", idempotency_key=key,
            before={"setup_kept": kept},
            after={"command": command, "setup_kept": left, "kept_key": kept_key, "kept_index": index, "drafts": written},
        )  # fmt: skip
        return {"replayed": False, "session": sid, "scope": scope, "drafts": len(written)}, [event]

    out = run.write(
        store, actor=actor, via=via, op=OP, idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
    if out.get("ok") and out["events"] and not (out.get("result") or {}).get("replayed"):
        out["undo"] = {"operation": "reverse_event", "event_id": out["events"][0]["id"]}
    return out


def ctx_via(ctx):
    return ctx.via


# ---------------------------------------------------------------- undoing it
def check_reverse(tx, event_id):
    """Refuse (raise) what undoing this reopening would refuse: the part was kept again since. Reads only; returns
    `(what the reopening recorded, the settings, the parts kept now)`. `tx` may be the store."""
    rows = tx.query(q.EVENT_OP_REOPEN, {"id": event_id})
    recorded = json.loads(rows[0]["after_json"] or "{}")
    stored = _settings(tx) or {}
    kept = [str(k) for k in stored.get("setup_kept") or []]
    if recorded["kept_key"] in kept:
        raise Refused(
            "the_part_was_kept_again",
            "This part was kept again after it was reopened, so the reopening stays.",
            "event_id",
        )
    return recorded, stored, kept


def reverse(tx, ctx, event_id, key):
    """Undo a reopen: the part is kept again and the drafts it wrote are removed."""
    recorded, stored, kept = check_reverse(tx, event_id)
    kept.insert(min(recorded.get("kept_index", len(kept)), len(kept)), recorded["kept_key"])
    tx.query(q.UPDATE_SETTINGS, {"props": {**stored, "setup_kept": kept}})
    if recorded.get("drafts"):
        tx.query(q.DELETE_DRAFTS, {"keys": recorded["drafts"]})
    event = append_event(
        tx, ctx, "reverse_event", kind="undone", reverses=event_id, idempotency_key=key, on_settings=True,
        after={"command": {"event_id": event_id}, "setup_kept": kept},
    )  # fmt: skip
    return [event]
