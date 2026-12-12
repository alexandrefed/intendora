"""A person who types their goal in the setup page is not asked for it again: the typed words ARE their own words (`told_as`). BROWSER TEST MACHINE ONLY.

Run:  INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests uv run --group browser pytest -q tests/browser/test_the_page_does_not_ask_the_goal_twice.py

  1. Typed in the page: the answer to "What do you want to have achieved?" is saved as the goal's title AND as `told_as`, and the page shows the question after "In your own words", never that one.
  2. By an AI: a save of the title alone leaves the page standing at "In your own words", as before.
"""

# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
import os

import pytest
from support_g_world import NOW  # noqa: F401
from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until
from test_g_setup_screen import Screen, served

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)
OWN_WORDS = "In your own words"
WORDS = "Ten people paying for my app"


def test_a_typed_goal_is_also_the_persons_own_words_and_is_not_asked_again(browser):
    with served() as (url, world):
        screen = Screen(browser, url)
        try:
            assert "achieved" in screen.say()
            screen.answer_with(WORDS)
            assert poll_until(lambda: "achieved" not in screen.say(), 8, page=screen.page), "the page did not move on"
            assert OWN_WORDS not in screen.say(), "the page asked for the goal a second time"
            goal = next(n for n in world.state()["nodes"] if n["title"] == WORDS)
            assert goal.get("told_as") == WORDS, goal
        finally:
            screen.close()


def test_an_ai_save_of_the_title_alone_leaves_the_page_at_in_your_own_words(browser):
    with served() as (url, world):
        screen = Screen(browser, url)
        try:
            world.ai({"type": "Goal", "fields": {"title": WORDS, "role": "centre"}})
            assert poll_until(lambda: OWN_WORDS in screen.say(), 8, page=screen.page), screen.say()
        finally:
            screen.close()
