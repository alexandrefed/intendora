"""What the Settings screen shows besides the Connect your AI part: the choices, the words and the last backup, all decided here.

The page draws what this returns and keeps no rule of its own: not what is pending, not which day a backup was, not what a list offers.
"""

import json
import pathlib
import re
from datetime import UTC, date, datetime, timedelta
from zoneinfo import available_timezones

from intendora import model as m
from intendora import queries as q
from intendora.day import day_of
from intendora.ops import Refused
from intendora.ops.backup import CHECK_FILE, backup
from intendora.ops.settings import DAILY_TIMES, PALETTES, SHARPEST_HOURS, live_habits

NEXT_DAY = "A change takes effect from the next day start."
NO_FOLDER = "This service was started without a backup folder."
DATED = re.compile(r"^\d{8}T\d{6}Z$")
_NOT_ZONES = ("Etc/", "SystemV/", "US/", "Brazil/", "Canada/", "Chile/", "Mexico/")


def _friendly(day):
    return f"{day:%A} {day.day} {day:%B}"


def _zones(current):
    names = {z for z in available_timezones() if "/" in z and not z.startswith(_NOT_ZONES)}
    return sorted(names | {current})


def _pending_lines(props):
    if props.get("pending_from_day") is None:
        return []
    start = date.fromisoformat(str(props["pending_from_day"])[:10])
    lines = []
    if props.get("pending_day_start"):
        lines.append(f"The day will start at {props['pending_day_start']} from {_friendly(start)}.")
    if props.get("pending_time_zone"):
        lines.append(f"The time zone will change to {props['pending_time_zone']} from {_friendly(start)}.")
    return lines


def _review_day(query):
    for row in query(q.WEEKLY_REVIEW_DAYS):
        days = row["days"] or []
        return days[0] if len(days) == 1 else None
    return None


def _when(stamp, props, now):
    """`today`, `yesterday` or the date a backup folder named `stamp` was written, in the person's own day."""
    at = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
    was, today = day_of(at, props), day_of(now, props)
    if was == today:
        return "today"
    return "yesterday" if was == today - timedelta(days=1) else _friendly(was)


def _last_backup(folder, props, now):
    if folder is None:
        return None
    root = pathlib.Path(folder)
    found = (
        sorted((d for d in root.iterdir() if DATED.match(d.name[:16]) and d.is_dir()), key=lambda d: d.name)
        if root.is_dir()
        else []
    )
    found = [d for d in found if (d / CHECK_FILE).exists()]
    if not found:
        return None
    last = found[-1]
    try:
        live = json.loads((last / CHECK_FILE).read_text(encoding="utf-8")).get("live") or {}
    except (OSError, ValueError):
        live = {}
    return _report(str(last), live, _when(last.name[:16], props, now))


def _report(path, live, when):
    return {
        "path": path,
        "counts": live,
        "lines": [
            f"Last backup: {when}.",
            f"Saved in {path}",
            f"{live.get('nodes', 0)} items and {live.get('events', 0)} events.",
        ],
    }


def screen_state(query, now):
    """The part of the screen a change of a setting moves. A write returns it, so the screen follows the write with no second read."""
    del now  # unused: the signature is fixed by its callers
    rows = query(q.GET_SETTINGS)
    props = dict(rows[0]["props"]) if rows else {}
    props.setdefault("time_zone", "UTC")
    daily = props.get("daily_time")
    pending_from = props.get("pending_from_day")
    return {
        "pending_lines": _pending_lines(props),
        "time_zone": props["time_zone"],
        "pending_time_zone_line": (
            f"{props['pending_time_zone']} from {_friendly(date.fromisoformat(str(pending_from)[:10]))}"
            if props.get("pending_time_zone") and pending_from
            else None
        ),
        "day_start": props.get("day_start") or m.DEFAULT_DAY_START,
        "palette": props.get("palette") if props.get("palette") in PALETTES else "ember",
        "daily_time": daily,
        "daily_time_label": DAILY_TIMES.get(daily, daily) if daily else "Not set",
        "sharpest_hours": props.get("sharpest_hours"),
        "sharpest_hours_label": SHARPEST_HOURS.get(props.get("sharpest_hours"), "Not set"),
        "review_weekday": _review_day(query),
        "worst_day": list(props.get("worst_day") or []),
        "worst_day_note": props.get("worst_day_note") or "",
        "morning_sentence": props.get("morning_sentence") or "",
        "grid_time_and_place": props.get("grid_time_and_place") or "",
    }


def settings_screen(store, *, backup_dir, now):
    """Everything the screen shows, as one answer: the state, the choices and the last backup."""
    now = now or datetime.now(
        UTC
    )  # the service passes no clock (only tests do): the real time, read once for the whole answer
    state = screen_state(store.query, now)
    rows = store.query(q.GET_SETTINGS)
    props = rows[0]["props"] if rows else {"time_zone": "UTC"}
    return {
        **state,
        "next_day_line": NEXT_DAY,
        "time_zones": _zones(state["time_zone"]),
        "palettes": [{"id": k, "label": v} for k, v in PALETTES.items()],
        "daily_times": [{"id": k, "label": v} for k, v in DAILY_TIMES.items()],
        "sharpest_hours_choices": [{"id": k, "label": v} for k, v in SHARPEST_HOURS.items()],
        "weekdays": [{"id": d, "label": d.capitalize()} for d in m.WEEKDAYS],
        "habits": live_habits(store.query),
        "backups_are_on": backup_dir is not None,
        "last_backup": _last_backup(backup_dir, props, now),
    }


def back_up_now(store, backup_dir, *, now, keep, actor):
    """The backup the screen's `Back up now` asks for, with the words the screen says."""
    if actor != "person":
        raise Refused("backing_up_from_settings_is_the_persons", "Only you back up from Settings.")
    if backup_dir is None:
        raise Refused("backups_are_not_configured", NO_FOLDER)
    now = now or datetime.now(UTC)  # the service passes no clock (only tests do), as for the screen itself
    made = backup(store, backup_dir, keep=keep, now=now)
    rows = store.query(q.GET_SETTINGS)
    props = rows[0]["props"] if rows else {"time_zone": "UTC"}
    shown = _report(made["path"], made["counts"], _when(pathlib.Path(made["path"]).name[:16], props, now))
    return {"ok": True, "said": "Backup written.", "last_backup": shown}
