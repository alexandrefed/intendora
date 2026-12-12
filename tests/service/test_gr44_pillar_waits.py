"""GR44 (release 0.3.4): a pillar the person names without its reason is saved, sits linked to the main goal with no reason asked yet, and is asked again before the setup can finish.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_gr44_pillar_waits.py

Shaped like walk W8: "Getting it read by real kids and edited" named, its reason skipped.
"""

import random

from support_g_checks import ALL, Snap
from support_g_world import Person, run_to_finished

CENTRE = {"type": "Goal", "fields": {"title": "Write a children's book", "role": "centre"}}
SKIPPED = {"type": "Goal", "fields": {"title": "Getting it read by kids", "role": "pillar"}}
OTHER = {
    "type": "Goal",
    "fields": {"title": "The pictures", "role": "pillar"},
    "reason": "Small children want pictures",
}
UNKNOWN = "Not yet known"


def made(out):
    assert out["ok"] is True, out
    return out["result"]["node"]["id"]


def start(world):
    centre = made(world.ai(CENTRE))
    world.ai({"id": centre, "fields": {"told_as": "I want to write a book"}})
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


def test_1_a_pillar_saved_without_a_reason_waits_for_its_reason_on_its_square(world):
    centre = start(world)
    pillar = made(world.ai(SKIPPED))
    assert world.node(pillar)["role"] == "pillar"
    waits_on_its_square(world, pillar, centre)


def test_1_a_blank_reason_and_the_not_asked_marker_wait_too(world):
    centre = start(world)
    for n, reason in enumerate(("", "   ", "not_asked")):
        body = {**SKIPPED, "fields": {**SKIPPED["fields"], "title": f"Pillar {n}"}, "reason": reason}
        pillar = made(world.ai(body))
        waits_on_its_square(world, pillar, centre)  # a blank reason is none


def test_2_next_asks_how_it_helps_the_main_goal_and_it_shows_under_the_main_goal(world):
    centre = start(world)
    pillar = made(world.ai(SKIPPED))
    asked = world.needs("ai")["next"]
    assert asked["save"] == {"id": pillar, "field": "reason"}, asked["save"]
    assert asked["say"].startswith("How does Getting it read by kids help Write a children's book?")
    assert asked["not_yet_known"] is True
    listed = next(n for n in world.needs("ai")["nodes"] if n["id"] == pillar)
    assert listed["under"]["id"] == centre


def test_3_the_persons_reason_links_it_and_the_wait_ends(world):
    centre = start(world)
    pillar = made(world.ai(SKIPPED))
    world.ai({"id": pillar, "reason": "Real readers tell me what a child enjoys"})
    (link,) = links_of(world, pillar)
    assert (link["to"], link["reason_source"]) == (centre, "person")
    assert "waits_for_id" not in world.node(pillar)
    asked = world.needs("ai")["next"]
    assert asked is None or asked["save"] != {"id": pillar, "field": "reason"}


def test_3_beside_it_not_yet_known_links_it_too(world):
    centre = start(world)
    pillar = made(world.ai(SKIPPED))
    world.ai({"id": pillar, "reason": UNKNOWN})
    (link,) = links_of(world, pillar)
    assert (link["to"], link["reason_source"]) == (centre, "not_yet_known")
    assert "waits_for_id" not in world.node(pillar)


def test_3_beside_it_saving_the_same_pillar_again_with_its_reason_finds_the_waiting_one(world):
    centre = start(world)
    pillar = made(world.ai(SKIPPED))
    again = made(world.ai({**SKIPPED, "reason": "Real readers tell me what a child enjoys"}))
    assert again == pillar
    assert [k["to"] for k in links_of(world, pillar)] == [centre]


def test_4_a_waiting_pillar_is_asked_first_and_blocks_finished(world):
    start(world)
    pillar = made(world.ai(SKIPPED))
    made(world.ai(OTHER))
    needs = world.needs("ai")
    assert needs["finished"] is False
    assert needs["next"]["save"] == {"id": pillar, "field": "reason"}
    ALL[20](Snap.of(world.store), False)
    import pytest
    from support_g_checks import Violation

    with pytest.raises(Violation):
        ALL[20](Snap.of(world.store), True)


def test_5_after_the_setup_is_finished_nothing_changes(world):
    rng = random.Random(3)
    run_to_finished(world, rng, Person(rng, "one_goal"))
    pillar = made(world.ai({"type": "Goal", "fields": {"title": "A pillar after the setup", "role": "pillar"}}))
    assert "waits_for_id" not in world.node(pillar), "after the setup a pillar without a reason was made to wait"


def test_6_the_walker_check_refuses_a_finished_setup_with_a_pillar_linked_without_a_reason_or_still_waiting(world):
    import pytest
    from support_g_checks import Violation

    centre = start(world)
    pillar = made(world.ai(SKIPPED))
    with pytest.raises(Violation):
        ALL[20](Snap.of(world.store), True)  # still waiting
    world.store.query(
        "MATCH (p {id: $p}), (c {id: $c}) REMOVE p.waits_for_id CREATE (p)-[:SUPPORTS {id: 'l1', reason: '', reason_source: 'not_asked'}]->(c) RETURN p.id AS id",
        {"p": pillar, "c": centre},
    )
    with pytest.raises(Violation):
        ALL[20](Snap.of(world.store), True)  # linked with no reason


def test_7_a_change_of_main_goal_moves_the_wait_to_the_new_main_goal_and_the_new_one_waits_for_nothing(world):
    start(world)
    waiting = made(world.ai(SKIPPED))
    other = made(world.ai(OTHER))
    world.page({"id": other, "fields": {"role": "centre"}})
    assert world.node(other).get("waits_for_id") is None
    assert world.node(waiting)["waits_for_id"] == other
    world.ai(
        {"id": "settings", "fields": {"path": "kept_as_it_is"}}
    )  # the new main goal asks where the person is first
    asked = world.needs("ai")["next"]
    assert asked["save"] == {"id": waiting, "field": "reason"}


def test_7_beside_it_a_waiting_pillar_set_aside_for_later_waits_no_more(world):
    start(world)
    pillar = made(world.ai(SKIPPED))
    world.ai({"id": pillar, "fields": {"role": "later"}})
    assert world.node(pillar).get("waits_for_id") is None
    asked = world.needs("ai")["next"]
    assert asked is None or asked["save"] != {"id": pillar, "field": "reason"}
