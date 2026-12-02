"""Slice 5c: every answer is a draft with revisions and versions; sessions are opened, passed and completed. Written by the tester; the builder never edits tests/.

Pins acceptance checks 16 (a first save), 25 (what an approved AI saves reads back byte for byte), 26 and 27 (a draft is no event
and moves no square), 37 (a suggestion), 52 and 53 (the not-yet-known marker), 59 (an optional question is skipped, a required one is
not), 61 (skip_session), 62 (the three questions only the page answers), 66 (the return point `2.7a`), 69 (two stale saves), 73 (the
privacy switch), 124 (8.5 goes straight into Settings) and 125 (the setup completes once).

Ported to script 2.0 by slice 5a-position: sessions are the file's parts (text ids: `centre`, `block`, `help`, `first-day`), the answers are the version 2
fixture, the rule `session_5_names_its_goal` is `a_part_for_a_goal_names_its_goal`, `a_session_other_than_7_cannot_be_skipped` is
`only_an_optional_part_is_passed`, and a part is read or opened once its `needs` are kept (N20). Tests that pinned Session 7, `B.1` and `1.6b` are
rewritten on the part and the question that now play their role (`help`, the capture L.0, 6.10); `test_the_same_answer_sent_with_the_session_as_a_number...`
is obsolete (a number is no part) and is replaced by the refusal of a number.

Names the builder must implement (the plan's section 3 and the 5c brief; "derived" marks the tester's reading where the brief is silent):

    intendora.ops.setup_write.save_draft(store, body, *, actor, via, now=None, connection=None, centre=None)
        -> {"ok": True, "result": {"draft", "rev", "conflict", "date_in_past"}}; a refusal is an `intendora.ops.OpError`
    intendora.ops.setup_write.open_session / skip_session(store, body, *, actor, via, now=None, connection=None, centre=None)
    intendora.ops.setup_write.check_complete(tx, ctx)           run at the end of open_session, skip_session, 8.5's save and every run.write job
    the operations `save_draft`, `open_session`, `skip_session` at POST /api/ops/<name>; GET /api/setup/script (test_setup_session_tools)
    header.setup = {complete, next_session, label, drafts_waiting: [{session, scope, count}]}   (open drafts only)
    rule ids   no_such_session, no_such_question, a_question_belongs_to_its_session, a_part_for_a_goal_names_its_goal,
               this_session_is_already_kept, an_item_is_0_for_one_answer, an_item_names_a_thing_of_this_question,
               a_repeated_question_takes_at_most_its_maximum, an_ai_cannot_answer_this_question, an_ai_cannot_suggest_here,
               this_answer_is_kept_from_ais, only_an_optional_question_is_skipped, a_draft_value_has_the_wrong_shape,
               not_yet_known_is_not_an_answer_here, a_base_revision_is_a_whole_number, only_an_optional_part_is_passed,
               the_nearest_milestone_needs_a_test_of_done_and_a_date, this_connection_* (5b)
    stored     Draft.session, and the lists Settings.setup_opened / setup_skipped, hold the part id as TEXT ("help", "block:g-a")

Choices of the tester (the brief left them open):
  * A draft is read back through the store (`Draft` properties, their JSON decoded) and through `read_session_script`; the shape of
    `result["draft"]` is not pinned.
  * Two stale saves (check 69): the plan says "two saves with base_rev 1 after a first save". Read with the write rule, a save at
    base_rev 1 while the draft is at rev 1 replaces. So the tests make the draft reach rev 2 first, then send two saves at base_rev 1.
  * Where the plan's order of refusals ends with "the writer check", the tests do not pin that position: `service_write` runs the
    writer check before the work, which is also right (nothing of a disconnected AI is judged).
  * The `session` of `next_session` and of `drafts_waiting` is compared as text, so the tests hold for the numbered sessions and for
    script version 2's part names.
  * `open_session` returns the position; the tests look for the label in the whole result, not for a place in it.
"""

import json

import pytest
from support_record_and_patch import (
    CLOCK_MON,
    CLOCK_TUE,
    NOW_MON,
    NOW_TUE,
    ORIGIN,
    counts,
    day_body,
    good,
    new_key,
    nodes_of,
    post,
)
from support_setup_drafts_and_tools import (
    GOAL,
    MARK,
    QUESTION,
    SETUP_DONE,
    ScriptSwap,
    Who,
    all_drafts,
    blank_store,
    body,
    body_of,
    completion_store,
    connect_who,
    draft,
    draft_count,
    fixture_value,
    loaded_store,
    oauth_who,
    open_,
    plain,
    read,
    refuse,
    save,
    save_all,
    script_with,
    seed_session5_items,
    set_setting,
    settings_events,
    settings_of,
    skip,
)

from conftest import mod
from intendora.ops import OpError
from script_v2_walk import approved_v2

V2 = approved_v2()
LABEL = {p["id"]: p["label"] for p in V2["sessions"]}
PARTS_1_TO_3 = {
    "centre",
    "morning-1",
    "morning-2",
    "morning-3",
    "cost-and-obstacles",
    "how-possible",
    "two-weeks-in",
}  # the parts that hold Questions 1.x to 3.x
WRONG = "a_draft_value_has_the_wrong_shape"
NOT_YET = "not_yet_known_is_not_an_answer_here"


@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def blank(tmp_path):
    s = blank_store(tmp_path / "blank")
    yield s
    s.close()


@pytest.fixture
def ai(store):
    return connect_who(store)


@pytest.fixture
def swap():
    s = ScriptSwap()
    yield s
    s.restore()


def settings_event_count(store):
    return store.query("MATCH (e:Event)-[:ON]->(:Settings) RETURN count(e) AS n")[0]["n"]


def nothing_written(store, before, drafts_before=None):
    assert counts(store) == before
    if drafts_before is not None:
        assert all_drafts(store) == drafts_before


def seed_4(store, who=None):
    save_all(store, plain(qids={"4.1"}), who)  # items 1 to 5: the handles new:4.1.1 to new:4.1.5


def seed_6(store, who=None):
    seed_session5_items(store, who)  # her five or six things, in the first related goal
    save_all(store, plain(qids={"6.1"}), who)  # the habit list that points at two of them and names a third


# ---------------------------------------------------------------- a first save, and the session kept as text
def test_a_first_save_gives_rev_1_by_the_person_and_writes_no_event(store):
    """Checks 16 and 26: a draft is not an event. The plan's first pin."""
    before = counts(store)
    out = save(store, body("1.1", "A text."))
    assert out["ok"] is True
    assert out["result"]["rev"] == 1
    assert out["result"]["conflict"] is False and out["result"]["date_in_past"] is False
    d = draft(store, "centre|1.1|0")
    assert (d["scope"], d["question"], d["item"], d["status"]) == ("centre", "1.1", "0", "open")
    assert (d["rev"], d["value"], d["value_source"]) == (1, "A text.", "person")
    assert (d["written_by"], d["written_via"]) == ("person", "web")
    assert counts(store) == before and draft_count(store) == 1  # no event, Meta.seq unchanged


def test_the_session_of_a_draft_is_the_parts_id_as_text(store):
    save(store, {**body("1.1", "A text."), "session": "centre"})
    d = draft(store, "centre|1.1|0")
    assert d["session"] == "centre" and isinstance(d["session"], str)


@pytest.mark.parametrize("sent", [1, "1", 0])
def test_a_number_is_no_part_and_a_save_into_it_is_refused(store, sent):
    refuse(lambda: save(store, {**body("1.1", "A text."), "session": sent}), "no_such_session")
    assert draft_count(store) == 0
    save(store, {**body("1.1", "A text."), "session": "centre"})  # the twin: the part's id
    assert draft_count(store) == 1


def test_the_same_answer_sent_twice_is_one_draft(store):
    save(store, {**body("1.1", "A text."), "session": "centre"})
    save(store, {**body("1.1", "A text."), "session": "centre"})
    assert draft_count(store) == 1
    d = draft(store, "centre|1.1|0")
    assert d["rev"] == 1 and d["alts"] == []  # the same value again is a retry: nothing changes


# ---------------------------------------------------------------- what an approved AI saves reads back as typed
def test_the_questions_1_to_3_saved_through_an_approved_connection_read_back_byte_for_byte(store, ai):
    """Check 25 (and 26): every fixture answer of the parts that hold Questions 1.x to 3.x, with its `That is all` marks, as the AI saves them."""
    before = counts(store)
    sent = [body_of(e) for e in plain(sessions=PARTS_1_TO_3)]
    for payload in sent:
        save(store, payload, ai)
    answers = {f"{b['scope']}|{b['question']}|{b['item']}": b["value"] for b in sent if "value" in b}
    marks = {f"{b['scope']}|{b['question']}|{b['item']}" for b in sent if b.get("that_is_all")}
    assert len(answers) >= 25 and marks == {"centre|3.1|end", "centre|3.5|end"}
    set_setting(
        store, "setup_kept", ["centre", "cost-and-obstacles"]
    )  # the parts read below need these kept (N20); a kept part takes no more drafts, so it is set last
    read_back = {d["key"]: d for n in sorted(PARTS_1_TO_3) for d in read(store, n)["drafts"]}
    assert set(read_back) == set(answers) | marks
    for key, value in answers.items():
        found = read_back[key]
        assert found["value"] == value, key
        assert (found["written_by"], found["written_via"]) == ("person", f"ai:{ai.id}"), key
        assert found["rev"] == 1 and found["status"] == "open", key
    assert counts(store) == (before[0], before[1])  # not one event, not one step of Meta.seq
    two_two = read_back["centre|2.2|0"]["value"]
    assert "\n" in two_two and "⛵" in two_two and '"' in two_two  # the line break, the emoji and the quotes survive
    three_three = read_back["centre|3.3|0"]["value"]
    assert len(three_three) == 643 and three_three == fixture_value("3.3")  # the long one, to the last character


def test_drafts_of_the_first_parts_and_the_ring_move_no_square_and_no_count(store, ai):
    """Check 27: saving drafts changes nothing the day shows (the squares and every header field but the setup line)."""
    before = day_body(store)
    save_all(store, plain(sessions=PARTS_1_TO_3 | {"ring"}), ai)
    assert draft_count(store) >= 30
    after = day_body(store)
    assert nodes_of(after) == nodes_of(before)
    assert {k: v for k, v in after["header"].items() if k != "setup"} == {
        k: v for k, v in before["header"].items() if k != "setup"
    }


# ---------------------------------------------------------------- the not-yet-known marker (checks 52, 53)
@pytest.mark.parametrize(("qid", "item", "scope"), [("1.4a", "0", "centre"), ("6.3", "new:6.1.3", GOAL)])
def test_the_marker_is_refused_where_the_question_never_accepts_it(store, ai, qid, item, scope):
    """Check 53: 1.4a and 6.3 item 3 (`routine` is a part for one goal, so its drafts are in the goal's scope). Nothing is stored; the message says what the answer is for."""
    seed_6(store)
    before, held = counts(store), all_drafts(store)
    error = refuse(lambda: save(store, body(qid, MARK, item=item, scope=scope), ai), NOT_YET)
    assert error.message.strip()
    nothing_written(store, before, held)


@pytest.mark.parametrize(
    ("qid", "item", "scope"),
    [
        ("1.7", "0", "centre"),
        ("2.4", "0", "centre"),
        ("3.4", "0", "centre"),
        ("4.4", "new:4.1.5", "centre"),
        ("5.5", "0", GOAL),
        ("5.r", "new:5.1.4", GOAL),
    ],
)
def test_the_marker_is_accepted_where_the_question_takes_it(store, ai, qid, item, scope):
    """Check 52: the twin of the refusals above. 1.7, 2.4, 3.4, 4.4 item 4, 5.5 and 5.r item 6."""
    seed_4(store)
    seed_session5_items(store)
    save(store, body(qid, MARK, item=item, scope=scope), ai)
    d = draft(store, f"{scope}|{qid}|{item}")
    assert d is not None and d["value"] == MARK and d["status"] == "open"
    assert d["written_via"] == f"ai:{ai.id}"


# ---------------------------------------------------------------- a date in the past (ruling 3)
@pytest.mark.parametrize(
    ("due", "past"), [("2026-11-02", True), ("2026-12-06", True), ("2026-12-07", False), ("2026-12-13", False)]
)
def test_a_due_date_before_today_is_stored_as_sent_and_flagged(store, due, past):
    """Ruling 3: accepted, never refused. Today is Monday 7 December 2026; the day itself is not before today."""
    seed_session5_items(store)
    value = [{"item": "new:5.1.1", "due_date": due}]
    out = save(store, body("5.9", value, scope=GOAL))
    assert out["result"]["date_in_past"] is past
    assert draft(store, f"{GOAL}|5.9|0")["value"] == value  # as sent


def test_a_list_with_one_past_date_among_future_ones_is_flagged(store):
    seed_session5_items(store)
    value = [{"item": "new:5.1.1", "due_date": "2026-12-13"}, {"item": "new:5.1.5", "due_date": "2026-11-02"}]
    assert save(store, body("5.9", value, scope=GOAL))["result"]["date_in_past"] is True


# ---------------------------------------------------------------- a suggestion the person adopts (ruling 7, check 37)
def test_a_suggestion_the_person_adopts_in_the_chat_becomes_the_value_marked_suggested_adopted(store, ai):
    seed_6(store)
    item, words = "draft:g-a|5.1|3", "Open the shed and do five minutes."
    save(store, body("6.3", item=item, scope=GOAL, suggestion=words), ai)
    held = draft(store, f"{GOAL}|6.3|{item}")
    assert held["suggestion"] == words and held["suggested_by"] == f"agent:{ai.slug}"
    assert held["value"] is None  # a suggestion is never the value
    save(store, body("6.3", item=item, scope=GOAL, use_suggestion=True), ai)
    d = draft(store, f"{GOAL}|6.3|{item}")
    assert d["value"] == words and d["value_source"] == "suggested_adopted"


def test_use_suggestion_with_no_suggestion_held_is_refused(store, ai):
    seed_6(store)
    before, held = counts(store), all_drafts(store)
    refuse(
        lambda: save(store, body("6.3", item="draft:g-a|5.1|4", scope=GOAL, use_suggestion=True), ai),
        "an_ai_cannot_suggest_here",
    )
    nothing_written(store, before, held)


def test_an_ai_suggestion_sits_beside_the_value_and_never_touches_it(store, ai):
    """Check 37: 1.4a keeps the person's words; the suggestion is `suggested_by` the agent."""
    save(store, body("1.4a", "Me in the boat at Cawsand."))
    words = "The club's launch log shows the Wren leaving Mount Batten with one person aboard."
    save(store, body("1.4a", suggestion=words), ai)
    d = draft(store, "centre|1.4a|0")
    assert d["suggestion"] == words and d["suggested_by"] == f"agent:{ai.slug}"
    assert d["value"] == "Me in the boat at Cawsand." and d["value_source"] == "person"
    assert (d["written_by"], d["written_via"]) == ("person", "web")  # whose value it is has not changed


@pytest.mark.parametrize("qid", ["1.1", "1.5", "2.1"])
def test_a_suggestion_is_refused_where_the_ai_only_saves(store, ai, qid):
    """Check 37: 1.1 and 1.5 are `save` questions, and a suggestion on any Session 2 question is refused."""
    before = counts(store)
    refuse(lambda: save(store, body(qid, suggestion="Try these words."), ai), "an_ai_cannot_suggest_here")
    nothing_written(store, before, {})


def test_a_suggestion_from_the_page_is_refused_too(store):
    refuse(lambda: save(store, body("1.4a", suggestion="Try these words.")), "an_ai_cannot_suggest_here")
    assert draft_count(store) == 0


# ---------------------------------------------------------------- the nearest Milestone (ruling 5)
def milestones(store):
    """Her Milestones for the first related goal, items 1 to 3, as the fixture gives them; returns the three values."""
    entries = [e for e in plain(qids={"5.3"}) if not e.get("that_is_all")]
    save_all(store, entries)
    return [e["value"] for e in entries]


def test_that_is_all_on_5_3_is_saved_when_the_nearest_milestone_is_complete(store):
    values = milestones(store)
    assert values[0]["target_date"] == MARK  # the first one named has no date yet: allowed at save time
    save(store, body("5.3", item="end", scope=GOAL, that_is_all=True))
    end = draft(store, f"{GOAL}|5.3|end")
    assert end is not None and end["value"] == {"that_is_all": True}


@pytest.mark.parametrize("unknown", ["target_date", "test_of_done"])
def test_that_is_all_on_5_3_is_refused_when_the_nearest_milestone_is_not_known(store, unknown):
    """Ruling 5: the last item before `That is all` is the nearest one; it needs a test of done and a date."""
    entries = [e for e in plain(qids={"5.3"}) if not e.get("that_is_all")]
    save_all(store, entries[:2])
    nearest = {**entries[2]["value"], unknown: MARK}
    save(store, body("5.3", nearest, item="3", scope=GOAL))  # saved: not-yet-known is allowed on any item at save time
    before = counts(store)
    refuse(
        lambda: save(store, body("5.3", item="end", scope=GOAL, that_is_all=True)),
        "the_nearest_milestone_needs_a_test_of_done_and_a_date",
    )
    assert draft(store, f"{GOAL}|5.3|end") is None and counts(store) == before


# ---------------------------------------------------------------- the return point (ruling 9, check 66)
@pytest.mark.parametrize(("answer", "expected"), [("No", "2.7a"), ("Yes", None), ("Not sure yet", None)])
def test_2_7b_no_sets_the_return_point_with_one_event_on_settings(store, answer, expected):
    events, before = settings_event_count(store), counts(store)
    save(store, body("2.7b", answer))
    assert settings_of(store).get("setup_return_to") == expected
    assert draft(store, "centre|2.7b|0")["value"] == answer
    if expected is None:
        assert counts(store) == before and settings_event_count(store) == events  # a draft alone writes no event
    else:
        assert settings_event_count(store) == events + 1
        assert counts(store)[0] == before[0] + 1


def test_2_7b_no_on_a_store_with_no_settings_saves_the_draft_and_creates_nothing_else(blank):
    before = counts(blank)
    save(blank, body("2.7b", "No"))
    assert draft(blank, "centre|2.7b|0")["value"] == "No"
    assert settings_of(blank) is None and counts(blank) == before


# ---------------------------------------------------------------- the write rule (check 69)
V0 = "About forty minutes on a weekday, more at weekends."
V1 = "Half an hour on weekdays, two hours on a Saturday morning."


def test_a_save_at_the_current_revision_replaces_the_value_and_raises_rev(store, ai):
    assert save(store, body("6.7a", V0), ai)["result"]["rev"] == 1
    out = save(store, body("6.7a", V1, base_rev=1))
    assert out["result"]["rev"] == 2 and out["result"]["conflict"] is False
    d = draft(store, "centre|6.7a|0")
    assert (d["value"], d["rev"], d["alts"]) == (V1, 2, [])


def test_two_stale_saves_are_both_kept_as_versions_and_the_value_stays(store, ai):
    """Check 69: the replay client and the page both arrive at base revision 1, after the draft has moved on."""
    save(store, body("6.7a", V0), ai)
    save(store, body("6.7a", V1, base_rev=1))  # rev 2
    from_ai = save(store, body("6.7a", "Forty minutes, whenever.", base_rev=1), ai)
    from_page = save(store, body("6.7a", "An hour a day.", base_rev=1))
    assert from_ai["result"]["conflict"] is True and from_page["result"]["conflict"] is True
    d = draft(store, "centre|6.7a|0")
    assert (d["value"], d["rev"]) == (V1, 2)
    assert [a["value"] for a in d["alts"]] == ["Forty minutes, whenever.", "An hour a day."]
    assert all(a["conflict"] is True and a["at"] for a in d["alts"])
    assert [(a["written_by"], a["written_via"]) for a in d["alts"]] == [("person", f"ai:{ai.id}"), ("person", "web")]


def test_the_same_value_again_with_an_old_revision_adds_no_version(store):
    save(store, body("6.7a", V0))
    save(store, body("6.7a", V1, base_rev=1))
    save(store, body("6.7a", V1, base_rev=1))  # it is the value already held: a retry, harmless
    d = draft(store, "centre|6.7a|0")
    assert (d["value"], d["rev"], d["alts"]) == (V1, 2, [])
    save(store, body("6.7a", V0, base_rev=1))  # an older wording, from a stale device: kept as a version
    save(store, body("6.7a", V0, base_rev=1))  # and its retry adds nothing
    d = draft(store, "centre|6.7a|0")
    assert [a["value"] for a in d["alts"]] == [V0] and d["value"] == V1


# ---------------------------------------------------------------- refusals, one each and in the plan's order
def test_a_save_into_an_unknown_session_or_question_is_refused(store):
    before = counts(store)
    unknown = {"session": "no-such-part", "question": "1.1", "item": "0", "scope": "centre", "value": "x"}
    refuse(lambda: save(store, unknown), "no_such_session")
    refuse(lambda: save(store, {**unknown, "session": "centre", "question": "9.9"}), "no_such_question")
    nothing_written(store, before, {})
    save(store, {**unknown, "session": "centre"})  # the twin: the same body in a part that exists
    assert draft(store, "centre|1.1|0") is not None


def test_a_question_is_saved_only_in_its_own_session(store):
    refuse(lambda: save(store, {**body("1.1", "x"), "session": "ring"}), "a_question_belongs_to_its_session")
    assert draft_count(store) == 0


ORDER = [
    ("an unknown session wins over everything", {"session": "no-such-part", "question": "9.9", "item": "1", "scope": "centre", "value": "x"}, None, "no_such_session"),
    ("an unknown question wins over a bad item", {"session": "centre", "question": "9.9", "item": "1", "scope": "centre", "value": "x"}, None, "no_such_question"),
    ("another session's question wins over a bad item", {"session": "ring", "question": "1.1", "item": "1", "scope": "centre", "value": "x"}, None, "a_question_belongs_to_its_session"),
    ("a save for a part of one goal with no goal wins over a bad item", body("5.2", "once", item="new:5.1.9"), None, "a_part_for_a_goal_names_its_goal"),
    ("a bad item wins over the AI's permission", body("1.4b", "Yes", item="1"), "ai", "an_item_is_0_for_one_answer"),
    ("the AI's permission wins over a bad shape", body("1.4b", "no such choice"), "ai", "an_ai_cannot_answer_this_question"),
    ("a bad shape wins over a bad revision", body("1.2", "31 August 2027", base_rev="x"), None, WRONG),
]  # fmt: skip


@pytest.mark.parametrize(("why", "payload", "door", "rule"), ORDER, ids=[o[0] for o in ORDER])
def test_when_a_save_breaks_two_rules_the_earlier_one_is_named(store, ai, why, payload, door, rule):  # noqa: ARG001
    before = counts(store)
    refuse(lambda: save(store, payload, ai if door == "ai" else None), rule)
    nothing_written(store, before, {})


def test_a_part_already_kept_takes_no_more_answers_but_the_next_one_does(store):
    set_setting(store, "setup_kept", ["centre"])
    before = counts(store)
    refuse(lambda: save(store, body("1.1", "Too late.")), "this_session_is_already_kept")
    refuse(
        lambda: save(store, body("1.1", "Too late.", item="1")), "this_session_is_already_kept"
    )  # before the item rules
    nothing_written(store, before, {})
    save(store, body("1.5", "Last August, the dinghy race."))  # the twin: `morning-1` is not kept


def test_an_idea_set_aside_is_accepted_whatever_part_is_kept_and_the_questions_of_that_part_are_not(store):
    set_setting(store, "setup_kept", ["centre", "ring"])
    save(
        store,
        {
            "session": "ring",
            "question": "L.0",
            "item": "1",
            "scope": "centre",
            "value": "Ask the leisure centre about the pool.",
        },
    )
    d = draft(store, "centre|L.0|1")
    assert d is not None and d["value"] == "Ask the leisure centre about the pool." and d["session"] == "ring"
    save(
        store, {"question": "L.0", "item": "2", "value": "Money: what the restoration costs."}
    )  # a capture needs no session
    assert draft(store, "centre|L.0|2")["value"] == "Money: what the restoration costs."
    refuse(
        lambda: save(store, body("4.1", "Another goal.", item="1")), "this_session_is_already_kept"
    )  # twin: a question of the kept part
    refuse(
        lambda: save(store, {"session": "ring", "question": "L.0", "item": "3", "scope": "centre", "value": MARK}),
        NOT_YET,
    )  # an idea is words, never `Not yet known`


def test_a_part_kept_for_one_goal_is_kept_for_that_goal_only(store):
    set_setting(store, "setup_kept", [f"block:{GOAL}"])
    refuse(lambda: save(store, body("5.1", "x", item="1", scope=GOAL)), "this_session_is_already_kept")
    save(store, body("5.1", "x", item="1", scope="g-b"))  # another related goal of the grid
    assert draft(store, "g-b|5.1|1") is not None


def test_a_part_for_one_goal_names_its_goal_and_takes_a_kept_related_goal(store):
    before = counts(store)
    refuse(lambda: save(store, body("5.1", "x", item="1")), "a_part_for_a_goal_names_its_goal")
    nothing_written(store, before, {})
    save(store, body("5.1", "x", item="1", scope=GOAL))
    assert draft(store, f"{GOAL}|5.1|1")["scope"] == GOAL


def test_a_single_answer_takes_item_0_and_a_repeated_one_takes_its_numbers(store):
    refuse(lambda: save(store, body("1.1", "x", item="1")), "an_item_is_0_for_one_answer")
    assert draft_count(store) == 0
    save(store, body("1.1", "x"))
    save(store, body("3.1", "A success.", item="1"))
    assert draft(store, "centre|3.1|1") is not None


def test_a_repeated_question_takes_at_most_its_maximum(store):
    refuse(lambda: save(store, body("3.1", "A success.", item="4")), "a_repeated_question_takes_at_most_its_maximum")
    assert draft_count(store) == 0
    save(store, body("3.1", "A success.", item="3"))  # repeat_max is 3
    assert draft(store, "centre|3.1|3") is not None


def test_a_for_each_item_must_name_a_thing_of_the_question(store):
    save(store, body("4.1", "Repair the hull.", item="1"))
    before = counts(store)
    refuse(lambda: save(store, body("4.3", "x", item="new:4.1.9")), "an_item_names_a_thing_of_this_question")
    nothing_written(store, before, all_drafts(store))
    save(store, body("4.3", "No sound hull, no boat.", item="new:4.1.1"))
    assert draft(store, "centre|4.3|new:4.1.1") is not None


@pytest.mark.parametrize("sent", ["x", 1.5, "1.5"])
def test_a_base_revision_must_be_a_whole_number(store, sent):
    refuse(lambda: save(store, body("1.1", "x", base_rev=sent)), "a_base_revision_is_a_whole_number")
    assert draft_count(store) == 0


@pytest.mark.parametrize("sent", [0, 1])
def test_a_whole_number_is_a_base_revision(store, sent):
    save(store, body("1.1", "x", base_rev=sent))
    assert draft(store, "centre|1.1|0")["value"] == "x"


@pytest.mark.parametrize(
    ("qid", "value"),
    [
        ("1.2", "31 August 2027"),
        ("1.2", "2027-02-30"),
        ("1.1", "   "),
        ("1.1", "x" * 2001),
        ("1.8a", "mine"),
        ("3.7", "no frame"),
    ],
)
def test_a_value_of_the_wrong_shape_is_refused_naming_the_value(store, qid, value):
    item = "1" if qid == "3.7" else "0"
    with pytest.raises(OpError) as caught:
        save(store, body(qid, value, item=item))
    assert caught.value.rule == WRONG and caught.value.path == "value"
    assert draft_count(store) == 0


@pytest.mark.parametrize(
    ("qid", "value"),
    [
        ("1.2", "2027-08-31"),
        ("1.1", "x" * 2000),
        ("1.8a", "yours"),
        ("3.7", {"when": "it rains", "i_will": "go indoors"}),
    ],
)
def test_a_value_of_the_right_shape_is_saved(store, qid, value):
    save(store, body(qid, value, item="1" if qid == "3.7" else "0"))
    assert draft(store, f"centre|{qid}|{'1' if qid == '3.7' else '0'}")["value"] == value


@pytest.mark.parametrize(
    "extra",
    [
        {"value": "x", "skip": True},
        {"value": "x", "that_is_all": True},
        {"value": "x", "suggestion": "y"},
        {"skip": True, "that_is_all": True},
        {},
    ],
    ids=["value+skip", "value+that_is_all", "value+suggestion", "skip+that_is_all", "nothing"],
)
def test_a_save_carries_exactly_one_of_value_suggestion_skip_and_that_is_all(store, extra):
    payload = {"session": "centre", "question": "1.1", "item": "0", "scope": "centre", **extra}
    before = counts(store)
    with pytest.raises(OpError):
        save(store, payload)
    nothing_written(store, before, {})


def test_an_optional_question_is_skipped_and_a_required_one_is_not(store):
    """Check 59: 6.10 is optional (the file says so); 1.2 is not."""
    assert QUESTION["6.10"].get("optional") and not QUESTION["1.2"].get("optional")
    before = counts(store)
    refuse(lambda: save(store, body("1.2", skip=True)), "only_an_optional_question_is_skipped")
    nothing_written(store, before, {})
    save(store, body("6.10", skip=True))
    d = draft(store, "centre|6.10|0")
    assert d["status"] == "skipped" and d["value"] is None and (d["written_by"], d["written_via"]) == ("person", "web")


# ---------------------------------------------------------------- what an AI may do on each question
@pytest.mark.parametrize(
    ("qid", "value"),
    [("1.4b", "Yes"), ("3.8b", {"choice": "Keep my date"}), ("6.7b", "Keep all of these")],
    ids=["1.4b", "3.8b", "6.7b"],
)
def test_a_question_only_the_page_answers_is_refused_to_an_ai_and_saved_for_the_page(store, ai, qid, value):
    """Checks 62 and 56: the three `ai: none` questions."""
    assert QUESTION[qid]["ai"] == "none"
    before = counts(store)
    refuse(lambda: save(store, body(qid, value), ai), "an_ai_cannot_answer_this_question")
    nothing_written(store, before, {})
    save(store, body(qid, value))  # the twin: the page saves it
    assert draft(store, f"centre|{qid}|0")["value"] == value


PRIVATE_BY_AI = [
    ("1.3a", "By 31 August 2027, I will have sailed her alone.", "0"),
    ("2.1", "I will have a boat that floats.", "0"),
    ("3.7", {"when": "it is too cold", "i_will": "use the lamp"}, "1"),
    ("7.1", "Advice on steaming planks.", "0"),
]


@pytest.mark.parametrize(("qid", "value", "item"), PRIVATE_BY_AI, ids=[p[0] for p in PRIVATE_BY_AI])
def test_with_the_switch_off_an_ai_cannot_save_a_private_answer(tmp_path, qid, value, item):
    """Check 73: 1.3a, 2.1, 3.7 and 7.1 are refused to an AI while `ai_reads_why` is off; the page may still save them."""
    s = loaded_store(tmp_path / "off", reads_why=False)
    who = connect_who(s)
    before = counts(s)
    refuse(lambda: save(s, body(qid, value, item=item), who), "this_answer_is_kept_from_ais")
    nothing_written(s, before, {})
    save(s, body(qid, value, item=item))  # the person's own save is not an AI's
    assert draft(s, f"centre|{qid}|{item}")["value"] == value
    s.close()


@pytest.mark.parametrize(
    ("qid", "value", "item"), [("1.4a", "Me in the boat at Cawsand.", "0"), ("4.1", "Repair the hull.", "1")]
)
def test_with_the_switch_off_an_ai_still_saves_what_is_not_private(tmp_path, qid, value, item):
    s = loaded_store(tmp_path / "off", reads_why=False)
    who = connect_who(s)
    save(s, body(qid, value, item=item), who)
    assert draft(s, f"centre|{qid}|{item}")["written_via"] == f"ai:{who.id}"
    s.close()


@pytest.mark.parametrize(("qid", "value", "item"), PRIVATE_BY_AI, ids=[p[0] for p in PRIVATE_BY_AI])
def test_with_the_switch_on_an_ai_saves_a_private_answer(tmp_path, qid, value, item):
    s = loaded_store(tmp_path / "on", reads_why=True)
    who = connect_who(s)
    save(s, body(qid, value, item=item), who)
    assert draft(s, f"centre|{qid}|{item}")["value"] == value
    s.close()


# ---------------------------------------------------------------- the writer check (5b's, used by every write)
@pytest.mark.parametrize(
    ("state", "rule"),
    [
        ("waiting", "this_connection_is_read_only"),
        ("read_only", "this_connection_is_read_only"),
        ("revoked", "this_connection_was_disconnected"),
        ("unknown", "this_connection_is_unknown"),
    ],
)
def test_a_connection_that_may_not_write_saves_no_draft(store, state, rule):
    if state == "waiting":
        who = oauth_who(store, approved=False)
    elif state == "read_only":
        who = connect_who(store, read_only=True)
    elif state == "revoked":
        who = connect_who(store)
        mod("ops.connections").revoke_ai(store, {"connection_id": who.id}, actor="person", via="web", now=NOW_MON)
    else:
        who = Who("c-zzzzzzzz", "ghost")
    before = counts(store)
    refuse(lambda: save(store, body("1.1", "A text."), who), rule)
    assert draft_count(store) == 0 and counts(store) == before


def test_an_ai_signed_in_but_not_approved_saves_nothing_until_it_is_approved(store):
    who = oauth_who(store, approved=False)
    refuse(lambda: save(store, body("1.1", "A text."), who), "this_connection_is_read_only")
    assert draft_count(store) == 0
    mod("ops.connections").approve_connection(
        store, {"connection_id": who.id, "read_only": False}, actor="person", via="web", now=NOW_MON
    )
    save(store, body("1.1", "A text."), who)
    d = draft(store, "centre|1.1|0")
    assert d["written_via"] == f"ai:{who.id}" and d["written_by"] == "person" and d["value"] == "A text."


def test_a_save_by_a_connection_stamps_the_time_it_last_wrote(store, ai):
    stamp = "MATCH (c:Connection {id: $id}) RETURN c.last_write_at AS t"
    assert not store.query(stamp, {"id": ai.id})[0]["t"]
    save(store, body("1.1", "A text."), ai)
    assert store.query(stamp, {"id": ai.id})[0]["t"]


# ---------------------------------------------------------------- 8.5 goes straight into Settings (check 124)
@pytest.mark.parametrize("door", ["web", "ai"])
def test_8_5_is_saved_straight_into_settings_with_one_event_and_no_draft(store, ai, door):
    who = ai if door == "ai" else None
    line = fixture_value("8.5")
    before = counts(store)
    save(store, body("8.5", line), who)
    assert settings_of(store)["grid_time_and_place"] == line
    assert draft_count(store) == 0
    events = settings_events(store, "save_draft")
    assert len(events) == 1 and events[0]["kind"] == "changed"
    assert events[0]["actor"] == "person"  # the person's words, relayed (B4)
    assert events[0]["via"] == (f"ai:{ai.id}" if door == "ai" else "web")
    assert counts(store)[0] == before[0] + 1


@pytest.mark.parametrize("what", [{"skip": True}, {"value": MARK}], ids=["skip", "not yet known"])
def test_8_5_skipped_or_not_yet_known_writes_nothing(store, ai, what):
    save(store, body("8.5", "At breakfast, on my phone."), ai)
    before = counts(store)
    payload = {"session": "first-day", "question": "8.5", "item": "0", "scope": "centre", **what}
    save(store, payload, ai)
    assert settings_of(store)["grid_time_and_place"] == "At breakfast, on my phone."  # not blanked
    assert draft_count(store) == 0 and counts(store) == before


# ---------------------------------------------------------------- skip_session (check 61)
@pytest.mark.parametrize("door", ["web", "ai"])
def test_skip_session_on_the_optional_part_is_recorded_once_as_the_persons_act(store, ai, door):
    who = ai if door == "ai" else None
    before = counts(store)
    skip(store, "help", who)
    skipped = settings_of(store)["setup_skipped"]
    assert skipped == ["help"] and all(isinstance(x, str) for x in skipped)
    events = settings_events(store, "skip_session")
    assert len(events) == 1 and events[0]["kind"] == "changed" and events[0]["actor"] == "person"
    assert events[0]["via"] == (f"ai:{ai.id}" if door == "ai" else "web")
    after = counts(store)
    assert after[0] == before[0] + 1 and draft_count(store) == 0  # the part recorded nothing
    skip(store, "help", who)  # a second call
    assert counts(store) == after and len(settings_events(store, "skip_session")) == 1


@pytest.mark.parametrize("part", ["centre", "ring", "block", "first-day", "cost-and-obstacles"])
def test_a_part_that_is_not_optional_cannot_be_skipped(store, ai, part):
    before = counts(store)
    refuse(lambda: skip(store, part, ai), "only_an_optional_part_is_passed")
    assert counts(store) == before and not settings_of(store).get("setup_skipped")


@pytest.mark.parametrize("sent", [7, "7"])
def test_a_number_is_no_part_to_skip(store, ai, sent):
    refuse(lambda: skip(store, sent, ai), "no_such_session")


# ---------------------------------------------------------------- open_session
def test_open_session_records_the_part_once_as_text(store):
    set_setting(store, "setup_kept", ["centre"])  # `morning-1` is opened once the centre is kept (N20)
    events = settings_event_count(store)
    out = open_(store, "morning-1")
    assert out["ok"] is True and LABEL["morning-1"] in json.dumps(
        out, ensure_ascii=False
    )  # it returns the position, with its label
    opened = settings_of(store)["setup_opened"]
    assert opened == ["morning-1"] and isinstance(opened[0], str)
    assert settings_event_count(store) == events + 1
    after = counts(store)
    open_(store, "morning-1")
    assert counts(store) == after  # a second call writes nothing


def test_open_a_part_for_one_goal_records_the_goal_it_opens_on(store):
    set_setting(store, "setup_kept", ["centre", "ring"])
    open_(store, "block", scope=GOAL)
    assert settings_of(store)["setup_opened"] == [f"block:{GOAL}"]


def test_open_session_on_a_store_with_no_settings_writes_nothing(blank):
    before = counts(blank)
    out = open_(blank, "centre")
    assert out["ok"] is True and LABEL["centre"] in json.dumps(out, ensure_ascii=False)
    assert settings_of(blank) is None and counts(blank) == before


def test_open_session_names_an_unknown_part(store):
    before = counts(store)
    refuse(lambda: open_(store, "no-such-part"), "no_such_session")
    refuse(lambda: open_(store, 9), "no_such_session")
    assert counts(store) == before


# ---------------------------------------------------------------- the setup completes once (checks 124, 125)
def when_complete(store):
    value = settings_of(store).get("setup_complete_on")
    return None if value is None else str(value)[:10]


def test_opening_first_day_completes_the_setup_once_and_a_second_call_writes_nothing(tmp_path):
    """Check 125: a centre with a test of done, a live goal with a Habit due today, a reason on every link, the first sitting kept."""
    s = completion_store(tmp_path / "c")
    assert when_complete(s) is None and settings_events(s, "check_setup_complete") == []
    open_(s, "first-day")
    assert when_complete(s) == "2026-12-07" and settings_of(s)["setup_opened"] == ["first-day"]
    done = settings_events(s, "check_setup_complete")
    assert len(done) == 1 and done[0]["actor"] == "system" and done[0]["kind"] == "changed"
    after = counts(s)
    open_(s, "first-day")
    assert (
        counts(s) == after and len(settings_events(s, "check_setup_complete")) == 1 and when_complete(s) == "2026-12-07"
    )
    s.close()


def test_the_setup_does_not_complete_before_first_day_is_opened(tmp_path):
    """The twin: every other test holds, and the write that would complete it comes before `first-day` is in `setup_opened`."""
    s = completion_store(tmp_path / "c", skipped=[])
    skip(s, "help")
    open_(s, "morning-1")
    assert when_complete(s) is None and settings_events(s, "check_setup_complete") == []
    s.close()


def test_skip_session_checks_the_completion_when_first_day_is_already_open(tmp_path):
    s = completion_store(tmp_path / "c", skipped=[], opened=["first-day"])
    assert when_complete(s) is None
    skip(s, "help")
    assert when_complete(s) == "2026-12-07" and len(settings_events(s, "check_setup_complete")) == 1
    s.close()


def test_the_8_5_save_checks_the_completion_when_first_day_is_already_open(tmp_path):
    s = completion_store(tmp_path / "c", opened=["first-day"])
    assert when_complete(s) is None
    save(s, body("8.5", "At breakfast, on my phone."))
    assert when_complete(s) == "2026-12-07"
    assert len(settings_events(s, "save_draft")) == 1 and len(settings_events(s, "check_setup_complete")) == 1
    s.close()


def test_with_no_target_on_any_day_it_stays_unset_and_the_first_write_that_makes_one_completes_it(tmp_path, client):
    """Check 125, second half, as A-16 states it: on Tuesday a grid with no Habit at all has no live square with a target on any day, so opening `first-day` leaves it unset;
    the first write that gives a square a target (a new daily Habit) completes it. (With the monthly Habit, whose own day is a later one, it completes at once: see test_open_parts_v2.)"""
    s = completion_store(tmp_path / "c", bare=True)
    open_(s, "first-day", now=NOW_TUE)
    assert when_complete(s) is None and settings_events(s, "check_setup_complete") == []
    app = client(s, allowed_origins=[ORIGIN], clock=CLOCK_TUE)
    made = good(
        post(
            app,
            "create_node",
            {
                "type": "Habit",
                "title": "h-new",
                "fields": {"minimum": "One minute."},
                "parent_id": "g-a",
                "position": 1,
                "reason": "A daily habit under g-a.",
                "idempotency_key": new_key(),
            },
        )
    )
    assert when_complete(s) == "2026-12-08"
    done = settings_events(s, "check_setup_complete")
    assert len(done) == 1 and done[0]["actor"] == "system"
    good(
        post(app, "record_event", {"kind": "done", "node_id": made["result"]["node_id"], "idempotency_key": new_key()})
    )
    assert when_complete(s) == "2026-12-08" and len(settings_events(s, "check_setup_complete")) == 1  # never again
    s.close()


def test_with_a_target_only_on_its_own_day_the_setup_completes_when_first_day_is_opened(tmp_path):
    """A-16, the twin: the monthly Habit has no target on Tuesday but has one on its own day, so opening `first-day` completes the setup, once."""
    s = completion_store(tmp_path / "c")
    open_(s, "first-day", now=NOW_TUE)
    assert when_complete(s) == "2026-12-08"
    assert len(settings_events(s, "check_setup_complete")) == 1
    s.close()


# ---------------------------------------------------------------- the header's setup line
def day_header(c):
    r = c.get("/api/day")
    assert r.status_code == 200, r.text
    return r.json()["header"]


def test_the_header_says_complete_with_no_next_session_once_the_setup_is_complete(tmp_path, client):
    s = completion_store(tmp_path / "c")
    app = client(s, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    before = day_header(app)["setup"]
    assert (
        before["complete"] is False and str(before["next_session"]) == "another-goal"
    )  # the first goal is broken down; the offer of another stands
    set_setting(s, "setup_opened", ["another-goal"])
    assert (
        str(day_header(app)["setup"]["next_session"]) == "another-goal"
    )  # opening it without an answer keeps the position
    save(s, body("4.11", {"choice": "Go to my grid"}, item="1", scope="centre"))
    assert str(day_header(app)["setup"]["next_session"]) == "first-day"  # answering `Go to my grid` ends the loop
    open_(s, "first-day")
    after = day_header(app)["setup"]
    assert (
        after["complete"] is True and after["next_session"] is None and after["label"] is None
    )  # the app opens on the grid once the setup is complete
    s.close()


def test_the_header_names_the_next_session_its_label_and_the_open_drafts_waiting(blank, client):
    save(blank, body("1.1", "A text."))
    save(blank, body("1.2", "2027-08-31"))
    save(blank, body("6.10", skip=True))  # a skipped draft is not waiting
    setup = day_header(client(blank, allowed_origins=[ORIGIN], clock=CLOCK_MON))["setup"]
    assert setup["complete"] is False and str(setup["next_session"]) == "centre"
    assert setup["label"] == LABEL["centre"]
    assert [(str(w["session"]), w["scope"], w["count"]) for w in setup["drafts_waiting"]] == [("centre", "centre", 2)]


def test_the_header_counts_open_drafts_per_session_and_scope(store, client):
    save_all(store, plain(qids={"1.1", "1.2"}))
    save(store, body("5.1", "Strip the varnish.", item="1", scope=GOAL))
    waiting = day_header(client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON))["setup"]["drafts_waiting"]
    assert sorted((str(w["session"]), w["scope"], w["count"]) for w in waiting) == [
        ("block", GOAL, 1),
        ("centre", "centre", 2),
    ]


def test_the_header_with_no_drafts_waits_for_none(store, client):
    setup = day_header(client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON))["setup"]
    assert setup["drafts_waiting"] == [] and setup["label"] == LABEL["centre"]


def test_the_header_label_follows_the_next_part(store, client):
    app = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    set_setting(store, "setup_kept", ["centre", "ring"])
    setup = day_header(app)["setup"]
    assert str(setup["next_session"]) == "start" and setup["label"] == LABEL["start"]
    set_setting(store, "setup_kept", SETUP_DONE)
    setup = day_header(app)["setup"]
    assert (
        str(setup["next_session"]) == "another-goal" and setup["label"] == LABEL["another-goal"]
    )  # `block` and `routine` are kept for a goal


# ---------------------------------------------------------------- the script says which part may be passed and which is saved straight
def test_a_part_may_be_passed_when_the_script_says_it_is_optional(store, ai, swap):
    """`optional` is the script's word, not a part id. Here `ring` is optional and `help` is not."""
    swap.use(script_with(**{"ring": {"optional": True}, "help": {"optional": False}}))
    before = counts(store)
    with pytest.raises(OpError):
        skip(store, "help", ai)
    assert counts(store) == before
    skip(store, "ring", ai)
    assert settings_of(store)["setup_skipped"] == ["ring"]
    assert len(settings_events(store, "skip_session")) == 1


def test_a_part_is_saved_straight_into_settings_when_the_script_says_keep_none(store, swap):
    """`keep: none` is the script's word, not a part id. Here `routine-after-a-week` is saved straight (6.7a stores `settings.daily_time`)."""
    swap.use(script_with(**{"routine-after-a-week": {"keep": "none"}, "first-day": {"keep": "own"}}))
    save(store, body("6.7a", "Half an hour on weekdays."))
    assert settings_of(store)["daily_time"] == "Half an hour on weekdays."
    assert draft_count(store) == 0 and len(settings_events(store, "save_draft")) == 1


def test_a_part_with_its_own_keep_is_a_draft_even_when_it_is_first_day(store, swap):
    """The twin of the test above: 8.5 stays a draft when the script gives `first-day` its own Keep."""
    swap.use(script_with(**{"routine-after-a-week": {"keep": "none"}, "first-day": {"keep": "own"}}))
    save(store, body("8.5", "At breakfast, on my phone."))
    assert draft(store, "centre|8.5|0")["value"] == "At breakfast, on my phone."
    assert settings_of(store).get("grid_time_and_place") is None and settings_events(store, "save_draft") == []
