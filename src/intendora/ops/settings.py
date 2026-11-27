"""The one Settings record (architecture 7.5): created or changed, and recorded as one event on it."""

import re
from datetime import date, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from intendora import model as m
from intendora import queries as q
from intendora.day import day_of
from intendora.ops import Invalid, Refused, run
from intendora.ops.events import NothingMatched, append_event
from intendora.ops.record import check_body

DAY_START_FORM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
PENDING_KEYS = ("pending_time_zone", "pending_day_start", "pending_from_day")


def settings_properties(s):
    """The stored properties of the file's `settings`: null is not stored, `day_start` defaults to 04:00."""
    props = {k: v for k, v in s.items() if v is not None}
    props.setdefault("day_start", m.DEFAULT_DAY_START)
    return props


def put_settings(tx, ctx, desired, existing):
    """Write Settings when new or different; one `changed` event on the record. Returns True when it wrote."""
    if existing is None:
        if not tx.query(q.CREATE_SETTINGS, {"props": {"key": "settings", **desired}}):
            raise NothingMatched("the Settings record was not created")
        append_event(tx, ctx, "load_settings", after=desired, on_settings=True)
        return True
    managed = {k: v for k, v in existing.items() if k in m.SETTINGS_FILE_KEYS}
    if managed == desired:
        return False
    kept = {k: v for k, v in existing.items() if k not in m.SETTINGS_FILE_KEYS}
    if not tx.query(q.UPDATE_SETTINGS, {"props": {**kept, **desired}}):
        raise NothingMatched("the Settings record was not found")
    append_event(tx, ctx, "load_settings", before=managed, after=desired, on_settings=True)
    return True


def _as_date(value):
    return date.fromisoformat(str(value)[:10])


def _promote(props, at):
    """The stored properties with a pending change that has begun made current (its `pending_*` keys gone)."""
    from_day = props.get("pending_from_day")
    if from_day is None:
        return props
    new_zone = props.get("pending_time_zone") or props["time_zone"]
    new_start = props.get("pending_day_start") or props.get("day_start") or m.DEFAULT_DAY_START
    if day_of(at, {"time_zone": new_zone, "day_start": new_start}) < _as_date(from_day):
        return props
    out = {k: v for k, v in props.items() if k not in PENDING_KEYS}
    out["time_zone"], out["day_start"] = new_zone, new_start
    return out


def promote_pending(tx, ctx):
    """At the day roll: make a pending change that has begun current, with one `changed` event on Settings (None if none)."""
    rows = tx.query(q.GET_SETTINGS)
    if not rows:
        return None
    stored = rows[0]["props"]
    promoted = _promote(stored, ctx.clock())
    if promoted == stored:
        return None
    if not tx.query(q.UPDATE_SETTINGS, {"props": promoted}):
        raise NothingMatched("the Settings record was not found")
    shown = ("time_zone", "day_start", *PENDING_KEYS)
    return append_event(
        tx, ctx, "roll_day", on_settings=True, kind="changed",
        before={k: stored[k] for k in shown if k in stored}, after={k: promoted[k] for k in shown if k in promoted},
    )  # fmt: skip


def set_settings(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Change the day start and the time zone: a change is pending from the person's next day, never at once (AD-6)."""
    key = check_body(body, ("day_start", "time_zone"))
    wanted = {k: body[k] for k in ("day_start", "time_zone") if body.get(k) is not None}
    if not wanted:
        raise Invalid("set_settings_needs_a_field", "Name a day_start or a time_zone to change.", "day_start")
    if "time_zone" in wanted:
        try:
            ZoneInfo(wanted["time_zone"])
        except (ZoneInfoNotFoundError, ValueError, TypeError, OSError) as e:
            raise Invalid("a_time_zone_is_a_known_name", "That is not a known time zone name.", "time_zone") from e
    if "day_start" in wanted and not (
        isinstance(wanted["day_start"], str) and DAY_START_FORM.match(wanted["day_start"])
    ):
        raise Invalid(
            "a_day_start_is_hours_and_minutes", "A day start is written HH:MM, for example 04:00.", "day_start"
        )
    command = dict(sorted(wanted.items()))

    def work(tx, ctx, before):
        rows = tx.query(q.GET_SETTINGS)
        if not rows:
            raise Refused("there_are_no_settings_yet", "Load a grid first: there are no settings to change.")
        at = ctx.clock()
        stored = rows[0]["props"]
        current = _promote(stored, at)
        props = dict(current)
        today = day_of(at, props)
        for name, value in wanted.items():
            if value != props[name] or ("pending_" + name) in props:
                props["pending_" + name] = value
        if props == current and current == stored:
            return {"replayed": False, "changed": False}, []  # nothing differs: no pending change, no event
        if any(k in props for k in ("pending_time_zone", "pending_day_start")):
            # never earlier than the day after the one the new values already reach: a change never moves today (A-21)
            reached = day_of(
                at,
                {
                    "time_zone": props.get("pending_time_zone") or props["time_zone"],
                    "day_start": props.get("pending_day_start") or props.get("day_start") or m.DEFAULT_DAY_START,
                },
            )
            props["pending_from_day"] = max(today, reached) + timedelta(days=1)
        if not tx.query(q.UPDATE_SETTINGS, {"props": props}):
            raise NothingMatched("the Settings record was not found")
        shown = {k: v for k, v in props.items() if k in PENDING_KEYS or k in ("time_zone", "day_start")}
        event = append_event(
            tx, ctx, "set_settings", on_settings=True, kind="changed", idempotency_key=key,
            before={k: stored[k] for k in shown if k in stored}, after={"command": command, "settings": shown},
        )  # fmt: skip
        return {"replayed": False, "changed": True}, [event]

    return run.write(
        store, actor=actor, via=via, op="set_settings", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


def mark_ai_list_seen(store, body, *, actor, via, now=None, connection=None, centre=None):
    """The person has seen the "Marked through your AI" list through this event: what they reported through an AI up to
    then counts for readiness (AD-7). The mark only moves forward; a lower or equal one writes nothing."""
    key = check_body(body, ("through_seq",))
    through = body.get("through_seq")
    if isinstance(through, bool) or not isinstance(through, int) or through < 0:
        raise Invalid(
            "a_seen_mark_is_a_whole_number_of_zero_or_more",
            "through_seq is a whole number, zero or more.",
            "through_seq",
        )
    if via != "web" or actor != "person":
        raise Refused(
            "marking_the_ai_list_seen_happens_in_the_app",
            "Marking the AI list as seen happens in the app, by the person.",
            "through_seq",
        )
    command = {"through_seq": through}

    def work(tx, ctx, before):
        rows = tx.query(q.GET_SETTINGS)
        if not rows:
            raise Refused("there_are_no_settings_yet", "Load a grid first: there are no settings to change.")
        last = tx.query(q.GET_SEQ)[0]["seq"]
        if through > last:
            raise Invalid(
                "the_seen_mark_never_goes_past_the_last_event", "That is past the last event there is.", "through_seq"
            )
        stored = rows[0]["props"]
        current = int(stored.get("ai_seen_through_seq") or 0)
        if through <= current:
            return {"replayed": False, "changed": False}, []
        if not tx.query(q.UPDATE_SETTINGS, {"props": {**stored, "ai_seen_through_seq": through}}):
            raise NothingMatched("the Settings record was not found")
        event = append_event(
            tx, ctx, "mark_ai_list_seen", on_settings=True, kind="changed", idempotency_key=key,
            before={"ai_seen_through_seq": current}, after={"command": command, "settings": {"ai_seen_through_seq": through}},
        )  # fmt: skip
        return {"replayed": False, "changed": True}, [event]

    return run.write(
        store, actor=actor, via=via, op="mark_ai_list_seen", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
