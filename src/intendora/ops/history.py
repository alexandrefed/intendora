"""The history of a node, of a day, or of everything: events newest first, each with a plain sentence.

A read only. The events that only record what the page showed are left out unless asked for. The stored
`before_json` and `after_json` are never returned: a sentence says what happened.
"""

import json
from dataclasses import replace
from datetime import date, datetime, timedelta

from intendora import model as m
from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, obstacles
from intendora.ops.day import parse_date
from intendora.ops.events import NothingMatched, to_json
from intendora.ops.links import taken_position_message

PAGE_SIZE = 20
VERBS = {
    "done": "marked done",
    "skipped": "skipped",
    "undone": "undid an entry on",
    "planned_today": "planned for today",
    "not_today": "put off for today",
    "extra": "did extra on",
    "acknowledged": "harvested the work on",
    "achieved": "confirmed",
    "reopened": "reopened",
    "replaced": "placed a successor at",
    "delivered": "delivered",
    "proposed": "proposed",
    "proposal_confirmed": "confirmed a proposal for",
    "proposal_rejected": "turned down a proposal for",
    "changed": "changed",
}


# What an event with no square says, in a person's words (a `kind` is the program's word, never shown).
NO_SQUARE = {
    "low_capacity": "turned on a low-capacity day",
    "undone": "undid an earlier entry",
    "guide_edited": "edited the guide",
    "changed": "changed the settings",
}


def _who(actor):
    if actor == "person":
        return "You"
    if actor == "system":
        return "Intendora"
    return str(actor).removeprefix("agent:") or "Someone"


def _wording(row):
    kind = row["kind"]
    if kind == "reflection" and row.get("op") == "save_pause":
        return f"{_who(row['actor'])} wrote a pause after reaching {str(row['title'] or row['node_id']).rstrip('.')}."
    if kind == "reflection":
        return f"{_who(row['actor'])} wrote the morning lines."
    if row["node_id"] is None:
        return f"{_who(row['actor'])} {NO_SQUARE.get(kind, kind.replace('_', ' '))}."
    name = str(row["title"] or row["node_id"]).rstrip(".")  # the sentence ends once, whatever the title ends with
    if row.get("op") == "roll_day":  # the day turned: a finished Step leaves its square and keeps its link
        return f"Intendora moved {name} off today's grid: it was finished on an earlier day."
    if (
        row.get("op") == "apply_with_yes"
    ):  # the AI asked, the person said yes in the chat: the page adds `through [AI], yes in the chat`
        return f"{_who(row['actor'])} added {name}."
    verb = VERBS.get(kind, kind.replace("_", " "))
    return f"{_who(row['actor'])} {verb} {name}."


def _plain(value):
    return value.isoformat() if isinstance(value, (date, datetime)) else value


def _reversal(store, event_id):
    """`(reversed_by, cannot_reverse)` of an event: the id of the event that reversed it, and the sentence `reverse_event` would refuse it with
    (None when it can be reversed). The sentence comes from `record.check_reversible`, the one place those refusals live."""
    from intendora.ops import OpError, record

    by = store.query(q.EVENT_FOR_REVERSAL, {"id": event_id})
    try:
        record.check_reversible(store, event_id)
    except OpError as refusal:
        return (by[0]["reversed_by"] if by else None), refusal.message
    return None, None


def read_history(store, node_id=None, day=None, page=1, include_note_shown=False):
    """`{events, page, page_size, total}`, newest first; `events` hold id, seq, kind, op, actor, via, day, at, node_id, a `wording`, `reversed_by` and `cannot_reverse`."""
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise Invalid("a_page_is_a_whole_number_from_1", "A page is a whole number from 1.", "page")
    if not isinstance(include_note_shown, bool):
        raise Invalid(
            "include_note_shown_is_true_or_false", "include_note_shown is true or false.", "include_note_shown"
        )
    the_day = parse_date(day) if day is not None else None
    if node_id is not None and not store.query(q.NODE_BY_ID, {"id": node_id}):
        raise NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id")
    key = ("node_day" if the_day else "node") if node_id is not None else ("day" if the_day else "all")
    params = {k: v for k, v in (("node", node_id), ("day", the_day)) if v is not None}
    rows = [r for r in store.query(q.HISTORY[key], params) if include_note_shown or r["op"] != "note_shown"]
    chosen = rows[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
    events = []
    for r in chosen:
        event = {k: _plain(r[k]) for k in ("id", "seq", "kind", "op", "actor", "via", "day", "at", "node_id") if k in r}
        for extra in ("time_slot", "note", "evidence"):
            if r.get(extra) is not None:
                event[extra] = r[extra]
        event["why"] = r.get("why")  # the one line of why the writer gave, or null
        event["wording"] = _wording(r)
        event["reversed_by"], event["cannot_reverse"] = _reversal(store, r["id"])
        events.append(event)
    return {"events": events, "page": page, "page_size": PAGE_SIZE, "total": len(rows)}


# ---------------------------------------------------------------- reversing a change, and rebuilding a day
AGAIN = "This was changed again since. Reverse the later change first."
CREATED = "This change created something, so there is nothing to restore. Archive it instead."
# The operations whose `changed` events hold the state they replaced (`before_json`) and the state they set (`after_json`).
RESTORABLE_OPS = frozenset(
    {
        "edit_node", "edit_link", "retire_link", "move_position", "place_waiting", "set_live", "set_settings",
        "mark_ai_list_seen", "roll_day", "reverse_event", "archive_node",
    }
)  # fmt: skip
_META = frozenset({"id", "type", "from", "to", "command", "settings", "links_ended"})
_DATE_KEYS = frozenset(m.DATE_KEYS) | {"pending_from_day"}
_TIME_KEYS = frozenset({"archived_at", "ended_at", "created_at", "achieved_at", "delivered_at"})
_LINK_KINDS = ("SUPPORTS", "REQUIRES", "BLOCKS")


def _stored(key, value):
    if isinstance(value, str):
        if key in _DATE_KEYS:
            return date.fromisoformat(value[:10])
        if key in _TIME_KEYS:
            return datetime.fromisoformat(value)
    return value


def _plain_value(value):
    return None if value is None else json.loads(to_json({"v": value}))["v"]


def _same(current, expected):
    a, b = _plain_value(current), expected
    if a == b:
        return True
    try:
        return datetime.fromisoformat(str(a)) == datetime.fromisoformat(str(b))
    except ValueError:
        return False


def _load(raw):
    return json.loads(raw) if raw else None


def _state_of(after):
    """What an event set: the `settings` of a settings event, else its own fields."""
    if isinstance(after.get("settings"), dict):
        return after["settings"]
    return {k: v for k, v in after.items() if k not in _META}


def _target(tx, found):
    """`(kind, current props, id, from node id)` of what the event changed: a link, a node or the settings."""
    if found["link_id"]:
        for typ in _LINK_KINDS:
            rows = tx.query(q.LINK_BY_ID[typ], {"id": found["link_id"]})
            if rows:
                return "link", dict(rows[0]["props"]), (typ, found["link_id"], rows[0]["from_id"], rows[0]["to_id"])
        raise NotFound("no_such_link", f"There is no link '{found['link_id']}'.", "event_id")
    if found["node_id"]:
        rows = tx.query(q.NODE_BY_ID, {"id": found["node_id"]})
        if not rows:
            raise NotFound("no_such_node", f"There is no node '{found['node_id']}'.", "event_id")
        return "node", dict(rows[0]["props"]), found["node_id"]
    rows = tx.query(q.GET_SETTINGS)
    if not rows:
        raise NotFound("no_settings", "There are no settings.", "event_id")
    return "settings", dict(rows[0]["props"]), None


def _write(tx, kind, ident, props):
    if kind == "link":
        updated = tx.query(q.UPDATE_LINK_BY_ID[ident[0]], {"id": ident[1], "props": props})
        ok = updated and updated[0]["n"] == 1
    elif kind == "node":
        ok = tx.query(q.UPDATE_NODE, {"id": ident, "props": props})
    else:
        ok = tx.query(q.UPDATE_SETTINGS, {"props": props})
    if not ok:
        raise NothingMatched("what this changed was not found")


def _link_position_free(tx, ident, props, wanted):
    position = wanted.get("position")
    if position is None:
        return
    parent = props.get("parent_id") or ident[3]
    if tx.query(q.POSITION_TAKEN, {"parent": parent, "position": position, "child": ident[2]})[0]["n"]:
        raise Refused(
            "one_node_per_position_under_a_parent",
            taken_position_message(tx.query, parent, ident[2]),
            "event_id",
        )


def end_links(tx, link_ids, at):
    """End each link by its id the way `archive_node` does: `ended_at` set, the position kept as `position_was`."""
    for link_id in link_ids:
        for typ in _LINK_KINDS:
            rows = tx.query(q.LINK_BY_ID[typ], {"id": link_id})
            if rows:
                stored = rows[0]["props"]
                props = {k: v for k, v in stored.items() if k != "position"}
                props["ended_at"] = at
                if "position" in stored:
                    props["position_was"] = stored["position"]
                tx.query(q.UPDATE_LINK_BY_ID[typ], {"id": link_id, "props": props})
                break


_end_links = end_links  # the name the rest of this module uses


def reopen_links(tx, link_ids):
    for link_id in link_ids:
        for typ in _LINK_KINDS:
            rows = tx.query(q.LINK_BY_ID[typ], {"id": link_id})
            if rows:
                stored = rows[0]["props"]
                props = {k: v for k, v in stored.items() if k not in ("ended_at", "position_was")}
                was = stored.get("position_was")
                if was is not None:
                    taken = tx.query(
                        q.POSITION_TAKEN,
                        {
                            "parent": stored.get("parent_id") or rows[0]["to_id"],
                            "position": was,
                            "child": rows[0]["from_id"],
                        },
                    )[0]["n"]
                    if taken:
                        props["waiting"] = True
                    else:
                        props["position"] = was
                tx.query(q.UPDATE_LINK_BY_ID[typ], {"id": link_id, "props": props})
                break


_reopen_links = reopen_links  # the name the rest of this module uses


def _plans_split(snapshot):
    """`(snapshot without the plan keys, plans or None)`: an event's obstacle plans, as the list `obstacles` or as the older text `obstacles_json`.

    An event recorded before schema 4 holds the plans as text; it is read here as the same list, so undoing it puts back Obstacle nodes, never the old
    property. A text that does not parse is logged and read as no plans.
    """
    rest = {k: v for k, v in snapshot.items() if k not in ("obstacles", "obstacles_json")}
    if "obstacles" in snapshot:
        listed = snapshot["obstacles"]
    elif isinstance(snapshot.get("obstacles_json"), str):
        try:
            listed = json.loads(snapshot["obstacles_json"])
        except ValueError:
            obstacles.LOG.error("damaged saved JSON in an event, plans not restored: field obstacles_json")
            return rest, None
    else:
        return rest, None
    if not isinstance(listed, list):
        return rest, None
    return rest, [{"when": p.get("when"), "i_will": p.get("i_will")} for p in listed if isinstance(p, dict)]


def check_restore(tx, found):
    """Refuse (raise) what `restore_change` would refuse for a reversal by the person; reads, never writes. `tx` may be the store."""
    before, after = _load(found["before_json"]), _load(found["after_json"]) or {}
    if before is None:
        raise Refused("a_change_that_created_something_is_archived", CREATED, "event_id")
    kind, props, ident = _target(tx, found)[0:3]
    before, _ = _plans_split(before)
    after, after_plans = _plans_split(after)
    if kind == "node" and after_plans is not None and obstacles.plans_of(tx.query, ident) != after_plans:
        raise Refused("this_was_changed_again_since", AGAIN, "event_id")
    if "links_ended" in after or "links_ended" in before:  # an archiving, or the reversal of one
        if "links_ended" in after and props.get("archived_at") is None:
            raise Refused("this_was_changed_again_since", AGAIN, "event_id")
        return
    set_by_event = _state_of(after)
    for k in set_by_event:
        if k not in _META and not _same(props.get(k), set_by_event[k]):
            raise Refused("this_was_changed_again_since", AGAIN, "event_id")
    if kind == "link":
        keys = (set(before) | set(set_by_event)) - _META
        _link_position_free(tx, ident, props, {k: before.get(k) for k in keys})


def restore_change(tx, found, check=True):
    """Put back what a `changed` event replaced. Returns `(node_id, link_id, before, after)`, the new event's own record: `before` is
    what stood there now, `after` what stands there once restored (so the new event can itself be put back the same way).

    With `check` (a reversal by the person) a thing that changed again since is refused; a rebuild goes newest first and needs no check.
    """
    before, after = _load(found["before_json"]), _load(found["after_json"]) or {}
    if before is None:
        raise Refused("a_change_that_created_something_is_archived", CREATED, "event_id")
    if check:
        check_restore(tx, found)
    kind, props, ident = _target(tx, found)[0:3]
    before, before_plans = _plans_split(before)
    after, after_plans = _plans_split(after)
    if "links_ended" in after or "links_ended" in before:  # an archiving, or the reversal of one
        return _restore_archive(tx, found, before, after, check)
    set_by_event = _state_of(after)
    keys = (set(before) | set(set_by_event)) - _META
    wanted = {k: before.get(k) for k in keys}
    if kind == "link":
        _link_position_free(tx, ident, props, wanted)
    now_state = {k: _plain_value(props.get(k)) for k in keys}
    plans_back = None
    if kind == "node" and (
        before_plans is not None or after_plans is not None
    ):  # the plans are Obstacle nodes (ADR 0008)
        plans_back = before_plans if before_plans is not None else []
        now_state["obstacles"] = obstacles.plans_of(tx.query, ident)
        obstacles.put_plans(tx, ident, plans_back)
    for k, v in wanted.items():
        if v is None:
            props.pop(k, None)
        else:
            props[k] = _stored(k, v)
    _write(tx, kind, ident, props)
    named = {"id": ident[1]} if kind == "link" else {"id": ident} if kind == "node" else {}
    node_id = ident[2] if kind == "link" else ident if kind == "node" else None
    link_id = ident[1] if kind == "link" else None
    shaped = {"settings": wanted} if kind == "settings" else wanted
    if plans_back is not None:
        shaped = {**shaped, "obstacles": plans_back}
    return node_id, link_id, {**named, **now_state}, {**named, **shaped}


def _restore_archive(tx, found, before, after, _check):
    """An archiving is put back (the node unarchived, its ended links reopened); the reversal of one is put back by archiving again."""
    kind, props, node_id = _target(tx, found)[0:3]
    if "links_ended" in after:  # the archiving itself
        at, links = props.get("archived_at"), list(after["links_ended"])
        props.pop("archived_at", None)
        _write(tx, kind, node_id, props)
        _reopen_links(tx, links)
        stamp = _plain_value(at)
        return (
            node_id,
            None,
            {"id": node_id, "archived_at": stamp, "links_ended": links},
            {"id": node_id, "type": before.get("type")},
        )
    links = list(before["links_ended"])  # the reversal of an archiving: archive again as it was
    at = _stored("archived_at", before["archived_at"])
    props["archived_at"] = at
    _write(tx, kind, node_id, props)
    _end_links(tx, links, at)
    return (
        node_id,
        None,
        {"id": node_id, "type": after.get("type")},
        {"id": node_id, "archived_at": before["archived_at"], "links_ended": links},
    )


class _Rebuilt(Exception):
    def __init__(self, body):
        super().__init__("rebuilt")
        self.body = body


def rebuild_day(store, day, *, now=None):
    """The body of `ops.day.read_day` for `day`, as the event log says it stood at the end of that day.

    Every change of a later day is put back, newest first, and the events of the later days are taken out, all inside one transaction
    that is rolled back: nothing is written.
    """
    from intendora.ops import dates
    from intendora.ops import day as day_ops
    from intendora.ops.context import context_for

    the_day = parse_date(day) if isinstance(day, str) else day

    def job(tx):
        for found in tx.query(q.EVENTS_AFTER_DAY, {"day": the_day}):
            if found["kind"] != "changed" or found["before_json"] is None:
                continue
            if found["op"] == "answer_date_question":
                dates.restore_answer(tx, found)
            elif found["op"] in RESTORABLE_OPS:
                restore_change(tx, found, check=False)
        tx.query(q.DELETE_EVENTS_AFTER_DAY, {"day": the_day})
        ctx = context_for(tx.query, "person", "web", now=now)
        # "As it stood at the end of that day": the person's today is that day, so what is said about today (the header) is that day's
        end = day_ops.day_start_at(the_day + timedelta(days=1), ctx.settings) - timedelta(seconds=1)
        raise _Rebuilt(day_ops._body(tx.query, replace(ctx, now=end), the_day, None))

    try:
        store.transaction(job)
    except _Rebuilt as done:
        return done.body
    raise RuntimeError("the rebuild did not finish")
