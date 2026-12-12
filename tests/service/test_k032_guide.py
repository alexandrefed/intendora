"""GR32 part 2 (release 0.3.2): the guide for pillars, the path chosen for the person, the setup is for clarity, and the three faults of the first ChatGPT setup.

Each check reads what the AI and the page read: the packaged guide, the setup read, the skill and the `propose` tool's description.
"""

import json
import random
import re
from pathlib import Path

import pytest
from support_g_world import Person, World, answer_next, run_to_finished

from conftest import mod

CENTRE = {
    "title": "Finish the Trail des Aiguilles 50K",
    "role": "centre",
    "target_date": "2027-09-11",
    "test_of_done": "finish",
}
CONTENT = Path(mod("content").__file__).parent
CLARITY = "This setup is for clarity: the main goal, its pillars and a few blocks properly built."
SAY_NEXT = "Say this next, in these words:"
LATER_NOTE = "A task the person raises is saved where it belongs, as a step in its block or as a note in their words."
WAITING = "things were proposed earlier and wait in Proposals, where neither the setup nor the grid shows them."


def script():
    return json.loads((CONTENT / "sessions.json").read_text(encoding="utf-8"))


def questions_of(doc):
    return {q["id"]: q for part in doc["sessions"] for q in part["questions"]}


@pytest.fixture
def world(tmp_path):
    w = World.open(tmp_path / "setup")
    yield w
    w.close()


def goal(world, title):
    out = world.ai(
        {
            "type": "Goal",
            "fields": {"title": title, "role": "pillar", "lasting": True},
            "reason": f"{title} helps the 50K",
        }
    )
    return out["result"]["node"]["id"]


def at_the_start_question(world):
    """The centre, its path and words, two pillars with their reasons and the answer that there are no others: the next question is 4.7."""
    centre = world.ai({"type": "Goal", "fields": CENTRE})["result"]["node"]["id"]
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is", "path_kept_on": "2026-12-07"}})
    world.ai({"id": centre, "fields": {"told_as": "My own words"}})
    pillars = {goal(world, "Endurance base"): "Endurance base", goal(world, "Downhill skills"): "Downhill skills"}
    none = next(a for a in world.needs("ai")["next"]["alternatives"] if a["say"] == "No other goals")
    world.ai(none["save"])
    return pillars


def a_waiting_proposal(world, parent):
    body = {
        "parent_id": parent,
        "position": 4,
        "type": "Step",
        "title": "Book the survey",
        "reason": "It must be done.",
    }
    return mod("ops.proposals").propose(world.store, body, **{k: v for k, v in world.who("ai").items()})


# ---------------------------------------------------------------- the guide holds nothing a pillar cannot have
@pytest.mark.parametrize("path", ["no_goal", "many_goals", "one_goal", "direction"])
def test_no_question_of_any_walk_asks_a_pillar_for_a_date_or_a_lasting_pillar_for_a_test_of_done(tmp_path, path):
    world = World.open(tmp_path / f"walk-{path}")
    rng, person = random.Random(f"k032-{path}"), Person(random.Random(f"k032-{path}"), path)
    asked = []
    for _ in range(300):
        needs = world.needs("ai")
        if needs["finished"] or needs["next"] is None:
            break
        asked.append(needs["next"]["save"])
        answer_next(world, rng, person)
    nodes = world.state()["nodes"]
    pillars = {n["id"] for n in nodes if n["type"] == "Goal" and n.get("role") == "pillar"}
    world.close()
    assert pillars, "the walk made no pillar, so it shows nothing"
    finishing = {n["id"] for n in nodes if n.get("lasting") is False}
    wrong = [
        s
        for s in asked
        if s.get("id") in pillars
        and (s.get("field") == "target_date" or s.get("field") == "test_of_done" and s["id"] not in finishing)
    ]
    assert wrong == []


def test_the_guide_has_no_part_after_this_goal_and_no_question_4_4():
    doc = script()
    assert "after-this-goal" not in {p["id"] for p in doc["sessions"]}
    assert "4.4" not in questions_of(doc) and "5.5" not in questions_of(doc)
    assert "scope.ongoing" not in (CONTENT / "sessions.json").read_text(encoding="utf-8")
    assert not [i for i in ("5.3", "5.6", "5.r") if questions_of(doc)[i].get("text_variants")]


def test_the_part_start_asks_4_7_and_fills_the_goal_to_start_with(world):
    pillars = at_the_start_question(world)
    nxt = world.needs("ai")["next"]
    assert nxt["save"] == {"id": "settings", "field": "start_goal"}
    assert set(nxt["choices"]) == set(pillars.values())
    keys = {a["say"]: a["save"] for a in nxt["alternatives"]}
    assert keys == {f"Start with {t}": {"id": "settings", "fields": {"start_goal": i}} for i, t in pillars.items()}
    q = questions_of(script())["4.7"]
    assert (q["entity"], q["fills_type"], q["fills_field"], q["required"]) == (
        "settings",
        "Settings",
        "start_goal",
        True,
    )


def test_the_goal_to_start_with_ends_the_question_and_the_next_one_follows(world):
    pillars = at_the_start_question(world)
    first = next(iter(pillars))
    world.ai({"id": "settings", "fields": {"start_goal": first}})
    assert world.needs("ai")["next"]["save"] != {"id": "settings", "field": "start_goal"}


# ---------------------------------------------------------------- the path is chosen for the person
def test_1p_is_said_not_asked_and_the_ai_picks_and_saves(world):
    q = questions_of(script())["1.p"]
    assert not q["text"].endswith("?")
    assert "Do not ask them to choose" in q["ai_note"] and "save it at once" in q["ai_note"]
    world.ai({"type": "Goal", "fields": CENTRE})
    for _ in range(10):  # the centre's own words may come first
        nxt = world.needs("ai")["next"]
        if nxt["save"].get("field") == "path":
            break
        answer_next(world, random.Random(1), Person(random.Random(1), "one_goal"))
    assert nxt["save"].get("field") == "path"
    assert not nxt["say"].endswith("?")
    assert not nxt.get("choices")


# ---------------------------------------------------------------- the setup is for clarity
def test_the_read_says_what_the_setup_is_for_while_the_first_sitting_is_open(world):
    world.ai({"type": "Goal", "fields": CENTRE})
    open_ = world.needs("ai")
    assert open_["left"] and CLARITY in open_["start"] and LATER_NOTE in open_["start"]
    assert "never proposed" in open_["start"]
    assert (
        mod("ops.setup_needs").FREE_LINE in open_["start"] and SAY_NEXT not in open_["start"]
    )  # an AI is handed the stance, not a script
    assert world.needs("page")["start"].count(SAY_NEXT) == 1


def test_the_read_after_a_finished_first_sitting_has_no_clarity_line(tmp_path):
    finished = World.open(tmp_path / "finished")
    run_to_finished(finished, random.Random(7), Person(random.Random(7), "one_goal"))
    after = finished.needs("ai")
    finished.close()
    assert after["finished"] and CLARITY not in after.get("start", "") and WAITING not in after.get("start", "")


def test_the_skill_holds_the_clarity_rule_and_no_longer_says_you_propose_and_help():
    text = (CONTENT.parent / "skills" / "set-up-my-intendora" / "SKILL.md").read_text(encoding="utf-8")
    assert "The setup is for clarity, not for solving tasks." in text
    assert "you propose and help" not in text
    assert "read_setup" in text[:700] and "confirm" in text


def test_the_block_part_no_longer_says_an_ai_helps_most_here():
    block = next(p for p in script()["sessions"] if p["id"] == "block")
    assert "helps most" not in block["ai_may"] and "confirmed one at a time" not in block["ai_may"]


# ---------------------------------------------------------------- the three faults of the first chat
def test_5_1_tells_the_ai_each_thing_is_saved_as_what_it_is_one_by_one_a_repeated_one_as_a_habit(world):
    first = "then you save each thing on its own, in their words, never several in one note."  # 2.2.8 (his brainstorm change): the list may come in freely, the saves stay one each
    kinds = "something repeated (a morning run) is a Habit; one action of a few minutes is a Step; a short series with a result is a Quest; a checkable finish line with a date is a Milestone"
    assert first in questions_of(script())["5.1"]["ai_note"] and kinds in questions_of(script())["5.1"]["ai_note"]
    stored = world.store.query("MATCH (q:GuideQuestion {key: '5.1'}) RETURN q.ai_note AS note")
    assert not stored or first in stored[0]["note"]


def test_a_mixed_list_is_saved_as_habits_for_what_repeats_and_milestones_for_the_rest(world):
    """GR32: a saved item never changes type, so the AI saves each as what it is; a Habit hangs under its pillar (GR24)."""
    pillar = next(iter(at_the_start_question(world)))
    world.ai({"id": "settings", "fields": {"start_goal": pillar}})
    for body in (
        {"type": "Habit", "under": pillar, "reason": "It helps", "fields": {"title": "Morning routine"}},
        {
            "type": "Milestone",
            "under": pillar,
            "reason": "It helps",
            "fields": {"title": "Run a first 20K", "target_date": "2027-03"},
        },
        {"type": "Habit", "under": pillar, "reason": "It helps", "fields": {"title": "Long run every Sunday"}},
    ):
        assert world.ai(body)["ok"]
    kinds = {
        n["title"]: n["type"]
        for n in world.state()["nodes"]
        if n.get("title") in {"Morning routine", "Run a first 20K", "Long run every Sunday"}
    }
    assert kinds == {"Morning routine": "Habit", "Run a first 20K": "Milestone", "Long run every Sunday": "Habit"}
    under = {
        r["t"]: r["p"]
        for r in world.store.query(
            "MATCH (n)-[l:SUPPORTS]->(p:Goal) WHERE l.ended_at IS NULL AND n.title IS NOT NULL RETURN n.title AS t, p.id AS p"
        )
    }
    assert under["Morning routine"] == under["Run a first 20K"] == under["Long run every Sunday"] == pillar


def test_the_propose_tool_says_what_the_person_agreed_to_is_saved_and_never_proposed():
    tool = next(t for t in mod("mcp.proposal_tools").TOOLS if t.name == "propose")
    said = "During the setup, what the person has said yes to is saved with save at once, never proposed; a later milestone is saved after the one before it."
    assert said in tool.run.__doc__


def test_a_waiting_proposal_is_offered_back_while_the_first_sitting_is_open(world):
    pillars = at_the_start_question(world)
    assert WAITING not in world.needs("ai").get("start", "")
    a_waiting_proposal(world, next(iter(pillars)))
    read = world.needs("ai")
    said = " ".join(read["guide"]["say"])
    assert (
        f"1 {WAITING}" in said
        and "Read the waiting proposals" in said
        and "read_proposals" not in said
        and "save with save what the person says yes to" in said
    )


def test_the_waiting_line_leads_the_next_question_and_counts_as_said_when_an_ai_save_answers_it(world):
    """GR34: the waiting proposals are offered back once, inside the next question's words; no read records it, the AI save that answers that question does."""
    pillars = at_the_start_question(world)
    a_waiting_proposal(world, next(iter(pillars)))
    for door in ("page", "page", "ai", "ai"):
        read = world.needs(door)
        if door == "page":
            assert read["next"]["say"].startswith("1 " + WAITING.split(",")[0]), read["next"]["say"]
        else:  # an AI is handed it beside the question, in the packet
            assert any(line.startswith("1 " + WAITING.split(",")[0]) for line in read["guide"]["say"])
    assert not world.state()["settings"].get("proposals_offered_on")
    answer_next(world, random.Random(1), Person(random.Random(1), "one_goal"))
    assert world.state()["settings"].get("proposals_offered_on")
    assert WAITING not in world.needs("ai")["next"]["say"] and WAITING not in world.needs("page").get("start", "")


def test_a_saved_node_with_the_title_and_parent_of_a_waiting_proposal_closes_it_as_confirmed(world):
    pillars = at_the_start_question(world)
    parent = next(iter(pillars))
    other = list(pillars)[1]
    a_waiting_proposal(world, parent)
    world.ai({"id": "settings", "fields": {"start_goal": parent}})
    waiting = lambda: [  # noqa: E731
        r["props"]["status"] for r in world.store.query("MATCH (p:Proposal) RETURN properties(p) AS props")
    ]
    assert waiting() == ["waiting"]
    world.ai({"type": "Step", "under": other, "fields": {"title": "Book the survey"}})  # the same title elsewhere
    assert waiting() == ["waiting"]
    out = world.ai({"type": "Step", "under": parent, "fields": {"title": "Book the survey"}})
    assert out["ok"], out
    assert waiting() == ["confirmed"]


def test_no_waiting_line_once_the_first_sitting_is_finished(tmp_path):
    finished = World.open(tmp_path / "finished-with-a-proposal")
    run_to_finished(finished, random.Random(11), Person(random.Random(11), "one_goal"))
    pillar = next(n["id"] for n in finished.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "pillar")
    a_waiting_proposal(finished, pillar)
    after = finished.needs("ai")
    finished.close()
    assert after["finished"] and WAITING not in after.get("start", "")


# ---------------------------------------------------------------- the words the guide points at
def test_every_how_anchor_of_the_script_names_a_heading_of_the_guide():
    headings = {
        re.sub(r"[^a-z0-9]+", "-", h.lower()).strip("-")
        for h in re.findall(r"^## \d+\. (.+)$", (CONTENT / "guide.md").read_text(encoding="utf-8"), re.M)
    }
    assert "the-pillars-around-the-centre" in headings
    assert "the-goals-around-the-centre" not in headings
    headings = set(mod("content").guide_sections())
    anchors = {a.split("#")[0] for q in questions_of(script()).values() for a in q.get("how", [])}
    anchors |= {s for p in script()["sessions"] for s in p.get("method", [])}
    assert anchors - headings == set()
