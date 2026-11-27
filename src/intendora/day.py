"""The person's day: one function, so every door stamps the same day (AD-6).

`settings` is the stored Settings record (a dict): `time_zone`, `day_start`, and optionally a change that has not begun
yet, `pending_time_zone`, `pending_day_start` and `pending_from_day`. With N the day under the new values and O the day
under the old ones, the day is N once N reaches `pending_from_day`, and otherwise O, never later than the day before it.
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from intendora.model import DEFAULT_DAY_START


def now_in(time_zone):
    """The service clock, in the person's time zone."""
    return datetime.now(ZoneInfo(time_zone))


def _under(at, time_zone, day_start):
    local = at.astimezone(ZoneInfo(time_zone))
    hours, minutes = (int(x) for x in day_start.split(":"))
    return (local - timedelta(hours=hours, minutes=minutes)).date()


def _pending(settings):
    """(time_zone, day_start, from_day) of a change that has been set and not yet begun, or None."""
    from_day = settings.get("pending_from_day")
    if from_day is None or (settings.get("pending_day_start") is None and settings.get("pending_time_zone") is None):
        return None
    if isinstance(from_day, str):
        from_day = date.fromisoformat(from_day)
    time_zone = settings.get("pending_time_zone") or settings["time_zone"]
    day_start = settings.get("pending_day_start") or settings.get("day_start") or DEFAULT_DAY_START
    return time_zone, day_start, from_day


def day_of(at, settings):
    """The date `at` belongs to: the local date in the stored zone, the day starting at the stored hour, not at midnight."""
    old = _under(at, settings["time_zone"], settings.get("day_start") or DEFAULT_DAY_START)
    pending = _pending(settings)
    if pending is None:
        return old
    time_zone, day_start, from_day = pending
    new = _under(at, time_zone, day_start)
    return new if new >= from_day else min(old, from_day - timedelta(days=1))


def day_start_at(day, settings):
    """The moment `day` begins: an aware datetime in the zone and at the hour that apply to that day."""
    time_zone, day_start = settings["time_zone"], settings.get("day_start") or DEFAULT_DAY_START
    pending = _pending(settings)
    if pending is not None and day >= pending[2]:
        time_zone, day_start = pending[0], pending[1]
    hours, minutes = (int(x) for x in day_start.split(":"))
    return datetime(day.year, day.month, day.day, hours, minutes, tzinfo=ZoneInfo(time_zone))
