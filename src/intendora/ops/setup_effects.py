"""What a later answer does beyond filling a field: the four cases where a field is not enough.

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
MAX_PICKED = "MATCH (s:Step) WHERE s.picked IS NOT NULL RETURN max(s.picked) AS n"
SET_PICKED = "MATCH (s:Step {id: $id}) WHERE s.picked IS NULL SET s.picked = $n RETURN s.id AS id"
CREATE_LINK = "MATCH (a:Habit {id: $from_id}), (b:Goal {id: $to_id}) CREATE (a)-[r:SUPPORTS]->(b) SET r = $props RETURN count(r) AS n"


def after_save(tx, ctx, node, before):
    """Write the obstacle plans a Goal's save gave; make or move the two review Habits when the settings door gets the review day; and mark the
    Habits re-asked when a Habit is saved after the person chose `start_with_fewer`; and number a Step in the order it first gets a real date
    during the setup (`picked`, 1 first)."""
    if node.get("type") == "Goal" and node.get("obstacles") is not None:
        obstacles.put_plans(tx, node["id"], node["obstacles"])  # the plans are nodes, not a property
    if node.get("type") == "Settings" and node.get(
        "review_weekday"
    ):  # the settings door pops this input; the day is kept only on the weekly review Habit
        settings = (tx.query(q.GET_SETTINGS) or [{"props": {}}])[0]["props"]
        for centre in tx.query(CENTRE):
            # the two reviews are never made after a no (`reviews_offered`); the setup asks the day only after a yes; with a review Habit already there, a new day only moves the weekly one
            _reviews(
                tx,
                ctx,
                centre,
                node["review_weekday"],
                node,
                make=(node.get("reviews_offered") or settings.get("reviews_offered")) != "no",
            )
    if node.get("type") == "Habit" and before is not None:  # going over a Habit answers the choice to start with fewer
        for goal in tx.query(ASKING):
            tx.query(SET_ASKED, {"id": goal["id"], "day": ctx.today().isoformat()})

    if (
        node.get("type") == "Step"
        and node.get("due_date")
        and not (before or {}).get("due_date")
        and not (tx.query(q.GET_SETTINGS) or [{"props": {}}])[0]["props"].get("setup_complete_on")
    ):  # during the setup, a Step's first real date takes the next place in the order picked
        highest = tx.query(MAX_PICKED)[0]["n"] or 0
        tx.query(SET_PICKED, {"id": node["id"], "n": highest + 1})


def _reviews(tx, ctx, centre, weekday, given=None, make=True):
    """The weekly review and monthly revision Habits, from the guide's template, under the centre: made once, and a new day moves the weekly one."""
    have = {row["props"].get("role") for row in tx.query(q.ROLE_HABITS)}
    for template in next(p for p in content.load_script()["sessions"] if p["id"] == "routine")["creates"]:
        role = template["role"]
        if role in have or not make:
            continue
        schedule = {"schedule_kind": "weekdays", "schedule_weekdays": [weekday]} if "from_question" in template["schedule"] else {
            "schedule_kind": template["schedule"]["kind"], "schedule_nth": template["schedule"]["nth"], "schedule_weekday": template["schedule"]["weekday"],
        }  # fmt: skip
        node_id = _free_id(tx, role)
        title = str(
            (given or {}).get(f"{role}_title") or template["title"]
        )  # the person's language, when the AI passes it
        props = {
            "id": node_id, "title": title, "minimum": template["minimum"], "role": role, "daily_target": template["daily_target"],
            "mode": template["mode"], "time_slots": [], **schedule, "important": False, "urgent": False, "owner": "person",
            "said": title, "rev": 1, "created_at": ctx.clock(), "created_by": ctx.actor,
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
