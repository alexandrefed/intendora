"""GR25 (Alexandre, 6 Dec): after a main-goal change, each goal that was around the old main goal is asked how it helps the new one, with "It doesn't: set it aside for later" and a third answer, "It's part of <old main goal>", which puts it in the old main goal's own block. Both doors, Chloe's case (walk w54).

The page's key is the alternative's own save (setup.js sends `other.save` as it is); the AI's `read_setup` carries the same three choices and saves the same body.
"""

import pytest
from support_g_checks import Snap
from support_g_world import World

REASONS = {
    "Revising": "It is what the exam tests.",
    "Past papers": "They show me the exam.",
    "Registration": "No registration, no exam.",
}
CLIMATE_REASON = "Without the bar I cannot practise climate law."
PART = "It's part of I want to pass the bar exam"


@pytest.fixture
def chloe(tmp_path):
    w = World.open(tmp_path / "store")
    ids = {}

    def made(name, title, reason=None, role="pillar"):
        body = {"type": "Goal", "fields": {"title": title, "role": role}}
        if reason:
            body["reason"] = reason
        out = w.ai(body)
        assert out["ok"] is True, out
        ids[name] = out["result"]["node"]["id"]

    made("bar", "I want to pass the bar exam", role="centre")
    made("climate", "Working in climate law", CLIMATE_REASON)
    for name, reason in REASONS.items():
        made(name, name, reason)
    w.ids = ids
    yield w
    w.close()


def live(world):
    return [k for k in Snap.of(world.store).links if k["kind"] == "SUPPORTS" and not k.get("ended_at")]


def assert_a_tree(world):
    parent = {}
    for k in live(world):
        assert k["from"] not in parent, f"{k['from']} has two live parents"
        parent[k["from"]] = k["to"]
    for start in parent:
        seen, at = {start}, parent.get(start)
        while at is not None:
            assert at not in seen, f"a live loop through {start}"
            seen.add(at)
            at = parent.get(at)


@pytest.mark.parametrize("who", ["ai", "page"])
def test_chloe_the_three_exam_goals_answer_part_of_the_bar_exam_on_either_door(chloe, who):
    ids = chloe.ids
    send = chloe.ai if who == "ai" else chloe.page
    chloe.page({"id": ids["climate"], "fields": {"role": "centre"}})
    answered = []
    for _ in range(4):  # the old main goal is asked too, in the ring's order; it is never offered itself as a block
        asked = chloe.needs(who)["next"]
        goal = chloe.node(asked["save"]["id"])
        assert (
            asked["save"]["field"] == "reason"
            and f"How does {goal['title']} help Working in climate law?" in asked["say"]
        )
        if goal["id"] == ids["bar"]:
            assert all("part of" not in c for c in asked["choices"]), asked["choices"]
            assert send({"id": ids["bar"], "reason": "The bar is the way in to climate law."})["ok"] is True
            continue
        assert PART in asked["choices"] and "It doesn't: set it aside for later" in asked["choices"], asked["choices"]
        third = next(a for a in asked["alternatives"] if a["say"] == PART)
        assert goal["title"] in REASONS and send(third["save"])["ok"] is True
        answered.append(goal["id"])
    assert set(answered) == {ids[n] for n in REASONS}
    assert_a_tree(chloe)
    for name in REASONS:
        assert [k["to"] for k in live(chloe) if k["from"] == ids[name]] == [ids["bar"]], name
        assert chloe.node(ids[name])["role"] == "pillar"
    assert_a_tree(chloe)
    assert [k["to"] for k in live(chloe) if k["from"] == ids["bar"]] == [ids["climate"]]
    assert len([k for k in live(chloe) if k["to"] == ids["bar"]]) == 3
    assert "main_goal_changed" not in chloe.needs(who), "nobody waits any more"


def test_set_aside_is_still_offered_and_the_third_answer_is_not_offered_without_a_change(chloe):
    ids = chloe.ids
    first = chloe.needs("page")["next"]
    assert PART not in (first.get("choices") or []), "no main goal changed: nothing to be part of"
    chloe.page({"id": ids["climate"], "fields": {"role": "centre"}})
    asked = chloe.needs("page")["next"]
    aside = next(a for a in asked["alternatives"] if a["say"] == "It doesn't: set it aside for later")
    assert aside["save"]["fields"] == {"role": "later"}
