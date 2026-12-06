"""Walk F5: ChatGPT's safety prompt fired on the flag value `ctrl` ("appears intended to influence classifier handling or risk labeling").

The six flags have plain names: someone_elses_goal, not_in_their_hands, little_time, tired_of_trying, no_date_yet and no_test_yet. Ported onto the schema table: the Goal's `flags` field holds exactly those
six, `save` stores them, and a short old name (`ctrl`) is refused with what the field accepts, never stored.
"""

import pytest
from support_store import blank_store, connect_who

from conftest import mod

NEW = {"someone_elses_goal", "not_in_their_hands", "little_time", "tired_of_trying", "no_date_yet", "no_test_yet"}
GOAL = "Sail the Wren alone to Cawsand"


@pytest.fixture
def world(tmp_path):
    store = blank_store(tmp_path / "s")
    yield store, connect_who(store)
    store.close()


def centre(store, who, flags):
    return mod("ops.setup_save").save(
        store, {"type": "Goal", "fields": {"title": GOAL, "role": "centre", "flags": flags}}, **who.kw
    )


def test_the_goals_flags_are_the_six_plain_names():
    field = next(f for f in mod("model").SCHEMA["Goal"].fields if f.name == "flags")
    assert set(field.choices) == NEW and all(len(name) > 4 for name in field.choices)


def test_the_plain_names_are_stored(world):
    store, who = world
    out = centre(store, who, ["not_in_their_hands", "little_time"])
    assert out["ok"], out
    stored = store.query("MATCH (g:Goal {title: $t}) RETURN g.flags AS f", {"t": GOAL})[0]["f"]
    assert sorted(stored) == ["little_time", "not_in_their_hands"]


def test_an_old_short_name_is_refused_and_nothing_is_stored(world):
    store, who = world
    with pytest.raises(mod("ops").Refused):
        centre(store, who, ["ctrl"])
    assert store.query("MATCH (g:Goal) RETURN count(g) AS n")[0]["n"] == 0
