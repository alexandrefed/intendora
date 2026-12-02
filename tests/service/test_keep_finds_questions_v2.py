"""Slice 5a-position: Keep still finds each kept answer by its question id once script 2.0 is served. Written by the tester; the builder never edits tests/.

Keep (12b's engine) maps an answer to the store by question id, but its registry is keyed by the session NUMBERS of script 1.5 (`SESSIONS = {1: ..., 2: ...,
3: ..., 7: ...}`, `keep_the_sessions_in_order`, the key `5:<goal>`). With 2.0 served, a part is named by its id and holds questions that 1.5 spread over
several sessions. What must change, and what these tests pin (derived from N1, N13, N20 and the 1.5 mappings, which stand by question id):

  * the registry's keys are part ids of the served script: `load_sessions()` has no key the file does not know, and it has one for each of the eight parts whose
    questions 1.5 already mapped (centre, morning-1, morning-2, morning-3, cost-and-obstacles, how-possible, two-weeks-in, help);
  * a part is kept when its `needs` hold, in any order (`this_part_needs_another_first`, N20), not by the order of the numbers;
  * a part's Keep writes what the questions that part holds say, and leaves the fields of every other part's questions as they were (N13);
  * every answered draft of those parts whose question stores somewhere is found in the store after its part is kept, walked over the fixture and not over a
    typed list (a reduced N21: the 31 answers the 1.5 mappings already placed; 1.9, 3.9, 3.9b and 6.10 are new in 2.0 and belong to the slice that maps them);
  * `morning-1`'s Keep writes `look_back.closest_done` on the centre kept earlier, with the person's line applied (the 2019 to 2018 line of check 31).

Not pinned here, and left to the slice that maps the new stores (12b-v2, N16 and N21 in full): 1.9, 3.9, 3.9b, 4.7 and the parts of the ring, the block and the routine
(12d, 13a, 13b are being built beside this slice).

Names the builder must implement: `intendora.ops.keep.load_sessions(package=...)` returning `{part id: build}`; the Keep modules declare `SESSIONS = {"<part id>": build}`;
`keep_session` refuses with `this_part_needs_another_first` (the same rule as `open_session`) and `no_such_session`.

Choices of the tester: the helpers of `support_keep_session.py` that do not read a session number are used as they are (`ai_store`, `keep`, `centre`, `look_back`,
`everything_stored`, `leaves`, `keys_of_drafts`); the fixture's answers are saved with their own `part` as the `session` of each save.
"""

import pytest
from support_keep_session import (
    TZ,
    ai_store,
    answer,
    centre,
    everything_stored,
    inner,
    keep,
    keys_of_drafts,
    leaves,
    look_back,
    revisit,
    settings,
)
from support_setup_drafts_and_tools import MARK, QUESTION, body, body_of, plain, refuse, save

from conftest import mod
from script_v2_walk import answers_v2

ORDER = ["centre", "morning-1", "morning-2", "morning-3", "cost-and-obstacles", "how-possible", "two-weeks-in", "help"]
NOT_MAPPED_YET = {"1.9", "3.9", "3.9b", "6.10"}  # new in 2.0: the slice that maps their stores pins them


@pytest.fixture
def made(tmp_path):
    store, who = ai_store(tmp_path / "store")
    yield store, who
    store.close()


def entries(part):
    """The fixture's answers saved in one part, in its order: the main run, or for `help` the run the main one leaves out."""
    if part == "help":
        found = [
            e
            for e in answers_v2()
            if e.get("part") == "help" and str(e.get("run", "")).startswith("variant: help answered")
        ]
    else:
        found = plain(sessions={part})
    return [e for e in found if e["id"] not in NOT_MAPPED_YET and "saved_by" not in e]


def save_part(store, part, who, skip=()):
    for e in entries(part):
        if e["id"] not in skip:
            save(store, body_of(e), who)
    if part == "centre":
        save(store, body("1.4b", "Yes"))
    if part == "two-weeks-in":
        save(store, body("3.8b", {"choice": "Keep my date"}))  # the date check only the page answers


def keep_parts(store, who, *parts):
    out = []
    for part in parts:
        save_part(store, part, who)
        out.append(inner(keep(store, part)))
    return out


# ---------------------------------------------------------------- the registry is keyed by the file's parts
def test_keeps_registry_names_parts_of_the_served_script_and_has_the_eight_whose_questions_it_maps():
    registry = mod("ops.keep").load_sessions()
    ids = {p["id"] for p in mod("content").load_script()["sessions"]}
    assert set(registry) <= ids, sorted(
        set(registry) - ids
    )  # a key the file does not have (a number of script 1.5) is dead
    assert set(ORDER) <= set(registry), sorted(set(ORDER) - set(registry))
    assert not {"1", "2", "3", "7"} & set(registry)  # twin: the numbers of 1.5 are gone


def test_a_part_the_file_has_but_nobody_builds_is_no_such_session_and_one_whose_needs_do_not_hold_is_refused_first(
    made,
):
    store, who = made
    keep_parts(store, who, "centre")
    save_part(store, "how-possible", who)
    refuse(lambda: keep(store, "how-possible"), "this_part_needs_another_first")  # it needs `cost-and-obstacles` too
    refuse(lambda: keep(store, "no-such-part"), "no_such_session")
    refuse(lambda: keep(store, 1), "no_such_session")


# ---------------------------------------------------------------- Keep by part, in the order the needs allow
def test_the_eight_parts_are_kept_in_the_files_order_and_each_answer_is_found_in_the_store_by_its_question(made):
    """The reduced N21: the fixture's answers of the eight parts, kept part by part, are each found in the store (their words, or their `value_map` value)."""
    store, who = made
    results = keep_parts(store, who, *ORDER)
    assert all(r["kept"] is True for r in results)
    assert list(settings(store)["setup_kept"]) == ORDER
    stored = everything_stored(store)
    checked = 0
    for part in ORDER:
        for e in entries(part):
            q = QUESTION[e["id"]]
            if q.get("stores") in (None, "draft_only") or e.get("that_is_all") or e["value"] == MARK:
                continue
            value = q["value_map"][e["value"]] if q.get("value_map") else e["value"]
            wanted = leaves(value)
            assert wanted and wanted <= stored, (part, e["id"], sorted(wanted - stored))
            checked += 1
    assert checked == 32, checked  # worked: 10 (the centre now holds 1.1b) + 5 + 1 + 3 + 8 + 1 + 1 + 3
    assert keys_of_drafts(store) == {}  # every consumed draft is gone, none left open


def test_a_part_kept_early_writes_its_own_fields_on_the_centre_kept_before_it(made):
    """N20 and the pin of the note: on day 0, right after `centre`, `morning-1` is kept and writes `look_back.closest_done`; the centre's own fields do not move (N13)."""
    store, who = made
    keep_parts(store, who, "centre")
    after_centre = centre(store)
    assert look_back(store) == {}
    keep_parts(store, who, "morning-1")
    assert look_back(store)["closest_done"] == answer("1.5")
    assert [x["what"] for x in look_back(store)["successes"]] == [
        answer("3.1", "1"),
        answer("3.1", "2"),
    ]  # 3.1 by item, in order
    after = centre(store)
    for key, value in after_centre.items():
        if key not in ("not_yet_known", "look_back", "look_back_json"):
            assert after[key] == value, key


def test_a_later_part_kept_before_an_earlier_one_the_needs_allow_leaves_no_trace_of_the_earlier_one(made):
    """No mapping may assume a later part has not run (N13): `morning-2` kept before `morning-1` writes the setback and not the successes; `morning-1` then adds its own."""
    store, who = made
    keep_parts(store, who, "centre", "morning-2")
    early = look_back(store)
    assert (
        set(early) == {"setbacks"}
        and early["setbacks"]["what_happened"] == answer("3.3")
        and early["setbacks"].get("differently") is None
    )  # 3.4 was `Not yet known`: not stored
    assert "morning-1" not in list(settings(store)["setup_kept"])
    keep_parts(store, who, "morning-1")
    record = look_back(store)
    assert record["setbacks"]["what_happened"] == answer("3.3") and record["closest_done"] == answer(
        "1.5"
    )  # merged, not replaced
    assert revisit(store).count("3.4") == 1


@pytest.mark.parametrize("edited", [True, False])
def test_a_line_applied_to_morning_1s_closest_done_is_kept_and_without_it_the_draft_stands(tmp_path, edited):
    """Check 31's Keep half, in the part that holds 1.5: the fixture's 1.5 says 2019 and says it is kept as 2018 (`kept_as`)."""
    entry = next(e for e in answers_v2() if e["id"] == "1.5" and "kept_as" in e)
    store, who = ai_store(tmp_path / ("edited" if edited else "plain"))
    try:
        keep_parts(store, who, "centre")
        save_part(store, "morning-1", who)
        lines = [{"key": "centre|1.5|0", "value": entry["kept_as"]}] if edited else []
        keep(store, "morning-1", lines)
        expected = entry["kept_as"] if edited else entry["value"]
        assert look_back(store)["closest_done"] == expected
        assert ("2018" in expected) is edited and ("2019" in expected) is (not edited)  # the two runs really differ
    finally:
        store.close()


def test_the_first_keep_still_needs_a_time_zone_and_only_the_first(made):
    """The twin of the part tests: `time_zone` is sent by `keep()` every time; the second Keep takes none and the Settings keep the first one's."""
    store, who = made
    keep_parts(store, who, "centre")
    save_part(store, "morning-2", who)
    assert inner(keep(store, "morning-2", time_zone=None))["kept"] is True
    assert settings(store)["time_zone"] == TZ
