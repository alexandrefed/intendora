"""Step 1b: the grid-file validator grows (architecture section 23, "Step 1b", items 1 to 12, plus the
review's finding 12 and the coordinator's `reason_source` on a link). Written by the tester; the builder never edits tests/.

Rule ids are the architecture's where it names one; the others are chosen here and listed in the tester's report:
    a_daily_schedule_takes_no_days, time_slots_mode_needs_time_slots, a_colour_is_a_hex_value,
    a_reason_source_is_person_suggested_or_not_yet_known.
"""

import json

import pytest

from conftest import mod

SEVEN = ("successes", "setbacks", "habits_in_the_way", "closest_done", "likely_story", "reference_case", "help_needed")
WRONG_TYPE = "a_value_has_the_wrong_type"
UNKNOWN = "an_unknown_key_is_refused"


# ---------------------------------------------------------------- helpers
def problems(data):
    return mod("gridfile").validate(data)


def show(ps):
    return json.dumps(ps, indent=1)


def has(ps, rule, path):
    return any(p["rule"] == rule and p["path"] == path for p in ps)


def refused(d, rule, path):
    ps = problems(d)
    assert has(ps, rule, path), f"expected rule {rule} at {path}; got:\n{show(ps)}"


def allowed(d):
    ps = problems(d)
    assert ps == [], f"expected no problems; got:\n{show(ps)}"


def ni(d, node_id):
    return next(i for i, n in enumerate(d["nodes"]) if n["id"] == node_id)


def node(d, node_id):
    return d["nodes"][ni(d, node_id)]


def li(d, frm, to, type_="SUPPORTS"):
    return next(
        i for i, x in enumerate(d["links"]) if x["type"] == type_ and x.get("from") == frm and x.get("to") == to
    )


def lb(d):
    return node(d, "g-kitchen")["look_back"]


def lbp(d, tail=""):
    return f"nodes[{ni(d, 'g-kitchen')}].look_back{tail}"


# ---------------------------------------------------------------- the real fixtures
def test_the_ohtani_grid_has_no_problems(ohtani):
    assert len(ohtani["nodes"]) == 76 and len(ohtani["links"]) == 74  # recounted from the file
    allowed(ohtani)


def test_the_build_grid_has_no_problems_and_its_four_waiting_successors_carry_a_reason(build):
    assert len(build["nodes"]) == 27 and len(build["links"]) == 22
    assert sorted(n["id"] for n in build["nodes"] if "placement_reason" in n) == [
        "m-arch",
        "m-box",
        "m-done",
        "m-stories",
    ]
    allowed(build)


def test_check_exits_0_on_the_ohtani_grid(cli):
    from conftest import OHTANI

    r = cli("check", OHTANI)
    assert r.returncode == 0, r.stdout + r.stderr


# ---------------------------------------------------------------- 1. the look-back record: its keys
def test_an_unknown_look_back_key_is_refused_naming_its_path(demo):
    lb(demo)["rogue"] = "x"
    refused(demo, UNKNOWN, lbp(demo, ".rogue"))


def test_a_look_back_with_all_seven_keys_is_allowed(demo):
    assert set(lb(demo)) == set(SEVEN)
    allowed(demo)


@pytest.mark.parametrize("key", SEVEN)
def test_each_look_back_key_may_be_null(demo, key):
    lb(demo)[key] = None
    allowed(demo)


# ---------------------------------------------------------------- 2. successes
@pytest.mark.parametrize("value", ["Two good weeks.", 5, {"what": "x"}])
def test_successes_that_are_not_a_list_are_refused(demo, value):
    lb(demo)["successes"] = value
    refused(demo, WRONG_TYPE, lbp(demo, ".successes"))


def test_a_success_entry_that_is_not_an_object_is_refused(demo):
    lb(demo)["successes"] = ["just text"]
    refused(demo, WRONG_TYPE, lbp(demo, ".successes[0]"))


def test_a_success_entry_with_another_key_is_refused(demo):
    lb(demo)["successes"][0]["why"] = "x"
    refused(demo, UNKNOWN, lbp(demo, ".successes[0].why"))


def test_a_success_what_that_is_not_text_is_refused(demo):
    lb(demo)["successes"][0]["what"] = 5
    refused(demo, WRONG_TYPE, lbp(demo, ".successes[0].what"))


@pytest.mark.parametrize("area", ["Mind", "sport", "", "daily life", 5])
def test_a_success_area_outside_the_four_is_refused(demo, area):
    lb(demo)["successes"][0]["area"] = area
    refused(demo, "a_success_area_is_mind_skills_health_or_daily_life", lbp(demo, ".successes[0].area"))


@pytest.mark.parametrize("area", ["mind", "skills", "health", "daily_life", None])
def test_each_success_area_and_null_is_allowed(demo, area):
    lb(demo)["successes"][0]["area"] = area
    allowed(demo)


def test_an_empty_list_of_successes_and_a_null_what_are_allowed(demo):
    lb(demo)["successes"] = []
    allowed(demo)
    lb(demo)["successes"] = [{"what": None, "area": None}]
    allowed(demo)


# ---------------------------------------------------------------- 3. setbacks
@pytest.mark.parametrize("value", ["Ordering in.", 5, ["x"]])
def test_setbacks_that_are_not_an_object_are_refused(demo, value):
    lb(demo)["setbacks"] = value
    refused(demo, WRONG_TYPE, lbp(demo, ".setbacks"))


def test_a_setbacks_object_with_another_key_is_refused(demo):
    lb(demo)["setbacks"]["cause"] = "x"
    refused(demo, UNKNOWN, lbp(demo, ".setbacks.cause"))


@pytest.mark.parametrize("key", ["what_happened", "differently"])
def test_a_setbacks_field_that_is_not_text_is_refused_and_null_is_allowed(demo, key):
    lb(demo)["setbacks"][key] = 5
    refused(demo, WRONG_TYPE, lbp(demo, f".setbacks.{key}"))
    lb(demo)["setbacks"][key] = None
    allowed(demo)


# ---------------------------------------------------------------- 4 and 5. the text fields, and no counts
@pytest.mark.parametrize("key", ["closest_done", "likely_story", "reference_case", "help_needed"])
def test_a_look_back_text_field_that_is_a_number_is_refused(demo, key):
    lb(demo)[key] = 5
    refused(demo, WRONG_TYPE, lbp(demo, f".{key}"))


def test_the_file_enforces_no_counts_on_successes_or_obstacles(demo):
    lb(demo)["successes"] = [{"what": f"s{i}", "area": "mind"} for i in range(5)]
    node(demo, "g-kitchen")["obstacles"] = [{"when": f"w{i}", "i_will": f"d{i}"} for i in range(5)]
    allowed(demo)


# ---------------------------------------------------------------- 6 to 8. placement_reason
def test_placement_reason_on_a_waiting_milestone_is_allowed(demo):
    n = node(demo, "m-dinner-party-2")
    assert n["predecessor_id"] and n["placement_reason"]
    allowed(demo)


def test_placement_reason_on_a_waiting_goal_and_a_waiting_step_is_allowed(demo):
    demo["nodes"].append({"id": "g-next", "type": "Goal", "title": "Next pantry goal", "important": False,
                          "urgent": False, "owner": "person", "role": "later", "test_of_done": "x",
                          "predecessor_id": "g-pantry", "placement_reason": "It follows the pantry."})  # fmt: skip
    demo["nodes"].append({"id": "s-next", "type": "Step", "title": "Next step", "important": False, "urgent": False,
                          "owner": "person", "predecessor_id": "s-clean-out", "placement_reason": "It follows."})  # fmt: skip
    allowed(demo)


@pytest.mark.parametrize("node_id", ["q-knife", "h-cook-supper"])
def test_placement_reason_on_a_quest_or_a_habit_is_an_unknown_key(demo, node_id):
    node(demo, node_id)["placement_reason"] = "x"
    refused(demo, UNKNOWN, f"nodes[{ni(demo, node_id)}].placement_reason")


@pytest.mark.parametrize("text", ["", "   ", "\t\n"])
def test_a_blank_placement_reason_is_refused(demo, text):
    node(demo, "m-dinner-party-2")["placement_reason"] = text
    refused(demo, "a_reason_cannot_be_empty", f"nodes[{ni(demo, 'm-dinner-party-2')}].placement_reason")


def test_a_placement_reason_that_is_not_text_is_refused_and_null_is_allowed(demo):
    path = f"nodes[{ni(demo, 'm-dinner-party-2')}].placement_reason"
    node(demo, "m-dinner-party-2")["placement_reason"] = 5
    refused(demo, WRONG_TYPE, path)
    node(demo, "m-dinner-party-2")["placement_reason"] = None
    allowed(demo)


@pytest.mark.parametrize("node_id", ["g-pantry", "s-buy-knife"])
def test_a_placement_reason_on_a_node_with_no_predecessor_is_refused(demo, node_id):
    node(demo, node_id)["placement_reason"] = "x"
    refused(demo, "a_placement_reason_is_only_for_a_waiting_successor", f"nodes[{ni(demo, node_id)}].placement_reason")


def test_a_placement_reason_on_a_successor_that_has_its_own_supports_link_is_refused(demo):
    demo["links"].append({"type": "SUPPORTS", "from": "m-dinner-party-2", "to": "g-kitchen", "reason": "r",
                          "position": None, "rank": 9})  # fmt: skip
    del node(demo, "m-dinner-party-2")["placement_reason"]
    allowed(demo)  # beside it: the same file without the reason is fine
    node(demo, "m-dinner-party-2")["placement_reason"] = "x"
    refused(demo, "a_placement_reason_is_only_for_a_waiting_successor",
            f"nodes[{ni(demo, 'm-dinner-party-2')}].placement_reason")  # fmt: skip


# ---------------------------------------------------------------- 9 and 10. purposes
def test_sentence_by_date_is_allowed_null_allowed_and_a_number_is_refused(demo):
    p = node(demo, "g-kitchen")["purposes"]
    assert p["sentence_by_date"]
    allowed(demo)
    p["sentence_by_date"] = None
    allowed(demo)
    p["sentence_by_date"] = 5
    refused(demo, WRONG_TYPE, f"nodes[{ni(demo, 'g-kitchen')}].purposes.sentence_by_date")


@pytest.mark.parametrize("value", [None, "mine", "expected"])
def test_whose_goal_mine_expected_or_null_is_allowed(demo, value):
    node(demo, "g-kitchen")["purposes"]["whose_goal"] = value
    allowed(demo)


@pytest.mark.parametrize("value", ["yours", "Mine", "one someone expects of you", ""])
def test_any_other_whose_goal_is_refused(demo, value):
    node(demo, "g-kitchen")["purposes"]["whose_goal"] = value
    refused(demo, "whose_goal_is_mine_or_expected", f"nodes[{ni(demo, 'g-kitchen')}].purposes.whose_goal")


# ---------------------------------------------------------------- 11. floor_date on the centre, the review weekday
def test_floor_date_on_the_centre_goal_is_allowed_and_a_bad_one_is_refused(demo):
    node(demo, "g-kitchen")["floor_date"] = "2027-02-01"
    allowed(demo)
    node(demo, "g-kitchen")["floor_date"] = "01/02/2027"
    refused(demo, "a_date_is_year_month_day", f"nodes[{ni(demo, 'g-kitchen')}].floor_date")


def test_a_review_weekday_that_disagrees_with_the_weekly_review_habit_is_refused(demo):
    assert node(demo, "h-review")["schedule"]["weekdays"] == ["sunday"]
    demo["settings"]["review_weekday"] = "monday"
    refused(demo, "the_review_weekday_must_agree_with_the_weekly_review_habit", "settings.review_weekday")


def test_a_review_weekday_that_agrees_or_is_null_is_allowed(demo):
    allowed(demo)  # sunday and sunday
    demo["settings"]["review_weekday"] = None
    allowed(demo)
    demo["settings"]["review_weekday"] = "monday"
    node(demo, "h-review")["schedule"]["weekdays"] = ["monday"]
    allowed(demo)


def test_the_build_grid_review_weekday_must_agree_too(build):
    build["settings"]["review_weekday"] = "monday"
    refused(build, "the_review_weekday_must_agree_with_the_weekly_review_habit", "settings.review_weekday")


# ---------------------------------------------------------------- finding 12
@pytest.mark.parametrize("key, value", [("weekdays", ["monday"]), ("nth", 2)])
def test_a_daily_schedule_with_days_is_refused(demo, key, value):
    node(demo, "h-cook-supper")["schedule"][key] = value
    refused(demo, "a_daily_schedule_takes_no_days", f"nodes[{ni(demo, 'h-cook-supper')}].schedule.{key}")


def test_a_daily_schedule_with_only_its_kind_is_allowed(demo):
    assert node(demo, "h-cook-supper")["schedule"] == {"kind": "daily"}
    allowed(demo)


@pytest.mark.parametrize("mode", ["time_slots", "slot"])
@pytest.mark.parametrize("slots", ["missing", []])
def test_time_slots_mode_with_no_slots_is_refused(demo, mode, slots):
    h = node(demo, "h-prep")
    h["mode"] = mode
    if slots == "missing":
        del h["time_slots"]
    else:
        h["time_slots"] = slots
    refused(demo, "time_slots_mode_needs_time_slots", f"nodes[{ni(demo, 'h-prep')}].time_slots")


def test_time_slots_mode_with_slots_and_count_mode_without_are_allowed(demo):
    assert node(demo, "h-prep")["mode"] == "time_slots" and node(demo, "h-prep")["time_slots"]
    assert node(demo, "h-cook-supper")["mode"] == "count" and node(demo, "h-cook-supper")["time_slots"] == []
    allowed(demo)


@pytest.mark.parametrize("colour", ["red", "#fff", "#12345g", "#1234567", "123456", "#12 456", ""])
def test_a_colour_that_is_not_a_six_digit_hex_value_is_refused(demo, colour):
    node(demo, "g-pantry")["colour"] = colour
    refused(demo, "a_colour_is_a_hex_value", f"nodes[{ni(demo, 'g-pantry')}].colour")


@pytest.mark.parametrize("colour", ["#3d4a9e", "#3D4A9E", None])  # the real grids use capitals
def test_a_hex_colour_in_either_case_and_null_are_allowed(demo, colour):
    node(demo, "g-pantry")["colour"] = colour
    allowed(demo)


# ---------------------------------------------------------------- the coordinator's addition: reason_source on a link
RS = "a_reason_source_is_person_suggested_or_not_yet_known"


@pytest.mark.parametrize(
    "value", ["person", "not_yet_known", "suggested:system", "suggested:agent:orchestrator", "suggested:agent:a-b"]
)
def test_each_accepted_reason_source_is_allowed_on_every_reasoned_link_type(demo, value):
    for typ, frm, to in (("SUPPORTS", "g-pantry", "g-kitchen"), ("REQUIRES", "m-dinner-party", "m-cook-three"),
                         ("BLOCKS", "m-shop-list", "m-dinner-party")):  # fmt: skip
        link = demo["links"][li(demo, frm, to, typ)]
        link["reason_source"] = value
        if value == "not_yet_known":
            link["reason"] = "Not yet known"
    allowed(demo)


@pytest.mark.parametrize("value", ["suggested:person", "suggested:", "suggested", "suggested:agent:", "carried:l-abc",
                                   "carried:", "Person", "someone", "", "suggested:Agent:x"])  # fmt: skip
def test_any_other_reason_source_is_refused_at_its_path(demo, value):
    k = li(demo, "g-pantry", "g-kitchen")
    demo["links"][k]["reason_source"] = value
    refused(demo, RS, f"links[{k}].reason_source")


@pytest.mark.parametrize("value", [None, 5, True, ["person"]])
def test_a_reason_source_that_is_not_text_is_refused(demo, value):
    k = li(demo, "g-pantry", "g-kitchen")
    demo["links"][k]["reason_source"] = value
    ps = problems(demo)
    assert any(p["path"] == f"links[{k}].reason_source" and p["rule"] in (RS, WRONG_TYPE) for p in ps), show(ps)


def test_not_yet_known_as_a_source_with_any_other_reason_text_is_refused(demo):
    k = li(demo, "g-pantry", "g-kitchen")
    demo["links"][k]["reason_source"] = "not_yet_known"
    refused(demo, RS, f"links[{k}].reason_source")
    demo["links"][k]["reason"] = "Not yet known"
    allowed(demo)  # beside it: with the matching text it is fine


def test_the_reason_text_not_yet_known_with_no_source_is_allowed(demo):
    k = li(demo, "g-pantry", "g-kitchen")
    demo["links"][k]["reason"] = "Not yet known"
    allowed(demo)


def test_a_step_of_link_has_no_reason_source(demo):
    k = next(i for i, x in enumerate(demo["links"]) if x["type"] == "STEP_OF")
    demo["links"][k]["reason_source"] = "person"
    refused(demo, UNKNOWN, f"links[{k}].reason_source")


# ---------------------------------------------------------------- the seam: a Habit cannot be the blocker (derived)
def test_the_validator_also_refuses_a_habit_as_the_blocker(mini):
    mini["links"].append({"type": "REQUIRES", "from": "m-a", "to": "h-a", "reason": "x"})
    mini["links"].append({"type": "BLOCKS", "from": "h-b", "to": "m-a", "reason": "x"})
    n = len(mini["links"])
    ps = problems(mini)
    assert has(ps, "a_habit_cannot_be_a_blocker", f"links[{n - 2}]"), show(ps)
    assert has(ps, "a_habit_cannot_be_a_blocker", f"links[{n - 1}]"), show(ps)


def test_a_habit_may_be_the_one_that_is_blocked(mini):
    mini["links"].append({"type": "REQUIRES", "from": "h-a", "to": "m-a", "reason": "x"})
    mini["links"].append({"type": "BLOCKS", "from": "m-a", "to": "h-b", "reason": "x"})
    allowed(mini)
