"""The person's dates in words: `31 August 2027`, `August 2027` and the forms a question may quote."""

import datetime
import re


def _iso(value):
    return value.isoformat()[:10] if hasattr(value, "isoformat") else str(value)[:10]


def month_words(iso):
    """`2027-06` or its stored last day `2027-06-30` as `June 2027`: what a person reads for a date given as a month."""
    return datetime.date(int(iso[:4]), int(iso[5:7]), 1).strftime("%B %Y")


def last_day(month):
    """`2027-06` as `2027-06-30`: a date given as a month is stored as the month's last day, with `date_precision` `month` (as the loader and the page read it)."""
    year, number = int(month[:4]), int(month[5:7])
    return (datetime.date(year + number // 12, number % 12 + 1, 1) - datetime.timedelta(days=1)).isoformat()


def date_words(iso, precision=None):
    """`2027-03-01` as `1 March 2027`; a month (`2027-03`, or a stored last day with precision `month`) as `March 2027`."""
    if re.fullmatch(r"\d{4}-\d{2}", iso) or precision == "month":
        return month_words(iso)
    day = datetime.date.fromisoformat(iso[:10])
    return f"{day.day} {day.strftime('%B %Y')}"


def date_forms(iso):
    """The ways a person writes the date `iso` in a sentence, to find it again after the date changed (`31 August 2027`, `August 31, 2027`, `31/08/2027`...)."""
    if re.fullmatch(r"\d{4}-\d{2}", iso):
        return [iso, month_words(iso)]
    day = datetime.date.fromisoformat(iso[:10])
    month = day.strftime("%B")
    suffix = "th" if 10 <= day.day % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(day.day % 10, "th")
    return [
        iso[:10],
        f"{month} {day.year}",
        f"{day.day} {month} {day.year}",
        f"{day.day}{suffix} {month} {day.year}",
        f"{day.day}{suffix} of {month} {day.year}",
        f"{month} {day.day}, {day.year}",
        f"{month} {day.day} {day.year}",
        f"{day.day:02d}/{day.month:02d}/{day.year}",
        f"{day.day}/{day.month}/{day.year}",
    ]
