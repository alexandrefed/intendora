"""What `setup_schema.parse` reads from the person's words: the eight square names and the dates."""

import datetime
import re

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
POSITION_NAMES = (
    "top left",
    "top middle",
    "top right",
    "right",
    "bottom right",
    "bottom middle",
    "bottom left",
    "left",
)  # positions 1 to 8, clockwise from the top left, as the app numbers them
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_MONTH = re.compile(r"\d{4}-\d{2}")


def position_number(value):
    """The clockwise number (1 to 8) of a position given as a number or as its name (`top left`, `Bottom-Middle`), or None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 1 <= value <= 8 else None
    if isinstance(value, str) and value.strip().isdigit():
        return position_number(int(value))
    if isinstance(value, str):
        name = " ".join(value.lower().replace("-", " ").replace("_", " ").split())
        if name in POSITION_NAMES:
            return POSITION_NAMES.index(name) + 1
    return None


_WRITTEN_DAYS = ("%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y")
_WRITTEN_MONTHS = ("%B %Y", "%b %Y")


def date_text(value):
    """A day as `2027-08-31` or a month as `2027-06`, read from those or from words like `15 March 2027`; None when it is no date."""
    if not isinstance(value, str):
        return None
    value = " ".join(value.split())
    day = _DATE.fullmatch(value)
    if day or _MONTH.fullmatch(value):
        try:
            datetime.date.fromisoformat(value if day else value + "-01")
        except ValueError:
            return None
        return value
    for forms, shown in ((_WRITTEN_DAYS, "%Y-%m-%d"), (_WRITTEN_MONTHS, "%Y-%m")):
        for form in forms:
            try:
                return datetime.datetime.strptime(value, form).strftime(shown)
            except ValueError:
                pass
    return None
