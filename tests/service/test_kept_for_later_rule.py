"""Rule 17, kept for later: a problem of today brought up during a question is kept as a Note and the open question stays open; at the pillars each kept thing is listed once; made into a step, the Note is gone; kept, it stays and is not listed again. The rule's words live in the script, in one place.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_kept_for_later_rule.py -q -p no:cacheprovider
"""

import pytest
from support_g_world import World
from support_setup_end import WEDNESDAY

from conftest import mod

PROBLEM = "Reply to the landlord"
SECOND = "My laptop keeps freezing during calls"


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = WEDNESDAY
    made.ai(
        {
            "type": "Goal",
            "fields": {
                "title": "Row across the lake",
                "role": "centre",
                "told_as": "Across.",
                "target_date": "2027-04",
            },
        }
    )
    made.ai({"id": "settings", "fields": {"path": "kept_as_it_is", "path_kept_on": "2026-12-09"}})
    yield made
    made.close()


def notes(world):
    return [r["title"] for r in world.store.query("MATCH (n:Note) RETURN n.title AS title ORDER BY n.id")]


def packet(world):
    return world.needs("ai")["guide"]["for_you"]


def at_the_pillars(world):
    world.ai({"id": "row-across-the-lake", "fields": {"test_of_done": "Someone sees me on the far shore."}})
    assert (world.needs("ai")["next"]["save"] or {}).get("fields", {}).get("role") == "pillar"


def test_the_rule_is_the_scripts_own_words_and_the_packet_carries_them(world):
    rule = next(r for r in mod("content").packaged_script()["rules"] if r["id"] == 17)["text"]
    assert rule.startswith("Kept for later.") and "things to bring back" in rule
    assert packet(world)["kept_for_later"] == rule


def test_a_problem_brought_at_a_question_is_kept_and_the_question_stays_open(world):
    before = world.needs("ai")["next"]["save"]
    world.ai({"type": "Note", "fields": {"title": PROBLEM}})
    assert notes(world) == [PROBLEM]
    assert world.needs("ai")["next"]["save"] == before
    assert packet(world)["kept_to_bring_back"] == []  # not yet at the pillars


def test_at_the_pillars_each_kept_thing_is_listed_once(world):
    world.ai({"type": "Note", "fields": {"title": PROBLEM}})
    at_the_pillars(world)
    assert packet(world)["kept_to_bring_back"] == [PROBLEM]
    world.ai(
        {"type": "Goal", "fields": {"title": "Training", "role": "pillar"}}
    )  # an AI's next save records that the list was handed
    assert packet(world)["kept_to_bring_back"] == []
    assert notes(world) == [PROBLEM]  # kept, it stays


def test_a_kept_thing_made_a_step_is_no_longer_a_note(world):
    world.ai({"type": "Note", "fields": {"title": PROBLEM}})
    at_the_pillars(world)
    world.ai({"type": "Goal", "fields": {"title": "Training", "role": "pillar"}, "reason": "It is how I get there."})
    world.ai({"type": "Step", "under": "training", "fields": {"title": PROBLEM}, "reason": "It frees my head."})
    assert notes(world) == []


def test_a_thing_kept_after_the_first_listing_is_listed_at_the_next_moment_and_only_then(world):
    world.ai({"type": "Note", "fields": {"title": PROBLEM}})
    at_the_pillars(world)
    assert packet(world)["kept_to_bring_back"] == [PROBLEM]
    world.ai({"type": "Goal", "fields": {"title": "Training", "role": "pillar"}})  # the list was handed with this save
    world.ai({"type": "Note", "fields": {"title": SECOND}})  # kept at the pillar's reason question, which no part holds
    assert packet(world)["kept_to_bring_back"] == []
    world.ai({"id": "training", "reason": "It is how I get there."})
    assert packet(world)["kept_to_bring_back"] == [SECOND]
    world.ai({"type": "Goal", "fields": {"title": "Rest", "role": "pillar"}})
    assert packet(world)["kept_to_bring_back"] == []
