"""Walk w52 (round 3), the main-goal change that left a loop: the store of the walk, rebuilt, and the four rules it broke.

R1 / GR8: a ring goal made the main goal ends its link to the old centre (the reason kept as `reason_was`); the old centre hangs under the new one only after the person's answer.
GR19: no node has two live SUPPORTS parents and no live SUPPORTS loop can be written, by any path (`links.check_rules`; Relate's constraints are uniqueness, existence and type, none follows a path).
GR22: an old reason never moves onto a new link; the words the AI is told match the keys the page has.
"""

from pathlib import Path

import pytest
from support_g_checks import Snap
from support_g_world import World, refusal_of

from conftest import mod

BAR_REASON = "Without the bar I can't do climate law at all, so the bar is a means."
REVISING_REASON = "It's simply what the exam tests. If I don't know the core subjects thoroughly, I can't pass."
JS = Path(__file__).resolve().parents[2] / "src" / "intendora" / "web" / "static" / "js" / "setup.js"


@pytest.fixture
def walk(tmp_path):
    """The store of walk w52 just before the tap: the bar exam is the centre, climate law and revising are ring goals, revising holds a milestone, a step and a habit."""
    w = World.open(tmp_path / "store")
    ids = {}

    def made(name, body):
        out = w.ai(body)
        assert out["ok"] is True, out
        ids[name] = out["result"]["node"]["id"]

    made("bar", {"type": "Goal", "fields": {"title": "I want to pass the bar exam in July 2027", "role": "centre"}})
    made(
        "climate",
        {"type": "Goal", "fields": {"title": "Working in climate law", "role": "pillar"}, "reason": BAR_REASON},
    )
    made(
        "revising",
        {
            "type": "Goal",
            "fields": {"title": "Revising the core subjects", "role": "pillar"},
            "reason": REVISING_REASON,
        },
    )
    w.set_setting("start_goal", ids["revising"])  # the start goal is chosen before anything is broken down
    made(
        "milestone",
        {
            "type": "Milestone",
            "under": ids["revising"],
            "reason": "It is how I know I have covered it all",  # GR39: an item without the person's reason is not linked
            "fields": {"title": "Every topic read once", "test_of_done": "Notes"},
        },
    )
    made(
        "step",
        {
            "type": "Step",
            "under": ids["milestone"],
            "reason": "It sets the date",
            "fields": {"title": "Book the mock exam"},
        },
    )
    made(
        "habit",
        {
            "type": "Habit",
            "under": ids["revising"],
            "reason": "It keeps me at it",
            "fields": {"title": "Ten questions a morning"},
        },
    )
    w.ids = ids
    yield w
    w.close()


def live(world):
    return [k for k in Snap.of(world.store).links if k["kind"] == "SUPPORTS" and not k.get("ended_at")]


def ended(world, frm):
    return [k for k in Snap.of(world.store).links if k["kind"] == "SUPPORTS" and k.get("ended_at") and k["from"] == frm]


def assert_a_tree(world):
    """One live parent per node, and no live chain that comes back to where it began."""
    parent = {}
    for k in live(world):
        assert k["from"] not in parent, f"{k['from']} has two live parents: {parent[k['from']]} and {k['to']}"
        parent[k["from"]] = k["to"]
    for start in parent:
        seen, at = {start}, parent.get(start)
        while at is not None:
            assert at not in seen, f"a live loop through {start}"
            seen.add(at)
            at = parent.get(at)


def test_1_the_tap_ends_the_link_to_the_old_centre_and_leaves_no_loop_whatever_the_ai_saves_after(walk):
    ids = walk.ids
    assert (
        refusal_of(walk.ai, {"id": ids["climate"], "fields": {"role": "centre"}}).rule
        == "the_main_goal_changes_in_the_app"
    )
    walk.page({"id": ids["climate"], "fields": {"role": "centre"}})
    assert walk.node(ids["climate"])["role"] == "centre" and walk.node(ids["bar"])["role"] == "pillar"
    assert [(k["from"], k["to"]) for k in live(walk) if k["to"] in (ids["climate"], ids["bar"])] == [], (
        "a goal is attached before the person answered"
    )
    assert BAR_REASON in walk.node(ids["climate"])["reason_was"], "the old reason is lost"
    assert REVISING_REASON in walk.node(ids["revising"])["reason_was"]
    assert ended(walk, ids["climate"]), "the link of the new centre to the old one is not kept as history"
    # the person answers for the old centre, then for revising; the AI saves their words after each
    walk.ai({"id": ids["bar"], "reason": "The bar is the way in: I qualify first, then I practise."})
    walk.ai({"id": ids["revising"], "reason": "I do the revising to be allowed to do the work."})
    assert_a_tree(walk)
    assert {(k["from"], k["to"]) for k in live(walk) if k["to"] == ids["climate"]} == {
        (ids["bar"], ids["climate"]),
        (ids["revising"], ids["climate"]),
    }
    assert [k for k in live(walk) if k["from"] == ids["climate"]] == [], "the centre still hangs under a goal"
    assert [k["to"] for k in live(walk) if k["from"] == ids["habit"]] == [ids["revising"]], (
        "what sat under revising moved with it"
    )


def test_2_the_page_asks_before_it_attaches_and_a_goal_set_aside_stays_unattached(walk):
    ids = walk.ids
    walk.page({"id": ids["climate"], "fields": {"role": "centre"}})
    asked = walk.needs("page")["next"]
    assert asked["save"].get("field") == "reason" and "help Working in climate law?" in asked["say"], asked
    walk.page({"id": asked["save"]["id"], "fields": {"role": "later"}})
    assert asked["save"]["id"] not in {k["from"] for k in live(walk)}
    assert_a_tree(walk)


@pytest.mark.parametrize("who", ["ai", "page"])
def test_2b_the_read_after_a_centre_change_says_who_hangs_where_and_who_waits(walk, who):
    ids = walk.ids
    walk.page({"id": ids["climate"], "fields": {"role": "centre"}})
    read = walk.needs(who)
    said = read["start"]
    assert "Under it now: nothing yet" in said and "Waiting for the person's answer" in said, said
    assert set(read["main_goal_changed"]["waiting"]) == {
        walk.node(ids["bar"])["title"],
        walk.node(ids["revising"])["title"],
    }
    assert "kept as history" in said and "gone" not in said.lower() and "move" not in said.lower()
    walk.page({"id": ids["bar"], "reason": "It is the way in."})
    assert "Under it now: I want to pass" in walk.needs(who)["start"]
    walk.page({"id": ids["revising"], "reason": "It is what the work is built on."})
    assert "main_goal_changed" not in walk.needs(who), "nobody waits any more"


def test_3_a_loop_is_refused_and_a_second_parent_is_not_by_the_one_place_link_writes_go_through(walk):
    ids = walk.ids
    links = mod("ops.links")

    def check(child, parent):
        walk.store.transaction(
            lambda tx: links.check_rules(
                tx, "SUPPORTS", child, parent, {"reason": "because", "reason_source": "person"}
            )
        )

    check(ids["revising"], ids["climate"])  # GR27: a second live parent is a feature; only a loop is refused
    assert refusal_of(check, ids["bar"], ids["bar"]).rule == "a_link_never_closes_a_loop"
    assert refusal_of(check, ids["bar"], ids["climate"]).rule == "a_link_never_closes_a_loop", (
        "the centre under its own ring goal"
    )
    check(ids["climate"], ids["bar"])  # the link it already has is no loop
    check(ids["revising"], ids["bar"])


def test_4_an_old_reason_never_moves_to_a_new_link_through_the_ai_door(walk):
    ids = walk.ids
    walk.page({"id": ids["climate"], "fields": {"role": "centre"}})
    for goal, old in (("revising", REVISING_REASON), ("bar", BAR_REASON)):
        refused = refusal_of(walk.ai, {"id": ids[goal], "reason": old})
        assert refused.rule == "an_old_reason_is_not_a_new_answer"
        assert [k for k in live(walk) if k["from"] == ids[goal]] == [], "the old reason was written onto a new link"
    done = walk.ai({"id": ids["revising"], "reason": "It is how I get to the climate work."})
    assert done["ok"] is True
    (link,) = [k for k in live(walk) if k["from"] == ids["revising"]]
    assert link["reason"] == "It is how I get to the climate work." and link["reason_source"] == "person"
    assert REVISING_REASON in walk.node(ids["revising"])["reason_was"], "the history was lost"
    # the page door is the person's own: the same words typed by them are theirs
    walk.page({"id": ids["bar"], "reason": BAR_REASON})
    assert {k["reason_source"] for k in live(walk) if k["from"] == ids["bar"]} == {"person"}
    assert_a_tree(walk)


def test_5_a_refusal_never_sends_a_person_to_a_key_the_page_lacks(walk):
    ids = walk.ids
    page_js = JS.read_text()
    said = {
        "goal": refusal_of(walk.ai, {"id": ids["revising"], "under": ids["climate"]}).message,
        "step": refusal_of(walk.ai, {"id": ids["step"], "under": ids["revising"]}).message,
        "milestone": refusal_of(walk.ai, {"id": ids["milestone"], "under": ids["bar"]}).message,
        "habit": refusal_of(walk.ai, {"id": ids["habit"], "under": ids["bar"]}).message,
    }
    walk.page({"id": ids["climate"], "fields": {"role": "centre"}})
    said["centre"] = refusal_of(walk.ai, {"id": ids["bar"], "fields": {"role": "centre"}}).message
    for name, words in said.items():
        for key in ("Move under another pillar", "Make this the main goal"):
            if key in words:
                assert f'"{key}"' in page_js, f"{name}: the AI is sent to '{key}', which the page does not draw"
    for name in ("goal", "step", "milestone"):
        assert "move" not in said[name].lower(), f"{name}: {said[name]}"
    assert "Move under another pillar" in said["habit"] and "Make this the main goal" in said["centre"]
