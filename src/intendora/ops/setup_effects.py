"""What a later answer does beyond filling a field: the three cases where a field is not enough.

`setup_save.save` calls `after_save` once, inside its transaction, after the node is written. `node` is the node as stored (its properties), plus
`type` and `obstacles` when this save gave the plans; `before` is the node as it was, or None for a new one.

A successor needs no case here: `predecessor_id` and the placement reason are fields, and the day roll's `place_successor` gives the freed square
to the node that waits, when its predecessor is reached.
"""

import json

from intendora import content
from intendora import queries as q
from intendora.ops import ids, obstacles
from intendora.ops.events import append_event
from intendora.ops.settings import move_weekly_review

ASKING = "MATCH (g:Goal {habits_choice: 'start_with_fewer'}) WHERE g.habits_asked_on IS NULL RETURN g.id AS id"
SET_ASKED = "MATCH (g:Goal {id: $id}) SET g.habits_asked_on = $day RETURN g.id AS id"
CENTRE = "MATCH (g:Node:Goal {role: 'centre'}) RETURN g.id AS id"
CREATE_HABIT = "CREATE (n:Habit:Node) SET n = $props RETURN n.id AS id"
CREATE_LINK = "MATCH (a:Habit {id: $from_id}), (b:Goal {id: $to_id}) CREATE (a)-[r:SUPPORTS]->(b) SET r = $props RETURN count(r) AS n"


def after_save(tx, ctx, node, before):
    """Write the obstacle plans a Goal's save gave; make or move the two review Habits when the settings door gets the review day; and mark the
    Habits re-asked when a Habit is saved after the person chose `start_with_fewer`."""
    if node.get("type") == "Goal" and node.get("obstacles") is not None:
        obstacles.put_plans(tx, node["id"], node["obstacles"])  # the plans are nodes, not a property
    if node.get("type") == "Settings" and node.get(
        "review_weekday"
    ):  # the settings door pops this input; the day is kept only on the weekly review Habit
        for centre in tx.query(CENTRE):
            _reviews(tx, ctx, centre, node["review_weekday"])
    if node.get("type") == "Habit" and before is not None:  # going over a Habit answers the choice to start with fewer
        for goal in tx.query(ASKING):
            tx.query(SET_ASKED, {"id": goal["id"], "day": ctx.today().isoformat()})


def _reviews(tx, ctx, centre, weekday):
    """The weekly review and monthly revision Habits, from the guide's template, under the centre: made once, and a new day moves the weekly one."""
    have = {row["props"].get("role") for row in tx.query(q.ROLE_HABITS)}
    for template in next(p for p in content.load_script()["sessions"] if p["id"] == "routine")["creates"]:
        role = template["role"]
        if role in have:
            continue
        schedule = {"schedule_kind": "weekdays", "schedule_weekdays": [weekday]} if "from_question" in template["schedule"] else {
            "schedule_kind": template["schedule"]["kind"], "schedule_nth": template["schedule"]["nth"], "schedule_weekday": template["schedule"]["weekday"],
        }  # fmt: skip
        node_id = _free_id(tx, role)
        props = {
            "id": node_id, "title": template["title"], "minimum": template["minimum"], "role": role, "daily_target": template["daily_target"],
            "mode": template["mode"], "time_slots": [], **schedule, "important": False, "urgent": False, "owner": "person",
            "said": template["title"], "rev": 1, "created_at": ctx.clock(), "created_by": ctx.actor,
        }  # fmt: skip
        tx.query(CREATE_HABIT, {"props": props})
        link = {
            "id": ids.link_id(), "reason": template["proposed_reason"], "reason_source": "suggested:system", "rank": 1, "waiting": False,
            "created_at": ctx.clock(), "created_by": ctx.actor,
        }  # fmt: skip
        tx.query(CREATE_LINK, {"from_id": node_id, "to_id": centre["id"], "props": link})
        append_event(
            tx, ctx, "apply_with_yes", node_id=node_id, link_id=link["id"], idempotency_key=ids.idempotency_key("review"),
            after={"command": {"id": node_id}, "node": json.loads(json.dumps(props, default=str))},
        )  # fmt: skip
    if "weekly_review" in have:
        move_weekly_review(tx, ctx, weekday, "save")


def _free_id(tx, role):
    taken = {row["id"] for row in tx.query(q.ALL_NODES)}
    return next(
        c for c in (role.replace("_", "-"), *(f"{role.replace('_', '-')}-{n}" for n in range(2, 99))) if c not in taken
    )
