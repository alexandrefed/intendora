"""A save an AI sends with a field the type does not have is refused and writes nothing: the store holds exactly what it held, no Note from the refused words.

The three refused answers of the owner's-path walk: a date sent to a Step as `target_date`, and `smallest_version` and `cue` sent to a Habit.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_a_refused_save_writes_nothing.py -q -p no:cacheprovider
"""

import pytest
from support_g_world import refusal_of
from support_setup_end import sitting


@pytest.fixture
def made(tmp_path):
    sat = sitting(tmp_path, pillars=2)
    yield sat.world
    sat.world.close()


def pillar_of(world):
    return next(n["id"] for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "pillar")


def count(world):
    return world.store.query("MATCH (n) RETURN count(n) AS n")[0]["n"]


@pytest.mark.parametrize(
    "body",
    [
        {
            "type": "Step",
            "fields": {"title": "Order the new laptop", "target_date": "2026-12-12"},
            "reason": "The old one will not last.",
        },
        {
            "type": "Habit",
            "fields": {
                "title": "Write a few pages",
                "smallest_version": "Write one sentence.",
                "cue": "Before work, with the file open.",
            },
            "reason": "Without the daily pages there is no book.",
        },
    ],
    ids=["a date sent to a Step", "two fields a Habit does not have"],
)
def test_a_refused_save_leaves_the_store_as_it_was(made, body):
    body = {**body, "under": pillar_of(made)}
    before, nodes = made.state(), count(made)
    refusal = refusal_of(made.ai, body)
    assert refusal.rule == "an_unknown_field_is_refused"
    assert "Nothing was saved" in refusal.fix
    assert made.state() == before and count(made) == nodes
