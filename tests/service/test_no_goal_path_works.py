"""The path for someone with no goal yet works: the four questions that help find one are posed, one by one, and then the goal is asked again.

Every setup is invented. Questions 1.d1 to 1.d4 are the guide's own; their words are read from the script, never typed. To tell which guide
question `next` poses, the open question's purpose is compared with the question's `why`.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_no_goal_path_works.py -q -p no:cacheprovider
"""

import random

import pytest
from support_g_world import Person, World, answer_next

from conftest import mod

NO_GOAL = "I do not have a goal yet"
DETOUR = ("1.d1", "1.d2", "1.d3", "1.d4")
INVENTED_TEST = "By the end of January, I will have tried an evening class and written down whether I want more of it."


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    yield made
    made.close()


def questions():
    """{id: question} of the guide, as the script holds them."""
    return {
        q["id"]: q
        for part in mod("content").load_script()["sessions"]
        for q in [*part["questions"], *(y for b in part.get("branches") or [] for y in b["questions"])]
    }


def posed(world):
    """The id of the guide question `next` poses, or None when it poses none (or one the guide does not hold)."""
    packet = world.needs("ai")["guide"]["for_you"]["open"]
    if not packet:
        return None
    found = [i for i, q in questions().items() if q.get("why") and q["why"] == packet["purpose"]]
    return found[0] if len(found) == 1 else None


def start_no_goal(world, path="test_becomes_goal", title=NO_GOAL):
    world.ai({"id": "settings", "fields": {"path": path}})
    return world.ai({"type": "Goal", "fields": {"title": title, "role": "centre"}})["result"]["node"]["id"]


def answered_by(world, qid):
    rows = world.store.query(
        "MATCH (n:Note)-[:ANSWERS]->(g:GuideQuestion {key: $k}) RETURN n.title AS title", {"k": qid}
    )
    return [r["title"] for r in rows]


def test_no_goal_answer_then_the_four_questions_in_order(world):
    start_no_goal(world)
    seen, between = [], []
    rng = random.Random(3)
    person = Person(rng, "no_goal")
    for _ in range(30):
        qid = posed(world)
        if qid in DETOUR:
            world.ai({"type": "Note", "fields": {"title": f"An invented answer to {qid}: a quiet evening of carving"}})
            seen.append(qid)
            if len(seen) == 4:
                break
        else:
            between.append(qid)
            answer_next(world, rng, person)
    assert seen == list(DETOUR), f"the detour questions posed were {seen}; other questions posed between: {between}"
    for qid in DETOUR:
        assert answered_by(world, qid), f"no Note answers {qid}"


def test_after_the_four_the_goal_is_asked_again(world):
    centre = start_no_goal(world)
    for qid in DETOUR:
        assert posed(world) == qid, f"expected {qid} to be posed, got {posed(world)}"
        world.ai({"type": "Note", "fields": {"title": f"An invented answer to {qid}: a quiet evening of carving"}})
    nxt = world.needs("ai")["next"]
    assert nxt["save"] == {"id": centre, "field": "title"}, nxt["save"]
    world.ai({"id": centre, "fields": {"title": INVENTED_TEST}})
    after = posed(world)
    assert after not in DETOUR and after != "1.1", f"after the goal was written the question posed is {after}"


def test_must_allow_twins(world, tmp_path):
    start_no_goal(world, title="Row across the lake")  # an ordinary goal on the no-goal path: the detour is not posed
    assert posed(world) not in DETOUR
    other = World.open(tmp_path / "other")
    try:
        start_no_goal(other, path="one_in_the_centre")  # the no-goal words on another path: no detour, and no 1.1 again
        got = posed(other)
        assert got not in DETOUR and got != "1.1", got
    finally:
        other.close()


def test_other_pillars_dont_know_keeps_their_words(tmp_path):
    from support_setup_end import sitting

    made = sitting(tmp_path, pillars=1, stop_at=lambda save: save.get("type") == "Note")
    world = made.world
    assert posed(world) == "4.o1", "the setup never posed the other-pillars question"
    words = "Honestly no idea, nothing comes to mind just now"
    saved = world.ai({"type": "Note", "fields": {"title": words}})
    assert saved["result"]["node"]["id"]
    assert words in answered_by(world, "4.o1")
    assert not [n for n in world.state()["nodes"] if n["type"] == "Note" and n.get("title") == "No other goals"]
    note = questions()["4.o1"]["ai_note"]
    assert "saved as Not yet known" not in note
    assert "never the choice No other goals" in note


def test_said_keys_are_named():
    qs = questions()
    assert "fields.how_often_said" in qs["6.5a"]["ai_note"]
    assert "fields.days_said" in qs["6.5b"]["ai_note"]
