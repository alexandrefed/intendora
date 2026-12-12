"""GR45 (release 0.3.4): a Milestone, Step, Quest or Habit saved during the setup directly under the main goal without the person's reason waits for it on its square and is asked how it helps, as under a pillar (GR39) or for a pillar (GR44).

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_gr45_main_goal_item_waits.py

Shaped like walk W2: the milestone "selling out 40 portions on the first day" saved under the main goal, finished with `not_asked`.
"""

import pytest
from support_g_checks import ALL, Snap, Violation

CENTRE = {"type": "Goal", "fields": {"title": "Open a food stall", "role": "centre"}}
MILESTONE = {"type": "Milestone", "fields": {"title": "Selling out 40 portions"}}


def made(out):
    assert out["ok"] is True, out
    return out["result"]["node"]["id"]


def start(world):
    centre = made(world.ai(CENTRE))
    world.ai({"id": centre, "fields": {"told_as": "I want to open a stall"}})
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
    return centre


def links_of(world, node_id):
    return [
        k
        for k in Snap.of(world.store).links
        if k["kind"] == "SUPPORTS" and k["from"] == node_id and not k.get("ended_at")
    ]


def waits_on_its_square(world, node_id, parent):
    """The node is linked once to its parent with no reason asked yet, and holds the mark that its reason is still to be asked."""
    (link,) = links_of(world, node_id)
    assert (link["to"], link["reason_source"], link["reason"]) == (parent, "not_asked", "")
    assert world.node(node_id)["waits_for_id"] == parent


def save(world, centre, **extra):
    return made(world.ai({**MILESTONE, "under": centre, **extra}))


@pytest.mark.parametrize("reason", [None, "", "   ", "not_asked"])
def test_1_a_milestone_under_the_main_goal_without_a_reason_waits_for_its_reason(world, reason):
    centre = start(world)
    extra = {} if reason is None else {"reason": reason}
    milestone = save(world, centre, **extra)
    waits_on_its_square(world, milestone, centre)  # a blank reason is none


@pytest.mark.parametrize(
    "item",
    [
        {"type": "Step", "fields": {"title": "Ring the market office"}},
        {"type": "Quest", "fields": {"title": "Find a pitch", "result": "A pitch is booked"}},
    ],
)
def test_1_beside_it_a_step_or_quest_waits_too(world, item):
    centre = start(world)
    saved = made(world.ai({**item, "under": centre}))
    waits_on_its_square(world, saved, centre)


def test_2_next_asks_how_it_helps_the_main_goal(world):
    centre = start(world)
    milestone = save(world, centre)
    asked = world.needs("ai")["next"]
    assert asked["save"] == {"id": milestone, "field": "reason"}, asked["save"]
    assert asked["say"].startswith("How does Selling out 40 portions help Open a food stall?")
    assert asked["not_yet_known"] is True


def test_3_the_reason_links_it_and_not_yet_known_links_it_too(world):
    centre = start(world)
    one = save(world, centre)
    world.ai({"id": one, "reason": "A sold-out day tells me the price is right"})
    (link,) = links_of(world, one)
    assert (link["to"], link["reason_source"]) == (centre, "person")
    assert "waits_for_id" not in world.node(one)
    two = made(world.ai({**MILESTONE, "fields": {"title": "Another"}, "under": centre}))
    world.ai({"id": two, "reason": "Not yet known"})
    (link,) = links_of(world, two)
    assert (link["to"], link["reason_source"]) == (centre, "not_yet_known")


def test_4_with_a_reason_it_is_linked_at_once(world):
    centre = start(world)
    milestone = save(world, centre, reason="It proves the price")
    assert [k["to"] for k in links_of(world, milestone)] == [centre]
    assert "waits_for_id" not in world.node(milestone)


def test_5_the_walker_check_refuses_a_finished_setup_with_such_an_item_waiting_or_linked_without_a_reason(world):
    centre = start(world)
    milestone = save(world, centre)
    with pytest.raises(Violation):
        ALL[20](Snap.of(world.store), True)  # still waiting
    world.store.query(
        "MATCH (p {id: $p}), (c {id: $c}) REMOVE p.waits_for_id CREATE (p)-[:SUPPORTS {id: 'l1', reason: '', reason_source: 'not_asked'}]->(c) RETURN p.id AS id",
        {"p": milestone, "c": centre},
    )
    with pytest.raises(Violation):
        ALL[20](Snap.of(world.store), True)  # linked with no reason


def test_6_a_habit_of_the_main_goal_is_its_own_routine_and_is_linked_at_once(world):
    centre = start(world)
    habit = made(world.ai({"type": "Habit", "fields": {"title": "Taste the soup"}, "under": centre}))
    assert [k["to"] for k in links_of(world, habit)] == [centre]
    assert "waits_for_id" not in world.node(habit)
