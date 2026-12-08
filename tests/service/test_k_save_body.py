"""The save op takes what `next.save` hands out, refuses what it cannot keep in plain words, and never crashes on a body."""

import pytest
from support_g_world import refusal_of


def centre(world):
    return world.ai({"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre"}})["result"]["node"][
        "id"
    ]


@pytest.mark.parametrize("door", ["ai", "page"])
@pytest.mark.parametrize("node_type", ["Goal", "Milestone", "Step", "Habit", "Note", "Quest"])
def test_a_create_missing_a_required_field_is_refused_one_problem_per_field(world, door, node_type):
    centre(world)
    err = refusal_of(getattr(world, door), {"type": node_type, "fields": {}})
    assert err.detail["problems"], err
    assert {p["field"] for p in err.detail["problems"]} >= {"title"}


def test_a_goal_without_a_role_is_refused_asking_for_the_role(world):
    err = refusal_of(world.ai, {"type": "Goal", "fields": {"title": "Learn Spanish"}})
    assert [p["field"] for p in err.detail["problems"]] == ["role"]
    assert "what the goal is to the person" in err.detail["problems"][0]["reason"]


def test_next_save_is_the_exact_body_save_takes(world):
    centre(world)
    save = world.needs("ai")["next"]["save"]
    assert set(save) <= {"type", "fields", "under", "answers", "id", "field"}, save
    if "type" in save:
        body = {**save, "fields": {"title": "A thing the person said", **save.get("fields", {})}}
        assert world.ai(body)["ok"] is True


def test_an_unknown_top_level_key_is_refused_by_name(world):
    node = centre(world)
    err = refusal_of(world.ai, {"id": node, "title": "New"})
    assert "'title'" in err.message and "fields" in err.message


def test_fields_sent_as_a_string_is_refused_in_plain_words(world):
    err = refusal_of(world.ai, {"type": "Goal", "fields": "Learn Spanish"})
    assert "fields" in err.message


def test_two_later_goals_after_the_same_goal_are_both_kept(world):
    node = centre(world)
    one = {"type": "Goal", "fields": {"title": "Learn Spanish", "role": "later", "predecessor_id": node}}
    two = {"type": "Goal", "fields": {"title": "Learn Italian", "role": "later", "predecessor_id": node}}
    assert world.ai(one)["ok"] and world.ai(two)["ok"]


def test_a_blank_reason_is_no_reason_and_the_pillar_waits_for_it(world):
    """GR44: a blank reason is the person's skip: the pillar is saved, unlinked, and waits for its reason (it was refused before)."""
    centre_id = centre(world)
    saved = world.ai({"type": "Goal", "fields": {"title": "Ring goal", "role": "pillar"}, "reason": "   "})
    node = world.node(saved["result"]["node"]["id"])
    assert node["waits_for_id"] == centre_id


def test_a_taken_square_names_the_free_ones(world):
    centre(world)
    world.ai(
        {"type": "Goal", "fields": {"title": "First ring", "role": "pillar"}, "reason": "why", "square": "top left"}
    )
    err = refusal_of(
        world.ai,
        {"type": "Goal", "fields": {"title": "Second ring", "role": "pillar"}, "reason": "why", "square": "top left"},
    )
    assert "free squares" in err.message and "top left" not in err.message.split("free squares")[1]


def test_a_bogus_start_goal_is_refused_and_removing_the_goal_clears_it(world):
    centre(world)
    refusal_of(world.ai, {"id": "settings", "fields": {"start_goal": "no-such-goal"}})
    made = world.ai({"type": "Goal", "fields": {"title": "Ring goal", "role": "pillar"}, "reason": "why"})["result"][
        "node"
    ]["id"]
    world.ai({"id": "settings", "fields": {"start_goal": made}})
    world.call_remove({"id": made}) if hasattr(world, "call_remove") else world.ai_remove({"id": made})
    assert world.store.query("MATCH (s:Settings) RETURN s.start_goal AS g")[0]["g"] is None


def test_a_month_is_stored_as_its_last_day_with_the_precision(world):
    node = centre(world)
    world.ai({"id": node, "fields": {"target_date": "2026-12"}})
    row = world.store.query("MATCH (n:Goal {id: $id}) RETURN n.target_date AS d, n.date_precision AS p", {"id": node})[
        0
    ]
    assert str(row["d"])[:10] == "2026-12-31" and row["p"] == "month", row
    world.ai({"id": node, "fields": {"target_date": "2027-01-15"}})
    row = world.store.query("MATCH (n:Goal {id: $id}) RETURN n.target_date AS d, n.date_precision AS p", {"id": node})[
        0
    ]
    assert str(row["d"])[:10] == "2027-01-15" and row["p"] is None, row


def test_refusal_words_name_what_is_accepted(world):
    node = centre(world)
    assert (
        "2027-08"
        in refusal_of(world.ai, {"id": node, "fields": {"target_date": "soon-ish"}}).detail["problems"][0]["reason"]
    )
    assert world.ai({"id": node, "fields": {"target_date": "2027-08"}})["ok"]


def test_a_retried_create_is_not_saved_twice(world):
    node = centre(world)
    body = {
        "type": "Goal",
        "fields": {"title": "Learn Spanish", "role": "pillar"},
        "reason": "I want to talk to her family",
    }
    world.ai(body)
    world.ai(body)
    rows = world.store.query("MATCH (n:Goal {title: 'Learn Spanish'}) RETURN count(n) AS n")
    assert rows[0]["n"] == 1 and node
