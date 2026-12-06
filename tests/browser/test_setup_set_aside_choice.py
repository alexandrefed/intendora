# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""R1 of the first walk round, the page's half: a typed question that carries `alternatives` (R1's set-aside, R3's start with another goal), such as "It doesn't: set it aside for later" draws the text field and a key of its own for that choice, and the key sends the alternative's own save (role later), never the choice as a reason. The server's state is replaced by the shape g3 serves. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1)."""

import json
import os

import pytest
from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until
from test_g_setup_screen import Screen, seed_two_goals, served

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)

CHOICE = "It doesn't: set it aside for later"
NEXT = {
    "say": "How does Learn to steam-bend wood help Pass the bar exam? If it does not, it can be set aside for later.",
    "good_enough": "",
    "save": {"id": "learn-to-steam-bend-wood", "field": "reason"},
    "choices": [CHOICE],
    "alternatives": [
        {"say": CHOICE, "save": {"id": "learn-to-steam-bend-wood", "fields": {"role": "later"}}},
        {"say": "Start with Walk the coast path instead", "save": {"id": "walk-the-coast-path", "rank": 0}},
    ],
    "kind": "text",
    "not_yet_known": False,
}


def with_that_next(route):
    state = route.fetch().json()
    state["next"] = NEXT
    route.fulfill(status=200, content_type="application/json", body=json.dumps(state))


def test_a_typed_question_with_a_set_aside_choice_has_the_field_and_a_key_for_the_choice(browser):
    with served(seed_two_goals) as (url, _world):
        screen = Screen(browser, url)
        try:
            screen.page.route("**/api/setup/state*", with_that_next)
            screen.page.reload(wait_until="load")
            screen.open_questions()  # a saved goal is on the grid, so the full screen opens from the Menu (the Home card is drawn from the day)
            screen.page.wait_for_selector("#setup [data-say]")
            assert screen.page.get_by_role("textbox", name=NEXT["say"]).count() == 1, "the typed answer is still there"
            choice = screen.page.get_by_role("button", name=CHOICE, exact=True)
            assert choice.count() == 1
            screen.tap(choice)
            assert poll_until(lambda: len(screen.posts("save")) >= 1, 6, page=screen.page)
            sent = json.loads(screen.posts("save")[-1].post_data)
            assert sent["id"] == "learn-to-steam-bend-wood" and sent["fields"] == {"role": "later"}, sent
            assert "reason" not in sent, sent  # the choice is never stored as the reason the goal helps
            other = screen.page.get_by_role("button", name="Start with Walk the coast path instead", exact=True)
            assert other.count() == 1  # one key per entry
            screen.tap(other)
            assert poll_until(lambda: len(screen.posts("save")) >= 2, 6, page=screen.page)
            second = json.loads(screen.posts("save")[-1].post_data)
            assert second["id"] == "walk-the-coast-path" and second["rank"] == 0, second
            assert screen.errors == []
        finally:
            screen.close()
