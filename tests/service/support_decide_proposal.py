"""Step 12c1: the store and the helpers shared by test_decide_proposal.py. Written by the tester; the builder never edits tests/.

Names the tests expect the builder to implement (architecture 8.2 row `decide_proposal`, 7.5 `:Proposal`, Story 7.3; the spec gives the operation and its effects, the field names are
the tester's, "derived"):
    POST /api/ops/decide_proposal  {proposal_id, decision, reason?, use_suggested_reason?, idempotency_key}   the person in the app only
        decision                  `confirm` or `reject` (`edit` exists in 8.2 but is not pinned here: the spec says nothing of what it changes)
        reason                    the person's own words, for `confirm`
        use_suggested_reason      true is the screen's `Use these words`: the reason is the proposal's `suggested_reason`
        confirm   needs a reason (typed, or the suggestion taken). During a setup session (the proposal's part is not yet kept) the proposal becomes DRAFTS of that session
                  (`:Draft` records of the proposal's `session` and `question`), never a node or a link; its status becomes `confirmed`, `decided_at` and `result_id` are set,
                  one event of kind `proposal_confirmed` is written on it, and every waiting proposal that named it as `proposal:<id>` now names its `result_id`.
                  The drafts carry `reason_source`: `suggested:<proposer's actor>` when the suggestion was taken, `person` when the person typed the words (AD-20, Story 7.3).
        reject    status `rejected`, `decided_at`, one event `proposal_rejected`; every proposal that depends on it becomes `depends_on_rejected`.
        Refused (HTTP 409 or 422, nothing written): confirm with no reason or a blank one, an unknown decision, a proposal that is already decided, an agent (409), an unknown id (404).
The proposals are made by the real merged operation `ops.proposals.propose`, as an AI would, on the day grid of support_setup_drafts_and_tools (`loaded_store`).
"""

from support_record_and_patch import NOW_MON, ORIGIN, new_key, post
from support_setup_drafts_and_tools import connect_who

from conftest import mod

PARENT = "g-b"
REASON = "The survey is what lets this goal move, in my words."


def propose_batch(store, who=None):
    """One batch of an AI's: two node proposals (a Step with the suggestion `The sale cannot go ahead without it.` and a Habit) and one link from the Step to g-b at position 4.

    Returns `(who, ids)` with `ids` = {"step", "habit", "link"} the three proposal ids."""
    who = who or connect_who(store, name="ChatGPT")
    body = {
        "session": "block",
        "question": "5.2",
        "scope": PARENT,
        "nodes": [
            {
                "handle": "a",
                "type": "Step",
                "title": "Book the survey",
                "suggested_reason": "The sale cannot go ahead without it.",
            },
            {
                "handle": "b",
                "type": "Habit",
                "title": "Walk the hull once a week",
                "suggested_reason": "A small look finds a leak early.",
            },
        ],
        "links": [
            {
                "type": "SUPPORTS",
                "from": "a",
                "to": PARENT,
                "position": 4,
                "suggested_reason": "The survey is what lets this goal move.",
            }
        ],
    }
    mod("ops.proposals").propose(store, body, now=NOW_MON, **who.kw)
    rows = store.query("MATCH (p:Proposal) RETURN properties(p) AS p ORDER BY p.created_at, p.id")
    by_kind = [r["p"] for r in rows]
    step = next(p for p in by_kind if p["kind"] == "node" and "Book the survey" in p["payload_json"])
    habit = next(p for p in by_kind if p["kind"] == "node" and "Walk the hull" in p["payload_json"])
    link = next(p for p in by_kind if p["kind"] == "link")
    return who, {"step": step["id"], "habit": habit["id"], "link": link["id"]}


def decide(c, proposal_id, decision, key=None, origin=ORIGIN, headers=None, **more):
    body = {"proposal_id": proposal_id, "decision": decision, "idempotency_key": key or new_key(), **more}
    if headers is None:
        return post(c, "decide_proposal", body, origin)
    sent = {} if origin is None else {"Origin": origin}
    return c.post("/api/ops/decide_proposal", json=body, headers={**sent, **headers})


def proposal(store, proposal_id):
    return store.query("MATCH (p:Proposal {id:$id}) RETURN properties(p) AS p", {"id": proposal_id})[0]["p"]


def drafts(store):
    return store.query("MATCH (d:Draft) RETURN properties(d) AS p ORDER BY d.key")


def node_count(store):
    return store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]


def events_of_kind(store, kind):
    return store.query(
        "MATCH (e:Event {kind:$k})-[:ON]->(p:Proposal) RETURN e.id AS id, e.actor AS actor, e.via AS via, p.id AS proposal ORDER BY e.seq",
        {"k": kind},
    )
