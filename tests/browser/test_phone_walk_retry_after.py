# ruff: noqa: F811  (the fixtures `phone` and `served` are imported and used by name)
"""Fault 3, the time of the wait: after three codes in an hour from one phone the fourth is refused with the time left, and the screen says it.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_phone_walk_retry_after.py

The server clock is moved 25 minutes after the three codes, so the time left is 35 minutes (2100 s), not a round hour.
  * the screen says 35 minutes (the page's words come from the time the server gives; passes today, a must-allow);
  * server pin, for the lead: the refused answer (429) carries `Retry-After: 2100`, the standard header, in seconds (derived: the only
    shape a form POST's answer can carry besides the page's words). The first of the three codes is answered with no Retry-After.
"""

import os
import re

import pytest
from test_phone_browser import phone, served  # noqa: F401
from test_phone_walk_signout_limit import ASK, ask_for_a_code

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]


def three_codes_then_a_refusal(page):
    page.context.set_extra_http_headers({"x-forwarded-for": "198.51.100.9"})
    answers = []
    page.on(
        "response", lambda r: answers.append(r) if r.request.method == "POST" and r.url.endswith("/signin") else None
    )
    for _ in range(3):
        ask_for_a_code(page)
        page.expect(page.locator('input[autocomplete="one-time-code"]')).to_be_visible()
    page.world.clock.advance(25 * 60)
    ask_for_a_code(page)
    page.expect(page.get_by_role("button", name=ASK)).to_have_count(0)
    return answers


def test_the_limit_screen_says_how_long_is_left(phone):
    three_codes_then_a_refusal(phone)
    body = phone.locator("main").inner_text()
    assert re.search(r"\b35 minutes\b", body), f"the screen does not give the 35 minutes left: {body!r}"
    assert not re.search(r"\b60 minutes\b", body), f"the screen gives a whole hour: {body!r}"


def test_the_refused_answer_carries_retry_after_in_seconds(phone):
    answers = three_codes_then_a_refusal(phone)
    assert [a.status for a in answers] == [200, 200, 200, 429], [a.status for a in answers]
    assert "retry-after" not in answers[0].headers, "must-allow: an answered code carries no Retry-After"
    assert answers[3].headers.get("retry-after") == "2100", answers[3].headers
