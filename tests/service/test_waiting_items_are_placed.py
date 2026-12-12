"""During the setup a pillar or an item named without its reason has its square and its place in the day at once, and its reason is still asked for.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_waiting_items_are_placed.py

One meaning: a node waits for its reason when it holds `waits_for_id`, linked or not. Its link then carries no reason (`reason_source` `not_asked`).
"""

import random
from datetime import timedelta

from support_g_checks import Snap
from support_g_world import Person, run_to_finished

from intendora.ops import day as day_mod

CENTRE = {"type": "Goal", "fields": {"title": "Learn to sail a small boat", "role": "centre"}}
SKIPPED = {"type": "Goal", "fields": {"title": "Reading the wind and water", "role": "pillar"}}
UNKNOWN = "Not yet known"


def made(out):
    assert out["ok"] is True, out
    return out["result"]["node"]["id"]


def start(world):
    centre = made(world.ai(CENTRE))
    world.ai({"id": centre, "fields": {"told_as": "I want to sail a small boat"}})
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
    return centre


def links_of(world, node_id):
    return [
        k
        for k in Snap.of(world.store).links
        if k["kind"] == "SUPPORTS" and k["from"] == node_id and not k.get("ended_at")
    ]


def cells_holding(world, node_id, day=None):
    body = day_mod.read_day(world.store, actor="person", via="web", day=day, now=world.clock)
    return [c for c in body["cells"] if c.get("node_id") == node_id]


def asks_for_the_reason_of(world, node_id):
    asked = world.needs("ai")["next"]
    return asked is not None and asked["save"] == {"id": node_id, "field": "reason"}


def test_1_a_pillar_without_a_reason_is_linked_at_once_and_is_in_the_day(world):
    centre = start(world)
    pillar = made(world.ai(SKIPPED))
    (link,) = links_of(world, pillar)
    assert (link["to"], link["reason"], link["reason_source"]) == (centre, "", "not_asked")
    assert world.node(pillar)["waits_for_id"] == centre
    assert cells_holding(world, pillar), "the pillar has no square in the day"


def test_2_the_same_question_is_asked_for_it(world):
    centre = start(world)
    pillar = made(world.ai(SKIPPED))
    asked = world.needs("ai")["next"]
    assert asked["save"] == {"id": pillar, "field": "reason"}, asked["save"]
    assert asked["say"].startswith(f"How does {SKIPPED['fields']['title']} help {world.node(centre)['title']}?")
    assert asked["not_yet_known"] is True


def test_3_its_reason_lands_on_the_same_link_and_the_wait_ends(world):
    centre = start(world)
    pillar = made(world.ai(SKIPPED))
    (before,) = links_of(world, pillar)
    world.ai({"id": pillar, "reason": "A sailor who cannot read the wind goes nowhere"})
    (after,) = links_of(world, pillar)
    assert after["id"] == before["id"], "the reason made a second link"
    assert (after["to"], after["reason"], after["reason_source"]) == (
        centre,
        "A sailor who cannot read the wind goes nowhere",
        "person",
    )
    assert "waits_for_id" not in world.node(pillar)
    assert not asks_for_the_reason_of(world, pillar)


def test_4_not_yet_known_is_the_answer_too(world):
    start(world)
    pillar = made(world.ai(SKIPPED))
    (before,) = links_of(world, pillar)
    world.ai({"id": pillar, "reason": UNKNOWN})
    (after,) = links_of(world, pillar)
    assert after["id"] == before["id"]
    assert after["reason_source"] == "not_yet_known"
    assert "waits_for_id" not in world.node(pillar)


def test_5_a_step_due_tomorrow_under_a_waiting_pillar_is_in_tomorrows_day(world):
    start(world)
    pillar = made(world.ai(SKIPPED))
    world.ai({"id": "settings", "fields": {"start_goal": pillar}})
    tomorrow = (world.clock.date() + timedelta(days=1)).isoformat()
    step = made(
        world.ai(
            {
                "type": "Step",
                "under": pillar,
                "fields": {"title": "Watch the harbour flags", "due_date": tomorrow},
            }
        )
    )
    (link,) = links_of(world, step)
    assert (link["to"], link["reason_source"]) == (pillar, "not_asked")
    assert world.node(step)["waits_for_id"] == pillar
    cells = cells_holding(world, step, day=tomorrow)
    assert cells, "the step is not in tomorrow's day"
    body = day_mod.read_day(world.store, actor="person", via="web", day=tomorrow, now=world.clock)
    state = next(n for n in body["nodes"] if n["node_id"] == step)
    assert state.get("target") == 1, state


def test_6_the_setup_cannot_finish_while_one_waits(world):
    start(world)
    pillar = made(world.ai(SKIPPED))
    assert world.needs("ai")["finished"] is False
    world.ai({"id": "settings", "fields": {"start_goal": pillar}})
    step = made(world.ai({"type": "Step", "under": pillar, "fields": {"title": "Watch the harbour flags"}}))
    assert world.node(step)["waits_for_id"] == pillar
    assert world.needs("ai")["finished"] is False


def test_7_a_waiting_pillar_set_aside_for_later_has_no_link_and_no_square(world):
    start(world)
    pillar = made(world.ai(SKIPPED))
    world.ai({"id": pillar, "fields": {"role": "later"}})
    assert links_of(world, pillar) == []
    assert "waits_for_id" not in world.node(pillar)
    assert cells_holding(world, pillar) == []
    assert not asks_for_the_reason_of(world, pillar)


def test_8_after_the_setup_is_finished_nothing_changes(world):
    rng = random.Random(3)
    run_to_finished(world, rng, Person(rng, "one_goal"))
    pillar = next(n["id"] for n in world.state()["nodes"] if n.get("role") == "pillar")
    item = made(
        world.ai(
            {
                "type": "Milestone",
                "under": pillar,
                "fields": {
                    "title": "Sail across the bay",
                    "test_of_done": "I land on the far side",
                    "target_date": "2027-06-01",
                },
            }
        )
    )
    (link,) = links_of(world, item)
    assert link["reason_source"] == "not_asked"
    assert "waits_for_id" not in world.node(item)
