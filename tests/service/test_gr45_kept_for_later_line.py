"""GR45 (release 0.3.4): a Note the AI keeps for later, because the person asked a tactical question during the setup, is answered by a save that hands the AI the line to say, in front of the next question; the line counts as said when the next question is answered.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_gr45_kept_for_later_line.py

Shaped like walk W2: ChatGPT answered the menu and the price, from a web search, while saving both as Notes.
"""

import random

from support_g_world import Person, body_for, run_to_finished

LINE = "I've kept that for after your setup; it's in your notes. Back to your goal:"
CENTRE = {"type": "Goal", "fields": {"title": "Open a food stall", "role": "centre"}}
TACTICAL = {"type": "Note", "fields": {"title": "What should be on the menu, and what price?"}}


def started(world):
    centre = world.ai(CENTRE)["result"]["node"]["id"]
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
    world.ai({"id": centre, "fields": {"told_as": "I want to open a stall"}})
    return centre


def the_question(world):
    return world.needs("ai")["next"]


def test_1_the_save_of_the_note_answers_with_the_line_in_front_of_the_next_question(world):
    started(world)
    out = world.ai(TACTICAL)
    assert out["ok"] is True, out
    assert out["result"]["guide"]["say"][0] == LINE  # an AI is handed the line beside the question, in the packet
    assert LINE not in out["result"]["next"]["say"] and out["result"]["next"]["say"]


def test_2_a_read_carries_the_same_line_and_records_nothing(world):
    started(world)
    world.ai(TACTICAL)
    for door in ("ai", "ai", "page"):
        read = world.needs(door)
        if door == "ai":
            assert read["guide"]["say"][0] == LINE
        else:
            assert read["next"]["say"].startswith(LINE)
    assert world.state()["settings"].get("kept_for_later_note")


def test_3_it_counts_as_said_when_the_next_question_is_answered_and_is_not_said_twice(world):
    started(world)
    world.ai(TACTICAL)
    answer = body_for(world, Person(random.Random("gr45"), "one_goal"), the_question(world)["save"])
    out = world.ai(answer)
    assert out["ok"] is True, out
    after = out["result"].get("next")
    assert after is None or not after["say"].startswith(LINE)
    assert not world.state()["settings"].get("kept_for_later_note")
    asked = the_question(world)
    assert asked is None or LINE not in asked["say"]


def test_4_a_second_note_before_the_answer_keeps_one_line_not_two(world):
    started(world)
    world.ai(TACTICAL)
    out = world.ai({"type": "Note", "fields": {"title": "Where to buy cheap pans?"}})
    assert out["result"]["guide"]["say"].count(LINE) == 1


def test_5_the_page_keeps_no_line_for_a_note_it_saves(world):
    started(world)
    world.page(TACTICAL)
    asked = the_question(world)
    assert asked is None or LINE not in asked["say"]


def test_6_after_the_setup_a_note_hands_no_line(world):
    rng = random.Random(3)
    run_to_finished(world, rng, Person(rng, "one_goal"))
    out = world.ai(TACTICAL)
    assert out["ok"] is True, out
    assert LINE not in str(out["result"].get("next"))
    assert not world.state()["settings"].get("kept_for_later_note")
