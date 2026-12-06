# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""Walk w53: a goal saved for later (the way the refusal tells the AI to save a new main goal) has a card with "Make this the main goal"; the tap makes it the centre, keeps its own words and asks how each goal helps. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1)."""

import os

import pytest
from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from support_polling import poll_until
from test_g_setup_screen import Screen
from test_main_goal_change_asks_each_goal import goal, served_with

pytestmark = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: INTENDORA_BROWSER=1 only"
)

NEW = "Road half marathon in 1h35"


def test_a_goal_for_later_has_the_key_and_the_tap_keeps_its_words(browser):
    with served_with({"title": NEW, "role": "later", "target_date": "2027-04-18"}) as (url, world):
        page = Screen(browser, url)
        try:
            row = page.page.locator("#setup [data-goal-card]").filter(
                has=page.page.get_by_role("heading", name=f"{NEW} (for later)", exact=True)
            )
            page.tap(row.get_by_role("button", name="Make this the main goal"))
            new = next(n for n in world.state()["nodes"] if n["title"] == NEW)
            assert poll_until(lambda: goal(world, new["id"]).get("role") == "centre", 8)
            assert goal(world, new["id"])["told_as"] == NEW
            asked = world.needs("page")["next"]
            assert asked and f"help {NEW}" in asked["say"], asked
            assert page.errors == []
        finally:
            page.close()
