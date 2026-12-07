"""GR32, corrected by GR37: a pillar is a Goal whose role is `pillar`. A lasting pillar (the kind of every pillar here, `lasting` absent) is never reached: no test of done, no date, no successor, never ready, never confirmed. The finishing kind is pinned in test_k033a_pillar_kinds_and_milestone_square.py.

Each refusal sits beside the allowed twin that shows the refusal is not a blanket one.
"""

import pytest
from support_edit_node_link import version_of
from support_g_world import World, refusal_of
from support_record_and_patch import NOW_MON, day_body, new_key, nodes_of

from conftest import mod

PILLAR_LINE = "A lasting pillar has no test of done or date"
GRID = {
    "format": "intendora-grid/1",
    "settings": {
        "time_zone": "Europe/Paris",
        "day_start": "04:00",
        "daily_time": None,
        "worst_day": [],
        "review_weekday": "sunday",
        "grid_time_and_place": None,
        "morning_sentence": None,
    },
    "nodes": [
        {
            "id": "g-main",
            "type": "Goal",
            "title": "Run a mountain race",
            "centre": True,
            "test_of_done": "I finish the race.",
            "target_date": "2027-09-01",
        },
        {"id": "g-legs", "type": "Goal", "title": "Strong legs"},
        {
            "id": "m-hills",
            "type": "Milestone",
            "title": "Climb a hill",
            "test_of_done": "I climb it without stopping.",
            "target_date": "2027-03-01",
        },
    ],
    "links": [
        {"type": "SUPPORTS", "from": "g-legs", "to": "g-main", "reason": "Legs carry me up.", "position": 1},
        {"type": "SUPPORTS", "from": "m-hills", "to": "g-legs", "reason": "It tests them.", "position": 1},
    ],
}


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(s, GRID)
    yield s
    s.close()


@pytest.fixture
def world(tmp_path):
    w = World.open(tmp_path / "setup")
    out = w.ai(
        {
            "type": "Goal",
            "fields": {
                "title": "Pass the bar exam",
                "role": "centre",
                "test_of_done": "I am sworn in",
                "target_date": "2027-06",
            },
        }
    )
    w.centre_id = out["result"]["node"]["id"]
    yield w
    w.close()


def person(fn, store, body):
    return fn(store, {**body, "idempotency_key": new_key()}, actor="person", via="web", now=NOW_MON)


def made_a_pillar(world, title="Revising", reason="It is what the exam tests."):
    out = world.ai({"type": "Goal", "fields": {"title": title, "role": "pillar"}, "reason": reason})
    assert out["ok"] is True, out
    return out["result"]["node"]["id"]


def test_a_goal_saved_around_the_centre_has_role_pillar_and_ring_is_no_role(world):
    pillar = made_a_pillar(world)
    assert world.node(pillar)["role"] == "pillar"
    assert refusal_of(world.ai, {"type": "Goal", "fields": {"title": "Old way", "role": "ring"}, "reason": "x"})


def test_confirming_a_pillar_is_refused_and_confirming_its_milestone_is_not(store):
    refused = refusal_of(person, mod("ops.confirm").confirm_achieved, store, {"node_id": "g-legs", "outcome": "yes"})
    assert refused.rule == "a_pillar_is_never_confirmed"
    assert person(mod("ops.confirm").confirm_achieved, store, {"node_id": "m-hills", "outcome": "yes"})["ok"] is True


def test_adding_what_comes_after_a_pillar_is_refused_and_the_centre_is_refused_too_for_its_own_reason(store):
    body = {"node_id": "g-legs", "title": "More legs", "reason": "They go on."}
    refused = refusal_of(person, mod("ops.successors").add_successor, store, body)
    assert refused.rule == "a_pillar_is_never_replaced"
    other = refusal_of(person, mod("ops.successors").add_successor, store, {**body, "node_id": "g-main"})
    assert other.rule != "a_pillar_is_never_replaced"


def test_a_pillar_whose_milestones_are_all_done_is_not_ready(store):
    store.query("MATCH (n:Milestone {id: 'm-hills'}) SET n.status = 'achieved', n.achieved_at = datetime()")
    assert mod("ops.readiness").readiness(store.query, None, ["g-legs"]) == {"g-legs": False}


def test_the_day_offers_no_confirm_and_no_successor_on_a_pillar_but_does_on_its_milestone(store):
    states = nodes_of(day_body(store, now=NOW_MON))
    assert "confirm_achieved" not in states["g-legs"]["actions"]
    assert "add_successor" not in states["g-legs"]["actions"]
    assert "confirm_achieved" in states["m-hills"]["actions"]


def test_a_setup_save_giving_a_pillar_a_test_of_done_is_refused_with_the_words(world):
    pillar = made_a_pillar(world)
    for field, value in (("test_of_done", "I pass"), ("target_date", "2027-05")):
        refused = refusal_of(world.ai, {"id": pillar, "fields": {field: value}})
        assert PILLAR_LINE in str(refused.message) + str(refused.detail), refused.message
        assert field not in world.node(pillar)


def test_edit_node_and_create_node_refuse_a_pillars_test_of_done_and_date(store):
    edit = mod("ops.nodes").edit_node
    for field, value in (("test_of_done", "I am strong"), ("target_date", "2027-05-01")):
        refused = refusal_of(
            person, edit, store, {"node_id": "g-legs", "version": version_of(store, "g-legs"), "fields": {field: value}}
        )
        assert refused.rule == "a_pillar_has_no_test_of_done"
    refused = refusal_of(
        person, mod("ops.nodes").create_node, store,
        {"type": "Goal", "title": "Rest", "parent_id": "g-main", "position": 2, "reason": "It lets me grow.", "fields": {"test_of_done": "I sleep"}},
    )  # fmt: skip
    assert refused.rule == "a_pillar_has_no_test_of_done"
    made = person(
        mod("ops.nodes").create_node,
        store,
        {"type": "Goal", "title": "Rest", "parent_id": "g-main", "position": 2, "reason": "It lets me grow."},
    )
    assert made
    assert store.query("MATCH (g:Goal {title: 'Rest'}) RETURN g.role AS r") == [{"r": "pillar"}]


def test_the_centre_still_needs_its_test_of_done(store):
    edit = mod("ops.nodes").edit_node
    refused = refusal_of(
        person,
        edit,
        store,
        {"node_id": "g-main", "version": version_of(store, "g-main"), "fields": {"test_of_done": ""}},
    )
    assert refused.rule == "the_centre_needs_a_test_of_done"


def test_a_later_goal_saved_as_a_pillar_leaves_one_note_with_its_line_and_date(world):
    later = world.ai(
        {
            "type": "Goal",
            "fields": {
                "title": "Learn Spanish",
                "role": "later",
                "test_of_done": "I order a meal in Spanish",
                "target_date": "2027-05",
            },
        }
    )
    goal = later["result"]["node"]["id"]
    notes_before = len(world.state()["nodes"])
    out = world.page({"id": goal, "fields": {"role": "pillar"}, "reason": "Languages open doors."})
    assert out["ok"] is True, out
    stored = world.node(goal)
    assert stored["role"] == "pillar" and "test_of_done" not in stored and "target_date" not in stored
    notes = [n for n in world.state()["nodes"] if n["type"] == "Note"]
    assert len(world.state()["nodes"]) == notes_before + 1 and len(notes) == 1
    assert (
        "Learn Spanish" in notes[0]["title"]
        and "I order a meal in Spanish" in notes[0]["title"]
        and "2027-05" in notes[0]["title"]
    )


def test_after_a_main_goal_change_the_old_centre_is_a_pillar_and_a_note_holds_its_old_line(world):
    old = world.centre_id
    new = world.ai(
        {
            "type": "Goal",
            "fields": {"title": "Work in climate law", "role": "pillar"},
            "reason": "It is where the exam leads.",
        }
    )["result"]["node"]["id"]
    assert (
        world.page(
            {"id": new, "fields": {"role": "centre", "test_of_done": "I have my first case", "target_date": "2028-01"}}
        )["ok"]
        is True
    )
    stored = world.node(old)
    assert stored["role"] == "pillar" and "test_of_done" not in stored and "target_date" not in stored
    notes = [n["title"] for n in world.state()["nodes"] if n["type"] == "Note"]
    assert len(notes) == 1 and "Pass the bar exam" in notes[0] and "I am sworn in" in notes[0]
