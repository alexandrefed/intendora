"""GR48: the setup says each term in one sentence, once, in front of the first question that uses it; it counts as said only when a save answers that question.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_gr48_terms_said_once.py
"""

import random

import pytest
from support_g_world import Person, answer_next

from intendora.ops import setup_needs

SENTENCES = {key: sentence for key, _where, sentence in setup_needs.TERMS}
PILLAR = SENTENCES["pillar"]
MILESTONE = SENTENCES["milestone"]
QUEST = SENTENCES["quest"]
TEST_OF_DONE = SENTENCES["test_of_done"]


def run_through(world, door, max_calls=300):
    """Answer `next` as `door` until the setup finishes. Returns each question's words, in the order asked, with the id the next read gave it."""
    rng = random.Random(7)
    person = Person(rng, "one_goal")
    asked = []
    for _ in range(max_calls):
        needs = world.needs(door)
        if needs["finished"] or needs["next"] is None:
            return asked
        asked.append(
            " ".join([needs["next"]["say"], *(needs["guide"]["say"] if door == "ai" else [])])
        )  # an AI is handed the sentences beside the question
        answer_next(world, rng, person, door=door)
    raise AssertionError("the setup did not finish")


def count(asked, sentence):
    return sum(say.count(sentence) for say in asked)


@pytest.mark.parametrize("door", ["ai", "page"])
def test_each_term_sentence_comes_once_in_a_whole_setup(world, door):
    asked = run_through(world, door)
    for key in ("pillar", "three_by_three", "step", "habit", "milestone", "test_of_done"):
        assert count(asked, SENTENCES[key]) == 1, (key, count(asked, SENTENCES[key]))
    assert count(asked, QUEST) <= 1


def test_the_pillar_sentence_sits_after_the_parts_title_before_the_why_line(world):
    asked = run_through(world, "page")
    say = next(s for s in asked if PILLAR in s)
    assert say.startswith("A first draft of the pillars around it. " + PILLAR + " "), say


def test_the_kinds_come_with_the_3x3_sentence_before_the_first_breakdown_question(world):
    """W10: a Habit or a Step can be saved at the breakdown's first question, so the three kinds are said there, after the 3x3 that names them."""
    asked = run_through(world, "page")
    say = next(s for s in asked if MILESTONE in s)
    three = SENTENCES["three_by_three"]
    assert three in say
    for key in ("milestone", "step", "habit"):
        assert say.index(three) < say.index(SENTENCES[key])
    assert sum(SENTENCES["milestone"] in s for s in asked) == 1


def test_a_read_never_records_a_term_as_said_and_a_reread_says_it_again(world):
    first = world.needs("ai")["next"]
    world.needs("ai")
    assert not world.state()["settings"].get("terms_said")
    assert world.needs("ai")["next"]["say"] == first["say"]


def test_a_sentence_counts_as_said_when_its_question_is_answered_and_not_before(world):
    rng = random.Random(3)
    person = Person(rng, "one_goal")
    for _ in range(300):
        needs = world.needs("ai")
        if PILLAR in needs["guide"]["say"]:
            assert "pillar" not in (world.state()["settings"].get("terms_said") or [])
            assert PILLAR in world.needs("ai")["guide"]["say"]  # still there until a save goes through
            answer_next(world, rng, person)
            assert "pillar" in world.state()["settings"]["terms_said"]
            assert PILLAR not in world.needs("ai")["guide"]["say"]
            return
        answer_next(world, rng, person)
    raise AssertionError("the pillars part was never asked")


def test_the_test_of_done_line_comes_after_its_answer_and_the_quest_line_after_a_quest_is_saved(world):
    asked = run_through(world, "ai")
    first = next(i for i, s in enumerate(asked) if TEST_OF_DONE in s)
    assert not any("what would someone else see" in s for s in asked[first:] if "Imagine it is done" in s)
    assert "Imagine it is done" in " ".join(asked[:first])


def test_in_a_chat_the_9x9_comes_in_front_of_the_first_question_and_the_page_does_not_repeat_it(world):
    nine = setup_needs.NINE_BY_NINE
    chat = world.needs("ai")
    assert chat["guide"]["say"][0] == nine  # an AI is handed it beside the first question
    assert nine not in chat["next"]["say"]
    assert nine not in world.needs("page")["next"]["say"]
