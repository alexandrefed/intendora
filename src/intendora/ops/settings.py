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
from intendora.queries import settings as settings_queries

DAY_START_FORM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
PENDING_KEYS = ("pending_time_zone", "pending_day_start", "pending_from_day")
PALETTES = {"ember": "Ember to Meadow", "sunrise": "Sunrise to Sea", "weight": "Weight Lifts"}
DAILY_TIMES = {
    "00:15": "15 minutes", "00:30": "30 minutes", "00:45": "45 minutes", "01:00": "1 hour", "01:30": "1 hour 30 minutes",
    "02:00": "2 hours", "03:00": "3 hours", "04:00": "4 hours",
}  # fmt: skip
TEXT_KEYS = ("morning_sentence", "grid_time_and_place", "worst_day_note")
TEXT_LIMIT = 500
SHARPEST_HOURS = {
    "morning": "Morning",
    "midday": "Midday",
    "afternoon": "Afternoon",
    "evening": "Evening",
    "it varies": "It varies",
}
AT_ONCE = (
    "palette",
    "daily_time",
    "sharpest_hours",
    "worst_day",
    *TEXT_KEYS,
)  # these apply as soon as they are saved, never pending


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


def move_weekly_review(tx, ctx, weekday, op="set_settings"):
    """Move the weekly review Habit to `weekday`: an ordinary edit of that Habit with its `changed` event (named `op`), never a second Habit.
    The one place this is done, for `set_settings` and for the routine's Keep (6.9). True when the Habit moved, False when it was
    on that weekday already, None when there is no weekly review Habit."""
    from intendora.ops import nodes

    for row in tx.query(q.ROLE_HABITS):
        props = row["props"]
        if props.get("role") != "weekly_review":
            continue
        if props.get("schedule_kind") == "weekdays" and props.get("schedule_weekdays") == [weekday]:
            return False
        kept = {
            k: v for k, v in props.items() if k in m.NODE_FILE_KEYS and k not in ("schedule_nth", "schedule_weekday")
        }
        return nodes.put_node(
            tx, ctx, {**kept, "schedule_kind": "weekdays", "schedule_weekdays": [weekday]}, "Habit", props, op=op
        )
    return None


def _screen_state(query, ctx):
    from intendora.ops.settings_screen import screen_state  # not at import: that module reads this one's lists

    return screen_state(query, ctx.clock())


def live_habits(query):
    """The Habits a worst day may name: every Habit that is not archived and is not the weekly review or the monthly revision."""
    return [{"id": r["id"], "title": r["title"]} for r in query(q.LIVE_HABITS_FOR_SETTINGS)]


def _checked_at_once(store, given):
    """The keys of a `set_settings` that apply at once, checked. A text left empty is stored as nothing (None)."""
    out = {}
    for name, value in given.items():
        if name == "palette":
            if value not in PALETTES:
                names = list(PALETTES.values())
                raise Invalid(
                    "a_palette_is_one_of_the_two_offered", f"Choose {', '.join(names[:-1])} or {names[-1]}.", name
                )  # the rule keeps its name: the page and the AI read rules, not words
        elif name == "sharpest_hours":
            if value is not None and value not in SHARPEST_HOURS:
                raise Invalid(
                    "sharpest_hours_are_one_of_the_choices",
                    "Choose morning, midday, afternoon, evening or it varies.",
                    name,
                )
        elif name == "daily_time":
            if value not in DAILY_TIMES:
                raise Invalid("a_daily_time_is_one_of_the_choices", "Choose one of the times in the list.", name)
        elif name == "worst_day":
            if (
                not isinstance(value, list)
                or not all(isinstance(x, str) for x in value)
                or len(set(value)) != len(value)
            ):
                raise Invalid(
                    "the_worst_day_is_a_list_of_habits", "The worst-day list is a list of Habits, each once.", name
                )
            live = {h["id"] for h in live_habits(store.query)}
            if any(x not in live for x in value):
                raise Invalid(
                    "the_worst_day_names_live_habits", "The worst-day list can only hold Habits you still have.", name
                )
        else:
            if value is not None and not isinstance(value, str):
                raise Invalid("a_setting_text_is_words", "This is written in words.", name)
            value = (value or "").strip() or None
            if value is not None and len(value) > TEXT_LIMIT:
                raise Invalid(
                    "a_setting_text_is_at_most_500_characters", f"Keep this to {TEXT_LIMIT} characters or fewer.", name
                )
        out[name] = value
    return out


def set_settings(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: C901
    """Change the day start and the time zone: a change is pending from the person's next day, never at once (AD-6).
    `ai_reads_why` is the person's own switch and applies at once; no agent and no call through an AI can make it.
    `review_weekday` applies at once too: it moves the weekly review Habit to that day (an edit of that Habit)."""
    if (
        "review_day" in body
    ):  # the weekly review day of the Settings screen: alone, and through the one operation a phone already reaches
        if set(body) - {"review_day", "idempotency_key"}:
            raise Invalid("the_review_day_is_set_alone", "Choose the weekly review day on its own.", "review_day")
        return set_review_day(
            store, {"weekday": body["review_day"], "idempotency_key": body.get("idempotency_key")},
            actor=actor, via=via, now=now, connection=connection, centre=centre,
        )  # fmt: skip
    key = check_body(body, ("day_start", "time_zone", "ai_reads_why", "review_weekday", *AT_ONCE))
    wanted = {k: body[k] for k in ("day_start", "time_zone") if body.get(k) is not None}
    why = body.get("ai_reads_why")
    if "ai_reads_why" in body and (str(via).startswith("ai:") or str(actor).startswith("agent:")):
        raise Refused(
            "the_ai_reading_switch_is_the_persons", "Whether your AI reads your why is switched by you, in Settings.",
            "ai_reads_why",
        )  # fmt: skip
    if "ai_reads_why" in body and not isinstance(why, bool):
        raise Invalid(
            "ai_reads_why_is_true_or_false", "Choose on or off for letting connected AIs read your why.", "ai_reads_why"
        )
    weekday = body.get("review_weekday")
    if weekday is not None and (str(via).startswith("ai:") or str(actor).startswith("agent:")):
        raise Refused(
            "the_review_weekday_is_the_persons",
            "The day of your weekly review is chosen by you, in Settings.",
            "review_weekday",
        )
    if weekday is not None and weekday not in m.WEEKDAYS:
        raise Invalid(
            "a_review_weekday_is_a_day_of_the_week",
            "A review weekday is monday to sunday, in lower case.",
            "review_weekday",
        )
    now_keys = {k: body[k] for k in AT_ONCE if k in body}
    if "palette" in now_keys and (str(via).startswith("ai:") or str(actor).startswith("agent:")):
        raise Refused("the_palette_is_the_persons", "The palette is chosen by you, in Settings.", "palette")
    if not wanted and why is None and weekday is None and not now_keys:
        raise Invalid(
            "set_settings_needs_a_field", "Name what to change: the start of your day or your time zone.", "day_start"
        )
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
    now_keys = _checked_at_once(store, now_keys)
    command = dict(
        sorted(
            {
                **wanted,
                **now_keys,
                **({} if why is None else {"ai_reads_why": why}),
                **({} if weekday is None else {"review_weekday": weekday}),
            }.items()
        )
    )

    def work(tx, ctx, before):  # noqa: ARG001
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
        if why is not None and why != props.get("ai_reads_why", True):
            props["ai_reads_why"] = why  # the person's switch: in force at once, never pending
        for name, value in now_keys.items():
            if value is None:
                props.pop(name, None)  # an emptied text is not stored
            else:
                props[name] = value
        seq0 = tx.query(q.GET_SEQ)[0]["seq"]
        moved = False
        if (
            weekday is not None
        ):  # applies at once, like the reading switch: the Settings hold it and the Habit moves with it
            moved = move_weekly_review(tx, ctx, weekday, "set_settings")
            if moved is not False or props.get("review_weekday") not in (None, weekday):
                props["review_weekday"] = (
                    weekday  # the Habit is already on that day and nothing was set before: nothing to write
                )
        if props == current and current == stored and not moved:
            return {"replayed": False, "changed": False}, []  # nothing differs: no pending change, no event
        if wanted and any(k in props for k in ("pending_time_zone", "pending_day_start")):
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
        keys = set(PENDING_KEYS) | {"time_zone", "day_start", "ai_reads_why", "review_weekday", *now_keys}
        shown = {k: v for k, v in props.items() if k in keys}
        append_event(
            tx, ctx, "set_settings", on_settings=True, kind="changed", idempotency_key=key,
            before={k: stored[k] for k in keys if k in stored}, after={"command": command, "settings": shown},
        )  # fmt: skip
        written = tx.query(
            q.EVENTS_SINCE_ANY_REOPEN, {"seq": seq0}
        )  # the Settings event and, when the weekday moved, the Habit's
        return {"replayed": False, "changed": True, "state": _screen_state(tx.query, ctx)}, [
            {k: e[k] for k in ("id", "seq", "kind", "day", "node_id")} for e in written
        ]

    return run.write(
        store, actor=actor, via=via, op="set_settings", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


def set_review_day(store, body, *, actor, via, now=None, connection=None, centre=None):
    """The weekly review day, chosen on the Settings screen: the weekly review Habit moves to that weekday (an ordinary edit of that
    Habit, one `changed` event on it) and the Settings keep no second copy of the weekday: a `review_weekday` left in them by an
    earlier load or `set_settings` goes with the move. The weekday the Habit already has writes nothing."""
    key = check_body(body, ("weekday",))
    weekday = body.get("weekday")
    if str(via).startswith("ai:") or str(actor).startswith("agent:"):
        raise Refused(
            "the_review_weekday_is_the_persons",
            "The day of your weekly review is chosen by you, in Settings.",
            "weekday",
        )
    if weekday not in m.WEEKDAYS:
        raise Invalid(
            "a_review_weekday_is_a_day_of_the_week", "A review weekday is monday to sunday, in lower case.", "weekday"
        )

    def work(tx, ctx, before):  # noqa: ARG001
        seq0 = tx.query(q.GET_SEQ)[0]["seq"]
        moved = move_weekly_review(tx, ctx, weekday, "set_review_day")
        if moved is None:
            raise Refused(
                "there_is_no_weekly_review_yet",
                "There is no weekly review to move yet: it is made in the first sitting.",
                "weekday",
            )
        if moved is False:
            return {"replayed": False, "changed": False}, []
        rows = tx.query(q.GET_SETTINGS)
        if rows and "review_weekday" in rows[0]["props"]:
            kept = {k: v for k, v in rows[0]["props"].items() if k != "review_weekday"}
            if not tx.query(q.UPDATE_SETTINGS, {"props": kept}):
                raise NothingMatched("the Settings record was not found")
        written = tx.query(q.EVENTS_SINCE_ANY_REOPEN, {"seq": seq0})
        return {"replayed": False, "changed": True, "state": _screen_state(tx.query, ctx)}, [
            {k: e[k] for k in ("id", "seq", "kind", "day", "node_id")} for e in written
        ]

    return run.write(
        store, actor=actor, via=via, op="set_review_day", idempotency_key=key, command={"weekday": weekday}, work=work, now=now,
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

    def work(tx, ctx, before):  # noqa: ARG001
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


def read_settings(store):
    """The settings the person sees on the page, as the connector's `read_settings` and `GET /api/settings` both show them: only the keys of
    `AI_SETTINGS_KEYS`, never a secret or a token."""
    rows = store.query(settings_queries.READ_SETTINGS)
    props = rows[0]["props"] if rows else {}
    # a pending day is stored as a date; both callers send JSON, so it leaves here written YYYY-MM-DD
    return {
        "settings": {
            k: (v.isoformat() if isinstance(v, date) else v) for k, v in props.items() if k in m.AI_SETTINGS_KEYS
        }
    }
