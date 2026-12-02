"""Slice 5a-position: the start-up check accepts script 2.0 and still refuses a broken one. Written by the tester; the builder never edits tests/.

Pins N1 and N11 (a trigger the service does not know stops it), the start-up checks the build note asks of `needs_forms` and `keep_writes_forms`
(an unknown part in `needs`, an unknown `writes` value), the unchanged rules of B2 over version 2's shape, and the derivation of the accepted
store names from `model.py` and the Settings fields instead of a list typed from 1.5.

Names the builder must implement:

    intendora.content.check_script(script) -> list[str]       walks the top-level `sessions`, the branches and the captures
    one line per problem, `<id> <field>: <rule> [detail]`, where `<id>` is the question id, the branch id or the part id
    rule ids (new, chosen here; the brief left them open)
        a_part_needs_a_part_that_does_not_exist     `<part id> needs: ...` naming the unknown part
        a_trigger_is_not_understood                 `<part id> suggested_from: ...` (N11), naming the part
        a_keep_write_is_not_understood              `<question id> keep_writes: ...` for a `writes` value outside `keep_writes_forms`
        a_condition_is_not_understood               also for a BRANCH `when` (`<branch id> when: ...`)

Choices of the tester: broken copies are made from the approved file (`script_v2_walk.approved_v2()`), so each test fails today for the one reason
that the check cannot read version 2 yet. The names derived from the model are `purposes.<key>` for `PURPOSE_KEYS`, `look_back.<key>` for the
scalar `LOOK_BACK_KEYS` and `settings.<key>` for `SETTINGS_KEYS`; nothing else is pinned about which names exist.
"""

import copy

import pytest

from conftest import mod
from script_v2_walk import approved_v2, part, question_index


def check(script):
    return mod("content").check_script(script)


def variant(change):
    script = copy.deepcopy(approved_v2())
    change(script)
    return script


def lines_of(problems, ident):
    return [p for p in problems if p.split(" ")[0] == ident]


# ---------------------------------------------------------------- the file itself
def test_the_approved_script_has_no_problem_and_the_served_one_is_it():
    assert check(approved_v2()) == []
    assert check(mod("content").load_script()) == []


def test_the_check_leaves_its_input_alone():
    script = copy.deepcopy(approved_v2())
    before = copy.deepcopy(script)
    check(script)
    assert script == before


# ---------------------------------------------------------------- the rules of B2, unchanged, over the new shape
def test_an_unknown_store_name_is_one_line_naming_the_question_and_a_known_one_passes():
    problems = check(variant(lambda s: question_index(s)["1.2"].__setitem__("stores", "settings.not_a_setting")))
    assert len(problems) == 1 and problems[0].startswith("1.2 stores: a_question_stores_an_unknown_name")
    assert "settings.not_a_setting" in problems[0]
    assert (
        check(variant(lambda s: question_index(s)["4.8"].__setitem__("stores_also", ["settings.grid_time_and_place"])))
        == []
    )


def test_the_new_names_of_version_2_are_accepted_and_a_made_up_neighbour_of_each_is_not():
    for good, bad in (
        ("purposes.reasons", "purposes.reasonz"),
        ("links[].leverage", "links[].leveragez"),
        ("parked_reason", "parked_reasons"),
        ("look_back.still_possible.answer", "look_back.still_possible.answers"),
    ):
        assert check(variant(lambda s, n=good: question_index(s)["4.6"].__setitem__("stores", n))) == [], good
        problems = check(variant(lambda s, n=bad: question_index(s)["4.6"].__setitem__("stores", n)))
        assert len(problems) == 1 and "a_question_stores_an_unknown_name" in problems[0] and bad in problems[0], bad


def test_accepted_names_come_from_the_models_vocabularies_and_the_settings_fields():
    model = mod("model")
    names = [f"purposes.{k}" for k in model.PURPOSE_KEYS]
    names += [f"look_back.{k}" for k in ("closest_done", "likely_story", "reference_case", "help_needed")]
    names += [f"settings.{k}" for k in model.SETTINGS_KEYS]
    assert len(names) >= 25
    for name in names:
        problems = check(variant(lambda s, n=name: question_index(s)["4.6"].__setitem__("stores", n)))
        assert problems == [], (
            name,
            problems,
        )  # `settings.time_zone`, `settings.day_start` and `settings.review_weekday` were not in the 1.5 list


def test_a_question_without_an_entity_a_check_of_that_points_at_nothing_and_a_missing_required_field_are_named():
    one = check(variant(lambda s: question_index(s)["1.1"].pop("entity")))
    assert [p for p in one if p.startswith("1.1 ")] == ["1.1 entity: a_question_needs_an_entity"]
    two = check(variant(lambda s: question_index(s)["1.4b"].__setitem__("check_of", "9.9")))
    assert two == ["1.4b check_of: a_question_points_at_nothing"]
    assert check(variant(lambda s: question_index(s)["1.4b"].__setitem__("check_of", "1.4a"))) == []  # twin
    three = check(variant(lambda s: question_index(s)["1.4a"].__setitem__("stores", "draft_only")))
    assert len(three) == 1 and three[0].startswith("centre test_of_done: a_required_field_has_no_question")


def test_a_reworded_question_condition_is_not_understood_and_a_branch_condition_is_checked_too():
    def reword(script):
        q = question_index(script)["3.8b"]
        q["when"] = {"expression": q["when"]["expression"].replace("has an answer", "has some answer")}

    problems = check(variant(reword))
    assert len(problems) == 1 and problems[0].startswith("3.8b when: a_condition_is_not_understood")

    def branch(script):
        part(script, "centre")["branches"][0]["when"] = {"question": "1.1", "is_like": "I do not have a goal yet"}

    problems = check(variant(branch))
    assert len(problems) == 1 and problems[0].startswith("1.no-goal when: a_condition_is_not_understood")
    pointing = check(variant(lambda s: part(s, "centre")["branches"][0]["when"].__setitem__("question", "9.9")))
    assert pointing == [
        "1.no-goal when: a_question_points_at_nothing"
    ]  # twin of the first: a known form pointing nowhere


def test_a_new_question_with_an_answer_shape_the_table_does_not_know_is_refused():
    def add(script):
        extra = copy.deepcopy(question_index(script)["4.8"])
        extra.update(id="4.zz", kind="never_seen_before", answer_shape='one call, item `"0"`: a thing no table knows')
        part(script, "what-waits")["questions"].append(extra)

    problems = check(variant(add))
    assert any(p.startswith("4.zz answer_shape: a_draft_value_has_the_wrong_shape") for p in problems), problems


# ---------------------------------------------------------------- what only version 2 has
def test_a_part_that_needs_a_part_the_file_does_not_have_is_named_and_a_known_one_passes():
    problems = check(variant(lambda s: part(s, "ring")["needs"].__setitem__("kept", ["centre", "no-such-part"])))
    assert len(problems) == 1 and problems[0].startswith("ring needs: a_part_needs_a_part_that_does_not_exist")
    assert "no-such-part" in problems[0]
    assert (
        check(variant(lambda s: part(s, "ring")["needs"].__setitem__("kept", ["centre", "start"]))) == []
    )  # twin: a part that exists


def test_a_trigger_the_service_does_not_know_stops_it_naming_the_part_and_a_known_one_does_not():
    def unknown(script):
        part(script, "quiet-day")["suggested_from"]["trigger"] = "a_day_the_moon_was_full"

    problems = check(variant(unknown))
    assert len(problems) == 1 and problems[0].startswith("quiet-day suggested_from: a_trigger_is_not_understood")
    for known in ("first_quiet_day", "next_step_not_known"):
        assert (
            check(variant(lambda s, t=known: part(s, "quiet-day")["suggested_from"].__setitem__("trigger", t))) == []
        ), known


def test_a_keep_writes_form_the_script_does_not_define_is_named_and_a_defined_one_passes():
    def unknown(script):
        question_index(script)["4.8"]["keep_writes"][0]["writes"] = "teleport"

    problems = check(variant(unknown))
    assert len(problems) == 1 and problems[0].startswith("4.8 keep_writes: a_keep_write_is_not_understood")
    forms = approved_v2()["keep_writes_forms"]
    assert "teleport" not in forms and "parked_draft" in forms
    # the vocabulary also carries a key `test` that is its own note, not a form: it is not a way to write
    problems = check(variant(lambda s: question_index(s)["4.8"]["keep_writes"][0].__setitem__("writes", "test")))
    assert len(problems) == 1 and "a_keep_write_is_not_understood" in problems[0]
    assert (
        check(variant(lambda s: question_index(s)["4.8"]["keep_writes"][0].__setitem__("writes", "parked_draft"))) == []
    )


@pytest.mark.parametrize("qid", ["1.9", "4.7", "4.11", "L.0", "L.1", "5.1b", "4.10", "4.9", "4.8", "3.9b"])
def test_each_new_question_of_version_2_is_checked_by_its_shape_not_waved_through(qid):
    q = copy.deepcopy(question_index(approved_v2())[qid])
    assert (
        mod("content.shapes").entry(q) is not None
    )  # a question the table does not know would be `a_draft_value_has_the_wrong_shape`
