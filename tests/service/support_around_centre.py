"""Slice 2l: the helpers shared by the 2l service tests. Written by the tester; the builder never edits tests/.

Names the tests expect (plan 2026-11-25-step2-slice-2l, "Amendments to paste" and the tester brief):
    GET  /api/day?date=&centre=<id>          the 81 cells and the node states of the 9x9 around that Goal or Milestone;
                                              the header is the day's. `centre` absent: the centre Goal's 9x9, as today.
    POST /api/ops/<operation>?centre=<id>    the patch is the exact difference of THAT grid. `centre` is a query parameter only;
                                              a body field `centre` is an unknown field (422 an_unknown_field_is_refused).
    GET  /api/agent_work                     {ok: true, items: [...]}, plus empty_reason "nothing_waiting" when there are none;
                                              item = {event_id, node_id, title, type, agent, day, at, evidence, note}, oldest first.
    Node state gains `ack_event_id` (null by default).
    Rule ids: no_such_node (404, field centre), a_grid_is_centred_on_a_goal_or_milestone (422, field centre).

The grid is `ready_grid()` of support_readiness_and_acknowledge (invented data). The week is the one of support_record_and_patch: 2026-12-07 is a Monday and the
first Monday of its month, 2026-12-08 the Tuesday. `ready_grid()` carries no role Habit, so `reviews_grid()` below builds the
positionless-review case from support_header's grid.
"""

from support_readiness_and_acknowledge import (  # noqa: F401
    AGENT,
    OTHER_AGENT,
    acknowledge,
    agent_done,
    ai_done,
    node_of,
    open_ready,
    person_done,
)
from support_record_and_patch import (  # noqa: F401  (re-exported: the tests import them from here)
    CLOCK_MON,
    CLOCK_TUE,
    MON,
    NOW_MON,
    NOW_TUE,
    ORIGIN,
    TUE,
    bad,
    counts,
    good,
    new_key,
    nodes_of,
)

# the nine nodes of g-hold's own ring and itself: they are on the main read and on the read around g-hold
HOLD_RING = ("m-habits", "m-empty", "m-skiponly", "m-quest-open", "m-quest-all", "m-p1", "m-p2", "g-ongoing")
# one hop deeper than the main read: no square there, a square around g-hold
HOLD_DEEP = ("h-only", "s-only-skipped", "q-open", "q-all", "s-shared", "s-og")
HOLD_NODES = {"g-hold", *HOLD_RING, *HOLD_DEEP}


# ---------------------------------------------------------------- reading
def around(c, centre, date_=None):
    """GET /api/day for the 9x9 around `centre`; returns the JSON body (the status must be 200)."""
    params = {"centre": centre}
    if date_:
        params["date"] = date_
    r = c.get("/api/day", params=params)
    assert r.status_code == 200, (r.status_code, r.text)
    return r.json()


def around_raw(c, centre, date_=None):
    """The same read, the response itself (for the refusals)."""
    params = {"centre": centre}
    if date_:
        params["date"] = date_
    return c.get("/api/day", params=params)


def main_day(c, date_=None):
    r = c.get("/api/day", params={"date": date_} if date_ else None)
    assert r.status_code == 200, (r.status_code, r.text)
    return r.json()


def agent_work(c):
    """GET /api/agent_work: the JSON body (the status must be 200)."""
    r = c.get("/api/agent_work")
    assert r.status_code == 200, (r.status_code, r.text[:300])
    body = r.json()
    assert body["ok"] is True, body
    return body


def by_id(body):
    return {n["node_id"]: n for n in body["nodes"]}


def cell_map(body):
    """{cell: node_id} for the filled cells only."""
    return {c["cell"]: c["node_id"] for c in body["cells"] if c["node_id"] is not None}


def cells_of(body, node_id):
    return sorted(c["cell"] for c in body["cells"] if c["node_id"] == node_id)


def difference(before, after):
    """{id: state} of the node states that differ between two day bodies (a node new in `after` counts)."""
    b, a = by_id(before), by_id(after)
    return {i: s for i, s in a.items() if b.get(i) != s}


def header_difference(before, after):
    return {k: v for k, v in after["header"].items() if before["header"].get(k) != v}


def cell_difference(before, after):
    b = {c["cell"]: c["node_id"] for c in before["cells"]}
    return sorted(c["cell"] for c in after["cells"] if b.get(c["cell"]) != c["node_id"])


# ---------------------------------------------------------------- writing
def post_around(c, operation, body, centre, headers=None):
    """POST one operation with `?centre=`. By default as the person in the app (an Origin)."""
    sent = {"Origin": ORIGIN} if headers is None else headers
    return c.post(f"/api/ops/{operation}", params={"centre": centre}, json=body, headers=sent)


def done_around(c, node_id, centre, k=None):
    return post_around(
        c, "record_event", {"kind": "done", "node_id": node_id, "idempotency_key": k or new_key()}, centre
    )


def wait_on(c, node_id, headers=AGENT):
    """An agent's Done that waits (no Origin, `Intendora-Agent: helper`): returns the event id."""
    body = good(agent_done(c, node_id, headers=headers))
    return body["events"][0]["id"]


def event_count(store):
    return counts(store)[0]


# ---------------------------------------------------------------- the review Habits with no position (finding 6)
def remove_positions_by_cypher(store):
    """Load support_header's grid as it is, then `REMOVE r.position` on the two review links, as the build grid has them."""
    rows = store.query(
        "MATCH (h:Habit)-[r:SUPPORTS]->(:Node) WHERE h.id IN ['h-weekly','h-monthly'] REMOVE r.position "
        "RETURN count(r) AS n"
    )
    assert rows[0]["n"] == 2, rows
