"""`reverse_last`: an AI undoes the latest change it recorded itself, and nothing else.

The latest is the connection's own `record_event` with the greatest `seq`; it is never an older one, another connection's, or
the person's own. A latest change that is already undone is refused: this never steps back to an older one.
"""

from intendora import queries as q
from intendora.ops import Refused, connections, record

LATEST = "the_last_change_through_this_ai_is_already_undone"


def reverse_last(store, body, *, actor, via, now=None, connection=None, centre=None):
    del actor  # unused: the signature is fixed by its callers
    key = record.check_body(body, ())
    if connection is not None:  # a connection that may not write is refused before anything else is said
        connections.writer_check(store.query, connection)
    replayed = store.query(q.REVERSED_BY_KEY, {"key": key})
    if replayed:  # a retry with the same key answers as the first time
        target = replayed[0]
    else:
        rows = store.query(q.LATEST_RECORDED_THROUGH, {"via": via})
        if not rows:
            raise Refused("nothing_was_recorded_through_this_ai", "Nothing was recorded through this AI yet.")
        target = rows[0]
        if target["reversed"]:
            raise Refused(LATEST, "Your last change through this AI is already undone.")
    # it is undone as whoever recorded it (the person who reported it, or this AI): the event carries that attribution
    return record.reverse_event(
        store, {"event_id": target["id"], "idempotency_key": key}, actor=target["actor"], via=via, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
