"""Step 15d1: the grid and the helpers shared by test_dates_and_research.py. Written by the tester; the builder never edits tests/.

Names the tests expect the builder to implement (architecture 8.2 rows `answer_date_question` and `answer_research`, AD-21, Appendix C B5, Story 10.4; the spec gives the
operations and what they set, the field names are the tester's, "derived"):
    POST /api/ops/answer_date_question  {node_id, answer, reason?, date?, idempotency_key}
        answer  one of `change_plan`, `redate`, `shrink`, `drop`, `rethink` (`rethink` is for the centre Goal only)
        reason  text, needed (non-empty after trimming) for `redate`; date  `YYYY-MM-DD`, needed for `redate`
        The node is a Goal or Milestone with a `target_date`. Every answer sets `date_question_for` to the target date the question was asked for (the passed one); `redate` also
        sets `target_date` to `date`; `drop` also sets `archived_at`. One transaction, ONE `changed` event whose `op` is `answer_date_question` (8.2's own example: "a drop is
        `changed` with `op: answer_date_question`"), carrying the reason. Refused: a node with no date, an answer already given for this date, an unknown answer, `redate`
        without a reason or a valid date, `rethink` on a node that is not the centre, an agent. The write result's `undo` is `{operation: "reverse_event", event_id}`.
    POST /api/ops/answer_research       {node_id, answer, note?, idempotency_key}
        answer  `yes` or `no`
        The node is a Step with a `decision`. Sets `decision_answer` to the answer and `date_question_for` to its `due_date`, and records the Step `done` (op `answer_research`),
        in one transaction (ONE event, kind `done`). Refused: a Step without a `decision`, a node that is not a Step, a Step already answered, another answer value, an agent.
    reverse_event on the `done` of `answer_research` (B5): writes `undone` with a REVERSES link, removes `decision_answer`, keeps `date_question_for`, and `answer_research`
        is accepted on that Step again.
    reverse_event on the `changed` event of `answer_date_question` (8.4: "a `changed` event restoring `before_json`") puts the date and the archive mark back as they were.
Today is Monday 2026-12-07 (CLOCK_MON), so every date of the grid below has passed.

The grid is `research_grid()`: `shown_grid()` of support_note_shown (g-centre with the Milestones m-late 2026-12-01 and m-late2 2026-12-02 and the research Step s-research due 2026-12-03,
decision "Do I take the course?") plus two Steps with a passed due date under g-centre (positions 6 and 7): `s-plain` (no decision) and `s-research-b` (a second research Step).
"""

import copy

from support_note_shown import shown_grid
from support_record_and_patch import LOADED_AT, ORIGIN, new_key, post

from conftest import mod

NEW_DATE = "2026-12-20"
REASON = "The supplier moved the delivery."


def research_grid():
    data = copy.deepcopy(shown_grid())
    base = {"important": False, "urgent": False, "owner": "person"}
    data["nodes"] += [
        {"id": "s-plain", "type": "Step", "title": "s-plain", "due_date": "2026-12-02", **base},
        {
            "id": "s-research-b",
            "type": "Step",
            "title": "s-research-b",
            "due_date": "2026-12-04",
            "decision": "Do I move house?",
            **base,
        },
    ]
    for position, node_id in ((6, "s-plain"), (7, "s-research-b")):
        data["links"].append(
            {
                "type": "SUPPORTS",
                "from": node_id,
                "to": "g-centre",
                "reason": f"{node_id} helps g-centre",
                "position": position,
                "rank": position,
            }
        )
    return data


def open_research(path):
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, research_grid(), now=LOADED_AT)
    return s


def date_answer(c, node_id, answer, key=None, origin=ORIGIN, headers=None, **more):
    body = {"node_id": node_id, "answer": answer, "idempotency_key": key or new_key(), **more}
    if headers is None:
        return post(c, "answer_date_question", body, origin)
    sent = {} if origin is None else {"Origin": origin}
    return c.post("/api/ops/answer_date_question", json=body, headers={**sent, **headers})


def redate(c, node_id, date=NEW_DATE, reason=REASON, **more):
    return date_answer(c, node_id, "redate", date=date, reason=reason, **more)


def research_answer(c, node_id, answer, key=None, origin=ORIGIN, headers=None, **more):
    body = {"node_id": node_id, "answer": answer, "idempotency_key": key or new_key(), **more}
    if headers is None:
        return post(c, "answer_research", body, origin)
    sent = {} if origin is None else {"Origin": origin}
    return c.post("/api/ops/answer_research", json=body, headers={**sent, **headers})


def events_with_op(store, op):
    """Every event written by `op`, oldest first: id, kind, actor, via, the text of its note and of its after_json, and the node it is ON."""
    return store.query(
        "MATCH (e:Event {op:$op})-[:ON]->(n:Node) RETURN e.id AS id, e.kind AS kind, e.actor AS actor, e.via AS via, "
        "e.note AS note, e.after_json AS after_json, n.id AS node ORDER BY e.seq",
        {"op": op},
    )
