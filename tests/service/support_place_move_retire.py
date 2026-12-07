"""Step 10b1: the grid and the helpers shared by test_place_move_retire.py. Written by the tester; the builder never edits tests/.

The door: `POST /api/ops/<name>` on `create_app(store, allowed_origins=[ORIGIN], clock=)`, the page's Origin header (the person, via web), a JSON
body, the write result of architecture 8.1 (support_record_and_patch.good) or the one error shape (support_record_and_patch.bad).

Names the tests expect the builder to implement (architecture 8.2 rows `create_node, edit_node, archive_node` and `link, edit_link, retire_link,
move_position, swap_positions, place_waiting`; Story 9.2; the brief says them in words, the field names are the tester's, "derived"):
    create_node    {type, title, fields?, parent_id, position?, waiting?, reason, idempotency_key}   "Add here": the node and its SUPPORTS link in ONE transaction
                   result {node_id, link_id}; the service makes the node id; `fields` are the type's own properties (a Goal's test_of_done, a Habit's
                   minimum and daily_target...). Without `position`, `waiting: true` is needed or the node sits unplaced; with `waiting: true` the link
                   has `waiting: true`, no position, and never counts toward the eight.
    link           {type: SUPPORTS|REQUIRES|BLOCKS, from_id, to_id, reason, position?, waiting?, idempotency_key}  an existing node gets a link
    move_position  {node_id, parent_id, position, idempotency_key}              the live link of node_id under parent_id takes `position`
    swap_positions {node_id, other_id, parent_id, idempotency_key}              the two live links under parent_id trade positions, in one transaction
    place_waiting  {node_id, parent_id, position, idempotency_key}              the waiting link takes `position` and loses `waiting`
    retire_link    {link_id, idempotency_key}                                  `ended_at` and `position_was` set, `position` removed, the link kept
    archive_node   {node_id, idempotency_key}                                  `archived_at` set on the node, its links ended; nothing is deleted
    set_live       {node_id, live: true|false, idempotency_key}                a related Goal (a direct child of the centre) is made live or parked;
                   result {message?}: when the live related Goals would be more than Settings.live_limit (default 3) the write still goes through and
                   `result.message` is the one sentence `That makes <n> live goals. Keep it, or park one?`; otherwise there is no message.
    Pinned words: `Some of these belong under a new middle Goal.` (rule a_parent_has_at_most_eight_positioned_children, 409) and
                  `This position is already used under this Goal. Choose another position.` (rule one_node_per_position_under_a_parent, 409, field `position`),
                  both exactly as architecture 8.2 and Story 9.2 write them. Other rule ids from the existing code are pinned exactly
                  (a_habit_cannot_be_a_blocker, a_reason_cannot_be_empty, a_goal_needs_a_test_of_done_or_ongoing); an id that is the tester's own
                  invention is not pinned: the test checks the code (invalid or refused), `nothing_written` and that nothing changed.
"""

import copy

from support_record_and_patch import LOADED_AT, ORIGIN, new_key, post

from conftest import mini_grid, mod

LIVE_SENTENCE = "That makes {n} live goals. Keep it, or park one?"
NINTH = "Some of these belong under a new middle Goal."
USED = "This position is already used under this Goal."


def placing_grid():
    """`mini_grid()` plus what the arms of 10b1 need (invented data).

    Kept from mini_grid: g-centre (g-a 1, g-b 2, m-a 3, q-a 4), g-a (h-a 1, h-b 2, g-lone 3), g-b (g-x1..g-x5 at 1 to 5), m-a (m-spare 1), m-next waiting.
    Added: m-full, a Milestone at g-b position 6 with eight Steps f1..f8 at positions 1 to 8 (a parent with eight positioned children);
           g-c3, a live Goal at g-centre position 5 and g-c4, a parked Goal (`live: false`) at position 6: three live related Goals
           (g-a, g-b, g-c3) and one parked, so making g-c4 live is the fourth. g-b has free positions 7 and 8.
    """
    data = copy.deepcopy(mini_grid())
    base = {"important": False, "urgent": False, "owner": "person"}

    def goal(node_id, live):
        return {
            "role": "later",
            "id": node_id,
            "type": "Goal",
            "title": node_id,
            "test_of_done": "x",
            "live": live,
            **base,
        }

    def sup(frm, to, pos):
        return {"type": "SUPPORTS", "from": frm, "to": to, "reason": f"{frm} helps {to}", "position": pos, "rank": pos}

    data["nodes"] += [
        {
            "id": "m-full",
            "type": "Milestone",
            "title": "m-full",
            "test_of_done": "x",
            "target_date": "2027-03-01",
            **base,
        },
        *[{"id": f"f{i}", "type": "Step", "title": f"f{i}", **base} for i in range(1, 9)],
        goal("g-c3", True),
        goal("g-c4", False),
    ]
    data["links"] += [
        sup("m-full", "g-b", 6),
        *[sup(f"f{i}", "m-full", i) for i in range(1, 9)],
        sup("g-c3", "g-centre", 5),
        sup("g-c4", "g-centre", 6),
    ]
    return data


def open_placing(path):
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, placing_grid(), now=LOADED_AT)
    return s


def do(c, name, body, key=None, origin=ORIGIN):
    return post(c, name, {**body, "idempotency_key": key or new_key()}, origin)


# ---------------------------------------------------------------- reading the store
def link_by_id(store, link_id):
    rows = store.query(
        "MATCH (a:Node)-[r {id:$id}]->(b:Node) RETURN properties(r) AS p, a.id AS from_id, b.id AS to_id",
        {"id": link_id},
    )
    assert len(rows) == 1, link_id
    return {**rows[0]["p"], "_from": rows[0]["from_id"], "_to": rows[0]["to_id"]}


def supports(store, child, parent):
    """Every SUPPORTS link of `child` under `parent`, live or ended, as properties."""
    return [
        r["p"]
        for r in store.query(
            "MATCH (:Node {id:$c})-[r:SUPPORTS]->(:Node {id:$p}) RETURN properties(r) AS p ORDER BY r.id",
            {"c": child, "p": parent},
        )
    ]


def live_link(store, child, parent):
    live = [x for x in supports(store, child, parent) if x.get("ended_at") is None]
    assert len(live) == 1, (child, parent, live)
    return live[0]


def positions(store, parent):
    """{child id: position} of the LIVE positioned links under `parent`."""
    rows = store.query(
        "MATCH (c:Node)-[r:SUPPORTS]->(:Node {id:$p}) WHERE r.ended_at IS NULL AND r.position IS NOT NULL RETURN c.id AS id, r.position AS pos",
        {"p": parent},
    )
    return {r["id"]: r["pos"] for r in rows}


def node_count(store):
    return store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]


def link_count(store):
    return store.query("MATCH (:Node)-[r:SUPPORTS|REQUIRES|BLOCKS]->(:Node) RETURN count(r) AS n")[0]["n"]


def node_props(store, node_id):
    rows = store.query("MATCH (n:Node {id:$id}) RETURN properties(n) AS p", {"id": node_id})
    assert len(rows) == 1, node_id
    return rows[0]["p"]


def events_on(store, node_id, op=None):
    rows = store.query(
        "MATCH (e:Event)-[:ON]->(:Node {id:$id}) RETURN e.kind AS kind, e.op AS op, e.actor AS actor, e.via AS via, e.seq AS seq, "
        "e.link_id AS link_id, e.before_json AS before_json, e.after_json AS after_json ORDER BY e.seq",
        {"id": node_id},
    )
    return [r for r in rows if op is None or r["op"] == op]


def set_live_limit(store, n):
    store.query("MATCH (s:Settings {key:'settings'}) SET s.live_limit = $n RETURN count(s) AS c", {"n": n})


def refused_somehow(response, codes=("invalid", "refused")):
    """A refusal whose exact rule id is the tester's invention: the one error shape, a code from `codes`, nothing written. Returns the error."""
    body = response.json()
    assert response.status_code in (409, 422), (response.status_code, response.text)
    assert body["ok"] is False and "patch" not in body, body
    err = body["error"]
    assert err["code"] in codes and err["nothing_written"] is True, err
    assert err["rule"] and err["message"], err
    return err
