"""The daily question an AI may ask when the person chose it (architecture 8.2 `read_daily_question`, `note_daily_question_asked`, Story 4.2)."""

from intendora import queries as q
from intendora.ops import Refused, run
from intendora.ops.events import append_event
from intendora.ops.record import check_body

CHOICE = "daily_question"


def _day_text(value):
    return None if value is None else str(value)[:10]


def read_daily_question(store):
    """What the connector may know: whether the person chose the daily question, and the day it was last asked."""
    rows = store.query(q.GET_SETTINGS)
    props = rows[0]["props"] if rows else {}
    return {
        "agent_company": props.get("agent_company"),
        "daily_question_last_asked": _day_text(props.get("daily_question_last_asked")),
    }


def note_daily_question_asked(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Note that the question was asked today. Refused when the person did not choose it, and when it is already noted today."""
    key = check_body(body, ())

    def work(tx, ctx, _seen):
        rows = tx.query(q.GET_SETTINGS)
        props = rows[0]["props"] if rows else {}
        if props.get("agent_company") != CHOICE:
            raise Refused(
                "the_daily_question_was_not_chosen",
                "The person did not choose a daily question from their AI.",
                "agent_company",
            )
        today = ctx.today()
        if _day_text(props.get("daily_question_last_asked")) == today.isoformat():
            raise Refused(
                "the_daily_question_is_already_noted_today", "The daily question is already noted today.", "day"
            )
        if not tx.query(q.SET_DAILY_QUESTION_ASKED_5B2, {"day": today})[0]["n"]:
            raise Refused("there_are_no_settings_yet", "There are no settings yet.", "day")
        event = append_event(
            tx, ctx, "note_daily_question_asked", on_settings=True, idempotency_key=key,
            before={"daily_question_last_asked": _day_text(props.get("daily_question_last_asked"))},
            after={"command": {}, "daily_question_last_asked": today.isoformat()},
        )  # fmt: skip
        return {"replayed": False, "daily_question_last_asked": today.isoformat()}, [event]

    return run.write(
        store, actor=actor, via=via, op="note_daily_question_asked", idempotency_key=key, command={}, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
