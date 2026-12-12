"""K1 (no Keep) and the native half of K2, server side. Written by the tester (kt); the builders never edit it.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_k_nokeep.py

Checks 1 to 12 of the no-Keep change (the page's check 13 is in tests/browser/test_k_setup_screen.py). Each check puts the refusal first and the allowed call beside it, so a check that refuses everything cannot pass.

Derived (the plan gives the behaviour, not the shapes; the builders were told):
  * a setup node is final at its first save: it carries `Node`, its `status` is never `draft`, and it needs no call but `save`.
  * a ring goal saved without the person's reason has no SUPPORTS link at all; `next` then asks `{"id": <goal>, "field": "reason"}` with the words "How does <goal> help <centre>?" and the one choice "It doesn't: set it aside for later", whose alternative sets the goal's role to `later`.
  * a save that carries a `reason` for a goal around the centre makes the link, `reason_source: person`.
  * the read of `next` (`needs`) has no `groups` and no `waiting` key, and no word "Keep" in anything a person or the AI reads.
  * a centre needs `centre: true` on its node for the day read to find it, as Keep set it; a link with no square takes the lowest free one at link time.
"""

import random
from zoneinfo import ZoneInfo

import pytest
from support_g_checks import Snap
from support_g_world import NOW, Person, refusal_of, run_to_finished

from conftest import mod

CENTRE = {"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre"}}
RING = {"type": "Goal", "fields": {"title": "Fix the van", "role": "pillar"}}
CHOICE = "It doesn't: set it aside for later"


def made(out):
    assert out["ok"] is True, out
    return out["result"]["node"]["id"]


def live_links_to(world, target):
    return [
        k for k in Snap.of(world.store).links if k["kind"] == "SUPPORTS" and k["to"] == target and not k.get("ended_at")
    ]


def day_ids(world):
    body = mod("ops.day").read_day(world.store, day=NOW.date(), now=NOW)
    nodes = body["nodes"]
    return {n["node_id"] for n in nodes} if isinstance(nodes, list) else set(nodes)


def day_state(world, node_id):
    body = mod("ops.day").read_day(world.store, day=NOW.date(), now=NOW)
    nodes = body["nodes"]
    found = [n for n in nodes if n["node_id"] == node_id] if isinstance(nodes, list) else [nodes[node_id]]
    assert found, f"{node_id} is not in the day read"
    return found[0]


# ---------------------------------------------------------------- 1: every save is final at once
@pytest.mark.parametrize("door", ["ai", "page"])
def test_1_a_save_during_the_setup_is_final_writes_no_event_and_is_in_the_day_read(world, door):
    call = getattr(world, door)
    centre = made(call(CENTRE))
    refused = refusal_of(world.ai, {"type": "Goal", "fields": {"title": "Another main goal", "role": "centre"}})
    assert refused.rule == "the_main_goal_changes_in_the_app", (
        "an AI still cannot take the centre from the goal that holds it"
    )
    ring = made(call({**RING, "reason": "It keeps me on the road"}))
    for node_id in (centre, ring):
        node = world.node(node_id)
        assert node["is_node"] is True, f"{node_id} has no `Node` label after its first save"
        assert node.get("status") != "draft", f"{node_id} is a draft: there is no Keep to make it anything else"
    assert world.events() == 0, "a save during the setup writes no History event"
    assert {centre, ring} <= day_ids(world), "a saved node is not in the day read"


def test_1_beside_it_a_save_after_the_setup_is_finished_writes_its_event(world):
    rng = random.Random(3)
    run_to_finished(world, rng, Person(rng, "one_goal"))
    before = world.events()
    centre = next(n["id"] for n in world.state()["nodes"] if n.get("role") == "centre")
    made(world.ai({"type": "Habit", "under": centre, "fields": {"title": "Stretch for five minutes"}}))
    assert world.events() == before + 1


# ---------------------------------------------------------------- 2: the person's reason is the confirmation of a link
def test_2_a_ring_goal_saved_without_a_reason_waits_on_its_square_and_next_asks_how_it_helps(world):
    centre = made(world.ai(CENTRE))
    world.ai(
        {"id": centre, "fields": {"told_as": "I want to run a half"}}
    )  # GR7: the centre's own words, then the path, come first
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
    ring = made(world.ai(RING))
    (link,) = live_links_to(world, centre)
    assert (link["from"], link["reason"], link["reason_source"]) == (ring, "", "not_asked")
    assert world.node(ring)["waits_for_id"] == centre
    assert world.node(ring)["role"] == "pillar"
    asked = world.needs("ai")["next"]
    assert asked["save"] == {"id": ring, "field": "reason"}, asked["save"]
    assert "How does Fix the van help Run a half marathon?" in asked["say"], asked["say"]
    assert asked["choices"] == [CHOICE]
    assert asked["alternatives"] == [{"say": CHOICE, "save": {"id": ring, "fields": {"role": "later"}}}]


def test_2_beside_it_the_persons_reason_makes_the_link_as_theirs(world):
    centre = made(world.ai(CENTRE))
    ring = made(world.ai(RING))
    world.ai({"id": ring, "reason": "It keeps me on the road"})
    (link,) = live_links_to(world, centre)
    assert (link["from"], link["reason"], link["reason_source"]) == (ring, "It keeps me on the road", "person")
    again = world.needs("ai")["next"]
    assert again is None or again["save"] != {"id": ring, "field": "reason"}, "the reason is asked again"


def test_2_a_save_that_carries_a_reason_at_once_makes_the_link_at_once(world):
    centre = made(world.ai(CENTRE))
    ring = made(world.ai({**RING, "reason": "It keeps me on the road"}))
    (link,) = live_links_to(world, centre)
    assert (link["from"], link["reason_source"]) == (ring, "person")


def test_2_not_yet_known_is_not_a_reason_for_a_goal_around_the_main_goal_and_the_refusal_points_to_setting_it_aside(
    world,
):
    centre = made(world.ai(CENTRE))
    refused = refusal_of(world.ai, {**RING, "reason": "Not yet known"})
    assert refused.rule == "a_goal_around_the_main_goal_needs_its_reason"
    assert "set it aside for later" in refused.fix
    assert live_links_to(world, centre) == [], "a Not yet known reason made a link"
    assert world.store.query("MATCH (g:Goal {title: 'Fix the van'}) RETURN g.id AS id") == [], (
        "the refused goal was saved"
    )


def test_2_setting_a_goal_aside_is_always_accepted_and_it_is_never_linked(world):
    centre = made(world.ai(CENTRE))
    ring = made(world.ai(RING))
    world.ai({"id": ring, "fields": {"role": "later"}})
    assert world.node(ring)["role"] == "later" and live_links_to(world, centre) == []


# ---------------------------------------------------------------- 4: Settings is made by the first save
def test_4_the_first_save_makes_the_settings_with_the_apps_time_zone_and_a_second_save_leaves_it(world):
    assert world.state()["settings"] == {}, "the world was not blank"
    made(world.ai(CENTRE))
    settings = world.state()["settings"]
    assert settings, "the first save made no Settings"
    assert settings["time_zone"] == mod("ops.context").DEFAULT_SETTINGS["time_zone"], settings
    ZoneInfo(settings["time_zone"])
    assert settings["day_start"] == mod("model").DEFAULT_DAY_START
    made(world.ai({**RING, "reason": "It keeps me on the road"}))
    later = world.state()["settings"]
    # what the person has met is kept in the Settings and grows with the squares they save; everything else stays as the first save made it
    assert {k: v for k, v in later.items() if k != "met"} == {k: v for k, v in settings.items() if k != "met"}, (
        "a later save changed the Settings"
    )


# ---------------------------------------------------------------- 5: the lowest free square
def test_5_a_node_linked_without_a_square_takes_the_lowest_free_square_and_a_taken_square_is_refused(world):
    centre = made(world.ai(CENTRE))

    def squares():
        return {k["from"]: k.get("position") for k in live_links_to(world, centre)}

    first = made(world.ai({**RING, "reason": "one", "square": "top right"}))
    refused = refusal_of(
        world.ai,
        {**RING, "fields": {"title": "Sell the van", "role": "pillar"}, "reason": "two", "square": "top right"},
    )
    assert refused.rule == "one_node_per_position_under_a_parent"
    second = made(world.ai({"type": "Goal", "fields": {"title": "Learn Spanish", "role": "pillar"}, "reason": "three"}))
    third = made(world.ai({"type": "Goal", "fields": {"title": "Read more", "role": "pillar"}, "reason": "four"}))
    habit = made(world.ai({"type": "Habit", "under": centre, "fields": {"title": "Stretch for five minutes"}}))
    assert squares() == {first: 3, second: 1, third: 2, habit: 4}, squares()


# ---------------------------------------------------------------- 6: the setup finishes without a Keep
def test_6_the_setup_finishes_by_the_save_that_completes_the_last_field_and_no_keep_is_called(world):
    made(world.ai(CENTRE))
    assert world.needs("ai")["finished"] is False
    assert world.state()["settings"].get("setup_complete_on") is None
    rng = random.Random(1)
    run_to_finished(world, rng, Person(rng, "one_goal"))
    assert world.needs("ai")["finished"] is True
    assert str(world.state()["settings"]["setup_complete_on"])[:10] == NOW.date().isoformat()
    assert not [c for c in world.calls if c[0] == "keep"], "the run called Keep"


def test_6_beside_it_a_goal_that_waits_for_its_reason_is_not_finished(world):
    rng = random.Random(2)
    run_to_finished(world, rng, Person(rng, "many_goals"))
    ring = next(n["id"] for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "pillar")
    world.page({"id": ring, "fields": {"role": "centre"}})
    needs = world.needs("page")
    assert needs["finished"] is False and needs["next"]["save"].get("field") == "reason"


# ---------------------------------------------------------------- 7: remove during the setup
def test_7_during_the_setup_an_ai_removes_a_step_but_not_the_centre_a_note_or_a_goal_with_something_under_it(world):
    centre = made(world.ai(CENTRE))
    ring = made(world.ai({**RING, "reason": "It keeps me on the road"}))
    note = made(world.ai({"type": "Note", "fields": {"title": "Maybe learn the cello"}}))
    world.ai(
        {"id": "settings", "fields": {"start_goal": ring}}
    )  # GR22: the goal to start with comes before a breakdown
    step = made(
        world.ai(
            {"type": "Step", "under": ring, "reason": "It starts the repair", "fields": {"title": "Call the garage"}}
        )
    )
    assert refusal_of(world.ai_remove, {"id": centre}).rule == "the_main_goal_changes_in_the_app"
    assert refusal_of(world.ai_remove, {"id": note}).rule == "a_note_is_never_erased_by_an_ai"
    assert refusal_of(world.ai_remove, {"id": ring}).rule == "something_sits_under_it"
    assert step in day_ids(world), "a saved step is not in the day read, so removing it is not removing a final node"
    world.ai_remove({"id": step})
    assert step not in {n["id"] for n in world.state()["nodes"]} and step not in day_ids(world)
    assert world.events() == 0, "a removal during the setup leaves History events behind"


def test_7_after_the_setup_an_ai_remove_is_refused_and_nothing_is_lost(world):
    rng = random.Random(4)
    run_to_finished(world, rng, Person(rng, "one_goal"))
    habit = next(n["id"] for n in world.state()["nodes"] if n["type"] == "Habit")
    before = world.count_nodes()
    refusal_of(world.ai_remove, {"id": habit})
    assert world.count_nodes() == before


# ---------------------------------------------------------------- 8: a Habit with no days is not due
def test_8_a_habit_saved_without_days_is_on_the_day_with_a_target_of_zero_and_one_with_days_is_due(world):
    centre = made(world.ai(CENTRE))
    none = made(world.ai({"type": "Habit", "under": centre, "fields": {"title": "Read ten pages"}}))
    daily = made(
        world.ai({"type": "Habit", "under": centre, "fields": {"title": "Walk after supper", "schedule": "daily"}})
    )
    assert day_state(world, none)["target"] == 0, "a Habit with no days is due on the day"
    assert day_state(world, daily)["target"] == 1


# ---------------------------------------------------------------- 9: the guide is not reseeded in the middle of a setup
def test_9_the_guide_is_kept_while_a_setup_node_exists_and_the_setup_is_not_finished(world):
    store = world.store
    store.query("MATCH (g:Guide {key: 'guide'}) SET g.version = '2.0.11'")
    store.query("MATCH (q:GuideQuestion {key: '1.1b'}) SET q.why = 'OLD WORDS'")
    made(world.ai(CENTRE))
    store.query(
        "MATCH (n) WHERE n.status = 'draft' SET n.status = 'kept' RETURN count(n) AS n"
    )  # a no-op once a save is final: it makes the old code's draft look like a final node
    mod("schema").ensure(store)
    why = store.query("MATCH (q:GuideQuestion {key: '1.1b'}) RETURN q.why AS w")[0]["w"]
    assert why == "OLD WORDS", "a restart replaced the guide in the middle of a setup"
    store.query("MERGE (s:Settings {key: 'settings'}) SET s.setup_complete_on = '2026-12-07' RETURN s.key AS key")
    mod("schema").ensure(store)
    why = store.query("MATCH (q:GuideQuestion {key: '1.1b'}) RETURN q.why AS w")[0]["w"]
    assert why != "OLD WORDS", "a finished setup keeps an old guide for ever"


# ---------------------------------------------------------------- 10: rules Relate holds, named in plain words
def rule_of(exc):
    return mod("ops.result").error_body(exc)["error"]["rule"]


def test_10_a_goal_saved_without_a_role_is_refused_by_relate_under_its_own_name_and_one_with_a_role_is_stored(world):
    with pytest.raises(Exception) as caught:  # noqa: PT011  (the refusal is Relate's own, whatever its class)
        world.ai({"type": "Goal", "fields": {"title": "A goal with no role"}})
    assert rule_of(caught.value) == "a_goal_needs_a_role"
    assert made(world.ai(CENTRE))


def test_10_the_two_new_constraints_exist_and_a_wrong_square_is_refused_under_its_name(world):
    store = world.store
    names = {r["name"] for r in store.query("SHOW CONSTRAINTS")}
    assert {"a_goal_needs_a_role", "a_square_is_a_number"} <= names, names
    store.query("CREATE (:Goal:Node {id: 'x-ok', title: 'x', role: 'ring', target_date: '2027-10'}) RETURN 1 AS n")
    centre = made(world.ai(CENTRE))
    with pytest.raises(Exception) as caught:  # noqa: PT011
        store.query(
            "MATCH (a:Goal {id: 'x-ok'}), (b:Goal {id: $c}) CREATE (a)-[:SUPPORTS {id: 'l-x', reason: 'r', position: 'left'}]->(b) RETURN 1 AS n",
            {"c": centre},
        )
    assert rule_of(caught.value) == "a_square_is_a_number"
