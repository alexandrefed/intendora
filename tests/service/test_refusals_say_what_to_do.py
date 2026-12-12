"""Three refusals told the AI what was wrong and not what to do; each now carries its `fix`, written from what the tools really allow.

The owner's words: "how can you expect to solve what is wrong if you are never told how".
"""

from support_g_world import refusal_of
from test_g_save import finished_world, make_centre, make_habit, result

from conftest import mod


def test_a_batch_item_that_is_a_batch_says_to_send_each_thing_as_its_own_item_and_shows_one():
    save = mod("ops.setup_save")
    refused = refusal_of(save._check_items, {"items": [{"type": "Step", "fields": {"title": "a"}}, {"items": []}]})
    assert refused.rule == "an_item_is_one_thing_to_save"
    for needed in ("its own item", '"type"', '"fields"', '"under"'):
        assert needed in refused.fix, refused.fix
    assert "settings" in refused.fix


def test_the_settings_in_a_batch_get_the_same_fix():
    refused = refusal_of(mod("ops.setup_save")._check_items, {"items": [{"id": "settings"}]})
    assert "its own item" in refused.fix


def test_a_done_on_a_resting_habit_names_the_two_calls():
    record = mod("ops.record")
    refused = refusal_of(record._check_target, "done", False, {"target": 0}, "Habit")
    assert refused.rule == "a_resting_square_needs_plan_for_today_or_do_it_anyway"
    assert "record_event" in refused.fix and "`planned_today`" in refused.fix and "`extra`" in refused.fix
    assert "node_id" in refused.fix


def test_a_done_on_a_resting_milestone_does_not_offer_a_call_the_tools_refuse():
    record = mod("ops.record")
    refused = refusal_of(record._check_target, "done", False, {"target": 0}, "Milestone")
    assert "`extra`" not in refused.fix and "`planned_today`" not in refused.fix
    assert "person" in refused.fix


def test_a_step_moved_under_another_parent_during_the_setup_is_told_to_save_it_anew_and_remove_the_old(world):
    first = make_centre(world)
    other = result(world.ai({"type": "Goal", "fields": {"title": "Get fit", "role": "pillar"}}))["node"]["id"]
    step = result(world.ai({"type": "Step", "under": first, "fields": {"title": "Book the exam centre"}}))["node"]["id"]
    refused = refusal_of(world.ai, {"id": step, "under": other})
    assert refused.rule == "a_things_goal_changes_in_the_app"
    assert "`save`" in refused.fix and "`remove`" in refused.fix and "under" in refused.fix
    assert "nothing sits under it" in refused.fix


def test_after_the_setup_the_fix_says_the_old_one_is_archived_in_the_app_by_the_person(world):
    finished_world(world)
    nodes = world.state()["nodes"]
    step = next((n["id"] for n in nodes if n["type"] in ("Step", "Milestone")), None)
    if step is None:
        step = result(
            world.ai(
                {
                    "type": "Step",
                    "under": next(n["id"] for n in nodes if n["type"] == "Goal"),
                    "fields": {"title": "Book it"},
                }
            )
        )["node"]["id"]
    goals = [n["id"] for n in world.state()["nodes"] if n["type"] == "Goal"]
    parent = next(k["to"] for k in world.state()["links"] if k["kind"] == "SUPPORTS" and k["from"] == step)
    other = next(g for g in goals if g != parent)
    refused = refusal_of(world.ai, {"id": step, "under": other})
    assert "archive" in refused.fix and "remove nothing" in refused.fix


def test_the_habit_fix_names_the_key_and_leaves_under_out(world):
    first = make_centre(world)
    other = result(world.ai({"type": "Goal", "fields": {"title": "Get fit", "role": "pillar"}}))["node"]["id"]
    habit = make_habit(world, first)
    refused = refusal_of(world.ai, {"id": habit, "under": other})
    assert "eave `under` out" in refused.fix
