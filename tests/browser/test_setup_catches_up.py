"""GR22: the setup page shows the same next question as the AI after the AI saves, by reading the day again when the page is focused or becomes visible. Never on a timer. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1)."""

# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
import os

import pytest
from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until
from test_g_setup_screen import Screen, served, state_say

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)


def ai_answers(world):
    world.ai({"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre"}})


@pytest.mark.parametrize(
    "event", ["window.dispatchEvent(new Event('focus'))", "document.dispatchEvent(new Event('visibilitychange'))"]
)
def test_the_page_asks_what_the_ai_asks_after_the_ai_saves(browser, event):
    with served() as (url, world):
        screen = Screen(browser, url)
        try:
            first = screen.say()
            ai_answers(world)
            reads = len([r for r in screen.requests if r.url.endswith("/api/setup/state")])
            assert screen.say() == first, "the page moved with no event: it must not poll"
            screen.page.evaluate(event)
            assert poll_until(lambda: screen.say() != first, 6, page=screen.page), "the page kept the stale question"
            assert screen.say() == " ".join(state_say(world).split())
            assert len([r for r in screen.requests if r.url.endswith("/api/setup/state")]) > reads
        finally:
            screen.close()


def test_words_being_typed_are_never_replaced_by_a_read(browser):
    with served() as (url, world):
        screen = Screen(browser, url)
        try:
            box = screen.page.locator('#setup input[type="text"], #setup textarea, #setup [role="textbox"]').first
            box.fill("Half typed words")
            ai_answers(world)
            screen.page.evaluate("window.dispatchEvent(new Event('focus'))")
            screen.page.wait_for_timeout(600)
            assert box.input_value() == "Half typed words"
        finally:
            screen.close()
