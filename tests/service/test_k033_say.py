"""GR33 (release 0.3.3): what the AI must say is handed to it by the read, and a list at the breakdown is refused.

The path line is said once, the closing words carry the app's address, a Note that holds several items at a breakdown question is refused, and a pillar never takes a date or a finish line.
"""

import pytest
from support_g_world import World, refusal_of
from test_k032_guide import CENTRE, a_waiting_proposal, at_the_start_question

WAITING = "1 things were proposed earlier and wait in Proposals"
CLOSING = "add it to your home screen"
NO_ADDRESS = "does not know its own address"
AGENTS = "You can connect other agents to Intendora, so they know where you are with your goals"
LIST = "Run every morning\nBook the survey\n- Finish the long run in June"


@pytest.fixture
def world(tmp_path):
    w = World.open(tmp_path / "setup")
    yield w
    w.close()


def centre_with_path(world):
    centre = world.ai({"type": "Goal", "fields": CENTRE})["result"]["node"]["id"]
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
    world.ai({"id": centre, "fields": {"told_as": "My own words"}})


def next_save_body(world):
    """The body that answers the question `next` poses now, as the invented person would."""
    import random

    from support_g_world import Person, body_for

    return body_for(world, Person(random.Random("k034"), "one_goal"), world.needs("ai")["next"]["save"])


def at_the_breakdown(world):
    pillars = at_the_start_question(world)
    first = next(iter(pillars))
    world.ai({"id": "settings", "fields": {"start_goal": first}})
    return first


def test_the_waiting_proposals_line_leads_the_next_question_and_counts_as_said_only_when_an_ai_save_answers_it(world):
    """GR34: the line travels inside the question's own words; no read records it, the save that answers that question does. GR37: the path is a question of its own."""
    centre_with_path(world)
    world.ai({"id": "settings", "fields": {"path_kept_on": "2026-12-07"}})
    pillar = world.ai(
        {"type": "Goal", "fields": {"title": "Endurance", "role": "pillar"}, "reason": "It carries the goal"}
    )
    world.ai({"id": pillar["result"]["node"]["id"], "fields": {"lasting": True}})
    world.ai(next(a for a in world.needs("ai")["next"]["alternatives"] if a["say"] == "No other goals")["save"])
    a_waiting_proposal(world, pillar["result"]["node"]["id"])
    for door in ("page", "ai", "ai"):  # the same words for the page and the AI; no read uses them up
        needs = world.needs(door)
        if door == "page":
            assert needs["next"]["say"].startswith(WAITING), needs["next"]["say"]
        else:  # an AI is handed the line beside the question, in the packet
            assert any(line.startswith(WAITING) for line in needs["guide"]["say"]), needs["guide"]["say"]
            assert WAITING not in needs["next"]["say"]
    assert not world.state()["settings"].get("proposals_offered_on")
    world.page(next_save_body(world))
    assert not world.state()["settings"].get("proposals_offered_on")
    world.ai(next_save_body(world))
    assert world.state()["settings"].get("proposals_offered_on")
    assert not world.needs("ai")["next"]["say"].startswith(WAITING)


def test_a_note_aside_counts_as_the_next_save_that_hands_the_line_on(world):
    centre_with_path(world)
    world.ai({"id": "settings", "fields": {"path_kept_on": "2026-12-07"}})
    pillar = world.ai(
        {"type": "Goal", "fields": {"title": "Endurance", "role": "pillar"}, "reason": "It carries the goal"}
    )
    world.ai({"id": pillar["result"]["node"]["id"], "fields": {"lasting": True}})
    world.ai(next(a for a in world.needs("ai")["next"]["alternatives"] if a["say"] == "No other goals")["save"])
    a_waiting_proposal(world, pillar["result"]["node"]["id"])
    nxt = world.needs("ai")["next"]
    assert nxt["save"].get("type") != "Note", nxt
    world.ai({"type": "Note", "fields": {"title": "a word on the side"}})
    assert world.state()["settings"].get(
        "proposals_offered_on"
    )  # an AI's next save of any kind records what the packet handed it


def test_a_note_holding_several_items_is_refused_at_the_breakdown_and_each_item_saves_on_its_own(world):
    at_the_breakdown(world)
    nxt = world.needs("ai")["next"]
    assert nxt["say"].startswith("One goal, broken down."), nxt
    before = world.count_nodes()
    refused = refusal_of(world.ai, {"type": "Note", "fields": {"title": LIST}})
    assert "Save each on its own" in refused.message and "Habit" in refused.message and "Milestone" in refused.message
    assert world.count_nodes() == before
    world.ai({"type": "Note", "fields": {"title": "Run every morning"}})  # one item is saved


def test_a_list_is_still_one_note_before_the_pillars_exist(world):
    world.ai(
        {
            "type": "Goal",
            "fields": {
                "title": "Finish the Trail",
                "role": "centre",
                "target_date": "2027-09-11",
                "test_of_done": "finish",
            },
        }
    )
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
    saved = world.ai({"type": "Note", "fields": {"title": "Endurance base\nDownhill skills\nStrength"}})
    assert saved["result"]["node"]["type"] == "Note"


def finished_world(tmp_path, address):
    world = World.open(tmp_path / "done")
    world.store.addresses = {"app": address, "connector": None, "graph": str(world.store.path)}
    import random

    from support_g_world import Person, run_to_finished

    run_to_finished(world, random.Random("k033"), Person(random.Random("k033"), "one_goal"))
    return world


@pytest.mark.parametrize("address", ["https://intendora.example.org", None])
def test_the_closing_words_carry_the_app_address_or_say_it_is_unknown_and_the_agents_sentence_once(tmp_path, address):
    world = finished_world(tmp_path, address)
    try:
        start = world.needs("ai")["start"] if world.needs("page")["finished"] else ""
        assert start.count(AGENTS) == 1
        if address:
            assert f"Open {address} on your phone" in start and CLOSING in start
        else:
            assert NO_ADDRESS in start and CLOSING not in start and "http" not in start
        assert world.state()["settings"].get("closing_said_on")
        assert AGENTS in world.needs("ai")["start"]  # a read again the same day keeps the words
        assert AGENTS not in world.needs("ai", now=world.clock.replace(year=world.clock.year + 1))["start"]
    finally:
        world.close()


@pytest.mark.parametrize("address", ["https://intendora.example.org", None])
def test_the_save_that_finishes_the_setup_carries_the_closing_words_and_records_them(tmp_path, address):
    import random

    from support_g_world import Person, answer_next

    world = World.open(tmp_path / "finishing")
    world.store.addresses = {"app": address, "connector": None, "graph": str(world.store.path)}
    rng, person = random.Random("k033-save"), Person(random.Random("k033-save"), "one_goal")
    try:
        carried = []
        for _ in range(300):
            if world.needs("page")["finished"]:
                break
            answered = answer_next(world, rng, person)
            carried.append(answered["out"]["result"].get("start"))
        words = [c for c in carried if c]
        assert len(words) == 1 and carried[-1] == words[0], (
            "only the save that finished the setup carries the words, and it is the last"
        )
        assert AGENTS in words[0]
        assert (f"Open {address} on your phone" in words[0]) if address else (NO_ADDRESS in words[0])
        assert world.state()["settings"].get("closing_said_on")
        assert AGENTS in world.needs("ai")["start"]  # the same day: a read still shows the words
    finally:
        world.close()


def test_the_finishing_save_carries_the_closing_words_whatever_day_the_real_clock_shows(tmp_path):
    """The save's answer is read on the save's own clock: a world dated months before the real now (never the same day, the real day always later) still finishes with the words."""
    import random
    from datetime import datetime

    from support_g_world import TZ, Person, answer_next

    world = World.open(tmp_path / "far-clock")
    world.clock = datetime(2026, 3, 4, 10, 0, tzinfo=TZ)  # a fixed day in the past: the real today is always later
    world.store.addresses = {"app": "https://intendora.example.org", "connector": None, "graph": str(world.store.path)}
    rng, person = random.Random("k033-far"), Person(random.Random("k033-far"), "one_goal")
    try:
        carried = []
        for _ in range(300):
            if world.needs("page")["finished"]:
                break
            carried.append(answer_next(world, rng, person)["out"]["result"].get("start"))
        words = [c for c in carried if c]
        assert len(words) == 1 and carried[-1] == words[0] and AGENTS in words[0], (
            "the finishing save carries the words"
        )
    finally:
        world.close()


def test_a_pillar_never_takes_a_date_or_a_finish_line_and_the_refusal_offers_a_milestone(world):
    first = at_the_breakdown(world)
    for field, value in (("test_of_done", "I am strong"), ("target_date", "2027-05")):
        refused = refusal_of(world.ai, {"id": first, "fields": {field: value}})
        assert "Save that line as a Milestone under the pillar" in str(refused.message) + str(refused.detail)
        assert field not in world.node(first)


def test_a_note_saved_while_the_habits_question_is_asked_answers_it_as_not_yet_known_and_the_setup_finishes(tmp_path):
    """GR34, shaped like w57: the start pillar has its Milestones, the person says nothing repeats, the AI saves that as a Note."""
    import random

    from support_g_world import Person, answer_next

    world = World.open(tmp_path / "nothing-repeats")
    world.store.addresses = {"app": "https://intendora.example.org", "connector": None, "graph": str(world.store.path)}
    rng, person = random.Random("k034"), Person(random.Random("k034"), "one_goal")
    try:
        said = "Nothing repeats for the beta."
        for _ in range(300):
            nxt = world.needs("ai")["next"]
            if any(a["say"] == "Nothing repeated for this goal yet" for a in nxt.get("alternatives") or []):
                break
            answer_next(world, rng, person)
        else:
            raise AssertionError("the habits question was never asked")
        assert not world.state()["settings"].get("setup_complete_on")
        carried = [world.ai({"type": "Note", "fields": {"title": said}})["result"].get("start")]
        assert any(n["title"] == said for n in world.state()["nodes"] if n["type"] == "Note"), "the words are kept"
        goal = next(n for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("habits_asked_on"))
        assert goal["habits_asked_on"]
        for _ in range(300):
            if world.needs("page")["finished"]:
                break
            carried.append(answer_next(world, rng, person)["out"]["result"].get("start"))
        assert world.needs("page")["finished"]
        assert world.state()["settings"].get("setup_complete_on")
        words = [c for c in carried if c]
        assert len(words) == 1 and carried[-1] == words[0] and AGENTS in words[0], (
            "the finishing save carries the closing words"
        )
        assert AGENTS in world.needs("ai")["start"]
    finally:
        world.close()
