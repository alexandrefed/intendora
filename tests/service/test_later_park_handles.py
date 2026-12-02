"""Two more pins on an idea set aside with `Not now, later` (Story 7.5; UX 00-setup-overview lines 59, 73 and 99; L.0 and L.1 of the script). Written by the tester; the builder never edits tests/.

1. After Keep of `month-choice` with a `Let it go`, Keep's own result carries the undo handle of the `let_it_go` event: its event id together with the key of the draft it removed, one handle for each idea let go. The page
   needs it to offer Undo at once. `reverse_event` with that id brings the idea back as a parked draft with the same words. (Derived, 8.4's "the compensating event" and the write result's `undo` of 8.1: the names are not pinned,
   only that a handle holding both the id of the `let_it_go` event the store holds and the draft's key is somewhere in the result.)
2. `save_draft` of an L.0 idea with NO `item`: the server gives it the next free number of its scope and returns it, as the key `<scope>|L.0|<n>`; two such saves give two different numbers; each scope counts for itself; a
   save with an explicit item keeps that item; a question that is not an idea still needs its item. (Derived from "n counting up per scope" of the coordinator's pin; the script's `answer_shape` sends the item, which stays allowed.)
"""

import pytest
from support_keep_session import inner, keep
from support_keepv2 import HULL, seeded
from support_record_and_patch import NOW_MON, counts, new_key
from support_setup_drafts_and_tools import PAGE, connect_who, refuse, save

from conftest import mod
from intendora.ops import OpError


def idea(words, item=None, scope="centre"):
    out = {"question": "L.0", "scope": scope, "value": words}
    if item is not None:
        out["item"] = str(item)
    return out


def answer(n, choice):
    return {"session": "month-choice", "question": "L.1", "item": str(n), "scope": "centre", "value": choice}


@pytest.fixture
def month(tmp_path):
    store, who = seeded(tmp_path / "month", "start")
    yield store, who
    store.close()


def draft_rows(store):
    rows = store.query("MATCH (d:Draft {question: 'L.0'}) RETURN properties(d) AS p ORDER BY d.key")
    return {r["p"]["key"]: r["p"] for r in rows}


def strings_of(value, found=None):
    found = found if found is not None else []
    if isinstance(value, dict):
        for v in value.values():
            strings_of(v, found)
    elif isinstance(value, (list, tuple)):
        for v in value:
            strings_of(v, found)
    elif isinstance(value, str):
        found.append(value)
    return found


def handle_for(result, draft_key, event_id):
    """True when some dict or list in the result holds, together, the draft's key and the `let_it_go` event's id."""

    def walk(value):
        if isinstance(value, dict):
            if {draft_key, event_id} <= set(strings_of(value)):
                return True
            return any(walk(v) for v in value.values())
        if isinstance(value, (list, tuple)):
            return any(walk(v) for v in value)
        return False

    return walk(result)


def let_it_go_events(store):
    return store.query(
        "MATCH (e:Event) WHERE e.op = 'let_it_go' RETURN e.id AS id, e.before_json AS before ORDER BY e.seq"
    )


# ---------------------------------------------------------------- 1 Keep hands back the undo of a Let it go
def test_keep_returns_let_go_with_each_ideas_key_and_the_undo_that_brings_it_back(month):
    """Keep's result holds `let_go: [{key, undo: {operation: "reverse_event", event_id}}]`, one entry for each idea let go, and the event id is the `let_it_go` event the store holds."""
    store, _who = month
    for n, words in ((1, "Learn to weld"), (2, "Ask the club about a mooring"), (3, "A boat name")):
        save(store, idea(words, n))
    save(store, answer(1, "Let it go"))
    save(store, answer(2, "Keep it for later"))
    save(store, answer(3, "Let it go"))
    result = inner(keep(store, "month-choice"))
    events = let_it_go_events(store)
    assert len(events) == 2, events
    by_key = {("centre|L.0|1" if "Learn to weld" in e["before"] else "centre|L.0|3"): e["id"] for e in events}
    got = {entry["key"]: entry for entry in result["let_go"]}
    assert sorted(got) == ["centre|L.0|1", "centre|L.0|3"], (
        "the idea kept for later has no entry, the two let go each have one"
    )
    for key, event_id in by_key.items():
        assert got[key]["undo"] == {"operation": "reverse_event", "event_id": event_id}, got[key]
        assert handle_for(result, key, event_id)
    before = counts(store)
    mod("ops.record").reverse_event(
        store, {"event_id": got["centre|L.0|1"]["undo"]["event_id"], "idempotency_key": new_key()}, now=NOW_MON, **PAGE
    )
    back = draft_rows(store)
    assert back["centre|L.0|1"]["status"] == "parked" and back["centre|L.0|1"]["value_json"] == '"Learn to weld"'
    assert "centre|L.0|3" not in back, "reversing one idea brought another back"
    assert counts(store)[0] > before[0]


def test_let_go_is_only_on_a_real_keep_and_only_when_something_was_let_go(month):
    store, _who = month
    save(store, idea("Learn to weld", 1))
    save(store, answer(1, "Let it go"))
    dry = inner(keep(store, "month-choice", dry_run=True))
    assert "let_go" not in dry and "centre|L.0|1" in draft_rows(store), "a dry run let an idea go or promised an undo"
    assert let_it_go_events(store) == []
    real = inner(keep(store, "month-choice"))
    assert [e["key"] for e in real["let_go"]] == ["centre|L.0|1"]


def test_a_keep_with_nothing_let_go_carries_no_undo(month):  # the twin
    store, _who = month
    save(store, idea("Learn to weld", 1))
    save(store, answer(1, "Keep it for later"))
    result = inner(keep(store, "month-choice"))
    assert let_it_go_events(store) == []
    assert "let_go" not in result and not [s for s in strings_of(result) if s.startswith("e-")], (
        "an undo is in a result that let nothing go"
    )


# ---------------------------------------------------------------- 2 the server numbers an idea saved without an item
def test_an_idea_with_no_item_gets_the_next_free_number_of_its_scope_and_it_is_returned(month):
    store, _who = month
    one = save(store, idea("Learn to weld"))["result"]["draft"]
    two = save(store, idea("Ask the club about a mooring"))["result"]["draft"]
    assert (one["key"], one["item"]) == ("centre|L.0|1", "1"), one
    assert (two["key"], two["item"]) == ("centre|L.0|2", "2") and one["key"] != two["key"], two
    other = save(store, idea("A name for the ninth goal", scope=HULL))["result"]["draft"]
    assert other["key"] == f"{HULL}|L.0|1", "each scope counts for itself"
    assert sorted(draft_rows(store)) == sorted(["centre|L.0|1", "centre|L.0|2", f"{HULL}|L.0|1"])
    assert {d["status"] for d in draft_rows(store).values()} == {"parked"}


def test_a_number_given_is_the_number_kept_and_the_server_never_reuses_it(month):
    store, _who = month
    kept = save(store, idea("An idea with its own number", 5))["result"]["draft"]
    assert kept["key"] == "centre|L.0|5"
    given = save(store, idea("No number given"))["result"]["draft"]
    assert given["key"] == "centre|L.0|6", given  # one more than the highest n of the scope
    again = save(store, idea("Still no number"))["result"]["draft"]
    assert again["key"] == "centre|L.0|7", again
    assert draft_rows(store)["centre|L.0|5"]["value_json"] == '"An idea with its own number"', (
        "an explicit item was overwritten"
    )


def test_an_ai_relaying_an_idea_with_no_item_gets_a_number_too_and_the_idea_is_the_persons(month):
    store, who = month
    saved = save(store, idea("Ask the club about a mooring"), who)["result"]["draft"]
    assert saved["key"] == "centre|L.0|1" and saved["written_by"] == "person" and saved["written_via"] == f"ai:{who.id}"


def test_a_question_that_is_not_an_idea_still_needs_its_item_and_an_idea_is_still_words(month):  # the twins' refusals
    from support_setup_drafts_and_tools import MARK

    store, _who = month
    before = counts(store)
    refuse(
        lambda: save(store, {"session": "block", "question": "5.1", "scope": HULL, "value": "A thing to do"}),
        "an_item_names_a_thing_of_this_question",
    )
    refuse(lambda: save(store, idea(MARK)), "not_yet_known_is_not_an_answer_here")
    with pytest.raises(OpError):
        save(store, idea("Not a number", "one"))
    assert counts(store) == before and draft_rows(store) == {}


_ = connect_who
