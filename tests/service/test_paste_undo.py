"""Step 14b, the server's half: the page's `Undo` after `Accept` needs something that does not exist today. Written by the tester; the builder never edits tests/.

SAID PLAINLY: after the person accepts a paste, the page shows one `Undo` (Story 7.10 with the one-undo rule of Story 4.2: "accepting applies through the same operations as any write, with one undo"). Today
`propose_pasted` returns `{batch_id, proposals, repairs}` with no event to undo, and `reverse_event` refuses a `proposed` event (`that_kind_of_event_is_not_undone_here`). The tester's reading (derived; the names are the
builder's to change as long as the page and these tests agree):
  * the applying call (not the dry run) returns `event_id`, the id of the paste's first `proposed` event;
  * `reverse_event {event_id}` on it takes back THE WHOLE PASTE: every proposal of that batch stops waiting, one `undone` event is written, no square and no node changes;
  * only the person's own act: an agent cannot undo it; undoing it twice is refused as any undo is (`this_is_already_undone`); another paste's proposals stay waiting.
Each must-refuse sits beside its allowed twin.
"""

import json

import pytest
from support_record_and_patch import NOW_MON, new_key
from support_setup_drafts_and_tools import loaded_store

from conftest import mod
from intendora.ops import OpError

PARENT, SESSION = "g-b", "block"
STEPS = [
    {"title": "Book the survey", "type": "Step", "reason": "The sale cannot go ahead without it.", "position": 4},
    {"title": "Walk the hull once a week", "type": "Step", "reason": "A small look finds a leak early.", "position": 5},
]
OTHER = [{"title": "Order the larch", "type": "Step", "reason": "Planks come first.", "position": 6}]


@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "s")
    yield s
    s.close()


def paste(store, items, **more):
    payload = {
        "session": SESSION,
        "scope": PARENT,
        "text": json.dumps({"proposals": items}),
        "idempotency_key": new_key(),
        **more,
    }
    return mod("ops.paste").propose_pasted(store, payload, actor="person", via="web", now=NOW_MON)


def undo(store, event_id, *, actor="person", via="web"):
    return mod("ops.record").reverse_event(
        store, {"event_id": event_id, "idempotency_key": new_key()}, actor=actor, via=via, now=NOW_MON
    )


def waiting(store):
    return sorted(
        json.loads(r["payload"])["title"]
        for r in store.query("MATCH (p:Proposal) WHERE p.status = 'waiting' RETURN p.payload_json AS payload")
    )


def event_of(out):
    return out["result"].get("event_id")


def test_the_applying_call_returns_the_event_to_undo_and_the_dry_run_returns_none(store):
    dry = paste(store, STEPS, dry_run=True)
    assert "event_id" not in dry["result"], "a dry run wrote nothing, so there is nothing to undo"
    applied = paste(store, STEPS)
    event_id = event_of(applied)
    assert isinstance(event_id, str) and event_id, applied["result"]
    kinds = store.query("MATCH (e:Event {id: $id}) RETURN e.kind AS kind", {"id": event_id})
    assert [r["kind"] for r in kinds] == ["proposed"], "the id is of the paste's `proposed` event"


def test_one_undo_takes_back_the_whole_paste_and_changes_no_square(store):
    event_id = event_of(paste(store, STEPS))
    assert waiting(store) == ["Book the survey", "Walk the hull once a week"]
    day = mod("ops.day").read_day(store, now=NOW_MON)["cells"]
    nodes = store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]
    out = undo(store, event_id)
    assert out["ok"] is True, out
    assert waiting(store) == [], "a proposal of the paste is still waiting"
    assert store.query("MATCH (e:Event {kind: 'undone'}) RETURN count(e) AS n")[0]["n"] == 1, "one undo is one event"
    assert mod("ops.day").read_day(store, now=NOW_MON)["cells"] == day
    assert store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"] == nodes


def test_undoing_twice_is_refused_beside_the_first_undo_that_works(store):
    event_id = event_of(paste(store, STEPS))
    undo(store, event_id)
    with pytest.raises(OpError) as raised:
        undo(store, event_id)
    assert raised.value.rule == "this_is_already_undone", raised.value.rule
    assert waiting(store) == []


def test_an_agent_cannot_undo_the_persons_paste_but_the_person_can(store):
    event_id = event_of(paste(store, STEPS))
    with pytest.raises(OpError) as raised:
        undo(store, event_id, actor="agent:helper", via="cli")
    assert raised.value.rule == "an_agent_reverses_only_its_own_events", raised.value.rule
    assert waiting(store) == ["Book the survey", "Walk the hull once a week"], "the refused undo changed something"
    assert undo(store, event_id)["ok"] is True


def test_undoing_one_paste_leaves_another_pastes_proposals_waiting(store):
    first = event_of(paste(store, STEPS))
    second = event_of(paste(store, OTHER))
    undo(store, second)
    assert waiting(store) == ["Book the survey", "Walk the hull once a week"]  # the twin: only the second went
    undo(store, first)
    assert waiting(store) == []
