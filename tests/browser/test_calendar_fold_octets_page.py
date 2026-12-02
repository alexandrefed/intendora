"""The calendar file of `Remind me then` folds its long lines by OCTETS, the way RFC 5545 section 3.1 asks. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_calendar_fold_octets_page.py

The fault: `fold` in `features/first_day.js` cuts every 70 JavaScript characters. A character is 1 to 3 octets (4 for an emoji, which JavaScript counts as 2 characters), so a line of accented
words or an emoji runs past 75 octets, and a cut can fall inside a surrogate pair (the file then carries U+FFFD in place of the emoji).
Rule (RFC 5545 3.1, derived): each physical line is at most 75 OCTETS (UTF-8 bytes) excluding its CRLF; a continuation line starts with one space, which counts toward its 75; a fold never splits a UTF-8
multi-byte character, so every physical line decodes as UTF-8 on its own and no U+FFFD appears; removing each CRLF plus one space gives exactly the escaped text.
The file is reached as tests/browser/test_calendar_export_escaping.py reaches it (type answer 8.5, `Remind me then`, `Add to my calendar`, read the download), here read as raw bytes.
Cases: accented words with a coffee cup (3 octets) and a plate (4 octets, a surrogate pair), and a pair engineered to straddle the old 70-character cut: red today (octet check or U+FFFD).
Must-allow beside them: a long ASCII text still folds under 75 octets and unfolds exactly (green today), and short plain words stay on one line, unchanged.
"""

from pathlib import Path

import pytest
import support_setup_app
from support_setup_app import BROWSER, NOW_MON
from test_setup_first_day_app import first_day_store, to_the_last_question

pytestmark = [pytest.mark.browser, BROWSER]

service = support_setup_app.service  # the fixtures, by name
pages = support_setup_app.pages

LIMIT = 75
ACCENTED = "Préparer le dîner à 19h ☕ 🍽 " * 14  # about 400 characters, 2, 3 and 4 octet characters
STRADDLE = (
    "a" * 57 + "🍽" * 30
)  # the plate's two UTF-16 halves sit at characters 70 and 71 of the DESCRIPTION line: the old cut falls between them
ASCII_LONG = "Cook the supper and then wash up the pans before the evening walk. " * 6
PLAIN = "At seven thirty at the kitchen table."


def exported_bytes(p, words):
    """Type the last answer, tap `Remind me then` and the calendar link; the downloaded file as raw bytes."""
    box = p.page.locator('#first-day [data-question="8.5"]')
    p.saving(lambda: box.locator("textarea").first.fill(words))
    p.tap(p.page.locator("#first-day").get_by_role("button", name="Remind me then", exact=True))
    link = p.page.get_by_role("link", name="Add to my calendar", exact=True)
    p.expect(link).to_have_count(1)
    with p.page.expect_download() as taken:
        p.tap(link)
    return Path(taken.value.path()).read_bytes()


def file_for(service, pages, words):
    url, _store, _ = service(first_day_store(due=True), now=NOW_MON)
    p = pages(url)
    to_the_last_question(p)
    return exported_bytes(p, words)


def lines_of(raw):
    assert b"\n" not in raw.replace(b"\r\n", b""), "a bare line feed in the file"
    return raw.split(b"\r\n")


def unfolded(raw):
    return raw.replace(b"\r\n ", b"").decode("utf-8")  # strict: the file as a whole must be UTF-8


def check_folded(raw, typed):
    words = typed.strip()  # the page trims what is typed
    lines = lines_of(raw)
    for line in lines:
        assert len(line) <= LIMIT, (len(line), line)
    assert b"\xef\xbf\xbd" not in raw, "U+FFFD in the file: a surrogate pair was cut in two"
    for line in lines:
        line.decode("utf-8")  # strict: a fold inside a multi-byte character fails here
    text = unfolded(raw)
    for name in ("DESCRIPTION", "LOCATION"):
        found = [x for x in text.split("\r\n") if x.startswith(f"{name}:")]
        assert found == [f"{name}:{words}"], (name, found)


@pytest.mark.parametrize("words", [ACCENTED, STRADDLE], ids=["accented-and-emoji", "pair-at-the-old-cut"])
def test_long_accented_and_emoji_words_fold_at_75_octets_without_splitting_a_character(service, pages, words):
    check_folded(file_for(service, pages, words), words)


def test_a_long_ascii_text_still_folds_under_75_octets_and_unfolds_exactly(service, pages):
    raw = file_for(service, pages, ASCII_LONG)
    assert len([x for x in lines_of(raw) if x.startswith(b" ")]) >= 4, "the long text was not folded at all"
    check_folded(raw, ASCII_LONG)


def test_short_plain_words_stay_on_one_line_unchanged(service, pages):
    raw = file_for(service, pages, PLAIN)
    assert b"\r\n " not in raw, "a short line was folded"
    check_folded(raw, PLAIN)
