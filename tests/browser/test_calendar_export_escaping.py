"""The calendar file of `Remind me then` (first day, last question) escapes its text the way RFC 5545 section 3.3.11 asks.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.
Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_calendar_export_escaping.py

The file is built in the page (`features/first_day.js`, `calendarFile`) from the words the person typed in answer 8.5, and there is no other export: it is reached by typing the answer, tapping `Remind me then`, then the link
`Add to my calendar`, and the test reads the downloaded text. `icsText` is module-private, so the check goes through that path and not through a function call.
Rule tested: in a TEXT value a backslash, a semicolon and a comma each get a backslash before them and a line break is written `\\n`; a long line is folded by a CRLF and one space, which the reader removes first, so the check
unfolds first (a fold may fall between a backslash and its letter, and that is still the same text once unfolded). The file's SUMMARY is the fixed `Your grid` (no typed words reach it), so it is checked for staying unchanged;
the typed words reach DESCRIPTION and LOCATION, both TEXT.
Refusing case first (words carrying `;` `,` `\\` and a line break, red today: the `;` is not escaped), beside its allowed twin (plain words, unchanged, green today).
"""

import pytest
import support_setup_app
from support_first_day import first_day_store, the_first_day_is_open, to_the_last_question
from support_setup_app import BROWSER, NOW_MON

pytestmark = [pytest.mark.browser, BROWSER]

service = support_setup_app.service  # the fixtures, by name
pages = support_setup_app.pages

HARD = "Tea; then toast, at C:\\plan\nsecond line"
HARD_ESCAPED = "Tea\; then toast\\, at C:\\\\plan\\nsecond line"
PLAIN = "At seven thirty at the kitchen table."


def exported(p, words):
    """Type the last answer, tap `Remind me then` and the calendar link; the downloaded file's text, unfolded."""
    from pathlib import Path

    box = p.page.locator('#first-day [data-question="8.5"]')
    field = box.locator("textarea").first
    p.saving(lambda: field.fill(words))
    p.tap(p.page.locator("#first-day").get_by_role("button", name="Remind me then", exact=True))
    link = p.page.get_by_role("link", name="Add to my calendar", exact=True)
    p.expect(link).to_have_count(1)
    with p.page.expect_download() as taken:
        p.tap(link)
    text = Path(taken.value.path()).read_text(encoding="utf-8", errors="replace")
    return text.replace("\r\n ", "").replace("\r\n", "\n")


def value_of(text, name):
    lines = [line for line in text.split("\n") if line.startswith(f"{name}:")]
    assert len(lines) == 1, (name, text)
    return lines[0][len(name) + 1 :]


def test_semicolon_comma_backslash_and_line_break_are_escaped_in_description_and_location(service, pages):
    url, _store, _ = service(first_day_store(due=True), now=NOW_MON)
    p = pages(url)
    to_the_last_question(p)
    text = exported(p, HARD)
    assert value_of(text, "DESCRIPTION") == HARD_ESCAPED, text
    assert value_of(text, "LOCATION") == HARD_ESCAPED, text
    assert value_of(text, "SUMMARY") == "Your grid"


def test_plain_words_come_out_unchanged(service, pages):
    url, _store, _ = service(first_day_store(due=True), now=NOW_MON)
    p = pages(url)
    to_the_last_question(p)
    text = exported(p, PLAIN)
    assert value_of(text, "DESCRIPTION") == PLAIN, text
    assert value_of(text, "LOCATION") == PLAIN, text
    assert value_of(text, "SUMMARY") == "Your grid"


def test_a_finished_setup_opens_the_first_day(service, pages):
    url, _store, _ = service(first_day_store(due=True), now=NOW_MON)
    p = pages(url)
    the_first_day_is_open(p)
    assert p.page.locator("#first-day .fd-line").count() >= 1
