# ruff: noqa: F811  (the fixtures `service` and `pages` are used by name)
"""The sentence at the left of the board does not double the closing mark of a main goal written as a whole sentence, and a goal in the first person follows a colon. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_home_sentence_page.py -q -p no:cacheprovider
"""

from pathlib import Path

import pytest
from support_g_world import World
from support_setup_app import BROWSER, DESKTOP, NOW_MON, pages, service  # noqa: F401

pytestmark = [pytest.mark.browser, BROWSER]


def with_goal(title):
    def build(folder):
        world = World.open(Path(folder))
        world.ai(
            {
                "type": "Goal",
                "fields": {"title": title, "role": "centre", "target_date": "2027-04", "test_of_done": "Done."},
            }
        )
        world.ai(
            {
                "type": "Goal",
                "fields": {"title": "Writing", "role": "pillar", "lasting": True},
                "reason": "It is the way.",
            }
        )
        return world.store

    return build


@pytest.mark.parametrize(
    "size", [pytest.param(DESKTOP, id="desktop")]
)  # the sentence stands in the left column, which a phone does not draw
@pytest.mark.parametrize(
    ("title", "said"),
    [
        (
            "I want to publish my first novel by next spring.",
            "Your main goal: I want to publish my first novel by next spring, by April 2027.",
        ),
        ("Reach 1000 users.", "Your main goal is Reach 1000 users by April 2027."),
        ("Row across the lake", "Your main goal is Row across the lake by April 2027."),
    ],
)
def test_the_sentence_names_the_main_goal_without_doubling_its_closing_mark(service, pages, size, title, said):
    url, _store, _ = service(with_goal(title), now=NOW_MON)
    p = pages(url, size=size)
    assert said + " One pillar holds it up" in p.page.locator("body").inner_text().replace("\n", " ")
