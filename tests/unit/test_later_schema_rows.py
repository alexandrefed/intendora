"""The later rows of the schema table take the words a later question stores."""

import pytest

from intendora.ops import setup_schema


@pytest.mark.parametrize(
    ("node_type", "raw", "stored"),
    [
        (
            "Goal",
            {"look_back_still_possible_answer": "Quite possible"},
            {"look_back_still_possible_answer": "quite_possible"},
        ),
        ("Goal", {"price_worth_it": "Not sure"}, {"price_worth_it": "not_sure"}),
        ("Goal", {"habits_choice": "start with fewer"}, {"habits_choice": "start_with_fewer"}),
        ("Goal", {"stretch": "Not yet known"}, {"not_yet_known": ["stretch"]}),
        ("Habit", {"month_result": "I sleep better"}, {"month_result": "I sleep better"}),
        ("Quest", {"result": "A signed contract"}, {"result": "A signed contract"}),
        ("Settings", {"sharpest_hours": "it varies"}, {"sharpest_hours": "it_varies"}),
    ],
)
def test_a_later_answer_is_stored_as_a_field(node_type, raw, stored):
    assert setup_schema.parse(node_type, raw) == (stored, [])


def test_an_ai_does_not_read_the_look_back_fields_unless_the_person_allowed_it():
    from intendora import view

    node = {
        "id": "g",
        "look_back_likely_story": "I quit in March",
        "floor": "walk",
        "obstacles": [{"when": "a", "i_will": "b"}],
    }
    assert view.ai_filter(node, False, ()) == {"id": "g", "floor": "walk"}
    assert view.ai_filter(node, True, ()) == {"id": "g", "look_back_likely_story": "I quit in March", "floor": "walk"}
