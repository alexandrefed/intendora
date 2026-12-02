"""Fix slice fix-ai-1, fault 1: `save_draft` through the connector without `session`. Written by the tester; the builder never edits tests/.

Today the connector answers `no_such_session` ("There is no Session None.") when `session` is left out. Wanted: the session is the one
that holds the question in the served script, and the save is the same as if it had been given. When `session` is given and the question
is not in it, the save is refused with the rule that already exists for that, `a_question_belongs_to_its_session` (plan section 3), and
nothing is stored.

Derived: the tests go through the real connector (FastMCP client, a private token), as the AI does, and read the store afterwards.
"""

import json

import pytest
import support_connector_world
from support_connector_serve import refusal_in, run_client, text_of
from support_setup_drafts_and_tools import GOAL, SESSION_OF, all_drafts, draft, draft_count, set_setting

world = support_connector_world.world  # the fixture, shared with this slice's other connector tests


def call(w, arguments):
    return json.loads(text_of(run_client(w.live, w.token, lambda c: c.call_tool("save_draft", arguments))))


def refusal(w, arguments):
    async def go(client):
        try:
            await client.call_tool("save_draft", arguments)
        except Exception as exc:
            return exc
        return None

    exc = run_client(w.live, w.token, go)
    assert exc is not None, "the call was not refused"
    return refusal_in(exc)


# ---------------------------------------------------------------- the save without a session
@pytest.mark.parametrize(
    "question, text", [("1.1", "A boat that floats."), ("2.1", "Mornings on the water."), ("3.3", "The rope slipped.")]
)
def test_a_save_without_a_session_lands_in_the_session_that_holds_the_question(world, question, text):
    w = world(blank=True)
    out = call(w, {"question": question, "value": text})
    assert out["ok"] is True and out["result"]["rev"] == 1
    d = draft(w.store, f"centre|{question}|0")
    assert d is not None and d["value"] == text
    assert d["session"] == str(SESSION_OF[question]) and d["scope"] == "centre" and d["item"] == "0"
    assert draft_count(w.store) == 1


def test_a_save_without_a_session_is_the_same_draft_as_one_with_it(world):
    w = world(blank=True)
    call(w, {"question": "1.1", "value": "Without the session."})
    call(w, {"session": "centre", "question": "1.2", "value": "2027-08-31"})
    plain = draft(w.store, "centre|1.1|0")
    given = draft(w.store, "centre|1.2|0")
    keys = {"session", "scope", "item", "status", "rev", "value_source", "written_by", "written_via"}
    assert {k: plain[k] for k in keys} == {k: given[k] for k in keys}
    assert (
        plain["written_via"] == f"ai:{w.connection_id}" and plain["written_by"] == "person"
    )  # the person's words, relayed


def test_a_save_without_a_session_names_the_goal_of_a_part_for_one_goal_the_same_way(world):
    w = world()
    out = call(w, {"question": "5.1", "item": "1", "scope": GOAL, "value": "Rig the sails."})
    assert out["ok"] is True
    d = draft(w.store, f"{GOAL}|5.1|1")
    assert d is not None and d["session"] == "block" and d["value"] == "Rig the sails."
    assert (
        refusal(w, {"question": "5.1", "item": "2", "value": "Painting."})["rule"] == "a_part_for_a_goal_names_its_goal"
    )  # no scope
    assert draft_count(w.store) == 1


def test_a_save_without_a_session_for_a_question_that_is_not_in_the_script_is_refused_as_such(world):
    w = world(blank=True)
    error = refusal(w, {"question": "9.9", "value": "x"})
    assert error["rule"] == "no_such_question"  # not `no_such_session`: the session was never the problem
    assert draft_count(w.store) == 0


def test_a_save_without_a_session_still_checks_everything_else(world):
    w = world(blank=True)
    assert refusal(w, {"question": "1.2", "value": "a long time ago"})["rule"] == "a_draft_value_has_the_wrong_shape"
    assert refusal(w, {"question": "1.4b", "value": "Yes"})["rule"] == "an_ai_cannot_answer_this_question"
    assert refusal(w, {"question": "1.1"})["rule"] == "a_save_carries_exactly_one_thing"
    assert draft_count(w.store) == 0


# ---------------------------------------------------------------- the session given
def test_the_right_session_given_saves_as_before(world):  # the twin
    w = world(blank=True)
    call(w, {"session": "centre", "question": "1.1", "value": "With the session."})
    call(w, {"session": "centre", "question": "2.1", "value": "As a text."})  # a part is named by its id, which is text
    assert sorted(all_drafts(w.store)) == ["centre|1.1|0", "centre|2.1|0"]


def test_a_session_that_does_not_hold_the_question_is_refused_and_nothing_is_stored(world):
    w = world()
    set_setting(
        w.store, "setup_kept", ["centre"]
    )  # so that the parts named below can be opened: only the question's home is wrong
    error = refusal(w, {"session": "morning-1", "question": "3.3", "value": "Wrong session."})
    assert error["rule"] == "a_question_belongs_to_its_session"
    assert (
        refusal(w, {"session": "morning-3", "question": "3.3", "value": "Wrong again."})["rule"]
        == "a_question_belongs_to_its_session"
    )
    assert draft_count(w.store) == 0
    call(
        w, {"session": "morning-2", "question": "3.3", "value": "Right session."}
    )  # the same question is fine in its own session
    assert draft_count(w.store) == 1


def test_a_session_that_does_not_exist_is_still_no_such_session(world):
    w = world(blank=True)
    for gone in (99, 1, "no-such-part"):  # a number is no part in version 2
        assert refusal(w, {"session": gone, "question": "1.1", "value": "x"})["rule"] == "no_such_session", gone
    assert draft_count(w.store) == 0
