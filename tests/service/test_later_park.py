"""An idea set aside with `Not now, later` is kept as a parked draft, never on the grid, never counted, and comes back at the first monthly revision (Story 7.5; UX 00-setup-overview lines 59, 73 and 99). Written by the tester; the builder never edits tests/.

Spec lines read (and the script's own, `sessions-v2.json` L.0 and L.1):
    UX 59    "`Not now, later` sits beside any new idea from the first sitting on. The idea is kept as a draft, never on the grid, and listed once at the first monthly revision, with no count."
    UX 73    "... an idea set aside with `Not now, later` ... a parked draft that is shown again at a named moment."; 99: "a parked draft (for example `centre|L.0|<n>`), shown again at the next breakdown or at the first monthly revision, never on the grid".
    L.0      saved "at any time, from any door, as a parked draft with key `centre|L.0|<n>`", the caller sends the item `n`; its `ai` permission is `save` (an AI relays the person's words).
    L.1      "You set these aside for later. For each one: place it now, keep it for later, or let it go."; `Place it now` "opens the usual way of adding a node for that idea, with its own reason; the draft stays until then";
             `Keep it for later` leaves it for the next monthly revision; `Let it go` removes it. "Nothing is counted."
    4.b1     asked when `entity_count related_goal` is above eight: the count is 4.1's items plus the titles 4.2 adds (nothing else).

Readings and where this file departs from the coordinator's wording (said again in the report):
    * the spec lets any door save L.0 (an AI relays the person's idea; the draft says `written_via ai:...`), so that is allowed here; what an agent can NOT do is act: Keep is the person's alone (`keeping_happens_in_the_app`), so
      an agent's L.1 answers change nothing until the person keeps.
    * `n` is sent by the caller (an item left out is refused today), counted per scope: `centre|L.0|1` and `<goal>|L.0|1` are two drafts.
    * derived, not in the spec: `Let it go` writes one `changed` event (op `let_it_go`, ON the Settings, `before_json` naming the draft's key and words) and `reverse_event` on it brings the draft back, parked, with the same words;
      `Place it now` is finished by `create_node` with the field `later_idea` naming the draft: the node is made through the normal path, with its own reason, and that draft is removed in the same transaction.
"""

import json

import pytest
from support_keep_session import inner, keep
from support_keepv2 import HULL, seeded
from support_record_and_patch import NOW_MON, counts, new_key
from support_setup_drafts_and_tools import PAGE, connect_who, refuse, save
from support_setup_position import at, kept, loaded, pos, put

from conftest import mod
from intendora.ops import OpError


def idea(n, words, scope="centre", **more):
    return {"question": "L.0", "item": str(n), "scope": scope, "value": words, **more}


def answer(n, choice, scope="centre"):
    return {"session": "month-choice", "question": "L.1", "item": str(n), "scope": scope, "value": choice}


def drafts_of(store, question):
    rows = store.query("MATCH (d:Draft {question: $q}) RETURN properties(d) AS p ORDER BY d.key", {"q": question})
    return {r["p"]["key"]: r["p"] for r in rows}


def statuses(store):
    return {r["k"]: r["s"] for r in store.query("MATCH (d:Draft) RETURN d.key AS k, d.status AS s")}


def words_of(props):
    return json.loads(props["value_json"])


def grid_state(store):
    nodes = store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]
    links = store.query("MATCH (:Node)-[r:SUPPORTS|REQUIRES|BLOCKS]->(:Node) RETURN count(r) AS n")[0]["n"]
    return nodes, links


@pytest.fixture
def month(tmp_path):
    store, who = seeded(tmp_path / "month", "start")
    yield store, who
    store.close()


@pytest.fixture
def first(tmp_path):
    s = loaded(tmp_path)
    yield s
    s.close()


# ---------------------------------------------------------------- 1 saving the idea
def test_a_not_now_later_idea_is_saved_as_a_parked_draft_keyed_by_scope_and_n(month):
    store, _who = month
    for n, words in ((1, "Learn to weld"), (2, "Ask the club about a mooring")):
        save(store, idea(n, words))
    save(
        store, idea(1, "A ninth goal, for later", scope=HULL)
    )  # the ninth-goal screen (4.b1) saves its set-aside name under its own scope
    found = drafts_of(store, "L.0")
    assert sorted(found) == ["centre|L.0|1", "centre|L.0|2", f"{HULL}|L.0|1"], sorted(found)
    assert {k: v["status"] for k, v in found.items()} == {k: "parked" for k in found}, (
        "an idea set aside is parked from the moment it is saved"
    )
    assert words_of(found["centre|L.0|2"]) == "Ask the club about a mooring"
    assert (found["centre|L.0|1"]["written_by"], found["centre|L.0|1"]["written_via"]) == ("person", "web")


def test_an_idea_relayed_by_an_ai_is_the_persons_words_in_a_parked_draft_too(month):  # the spec's "from any door"
    store, who = month
    save(store, idea(1, "Ask the club about a mooring"), who)
    (found,) = drafts_of(store, "L.0").values()
    assert found["status"] == "parked" and found["written_by"] == "person" and found["written_via"] == f"ai:{who.id}", (
        found
    )


def test_an_idea_is_words_and_never_not_yet_known(first):  # the half that stays
    from support_setup_drafts_and_tools import MARK

    refuse(lambda: save(first, idea(1, MARK)), "not_yet_known_is_not_an_answer_here")
    refuse(
        lambda: save(first, {"question": "L.0", "scope": "centre", "value": MARK}),
        "not_yet_known_is_not_an_answer_here",
    )
    assert drafts_of(first, "L.0") == {}


def test_an_idea_saved_without_an_item_is_numbered_by_the_server_one_past_the_highest_of_its_scope(first):
    """The item the caller sends is optional for L.0: left out, the draft is `<scope>|L.0|<n>` with n one more than the highest n of that scope (1 in an empty scope), parked, and the answer names it."""
    one = save(first, {"question": "L.0", "scope": "centre", "value": "Learn to weld"})["result"]["draft"]
    assert (one["key"], one["item"], one["status"]) == ("centre|L.0|1", "1", "parked"), one
    two = save(first, {"question": "L.0", "scope": "centre", "value": "Ask the club about a mooring"})["result"][
        "draft"
    ]
    assert (two["key"], two["item"]) == ("centre|L.0|2", "2") and two["key"] != one["key"]
    other = save(first, {"question": "L.0", "scope": "g-a", "value": "A ninth goal, for later"})["result"]["draft"]
    assert other["key"] == "g-a|L.0|1", "another scope starts at 1"
    save(
        first, idea(7, "An idea with its own number")
    )  # a given item works as it did, and the next number is one past the highest
    after = save(first, {"question": "L.0", "scope": "centre", "value": "After seven"})["result"]["draft"]
    assert after["key"] == "centre|L.0|8", after
    assert sorted(drafts_of(first, "L.0")) == [
        "centre|L.0|1",
        "centre|L.0|2",
        "centre|L.0|7",
        "centre|L.0|8",
        "g-a|L.0|1",
    ]
    assert {d["status"] for d in drafts_of(first, "L.0").values()} == {"parked"}


def test_a_save_without_an_item_for_any_other_question_is_still_refused_and_a_bad_item_for_an_idea_too(
    first,
):  # the twins
    before = counts(first)
    refuse(
        lambda: save(first, {"session": "ring", "question": "4.1", "scope": "centre", "value": "A goal"}),
        "an_item_names_a_thing_of_this_question",
    )
    with pytest.raises(OpError):
        save(first, idea("x", "one"))  # an item that is not a number
    assert counts(first) == before and drafts_of(first, "L.0") == {}


# ---------------------------------------------------------------- 2 never on the grid, never counted
def test_a_keep_of_a_part_never_writes_an_idea_as_a_node_or_link_and_leaves_it_parked(month):
    store, _who = month
    for n, words in ((1, "Learn to weld"), (2, "Ask the club about a mooring")):
        save(store, idea(n, words))
    before = grid_state(store)
    inner(keep(store, "month-choice"))
    assert grid_state(store) == before, "a node or a link was written"
    assert not store.query(
        "MATCH (n:Node) WHERE n.title IN ['Learn to weld', 'Ask the club about a mooring'] RETURN n.id AS id"
    )
    assert {k: s for k, s in statuses(store).items() if "|L.0|" in k} == {
        "centre|L.0|1": "parked",
        "centre|L.0|2": "parked",
    }


def four_handles(store, extra_titles):
    for n in range(1, 6):
        put(store, "4.1", str(n), f"A goal {n}")
    put(store, "4.1", "end", {"that_is_all": True})
    put(
        store,
        "4.2",
        "0",
        [{"item": f"new:4.1.{n}"} for n in range(1, 6)] + [{"title": f"Added {n}"} for n in range(extra_titles)],
    )


def test_the_rings_count_of_goals_does_not_include_the_ideas_set_aside(first):
    kept(first, "centre")
    four_handles(first, 3)  # eight goals
    for n in range(1, 5):
        put(first, "L.0", str(n), f"An idea {n}", part="ring", status="parked")
    assert at(pos(first, session="ring")) == ("4.3", "new:4.1.1"), "four ideas made a ninth goal"
    four_handles(first, 4)  # the twin: a real ninth goal does ask the question
    assert at(pos(first, session="ring")) == ("4.b1", "0")


# ---------------------------------------------------------------- 3 L.1 lists each parked draft once, with no count
def keys_of(value, found=None):
    found = found if found is not None else []
    if isinstance(value, dict):
        for k, v in value.items():
            found.append(k)
            keys_of(v, found)
    elif isinstance(value, list):
        for v in value:
            keys_of(v, found)
    return found


def test_l_1_asks_once_for_each_parked_idea_in_order_and_no_count_is_said(first):
    kept(first, "centre", "ring", "ring-check:1")
    put(first, "4.9", "0", {"moved_most": None, "make_live": None, "park": None, "reason": None}, part="month-choice")
    assert pos(first, session="month-choice")["question_id"] is None  # nothing set aside: nothing asked
    for n, words in ((1, "Ask the leisure centre."), (2, "Money."), (3, "A boat name.")):
        put(first, "L.0", str(n), words, part="block", status="parked")
    asked = []
    for n in (1, 2, 3):
        position = pos(first, session="month-choice")
        asked.append(at(position))
        put(first, "L.1", str(n), "Keep it for later", part="month-choice")
    assert asked == [("L.1", "1"), ("L.1", "2"), ("L.1", "3")], "each idea once, in the order it was set aside"
    assert pos(first, session="month-choice")["question_id"] is None
    shown = mod("ops.setup_read").read_session_script(first, session="month-choice", now=NOW_MON, **PAGE)
    assert not [
        k for k in keys_of(shown) if k.lower() in {"count", "total", "ideas_count", "later_count", "number_of_ideas"}
    ], "a count is in the read"
    text = mod("content").load_script()
    question = next(
        q for s in text["sessions"] if s["id"] == "month-choice" for q in s["questions"] if q["id"] == "L.1"
    )
    assert not any(ch.isdigit() for ch in question["text"]), "the question line says a number"


# ---------------------------------------------------------------- 4 the three answers
def test_keep_it_for_later_and_place_it_now_leave_the_draft_and_write_no_node(month):
    store, who = month
    for n, words in ((1, "Learn to weld"), (2, "Ask the club about a mooring")):
        save(store, idea(n, words))
    save(store, answer(1, "Keep it for later"))
    save(store, answer(2, "Place it now"))
    before = grid_state(store)
    inner(keep(store, "month-choice"))
    assert grid_state(store) == before
    left = statuses(store)
    assert left["centre|L.0|1"] == "parked" and left["centre|L.0|2"] == "parked", (
        "the draft stays until the add flow makes the node"
    )
    assert not [k for k in left if "|L.1|" in k], "the answers themselves are consumed"


def test_let_it_go_removes_the_draft_with_one_event_and_reversing_it_brings_the_idea_back(month):
    store, _who = month
    save(store, idea(1, "Learn to weld"))
    save(store, idea(2, "Ask the club about a mooring"))
    save(store, answer(1, "Let it go"))
    save(store, answer(2, "Keep it for later"))
    inner(keep(store, "month-choice"))
    assert "centre|L.0|1" not in statuses(store) and statuses(store)["centre|L.0|2"] == "parked"
    gone = store.query(
        "MATCH (e:Event) WHERE e.op = 'let_it_go' RETURN e.id AS id, e.kind AS kind, e.before_json AS before ORDER BY e.seq"
    )
    assert len(gone) == 1 and gone[0]["kind"] == "changed", gone
    assert "centre|L.0|1" in gone[0]["before"] and "Learn to weld" in gone[0]["before"]
    before = counts(store)
    mod("ops.record").reverse_event(
        store, {"event_id": gone[0]["id"], "idempotency_key": new_key()}, now=NOW_MON, **PAGE
    )
    back = drafts_of(store, "L.0")["centre|L.0|1"]
    assert back["status"] == "parked" and words_of(back) == "Learn to weld", "the idea did not come back as it was"
    assert counts(store)[0] > before[0], "a reversal writes an event; nothing is deleted"


def test_place_it_now_is_finished_by_the_normal_add_flow_which_removes_the_draft(month):
    store, _who = month
    save(store, idea(1, "Learn to weld"))
    nodes_before = grid_state(store)[0]
    out = mod("ops.nodes").create_node(
        store,
        {
            "type": "Step",
            "title": "Learn to weld",
            "parent_id": HULL,
            "waiting": True,
            "reason": "A thing the boat will need.",
            "later_idea": "centre|L.0|1",
            "idempotency_key": new_key(),
        },
        now=NOW_MON,
        **PAGE,
    )
    assert out["ok"] is True and grid_state(store)[0] == nodes_before + 1
    assert "centre|L.0|1" not in statuses(store), "the idea is still set aside after it was placed"
    twin = mod("ops.nodes").create_node(
        store,
        {
            "type": "Step",
            "title": "Another thing",
            "parent_id": HULL,
            "waiting": True,
            "reason": "It can wait.",
            "idempotency_key": new_key(),
        },
        now=NOW_MON,
        **PAGE,
    )
    assert twin["ok"] is True  # the same call without an idea still works


# ---------------------------------------------------------------- 5 an agent cannot act
def test_an_agent_cannot_keep_and_its_l_1_answers_change_nothing_until_the_person_keeps(month):
    store, who = month
    save(store, idea(1, "Learn to weld"))
    save(store, answer(1, "Let it go"), who)  # an AI may relay the person's choice as a draft (ai: save) ...
    assert "centre|L.0|1" in statuses(store), "an answer saved is not an act"
    before = counts(store)
    with pytest.raises(OpError) as caught:
        mod("ops.keep").keep_session(
            store,
            {"session": "month-choice", "scope": "centre", "lines": [], "idempotency_key": new_key()},
            now=NOW_MON,
            **who.kw,
        )
    assert caught.value.rule == "keeping_happens_in_the_app"  # ... but the act is the person's Keep
    assert counts(store) == before and "centre|L.0|1" in statuses(store)
    inner(keep(store, "month-choice"))  # the person's Keep acts
    assert "centre|L.0|1" not in statuses(store)


_ = connect_who
