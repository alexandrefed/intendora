"""Running an operation: the one place a door gets its context and its single job on the store.

A read is one job on the store's own thread, so its statements see one state, and it writes nothing but the day roll
, which runs first in every read and every write. A write is one
transaction: the key is looked up, the day is projected, the operation runs, the day is projected again, and the
difference is the patch. If anything raises, nothing is kept and `Meta.seq` is where it was.
"""

import copy
import json

from intendora import queries as q
from intendora.ops import Refused
from intendora.ops.context import context_for


def read(store, *, actor, via, work, now=None, connection=None):
    """Run `work(query, ctx)` as one job: `query` runs Cypher, `ctx` carries the stored settings and the clock."""

    from intendora.ops import roll  # not at import: roll uses the settings, which use this module

    def job(tx):
        ctx = context_for(tx.query, actor, via, now=now, connection=connection)
        if roll.roll_in_tx(
            tx, ctx
        ):  # the roll is the one write a read may trigger; a promoted setting changes the context
            ctx = context_for(tx.query, actor, via, now=ctx.clock(), connection=connection)
        return work(tx.query, ctx)

    return store.transaction(job)


UNDOABLE = ("done", "skipped", "planned_today", "extra", "not_today", "delivered", "acknowledged", "low_capacity")


def date_cleared(event):
    """True for the event of an edit that took a Step's date away ("Another day"): the day read holds the Step off Today for that day."""
    if event.get("op") != "edit_node" or not event.get("after_json"):
        return False
    try:
        after = json.loads(event["after_json"])
    except ValueError:
        return False
    return isinstance(after, dict) and "due_date" in after and after["due_date"] is None


def _handle(event):
    """The undo handle of a write: only what `reverse_event` can undo (not an undo, not the morning lines)."""
    from intendora.ops import swap

    undoable = (
        event["kind"] in UNDOABLE
        or event.get("op") in ("answer_date_question", "let_it_go")
        or date_cleared(event)
        or swap.recorded(event.get("after_json")) is not None
    )  # its `changed` event restores `before_json`; a swap's event puts the swap back
    return {"operation": "reverse_event", "event_id": event["id"]} if undoable else None


def _meta_seq(tx):
    rows = tx.query(q.GET_SEQ)
    return rows[0]["seq"] if rows else 0


def _replay(tx, key, op, command, matches=None, actor=None, day=None):
    """The body of a retry (the first events, an empty patch), None when the key is new, or a refusal for another command."""
    rows = tx.query(q.EVENT_BY_KEY, {"key": key})
    if not rows:
        return None
    first = rows[0]
    if actor is not None and first["actor"] != actor:  # a key replays only for the one who made it
        raise Refused(
            "this_key_was_used_by_someone_else",
            "This key was already used by someone else. Use a new key.",
            "idempotency_key",
        )
    if matches is not None:  # a command whose event holds nothing but its own data says what "the same" means
        same = first["op"] == op and matches(first)
    else:
        stored = None
        if first["after_json"]:
            try:
                stored = json.loads(first["after_json"]).get("command")
            except (ValueError, AttributeError):
                stored = None
        same = first["op"] == op and stored == command
    if not same:
        raise Refused(
            "this_key_was_used_for_another_command",
            "This key was already used for a different command. Use a new key for a new command.",
            "idempotency_key",
        )
    seq = _meta_seq(tx)
    event = {"id": first["id"], "seq": first["seq"], "kind": first["kind"]}
    return {
        "ok": True,
        "result": {"replayed": True},
        "events": [event],
        "undo": _handle({**event, "op": first["op"]}),
        "patch": {"base_seq": seq, "nodes": [], "cells": [], "header": {}},
        "seq": seq,
        "day": (first["day"] or day).isoformat(),  # the day of the first answer, not the clock's
    }


def _patch(base_seq, before, after, header_before, header_after):
    nodes_before = {n["node_id"]: n for n in before["nodes"]}
    cells_before = {c["cell"]: c["node_id"] for c in before["cells"]}
    return {
        "base_seq": base_seq,
        "nodes": [n for n in after["nodes"] if nodes_before.get(n["node_id"]) != n],
        "cells": [c for c in after["cells"] if cells_before.get(c["cell"]) != c["node_id"]],
        "header": {k: v for k, v in header_after.items() if header_before.get(k) != v},
    }


def _same_other_days(written, before_day, day):
    """True when the writes cannot have changed the person's dones of the two previous days: the day did not roll, and
    every event is one of today (a Done yesterday carries yesterday's day, an undo may reverse an earlier day's event)."""
    return day == before_day and all(e["kind"] != "undone" and e.get("day") == day for e in written)


def _no_empty_reason(tx, written):
    """A write that touches a node holding a link with an empty reason is refused, naming the link."""
    for node_id in sorted({e["node_id"] for e in written if e.get("node_id")}):
        rows = tx.query(q.EMPTY_REASON_LINKS_OF_ASKED, {"id": node_id})
        if rows:
            raise Refused(
                "a_reason_cannot_be_empty",
                f"The link '{rows[0]['id']}' has an empty reason. Give it a reason first.",
                rows[0]["id"],
            )


def _cache_key(day, seq, settings, ctx, centre_id=None):
    """What a cached projection is valid for: the day, the `seq` it was taken at, the settings it was taken with, the reader it was
    taken for (the header's obstacle plans are shown only to the person in the app, so a projection taken for another door is not
    reused) and the grid it was taken around (a projection kept for another grid is never the start of a nested write)."""
    return (day, seq, repr(sorted(settings.items())), ctx.via, ctx.actor, centre_id)


def _cached_before(store, key):
    """The last projection the store saw, copies of it as `(main, around)`, when it was taken at exactly this key."""
    held = store._last_projection
    return copy.deepcopy(held[1:]) if held is not None and held[0] == key else None


def _view(query, ctx, day, centre_id, main):
    """What the patch is taken from: the main projection, or the 9x9 around `centre_id` (None, or an empty store, is the main one)."""
    if centre_id is None or main["empty"]:
        return main
    from intendora.ops import day as day_mod

    return day_mod.project_around(query, ctx, day, centre_id, main)


def write(
    store, *, actor, via, op, idempotency_key, work, now=None, connection=None, command=None, matches=None, centre=None
):
    """Run `work(tx, ctx, before)` as one write and return the write result.

    `work` writes state and events and returns `(result, [event properties])`; `before` is the day as it stood before.
    `command` says what this command is (stored on its event), so a retry with the same key replays and the same key on
    another command is refused. `matches(first_event_row)` replaces the comparison of `command` for a command whose
    event cannot carry it (the morning lines). The patch is the difference between the day projected before and after.
    `centre` (a Goal or Milestone id) names the grid the caller shows: the patch's nodes and cells are that grid's, the header the day's.
    """
    from intendora.ops import connections, roll
    from intendora.ops import day as day_mod  # not at import: the day read itself runs through this module
    from intendora.ops import header as header_mod

    def job(tx):
        ctx = context_for(tx.query, actor, via, now=now, connection=connection)
        if connection is not None:  # before the replay: a disconnected AI is refused even for a key it used before
            connections.writer_check(tx.query, connection)
        centre_id = day_mod.check_centre(tx.query, centre)  # a bad centre writes nothing, and burns no key
        replay = _replay(tx, idempotency_key, op, command, matches, ctx.actor, ctx.today())
        if replay is not None:
            return replay
        day = ctx.today()
        base_seq = _meta_seq(tx)
        # as the page last saw it: the patch starts here. The last projection, kept by `(day, seq)`, is the
        # one this write starts from when nothing has moved `seq` since it was taken (any write, of any kind, moves it)
        kept = _cached_before(store, _cache_key(day, base_seq, ctx.settings, ctx, centre_id))
        if kept is not None:
            before, before_view = kept
        else:
            before = day_mod.project(tx.query, ctx, day)
            before_view = _view(tx.query, ctx, day, centre_id, before)
        header_before = header_mod.header(tx.query, ctx, day, before)
        before_day, seen = day, before
        if roll.roll_in_tx(tx, ctx):  # the first operation of a new day: the roll's changes ride in this patch
            ctx = context_for(tx.query, actor, via, now=ctx.clock(), connection=connection)
            day = ctx.today()
            seen = day_mod.project(tx.query, ctx, day)  # the rules judge the rolled grid, not the old one
        result, written = work(tx, ctx, seen)
        if connection is not None:
            connections.mark_write(tx, connection, ctx.clock().isoformat())
        _no_empty_reason(tx, written)
        ctx = context_for(
            tx.query, actor, via, now=ctx.clock(), connection=connection
        )  # the settings as the write left them
        same_dones = (
            before["inputs"]["dones"] if before["inputs"] and _same_other_days(written, before_day, day) else None
        )
        after = day_mod.project(
            tx.query, ctx, day, dones=same_dones
        )  # the two previous days are read once, unless they moved
        after_view = _view(tx.query, ctx, day, centre_id, after)
        header_after = header_mod.header(tx.query, ctx, day, after)
        events = [{"id": e["id"], "seq": e["seq"], "kind": e["kind"]} for e in written]
        final_seq = _meta_seq(tx)
        kept_for_next.append((_cache_key(day, final_seq, ctx.settings, ctx, centre_id), after, after_view))
        return {
            "ok": True,
            "result": result,
            "events": events,
            "undo": _handle(written[0]) if len(events) == 1 else None,
            "patch": _patch(base_seq, before_view, after_view, header_before, header_after),
            "seq": final_seq,
            "day": day.isoformat(),  # the day the write ended on: a page on another day re-reads instead of patching
        }

    kept_for_next = []  # filled by the job; used only once the transaction has committed, never when it rolled back
    result = store.transaction(job)
    if (
        kept_for_next
    ):  # a replay writes nothing and a refusal rolled back: `seq` is where it was, so the old entry still holds
        key, projection, view = kept_for_next[-1]
        store._last_projection = (
            key,
            *copy.deepcopy((projection, view)),
        )  # a copy: nobody holding the patch can change what is kept
    if actor.startswith("agent:") and result.get("ok") and not (result.get("result") or {}).get("replayed"):
        from intendora.ops import (
            audits,
        )  # after the commit: the audits only report, and nothing here can undo the write

        audits.after_agent_write(store, result["seq"])
    return result


def service_write(store, *, actor, via, connection=None, work, now=None):
    """Run `work(tx, ctx)` as one transaction and return what it returns (a write that is not a grid event: a session).

    A write by a connection passes the writer check first and marks the connection's `last_write_at` after the work; a refusal
    or a failure keeps nothing.
    """
    from intendora.ops import connections

    def job(tx):
        ctx = context_for(tx.query, actor, via, now=now, connection=connection)
        if connection is not None:
            connections.writer_check(tx.query, connection)
        result = work(tx, ctx)
        if connection is not None:
            connections.mark_write(tx, connection, ctx.clock().isoformat())
        return result

    return store.transaction(job)
