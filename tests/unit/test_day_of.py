"""Slice 2a: the person's day comes from the stored Settings, pending change included (architecture AD-6).

`intendora.day.day_of(at, settings) -> date` and `day_start_at(day, settings) -> datetime`. `settings` is a dict with
`time_zone` and `day_start`, and optionally `pending_day_start` and `pending_from_day` (a `date`).
Choice 2 of the slices plan: with N the day under the new values and O the day under the old ones, the day is N once
N >= pending_from_day, and otherwise O capped at pending_from_day minus one day.
Written by the tester; the builder never edits tests/. Expected values were worked out by hand and are in each comment.
"""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from conftest import mod

PARIS = ZoneInfo("Europe/Paris")
BASE = {"time_zone": "Europe/Paris", "day_start": "04:00"}
TO_FIVE = {**BASE, "pending_day_start": "05:00", "pending_from_day": date(2026, 11, 26)}
TO_THREE = {**BASE, "pending_day_start": "03:00", "pending_from_day": date(2026, 11, 26)}


def paris(day, hh, mm):
    return datetime(2026, 11, day, hh, mm, tzinfo=PARIS)


def day_of(at, settings):
    return mod("day").day_of(at, settings)


# ---------------------------------------------------------------- no pending change
@pytest.mark.parametrize(
    "at, expected",
    [
        (paris(25, 0, 30), date(2026, 11, 24)),  # after midnight, before the day starts: still the day before
        (paris(25, 3, 59), date(2026, 11, 24)),  # one minute before the day start
        (paris(25, 4, 0), date(2026, 11, 25)),  # the day start itself is the new day
        (paris(25, 23, 59), date(2026, 11, 25)),
    ],
    ids=["00:30", "03:59", "04:00", "23:59"],
)
def test_the_day_starts_at_the_stored_hour_not_at_midnight(at, expected):
    assert day_of(at, BASE) == expected


def test_the_same_moment_given_in_utc_or_in_a_fixed_offset_is_the_same_day():
    at = paris(25, 0, 30)  # 2026-11-24T23:30 UTC, 00:30+01:00
    assert at.astimezone(timezone.utc).hour == 23
    assert day_of(at.astimezone(timezone.utc), BASE) == date(2026, 11, 24)
    assert day_of(at.astimezone(timezone(timedelta(hours=1))), BASE) == date(2026, 11, 24)
    assert day_of(paris(25, 4, 0).astimezone(timezone.utc), BASE) == date(
        2026, 11, 25
    )  # twin: 03:00 UTC is 04:00 Paris


def test_the_time_zone_in_the_settings_decides_the_local_date():
    at = datetime(2026, 11, 24, 3, 30, tzinfo=timezone.utc)  # 03:30 in Lisbon (UTC+0 in November), 04:30 in Paris
    assert day_of(at, {"time_zone": "Europe/Lisbon", "day_start": "04:00"}) == date(2026, 11, 23)
    assert day_of(at, {"time_zone": "Europe/Paris", "day_start": "04:00"}) == date(2026, 11, 24)


def test_a_settings_dict_with_the_pending_keys_empty_is_the_same_as_none():
    settings = {**BASE, "pending_day_start": None, "pending_from_day": None}
    assert day_of(paris(25, 3, 59), settings) == date(2026, 11, 24)
    assert day_of(paris(25, 4, 0), settings) == date(2026, 11, 25)


# ---------------------------------------------------------------- a pending later hour (04:00 becomes 05:00 on 26 Nov)
@pytest.mark.parametrize(
    "at, expected",
    [
        (
            paris(26, 4, 30),
            date(2026, 11, 25),
        ),  # N = 25 Nov is before the 26th, so O capped at the 25th: still the 25th
        (paris(26, 5, 0), date(2026, 11, 26)),  # N = 26 Nov: the new hour has begun
        (paris(25, 15, 0), date(2026, 11, 25)),  # the day before the change is untouched
    ],
    ids=["26-04:30", "26-05:00", "25-15:00"],
)
def test_a_later_pending_day_start_begins_on_the_new_hour(at, expected):
    assert day_of(at, TO_FIVE) == expected


def test_a_later_pending_day_start_does_not_move_the_days_before_it():
    assert day_of(paris(25, 4, 30), TO_FIVE) == date(2026, 11, 25)  # twin: 04:30 on the 25th is already the 25th


# ---------------------------------------------------------------- a pending earlier hour (04:00 becomes 03:00 on 26 Nov)
@pytest.mark.parametrize(
    "at, expected",
    [
        (paris(26, 3, 30), date(2026, 11, 26)),  # N = 26 Nov (03:30 minus 3h): the earlier hour has begun
        (
            paris(25, 3, 30),
            date(2026, 11, 24),
        ),  # N = 25 Nov is before the 26th; O = 24 Nov (03:30 minus 4h); capped: 24
        (paris(25, 4, 0), date(2026, 11, 25)),  # twin: after the old day start the 25th is the 25th
    ],
    ids=["26-03:30", "25-03:30", "25-04:00"],
)
def test_an_earlier_pending_day_start_begins_on_the_new_hour_and_never_pulls_a_day_back(at, expected):
    assert day_of(at, TO_THREE) == expected


# ---------------------------------------------------------------- when a day begins
def test_the_start_of_a_day_under_a_pending_hour_is_the_new_hour():
    start = mod("day").day_start_at(date(2026, 11, 26), TO_FIVE)
    assert start == datetime(2026, 11, 26, 5, 0, tzinfo=PARIS)
    assert start.utcoffset() == timedelta(hours=1)  # an aware moment in Paris, not a naive one
    assert day_of(start, TO_FIVE) == date(2026, 11, 26)  # the start of a day belongs to that day
    assert day_of(start - timedelta(minutes=1), TO_FIVE) == date(2026, 11, 25)  # and one minute earlier does not


def test_the_start_of_a_day_before_the_change_keeps_the_old_hour():
    assert mod("day").day_start_at(date(2026, 11, 25), TO_FIVE) == datetime(2026, 11, 25, 4, 0, tzinfo=PARIS)


def test_the_start_of_a_day_with_no_pending_change_is_the_stored_hour():
    assert mod("day").day_start_at(date(2026, 11, 26), BASE) == datetime(2026, 11, 26, 4, 0, tzinfo=PARIS)
    lisbon = {"time_zone": "Europe/Lisbon", "day_start": "06:30"}
    assert mod("day").day_start_at(date(2026, 11, 26), lisbon) == datetime(
        2026, 11, 26, 6, 30, tzinfo=ZoneInfo("Europe/Lisbon")
    )
