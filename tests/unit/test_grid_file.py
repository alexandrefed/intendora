"""Step 1: the grid file `intendora-grid/1` is validated as a whole, with no store.

Every must-refuse case names its rule id and its JSON path. Beside them sit must-allow cases, so a validator that refuses
everything cannot pass. Rule ids are the architecture's where it names one (7.7), otherwise chosen here and listed in the
tester's report; the builder implements exactly these.
"""

import json

import pytest

from conftest import mod


# ---------------------------------------------------------------- helpers
def problems(data):
    return mod("gridfile").validate(data)


def has(ps, rule, path):
    return any(p["rule"] == rule and p["path"] == path for p in ps)


def show(ps):
    return json.dumps(ps, indent=1)


def ni(d, node_id):
    """Index of a node in nodes[]."""
    for i, n in enumerate(d["nodes"]):
        if n["id"] == node_id:
            return i
    raise KeyError(node_id)


def node(d, node_id):
    return d["nodes"][ni(d, node_id)]


def li(d, frm, to, type_="SUPPORTS"):
    """Index of a link in links[]."""
    for i, link in enumerate(d["links"]):
        if link["type"] == type_ and link.get("from") == frm and link.get("to") == to:
            return i
    raise KeyError((frm, to))


def refused(d, rule, path):
    ps = problems(d)
    assert has(ps, rule, path), f"expected rule {rule} at {path}; got:\n{show(ps)}"


def allowed(d):
    ps = problems(d)
    assert ps == [], f"expected no problems; got:\n{show(ps)}"


def rename(d, old, new):
    node(d, old)["id"] = new
    for n in d["nodes"]:
        if n.get("predecessor_id") == old:
            n["predecessor_id"] = new
    for link in d["links"]:
        for k in ("from", "to", "step", "quest"):
            if link.get(k) == old:
                link[k] = new
    d["settings"]["worst_day"] = [new if x == old else x for x in d["settings"]["worst_day"]]


def new_goal(node_id, **kw):
    n = {"id": node_id, "type": "Goal", "title": node_id, "important": False, "urgent": False, "owner": "person"}
    n.update({"live": True, "role": "later", "test_of_done": "done when it is done"})
    n.update(kw)
    return n


def supports(frm, to, position, rank=1, reason="because"):
    return {"type": "SUPPORTS", "from": frm, "to": to, "reason": reason, "position": position, "rank": rank}


# ---------------------------------------------------------------- the fixtures themselves (must-allow)
def test_the_demo_fixture_has_no_problems(demo):
    assert len(demo["nodes"]) == 19 and len(demo["links"]) == 19  # the fixture did not silently shrink
    allowed(demo)


def test_the_project_build_grid_has_no_problems(build):
    assert len(build["nodes"]) == 27 and len(build["links"]) == 22
    allowed(build)


def test_the_build_grid_without_its_role_is_still_valid_but_the_role_is_there(build):
    h = node(build, "h-weekly")
    assert h["role"] == "weekly_review"
    del h["role"]
    allowed(build)


# ---------------------------------------------------------------- format and top-level keys
@pytest.mark.parametrize("value", ["intendora-grid/2", "goal-grid/1", "", None])
def test_a_wrong_format_is_refused(demo, value):
    demo["format"] = value
    refused(demo, "the_file_names_its_format", "format")


def test_a_missing_format_is_refused(demo):
    del demo["format"]
    refused(demo, "the_file_names_its_format", "format")


def test_an_unknown_top_level_key_is_refused_naming_it(demo):
    demo["rogue_key"] = 1
    refused(demo, "an_unknown_key_is_refused", "rogue_key")


def test_the_top_level_note_is_allowed(demo):
    assert isinstance(demo["note"], str) and demo["note"]
    allowed(demo)


# ---------------------------------------------------------------- the centre
def test_the_centre_without_a_test_of_done_is_refused(demo):
    centre = node(demo, "g-kitchen")
    del centre["test_of_done"]
    refused(demo, "the_centre_needs_a_test_of_done", f"nodes[{ni(demo, 'g-kitchen')}].test_of_done")


def test_a_goal_marked_ongoing_is_refused(demo):
    node(demo, "g-health")["ongoing"] = True
    refused(demo, "an_unknown_key_is_refused", f"nodes[{ni(demo, 'g-health')}].ongoing")


def test_a_pillar_has_no_test_of_done_in_a_file(demo):
    g = node(demo, "g-health")
    assert g.get("role") != "later" and "test_of_done" not in g and not g.get("centre")
    allowed(demo)


def test_no_centre_is_refused(demo):
    del node(demo, "g-kitchen")["centre"]
    ps = problems(demo)
    assert any(p["rule"] == "there_is_exactly_one_centre" for p in ps), show(ps)


def test_two_centres_are_refused(demo):
    node(demo, "g-meals")["centre"] = True
    ps = problems(demo)
    assert any(p["rule"] == "there_is_exactly_one_centre" for p in ps), show(ps)


# ---------------------------------------------------------------- required fields by type
def test_a_milestone_without_a_target_date_is_refused(demo):
    del node(demo, "m-cook-three")["target_date"]
    refused(demo, "a_milestone_needs_a_date", f"nodes[{ni(demo, 'm-cook-three')}].target_date")


def test_a_milestone_without_a_test_of_done_is_refused(demo):
    del node(demo, "m-cook-three")["test_of_done"]
    refused(demo, "a_milestone_needs_a_test_of_done", f"nodes[{ni(demo, 'm-cook-three')}].test_of_done")


def test_a_quest_without_a_result_is_refused(demo):
    del node(demo, "q-knife")["result"]
    refused(demo, "a_quest_needs_a_result", f"nodes[{ni(demo, 'q-knife')}].result")


def test_a_habit_without_a_minimum_is_refused(demo):
    del node(demo, "h-cook-supper")["minimum"]
    refused(demo, "a_habit_needs_a_minimum", f"nodes[{ni(demo, 'h-cook-supper')}].minimum")


@pytest.mark.parametrize("field", ["title", "important"])
def test_null_on_a_required_field_is_refused_with_its_path(demo, field):
    node(demo, "g-pantry")[field] = None
    refused(demo, "a_required_field_cannot_be_null", f"nodes[{ni(demo, 'g-pantry')}].{field}")


def test_null_on_optional_node_fields_is_allowed(demo):
    g = node(demo, "g-guests")
    assert g["floor"] is None and g["stretch"] is None and g["target_date"] is None
    node(demo, "g-pantry")["target_date"] = None
    node(demo, "g-pantry")["description"] = None
    allowed(demo)


def test_null_on_optional_settings_is_allowed(demo):
    s = demo["settings"]
    assert s["daily_time"] is None and s["grid_time_and_place"] is None and s["morning_sentence"] is None
    s["worst_day_note"] = None
    s["agent_company"] = None
    allowed(demo)


# ---------------------------------------------------------------- reasons
@pytest.mark.parametrize("reason", ["", "   ", "\t \n"])
def test_an_empty_or_blank_reason_on_supports_is_refused(demo, reason):
    k = li(demo, "g-pantry", "g-kitchen")
    demo["links"][k]["reason"] = reason
    refused(demo, "a_reason_cannot_be_empty", f"links[{k}].reason")


def test_an_empty_reason_on_requires_is_refused(demo):
    k = li(demo, "m-dinner-party", "m-cook-three", "REQUIRES")
    demo["links"][k]["reason"] = " "
    refused(demo, "a_reason_cannot_be_empty", f"links[{k}].reason")


def test_a_missing_reason_is_refused(demo):
    k = li(demo, "g-pantry", "g-kitchen")
    del demo["links"][k]["reason"]
    refused(demo, "a_link_needs_a_reason", f"links[{k}].reason")


def test_a_short_plain_reason_is_allowed(demo):
    k = li(demo, "g-pantry", "g-kitchen")
    demo["links"][k]["reason"] = "x"
    allowed(demo)


# ---------------------------------------------------------------- positions and ranks
@pytest.mark.parametrize("position", [9, 0, -1])
def test_a_position_outside_1_to_8_is_refused(demo, position):
    k = li(demo, "g-pantry", "g-kitchen")
    demo["links"][k]["position"] = position
    refused(demo, "a_position_is_1_to_8", f"links[{k}].position")


@pytest.mark.parametrize("position", [1, 8])
def test_the_edges_of_the_range_are_allowed(demo, position):
    k = li(demo, "s-clean-out", "g-pantry")
    demo["links"][k]["position"] = position
    allowed(demo)


def test_a_duplicate_position_under_one_parent_is_refused(demo):
    k = li(demo, "g-pantry", "g-kitchen")
    demo["links"][k]["position"] = 1  # g-meals already has 1 under g-kitchen
    refused(demo, "one_node_per_position_under_a_parent", f"links[{k}].position")


def test_the_same_position_under_different_parents_is_allowed(demo):
    positions = {}
    for link in demo["links"]:
        if link["type"] == "SUPPORTS" and link["position"] == 1:
            positions.setdefault(link["to"], 0)
    assert len(positions) >= 3  # position 1 is used under several parents in the fixture
    allowed(demo)


def test_nine_positioned_children_under_one_parent_are_refused(demo):
    # Eight positions exist, so a ninth positioned child is a position 9 or a duplicate: either is a refusal at that link.
    extra = []
    for i, pos in enumerate([7, 8, 1]):  # g-kitchen already holds 1..6
        extra.append(new_goal(f"g-extra-{i}"))
        extra.append(supports(f"g-extra-{i}", "g-kitchen", pos, rank=10 + i))
    demo["nodes"] += [e for e in extra if "type" in e and e["type"] == "Goal"]
    demo["links"] += [e for e in extra if e["type"] == "SUPPORTS"]
    ps = problems(demo)
    ninth = len(demo["links"]) - 1
    ok = {
        "a_position_is_1_to_8",
        "one_node_per_position_under_a_parent",
        "a_parent_has_at_most_eight_positioned_children",
    }
    assert any(p["rule"] in ok and p["path"].startswith(f"links[{ninth}]") for p in ps), show(ps)


def test_eight_positioned_children_under_one_parent_are_allowed(demo):
    for i, pos in enumerate([7, 8]):  # g-kitchen holds 1..6
        demo["nodes"].append(new_goal(f"g-extra-{i}"))
        demo["links"].append(supports(f"g-extra-{i}", "g-kitchen", pos, rank=10 + i))
    allowed(demo)


def test_two_positionless_live_links_under_the_centre_are_allowed(demo):
    under_centre = [
        link
        for link in demo["links"]
        if link["type"] == "SUPPORTS" and link["to"] == "g-kitchen" and link["position"] is None
    ]
    assert len(under_centre) == 2
    allowed(demo)


def test_more_positionless_links_never_count_against_the_eight(demo):
    for i in range(5):
        demo["nodes"].append(new_goal(f"g-wait-{i}"))
        demo["links"].append(supports(f"g-wait-{i}", "g-kitchen", None, rank=20))
    allowed(demo)


def test_tied_ranks_are_allowed(demo):
    ranks = [link["rank"] for link in demo["links"] if link["type"] == "SUPPORTS" and link["to"] == "g-kitchen"]
    assert len(ranks) != len(set(ranks))  # the fixture really has ties
    allowed(demo)


# ---------------------------------------------------------------- allowed pairs
def test_a_step_supporting_a_quest_is_refused(demo):
    demo["links"].append(supports("s-clean-out", "q-knife", 1))
    refused(demo, "that_link_is_not_allowed_between_these_types", f"links[{len(demo['links']) - 1}]")


def test_a_goal_supporting_a_habit_is_refused(demo):
    demo["links"].append(supports("g-pantry", "h-plan-week", 1))
    refused(demo, "that_link_is_not_allowed_between_these_types", f"links[{len(demo['links']) - 1}]")


def test_every_allowed_pair_appears_in_the_demo_and_passes(demo):
    kind = {n["id"]: n["type"] for n in demo["nodes"]}
    pairs = {(kind[x["from"]], kind[x["to"]]) for x in demo["links"] if x["type"] == "SUPPORTS"}
    assert {
        ("Goal", "Goal"),
        ("Milestone", "Goal"),
        ("Milestone", "Milestone"),
        ("Quest", "Goal"),
        ("Step", "Goal"),
        ("Habit", "Goal"),
    } <= pairs
    assert ("Habit", "Milestone") not in pairs  # GR24
    allowed(demo)


# ---------------------------------------------------------------- successors
def test_a_successor_loop_is_refused(demo):
    node(demo, "m-dinner-party")["predecessor_id"] = "m-dinner-party-2"
    ps = problems(demo)
    paths = {f"nodes[{ni(demo, i)}].predecessor_id" for i in ("m-dinner-party", "m-dinner-party-2")}
    assert any(p["rule"] == "a_successor_chain_cannot_loop" and p["path"] in paths for p in ps), show(ps)


def test_a_node_that_is_its_own_predecessor_is_refused(demo):
    node(demo, "m-dinner-party-2")["predecessor_id"] = "m-dinner-party-2"
    refused(demo, "a_successor_chain_cannot_loop", f"nodes[{ni(demo, 'm-dinner-party-2')}].predecessor_id")


def test_two_nodes_with_the_same_predecessor_are_refused(demo):
    demo["nodes"].append(
        {
            "id": "m-extra",
            "type": "Milestone",
            "title": "Another second dinner",
            "important": False,
            "urgent": False,
            "owner": "person",
            "test_of_done": "x",
            "target_date": "2027-04-01",
            "predecessor_id": "m-dinner-party",
        }
    )
    ps = problems(demo)
    paths = {f"nodes[{ni(demo, i)}].predecessor_id" for i in ("m-dinner-party-2", "m-extra")}
    assert any(p["rule"] == "one_successor_per_node" and p["path"] in paths for p in ps), show(ps)


def test_a_predecessor_chain_of_three_is_allowed(build):
    chain = {n["id"]: n.get("predecessor_id") for n in build["nodes"] if n.get("predecessor_id")}
    assert chain == {"m-arch": "m-ux", "m-stories": "m-arch", "m-done": "m-load", "m-box": "m-done"}
    allowed(build)


def test_a_waiting_successor_with_no_supports_link_is_allowed(demo):
    n = node(demo, "m-dinner-party-2")
    linked = {x.get("from") for x in demo["links"] if x["type"] == "SUPPORTS"}
    assert n["predecessor_id"] and "m-dinner-party-2" not in linked
    allowed(demo)


# ---------------------------------------------------------------- linked to nothing
@pytest.mark.parametrize("type_", ["Goal", "Step"])
def test_a_node_linked_to_nothing_and_with_no_predecessor_is_refused(demo, type_):
    n = {"id": "x-orphan", "type": type_, "title": "Alone", "important": False, "urgent": False, "owner": "person"}
    if type_ == "Goal":
        n.update(live=True, test_of_done="x")
    demo["nodes"].append(n)
    refused(demo, "a_node_must_be_linked_to_something", f"nodes[{len(demo['nodes']) - 1}]")


def test_a_step_reached_only_through_step_of_is_allowed(demo):
    s = "s-buy-knife"
    assert not [x for x in demo["links"] if x["type"] == "SUPPORTS" and x["from"] == s]
    assert [x for x in demo["links"] if x["type"] == "STEP_OF" and x["step"] == s]
    allowed(demo)


# ---------------------------------------------------------------- ids
@pytest.mark.parametrize("bad", ["G-Upper", "1abc", "x", "has space", "under_score", "a" * 65, "-lead"])
def test_an_id_outside_the_pattern_is_refused(demo, bad):
    rename(demo, "g-pantry", bad)
    refused(demo, "an_id_has_the_allowed_form", f"nodes[{ni(demo, bad)}].id")


@pytest.mark.parametrize("good", ["ab", "a" + "b" * 63, "g-0-1"])
def test_ids_at_the_edges_of_the_pattern_are_allowed(demo, good):
    rename(demo, "g-pantry", good)
    allowed(demo)


def test_a_duplicate_id_is_refused(demo):
    dup = {
        "id": "s-practice-cuts",
        "type": "Step",
        "title": "Again",
        "important": False,
        "urgent": False,
        "owner": "person",
    }
    demo["nodes"].append(dup)
    refused(demo, "a_node_needs_a_unique_id", f"nodes[{len(demo['nodes']) - 1}].id")


def test_a_link_to_an_unknown_id_is_refused(demo):
    k = li(demo, "g-pantry", "g-kitchen")
    demo["links"][k]["to"] = "g-nowhere"
    refused(demo, "a_link_must_name_a_known_node", f"links[{k}].to")


def test_a_step_of_link_to_an_unknown_quest_is_refused(demo):
    k = next(i for i, x in enumerate(demo["links"]) if x["type"] == "STEP_OF")
    demo["links"][k]["quest"] = "q-nowhere"
    refused(demo, "a_link_must_name_a_known_node", f"links[{k}].quest")


# ---------------------------------------------------------------- owner, mode, schedule
@pytest.mark.parametrize("owner", ["robot", "agent:", "Person", ""])
def test_an_owner_that_is_not_person_or_an_agent_is_refused(demo, owner):
    node(demo, "g-pantry")["owner"] = owner
    refused(demo, "an_owner_is_person_or_an_agent", f"nodes[{ni(demo, 'g-pantry')}].owner")


@pytest.mark.parametrize("owner", ["person", "agent:helper", "agent:a-b"])
def test_person_and_named_agents_are_allowed_owners(demo, owner):
    node(demo, "g-pantry")["owner"] = owner
    allowed(demo)


@pytest.mark.parametrize("day", ["funday", "Monday", "mon"])
def test_a_bad_weekday_name_is_refused(demo, day):
    node(demo, "h-prep")["schedule"]["weekdays"] = ["monday", day]
    refused(demo, "a_weekday_is_a_lowercase_english_name", f"nodes[{ni(demo, 'h-prep')}].schedule.weekdays[1]")


@pytest.mark.parametrize("nth", [5, 0, -2])
def test_a_monthly_schedule_with_a_bad_nth_is_refused(demo, nth):
    node(demo, "h-market")["schedule"]["nth"] = nth
    refused(demo, "the_nth_weekday_is_1_to_4_or_last", f"nodes[{ni(demo, 'h-market')}].schedule.nth")


@pytest.mark.parametrize("nth", [1, 4, -1])
def test_a_monthly_schedule_with_nth_1_to_4_or_last_is_allowed(demo, nth):
    node(demo, "h-market")["schedule"]["nth"] = nth
    allowed(demo)


def test_an_unknown_schedule_kind_is_refused(demo):
    node(demo, "h-market")["schedule"]["kind"] = "yearly"
    refused(demo, "a_schedule_is_daily_weekdays_or_monthly", f"nodes[{ni(demo, 'h-market')}].schedule.kind")


def test_mode_slot_is_accepted_as_the_old_spelling_of_time_slots(demo):
    node(demo, "h-prep")["mode"] = "slot"
    allowed(demo)


def test_an_unknown_mode_is_refused(demo):
    node(demo, "h-prep")["mode"] = "weekly"
    refused(demo, "a_mode_is_count_or_time_slots", f"nodes[{ni(demo, 'h-prep')}].mode")


def test_each_schedule_kind_appears_in_the_demo(demo):
    kinds = {n["schedule"]["kind"] for n in demo["nodes"] if n["type"] == "Habit"}
    assert kinds == {"daily", "weekdays", "monthly"}


# ---------------------------------------------------------------- steps in a quest
def test_two_steps_at_the_same_place_in_a_quest_are_refused(demo):
    k = next(i for i, x in enumerate(demo["links"]) if x["type"] == "STEP_OF" and x["pos"] == 2)
    demo["links"][k]["pos"] = 1
    refused(demo, "one_step_per_place_in_a_quest", f"links[{k}].pos")


def test_a_quest_with_three_steps_in_three_places_is_allowed(demo):
    places = sorted(x["pos"] for x in demo["links"] if x["type"] == "STEP_OF" and x["quest"] == "q-knife")
    assert places == [1, 2, 3]
    allowed(demo)


# ---------------------------------------------------------------- amendments (architecture section 21)
def test_a_node_key_nobody_defined_is_refused_naming_its_path(demo):
    node(demo, "g-pantry")["title_ja"] = "x"
    refused(demo, "an_unknown_key_is_refused", f"nodes[{ni(demo, 'g-pantry')}].title_ja")


def test_title_original_is_the_one_extra_key_allowed(demo):
    assert node(demo, "g-pantry")["title_original"]
    allowed(demo)


def test_milestone_floor_floor_date_and_stretch_are_allowed(demo):
    m = node(demo, "m-cook-three")
    assert m["floor"] and m["floor_date"] and m["stretch"]
    allowed(demo)


def test_the_centre_look_back_record_is_allowed(demo):
    lb = node(demo, "g-kitchen")["look_back"]
    assert set(lb) == {
        "successes", "setbacks", "habits_in_the_way", "closest_done", "likely_story", "reference_case", "help_needed",
    }  # fmt: skip
    assert lb["successes"][0].keys() == {"what", "area"}
    assert lb["setbacks"].keys() == {"what_happened", "differently"}
    assert lb["habits_in_the_way"][0].keys() == {"habit", "replaced_by"}
    allowed(demo)


def test_purposes_whose_goal_and_my_part_are_allowed(demo):
    p = node(demo, "g-kitchen")["purposes"]
    assert p["whose_goal"] and p["my_part"]
    allowed(demo)


def test_settings_worst_day_note_and_agent_company_are_allowed(demo):
    s = demo["settings"]
    assert s["worst_day_note"] and s["agent_company"] == "weekly_review"
    allowed(demo)


@pytest.mark.parametrize("value", ["daily_question", "weekly_review", "nothing"])
def test_each_agent_company_value_is_allowed(demo, value):
    demo["settings"]["agent_company"] = value
    allowed(demo)


@pytest.mark.parametrize("value", ["sometimes", "", "Daily_Question"])
def test_a_bad_agent_company_is_refused(demo, value):
    demo["settings"]["agent_company"] = value
    refused(demo, "an_agent_company_is_one_of_the_allowed_values", "settings.agent_company")


def test_an_unknown_settings_key_is_refused(demo):
    demo["settings"]["colour_of_the_day"] = "red"
    refused(demo, "an_unknown_key_is_refused", "settings.colour_of_the_day")


# ---------------------------------------------------------------- the command `intendora check`
def test_check_exits_0_on_the_demo(cli):
    from conftest import DEMO

    r = cli("check", DEMO)
    assert r.returncode == 0, r.stdout + r.stderr


def test_check_exits_0_on_the_build_grid(cli):
    from conftest import BUILD

    r = cli("check", BUILD)
    assert r.returncode == 0, r.stdout + r.stderr


def test_check_exits_2_naming_the_path_and_the_rule(cli, build, tmp_path):
    build["links"][3]["reason"] = ""
    f = tmp_path / "bad.json"
    f.write_text(json.dumps(build))
    r = cli("check", f)
    out = r.stdout + r.stderr
    assert r.returncode == 2, out
    assert "links[3].reason" in out, out
    assert "a_reason_cannot_be_empty" in out, out


def test_check_exits_2_on_an_unknown_top_level_key_naming_it(cli, demo, tmp_path):
    demo["rogue_key"] = 1
    f = tmp_path / "bad.json"
    f.write_text(json.dumps(demo))
    r = cli("check", f)
    assert r.returncode == 2, r.stdout + r.stderr
    assert "rogue_key" in r.stdout + r.stderr


def test_check_exits_2_on_a_file_that_is_not_json(cli, tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("{ not json")
    r = cli("check", f)
    assert r.returncode == 2, r.stdout + r.stderr
