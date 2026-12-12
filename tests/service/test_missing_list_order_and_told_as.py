"""The list of what is missing follows the script's order and shows the reviews offer only once there is a main goal; rule 16 names the field for the person's own words of the main goal.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_missing_list_order_and_told_as.py -q -p no:cacheprovider
"""

import pytest
from support_g_world import World
from support_setup_end import WEDNESDAY

OFFER = "whether to add the weekly review and the monthly revision"
TIME = "how much time this gets on an ordinary day"


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = WEDNESDAY
    yield made
    made.close()


def missing(world):
    return world.needs("ai")["guide"]["for_you"]["still_missing"]


def test_the_reviews_offer_is_not_listed_before_a_main_goal_exists(world):
    assert OFFER not in missing(world)
    world.ai({"type": "Goal", "fields": {"title": "Row across the lake", "role": "centre"}})
    assert OFFER in missing(world)


def test_the_time_comes_before_the_offer_as_in_the_script(world):
    world.ai({"type": "Goal", "fields": {"title": "Row across the lake", "role": "centre"}})
    listed = missing(world)
    assert listed.index(TIME) < listed.index(OFFER) and listed[-1] == OFFER


def test_rule_16_names_the_field_of_the_persons_own_words():
    from conftest import mod

    rule = next(r for r in mod("content").load_script()["rules"] if r["id"] == 16)["text"]
    assert "told_as" in rule and "In my own words" in rule


def test_notes_that_hold_the_persons_words_answer_that_question_so_it_is_not_asked_again(world):
    first = world.needs("ai")
    assert first["next"]["save"].get("field") != "told_as"
    world.ai(
        {
            "type": "Goal",
            "fields": {
                "title": "Row across the lake",
                "role": "centre",
                "told_as": "I want to cross it in my own boat.",
            },
        }
    )
    assert (world.needs("ai")["next"]["save"] or {}).get("field") != "told_as"
