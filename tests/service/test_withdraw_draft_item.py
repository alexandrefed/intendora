"""Withdrawing a draft item: a line the person deletes from a list while answering is never kept (architecture 8.2 `save_draft`, 8.3 Keep). Written by the tester; the builder never edits tests/.

Decision (orchestrator): `save_draft` accepts {question, scope, item, withdraw: true, idempotency_key} and no value. The draft item is removed, or marked withdrawn, so that Keep and `open_session` ignore it; nothing is written to the grid;
it is refused when the item does not exist; Keep never writes a withdrawn item; the session read (`open_session`'s position and the part's drafts) no longer shows it. A 5.1b cross-out is another thing and keeps parking.

Pinned (all derived from that decision; the refusal's rule name `no_such_draft_item_to_withdraw` is derived too):
    * withdrawing 5.1's item 1 (picked at 5.9, so otherwise a Step) leaves no Step with its words after Keep, no parked draft either, and Keep still keeps the part;
    * the same call on an item with no draft is refused and changes nothing; the twin on an existing item is accepted;
    * a withdrawal writes no node, no link and no event on the grid;
    * the part's drafts as the session read returns them do not list the withdrawn item;
    * the other list questions take it too: 4.1, 3.1, and the one-answer questions 3.3 and 3.6 at item `0`;
    * 5.1b still parks a crossed-out item (its 5.1 draft stays, status parked) while a withdrawn one is not parked: both in one Keep.
Not pinned: whether the draft row is deleted or marked, so the test accepts either (`_gone`).
"""

import pytest
from support_keep_session import inner, keep, written_state
from support_keepv2 import HULL, SEED_IDS, block_items, drafts_by_status, entries, save, save_entries, seeded
from support_record_and_patch import new_key
from support_setup_drafts_and_tools import body, read, refuse

TITLES = block_items()  # "1" to "6": 5.1's brainstorm for the hull
RULE = "no_such_draft_item_to_withdraw"


def withdraw(store, session, qid, item, scope, who=None):
    payload = {
        "session": session, "question": qid, "scope": scope, "item": item, "withdraw": True, "idempotency_key": new_key(),
    }  # fmt: skip
    return save(store, payload, who)


def _gone(store, key):
    """Withdrawn: no draft under the key, or one marked withdrawn."""
    return drafts_by_status(store).get(key) in (None, "withdrawn")


def hull_block(path):
    store, who = seeded(path, "start")
    save_entries(store, entries("block", scope="new:4.1.1"), SEED_IDS, who)
    return store, who


@pytest.fixture
def hull(tmp_path):
    store, who = hull_block(tmp_path / "hull")
    yield store, who
    store.close()


def test_withdrawing_a_missing_item_is_refused_and_withdrawing_an_existing_one_is_accepted(hull):
    store, who = hull
    before = written_state(store)
    refuse(lambda: withdraw(store, "block", "5.1", "99", HULL, who), RULE)
    assert written_state(store) == before
    assert withdraw(store, "block", "5.1", "1", HULL, who)["ok"] is True
    assert _gone(store, f"{HULL}|5.1|1")


def test_a_withdrawn_item_is_never_kept_and_the_part_is_still_kept(hull):
    """Item 1 is picked at 5.9, so it would be a Step; withdrawn, it is no node and no parked draft. Its neighbour (item 5, also picked) is the twin: still a Step."""
    store, who = hull
    withdraw(store, "block", "5.1", "1", HULL, who)
    out = inner(keep(store, "block", scope=HULL))
    assert out["kept"] is True
    assert store.query("MATCH (n:Node {title: $t}) RETURN n.id AS id", {"t": TITLES["1"]}) == []
    assert len(store.query("MATCH (n:Step {title: $t}) RETURN n.id AS id", {"t": TITLES["5"]})) == 1
    assert drafts_by_status(store).get(f"{HULL}|5.1|1") != "parked"
    assert _gone(store, f"{HULL}|5.1|1")


def test_a_withdrawal_writes_nothing_to_the_grid(hull):
    store, who = hull
    nodes = store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]
    links = store.query("MATCH (:Node)-[r]->(:Node) RETURN count(r) AS n")[0]["n"]
    events = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    withdraw(store, "block", "5.1", "6", HULL, who)
    assert store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"] == nodes
    assert store.query("MATCH (:Node)-[r]->(:Node) RETURN count(r) AS n")[0]["n"] == links
    assert store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"] == events
    assert _gone(store, f"{HULL}|5.1|6")


def test_the_session_read_no_longer_returns_a_withdrawn_item(hull):
    """The twin item 2 stays listed; item 1 is gone from the part's drafts after the withdrawal (and is there before it)."""
    store, who = hull
    keys = lambda: {d["key"] for d in read(store, "block", scope=HULL, who=who)["drafts"]}  # noqa: E731
    assert {f"{HULL}|5.1|1", f"{HULL}|5.1|2"} <= keys()
    withdraw(store, "block", "5.1", "1", HULL, who)
    after = keys()
    assert f"{HULL}|5.1|1" not in after and f"{HULL}|5.1|2" in after


def test_a_crossed_out_item_is_parked_and_a_withdrawn_one_is_not(tmp_path):
    """5.1b keeps its meaning: item 2 crossed out at 5.1b is parked with its draft; item 6 withdrawn is not parked, and item 2 is not withdrawn."""
    store, who = hull_block(tmp_path / "cross")
    try:
        save(store, body("5.1b", ["new:5.1.2"], item="0", scope=HULL), who)
        withdraw(store, "block", "5.1", "6", HULL, who)
        assert inner(keep(store, "block", scope=HULL))["kept"] is True
        states = drafts_by_status(store, HULL)
        assert states[f"{HULL}|5.1|2"] == "parked"
        assert states.get(f"{HULL}|5.1|6") not in ("parked", "open")
        assert store.query("MATCH (n:Step {title: $t}) RETURN n.id AS id", {"t": TITLES["2"]}) == []
    finally:
        store.close()


# the other list questions: (part, question, scope, item, the answer saved first)
OTHERS = [
    ("ring", "4.1", "centre", "3", "New sails and rigging, fitted by me."),
    ("morning-1", "3.1", "centre", "2", "Learning to swim properly at 44."),
    ("morning-2", "3.3", "centre", "0", "In spring 2021 I started on the Wren the first time."),
    ("cost-and-obstacles", "3.6", "centre", "0", "Winter. The garage is freezing and I stop going out."),
]


@pytest.mark.parametrize("part, qid, scope, item, text", OTHERS, ids=[o[1] for o in OTHERS])
def test_the_other_list_questions_take_a_withdrawal_too(tmp_path, part, qid, scope, item, text):
    store, who = seeded(tmp_path / qid, "centre")
    try:
        key = f"{scope}|{qid}|{item}"
        save(store, body(qid, text, item=item, scope=scope), who)
        assert key in drafts_by_status(store)  # the twin: the draft was there
        before = written_state(store)
        refuse(lambda: withdraw(store, part, qid, "77", scope, who), RULE)
        assert written_state(store) == before
        assert withdraw(store, part, qid, item, scope, who)["ok"] is True
        assert _gone(store, key)
    finally:
        store.close()
