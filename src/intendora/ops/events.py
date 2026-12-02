"""Append one event to the log (AD-5). Always inside the caller's transaction; never edits, never deletes."""

import json
from datetime import date, datetime

from intendora import model as m
from intendora import queries as q
from intendora.ops import ids


class NothingMatched(Exception):  # noqa: N818
    """A statement that had to find a record found none (architecture AD-3 step 4)."""


def to_json(value):
    """JSON text of stored properties: dates as ISO text, keys sorted, the person's own characters kept."""

    def default(v):
        if isinstance(v, (date, datetime)):
            return v.isoformat()
        raise TypeError(f"not JSON: {type(v).__name__}")

    return json.dumps(value, default=default, sort_keys=True, ensure_ascii=False)


def append_event(
    tx,
    ctx,
    op,
    *,
    node_id=None,
    link_id=None,
    before=None,
    after=None,
    on_settings=False,
    kind="changed",
    at=None,
    idempotency_key=None,
    time_slot=None,
    note=None,
    evidence=None,
    day=None,
    recorded_late=None,
    about_day=None,
    outcome=None,
    reverses=None,
    acknowledges=None,
):
    """Write one event with the next `seq`, an idempotency key, the service clock and the person's day.

    The key is the caller's when given (a second use is refused by the database) and made here otherwise. `day` is the
    service's own calculation unless the caller states one (Done yesterday). `reverses` and `acknowledges` are the ids of
    the events this one reverses or acknowledges; each makes one link. Returns the stored properties (`id`, `seq`, `kind`...).
    """
    if kind not in m.EVENT_KINDS:
        raise ValueError(f"unknown event kind: {kind}")
    seq = tx.query(q.NEXT_SEQ)[0]["seq"]
    at = at or ctx.clock()
    props = {
        "id": ids.event_id(),
        "seq": seq,
        "kind": kind,
        "op": op,
        "at": at,
        "day": day if day is not None else ctx.day(at),
        "actor": ctx.actor,
        "via": ctx.via,
        "idempotency_key": idempotency_key or ids.idempotency_key("ev"),
    }
    optional = {
        "node_id": node_id, "link_id": link_id, "time_slot": time_slot, "note": note, "evidence": evidence,
        "recorded_late": recorded_late, "about_day": about_day, "outcome": outcome,
    }  # fmt: skip
    props.update({k: v for k, v in optional.items() if v is not None})
    if before:
        props["before_json"] = to_json(before)
    if after is not None:
        props["after_json"] = to_json(after)
    if on_settings:
        rows = tx.query(q.CREATE_EVENT_ON_SETTINGS, {"props": props})
    else:
        rows = tx.query(q.CREATE_EVENT_ON_NODE, {"target": node_id, "props": props})
    if not rows:
        raise NothingMatched(f"event {props['id']} found nothing to attach to")
    for link_type, target in (("REVERSES", reverses), ("ACKNOWLEDGES", acknowledges)):
        if target is not None:
            linked = tx.query(q.LINK_EVENT_TO_EVENT[link_type], {"from_id": props["id"], "to_id": target})
            if linked[0]["n"] != 1:
                raise NothingMatched(f"the event {target} was not found")
    return props
