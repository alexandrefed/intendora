"""Graph setup, lane 2: `save` and `remove` (1.4). Written by the tester (g-tester); the builder never edits it.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_g_save.py

Every refusal beside its allow: an AI cannot do X, the person on the page can do the same X; a save missing a field is refused, the same save with it is stored.

Shapes assumed beyond the brief (derived; the builders were told):
  * a success is `{"ok": True, "result": {"saved", "node": {id, type, title, status}, "next"}}`; a refusal is an `OpError` whose `.detail` is `{"problems": [...], "candidates": [...]}`.
  * `body["fields"]` carries the person's words by field name; `body["reason"]` and `body["square"]` travel in their own keys (1.4); the parent is `body["under"]`, an id.
  * the rules refused to an AI are named in the brief: `the_main_goal_changes_in_the_app`, `a_things_goal_changes_in_the_app`.
  * a store whose setup is finished has `Settings.setup_complete_on` (the final Keep writes it, brief 1.4/1.5).
"""

import json
import random

from support_g_world import (
    Person,
    World,
    ai_only_words_of,
    field_of,
    leaks_in,
    person_words_of,
    refusal_of,
    run_to_finished,
)

from conftest import mod

CENTRE = {"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre"}}


def result(out):
    assert out["ok"] is True, out
    return out["result"]


def make_centre(world, title="Pass the bar exam", who="ai"):
    call = world.ai if who == "ai" else world.page
    return result(call({"type": "Goal", "fields": {"title": title, "role": "centre"}}))["node"]["id"]


def make_habit(world, goal_id, title="Read ten pages", **fields):
    return result(world.ai({"type": "Habit", "under": goal_id, "fields": {"title": title, **fields}}))["node"]["id"]


def finished_world(world, seed=1, path="one_goal"):
    rng = random.Random(seed)
    run_to_finished(world, rng, Person(rng, path))
    return world


# ---------------------------------------------------------------- create and update by id
def test_create_returns_the_node_with_an_id_and_a_next_and_stores_it(world):
    out = result(world.ai(CENTRE))
    node = out["node"]
    assert node["type"] == "Goal" and node["title"] == "Pass the bar exam"
    assert node["id"] == "pass-the-bar-exam"
    assert "next" in out and isinstance(out["saved"], str) and out["saved"].strip()
    stored = world.node(node["id"])
    assert stored["title"] == "Pass the bar exam" and stored["role"] == "centre"


def test_a_create_missing_a_required_field_is_refused_with_the_problem_and_stores_nothing(world):
    goal = make_centre(world)
    before = world.count_nodes()
    refusal = refusal_of(world.ai, {"type": "Habit", "fields": {"title": "Read ten pages"}})
    assert [p["field"] for p in refusal.detail["problems"]] == ["under"]
    assert refusal.detail["problems"][0]["question"].strip()
    assert world.count_nodes() == before
    ok = result(
        world.ai({"type": "Habit", "under": goal, "fields": {"title": "Read ten pages"}})
    )  # the same save with its goal
    assert ok["node"]["id"] == "read-ten-pages" and world.count_nodes() == before + 1


def test_one_save_makes_one_node(world):
    goal = make_centre(world)
    for body in (
        {"type": "Milestone", "under": goal, "fields": {"title": "Pass the mock exam"}},
        {"type": "Habit", "under": goal, "fields": {"title": "Read ten pages"}},
        {"type": "Step", "under": goal, "fields": {"title": "Book the exam centre"}},
    ):
        before = world.count_nodes()
        out = result(world.ai(body))
        assert world.count_nodes() == before + 1, (
            f"one {body['type']} save changed {world.count_nodes() - before} nodes"
        )
        assert out["node"]["title"] == body["fields"]["title"]


def test_an_update_by_id_changes_that_node_alone(world):
    goal = make_centre(world)
    habit = make_habit(world, goal)
    before = world.count_nodes()
    out = result(world.ai({"id": habit, "fields": {"minimum": "Two pages"}}))
    assert out["node"]["id"] == habit and world.count_nodes() == before
    assert world.node(habit)["minimum"] == "Two pages"
    assert world.node(goal)["title"] == "Pass the bar exam"


def test_an_unknown_id_is_refused_with_the_persons_nodes_as_candidates_and_a_known_one_is_allowed(world):
    goal = make_centre(world)
    habit = make_habit(world, goal)
    refusal = refusal_of(world.ai, {"id": "not-an-id-it-was-given", "fields": {"minimum": "Two pages"}})
    candidates = refusal.detail["candidates"]
    assert habit in [c["id"] for c in candidates] and all({"id", "title", "where"} <= set(c) for c in candidates)
    assert all(c["title"] and c["where"] for c in candidates)
    result(world.ai({"id": habit, "fields": {"minimum": "Two pages"}}))


def test_an_unknown_parent_is_refused_with_candidates_of_the_right_type_and_a_known_parent_is_allowed(world):
    goal = make_centre(world)
    before = world.count_nodes()
    refusal = refusal_of(
        world.ai, {"type": "Habit", "under": "a-goal-it-invented", "fields": {"title": "Read ten pages"}}
    )
    assert [c["id"] for c in refusal.detail["candidates"]] == [goal]
    assert world.count_nodes() == before
    result(world.ai({"type": "Habit", "under": goal, "fields": {"title": "Read ten pages"}}))


def test_a_pair_the_table_does_not_allow_is_refused_and_the_allowed_pair_is_stored(world):
    goal = make_centre(world)
    habit = make_habit(world, goal)
    refusal_of(world.ai, {"type": "Habit", "under": habit, "fields": {"title": "A habit under a habit"}})
    refusal_of(world.ai, {"type": "Note", "under": habit, "fields": {"title": "This one is the hard one"}})
    result(world.ai({"type": "Note", "fields": {"title": "This one is the hard one"}}))


def test_an_id_is_stable_across_a_retitle_and_the_next_node_of_that_title_takes_a_number(world):
    goal = make_centre(world)
    result(world.ai({"id": goal, "fields": {"title": "Pass the bar exam in the spring"}}))
    assert world.node(goal)["title"] == "Pass the bar exam in the spring"
    assert [n["id"] for n in world.state()["nodes"]] == ["pass-the-bar-exam"], "the id never changes with the title"
    again = result(world.ai({"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "pillar"}}))["node"]["id"]
    assert again == "pass-the-bar-exam-2"


# ---------------------------------------------------------------- the person decides, structurally (H1 finding 1)
def two_goals(world):
    first = make_centre(world)
    second = result(world.ai({"type": "Goal", "fields": {"title": "Learn to steam-bend wood", "role": "pillar"}}))[
        "node"
    ]["id"]
    return first, second


def centres(world):
    return [n["id"] for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "centre"]


def test_an_ai_cannot_make_a_second_goal_the_centre_and_the_page_can(world):
    first, second = two_goals(world)
    refusal = refusal_of(world.ai, {"id": second, "fields": {"role": "centre"}})
    assert refusal.rule == "the_main_goal_changes_in_the_app"
    assert centres(world) == [first]
    assert "main goal" in refusal.message.lower() or "key" in refusal.message.lower()
    result(world.page({"id": second, "fields": {"role": "centre"}}))
    assert centres(world) == [second], "the page door moves the centre, and a goal is never both centre and ring"
    assert world.node(first).get("role") != "centre"


def test_an_ai_cannot_create_a_second_centre_and_can_create_a_ring_goal(world):
    first = make_centre(world)
    refusal = refusal_of(world.ai, {"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre"}})
    assert refusal.rule == "the_main_goal_changes_in_the_app"
    assert world.count_nodes() == 1 and centres(world) == [first]
    result(world.ai({"type": "Goal", "fields": {"title": "Run a half marathon", "role": "pillar"}}))
    assert centres(world) == [first]


def test_an_ai_cannot_change_the_centres_role_and_the_page_can(world):
    first, second = two_goals(world)
    assert refusal_of(world.ai, {"id": first, "fields": {"role": "pillar"}}).rule == "the_main_goal_changes_in_the_app"
    assert centres(world) == [first]
    result(
        world.ai({"id": first, "fields": {"title": "Pass the bar exam, first time"}})
    )  # the same node, another field: allowed
    result(world.page({"id": first, "fields": {"role": "pillar"}}))
    assert world.node(first)["role"] == "pillar"


def test_an_ai_cannot_remove_the_centre_and_can_remove_a_goal_beside_it(world):
    first, second = two_goals(world)
    assert refusal_of(world.ai_remove, {"id": first}).rule == "the_main_goal_changes_in_the_app"
    assert world.node(first)
    result(world.ai_remove({"id": second}))
    assert [n["id"] for n in world.state()["nodes"]] == [first]
    result(world.page_remove({"id": first}))
    assert world.state()["nodes"] == []


def test_an_ai_cannot_move_a_habit_to_another_goal_and_the_page_can(world):
    first, second = two_goals(world)
    habit = make_habit(world, first)
    refusal = refusal_of(world.ai, {"id": habit, "under": second})
    assert refusal.rule == "a_things_goal_changes_in_the_app"
    under = [k["to"] for k in world.state()["links"] if k["kind"] == "SUPPORTS" and k["from"] == habit]
    assert under == [first]
    result(world.ai({"id": habit, "fields": {"minimum": "Two pages"}}))  # the same habit, another field
    result(world.page({"id": habit, "under": second}))
    under = [
        k["to"]
        for k in world.state()["links"]
        if k["kind"] == "SUPPORTS" and k["from"] == habit and not k.get("ended_at")
    ]
    assert under == [second], "one parent after the move, never two"


def test_after_the_setup_a_node_is_not_removed_even_by_the_person(world):
    finished_world(world)
    kept = next(n["id"] for n in world.state()["nodes"] if n["type"] == "Habit")
    assert refusal_of(world.ai_remove, {"id": kept}).rule
    assert refusal_of(world.page_remove, {"id": kept}).rule
    note = result(world.ai({"type": "Note", "fields": {"title": "A thought to throw away"}}))["node"]["id"]
    assert world.node(kept)
    refusal_of(world.ai_remove, {"id": note})  # an AI never erases a note
    refusal_of(world.page_remove, {"id": note})  # after the setup a thing is archived in the app


# ---------------------------------------------------------------- corrections after Keep (K1 finding 2)
def test_a_kept_habit_is_renamed_by_an_ai_save_with_one_event(world):
    finished_world(world)
    habits = [n for n in world.state()["nodes"] if n["type"] == "Habit"]
    assert habits, "the finished setup holds a kept Habit"
    habit = habits[0]["id"]
    before = world.events()
    result(world.ai({"id": habit, "fields": {"title": "Read twenty pages"}}))
    assert world.node(habit)["title"] == "Read twenty pages" and world.node(habit)["id"] == habit
    assert world.events() == before + 1, "a correction is one Event, undoable from History"


def test_an_ai_cannot_change_which_goal_a_kept_habit_serves(world):
    finished_world(world)
    nodes = world.state()["nodes"]
    habit = next(n["id"] for n in nodes if n["type"] == "Habit")
    other = next(
        n["id"]
        for n in nodes
        if n["type"] == "Goal"
        and n["id"] != next(k["to"] for k in world.state()["links"] if k["kind"] == "SUPPORTS" and k["from"] == habit)
    )
    assert refusal_of(world.ai, {"id": habit, "under": other}).rule == "a_things_goal_changes_in_the_app"


# ---------------------------------------------------------------- Not yet known (K1 finding 3)
def optional_habit_field():
    row = mod("model").SCHEMA["Habit"]
    return next(
        f.name
        for f in row.fields
        if f.not_yet_known and f.name not in row.to_create and f.name not in row.to_keep and f.name != "daily_target"
    )


# ---------------------------------------------------------------- one save, one node: `saved` is built from the stored node (H1 finding 2)
def test_saved_says_the_node_as_stored_not_the_words_that_were_sent(world):
    goal = make_centre(world)
    date = field_of("Step", "due_date")
    assert date is not None and date.kind == "date"
    out = result(
        world.ai(
            {
                "type": "Step",
                "under": goal,
                "fields": {"title": "  Book the exam centre  ", "due_date": "2027-03-15"},
            }
        )
    )
    saved = out["saved"]
    assert "Book the exam centre" in saved and "  Book" not in saved
    assert "15 March 2027" in saved, "the date is said from the stored date, in the app's own words"
    assert "2027-03-15" not in saved
    assert world.node(out["node"]["id"])["due_date"][:10] == "2027-03-15"


def test_saved_of_the_second_save_names_the_second_node_not_the_first(world):
    goal = make_centre(world)
    first = result(world.ai({"type": "Habit", "under": goal, "fields": {"title": "Read ten pages"}}))
    second = result(world.ai({"type": "Habit", "under": goal, "fields": {"title": "Walk after supper"}}))
    assert "Walk after supper" in second["saved"] and "Read ten pages" not in second["saved"]
    assert "Read ten pages" in first["saved"]


def test_no_save_result_carries_a_question_id_a_handle_or_a_code_key(world):
    goal = make_centre(world)
    out = world.ai({"type": "Habit", "under": goal, "fields": {"title": "Read ten pages"}})
    text = json.dumps(out, default=str)
    for key in ('"item"', '"scope"', '"session"', '"new:'):
        assert key not in text, key
    assert leaks_in("\n".join(person_words_of(out["result"]))) == [], "a sentence of the result carries a code"
    assert leaks_in("\n".join(ai_only_words_of(out["result"])), ai_only=True) == []


# ---------------------------------------------------------------- the same body from the page and the AI
def test_the_same_body_stores_the_same_node_from_the_page_and_from_an_ai(tmp_path):
    a, b = World.open(tmp_path / "a"), World.open(tmp_path / "b")
    try:
        body = {"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre"}}
        one, two = result(a.ai(body))["node"], result(b.page(body))["node"]
        assert one == two
        keys = {"title", "role", "id"}
        assert {k: a.node(one["id"])[k] for k in keys} == {k: b.node(two["id"])[k] for k in keys}
    finally:
        a.close()
        b.close()


# ---------------------------------------------------------------- after the setup: a created node is kept at once (decision 0019 point 6)
def test_after_the_setup_a_new_habit_is_kept_at_once_with_one_event(world):
    finished_world(world)
    assert world.state()["settings"].get("setup_complete_on"), "the last save writes setup_complete_on"
    goal = next(n["id"] for n in world.state()["nodes"] if n["type"] == "Goal")
    before = world.events()
    out = result(
        world.ai(
            {
                "type": "Habit",
                "under": goal,
                "fields": {
                    "title": "Stretch for five minutes",
                    "minimum": "One stretch",
                    "schedule": ["monday", "friday"],
                },
            }
        )
    )
    node = world.node(out["node"]["id"])
    assert node["is_node"] is True
    assert world.events() == before + 1


# ---------------------------------------------------------------- every write ends with the next question
def test_every_write_returns_the_next_question_the_same_as_a_read(world):
    goal = make_centre(world)
    out = result(world.ai({"type": "Habit", "under": goal, "fields": {"title": "Read ten pages"}}))
    assert out["next"] == world.needs("ai")["next"]
