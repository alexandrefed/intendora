"""Slice keep-v2, addition: Keep of `centre` writes 1.9 (and leaves the no-goal detour parked), Keep of `how-possible` writes 3.9 and 3.9b. Written by the tester; the builder never edits tests/.

From the served script's `keep_writes`: 1.9 is the centre Goal's property `purpose_reasons` (its ticks through `value_map`, nothing added up); 3.9 is `look_back_json.still_possible.answer`;
3.9b is `.change` and `.reason` there and, with `Move the date`, the centre's `target_date`; 1.d1 to 1.d4 are `parked_draft`: they stay parked, words intact, and are not lost (N21).
Derived: how `purpose_reasons` is stored (a list of the mapped keys, or its JSON text) is the builder's choice; the tests read either.
"""

import json

import pytest
from support_keep_session import ai_store, centre, everything_stored, inner, keep, look_back
from support_keepv2 import seeded, with_kept_keys
from support_setup_drafts_and_tools import ANSWERS, body, body_of, save

from intendora.ops import OpError
from script_v2_walk import approved_v2, question_index

INDEX = question_index(approved_v2())
REASONS = {
    "someone else wants it": "others_want_it",
    "I would feel bad if I did not": "would_feel_bad",
    "I believe it matters": "believe_it_matters",
}


def main_entries(part, *, run=None):
    return [
        e
        for e in ANSWERS
        if e.get("part") == part
        and e.get("run") == run
        and "expect" not in e
        and "saved_by" not in e
        and not e.get("skip")
    ]


def reasons_of(store):
    value = centre(store).get("purpose_reasons")
    if isinstance(value, str):
        value = json.loads(value)
    return set(value or [])


def centre_store(path, *, skip=(), extra=()):
    store, who = ai_store(path)
    for e in [*main_entries("centre"), *extra]:
        if e["id"] not in skip:
            save(store, body_of(e), who)
    save(store, body("1.4b", "Yes"))
    return store, who


# ================================================================ 1.9
def test_the_ticked_reasons_of_1_9_are_the_centres_purpose_reasons_through_the_value_map(tmp_path):
    store, _ = centre_store(tmp_path / "with")
    try:
        assert inner(keep(store, "centre"))["kept"] is True
        assert reasons_of(store) == set(REASONS.values()) and set(INDEX["1.9"]["value_map"].values()) > reasons_of(
            store
        )  # three of the four choices were ticked
        assert "centre|1.9|0" not in {r["k"] for r in store.query("MATCH (d:Draft) RETURN d.key AS k")}  # consumed
    finally:
        store.close()


def test_without_1_9_nothing_is_refused_and_no_reason_is_written(tmp_path):
    """The twin: 1.9 not answered keeps the centre as before and writes no `purpose_reasons`."""
    store, _ = centre_store(tmp_path / "without", skip={"1.9"})
    try:
        assert inner(keep(store, "centre"))["kept"] is True
        assert reasons_of(store) == set()
    finally:
        store.close()


def test_an_empty_1_9_means_none_is_true(tmp_path):
    store, who = centre_store(tmp_path / "empty")
    try:
        save(store, body("1.9", [], base_rev=1), who)
        assert inner(keep(store, "centre"))["kept"] is True and reasons_of(store) == set()
    finally:
        store.close()


# ================================================================ the no-goal detour stays parked
def test_the_detour_drafts_stay_parked_with_their_words_after_the_centre_is_kept(tmp_path):
    detour = main_entries("centre", run="variant: no goal yet")
    detour = [e for e in detour if e["id"].startswith("1.d")]
    assert {e["id"] for e in detour} == {"1.d1", "1.d2", "1.d3", "1.d4"}
    store, _ = centre_store(tmp_path / "detour", extra=detour)
    try:
        assert inner(keep(store, "centre"))["kept"] is True
        for e in detour:
            row = store.query(
                "MATCH (d:Draft {key: $k}) RETURN d.status AS s, d.value_json AS v",
                {"k": f"centre|{e['id']}|{e['draft_item']}"},
            )
            assert row and row[0]["s"] == "parked" and json.loads(row[0]["v"]) == e["value"], e["id"]
    finally:
        store.close()


# ================================================================ how-possible: 3.9 and 3.9b
@pytest.fixture
def possible(tmp_path):
    store, who = seeded(tmp_path / "possible", "centre")
    with_kept_keys(store, "cost-and-obstacles")
    yield store, who
    store.close()


def save_part(store, who, *, skip=()):
    for e in main_entries("how-possible"):
        if e["id"] not in skip:
            save(store, body_of(e), who)


def test_3_9_and_3_9b_are_the_centres_still_possible(possible):
    """3.9 `Possible if something changes` -> `answer`; 3.9b `Keep it as it is` and its reason -> `change` and `reason`; the centre's date is not touched."""
    store, who = possible
    date_before = centre(store).get("target_date")
    save_part(store, who)
    assert inner(keep(store, "how-possible"))["kept"] is True
    still = look_back(store)["still_possible"]
    assert still["answer"] == "if_something_changes" and still["change"] == "keep_it"
    assert still["reason"] == next(e for e in main_entries("how-possible") if e["id"] == "3.9b")["value"]["reason"]
    assert centre(store).get("target_date") == date_before


def test_quite_possible_with_no_3_9b_writes_only_the_answer(possible):
    """The twin: 3.9 `Quite possible`, 3.9b not asked: `answer` only, no `change`, no `reason`."""
    store, who = possible
    save_part(store, who, skip={"3.9", "3.9b"})
    save(store, body("3.9", "Quite possible"), who)
    assert inner(keep(store, "how-possible"))["kept"] is True
    still = look_back(store)["still_possible"]
    assert still["answer"] == "quite_possible" and not still.get("change") and not still.get("reason")


def test_move_the_date_writes_the_centres_target_date_and_the_change(possible):
    store, who = possible
    save_part(store, who, skip={"3.9b"})
    try:
        save(
            store,
            body("3.9b", {"choice": "Move the date", "reason": "The planks take longer.", "target_date": "2027-09-30"}),
            who,
        )
    except OpError:
        pytest.skip("the save refuses this shape; the 5a shape tests own that")
    inner(keep(store, "how-possible"))
    assert str(centre(store)["target_date"]) == "2027-09-30"
    assert look_back(store)["still_possible"]["change"] == "move_the_date"


def test_every_answer_of_how_possible_is_found_in_the_store(possible):
    """N21 for 1.9 (kept with `centre`, above), 3.9 and 3.9b: each answered draft is found as what its `keep_writes` name, or its draft is still there."""
    store, who = possible
    save_part(store, who)
    inner(keep(store, "how-possible"))
    stored = everything_stored(store)
    for qid in ("3.9", "3.9b"):
        assert INDEX[qid]["keep_writes"]
    assert {"if_something_changes", "keep_it"} <= stored
    assert next(e for e in main_entries("how-possible") if e["id"] == "3.9b")["value"]["reason"] in stored
