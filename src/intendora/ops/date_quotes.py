"""Dates quoted in the person's own sentences.

A goal's sentence and test of done often say the date in words (`By 31 August 2027`). When the goal's date changes, a line that still says another date says two dates.
This finds the dates a text mentions in the forms people write (`2027-03-01`, `1 March 2027`, `1st of March 2027`, `March 1, 2027`, `01/03/2027`, `March 2027`)
and the text with the goal's date put in their place, to read back for a yes. Nothing here changes a stored word.
"""

import datetime
import re

MONTHS = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]
_NAMES = "|".join(m.capitalize() for m in MONTHS)
_FORMS = re.compile(
    r"(?P<iso>\b(?P<iy>\d{4})-(?P<im>\d{2})(?:-(?P<id>\d{2}))?\b)"
    rf"|(?P<dmy>\b(?P<dd>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<dm>{_NAMES}) (?P<dy>\d{{4}})\b)"
    rf"|(?P<mdy>\b(?P<mm>{_NAMES}) (?P<md>\d{{1,2}})(?:st|nd|rd|th)?,? (?P<my>\d{{4}})\b)"
    r"|(?P<num>\b(?P<nd>\d{1,2})/(?P<nm>\d{1,2})/(?P<ny>\d{4})\b)"
    rf"|(?P<mon>\b(?P<om>{_NAMES}) (?P<oy>\d{{4}})\b)",
    re.IGNORECASE,
)


def _month(name):
    return MONTHS.index(name.lower()) + 1


def mentions(text):
    """`[(start, end, (year, month, day or None))]` for each date a text says."""
    out = []
    for found in _FORMS.finditer(text or ""):
        try:
            if found["iso"]:
                ymd = (int(found["iy"]), int(found["im"]), int(found["id"]) if found["id"] else None)
            elif found["dmy"]:
                ymd = (int(found["dy"]), _month(found["dm"]), int(found["dd"]))
            elif found["mdy"]:
                ymd = (int(found["my"]), _month(found["mm"]), int(found["md"]))
            elif found["num"]:
                ymd = (int(found["ny"]), int(found["nm"]), int(found["nd"]))
            else:
                ymd = (int(found["oy"]), _month(found["om"]), None)
            datetime.date(ymd[0], ymd[1], ymd[2] or 1)
        except (ValueError, IndexError):
            continue
        out.append((found.start(), found.end(), ymd))
    return out


def _words(target, by_month):
    day = datetime.date.fromisoformat(str(target)[:10])
    return day.strftime("%B %Y") if by_month else f"{day.day} {day.strftime('%B %Y')}"


def reworded(text, target, by_month=False):
    """`text` with every date it says that is not `target` replaced by `target` in words, or None when it says no other date.

    A mention that names only the month agrees with any day of that month; a day agrees only with that day (a month-precision goal: any day of its month)."""
    if not isinstance(text, str) or not target:
        return None
    day = datetime.date.fromisoformat(str(target)[:10])
    shown, out, changed, last = _words(target, by_month), [], False, 0
    for start, end, (year, month, mday) in mentions(text):
        agrees = (year, month) == (day.year, day.month) and (mday is None or by_month or mday == day.day)
        if agrees:
            continue
        out.append(text[last:start])
        out.append(shown)
        last, changed = end, True
    out.append(text[last:])
    return "".join(out) if changed else None
