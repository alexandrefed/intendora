"""Slice 12b: `Keep these answers`, one session's answers written to the grid in one transaction, with a dry run. Written by the tester; the builder never edits tests/.

Pins acceptance checks 32 (the centre after Session 1's Keep), 35 (the kept answers as `keep_session` events), 55 (the unknown things after
Sessions 1 to 3), 56 (its Keep half: 1.2 answered `Not yet known`) and 120 (the Keep of Session 7), and the Keep half of 31 (the line that changes 2019
to 2018) and of 39 (a suggestion adopted, kept through `use_suggestion`). Derived (the tester's reading of the plan, not a quoted sentence) where a test
says "derived". The names the builder must implement are in `support_keep_session.py`'s docstring.

Ported to script 2.0 by slice 5a-position (the first part, `centre`, is kept through the engine; every pin is by question id, as it was). What this file
pinned for Sessions 2, 3 and 7 was written for 1.5's session boundaries: each of those tests is marked skipped with its reason and the part boundary it
needs, and the slice that gives Keep its per-part mappings (12b-v2: N13, N16, N21) re-pins them. What survives here is the engine (order, time zone,
lines, versions, dry run, events, the door, the registry) on `centre`, and `test_keep_finds_questions_v2.py` pins the lookup by question id for
the other parts. A session is named by its part id, as text.

Every must-refuse case has a must-allow twin beside it. The expected values are worked out by hand in the comments, from the invented person's answers
(`tests/fixtures/rehearsal-answers-v1-shapes.json`).
"""

import json

import pytest
from support_keep_session import (
    EMPTY_BUILD,
    REPLAY,
    TZ,
    ai_store,
    answer,
    answer_in,
    centre,
    centre_id,
    everything_stored,
    fixture_entry,
    forget_package,
    has_centre,
    inner,
    keep,
    keep_events,
    keys_of_drafts,
    leaves,
    link_count,
    look_back,
    make_sessions_package,
    mark_sessions_kept,
    node_count,
    node_events,
    obstacles,
    revisit,
    settings,
    settings_count,
    settings_keep_events,
    supports_links,
    written_state,
)
from support_record_and_patch import CLOCK_MON, ORIGIN, day_body, good, post
from support_setup_drafts_and_tools import (
    MARK,
    QUESTION,
    body,
    body_of,
    connect_who,
    draft,
    draft_count,
    plain,
    refuse,
    save,
)

from conftest import mod

# Questions the 1.5 mappings never knew: version 2 gives them their stores (N16) and the slice that maps them re-pins them.
NOT_MAPPED_YET = {"1.9", "3.9", "3.9b", "6.10"}


def session_entries(session):
    """The main run's saves for one part, in the fixture's order, the questions the engine already maps."""
    return [e for e in plain(sessions={session}) if e["id"] not in NOT_MAPPED_YET]


def save_fixture(store, session, who=None, skip=(), only=None):
    """Save the invented person's answers of one part as drafts through the AI `who`, then what only the page may answer (1.4b `Yes` in `centre`)."""
    for e in session_entries(session):
        if e["id"] in skip or (only is not None and e["id"] not in only):
            continue
        save(store, body_of(e), who)
    if session == "centre" and "1.4b" not in skip and only is None:
        save(store, body("1.4b", "Yes"))


def keep_in_order(store, upto, who=None):
    """Save the answers of the first part and keep it. Returns the Keep results."""
    assert upto == 1
    save_fixture(store, "centre", who)
    return [inner(keep(store, "centre"))]


OBSOLETE_SECOND = "12b-v2: this pin was written for 1.5's Session {n}; its questions are now spread over parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."


@pytest.fixture
def made(tmp_path):
    store, who = ai_store(tmp_path / "store")
    yield store, who
    store.close()


def ai_caller(who):
    return {"actor": f"agent:{who.slug}", "via": f"ai:{who.id}"}


def minimal_session_1(store, who, *, only=("1.1", "1.4a"), more=()):
    """Session 1 with just what the centre needs: 1.1 and 1.4a through the AI, 1.4b `Yes` from the page; `more` is `(question id, value)` pairs saved too."""
    for qid in only:
        save(store, body(qid, answer(qid)), who)
    save(store, body("1.4b", "Yes"))
    for qid, value in more:
        save(store, body(qid, value), who)


def cells_of(store):
    return {c["cell"]: c["node_id"] for c in day_body(store)["cells"] if c["node_id"] is not None}


# ================================================================ Session 1: the centre
def test_session_1_on_an_empty_store_creates_the_settings_and_the_centre_goal(made):
    """Check 32. Hand-worked: one Settings (London, 04:00, setup_kept ['1']); one centre whose title is 1.1b's short name (1.1's text kept as `told_as`) and test of done 1.4a's text."""
    store, who = made
    save_fixture(store, "centre", who)
    assert settings_count(store) == 0 and not has_centre(store)  # nothing yet: the drafts are not the grid
    out = keep(store, "centre")
    result = out["result"]
    assert result["kept"] is True and str(result["session"]) == "centre"
    assert settings_count(store) == 1
    s = settings(store)
    assert s["time_zone"] == TZ and s["day_start"] == "04:00" and list(s["setup_kept"]) == ["centre"]
    c = centre(store)
    assert c["centre"] is True
    assert c["title"] == answer("1.1b")  # exactly the short name typed, not trimmed or reworded
    assert c["told_as"] == answer("1.1")  # 1.1's sentence is kept as it was told
    assert c["test_of_done"] == answer("1.4a")
    assert result["written"]["nodes"] == [c["id"]] and result["written"]["links"] == []  # one node, no link
    assert node_count(store) == 1 and link_count(store) == 0


def test_session_1_without_a_short_name_keeps_1_1_as_the_title(made):
    """The twin: with 1.1b left out of the run the centre's title is 1.1's text, as before."""
    store, who = made
    save_fixture(store, "centre", who, skip=("1.1b",))
    keep(store, "centre")
    c = centre(store)
    assert c["title"] == answer("1.1")
    assert c["test_of_done"] == answer("1.4a")


def test_after_session_1_the_day_has_the_centre_at_cell_5_5_and_no_empty_reason(made):
    """Derived from the plan's pin: `/api/day` then has the centre at cell 5-5 and no `empty_reason`; before the Keep it said `setup_not_started`."""
    store, who = made
    assert day_body(store).get("empty_reason") == "setup_not_started"  # the twin: the same read, before the Keep
    save_fixture(store, "centre", who)
    keep(store, "centre")
    body_ = day_body(store)
    assert "empty_reason" not in body_
    assert cells_of(store) == {"5-5": centre_id(store)}


def test_the_centre_part_stores_each_answer_in_the_property_its_question_names(made):
    """Check 32, property by property. Worked by hand from the fixture: 1.2 -> target_date, 1.3a -> sentence_by_date, 1.8a `one someone expects of you` ->
    purpose_whose_goal `expected`, 1.8b -> purpose_my_part, 2.1 -> purpose_for_me_counted, 2.2 -> purpose_for_me_uncounted, 2.6 -> why_more. 1.5 is another
    part's question (`morning-1`), so the centre's Keep writes no look back."""
    store, who = made
    save_fixture(store, "centre", who)
    keep(store, "centre")
    c = centre(store)
    assert str(c["target_date"]) == "2027-08-31"
    assert c["sentence_by_date"] == answer("1.3a")
    assert c["purpose_whose_goal"] == "expected"
    assert c["purpose_my_part"] == answer("1.8b")
    assert c["purpose_for_me_counted"] == answer("2.1") and c["purpose_for_me_uncounted"] == answer("2.2")
    assert c["why_more"] == answer("2.6")
    assert "stretch" not in c and "floor" not in c  # 1.6a and 1.7 are `how-possible`'s
    assert (
        look_back(store) == {}
    )  # 1.5 is `morning-1`'s: a part's Keep writes the questions that part holds and no other


def test_the_fixtures_centre_part_leaves_nothing_unknown_and_the_setup_kept_as_check_32_says(made):
    """Check 32: `setup_kept` holds `centre`, the centre is not ongoing, the consumed drafts are gone, and nothing the centre part holds was `Not yet known`."""
    store, who = made
    save_fixture(store, "centre", who)
    keep(store, "centre")
    c = centre(store)
    assert not c.get("not_yet_known")  # the fixture answers every question of the part
    assert not c.get("ongoing")
    assert list(settings(store)["setup_kept"]) == ["centre"]
    # the consumed open drafts are deleted: the main run has no detour answer, so nothing at all is left
    assert keys_of_drafts(store) == {}
    assert draft(store, "centre|1.4a|0") is None and draft(store, "centre|1.4b|0") is None


def test_the_detour_drafts_are_parked_not_consumed(made):
    """Pin: the detour drafts 1.d1 to 1.d4 become `parked` (architecture 8.3 step 5). The fixture's variant `no goal yet` gives them; worked: four drafts, all parked,
    and every other Session 1 draft gone. A parked draft is not an open one, so it does not hold the next session back."""
    store, who = made
    save_fixture(store, "centre", who)
    for qid in ("1.d1", "1.d2", "1.d3", "1.d4"):
        save(store, body_of(fixture_entry(qid)), who)
    keep(store, "centre")
    assert keys_of_drafts(store) == {f"centre|1.d{n}|0": "parked" for n in (1, 2, 3, 4)}
    assert draft(store, "centre|1.d3|0")["value"] == fixture_entry("1.d3")["value"]  # parked as typed
    assert look_back(store) == {}  # and not written anywhere on the grid


@pytest.mark.skip(reason="1.5 is `morning-1`'s question now: re-pinned in test_keep_finds_questions_v2.py.")
def test_a_line_that_changes_2019_to_2018_in_1_5_is_kept_and_without_it_the_draft_stands(tmp_path):
    """Check 31's Keep half. The fixture's 1.5 says 2019 and says it is kept as 2018 (`kept_as`)."""
    entry = fixture_entry("1.5")
    for edited, expected in ((True, entry["kept_as"]), (False, entry["value"])):
        store, who = ai_store(tmp_path / ("edited" if edited else "plain"))
        save_fixture(store, "centre", who)
        lines = [{"key": "centre|1.5|0", "value": entry["kept_as"]}] if edited else []
        keep(store, "centre", lines)
        assert look_back(store)["closest_done"] == expected
        assert ("2018" in expected) is edited and ("2019" in expected) is not edited  # the two runs really differ
        store.close()


def test_a_line_with_a_new_value_stores_the_new_words(made):
    """Derived from the plan's pin: `{key: "centre|1.3a|0", value: "By the end of August I will have sailed her."}` stores that text as `sentence_by_date` in place of the draft's."""
    store, who = made
    save_fixture(store, "centre", who)
    keep(store, "centre", [{"key": "centre|1.3a|0", "value": "By the end of August I will have sailed her."}])
    c = centre(store)
    assert c["sentence_by_date"] == "By the end of August I will have sailed her." != answer("1.3a")


def test_a_line_naming_a_version_keeps_that_version(made):
    """Derived: `{key, version: 1}` stores the second alt of a draft that holds two. 1.3a gets V0 (rev 1), V1 (rev 2) and two stale saves, which become the alts."""
    store, who = made
    save_fixture(store, "centre", who, skip={"1.3a"})
    v0, v1, a, b = "A first wording.", "A second wording.", "Alt one.", "Alt two, the one to keep."
    save(store, body("1.3a", v0), who)
    save(store, body("1.3a", v1, base_rev=1))
    save(store, body("1.3a", a, base_rev=1), who)  # stale: kept as a version, alts[0]
    save(store, body("1.3a", b, base_rev=1))  # stale: alts[1]
    assert [x["value"] for x in draft(store, "centre|1.3a|0")["alts"]] == [a, b]
    keep(store, "centre", [{"key": "centre|1.3a|0", "version": 1}])
    assert centre(store)["sentence_by_date"] == b  # not the draft's own value (v1), not alts[0]


def test_a_draft_with_no_line_keeps_its_current_value(made):
    """The twin of the two tests above: the same draft with two alts, no line, keeps the current value V1."""
    store, who = made
    save_fixture(store, "centre", who, skip={"1.3a"})
    save(store, body("1.3a", "A first wording."), who)
    save(store, body("1.3a", "A second wording.", base_rev=1))
    save(store, body("1.3a", "Alt one.", base_rev=1), who)
    keep(store, "centre")
    assert centre(store)["sentence_by_date"] == "A second wording."


# ---------------------------------------------------------------- what Session 1 refuses
def test_without_a_time_zone_the_first_keep_is_refused_and_with_one_it_is_kept(made):
    store, who = made
    save_fixture(store, "centre", who)
    before = written_state(store)
    refuse(lambda: keep(store, "centre", time_zone=None), "the_first_keep_needs_a_time_zone")
    assert written_state(store) == before and settings_count(store) == 0  # nothing written, no Settings made
    assert inner(keep(store, "centre", time_zone=TZ))["kept"] is True  # the twin: the same Keep with the zone


def test_an_unknown_time_zone_is_refused_and_a_known_one_is_kept(made):
    store, who = made
    save_fixture(store, "centre", who)
    before = written_state(store)
    refuse(lambda: keep(store, "centre", time_zone="Mars/Olympus_Mons"), "a_time_zone_is_a_known_name")
    assert written_state(store) == before
    assert inner(keep(store, "centre", time_zone="Europe/Paris"))["kept"] is True
    assert settings(store)["time_zone"] == "Europe/Paris"


def test_the_time_zone_is_needed_only_by_the_first_keep(made):
    """Once the Settings exist, the next part's Keep takes no `time_zone` (the brief: required only when the store has no Settings yet)."""
    store, who = made
    keep_in_order(store, 1, who)
    save_fixture(store, "morning-2", who)  # needs the centre kept only
    assert inner(keep(store, "morning-2", time_zone=None))["kept"] is True
    assert settings(store)["time_zone"] == TZ and settings_count(store) == 1


def test_without_a_test_of_done_the_session_cannot_be_kept_and_names_what_is_missing(made):
    """Pin: without a 1.4a draft, refused `this_session_cannot_be_kept_yet`, the message naming `a test of done`, nothing written. Twin: with it, kept."""
    store, who = made
    save_fixture(store, "centre", who, skip={"1.4a"})
    before = written_state(store)
    error = refuse(lambda: keep(store, "centre"), "this_session_cannot_be_kept_yet")
    assert "a test of done" in error.message
    assert written_state(store) == before and not has_centre(store) and settings_count(store) == 0
    save(store, body("1.4a", answer("1.4a")), who)  # the twin: the missing answer arrives
    assert inner(keep(store, "centre"))["kept"] is True and centre(store)["test_of_done"] == answer("1.4a")


def test_without_a_title_the_session_cannot_be_kept_and_names_a_title(made):
    store, who = made
    save_fixture(store, "centre", who, skip={"1.1"})
    error = refuse(lambda: keep(store, "centre"), "this_session_cannot_be_kept_yet")
    assert "a title" in error.message and not has_centre(store)
    save(store, body("1.1", answer("1.1")), who)
    assert inner(keep(store, "centre"))["kept"] is True


def test_the_dry_run_of_a_session_missing_its_test_of_done_says_so_in_held_back(made):
    """Derived from 12c's contract (`held_back` lines show as `This stays a draft until it has [missing].`): the dry run does not refuse, it lists."""
    store, who = made
    save_fixture(store, "centre", who, skip={"1.4a"})
    before = written_state(store)
    result = inner(keep(store, "centre", dry_run=True))
    assert result["kept"] is False
    assert [h["missing"] for h in result["held_back"]] == ["a test of done"]
    assert written_state(store) == before


def test_a_date_answered_not_yet_known_is_not_stored_and_comes_back_at_the_first_monthly_revision(made):
    """Check 56's Keep half. Worked: 1.2 is `Not yet known`, so no `target_date`; the centre's `not_yet_known` is exactly ['target_date']; revisit holds '1.2'."""
    store, who = made
    minimal_session_1(store, who, more=[("1.2", MARK)])
    keep(store, "centre")
    c = centre(store)
    assert c.get("target_date") is None
    assert list(c["not_yet_known"]) == ["target_date"]
    assert revisit(store) == ["1.2"]


def test_a_date_that_is_given_leaves_the_revisit_list_empty(made):
    """The twin of the test above: 1.2 answered, so nothing is left to revisit."""
    store, who = made
    minimal_session_1(store, who, more=[("1.2", "2027-08-31")])
    keep(store, "centre")
    assert str(centre(store)["target_date"]) == "2027-08-31" and revisit(store) == []
    assert not centre(store).get("not_yet_known")


def test_1_8a_is_stored_through_its_value_map(tmp_path):
    """Worked from the script's `value_map`: `one someone expects of you` -> `expected`, `yours` -> `mine`."""
    for choice, stored in (("one someone expects of you", "expected"), ("yours", "mine")):
        store, who = ai_store(tmp_path / stored)
        minimal_session_1(store, who, more=[("1.8a", choice)])
        keep(store, "centre")
        assert centre(store)["purpose_whose_goal"] == stored
        store.close()


def test_a_session_kept_once_cannot_be_kept_again(made):
    store, who = made
    keep_in_order(store, 1, who)
    before = written_state(store)
    refuse(lambda: keep(store, "centre"), "this_session_is_already_kept")
    assert written_state(store) == before
    assert list(settings(store)["setup_kept"]) == ["centre"]  # and it was joined once, not twice


def test_a_session_with_no_module_is_refused(made):
    """`no_such_session`: a number and a part the file does not have are no part. Twin: the first part exists and is kept."""
    store, who = made
    save_fixture(store, "centre", who)
    before = written_state(store)
    refuse(lambda: keep(store, 9), "no_such_session")
    refuse(lambda: keep(store, "no-such-part"), "no_such_session")
    assert written_state(store) == before
    assert inner(keep(store, "centre"))["kept"] is True


def test_a_part_is_kept_when_its_needs_hold_in_any_order_and_not_before(made):
    """N20: `morning-1` before `centre` is refused `this_part_needs_another_first` (the old `keep_the_sessions_in_order` is gone); after `centre`, in any order, it is kept."""
    store, who = made
    save_fixture(store, "morning-1", who)
    save_fixture(store, "centre", who)
    before = written_state(store)
    error = refuse(lambda: keep(store, "morning-1"), "this_part_needs_another_first")
    why = next(p for p in mod("content").load_script()["sessions"] if p["id"] == "morning-1")["needs"]["why"]
    assert why in error.message  # the file's words for what it needs
    assert written_state(store) == before
    keep(store, "centre")
    assert inner(keep(store, "morning-1"))["kept"] is True  # the twin: its needs hold (the centre is kept)
    assert list(settings(store)["setup_kept"]) == ["centre", "morning-1"]


@pytest.mark.skip(
    reason="replaced by the N20 test below (a part is kept when its needs hold, in any order): `keep_the_sessions_in_order` is gone with the numbers."
)
def test_session_3_before_session_2_is_refused(made):
    store, who = made
    keep_in_order(store, 1, who)
    save_fixture(store, 3, who)
    refuse(lambda: keep(store, 3), "keep_the_sessions_in_order")
    save_fixture(store, 2, who)
    keep(store, 2)
    assert inner(keep(store, 3))["kept"] is True


# ---------------------------------------------------------------- the checks only the page answers, and the adopted suggestions
def test_without_a_page_answer_on_1_4b_the_keep_waits_and_with_yes_it_is_kept(made):
    """Pin: refused `a_check_waits_in_the_app` naming 1.4b, nothing written; with 1.4b `Yes`, kept. The dry run lists it under `waiting_in_app`."""
    store, who = made
    save_fixture(store, "centre", who, skip={"1.4b"})  # the page has not answered it
    before = written_state(store)
    error = refuse(lambda: keep(store, "centre"), "a_check_waits_in_the_app")
    assert "1.4b" in f"{error.message} {error.field}"
    assert written_state(store) == before
    waiting = inner(keep(store, "centre", dry_run=True))["waiting_in_app"]
    assert "1.4b" in json.dumps(waiting)  # listed first by the dry run
    save(store, body("1.4b", "Yes"))
    assert inner(keep(store, "centre"))["kept"] is True


def test_1_4b_answered_not_quite_waits_until_1_4a_is_rewritten_and_1_4b_is_yes(made):
    """The brief: `Not quite, let me rewrite it` also waits, until 1.4a is edited and 1.4b answered `Yes`. The page saves each answer with `save_draft`."""
    store, who = made
    save_fixture(store, "centre", who, skip={"1.4b"})
    save(store, body("1.4b", "Not quite, let me rewrite it"))
    before = written_state(store)
    refuse(lambda: keep(store, "centre"), "a_check_waits_in_the_app")
    assert written_state(store) == before
    rewritten = "The club's log shows the Wren out and back with only me aboard, on or before 31 August 2027."
    save(store, body("1.4a", rewritten, base_rev=draft(store, "centre|1.4a|0")["rev"]))  # the page rewrites it ...
    refuse(lambda: keep(store, "centre"), "a_check_waits_in_the_app")  # ... but has not yet said that is right
    save(store, body("1.4b", "Yes", base_rev=draft(store, "centre|1.4b|0")["rev"]))
    assert inner(keep(store, "centre"))["kept"] is True
    assert centre(store)["test_of_done"] == rewritten


def adopted(
    store,
    who,
    words="The launch log shows the Wren leaving Mount Batten with one person aboard, and a dated photo shows her on Cawsand beach.",
):
    """1.4a as the replay saves it when the person says in the chat to use the AI's suggestion: the suggestion, then `use_suggestion`."""
    save(store, body("1.4a", suggestion=words), who)
    save(store, body("1.4a", use_suggestion=True), who)
    d = draft(store, "centre|1.4a|0")
    assert d["value"] == words and d["value_source"] == "suggested_adopted"
    return words


def test_an_adopted_suggestion_waits_for_a_line_and_is_kept_with_one(tmp_path):
    """Pin: a 1.4a draft with `value_source: suggested_adopted` and no line is refused `a_suggested_answer_waits_for_you`; with `{use_suggestion: true}` it is
    kept as the suggestion's text; with a `value` line it is kept as his words. The dry run lists it under `waiting_in_app`."""
    for line, stored in (
        ({"key": "centre|1.4a|0", "use_suggestion": True}, "SUGGESTION"),
        ({"key": "centre|1.4a|0", "value": "In my own words: she floats and I sail her to Cawsand alone."}, "HIS"),
    ):
        store, who = ai_store(tmp_path / stored)
        save_fixture(store, "centre", who, skip={"1.4a"})
        words = adopted(store, who)
        before = written_state(store)
        refuse(lambda store=store: keep(store, "centre"), "a_suggested_answer_waits_for_you")
        assert written_state(store) == before
        assert "1.4a" in json.dumps(inner(keep(store, "centre", dry_run=True))["waiting_in_app"])
        keep(store, "centre", [line])
        assert centre(store)["test_of_done"] == (words if stored == "SUGGESTION" else line["value"])
        store.close()


def test_a_suggestion_the_ai_held_beside_the_value_does_not_wait_and_the_line_can_still_take_it(made):
    """The twin: a suggestion that was NOT adopted (the value is his own, the suggestion sits beside it) keeps without a line and the value stands;
    `use_suggestion` on that draft stores the suggestion's text as the test of done (the plan's pin)."""
    store, who = made
    suggestion = "A dated photo shows the Wren pulled up on Cawsand beach with one person beside her."
    save_fixture(store, "centre", who)
    save(store, body("1.4a", suggestion=suggestion), who)
    held = draft(store, "centre|1.4a|0")
    assert (
        held["value"] == answer("1.4a")
        and held["suggestion"] == suggestion
        and held["value_source"] != "suggested_adopted"
    )
    keep(store, "centre", [{"key": "centre|1.4a|0", "use_suggestion": True}])
    assert centre(store)["test_of_done"] == suggestion


def test_without_a_line_a_value_beside_a_suggestion_is_kept_as_it_stands(made):
    store, who = made
    save_fixture(store, "centre", who)
    save(store, body("1.4a", suggestion="Something else the AI offered."), who)
    keep(store, "centre")
    assert centre(store)["test_of_done"] == answer("1.4a")


# ---------------------------------------------------------------- the dry run
def test_a_dry_run_says_what_would_be_written_and_writes_nothing(made):
    """Pin: `dry_run: true` on Session 1: `kept: false`, `written.nodes` lists one new node, `held_back` empty, and `Meta.seq`, the node count and the draft count are unchanged."""
    store, who = made
    save_fixture(store, "centre", who)
    before, drafts = written_state(store), draft_count(store)
    result = inner(keep(store, "centre", dry_run=True))
    assert result["kept"] is False
    assert len(result["written"]["nodes"]) == 1 and result["held_back"] == []
    assert written_state(store) == before and draft_count(store) == drafts
    assert settings_count(store) == 0 and not has_centre(store)
    real = inner(keep(store, "centre"))  # the twin: the same call without the dry run writes what the dry run said
    assert real["kept"] is True and len(real["written"]["nodes"]) == 1
    assert has_centre(store) and real["written"]["nodes"] == [centre_id(store)]


def test_a_dry_run_of_a_session_already_kept_is_refused_like_the_real_one(made):
    store, who = made
    keep_in_order(store, 1, who)
    refuse(lambda: keep(store, "centre", dry_run=True), "this_session_is_already_kept")


# ---------------------------------------------------------------- events
def test_session_1_writes_one_event_per_node_and_link_plus_one_on_the_settings_all_as_the_person_on_the_web(made):
    """Check 35's Keep half. Worked: one centre node, no link, one Settings change: 2 events, each op `keep_session`, actor `person`, via `web`, kind `changed`."""
    store, who = made
    save_fixture(store, "centre", who)
    result = keep(store, "centre")["result"]
    events = keep_events(store)
    assert len(events) == len(result["written"]["nodes"]) + len(result["written"]["links"]) + 1 == 2
    assert all((e["actor"], e["via"], e["kind"]) == ("person", "web", "changed") for e in events)
    assert len(node_events(store)) == 1 and len(settings_keep_events(store)) == 1
    assert (
        store.query("MATCH (e:Event) WHERE e.op <> 'keep_session' RETURN count(e) AS n")[0]["n"] == 0
    )  # no other op wrote anything: a draft is no event


def test_events_of_a_keep_whose_drafts_came_through_an_ai_name_it(made):
    """Pin (ruling 4): drafts saved through the connection named `intendora-replay` give `came_through: ['intendora-replay']`."""
    store, who = made
    save_fixture(store, "centre", who)
    keep(store, "centre")
    events = node_events(store)
    assert len(events) == 1 and events[0]["came_through"] == [REPLAY]


def test_a_keep_of_drafts_typed_only_on_the_page_carries_no_came_through(made):
    """The twin: the same Session 1 saved by the page. The count of events is the same, so the test could have failed."""
    store, _ = made
    for e in session_entries("centre"):
        save(store, body_of(e))
    save(store, body("1.4b", "Yes"))
    keep(store, "centre")
    events = node_events(store)
    assert len(events) == 1 and events[0]["came_through"] == []


def test_came_through_lists_the_sorted_names_of_every_connection_whose_drafts_fed_the_write(tmp_path):
    """Worked: 1.1 through `ChatGPT`, 1.4a through `Claude Code`, the rest typed on the page: ['ChatGPT', 'Claude Code'] (sorted, names not slugs), no duplicates."""
    store, first = ai_store(tmp_path / "s", "ChatGPT")
    second = connect_who(store, "Claude Code")
    save(store, body("1.1", answer("1.1")), first)
    save(store, body("1.4a", answer("1.4a")), second)
    save(store, body("1.2", "2027-08-31"))
    save(store, body("1.4b", "Yes"))
    keep(store, "centre")
    assert [e["came_through"] for e in node_events(store)] == [["ChatGPT", "Claude Code"]]
    store.close()


# ---------------------------------------------------------------- the door: only the person on the page keeps
def test_only_the_person_on_the_page_may_keep(made):
    """Pin: through an AI, refused `keeping_happens_in_the_app`; the person via the command line too; the twin: the person on the web keeps."""
    store, who = made
    save_fixture(store, "centre", who)
    before = written_state(store)
    refuse(lambda: keep(store, "centre", who=ai_caller(who)), "keeping_happens_in_the_app")
    refuse(lambda: keep(store, "centre", who={"actor": "person", "via": "cli"}), "keeping_happens_in_the_app")
    refuse(lambda: keep(store, "centre", who={"actor": "agent:helper", "via": "cli"}), "keeping_happens_in_the_app")
    assert written_state(store) == before and settings_count(store) == 0
    assert inner(keep(store, "centre"))["kept"] is True


def test_through_the_door_the_served_origin_keeps_and_the_command_line_and_an_agent_do_not(made, client):
    """Pin: through `Intendora-Client: cli` and through an AI header, refused `keeping_happens_in_the_app`; twin: the served Origin keeps."""
    store, who = made
    save_fixture(store, "centre", who)
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    payload = {"session": "centre", "scope": "centre", "lines": [], "time_zone": TZ, "idempotency_key": "door-keep-1"}
    before = written_state(store)
    for headers in ({"Intendora-Client": "cli"}, {"Intendora-Agent": "helper"}):
        r = c.post("/api/ops/keep_session", json=payload, headers=headers)
        assert r.status_code >= 400 and r.json()["error"]["rule"] == "keeping_happens_in_the_app", (headers, r.text)
    assert written_state(store) == before
    served = good(post(c, "keep_session", payload, ORIGIN))
    assert served["result"]["kept"] is True and has_centre(store)
    foreign = c.post(
        "/api/ops/keep_session",
        json={**payload, "idempotency_key": "door-keep-2"},
        headers={"Origin": "http://elsewhere.example"},
    )
    assert foreign.status_code == 403  # the door's own rule stands in front of Keep


# ---------------------------------------------------------------- Session 2: the purposes
@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_session_2_stores_each_answer_in_its_purpose_property(made):
    """Pin: the properties equal the drafts. Worked: 2.1 -> purpose_for_me_counted, 2.2 -> ..._uncounted, 2.3 -> purpose_for_others_counted, 2.5 -> named_person,
    2.6 -> why_more, 2.7a -> price, 2.7b `Not sure yet` -> price_worth_it `not_sure`; 2.4 is `Not yet known`, so seven are stored and one is not."""
    store, who = made
    keep_in_order(store, 2, who)
    c = centre(store)
    assert c["purpose_for_me_counted"] == answer("2.1")
    assert c["purpose_for_me_uncounted"] == answer("2.2")
    assert c["purpose_for_others_counted"] == answer("2.3")
    assert c["named_person"] == answer("2.5")
    assert c["why_more"] == answer("2.6")
    assert c["price"] == answer("2.7a")
    assert c["price_worth_it"] == "not_sure"
    assert "purpose_for_others_uncounted" not in c
    assert "purpose_for_others_uncounted" in c["not_yet_known"] and "stretch" in c["not_yet_known"]  # Session 1's stays
    assert list(settings(store)["setup_kept"]) == ["1", "2"]
    assert revisit(store) == [
        "2.7b"
    ]  # `Not sure yet` comes back; 2.4 `Not yet known` is not one of the questions the file revisits


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_session_2_price_worth_it_yes_is_mapped_and_not_revisited(tmp_path):
    """The twin of the `Not sure yet` case: 2.7b `Yes` -> `yes` and it does not join the revisit list. (`No` sends the person back to Session 1 through 5c: not Keep's part here.)"""
    for choice, stored in (("Yes", "yes"),):
        store, who = ai_store(tmp_path / stored)
        keep_in_order(store, 1, who)
        save_fixture(store, 2, who, skip={"2.7b"})
        save(store, body("2.7b", choice), who)
        keep(store, 2)
        assert centre(store)["price_worth_it"] == stored and revisit(store) == []
        store.close()


def test_a_keep_changes_only_the_fields_of_the_questions_its_part_holds(made):
    """N13: `morning-3`'s Keep leaves every field the centre's Keep wrote exactly as it was (the title, the test of done, the dates, ...)."""
    store, who = made
    keep_in_order(store, 1, who)
    after_1 = centre(store)
    save_fixture(store, "morning-3", who)
    result = inner(keep(store, "morning-3"))
    after_2 = centre(store)
    for key, value in after_1.items():
        if key != "not_yet_known":
            assert after_2[key] == value, key
    assert after_2["purpose_for_others_counted"] == answer("2.3") and after_2["sentence_for_others"] == answer(
        "1.3b"
    )  # what `morning-3` holds, by question id
    assert (
        result["written"]["nodes"] == [after_1["id"]] and node_count(store) == 1
    )  # the same node, changed, not a second centre


# ---------------------------------------------------------------- Session 3: the look back and the obstacle plans
FIXTURE_HABITS = lambda: [answer("3.5", "1"), answer("3.5", "2")]  # noqa: E731
DIFFERENTLY = "I would have started with the hull and left the sails until last."


def keep_3_with_a_text_for_3_4(store, who, *, page_3_8b=True, skip=()):
    """Sessions 1 and 2 kept; Session 3 saved with its 3.4 given as a text (the fixture says `Not yet known`) and 3.8b answered `Keep my date`; not yet kept."""
    keep_in_order(store, 2, who)
    save_fixture(store, 3, who, skip={"3.4", "3.8b", *skip})
    save(store, body("3.4", DIFFERENTLY), who)
    if page_3_8b:
        save(store, body("3.8b", {"choice": "Keep my date"}))


def expected_look_back_after_3():
    """Worked by hand from the fixture: 3.1 and 3.2 by item, 3.3 and 3.4, 3.5's two items, 3.6, 3.8, and Session 1's 1.5 (unedited, 2019)."""
    return {
        "successes": [
            {"what": answer("3.1", "1"), "area": "daily_life"},  # 3.2 item 1 `your daily life`
            {"what": answer("3.1", "2"), "area": "mind"},  # 3.2 item 2 `your mind`
        ],
        "setbacks": {"what_happened": answer("3.3"), "differently": DIFFERENTLY},
        "habits_in_the_way": [answer("3.5", "1"), answer("3.5", "2")],  # {habit, replaced_by}, in item order
        "closest_done": answer("1.5"),
        "likely_story": answer("3.6"),
        "reference_case": answer("3.8"),
    }


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_session_3_look_back_is_the_expected_record_exactly_with_session_1s_closest_done_kept(made):
    """Pin: `json.loads(look_back_json)` equals the expected record exactly, `closest_done` from Session 1 included. `help_needed` is Session 7's, so not here."""
    store, who = made
    keep_3_with_a_text_for_3_4(store, who)
    keep(store, 3)
    assert look_back(store) == expected_look_back_after_3()
    assert list(settings(store)["setup_kept"]) == ["1", "2", "3"]


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_session_3_obstacle_plans_are_kept_in_item_order(made):
    """Pin: `obstacles_json` holds the plans in item order. The fixture gives three (the plan's sentence says two: see the report)."""
    store, who = made
    keep_3_with_a_text_for_3_4(store, who)
    keep(store, 3)
    assert obstacles(store) == [answer("3.7", "1"), answer("3.7", "2"), answer("3.7", "3")]
    assert [o["when"] for o in obstacles(store)] == [
        "the garage is too cold to work", "I'm stuck on a repair for more than a week", "I'm offered a Saturday shift",
    ]  # fmt: skip


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_two_obstacle_plans_ended_by_that_is_all_keep_just_those_two(made):
    store, who = made
    keep_in_order(store, 2, who)
    save_fixture(store, 3, who, skip={"3.4", "3.7", "3.8b"})
    save(store, body("3.4", DIFFERENTLY), who)
    save(store, body("3.8b", {"choice": "Keep my date"}))
    save(store, body("3.7", answer("3.7", "1"), item="1"), who)
    save(store, body("3.7", answer("3.7", "2"), item="2"), who)
    save(store, body("3.7", that_is_all=True, item="end"), who)
    keep(store, 3)
    assert obstacles(store) == [answer("3.7", "1"), answer("3.7", "2")]


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_without_an_obstacle_plan_session_3_is_refused_and_with_one_it_is_kept(made):
    """Pin: with no 3.7 draft, refused `an_obstacle_plan_is_needed`; nothing written."""
    store, who = made
    keep_in_order(store, 2, who)
    save_fixture(store, 3, who, skip={"3.7"})
    before = written_state(store)
    refuse(lambda: keep(store, 3), "an_obstacle_plan_is_needed")
    assert written_state(store) == before and look_back(store) == {"closest_done": answer("1.5")}
    save(store, body("3.7", answer("3.7", "1"), item="1"), who)
    save(store, body("3.7", that_is_all=True, item="end"), who)
    assert inner(keep(store, 3))["kept"] is True and obstacles(store) == [answer("3.7", "1")]


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_the_fixture_answers_3_4_not_yet_known_and_it_comes_back_at_the_first_monthly(made):
    """Check 55. Worked: 3.4 `Not yet known` is not stored and joins the revisit list beside 2.7b `Not sure yet`; the stretch (1.7) stays unknown and `price_worth_it` is `not_sure`."""
    store, who = made
    keep_in_order(store, 3, who)  # the fixture as it is: 3.4 is the marker
    assert revisit(store) == ["2.7b", "3.4"]
    c = centre(store)
    assert "stretch" in c["not_yet_known"] and c["price_worth_it"] == "not_sure"
    assert look_back(store)["setbacks"].get("differently") is None  # not stored
    assert look_back(store)["setbacks"]["what_happened"] == answer("3.3")  # the answered half still is


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_a_date_check_that_keeps_the_date_leaves_it_and_one_that_changes_it_sets_it(tmp_path):
    """Pin: 3.8b `Change my date` sets the centre's `target_date`. Twin: `Keep my date` leaves 2027-08-31."""
    for choice, expected in (
        ({"choice": "Keep my date"}, "2027-08-31"),
        ({"choice": "Change my date", "target_date": "2027-11-30"}, "2027-11-30"),
    ):
        store, who = ai_store(tmp_path / expected)
        keep_in_order(store, 2, who)
        save_fixture(store, 3, who, skip={"3.8b"})
        save(store, body("3.8b", choice))
        keep(store, 3)
        assert str(centre(store)["target_date"]) == expected
        store.close()


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_session_3_waits_in_the_app_for_its_date_check(made):
    """Derived from section 3 (Keep refuses while an app-only check of the session is unanswered) and ruling 12 (3.8b shows when the centre has a date and 3.8
    is not `Not yet known`, as in the fixture): without a page answer to 3.8b, refused `a_check_waits_in_the_app` naming 3.8b; twin: answered, kept."""
    store, who = made
    keep_in_order(store, 2, who)
    save_fixture(store, 3, who, skip={"3.8b"})
    before = written_state(store)
    error = refuse(lambda: keep(store, 3), "a_check_waits_in_the_app")
    assert "3.8b" in f"{error.message} {error.field}" and written_state(store) == before
    save(store, body("3.8b", {"choice": "Keep my date"}))
    assert inner(keep(store, 3))["kept"] is True


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_session_3_events_are_the_persons_on_the_web_and_name_the_ai(made):
    """Check 35: the second and third Keep each write one node event (the centre changed) and one Settings event, both `keep_session`, as `person` via `web`."""
    store, who = made
    keep_3_with_a_text_for_3_4(store, who)
    keep(store, 3)
    events = keep_events(store)
    assert len(events) == 2 + 2 + 2  # three Keeps, each one node change and one Settings change
    assert all((e["actor"], e["via"]) == ("person", "web") for e in events)
    assert [e["came_through"] for e in node_events(store)] == [[REPLAY]] * 3


# ---------------------------------------------------------------- Session 7: the help
def keep_7(store, who, seven_three="a weekly review"):
    keep_3_with_a_text_for_3_4(store, who)
    keep(store, 3)
    mark_sessions_kept(store)  # Sessions 4 to 6 belong to other slices
    save_fixture(store, 7, who, skip={"7.3"})
    save(store, body("7.3", seven_three), who)
    return inner(keep(store, 7))


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_session_7_writes_a_step_the_person_owns_linked_to_the_centre_with_no_position(made):
    """Check 120 and the pin. Worked: one Step titled with 7.2's words, owner `person`; one SUPPORTS link Step -> centre with no position, reason `Not yet known`, `reason_source: not_yet_known`."""
    store, who = made
    result = keep_7(store, who)
    assert (
        result["kept"] is True and len(result["written"]["nodes"]) == 2 and len(result["written"]["links"]) == 1
    )  # the Step and the centre (help_needed), one link
    steps = store.query("MATCH (s:Step) RETURN properties(s) AS p")
    assert len(steps) == 1
    step = steps[0]["p"]
    assert step["title"] == answer_in("variant: Session 7", "7.2") and step["owner"] == "person"
    links = supports_links(store, to_id=centre_id(store))
    assert [
        (link["frm"], link["p"].get("position"), link["p"]["reason"], link["p"]["reason_source"]) for link in links
    ] == [(step["id"], None, "Not yet known", "not_yet_known")]


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_session_7_stores_the_agent_company_through_its_value_map(tmp_path):
    """Worked from the script's `value_map` and the fixture's variant (7.3 `a weekly review`): `weekly_review`. The plan's pin says `daily_question`: see the
    report. The twin `one question a day` -> `daily_question`."""
    for choice, stored in (("a weekly review", "weekly_review"), ("one question a day", "daily_question")):
        store, who = ai_store(tmp_path / stored)
        keep_7(store, who, choice)
        assert settings(store)["agent_company"] == stored
        store.close()


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_session_7_merges_help_needed_into_the_look_back_beside_session_3s_parts(made):
    """Pin: `help_needed` in `look_back_json` beside Session 3's parts, which stay exactly as Session 3 left them."""
    store, who = made
    keep_7(store, who)
    assert look_back(store) == {**expected_look_back_after_3(), "help_needed": answer_in("variant: Session 7", "7.1")}
    assert list(settings(store)["setup_kept"])[-1] == "7"


@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_session_7_keep_writes_one_event_per_node_and_link_plus_one_on_the_settings(made):
    """Worked: the Step (created), the centre (help_needed), one link, the Settings (setup_kept, agent_company): 4 events, all the person's, via the web."""
    store, who = made
    keep_3_with_a_text_for_3_4(store, who)
    keep(store, 3)
    mark_sessions_kept(store)
    save_fixture(store, 7, who)
    before = len(keep_events(store))
    result = inner(keep(store, 7))
    new = keep_events(store)[before:]
    assert len(new) == len(result["written"]["nodes"]) + len(result["written"]["links"]) + 1 == 4
    assert all((e["actor"], e["via"]) == ("person", "web") for e in new)


# ---------------------------------------------------------------- N21: no answer is left behind
@pytest.mark.skip(
    reason="12b-v2: this pin was written for 1.5's Sessions 2, 3 and 7; their questions now sit in several parts, and the per-part mappings are re-pinned by the slice that builds them (N13, N16, N21)."
)
def test_no_answer_is_left_behind(made):
    """N21, walked over the script (not a typed list): every fixture answer of Sessions 1, 2, 3 and 7 whose question stores somewhere is, after its Keep,
    found in the store (its words, or its mapped value through the question's `value_map`); no draft is left over.
    Worked count: Session 1 gives 9 answers to find (1.1 1.2 1.3a 1.3b 1.4a 1.5 1.6a 1.8a 1.8b), Session 2 gives 7 (2.4 is the marker), Session 3 gives 12
    (3.1 and 3.2 twice, 3.3, 3.5 twice, 3.6, 3.7 three times, 3.8; 3.4 is the marker), Session 7 gives 3: 31."""
    store, who = made
    keep_in_order(store, 3, who)  # the fixture as it is
    mark_sessions_kept(store)
    save_fixture(store, 7, who)
    keep(store, 7)
    stored = everything_stored(store)
    checked = 0
    for e in [x for s in (1, 2, 3, 7) for x in session_entries(s)]:
        q = QUESTION[e["id"]]
        if q.get("stores") in (None, "draft_only") or e.get("that_is_all") or e["value"] == MARK:
            continue
        value = q["value_map"][e["value"]] if q.get("value_map") else e["value"]
        wanted = leaves(value)
        assert wanted, e
        assert wanted <= stored, (e["id"], sorted(wanted - stored))
        checked += 1
    assert checked == 31, checked
    assert (
        keys_of_drafts(store) == {}
    )  # every consumed draft is gone, none left open, and the main run has nothing to park


# ---------------------------------------------------------------- the registry of sessions: one module each
def keep_through(tmp_path, files, session="centre"):
    """A store, a call that keeps `session` through a copy of the sessions package made from `files`, and the copy's name."""
    name = make_sessions_package(tmp_path, files)
    store = mod("store").open_store(str(tmp_path / "copy-store"))
    mod("schema").ensure(store)
    return store, (lambda **kw: keep(store, session, sessions_package=name, **kw)), name


def test_two_modules_declaring_the_same_session_are_refused_naming_both(tmp_path):
    """Pin: with a copy of `keep_sessions` holding two modules that both declare the part `centre`, refused `a_session_is_kept_by_one_module`, naming both."""
    store, call, name = keep_through(
        tmp_path,
        {
            "a_one.py": EMPTY_BUILD + '\nSESSIONS = {"centre": build}\n',
            "b_two.py": EMPTY_BUILD + '\nSESSIONS = {"centre": build}\n',
        },
    )
    try:
        error = refuse(call, "a_session_is_kept_by_one_module")
        assert "a_one" in error.message and "b_two" in error.message
        assert settings_count(store) == 0  # nothing written
    finally:
        forget_package(tmp_path, name)
        store.close()


@pytest.mark.skip(
    reason="a part's id is text and there are no session numbers in version 2; the duplicate-declaration rule is pinned by the test before it."
)
def test_a_session_number_and_its_text_are_the_same_session(tmp_path):
    """Derived (the version-2 note pins session ids as text): one module declaring `1`, another `"1"`, is still a session declared twice."""
    store, call, name = keep_through(
        tmp_path,
        {
            "a_one.py": EMPTY_BUILD + "\nSESSIONS = {1: build}\n",
            "b_two.py": EMPTY_BUILD + '\nSESSIONS = {"centre": build}\n',
        },
    )
    try:
        refuse(call, "a_session_is_kept_by_one_module")
    finally:
        forget_package(tmp_path, name)
        store.close()


def test_modules_that_declare_different_sessions_load_and_the_engine_writes_what_the_build_returns(tmp_path):
    """The twin: different sessions load; a module whose name starts with an underscore is not loaded, though it declares Session 1 again; the engine then
    writes the Settings of the first Keep and the session key, and nothing else, because this build function returns an empty write."""
    store, call, name = keep_through(
        tmp_path,
        {
            "a_one.py": EMPTY_BUILD + '\nSESSIONS = {"centre": build}\n',
            "b_two.py": EMPTY_BUILD + '\nSESSIONS = {"ring": build}\n',
            "_off.py": EMPTY_BUILD + '\nSESSIONS = {"centre": build}\n',
        },
    )
    try:
        result = inner(call())
        assert result["kept"] is True and result["written"]["nodes"] == [] and result["written"]["links"] == []
        assert settings_count(store) == 1 and node_count(store) == 0
        assert list(settings(store)["setup_kept"]) == ["centre"] and settings(store)["time_zone"] == TZ
    finally:
        forget_package(tmp_path, name)
        store.close()


def test_a_build_function_is_called_with_the_five_things_the_contract_names(tmp_path):
    """The contract: `(tx, ctx, drafts, lines, helpers)`. The copy's build function records what it was given; a draft saved before the Keep is among `drafts`,
    a line in the body is among `lines`, and `helpers` is not empty."""
    spy = """
        SEEN = {}

        def build(tx, ctx, drafts, lines, helpers):
            SEEN.update(drafts=drafts, lines=lines, helpers=helpers, actor=ctx.actor)
            return {"nodes": [], "links": [], "settings": {}, "held_back": [], "parked": [], "proposed_reasons": []}

        SESSIONS = {"centre": build}
    """
    store, call, name = keep_through(tmp_path, {"spy_one.py": spy})
    try:
        save(store, body("1.1", "A goal in a few words."))
        line = {"key": "centre|1.1|0", "value": "The same goal, said better."}
        out = inner(call(lines=[line]))
        assert out["kept"] is True
        import importlib

        seen = importlib.import_module(f"{name}.spy_one").SEEN
        assert seen["actor"] == "person" and seen["helpers"]
        assert "centre|1.1|0" in json.dumps(seen["drafts"], default=str) and line["value"] in json.dumps(
            seen["lines"], default=str
        )
    finally:
        forget_package(tmp_path, name)
        store.close()
