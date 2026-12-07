# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""R4 of the first walk round: the answer to "How does it help ...?" is the link's `reason`, sent at the top of the save, never as a field of the node; no list of field names ever reaches the person. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1)."""

import json
import os

import pytest
from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until
from test_g_setup_screen import Screen, served

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)

WHY = "It makes the exam feel less lonely."


def seed(world):
    world.ai(
        {
            "type": "Goal",
            "fields": {
                "title": "Pass the bar exam",
                "role": "centre",
                "told_as": "Pass the bar exam.",
                "target_date": "2027-06",
                "test_of_done": "A pass letter.",
            },
        }
    )
    world.set_setting(
        "path", "direction_and_dated_line"
    )  # GR9: the centre's own words, then the path, are asked before a ring reason
    world.ai({"type": "Goal", "fields": {"title": "Join a study group", "role": "pillar"}})


def test_the_answer_to_how_does_it_help_is_the_links_reason_and_no_field_names_are_shown(browser):
    with served(seed) as (url, _world):
        screen = Screen(browser, url)
        try:
            say = screen.say()
            assert "help" in say.lower(), say
            screen.answer_with(WHY)
            assert poll_until(lambda: len(screen.posts("save")) >= 1, 6)
            sent = json.loads(screen.posts("save")[-1].post_data)
            assert sent.get("reason") == WHY and "reason" not in sent.get("fields", {}), sent
            text = screen.page.locator("#setup").inner_text()
            assert "Which of these" not in text and "test_of_done" not in text, text
            assert screen.errors == []
        finally:
            screen.close()
