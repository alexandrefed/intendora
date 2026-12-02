"""Step 15n: the grid and the helpers shared by test_note_shown.py. Written by the tester; the builder never edits tests/.

The door: `POST /api/ops/note_shown` on `create_app(store, allowed_origins=[ORIGIN], clock=)`, the page's Origin header (the person, via web), a JSON
body, the write result of architecture 8.1 (support_record_and_patch.good) or the one error shape.

Names the tests expect the builder to implement (architecture AD-21 and 8.2 row `note_shown`; Story 10.1; the brief gives the operation and what it
sets, the field names are the tester's, "derived"):
    note_shown  {what, targets?, idempotency_key}
        what     one of morning_strip, date_question, research_question, review_listing, revisit_question, low_capacity_suggestion
        targets  a list: node ids for date_question, research_question and review_listing; question ids for revisit_question; absent for the
                 two that name nothing
        sets (AD-21): morning_strip -> Settings.morning_strip_shown_day = the person's day; low_capacity_suggestion ->
                 Settings.low_capacity_suggestion_shown_day = the person's day; date_question -> the node's `date_question_for` = its `target_date`;
                 research_question -> the Step's `date_question_for` = its `due_date`; review_listing -> each node's `date_review_listed_for` = its
                 `target_date` (a Milestone or Goal) or `due_date` (a Step); revisit_question -> the question ids leave Settings.revisit_at_first_monthly
        one call that sets something new is ONE transaction with ONE `changed` event whose `op` is `note_shown` (the History hides it unless asked, by its op);
        a call that sets nothing new writes nothing (`events` is []), and so does a retry with the first call's key.
        An unknown `what`, a target that is not what `what` needs, or a missing target is refused. An agent is refused: the page calls it, for the person.
    Today is the person's day (service clock minus the day start), not the calendar date.
"""

import copy

from support_header import header_grid
from support_record_and_patch import LOADED_AT, ORIGIN, new_key, post

from conftest import mod


def shown_grid():
    """`header_grid()` (support_header) plus three nodes that carry a date. Invented data.

    m-late    Milestone, g-centre position 3, target_date 2026-12-01, test of done
    m-late2   Milestone, g-centre position 4, target_date 2026-12-02
    s-research  Step, g-centre position 5, due_date 2026-12-03, decision "Do I take the course?"
    """
    data = copy.deepcopy(header_grid())
    base = {"important": False, "urgent": False, "owner": "person"}

    def sup(frm, pos):
        return {
            "type": "SUPPORTS",
            "from": frm,
            "to": "g-centre",
            "reason": f"{frm} helps g-centre",
            "position": pos,
            "rank": pos,
        }

    data["nodes"] += [
        {
            "id": "m-late",
            "type": "Milestone",
            "title": "m-late",
            "test_of_done": "x",
            "target_date": "2026-12-01",
            **base,
        },
        {
            "id": "m-late2",
            "type": "Milestone",
            "title": "m-late2",
            "test_of_done": "x",
            "target_date": "2026-12-02",
            **base,
        },
        {
            "id": "s-research",
            "type": "Step",
            "title": "s-research",
            "due_date": "2026-12-03",
            "decision": "Do I take the course?",
            **base,
        },
    ]
    data["links"] += [sup("m-late", 3), sup("m-late2", 4), sup("s-research", 5)]
    return data


def open_shown(path):
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, shown_grid(), now=LOADED_AT)
    return s


def note(c, what, targets=None, key=None, origin=ORIGIN):
    body = {"what": what, "idempotency_key": key or new_key()}
    if targets is not None:
        body["targets"] = targets
    return post(c, "note_shown", body, origin)


def settings(store):
    return store.query("MATCH (s:Settings {key:'settings'}) RETURN properties(s) AS p")[0]["p"]


def props(store, node_id):
    rows = store.query("MATCH (n:Node {id:$id}) RETURN properties(n) AS p", {"id": node_id})
    assert len(rows) == 1, node_id
    return rows[0]["p"]


def day_text(value):
    """`YYYY-MM-DD` of a stored date or of its ISO text, or None."""
    return None if value is None else str(value)[:10]


def stored_event(store, event_id):
    rows = store.query(
        "MATCH (e:Event {id:$id}) RETURN e.kind AS kind, e.op AS op, e.actor AS actor, e.via AS via, e.day AS day, "
        "e.before_json AS before_json, e.after_json AS after_json",
        {"id": event_id},
    )
    assert len(rows) == 1, event_id
    return rows[0]


def refused_somehow(response, statuses=(409, 422)):
    """A refusal whose exact rule id is the tester's invention: the one error shape, nothing written. Returns the error."""
    body = response.json()
    assert response.status_code in statuses, (response.status_code, response.text)
    assert body["ok"] is False and "patch" not in body, body
    err = body["error"]
    assert err["nothing_written"] is True and err["rule"] and err["message"], err
    assert err["rule"] != "no_such_operation", "the operation does not exist yet"
    return err
