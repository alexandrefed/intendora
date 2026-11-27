"""The day roll (architecture AD-17): at each new day a finished Step leaves its square and keeps its link.

For each Step whose effective `done` or `skipped` is from an earlier day and whose SUPPORTS link still holds a position,
the position is removed (`position_was` and `left_grid_on` say where it was and when it left) and the link stays live, so
the Step still counts for its parent. The freed position goes to the Step's successor, else the waiting node of lowest
rank (`placement.fill`). A pending day start that is due moves into force. Every event is the system's, via `day_start`.
It is the only write a read may trigger, it never ends a link (A-26), and it runs in one transaction.
"""

from dataclasses import replace
from datetime import date

from intendora import queries as q
from intendora.ops import placement
from intendora.ops.context import context_for
from intendora.ops.events import append_event


def _as_date(value):
    return date.fromisoformat(str(value)[:10])


def roll_in_tx(tx, ctx):
    """Roll inside the caller's transaction. Returns the events written ([] when the day was already rolled)."""
    from intendora.ops import day as day_mod  # not at import: the day read itself runs through run
    from intendora.ops import settings as settings_mod

    today = ctx.today()
    rows = tx.query(q.ROLL_GET)
    if not rows:
        return []  # no Meta record: nothing to roll on
    if rows[0]["rolled"] is not None and _as_date(rows[0]["rolled"]) >= today:
        return []  # the day was rolled; a clock that goes back changes nothing
    system = replace(ctx, actor="system", via="day_start", now=ctx.clock(), connection=None)
    leavers = tx.query(q.ROLL_POSITIONED_STEPS)
    step_ids = [r["id"] for r in leavers]
    done = day_mod._resolved_before(tx.query(q.RESOLVED_BEFORE, {"ids": step_ids, "day": today})) if step_ids else set()
    written = []
    for row in leavers:
        if row["id"] not in done:
            continue
        old = row["link"]
        position = old["position"]
        link = {k: v for k, v in old.items() if k != "position"}
        link["position_was"], link["left_grid_on"] = position, today
        if tx.query(q.UPDATE_SUPPORTS_BY_ID, {"id": old["id"], "props": link})[0]["n"] != 1:
            raise RuntimeError(f"the link {old['id']} was not found")
        written.append(
            append_event(
                tx,
                system,
                "roll_day",
                node_id=row["id"],
                link_id=old["id"],
                kind="changed",
                before={"id": old["id"], "position": position},
                after={"id": old["id"], "position_was": position, "left_grid_on": today},
            )  # fmt: skip
        )
        written += placement.fill(tx, system, row["id"], row["parent"], position, old)
    promoted = settings_mod.promote_pending(tx, system)
    if promoted is not None:
        written.append(promoted)
    if tx.query(q.ROLL_SET, {"day": today})[0]["n"] != 1:
        raise RuntimeError("the Meta record was not found")
    return written


def roll_day(store, now=None):
    """Roll the store to today, idempotently, in one transaction. Returns the events written (none on a repeat)."""

    def job(tx):
        return roll_in_tx(tx, context_for(tx.query, "system", "day_start", now=now))

    return store.transaction(job)
