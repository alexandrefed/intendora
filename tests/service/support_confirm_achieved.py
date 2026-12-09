"""Step 9c: the grid and the helpers shared by test_confirm_achieved.py. Written by the tester; the builder never edits tests/.

The door (not in doubt, it exists): `POST /api/ops/confirm_achieved` on `create_app(store, allowed_origins=[ORIGIN], clock=)`, a JSON body,
the page's Origin header (the person, via web). A success is the write result of architecture 8.1 (support_record_and_patch.good); a refusal is the one
error shape (support_record_and_patch.bad).

Names the tests expect the builder to implement (derived from architecture 8.2, row `confirm_achieved`, and Story 8.3; the brief names the
operation and its inputs in words, not in field names):
    confirm_achieved   {node_id, outcome: "yes" | "not_yet" | "another_way", note?, open_children?: "archive" | "keep", reason?, idempotency_key}
        node_id        the Goal or Milestone confirmed
        open_children  only for `another_way`: what happens to the node's open children (the SUPPORTS children that are not done or archived)
        reason         the optional new reason for the successor's link (it replaces the successor's placement_reason as the link's reason)
        a Step child is "open" until it has a done; the tests use Milestone children and Steps with no done, so both readings agree
    Rules (refusal rule ids are the tester's reading of "names the rule": the id of the rule check_rules already raises is reused,
    the new ones are in this list):
        a_pillar_is_never_confirmed               a Goal whose role is pillar
        a_node_is_confirmed_once                   a node already `achieved`
        an_outcome_is_yes_not_yet_or_another_way   any other outcome (HTTP 422, invalid)
        only_a_goal_or_milestone_is_confirmed      any other type
    Stored on success (`yes`): node.status == "achieved", node.achieved_at set; one event kind `achieved` ON the node (actor person, via web,
    `before_json` and `after_json` set); one event kind `replaced` ON the successor with `before_json` and `after_json` naming both values.
"""

import copy
import json

from support_record_and_patch import LOADED_AT, ORIGIN, new_key, post

from conftest import mini_grid

NEXT_REASON = "Starts the day the first one is confirmed."
SHARED_REASON = "It also helps the sand goal."


def confirm_grid():
    """`mini_grid()` plus the nodes the arms of 9c need. Every id below is invented data.

    Kept from mini_grid: g-centre (positions 1 to 4 used: g-a, g-b, m-a, q-a), g-a (h-a, h-b, g-lone at 1 to 3), g-b (g-x1..g-x5 at 1 to 5),
    m-a (centre position 3, child m-spare at 1), REQUIRES m-a->g-a (blocker g-a), BLOCKS m-spare->q-a (blocker m-spare).
    Changed: m-next (predecessor m-a) gets placement_reason NEXT_REASON, source `person`.
    Added:
        m-b        Milestone, g-b position 6, reason "m-b helps g-b"; successor m-b-next (predecessor m-b) with NO placement_reason
        m-c        Milestone, g-b position 7; successor m-c-next (predecessor m-c, placement_reason SHARED_REASON, person); the tests also make it
                   support g-a at 4 with raw Cypher (`add_shared_link`): the file does not allow a placement reason on a node that supports something
        m-d        Milestone, g-b position 8, no successor, no children
        m-e, m-f   Milestones, g-a positions 5 and 6; m-e has the open children m-e1, m-e2 (Steps, positions 1 and 2), m-f has m-f1 (position 1)
        g-ongoing  a pillar (no test of done), g-centre position 5
        g-next     Goal, the centre's successor (predecessor g-centre); h-week and h-month, the two review Habits (`role` weekly_review and
                   monthly_revision) at g-centre positions 6 and 7
        g-heir     is NOT in the file: the tests add it with raw Cypher (a Goal cannot support a Milestone), see `add_goal_heir`
    """
    data = copy.deepcopy(mini_grid())
    base = {"important": False, "urgent": False, "owner": "person"}
    for n in data["nodes"]:
        if n["id"] == "m-next":
            n["placement_reason"], n["placement_reason_source"] = NEXT_REASON, "person"

    def milestone(node_id, **kw):
        return {
            "id": node_id,
            "type": "Milestone",
            "title": node_id,
            "test_of_done": "x",
            "target_date": "2027-03-01",
            **base,
            **kw,
        }

    def step(node_id):
        return {"id": node_id, "type": "Step", "title": node_id, **base}

    def sup(frm, to, pos, reason=None, rank=1):
        return {
            "type": "SUPPORTS",
            "from": frm,
            "to": to,
            "reason": reason or f"{frm} helps {to}",
            "position": pos,
            "rank": rank,
        }

    data["nodes"] += [
        milestone("m-b"),
        milestone("m-b-next", predecessor_id="m-b"),
        milestone("m-c"),
        milestone("m-c-next", predecessor_id="m-c", placement_reason=SHARED_REASON, placement_reason_source="person"),
        milestone("m-d"),
        milestone("m-e"),
        milestone("m-f"),
        step("m-e1"),
        step("m-e2"),
        step("m-f1"),
        {"id": "g-ongoing", "type": "Goal", "title": "g-ongoing", "role": "pillar", "live": True, **base},
        {
            "id": "g-next",
            "type": "Goal",
            "title": "g-next",
            "test_of_done": "The next chapter holds.",
            "predecessor_id": "g-centre",
            **base,
        },
        *[
            {
                "id": h,
                "type": "Habit",
                "title": h,
                "minimum": "One minute.",
                "daily_target": 1,
                "mode": "count",
                "time_slots": [],
                "schedule": {"kind": "weekdays", "weekdays": ["sunday"]}
                if role == "weekly_review"
                else {"kind": "monthly", "nth": 1, "weekday": "monday"},
                "role": role,
                **base,
            }
            for h, role in (("h-week", "weekly_review"), ("h-month", "monthly_revision"))
        ],
    ]
    data["links"] += [
        sup("m-b", "g-b", 6),
        sup("m-c", "g-b", 7),
        sup("m-d", "g-b", 8),
        sup("m-e", "g-a", 5),
        sup("m-f", "g-a", 6),
        sup("m-e1", "m-e", 1),
        sup("m-e2", "m-e", 2),
        sup("m-f1", "m-f", 1),
        sup("g-ongoing", "g-centre", 5),
        sup("h-week", "g-centre", 6),
        sup("h-month", "g-centre", 7),
    ]
    return data


def open_confirm(path):
    from conftest import mod

    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, confirm_grid(), now=LOADED_AT)
    return s


def confirm(c, node_id, outcome="yes", key=None, origin=ORIGIN, **more):
    return post(
        c,
        "confirm_achieved",
        {"node_id": node_id, "outcome": outcome, "idempotency_key": key or new_key(), **more},
        origin,
    )


# ---------------------------------------------------------------- reading the store
def node_props(store, node_id):
    rows = store.query("MATCH (n:Node {id:$id}) RETURN properties(n) AS p", {"id": node_id})
    assert len(rows) == 1, node_id
    return rows[0]["p"]


def live_supports(store, child, parent):
    """The live (not ended) SUPPORTS links of `child` under `parent`, each as its properties."""
    return [
        r["p"]
        for r in store.query(
            "MATCH (:Node {id:$c})-[r:SUPPORTS]->(:Node {id:$p}) WHERE r.ended_at IS NULL RETURN properties(r) AS p ORDER BY r.id",
            {"c": child, "p": parent},
        )
    ]


def all_supports(store, child, parent):
    return [
        r["p"]
        for r in store.query(
            "MATCH (:Node {id:$c})-[r:SUPPORTS]->(:Node {id:$p}) RETURN properties(r) AS p ORDER BY r.id",
            {"c": child, "p": parent},
        )
    ]


def holder_of(store, parent, position):
    """The ids of the nodes whose LIVE link under `parent` holds `position`."""
    rows = store.query(
        "MATCH (c:Node)-[r:SUPPORTS]->(:Node {id:$p}) WHERE r.ended_at IS NULL AND r.position = $pos RETURN c.id AS id ORDER BY c.id",
        {"p": parent, "pos": position},
    )
    return [r["id"] for r in rows]


def events_on(store, node_id, kind=None):
    rows = store.query(
        "MATCH (e:Event)-[:ON]->(:Node {id:$id}) RETURN e.kind AS kind, e.op AS op, e.actor AS actor, e.via AS via, e.seq AS seq, "
        "e.before_json AS before_json, e.after_json AS after_json, e.evidence AS evidence, e.note AS note, e.link_id AS link_id ORDER BY e.seq",
        {"id": node_id},
    )
    return [r for r in rows if kind is None or r["kind"] == kind]


def js(text):
    return json.loads(text) if text else None


def link_of(store, child, parent, kind):
    """The live `kind` link (REQUIRES or BLOCKS) between two nodes, either direction, or None."""
    rows = store.query(
        f"MATCH (a:Node)-[r:{kind}]->(b:Node) WHERE (a.id = $x AND b.id = $y) OR (a.id = $y AND b.id = $x) RETURN properties(r) AS p",
        {"x": child, "y": parent},
    )
    return rows[0]["p"] if rows else None


def add_goal_heir(store):
    """A Goal named as the successor of the Milestone m-spare: a Goal can never support a Milestone, so it cannot take its place."""
    store.query(
        "CREATE (n:Node:Goal {id:'g-heir', title:'g-heir', important:false, urgent:false, owner:'person', role:'pillar', test_of_done:'x', "
        "placement_reason:'It follows.', placement_reason_source:'person'}) RETURN n.id AS id"
    )
    store.query(
        "MATCH (a:Node {id:'g-heir'}), (b:Node {id:'m-spare'}) CREATE (a)-[:FOLLOWS {id:'l-follow-heir', after_id:'m-spare', "
        "follower_id:'g-heir', reason:'It follows.', reason_source:'person'}]->(b)"
    )


def add_shared_link(store):
    """m-c-next, which waits behind m-c, already supports g-a at position 4 (a node that supports another live parent)."""
    store.query(
        "MATCH (a:Node {id:'m-c-next'}), (b:Node {id:'g-a'}) CREATE (a)-[r:SUPPORTS {id:'l-shared-a', parent_id:'g-a', position:4, "
        "waiting:false, rank:1, reason:'m-c-next helps g-a', reason_source:'person', created_at:datetime('2026-11-30T09:00:00+01:00'), "
        "created_by:'person'}]->(b) RETURN count(r) AS n"
    )
