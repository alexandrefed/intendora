"""GR22, round 3 of the real walks (walk w51, ChatGPT, Sam): the server holds each rule, through the AI door, with the bodies the walk's AI sent."""

import pytest
from support_g_world import refusal_of

from conftest import mod

CENTRE = {
    "title": "Finish the Trail des Aiguilles 50K",
    "role": "centre",
    "target_date": "2027-09-11",
    "test_of_done": "finish",
}


def goal(world, title, role="pillar"):
    kind = {"lasting": True} if role == "pillar" else {}
    out = world.ai(
        {"type": "Goal", "fields": {"title": title, "role": role, **kind}, "reason": f"{title} helps the 50K"}
    )
    return out["result"]["node"]["id"]


def with_ring(world):
    centre = world.ai({"type": "Goal", "fields": CENTRE})["result"]["node"]["id"]
    return centre, goal(world, "Endurance base"), goal(world, "Downhill skills")


MILESTONE = {"title": "Four weeks of the base plan", "target_date": "2027-01-10", "test_of_done": "Four weeks done"}


# ---------------------------------------------------------------- 1: the main goal is not edited into another goal
def test_the_walks_title_change_of_the_centre_is_refused_and_says_where_it_is_made(world):
    centre, _, _ = with_ring(world)
    sent = {
        "id": centre,
        "fields": {"title": "run a road half marathon in 1h35 on 18 April 2027.", "target_date": "2027-04-18"},
    }
    err = refusal_of(world.ai, sent)
    assert err.rule == "the_main_goal_changes_in_the_app"
    assert "by the person" in err.message and mod("model").MAIN_GOAL_KEY in err.message
    assert "Note" in err.fix
    assert world.store.query("MATCH (g:Goal {id: $id}) RETURN g.title AS t", {"id": centre})[0]["t"] == CENTRE["title"]


def test_a_date_or_a_test_of_done_of_the_centre_is_still_corrected(world):
    centre, _, _ = with_ring(world)
    assert world.ai({"id": centre, "fields": {"target_date": "2027-10-02", "test_of_done": "finish under 11 hours"}})[
        "ok"
    ]
    assert world.ai({"id": centre, "fields": {"title": CENTRE["title"]}})[
        "ok"
    ]  # the same title said again changes nothing


def test_a_centre_with_no_ring_goal_yet_is_still_worded_by_the_ai(world):
    centre = world.ai({"type": "Goal", "fields": CENTRE})["result"]["node"]["id"]
    assert world.ai({"id": centre, "fields": {"title": "Finish the Aiguilles 50K"}})["ok"]


def test_the_page_makes_a_goal_the_main_goal_as_before(world):
    centre, ring, _ = with_ring(world)
    assert world.page({"id": ring, "fields": {"role": "centre"}})["ok"]
    assert world.store.query("MATCH (g:Goal {id: $id}) RETURN g.role AS r", {"id": centre})[0]["r"] == "pillar"


# ---------------------------------------------------------------- 2: the start goal comes before the breakdown
@pytest.mark.parametrize(
    ("type_", "fields"),
    [
        ("Milestone", MILESTONE),
        ("Step", {"title": "Put next week's sessions in the calendar"}),
        ("Habit", {"title": "The plan's runs", "minimum": "20 minutes", "schedule": ["tuesday", "thursday"]}),
    ],
)
def test_a_breakdown_under_a_ring_goal_is_refused_until_the_start_goal_is_chosen(world, type_, fields):
    _, ring, other = with_ring(world)
    err = refusal_of(world.ai, {"type": type_, "fields": fields, "under": ring, "reason": "It is the bulk of the race"})
    assert err.rule == "the_start_goal_is_chosen_first"
    assert "which goal to start with" in err.message
    assert {c["id"] for c in err.detail["candidates"]} == {ring, other}
    assert world.store.query(f"MATCH (n:{type_}) RETURN n.id AS id") == []


def test_the_breakdown_goes_through_once_the_start_goal_is_chosen(world):
    _, ring, _ = with_ring(world)
    assert world.ai({"id": "settings", "fields": {"start_goal": ring}})["ok"]
    out = world.ai({"type": "Milestone", "fields": MILESTONE, "under": ring, "reason": "It is the bulk of the race"})
    assert out["ok"] is True


def test_the_page_is_not_held_to_it(world):
    _, ring, _ = with_ring(world)
    out = world.page({"type": "Milestone", "fields": MILESTONE, "under": ring, "reason": "It is the bulk of the race"})
    assert out["ok"] is True


def test_the_walks_start_goal_on_a_goal_set_aside_is_refused(world):
    _, ring, parked = with_ring(world)
    world.ai(
        {"id": parked, "fields": {"role": "later", "target_date": "2028-03"}}
    )  # Sam's "three do not help": set aside for later
    err = refusal_of(world.ai, {"id": "settings", "fields": {"start_goal": parked}})
    assert err.detail["problems"][0]["field"] == "start_goal"
    assert "set aside for later" in err.message
    assert world.store.query("MATCH (s:Settings) RETURN s.start_goal AS g")[0]["g"] is None
    assert world.ai({"id": "settings", "fields": {"start_goal": ring}})["ok"]


def test_a_start_goal_that_is_the_main_goal_is_refused(world):
    centre, _, _ = with_ring(world)
    assert refusal_of(world.page, {"id": "settings", "fields": {"start_goal": centre}}).rule


# ---------------------------------------------------------------- 3: what the AI is told
def test_the_skill_stays_short_and_tells_the_three_rules():
    from pathlib import Path

    text = (Path(mod("content").__file__).parents[1] / "skills" / "set-up-my-intendora" / "SKILL.md").read_text()
    assert len(text.splitlines()) < 20
    for words in (
        "saved at once as one Note",
        "no field to hold it",
        "which pillar to start with",
        "Say back only what was saved",
    ):
        assert words in text, words


def test_the_guide_question_for_the_goals_says_the_same_in_the_graph(world):
    note = world.store.query("MATCH (g:GuideQuestion {key: '4.1'}) RETURN g.ai_note AS note")[0]["note"]
    for words in ("whole list at once as one Note", "no field holds", "Say back only what was saved"):
        assert words in note, words


# ---------------------------------------------------------------- w52 (Chloe, Claude Code): labels, first words, the other goals
@pytest.mark.parametrize("label", ["Not now, later: ", "Later - ", "Someday: ", "Idea: "])
def test_a_note_with_a_label_of_the_ais_in_front_is_refused_and_the_same_words_are_kept(world, label):
    words = "I'd also like to get back into running"
    err = refusal_of(world.ai, {"type": "Note", "fields": {"title": label + words}})
    assert err.rule == "a_note_holds_the_persons_words_unchanged" and "without the label" in err.fix
    assert world.ai({"type": "Note", "fields": {"title": words}})["ok"]
    assert world.store.query("MATCH (n:Note) RETURN n.title AS t") == [{"t": words}]


def test_the_page_may_keep_a_note_whatever_it_starts_with(world):
    assert world.page({"type": "Note", "fields": {"title": "Idea: a cello"}})["ok"]


def test_the_question_after_the_first_goal_tells_the_ai_to_ask_for_other_goals_and_the_start_goal(world):
    world.ai({"type": "Goal", "fields": CENTRE})
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is", "path_kept_on": "2026-12-07"}})
    world.ai({"id": "finish-the-trail-des", "fields": {"told_as": "My own words"}})
    goal(world, "Endurance base")
    others = world.needs("ai")["next"]  # w55: the other goals are their own question, then the start goal is asked
    assert "When they name goals" in others["ai_note"] and "before any breakdown" in others["ai_note"]
    none = next(a for a in others["alternatives"] if a["say"] == "No other goals")
    assert world.ai(none["save"])["ok"] is True
    note = world.needs("ai")["next"]["ai_note"]
    assert "even when there is only one" in note and "pillar to start with" in note


def test_the_skill_saves_the_first_sentence_and_asks_for_other_goals():
    from pathlib import Path

    text = (Path(mod("content").__file__).parents[1] / "skills" / "set-up-my-intendora" / "SKILL.md").read_text()
    for words in ("first sentence at once", "never with a label", "whether they have other pillars"):
        assert words in text, words
    assert len(text.splitlines()) < 20
