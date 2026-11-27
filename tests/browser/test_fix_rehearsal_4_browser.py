# ruff: noqa: F811
"""Slice fix-rehearsal-4: no doubled full stop after a placeholder. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Skipped unless INTENDORA_BROWSER=1.

Run on the browser test machine:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_fix_rehearsal_4_browser.py

The page fills `[related goal]` and the other placeholders itself (`filled` in keep_12c.js) from the script's `placeholders`. The script text for 5.1 is
"In three minutes, write everything you could do for [related goal].", so a goal that ends with a full stop showed "transom..". The test serves the page
the same script with the goal's words changed at the door (the page's own request), and reads what the screen shows.
"""

import json
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))

from test_keep_browser_12c import block_waiting, pages, service  # noqa: E402,F401
from test_keep_screen_fixreh3 import HULL, questions_of  # noqa: E402

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

WORDS = "Restore the transom"


def with_goal(p, value):
    """Every script the page reads comes back with the related goal's words set to `value`."""

    def handler(route):
        response = route.fetch()
        body = response.json()
        if isinstance(body.get("placeholders"), dict):
            body["placeholders"] = {**body["placeholders"], "related goal": value}
        route.fulfill(
            response=response, body=json.dumps(body), headers={**response.headers, "content-type": "application/json"}
        )

    p.page.route(re.compile(r".*/api/setup/script.*"), handler)


@pytest.mark.parametrize("ending", [".", "!", "?"])
def test_a_value_that_ends_with_a_mark_is_not_followed_by_a_second_full_stop(service, pages, ending):
    url, _store, _ = service(block_waiting)
    p = pages(url)
    with_goal(p, WORDS + ending)
    p.open_keep()
    asked = questions_of(p, f"{HULL}|5.1|")
    assert asked
    for q in asked:
        assert WORDS + ending in q, q  # the person's words stay whole
        assert not re.search(r"[.!?]\.", q), q  # and no `..`, `!.` or `?.` after them


def test_a_value_without_a_mark_still_gets_the_questions_own_full_stop(service, pages):
    """Twin: the fix removes the double, not the question's own full stop."""
    url, _store, _ = service(block_waiting)
    p = pages(url)
    with_goal(p, WORDS)
    p.open_keep()
    asked = questions_of(p, f"{HULL}|5.1|")
    assert asked and all(q.rstrip().endswith(WORDS + ".") for q in asked), asked
