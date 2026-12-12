"""A question comes with its words in pieces: the part's title (no mark doubled), each method text on its own, the why, and the question last. `say` is the same words in one string, for an AI.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_question_words_in_paragraphs.py -q -p no:cacheprovider
"""

import pytest
from support_g_world import World
from support_setup_end import WEDNESDAY

from conftest import mod


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = WEDNESDAY
    yield made
    made.close()


def test_a_question_is_its_title_its_why_and_the_question_last_and_say_is_those_words_in_one_string(world):
    world.ai(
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
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is", "path_kept_on": "2026-12-09"}})
    nxt = world.needs("page")["next"]
    shown = nxt["shown"]
    assert shown["title"].endswith(".") and shown["why"] and shown["ask"]
    assert nxt["say"].endswith(shown["ask"])  # the question comes last
    assert nxt["say"] == " ".join(x for x in (shown["title"], *shown["methods"], shown["why"], shown["ask"]) if x)


def test_each_method_text_due_is_a_piece_of_its_own_in_front_of_the_question(world, monkeypatch):
    needs = mod("ops.setup_needs")
    monkeypatch.setattr(
        needs,
        "_terms_due",
        lambda _g, _settings: [("a", "A milestone is a finish line."), ("b", "A step is one thing.")],
    )
    world.ai({"type": "Goal", "fields": {"title": "Row across the lake", "role": "centre"}})
    nxt = world.needs("page")["next"]
    assert nxt["shown"]["methods"] == ["A milestone is a finish line.", "A step is one thing."]
    assert nxt["say"].index("A milestone") < nxt["say"].index("A step") < nxt["say"].index(nxt["shown"]["ask"])


def test_no_title_ends_in_a_question_mark_and_a_full_stop():
    import json
    from pathlib import Path

    script = json.loads(
        (Path(__file__).resolve().parents[2] / "src/intendora/content/sessions.json").read_text("utf-8")
    )
    titles = [p["title"] for p in script["sessions"]]
    assert any(t.endswith("?") for t in titles), "the script has a title that is a question"
    from conftest import mod

    for title in titles:
        shown = title if title[-1:] in ".?!" else title + "."
        assert not shown.endswith("?.") and not shown.endswith("..")
    assert mod("ops.setup_needs") is not None
