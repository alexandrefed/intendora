"""Protect what waits (excellence brief 3, Part A, decision 0015; setup script 2.0.6). Written by the lead.

A goal created from a 4.2 pick given as a title (the foundations most goals depend on, or the person's own words for one) is marked
`foundation: true` at the ring's Keep; a part of the goal named at 4.1 is not. At the first weekly review, right after 4.8, 4.8b asks of each
waiting goal that is a foundation or `ongoing` (4.4) and has no `parked_floor` yet: `What is the least you will still keep up for [goal] while it
waits? Nothing is a fine answer.` Keep stores the words as `parked_floor` on the Goal: a text, never a Habit, never a square; `Not yet known` stores
nothing. The guide's sections 5 and 8 say so, and 6.5b's ai_note asks once for a rest day when every Habit is set for every day. The words are a
draft for his veto. Showing the line at the weekly review's `Still parked?` is Part B (after 11 Dec, as the brief says).
"""

import pytest
from support_keep_session import inner, keep
from support_keepv2 import PEOPLE, SAILS, SAND, Sitting, goal, save, seeded
from support_setup_drafts_and_tools import MARK, body
from support_setup_position import at, kept, loaded, pos, put, read

from intendora import content

ASK = "What is the least you will still keep up for [goal] while it waits? Nothing is a fine answer."


def question(qid):
    for part in content.load_script()["sessions"]:
        for q in part["questions"]:
            if q["id"] == qid:
                return part, q
    raise AssertionError(qid)


def test_4_8b_follows_4_8_in_what_waits_and_keeps_parked_floor_on_the_goal():
    part, q = question("4.8b")
    assert part["id"] == "what-waits"  # must-match
    ids = [x["id"] for x in part["questions"]]
    assert ids.index("4.8b") == ids.index("4.8") + 1
    assert q["text"] == ASK and q["kind"] == "text" and q["accepts_not_yet_known"] is True
    assert q["stores"] == "parked_floor" and q["for_each"] == "parked_foundation_or_ongoing_goal"
    assert q["keep_writes"] == [{"writes": "property", "on": "related Goal", "field": "parked_floor"}]
    assert tuple(map(int, content.load_script()["version"].split("."))) >= (2, 0, 6)
    assert content.check_script(content.load_script()) == []


def test_the_guide_says_the_least_kept_up_and_the_planned_rest_day():
    text = "\n".join(content.guide_sections().values())
    assert "also ask the least they will still keep up while it waits" in text
    assert "**A rest day is planned.**" in text
    assert "Which day, or part of a day, will have none of these?" in question("6.5b")[1]["ai_note"]


def test_the_ring_marks_the_goals_made_from_a_4_2_title_as_foundations_and_not_the_parts_of_the_goal(tmp_path):
    s = Sitting(tmp_path / "real")
    try:
        s.through("ring")
        assert goal(s.store, s.ids["new:4.2.1"]).get("foundation") is True  # must-match: relationships and community
        assert not goal(s.store, s.ids["new:4.1.1"]).get("foundation")  # the hull, a part named at 4.1
    finally:
        s.close()


@pytest.fixture
def store(tmp_path):
    s = loaded(tmp_path)
    yield s
    s.close()


def answer_4_8(store):
    kept(store, "centre", "ring")
    put(store, "4.8", "g-park", "every dry weekend goes on the planks first.", part="what-waits")


@pytest.mark.parametrize("mark", ["foundation", "ongoing"])
def test_4_8b_is_asked_of_a_waiting_foundation_or_ongoing_goal(store, mark):
    store.query(f"MATCH (n:Node {{id: 'g-park'}}) SET n.{mark} = true RETURN n.id AS id")
    answer_4_8(store)
    r = read(store, session="what-waits")
    assert at(r["position"]) == ("4.8b", "g-park") and r["placeholders"]["goal"] == "g-park"  # must-match
    put(store, "4.8b", "g-park", "one sweep a week.", part="what-waits")
    assert pos(store, session="what-waits")["question_id"] is None


def test_4_8b_is_not_asked_of_another_waiting_goal_nor_of_one_that_has_its_line(store):
    answer_4_8(store)
    assert pos(store, session="what-waits")["question_id"] is None  # neither a foundation nor ongoing
    store.query("MATCH (n:Node {id: 'g-park'}) SET n.foundation = true, n.parked_floor = 'one sweep' RETURN n.id AS id")
    assert pos(store, session="what-waits")["question_id"] is None  # already has its line


@pytest.fixture
def start(tmp_path):
    store, who = seeded(tmp_path / "start", "start")
    yield store, who
    store.close()


def test_keep_stores_parked_floor_and_not_yet_known_stores_nothing(start):
    store, who = start
    store.query(
        "MATCH (n:Node) WHERE n.id IN [$a, $b] SET n.foundation = true RETURN n.id AS id", {"a": PEOPLE, "b": SAND}
    )
    store.query("MATCH (n:Node {id: $c}) SET n.ongoing = true RETURN n.id AS id", {"c": SAILS})
    for gid in (PEOPLE, SAND, SAILS):
        save(store, body("4.8", "the hull comes first.", item=gid), who)
    save(store, body("4.8b", "a call every Sunday.", item=PEOPLE), who)
    save(store, body("4.8b", "Nothing.", item=SAILS), who)
    save(store, body("4.8b", MARK, item=SAND), who)
    inner(keep(store, "what-waits"))
    assert goal(store, PEOPLE)["parked_floor"] == "a call every Sunday."  # must-match
    assert goal(store, SAILS)["parked_floor"] == "Nothing."  # "nothing" is an answer, kept as said
    assert not goal(store, SAND).get("parked_floor")
    assert goal(store, PEOPLE).get("live") is False  # the goal stays parked: no Habit, no square change
    assert not store.query("MATCH (h:Habit {title: 'a call every Sunday.'}) RETURN h.id AS id")
