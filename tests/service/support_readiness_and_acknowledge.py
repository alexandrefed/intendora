"""Slice 2h: the grid and helpers shared by test_readiness.py and test_acknowledge.py. Written by the tester; the builder never edits tests/.

Names the tests expect (the plan's "Names every slice shares", the brief of slice 2h, architecture 7.6, 8.2, 8.4, 9.1, AD-7):
    POST /api/ops/acknowledge          {event_id, outcome: "accept" | "reopen", note?, idempotency_key}   the person, through the app only
    POST /api/ops/mark_ai_list_seen    {through_seq, idempotency_key}
    A write result is the one of slice 2d (`good` / `bad` of support_record_and_patch). `acknowledge` writes exactly one event, kind
    `acknowledged`, ON the Step, with `outcome` `accepted` or `reopened` and an ACKNOWLEDGES link to the agent's done.
    `mark_ai_list_seen` writes one `changed` event ON the Settings record (op `mark_ai_list_seen`) when the mark moves,
    none when it would not move.
    Rule ids (HTTP 409 unless said): only_an_agents_work_is_acknowledged, this_is_already_acknowledged,
    acknowledging_happens_in_the_app, no_such_event (404), the_seen_mark_never_goes_past_the_last_event (422),
    this_step_already_has_work_waiting_for_acknowledgement, a_reason_cannot_be_empty (the invariant check after a write).

Choices of the tester (the brief left them open), each also said in the tester's report:
  * An agent is recorded over HTTP with the header `Intendora-Agent: helper` (no Origin), which gives `agent:helper` via `cli`.
  * A person's Done "through an AI" is recorded by calling `intendora.ops.record.record_event` directly with `via="ai:c-test"`,
    because the door gives that value only to the connector, which does not exist yet.
  * `Settings.ai_seen_through_seq` is absent on a fresh store and means 0.
  * The invariant hook is the one the plan names: after a write, the touched nodes' links are checked, and an empty-text reason
    is refused as `a_reason_cannot_be_empty`, naming the link's id in `message` or `field`. A bad link elsewhere does not block.

The grid is `ready_grid()`: `day_grid()` with its ring Goals g-c to g-g replaced (invented data). Settings are those of
`day_grid()` (Europe/Paris, day start 04:00); 2026-12-07 is a Monday, 2026-12-08 the Tuesday.
    ring m-two     Milestone, ring position 3: s-a (position 1) and s-b (never placed: no position, not waiting)
    ring m-agent   Milestone, position 4: s-ag (position 1)
    ring m-ai      Milestone, position 5: s-ai (position 1)
    ring m-skip    Milestone, position 6: s-done (position 1) and s-skipped (position 2)
    ring g-hold    Goal, position 7, holding at its positions 1 to 8:
        m-habits (a Goal, GR24: a Habit hangs under a Goal; holds the Habit h-only)   m-empty (nothing)   m-skiponly (s-only-skipped)
        m-quest-open (Quest q-open, Steps qo-1 qo-2)   m-quest-all (Quest q-all, Steps qa-1 qa-2)
        m-p1 and m-p2 (both supported by the one Step s-shared)   g-ongoing (a pillar, with the Step s-og)
    g-a also holds g-plain at position 8 (a Goal with a test of done, supported by the Step s-gp)
    g-park (parked) also holds m-pk at position 3 (supported by the Step s-pk)
A node's children are grandchildren of the centre when they sit under a child of a ring Goal: they have no square, but they
are live and take events.
"""

import copy
import itertools

from support_record_and_patch import LOADED_AT, ORIGIN, new_key

from conftest import day_grid, mod

AGENT = {"Intendora-Agent": "helper"}
OTHER_AGENT = {"Intendora-Agent": "scribe"}
CLI = {"Intendora-Client": "cli"}


# ---------------------------------------------------------------- the grid
def ready_grid():
    data = copy.deepcopy(day_grid())
    gone = {"g-c", "g-d", "g-e", "g-f", "g-g"}
    data["nodes"] = [n for n in data["nodes"] if n["id"] not in gone]
    data["links"] = [x for x in data["links"] if x.get("from") not in gone]
    base = {"important": False, "urgent": False, "owner": "person"}

    def ms(node_id):
        return {"id": node_id, "type": "Milestone", "title": node_id, "test_of_done": "All of it is done.",
                "target_date": "2027-03-31", **base}  # fmt: skip

    def step(node_id):
        return {"id": node_id, "type": "Step", "title": node_id, **base}

    def sup(frm, to, position, rank=1):
        return {"type": "SUPPORTS", "from": frm, "to": to, "reason": f"{frm} helps {to}", "position": position,
                "rank": rank}  # fmt: skip

    steps = ("s-a", "s-b", "s-ag", "s-ai", "s-done", "s-skipped", "s-only-skipped", "qo-1", "qo-2", "qa-1", "qa-2",
             "s-shared", "s-og", "s-gp", "s-pk")  # fmt: skip
    data["nodes"] += [
        ms("m-two"), ms("m-agent"), ms("m-ai"), ms("m-skip"),
        {"id": "g-hold", "type": "Goal", "title": "g-hold", "role": "later", "test_of_done": "Held things are done.", "live": True, **base},
        {"id": "m-habits", "type": "Goal", "title": "m-habits", "role": "later", "test_of_done": "The habit is kept.", **base},  # GR24: a Habit hangs under a Goal, never a Milestone
        ms("m-empty"), ms("m-skiponly"), ms("m-quest-open"), ms("m-quest-all"), ms("m-p1"), ms("m-p2"),
        {"id": "g-ongoing", "type": "Goal", "title": "g-ongoing", "role": "pillar", **base},
        {"id": "g-plain", "type": "Goal", "title": "g-plain", "role": "later", "test_of_done": "The plain thing is done.", **base},
        ms("m-pk"),
        {"id": "h-only", "type": "Habit", "title": "h-only", "minimum": "One minute.", "daily_target": 1,
         "mode": "count", "time_slots": [], "schedule": {"kind": "daily"}, **base},
        {"id": "q-open", "type": "Quest", "title": "q-open", "result": "The open thing is delivered.", **base},
        {"id": "q-all", "type": "Quest", "title": "q-all", "result": "The whole thing is delivered.", **base},
        *[step(s) for s in steps],
    ]  # fmt: skip
    data["links"] += [
        sup("m-two", "g-centre", 3, 3), sup("m-agent", "g-centre", 4, 4), sup("m-ai", "g-centre", 5, 5),
        sup("m-skip", "g-centre", 6, 6), sup("g-hold", "g-centre", 7, 7),
        sup("s-a", "m-two", 1), sup("s-b", "m-two", None, 0),
        sup("s-ag", "m-agent", 1), sup("s-ai", "m-ai", 1),
        sup("s-done", "m-skip", 1), sup("s-skipped", "m-skip", 2),
        sup("m-habits", "g-hold", 1), sup("m-empty", "g-hold", 2), sup("m-skiponly", "g-hold", 3),
        sup("m-quest-open", "g-hold", 4), sup("m-quest-all", "g-hold", 5), sup("m-p1", "g-hold", 6),
        sup("m-p2", "g-hold", 7), sup("g-ongoing", "g-hold", 8),
        sup("h-only", "m-habits", 1), sup("s-only-skipped", "m-skiponly", 1),
        sup("q-open", "m-quest-open", 1), sup("q-all", "m-quest-all", 1),
        sup("s-shared", "m-p1", 1), sup("s-shared", "m-p2", 1), sup("s-og", "g-ongoing", 1),
        sup("g-plain", "g-a", 8), sup("s-gp", "g-plain", 1),
        sup("m-pk", "g-park", 3), sup("s-pk", "m-pk", 1),
        {"type": "STEP_OF", "step": "qo-1", "quest": "q-open", "pos": 1},
        {"type": "STEP_OF", "step": "qo-2", "quest": "q-open", "pos": 2},
        {"type": "STEP_OF", "step": "qa-1", "quest": "q-all", "pos": 1},
        {"type": "STEP_OF", "step": "qa-2", "quest": "q-all", "pos": 2},
    ]  # fmt: skip
    # the Steps of a Quest hang on the Quest by STEP_OF only; they carry no SUPPORTS link of their own
    return data


def open_ready(path):
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, ready_grid(), now=LOADED_AT)
    return s


# ---------------------------------------------------------------- reading
def day_json(c):
    r = c.get("/api/day")
    assert r.status_code == 200, r.text
    return r.json()


def node_of(c, node_id):
    """The node's state in GET /api/day; it must be on the grid."""
    body = day_json(c)
    found = [n for n in body["nodes"] if n["node_id"] == node_id]
    assert len(found) == 1, f"{node_id} has no square on the day"
    return found[0]


def ready(c, node_id):
    return node_of(c, node_id)["ready"]


def cell_of(body, node_id):
    return next((x["cell"] for x in body["cells"] if x["node_id"] == node_id), None)


def waiting_header(c):
    return day_json(c)["header"]["agent_work_waiting"]


def seen_mark(store):
    rows = store.query("MATCH (s:Settings {key:'settings'}) RETURN s.ai_seen_through_seq AS v")
    assert len(rows) == 1
    return rows[0]["v"] or 0


def acks(store):
    """Every `acknowledged` event, oldest first: its outcome, who and how, the id of the done it ACKNOWLEDGES and the node it is ON."""
    return store.query(
        "MATCH (a:Event {kind:'acknowledged'}) "
        "OPTIONAL MATCH (a)-[:ACKNOWLEDGES]->(d:Event) OPTIONAL MATCH (a)-[:ON]->(n) "
        "RETURN a.id AS id, a.outcome AS outcome, a.actor AS actor, a.via AS via, a.note AS note, a.op AS op, "
        "d.id AS acknowledged, n.id AS node ORDER BY a.seq"
    )


def events_of_op(store, op):
    return store.query("MATCH (e:Event {op:$op}) RETURN e.id AS id, e.kind AS kind ORDER BY e.seq", {"op": op})


# ---------------------------------------------------------------- writing
_keys = itertools.count(1)


def key():
    return f"h-probe-{next(_keys):05d}"


def person_done(c, node_id, k=None):
    """A Done by the person in the app (an Origin, no header)."""
    return c.post(
        "/api/ops/record_event",
        json={"kind": "done", "node_id": node_id, "idempotency_key": k or new_key()},
        headers={"Origin": ORIGIN},
    )


def agent_done(c, node_id, headers=AGENT, kind="done", k=None):
    """A Done by an agent on the command line: no Origin, `Intendora-Agent: helper`."""
    return c.post(
        "/api/ops/record_event",
        json={"kind": kind, "node_id": node_id, "idempotency_key": k or new_key()},
        headers=headers,
    )


def ai_done(store, node_id, now, via="ai:c-test"):
    """The person's Done, reported through an AI (recorded by the operation itself: the connector is not built yet)."""
    return mod("ops.record").record_event(
        store, {"kind": "done", "node_id": node_id, "idempotency_key": new_key()}, actor="person", via=via, now=now
    )


def acknowledge(c, event_id, outcome="accept", k=None, headers=None, origin=ORIGIN, **more):
    """POST acknowledge. By default as the person in the app; `headers=CLI` or `AGENT` with `origin=None` is another door."""
    sent = {} if origin is None else {"Origin": origin}
    sent.update(headers or {})
    return c.post(
        "/api/ops/acknowledge",
        json={"event_id": event_id, "outcome": outcome, "idempotency_key": k or new_key(), **more},
        headers=sent,
    )


def mark_seen(c, through_seq, k=None):
    return c.post(
        "/api/ops/mark_ai_list_seen",
        json={"through_seq": through_seq, "idempotency_key": k or new_key()},
        headers={"Origin": ORIGIN},
    )


def reverse_by_person(c, event_id):
    return c.post(
        "/api/ops/reverse_event", json={"event_id": event_id, "idempotency_key": new_key()}, headers={"Origin": ORIGIN}
    )


def deliver_q(c, node_id):
    return c.post(
        "/api/ops/mark_delivered", json={"node_id": node_id, "idempotency_key": new_key()}, headers={"Origin": ORIGIN}
    )
