"""Slice 2a: two carried-over file rules (architecture AD-18, AD-20, 7.7). Written by the tester.

1. `nodes[i].placement_reason_source`: whose words a waiting successor's reason is. Same vocabulary and rule id as a
   link's `reason_source`; accepted only beside a `placement_reason`.
2. `live`: accepted on the centre (and ignored there) and on a direct SUPPORTS child of the centre, refused on any
   other Goal with `live_is_only_for_a_related_goal`, at `nodes[i].live`. A Goal that still waits behind a
   predecessor is not yet a child of the centre, so `live` is refused there too (choice 6 of the slices plan).

Rule ids: `a_reason_source_is_person_suggested_or_not_yet_known` and `a_not_yet_known_reason_says_not_yet_known`
(AD-18, tested for links in step 1b), `an_unknown_key_is_refused`, `live_is_only_for_a_related_goal`.
Marked "derived" below: the path of the not-yet-known refusal (the source's own path, as for a link).
"""

import json

import pytest

from conftest import mod

RS = "a_reason_source_is_person_suggested_or_not_yet_known"
NYK = "a_not_yet_known_reason_says_not_yet_known"
UNKNOWN = "an_unknown_key_is_refused"
LIVE = "live_is_only_for_a_related_goal"
SUCCESSOR = "m-dinner-party-2"  # the demo's waiting successor, with a placement_reason
SRC = "placement_reason_source"


def problems(data):
    return mod("gridfile").validate(data)


def show(ps):
    return json.dumps(ps, indent=1)


def refused(d, rule, path):
    ps = problems(d)
    assert any(p["rule"] == rule and p["path"] == path for p in ps), f"expected {rule} at {path}; got:\n{show(ps)}"


def allowed(d):
    ps = problems(d)
    assert ps == [], f"expected no problems; got:\n{show(ps)}"


def ni(d, node_id):
    return next(i for i, n in enumerate(d["nodes"]) if n["id"] == node_id)


def node(d, node_id):
    return d["nodes"][ni(d, node_id)]


def goal(node_id, **kw):
    n = {"id": node_id, "type": "Goal", "title": node_id, "important": False, "urgent": False, "owner": "person",
         "role": "later", "test_of_done": "Done when it is done."}  # fmt: skip
    n.update(kw)
    return n


def supports(frm, to, position, rank=5):
    return {"type": "SUPPORTS", "from": frm, "to": to, "reason": "because", "position": position, "rank": rank}


# ---------------------------------------------------------------- the real fixtures stay valid
@pytest.mark.parametrize("name", ["demo", "build", "ohtani"])
def test_each_real_fixture_has_no_problems(request, name):
    allowed(request.getfixturevalue(name))


# ---------------------------------------------------------------- placement_reason_source: must allow
@pytest.mark.parametrize(
    "value", ["suggested:agent:orchestrator", "person", "suggested:system", "suggested:agent:a-1_b"]
)
def test_each_accepted_source_is_allowed_beside_a_placement_reason(demo, value):
    node(demo, SUCCESSOR)[SRC] = value
    allowed(demo)


def test_not_yet_known_is_allowed_with_exactly_the_text_not_yet_known(demo):
    node(demo, SUCCESSOR).update({"placement_reason": "Not yet known", SRC: "not_yet_known"})
    allowed(demo)


def test_a_source_is_allowed_on_a_waiting_goal_and_a_waiting_step_as_well(demo):
    demo["nodes"].append(goal("g-next", predecessor_id="g-pantry", placement_reason="It follows.", **{SRC: "person"}))
    demo["nodes"].append({"id": "s-next", "type": "Step", "title": "Next step", "important": False, "urgent": False,
                          "owner": "person", "predecessor_id": "s-clean-out", "placement_reason": "It follows.",
                          SRC: "suggested:agent:orchestrator"})  # fmt: skip
    allowed(demo)


# ---------------------------------------------------------------- placement_reason_source: must refuse
@pytest.mark.parametrize(
    "value", ["carried:l-x", "bogus", "Person", "suggested:", "suggested:agent:", "suggested:agent:Bad", ""]
)
def test_any_other_source_is_refused_at_its_path(demo, value):
    node(demo, SUCCESSOR)[SRC] = value
    refused(demo, RS, f"nodes[{ni(demo, SUCCESSOR)}].{SRC}")


@pytest.mark.parametrize("value", [5, True, ["person"], {"a": 1}])
def test_a_source_that_is_not_text_is_refused_at_its_path(demo, value):
    node(demo, SUCCESSOR)[SRC] = value
    path = f"nodes[{ni(demo, SUCCESSOR)}].{SRC}"
    ps = problems(demo)
    assert any(p["path"] == path and p["rule"] in (RS, "a_value_has_the_wrong_type") for p in ps), show(ps)


@pytest.mark.parametrize(
    "text", ["A second dinner shows the first one was not luck.", "not yet known", "Not yet known."]
)
def test_not_yet_known_with_any_other_text_is_refused(
    demo, text
):  # derived: the path is the source's own, as for a link
    node(demo, SUCCESSOR).update({"placement_reason": text, SRC: "not_yet_known"})
    refused(demo, NYK, f"nodes[{ni(demo, SUCCESSOR)}].{SRC}")


def test_a_source_with_no_placement_reason_is_an_unknown_key(demo):
    del node(demo, SUCCESSOR)["placement_reason"]
    node(demo, SUCCESSOR)[SRC] = "person"
    refused(demo, UNKNOWN, f"nodes[{ni(demo, SUCCESSOR)}].{SRC}")


def test_a_source_beside_a_null_placement_reason_is_an_unknown_key(demo):
    node(demo, SUCCESSOR)["placement_reason"] = None
    node(demo, SUCCESSOR)[SRC] = "person"
    refused(demo, UNKNOWN, f"nodes[{ni(demo, SUCCESSOR)}].{SRC}")


def test_a_source_on_a_node_that_never_had_a_placement_reason_is_an_unknown_key(demo):
    node(demo, "g-pantry")[SRC] = "person"
    refused(demo, UNKNOWN, f"nodes[{ni(demo, 'g-pantry')}].{SRC}")


def test_a_null_source_beside_a_placement_reason_is_allowed(demo):
    node(demo, SUCCESSOR)[SRC] = None  # null means not set (AD-18): the loader then derives it from who loads
    allowed(demo)


# ---------------------------------------------------------------- live: must refuse
@pytest.mark.parametrize("value", [True, False])
def test_live_on_a_goal_that_is_not_related_to_the_centre_is_refused(demo, value):
    demo["nodes"].append(goal("g-deep", live=value))
    demo["links"].append(supports("g-deep", "g-meals", None))  # a child of a related Goal, not of the centre
    refused(demo, LIVE, f"nodes[{ni(demo, 'g-deep')}].live")


def test_live_on_a_goal_that_waits_behind_a_predecessor_is_refused(demo):
    demo["nodes"].append(goal("g-next", predecessor_id="g-pantry", placement_reason="It follows.", live=True))
    refused(demo, LIVE, f"nodes[{ni(demo, 'g-next')}].live")


# ---------------------------------------------------------------- live: must allow
def test_the_same_deep_goal_without_live_is_allowed(demo):
    demo["nodes"].append(goal("g-deep"))
    demo["links"].append(supports("g-deep", "g-meals", None))
    allowed(demo)


def test_the_same_waiting_goal_without_live_is_allowed(demo):
    demo["nodes"].append(goal("g-next", predecessor_id="g-pantry", placement_reason="It follows."))
    allowed(demo)


@pytest.mark.parametrize("value", [True, False])
@pytest.mark.parametrize("position", [7, None], ids=["positioned", "positionless"])
def test_live_on_a_related_goal_is_allowed(demo, value, position):
    demo["nodes"].append(goal("g-related", live=value))
    demo["links"].append(supports("g-related", "g-kitchen", position))
    allowed(demo)


@pytest.mark.parametrize("value", [True, False])
def test_live_on_the_centre_is_accepted(demo, value):
    node(demo, "g-kitchen")["live"] = value
    allowed(demo)


def test_live_stays_accepted_on_the_related_goals_of_the_fixtures(demo, build, ohtani):
    for d in (demo, build, ohtani):
        centre = next(n["id"] for n in d["nodes"] if n.get("centre"))
        related = {x["from"] for x in d["links"] if x["type"] == "SUPPORTS" and x["to"] == centre}
        live_goals = [n["id"] for n in d["nodes"] if n["type"] == "Goal" and "live" in n and not n.get("centre")]
        assert live_goals and set(live_goals) <= related  # each fixture really carries `live` on related Goals
