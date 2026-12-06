# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""R13 settled, item 10: the setup screen lists what the person said that answers no question, in their words, read only (the state's `notes`); no key on a note, and the drafts list never shows one.
BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1)."""

import json
import os

import pytest
from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from test_g_setup_screen import Screen, seed_two_goals, served

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)

WORDS = "I am afraid I will lose the thread if work gets busy."


def with_a_note(route):
    state = route.fetch().json()
    state["notes"] = [{"id": "note-1", "words": WORDS}]
    route.fulfill(status=200, content_type="application/json", body=json.dumps(state))


def test_what_you_said_lists_the_notes_word_for_word_and_read_only(browser):
    with served(seed_two_goals) as (url, _world):
        screen = Screen(browser, url)
        try:
            screen.page.route("**/api/setup/state*", with_a_note)
            screen.page.reload(wait_until="load")
            screen.open_questions()
            screen.page.wait_for_selector("#setup [data-said]")
            assert screen.page.locator("#setup [data-said] [data-note]").all_inner_texts() == [WORDS]
            assert screen.page.locator("#setup [data-said] button, #setup [data-said] input").count() == 0, "read only"
            assert screen.page.locator("#setup [data-node]").filter(has_text=WORDS).count() == 0
            assert screen.errors == []
        finally:
            screen.close()
