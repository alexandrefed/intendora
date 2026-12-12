"""A title that is a whole sentence does not double our punctuation where the setup puts it into a question; the stored title is not touched.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_title_in_a_sentence.py -q -p no:cacheprovider
"""

import pytest
from support_g_world import World
from support_setup_end import WEDNESDAY

from conftest import mod

GOAL = "I want to publish my first novel by next spring."


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = WEDNESDAY
    yield made
    made.close()


def test_the_helper_drops_only_the_closing_marks():
    f = mod("ops.setup_needs").title_in_a_sentence
    assert f("Reach 1000 users.") == "Reach 1000 users"
    assert f("Can I reach 1000 users?!") == "Can I reach 1000 users"
    assert f("Row across the lake") == "Row across the lake"
    assert f("...") == "..."


def test_the_reason_question_of_a_pillar_reads_cleanly_with_whole_sentence_titles(world):
    world.ai(
        {
            "type": "Goal",
            "fields": {
                "title": GOAL,
                "role": "centre",
                "told_as": "A book out in the world.",
                "target_date": "2027-04",
                "test_of_done": "The book is published.",
            },
        }
    )
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is", "path_kept_on": "2026-12-09"}})
    world.ai({"type": "Goal", "fields": {"title": "Write every day.", "role": "pillar", "lasting": True}})
    said = " ".join(
        [world.needs("page")["next"]["say"], *world.needs("ai")["guide"].get("say", [])]
    )  # whichever way the question is asked
    assert "How does Write every day help I want to publish my first novel by next spring?" in said, said
    assert ".?" not in said and ". help" not in said
    stored = {n["title"] for n in world.state()["nodes"]}
    assert GOAL in stored and "Write every day." in stored


def test_the_reason_question_of_a_step_reads_cleanly(world):
    centre = world.ai({"type": "Goal", "fields": {"title": GOAL, "role": "centre"}})["result"]["node"]["id"]
    pillar = world.ai(
        {
            "type": "Goal",
            "fields": {"title": "Write every day.", "role": "pillar", "lasting": True},
            "reason": "It is how.",
        }
    )["result"]["node"]["id"]
    assert centre and pillar
    world.ai({"type": "Step", "under": pillar, "fields": {"title": "Open a blank page."}})
    texts = []
    for _ in range(6):
        nxt = world.needs("page")["next"]
        if nxt is None:
            break
        texts.append(nxt["say"])
        if (nxt["save"] or {}).get("field") == "reason":
            break
        break
    assert not any(".?" in t or ". help" in t for t in texts), texts
