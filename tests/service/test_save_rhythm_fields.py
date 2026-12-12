"""The AI's `save` and `edit_node`, and a grid file, carry the facts of the day's order and the rhythm, under fixed names."""

import copy

import pytest
from support_edit_node_link import version_of
from support_g_world import NOW, World, refusal_of, words_of
from support_record_and_patch import new_key

from conftest import mod


@pytest.fixture
def world(tmp_path):
    w = World.open(tmp_path / "rhythm")
    yield w
    w.close()


def saved(world, body):
    out = world.ai(body)
    return (out.get("result") or out)["node"]["id"], out


@pytest.fixture
def pillar(world):
    centre, _ = saved(world, {"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre"}})
    pillar_id, _ = saved(
        world,
        {
            "type": "Goal",
            "fields": {"title": "Training", "role": "pillar"},
            "under": centre,
            "reason": "Miles are the race.",
        },
    )
    world.ai({"id": "settings", "fields": {"start_goal": pillar_id}})
    return pillar_id


def a_step(world, pillar, **fields):
    return saved(
        world,
        {
            "type": "Step",
            "under": pillar,
            "fields": {"title": "Buy shoes", **fields},
            "reason": "It gets me to the line.",
        },
    )


def test_a_step_keeps_its_size_its_place_and_what_matters(world, pillar):
    step_id, out = a_step(world, pillar, minutes=30, important=True, urgent=True, picked=1)
    node = world.node(step_id)
    assert (node["minutes"], node["important"], node["urgent"], node["picked"]) == (30, True, True, 1)
    said = " ".join(words_of(out))
    assert "important" in said
    assert "urgent" in said
    assert "not important" not in said


def test_the_read_back_says_important_and_urgent_only_when_true_and_nothing_when_false(world, pillar):
    _, plain = a_step(world, pillar, minutes=5, important=False, urgent=False)
    said = " ".join(words_of(plain))
    assert "important" not in said and "urgent" not in said
    _, only_important = a_step(world, pillar, minutes=5, important=True, urgent=False)
    said = " ".join(words_of(only_important))
    assert "important" in said and "urgent" not in said
    _, only_urgent = a_step(world, pillar, minutes=5, important=False, urgent=True)
    said = " ".join(words_of(only_urgent))
    assert "urgent" in said and "important" not in said


def test_a_later_date_keeps_the_place_the_person_gave(world, pillar):
    step_id, _ = a_step(world, pillar, picked=1)
    world.ai({"id": step_id, "fields": {"due_date": "2026-12-11"}})
    assert world.node(step_id)["picked"] == 1


def test_a_habit_done_twice_a_week_is_stored_as_a_weekly_habit(world, pillar):
    habit_id, _ = saved(
        world,
        {
            "type": "Habit",
            "under": pillar,
            "fields": {
                "title": "Swim",
                "minimum": "One length",
                "schedule": "twice a week",
                "when_where": "At the pool",
            },
            "reason": "Water is easy on the knees.",
        },
    )
    node = world.node(habit_id)
    assert node["schedule_kind"] == "weekly"
    assert node["schedule_per_week"] == 2


def test_a_habit_done_in_the_evening_keeps_the_flag(world, pillar):
    habit_id, _ = saved(
        world,
        {
            "type": "Habit",
            "under": pillar,
            "fields": {
                "title": "Phone off",
                "minimum": "Off by eight",
                "schedule": "daily",
                "when_where": "In the hall",
                "evening": True,
                "important": True,
            },
            "reason": "Sleep is training.",
        },
    )
    node = world.node(habit_id)
    assert node["evening"] is True
    assert node["important"] is True


def test_a_milestone_and_a_quest_keep_what_matters(world, pillar):
    milestone_id, _ = saved(
        world,
        {
            "type": "Milestone",
            "under": pillar,
            "fields": {
                "title": "Ten km",
                "test_of_done": "Ten km in one go",
                "target_date": "2027-03",
                "important": True,
            },
            "reason": "The first long mark.",
        },
    )
    assert world.node(milestone_id)["important"] is True
    quest_id, _ = saved(
        world,
        {
            "type": "Quest",
            "under": pillar,
            "fields": {"title": "Set up the kit", "result": "Everything in one bag", "urgent": True},
            "reason": "Kit first.",
        },
    )
    assert world.node(quest_id)["urgent"] is True


def test_the_settings_keep_minutes_as_hours_and_the_days_a_week(world, pillar):
    world.ai({"id": "settings", "fields": {"daily_time": 20, "days_a_week": 4}})
    settings = world.state()["settings"]
    assert settings["daily_time"] == "00:20"
    assert settings["days_a_week"] == 4


def edit(world, node_id, fields):
    body = {
        "node_id": node_id,
        "version": version_of(world.store, node_id),
        "fields": fields,
        "idempotency_key": new_key(),
    }
    return mod("ops.nodes").edit_node(world.store, body, **world.who("ai"), now=NOW)


def test_edit_node_changes_a_step_size_and_refuses_a_size_that_is_not_offered(world, pillar):
    step_id, _ = a_step(world, pillar, minutes=15)
    centre = world.state()["settings"].get("start_goal")
    assert centre == pillar
    world.set_setting("setup_complete_on", "2026-12-07")
    edit(world, step_id, {"minutes": 60})
    assert world.node(step_id)["minutes"] == 60
    refusal = refusal_of(edit, world, step_id, {"minutes": 20})
    assert refusal.path == "fields.minutes"
    assert world.node(step_id)["minutes"] == 60


def test_a_grid_file_carries_a_weekly_habit_a_step_size_and_the_days_a_week(tmp_path, demo):
    data = copy.deepcopy(demo)
    habit = next(n for n in data["nodes"] if n["id"] == "h-cook-supper")
    habit["schedule"] = {"kind": "weekly", "per_week": 3}
    habit["evening"] = True
    step = next(n for n in data["nodes"] if n["id"] == "s-watch-video")
    step["minutes"] = 15
    step["picked"] = 2
    data["settings"]["days_a_week"] = 5
    assert mod("gridfile").validate(data) == []
    store = mod("store").open_store(str(tmp_path / "grid"))
    try:
        mod("loader").load_grid(store, data)
        habit_row = store.query("MATCH (n:Node {id:'h-cook-supper'}) RETURN properties(n) AS p")[0]["p"]
        assert (habit_row["schedule_kind"], habit_row["schedule_per_week"], habit_row["evening"]) == ("weekly", 3, True)
        step_row = store.query("MATCH (n:Node {id:'s-watch-video'}) RETURN properties(n) AS p")[0]["p"]
        assert (step_row["minutes"], step_row["picked"]) == (15, 2)
    finally:
        store.close()


def test_a_grid_file_refuses_what_the_save_refuses(demo):
    bad = copy.deepcopy(demo)
    next(n for n in bad["nodes"] if n["id"] == "h-cook-supper")["schedule"] = {"kind": "weekly", "per_week": 9}
    found = mod("gridfile").validate(bad)
    assert any(p["path"].endswith("schedule.per_week") for p in found), found
    bad = copy.deepcopy(demo)
    next(n for n in bad["nodes"] if n["id"] == "s-watch-video")["minutes"] = 20
    assert any(p["rule"] == "a_step_size_is_5_15_30_or_60" for p in mod("gridfile").validate(bad))
    bad = copy.deepcopy(demo)
    bad["settings"]["days_a_week"] = 8
    assert any(p["rule"] == "days_a_week_is_1_to_7" for p in mod("gridfile").validate(bad))


def test_the_save_tool_lists_the_new_fields_with_their_words():
    save = {t.name: t for t in mod("mcp").load_tools("intendora.mcp")}["save"]
    described = str(save.parameters)
    for name in ("minutes", "picked", "evening", "days_a_week", "important", "urgent"):
        assert name in described
    assert "how many minutes the step takes: 5, 15, 30 or 60" in described
