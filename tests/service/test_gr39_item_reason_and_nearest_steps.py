"""GR39 (release 0.3.4): what the AI skipped in walk w59 is now the app's rule.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_gr39_item_reason_and_nearest_steps.py

1. During the setup an item (Milestone, Step, Quest, Habit) saved under a pillar or a milestone without the person's reason waits for it on its square, and the next question asks how it helps what it was saved under; a later save with the reason lands on the same link. After the setup nothing changes.
2. The setup does not finish until the starting pillar's nearest milestone has at least as many Steps as its daily number, or the person said "not yet known" for its steps.
"""

import random

from support_g_checks import ALL, Snap
from support_g_world import Person, run_to_finished

CENTRE = {"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre"}}
PILLAR = {"type": "Goal", "fields": {"title": "Get faster", "role": "pillar"}, "reason": "Speed is the point"}
UNKNOWN = "Not yet known"


def made(out):
    assert out["ok"] is True, out
    return out["result"]["node"]["id"]


def start(world):
    centre = made(world.ai(CENTRE))
    world.ai({"id": centre, "fields": {"told_as": "I want to run a half"}})
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
    pillar = made(world.ai(PILLAR))
    world.ai({"id": "settings", "fields": {"start_goal": pillar}})
    return centre, pillar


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


def milestone(world, pillar, **extra):
    fields = {
        "title": "Run ten kilometres",
        "test_of_done": "A watch shows ten kilometres",
        "target_date": "2027-03-01",
        **extra,
    }
    return made(world.ai({"type": "Milestone", "under": pillar, "fields": fields}))


# ---------------------------------------------------------------- 1: an item without the person's reason waits on its square
def test_1_a_milestone_saved_without_a_reason_waits_and_next_asks_how_it_helps(world):
    _centre, pillar = start(world)
    item = milestone(world, pillar)
    waits_on_its_square(world, item, pillar)
    asked = world.needs("ai")["next"]
    assert asked["save"] == {"id": item, "field": "reason"}, asked["save"]
    assert asked["say"] == "How does Run ten kilometres help Get faster?", asked["say"]


def test_1_a_blank_reason_and_the_not_asked_marker_wait_too(world):
    _centre, pillar = start(world)
    for reason in ("", "   ", "not_asked"):
        item = made(
            world.ai({"type": "Step", "under": pillar, "reason": reason, "fields": {"title": f"Lace up {len(reason)}"}})
        )
        waits_on_its_square(world, item, pillar)  # a blank reason is none


def test_1_beside_it_the_persons_reason_links_it_later_and_the_question_is_not_asked_again(world):
    _centre, pillar = start(world)
    item = milestone(world, pillar)
    world.ai({"id": item, "reason": "It is the finish line of getting faster"})
    (link,) = links_of(world, item)
    assert (link["to"], link["reason_source"]) == (pillar, "person")
    asked = world.needs("ai")["next"]
    assert asked is None or asked["save"] != {"id": item, "field": "reason"}, "the reason is asked again"
    assert "waits_for_id" not in world.node(item), "a linked item still waits"


def test_1_beside_it_a_save_that_carries_the_reason_links_every_kind_at_once(world):
    _centre, pillar = start(world)
    near = made(
        world.ai(
            {
                "type": "Milestone",
                "under": pillar,
                "reason": "It proves the speed",
                "fields": {"title": "Run ten", "test_of_done": "Ten on a watch", "target_date": "2027-03-01"},
            }
        )
    )
    step = made(world.ai({"type": "Step", "under": near, "reason": "It is the start", "fields": {"title": "Lace up"}}))
    habit = made(
        world.ai(
            {
                "type": "Habit",
                "under": pillar,
                "reason": "Practice makes speed",
                "fields": {"title": "Run on Monday", "minimum": "Ten minutes"},
            }
        )
    )
    for node_id in (near, step, habit):
        assert len(links_of(world, node_id)) == 1, f"{node_id} was not linked"


def test_1_beside_it_not_yet_known_is_the_persons_answer_and_links_an_item(world):
    _centre, pillar = start(world)
    step = made(world.ai({"type": "Step", "under": pillar, "reason": UNKNOWN, "fields": {"title": "Lace up"}}))
    (link,) = links_of(world, step)
    assert link["reason_source"] == "not_yet_known"


def test_1_after_the_setup_is_finished_nothing_changes(world):
    rng = random.Random(3)
    run_to_finished(world, rng, Person(rng, "one_goal"))
    centre = next(n["id"] for n in world.state()["nodes"] if n.get("role") == "centre")
    habit = made(world.ai({"type": "Habit", "under": centre, "fields": {"title": "Stretch for five minutes"}}))
    assert len(links_of(world, habit)) == 1
    pillar = next(n["id"] for n in world.state()["nodes"] if n.get("role") == "pillar")
    step = made(world.ai({"type": "Step", "under": pillar, "fields": {"title": "Fill the bottle"}}))
    assert len(links_of(world, step)) == 1, "after the setup an item without a reason was left unlinked"


# ---------------------------------------------------------------- 2: the nearest milestone needs its steps
def answer_until(world, stop, calls=250):
    """The person answers each question as the walks do, until `stop(next)` is true or the setup has nothing to ask; returns the last `next`."""
    from support_g_world import body_for

    person = Person(random.Random(11), "one_goal")
    for _ in range(calls):
        needs = world.needs("ai")
        nxt = needs["next"]
        if nxt is None or stop(nxt):
            return needs
        world.ai(body_for(world, person, nxt["save"], role="pillar" if nxt["save"].get("type") == "Goal" else None))
    raise AssertionError("the setup never stopped asking")


def steps_under(world, node_id):
    return [k for k in Snap.of(world.store).links if k["kind"] == "SUPPORTS" and k["to"] == node_id]


def test_2_a_nearest_milestone_with_a_daily_number_of_three_is_asked_for_steps_until_it_has_three(world):
    _centre, pillar = start(world)
    near = milestone(world, pillar, daily_target=3)
    world.ai({"id": near, "reason": "It is the finish line"})
    asked_for_steps = []

    def stop(nxt):
        if "For the nearest milestone:" in nxt["say"] and nxt["save"].get("under") == near:
            asked_for_steps.append(len(steps_under(world, near)))
        return False

    needs = answer_until(world, stop)
    assert needs["finished"] is True
    assert asked_for_steps, "the nearest milestone was never asked for its steps"
    assert len(steps_under(world, near)) >= 3, "the setup finished with fewer steps than the daily number"
    assert asked_for_steps[0] < 3
    ALL[21](Snap.of(world.store), world.state()["settings"], True)
    ALL[20](Snap.of(world.store), True)


def test_2_beside_it_the_check_refuses_fewer_steps_than_the_daily_number_and_lets_enough_through(world):
    import pytest
    from support_g_checks import Violation

    _centre, pillar = start(world)
    near = milestone(world, pillar, daily_target=2)
    world.ai({"id": near, "reason": "It is the finish line"})
    made(world.ai({"type": "Step", "under": near, "reason": "First", "fields": {"title": "Lace up"}}))
    with pytest.raises(Violation):
        ALL[21](Snap.of(world.store), world.state()["settings"], True)
    made(world.ai({"type": "Step", "under": near, "reason": "Second", "fields": {"title": "Walk to the corner"}}))
    ALL[21](Snap.of(world.store), world.state()["settings"], True)


def test_2_beside_it_not_yet_known_said_for_its_steps_lets_it_go_without_steps(world):
    _centre, pillar = start(world)
    near = milestone(world, pillar, daily_target=3)
    world.ai({"id": near, "reason": "It is the finish line"})

    def stop(nxt):
        return "For the nearest milestone:" in nxt["say"] and nxt["save"].get("under") == near

    answer_until(world, stop)
    world.ai({"type": "Note", "fields": {"title": "I do not know the steps yet"}})
    assert "steps" in world.node(near)["not_yet_known"]
    needs = answer_until(
        world, lambda nxt: "For the nearest milestone:" in nxt["say"] and nxt["save"].get("under") == near
    )
    assert needs["finished"] is True and len(steps_under(world, near)) == 0
    ALL[21](Snap.of(world.store), world.state()["settings"], True)
