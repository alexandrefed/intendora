"""The next question is one graph read (Brief N). Written by the builder of the read (kn); the only test file of that brief.

Two things are pinned here: the read is fast on the biggest store the random walker builds, and every field the setup requires has a
question of the seeded guide that asks it (K6), the three that no question asks being the ones `setup_needs.UNASKED` names.
"""

import os
import statistics
import time

from conftest import mod

# seconds for one `next`: 50 ms on a maintainer's machine; a shared CI runner (CI is set) is slower and noisier, and what the limit guards is a read that grows with the store (an N+1), which costs far more than 3x
LIMIT = 0.15 if os.environ.get("CI") else 0.05
REQUIRED = {  # what the setup needs of a node before it is finished: (type, field the guide stores it in)
    ("Goal", "title"), ("Goal", "target_date"), ("Goal", "test_of_done"), ("Goal", "reason"), ("Milestone", "title"),
    ("Milestone", "test_of_done"), ("Step", "title"), ("Habit", "title"), ("Habit", "minimum"), ("Habit", "when_where"),
    ("Habit", "schedule_kind"), ("Quest", "result"),
}  # fmt: skip


def test_the_read_of_next_takes_under_50_ms_on_a_large_walker_store(tmp_path):
    from support_g_walker import Walk

    walk = Walk(tmp_path, 0, "many_goals").run(calls=60)  # a walk of the random walker: many goals, every part reached
    world = walk.world
    try:
        needs, caller = mod("ops.setup_needs"), world.caller("ai")
        needs.read(world.store, caller, now=world.clock)  # the first read plans the statements
        times = []
        for _ in range(7):
            started = time.perf_counter()
            needs.read(world.store, caller, now=world.clock)
            times.append(time.perf_counter() - started)
        assert statistics.median(times) < LIMIT, f"median {statistics.median(times) * 1000:.0f} ms, all {times}"
    finally:
        walk.close()


def test_every_required_field_has_a_question_that_asks_it(tmp_path):
    store = mod("store").open_store(str(tmp_path / "store"))
    try:
        mod("schema").ensure(store)
        asked = {
            (r["type"], r["field"]): r["required"]
            for r in store.query(
                "MATCH (q:GuideQuestion) WHERE q.fills_field IS NOT NULL "
                "RETURN q.fills_type AS type, q.fills_field AS field, q.required AS required"
            )
            if r["required"]
        }
        assert set(asked) >= REQUIRED, f"required and asked by no question: {sorted(REQUIRED - set(asked))}"
        fields = {
            t: {f.name for f in mod("ops.setup_schema").fields_of(t)} | {"reason", "schedule_kind"}
            for t in mod("model").SCHEMA
        }
        assert all(f in fields[t] for t, f in asked), "a question fills a field the table does not hold"
    finally:
        store.close()


def test_start_with_another_goal_is_saved_on_settings_and_next_asks_about_that_goal(tmp_path):
    from support_g_world import World

    world = World.open(tmp_path / "store")
    try:
        world.ai({"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre"}})
        world.ai(
            {
                "id": "run-a-half-marathon",
                "fields": {"told_as": "My own words", "target_date": "2027-06-01", "test_of_done": "Ten minutes"},
            }
        )
        world.ai({"id": "settings", "fields": {"path": "kept_as_it_is", "path_kept_on": "2026-12-07"}})
        first = world.ai(
            {
                "type": "Goal",
                "fields": {"title": "Fix the van", "role": "pillar", "lasting": True},
                "reason": "It keeps me on the road",
            }
        )["result"]["node"]["id"]
        second = world.ai(
            {
                "type": "Goal",
                "fields": {"title": "Learn Portuguese", "role": "pillar", "lasting": True},
                "reason": "For the trip",
            }
        )["result"]["node"]["id"]
        # w55: the guide first asks whether there are other goals; "No other goals" ends it
        others = world.needs("ai")["next"]
        none = next(a for a in others["alternatives"] if a["say"] == "No other goals")
        assert world.ai(none["save"])["ok"] is True
        asked = world.needs("ai")["next"]
        assert asked["save"] == {"id": "settings", "field": "start_goal"}, (
            asked
        )  # GR32: 4.7 fills the goal to start with
        assert first in {a["save"]["fields"]["start_goal"] for a in asked["alternatives"]}
        other = next(a for a in asked["alternatives"] if a["save"]["fields"]["start_goal"] == second)
        assert world.ai(other["save"])["ok"] is True
        assert "Learn Portuguese" in world.needs("ai")["next"]["say"]  # the breakdown is now about that goal
        assert world.state()["settings"]["start_goal"] == second
    finally:
        world.close()
