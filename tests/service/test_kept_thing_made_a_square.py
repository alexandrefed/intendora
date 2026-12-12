"""A kept thing made into a square, whatever short title the AI gave it, is not left behind as a Note too: the Note is matched on the person's own words (`title_original`) as well as on the square's title.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_kept_thing_made_a_square.py -q -p no:cacheprovider
"""

import pytest
from support_setup_end import sitting

PROBLEM = "I still have not answered the accountant about the VAT letter"


@pytest.fixture
def made(tmp_path):
    sat = sitting(tmp_path, pillars=2)
    yield sat.world
    sat.world.close()


def notes(world):
    return [
        r["title"]
        for r in world.store.query("MATCH (n:Note) WHERE NOT (n)-[:ANSWERS]->() RETURN n.title AS title ORDER BY n.id")
    ]


def pillar_of(world):
    return next(n["id"] for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "pillar")


def test_a_kept_thing_made_a_step_with_a_short_title_is_no_longer_a_note(made):
    made.ai({"type": "Note", "fields": {"title": PROBLEM}})
    made.ai(
        {
            "type": "Step",
            "under": pillar_of(made),
            "fields": {"title": "Answer the accountant", "title_original": PROBLEM},
            "reason": "The open letter keeps taking my attention.",
        }
    )
    assert notes(made) == []


def test_a_note_that_only_shares_words_with_a_square_stays(made):
    made.ai({"type": "Note", "fields": {"title": "the staging server keeps failing and I lose an hour every morning"}})
    made.ai(
        {
            "type": "Step",
            "under": pillar_of(made),
            "fields": {"title": "Answer the accountant", "title_original": PROBLEM},
            "reason": "The open letter keeps taking my attention.",
        }
    )
    assert notes(made) == ["the staging server keeps failing and I lose an hour every morning"]
