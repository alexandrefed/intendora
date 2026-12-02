"""Finishing the reviews due today: `finish_review` (architecture 8.2, Story 10.2).

One tap writes one `done` on each review Habit due today (the monthly revision first, then the weekly review), in one transaction,
at one moment, with consecutive sequence numbers. Only the person does it, in the app: an agent never answers the review. When no
review is due nothing is written. What the review listed is noted separately by `note_shown(review_listing)`.
"""

from intendora.ops import Refused, events, run
from intendora.ops.header import _reviews_due
from intendora.ops.record import check_body


def finish_review(store, body, *, actor, via, now=None, connection=None, centre=None):
    key = check_body(body, ())
    command = {"operation": "finish_review"}

    def work(tx, ctx, before):
        if ctx.actor != "person":
            raise Refused(
                "only_the_person_finishes_a_review", "The person finishes the review, in the app.", "idempotency_key"
            )
        due = _reviews_due(tx.query, ctx.today(), before.get("inputs"))
        if not due:
            raise Refused("no_review_is_due_today", "No review is due today.", "idempotency_key")
        at = ctx.clock()
        written = [
            events.append_event(
                tx,
                ctx,
                "finish_review",
                node_id=entry["node_id"],
                kind="done",
                at=at,
                after={"command": command},
                **({"idempotency_key": key} if n == 0 else {}),
            )  # fmt: skip
            for n, entry in enumerate(due)
        ]
        return {"replayed": False, "finished": [entry["node_id"] for entry in due]}, written

    return run.write(
        store, actor=actor, via=via, op="finish_review", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


OPERATIONS = {"finish_review": finish_review}
