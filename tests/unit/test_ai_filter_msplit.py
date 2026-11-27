"""Slice m-split: the one AI privacy filter, `view.ai_filter(result, ai_reads_why, private_questions)`.

Written by the tester; the builder never edits tests/. Pins the filter half of acceptance check 71 (an AI never reads what the person
keeps private while the switch is off) and check 74 (`obstacle_plans` is never in what an AI reads, with the switch on or off).

What the builder must implement, from the plan's section 3 ("The AI privacy filter"):

    intendora.view.ai_filter(result, ai_reads_why, private_questions) -> a filtered copy of `result`, never `result` changed in place

    always removed, at any depth, whatever the switch says:   the keys `obstacle_plans` and `obstacles_json`
    removed at any depth while `ai_reads_why` is false:        the keys `purpose_*` (any key that starts with `purpose_`),
                                                               `sentence_by_date`, `sentence_for_others`, `named_person`, `why_more`,
                                                               `price`, `price_worth_it`, `look_back_json`, and every LIST ITEM that is a
                                                               dict whose `question` is one of `private_questions`
    with `ai_reads_why` true: everything else comes back as it was, the private questions' list items and the purpose keys included.

Derived by the tester (the plan is silent): a dict that is not a list item and carries a private `question` is not removed (the plan says
"every list item"); a string that merely contains a key's name is left alone; a list given as the whole result is filtered too.
"""

import copy
import json

import pytest

PRIVATE = frozenset({"2.1", "3.4"})
ALWAYS = ("obstacle_plans", "obstacles_json")
SWITCHED = (
    "purpose_for_me_counted",
    "purpose_x",
    "sentence_by_date",
    "sentence_for_others",
    "named_person",
    "why_more",
    "price",
    "price_worth_it",
    "look_back_json",
)


def ai_filter():
    from intendora import view

    assert hasattr(view, "ai_filter"), "intendora.view.ai_filter does not exist yet (m-split adds it)"
    return view.ai_filter


def planted():
    """A result with one marked value under every forbidden key, at the top, in a dict, in a list and in a list inside a list."""
    out = {"keep": "stays", "centre": {"title": "T", "obstacle_plans": ["M-PLAN"], "obstacles_json": "M-JSON"}}
    for n, key in enumerate(SWITCHED):
        out[key] = f"M-TOP-{n}"
        out["centre"][key] = f"M-DICT-{n}"
    out["rows"] = [
        {"title": "row", **{key: f"M-ROW-{n}" for n, key in enumerate(SWITCHED)}, "obstacle_plans": ["M-ROWPLAN"]}
    ]
    out["deep"] = [[{"inner": {"price": "M-DEEP", "obstacles_json": "M-DEEPJSON", "fine": "deep-kept"}}]]
    return out


def test_with_the_switch_off_every_forbidden_key_goes_at_every_depth():
    out = ai_filter()(planted(), False, PRIVATE)
    text = json.dumps(out)
    assert "M-" not in text, text
    for key in (*ALWAYS, *SWITCHED):
        assert f'"{key}"' not in text, key
    assert out["keep"] == "stays" and out["centre"]["title"] == "T" and out["rows"][0]["title"] == "row"
    assert out["deep"][0][0]["inner"] == {"fine": "deep-kept"}


def test_with_the_switch_on_only_the_obstacle_keys_go():
    out = ai_filter()(planted(), True, PRIVATE)
    text = json.dumps(out)
    for key in ALWAYS:
        assert f'"{key}"' not in text, key
    assert "M-PLAN" not in text and "M-JSON" not in text and "M-ROWPLAN" not in text and "M-DEEPJSON" not in text
    for key in SWITCHED:  # the twin: the same keys are all still there
        assert out[key].startswith("M-TOP-") and out["centre"][key].startswith("M-DICT-"), key
        assert out["rows"][0][key].startswith("M-ROW-"), key
    assert out["deep"][0][0]["inner"] == {"price": "M-DEEP", "fine": "deep-kept"}


@pytest.mark.parametrize("reads_why", [False, True])
def test_obstacle_plans_are_never_returned_whatever_the_switch_says(reads_why):  # check 74
    out = ai_filter()(
        {"header": {"obstacle_plans": ["M-PLAN"], "title": "T"}, "obstacles_json": "x"}, reads_why, PRIVATE
    )
    assert out == {"header": {"title": "T"}}


def test_a_key_that_only_looks_like_a_forbidden_one_stays():
    value = {"purposes": {"a": 1}, "purpose": "bare", "prices": 2, "named_people": 3, "obstacle": "o", "note": "price"}
    assert ai_filter()(copy.deepcopy(value), False, PRIVATE) == value


def test_a_list_item_with_a_private_question_goes_while_the_switch_is_off():  # the "question" rule
    value = {
        "drafts": [
            {"question": "2.1", "value": "M-A"},
            {"question": "4.3", "value": "kept"},
            {"question": "3.4", "value": "M-B"},
        ],
        "nested": {"more": [[{"question": "2.1", "value": "M-C"}, {"question": "1.1", "value": "also kept"}]]},
    }
    out = ai_filter()(value, False, PRIVATE)
    assert out["drafts"] == [{"question": "4.3", "value": "kept"}]
    assert out["nested"]["more"] == [[{"question": "1.1", "value": "also kept"}]]
    assert "M-" not in json.dumps(out)


def test_a_list_item_with_a_private_question_stays_while_the_switch_is_on():
    value = {"drafts": [{"question": "2.1", "value": "M-A"}, {"question": "4.3", "value": "kept"}]}
    assert ai_filter()(copy.deepcopy(value), True, PRIVATE) == value


def test_an_empty_private_set_removes_no_list_item_but_still_removes_the_keys():
    value = {"drafts": [{"question": "2.1", "value": "x", "price": 1}]}
    assert ai_filter()(value, False, frozenset()) == {"drafts": [{"question": "2.1", "value": "x"}]}


def test_a_dict_that_is_not_a_list_item_is_not_removed_for_its_question():  # derived
    value = {"asked": {"question": "2.1", "value": "stays"}}
    assert ai_filter()(copy.deepcopy(value), False, PRIVATE) == value


def test_a_value_is_never_rewritten_only_dropped():
    value = {
        "text": "obstacle_plans and price are words here",
        "n": 3,
        "none": None,
        "flag": False,
        "list": [1, "a", None, 2.5],
    }
    assert ai_filter()(copy.deepcopy(value), False, PRIVATE) == value


def test_a_list_given_as_the_whole_result_is_filtered_too():  # derived
    out = ai_filter()([{"question": "2.1"}, {"question": "4.3", "obstacle_plans": ["M-X"]}, "text"], False, PRIVATE)
    assert out == [{"question": "4.3"}, "text"]


@pytest.mark.parametrize("reads_why", [False, True])
def test_the_input_is_never_changed_in_place(reads_why):
    value = planted()
    value["drafts"] = [{"question": "2.1", "value": "M-A"}]
    before = copy.deepcopy(value)
    out = ai_filter()(value, reads_why, PRIVATE)
    assert value == before
    assert out is not value
    assert (
        out != value
    )  # the filter did remove something, so the twin of the line above cannot pass by returning the input


def test_private_questions_may_come_as_the_script_gives_them():
    from intendora import content

    private = content.private_questions(content.load_script())
    assert {"2.1", "1.3a"} <= set(private)  # the plan's private questions
    out = ai_filter()({"drafts": [{"question": "2.1"}, {"question": "1.1"}]}, False, private)
    assert out == {"drafts": [{"question": "1.1"}]}
