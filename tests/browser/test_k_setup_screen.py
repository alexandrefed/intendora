"""K1 (no Keep), the page's half: check 13 of the no-Keep change. Written by the tester (kt); the page builder never edits it. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run: lockf -k /tmp/intendora-mac-tests.lock env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest -q -p no:cacheprovider tests/browser/test_k_setup_screen.py

Derived (the plan gives the content of the screen, not its hooks): the setup screen `#setup` has no key or word `Keep`, no group (`[data-group]`) and no draft on the grid; it lists what is saved goal by goal, each Habit between its own goal's title and the next goal's title, in the person's own words. The "Make this the main goal" and "Move under another pillar" keys stay (test_g_setup_screen.py). The page asks no `keep_session`.
"""

# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
import re

from support_page_steps import browser  # noqa: F401  (the fixture, by its exact name)
from test_g_setup_screen import Screen, served

STEAM = "Learn to steam-bend wood"
COAST = "Walk the coast path"
SEEDED = {
    "centre": "Pass the bar exam",
    "steam": STEAM,
    "coast": COAST,
    "read": "Read ten pages",
    "scales": "Practise scales",
}


def seed(world):
    centre = world.ai({"type": "Goal", "fields": {"title": SEEDED["centre"], "role": "centre"}})["result"]["node"]["id"]
    steam = world.ai({"type": "Goal", "fields": {"title": STEAM, "role": "pillar"}, "reason": "It rests my mind"})[
        "result"
    ]["node"]["id"]
    coast = world.ai({"type": "Goal", "fields": {"title": COAST, "role": "pillar"}, "reason": "It clears my head"})[
        "result"
    ]["node"]["id"]
    world.ai(
        {"id": "settings", "fields": {"start_goal": steam}}
    )  # GR22: the goal to start with comes before a breakdown
    world.ai({"type": "Habit", "under": steam, "fields": {"title": SEEDED["read"]}})
    world.ai({"type": "Habit", "under": coast, "fields": {"title": SEEDED["scales"]}})
    return centre


def test_13_the_setup_screen_has_no_keep_no_group_no_draft_and_lists_what_is_saved_goal_by_goal(browser):
    with served(seed) as (url, world):
        screen = Screen(browser, url)
        try:
            assert screen.page.get_by_role("button", name=re.compile("Keep")).count() == 0, (
                "a Keep key is on the screen"
            )
            assert screen.page.locator("#setup [data-group]").count() == 0, "a group is on the screen"
            assert screen.page.locator('[role="gridcell"]').filter(has_text="Draft").count() == 0, (
                "a draft is drawn on the grid"
            )
            text = " ".join(screen.page.locator("#setup").inner_text().split())
            assert not re.search(r"\bKeep\b|\bDraft\b|waits for you to", text), text
            for title in (
                v for k, v in SEEDED.items() if k != "centre"
            ):  # the main goal is the grid's middle, not a card
                assert title in text, f"{title!r} is saved and not listed: {text}"
            for goal, habit in (("steam", "read"), ("coast", "scales")):  # each goal's own section lists its own things
                card = " ".join(
                    screen.page.locator("#setup [data-goal-card]")
                    .filter(has=screen.page.get_by_role("heading", name=SEEDED[goal], exact=True))
                    .first.inner_text()
                    .split()
                )
                assert SEEDED[habit] in card, (
                    f"{SEEDED[habit]!r} is not listed under its own goal {SEEDED[goal]!r}: {card}"
                )
                other = "scales" if habit == "read" else "read"
                assert SEEDED[other] not in card, f"{SEEDED[other]!r} is listed under {SEEDED[goal]!r}: {card}"
            assert screen.posts("keep_session") == []
            assert screen.errors == []
        finally:
            screen.close()


def test_13_beside_it_the_persons_own_keys_are_still_on_a_goals_row(browser):
    with served(seed) as (url, world):
        screen = Screen(browser, url)
        try:
            row = screen.page.locator('#setup [data-goal-card="learn-to-steam-bend"]')
            assert row.get_by_role("button", name="Make this the main goal").count() == 1
            habit = screen.page.locator('#setup [data-node="read-ten-pages"]')
            assert habit.get_by_role("button", name="Move under another pillar").count() == 1
        finally:
            screen.close()
