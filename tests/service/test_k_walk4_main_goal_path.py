"""Walk w53 (round 4), the main-goal change that had no button: the refusal names a path that ends at "Make this the main goal".

GR22 + GR19: the AI cannot retitle the centre; the refusal says to save the new goal as a Goal for later with its date, and the person taps the key on its card. The new centre keeps its own first words as `told_as`, so the question for them is not asked again.
"""

import pytest
from support_g_world import World, refusal_of

NEW = "Road half marathon in 1h35 on 18 April 2027"


@pytest.fixture
def sam(tmp_path):
    """The centre and four ring goals, as in Sam's walk."""
    w = World.open(tmp_path / "store")
    w.ids = {}
    for name, role in (
        ("centre", "centre"),
        ("endurance", "pillar"),
        ("downhill", "pillar"),
        ("gear", "pillar"),
        ("logistics", "pillar"),
    ):
        body = {"type": "Goal", "fields": {"title": f"{name} goal", "role": role}}
        if role == "pillar":
            body["reason"] = f"{name} helps the centre"
        out = w.ai(body)
        assert out["ok"] is True, out
        w.ids[name] = out["result"]["node"]["id"]
    yield w
    w.close()


def test_the_refusal_names_the_path_that_ends_at_the_key_and_the_path_works_on_both_doors(sam):
    ids = sam.ids
    refusal = refusal_of(sam.ai, {"id": ids["centre"], "fields": {"title": NEW}})
    assert refusal.rule == "the_main_goal_changes_in_the_app"
    said = " ".join(str(x) for x in vars(refusal).values())
    assert "role later" in said and "Make this the main goal" in said, said
    assert "as a Note meanwhile" not in said, said
    assert sam.node(ids["centre"])["title"] == "centre goal"
    # the AI saves as the refusal says
    saved = sam.ai({"type": "Goal", "fields": {"title": NEW, "role": "later", "target_date": "2027-04-18"}})
    assert saved["ok"] is True, saved
    new = saved["result"]["node"]["id"]
    assert sam.node(new)["role"] == "later"
    # the page's key is on this goal's card: it is a Goal, not a Note
    assert sam.node(new)["type"] == "Goal"
    # the person taps it
    sam.page({"id": new, "fields": {"role": "centre"}})
    assert sam.node(new)["role"] == "centre" and sam.node(ids["centre"])["role"] == "pillar"
    assert sam.node(new)["told_as"] == NEW, "the first words are kept, not asked again"
    nxt = sam.needs("ai")["next"]
    assert nxt and "own words" not in nxt["say"], nxt
    assert "help" in nxt["say"], nxt
    sam.ai({"id": ids["endurance"], "reason": "The aerobic base is the same."})
    for name in ("downhill", "gear", "logistics"):
        sam.page({"id": ids[name], "fields": {"role": "later"}})
    assert sam.node(ids["endurance"])["role"] == "pillar"
    assert sam.node(new)["told_as"] == NEW


def test_a_told_as_the_person_gave_is_not_overwritten(sam):
    saved = sam.ai(
        {
            "type": "Goal",
            "fields": {"title": NEW, "role": "later", "target_date": "2027-04-18", "told_as": "I want a half"},
        }
    )
    new = saved["result"]["node"]["id"]
    sam.page({"id": new, "fields": {"role": "centre"}})
    assert sam.node(new)["told_as"] == "I want a half"


def test_a_goal_for_later_with_no_date_is_a_note_with_no_key(sam):
    saved = sam.ai({"type": "Goal", "fields": {"title": NEW, "role": "later"}})
    assert saved["result"]["node"]["type"] == "Note"
