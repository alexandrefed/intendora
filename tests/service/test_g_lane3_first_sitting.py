"""Lane 3: `finished` never comes before the person has a Habit with its smallest version and a review day, whatever role the AI gave the goals around the centre."""

import random

import pytest
from support_g_world import Person, World, run_to_finished

PATHS = ("no_goal", "many_goals", "one_goal", "direction")


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("seed", range(1, 7))
def test_finished_only_with_a_habit_and_a_review_day(tmp_path, path, seed):
    rng = random.Random(seed)
    world = World.open(tmp_path / "store")
    try:
        run_to_finished(world, rng, Person(rng, path))
        nodes = world.state()["nodes"]
        habits = [n for n in nodes if n["type"] == "Habit"]
        assert any(n.get("role") != "weekly_review" for n in habits), "finished with no Habit of the person's own"
        assert any(n.get("role") == "weekly_review" for n in habits), "finished with no review day"
    finally:
        world.close()
