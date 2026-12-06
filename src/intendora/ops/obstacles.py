"""Obstacle plans: the centre's "When ___, I will ___" lines as nodes linked to their goal (ADR 0008).

A plan carries the person's words exactly, in the order they were said (`position`, from 1). It is read by the person's page and nobody else:
the privacy filter (`view.ai_filter`) names the keys, and no query of the grid matches an `Obstacle`. `put_plans` is the one writer; the
migration from the old `obstacles_json` text is `migrate_text_to_nodes`.
"""

import json
import logging

from intendora import queries as q

LOG = logging.getLogger("intendora.errors")


def plans_of(query, goal_id):
    """The goal's plans as `[{when, i_will}]`, in the order they were said."""
    return [{"when": r["when"], "i_will": r["i_will"]} for r in query(q.OBSTACLES_OF, {"goal": goal_id})]


def plans_in(spec):
    """The plans a file-shaped node lists, as `[{when, i_will}]`; None when it does not list `obstacles` at all."""
    listed = spec.get("obstacles")
    if listed is None:
        return None
    return [{"when": p["when"], "i_will": p["i_will"]} for p in listed if isinstance(p, dict)]


def put_plans(tx, goal_id, plans):
    """Make the goal's plans exactly `plans`, in order; nothing is touched when they already are. Returns True when it wrote."""
    if plans_of(tx.query, goal_id) == plans:
        return False
    tx.query(q.DELETE_OBSTACLES_OF, {"goal": goal_id})
    for position, plan in enumerate(plans, 1):
        made = tx.query(
            q.CREATE_OBSTACLE,
            {
                "goal": goal_id,
                "id": f"obstacle-{goal_id}-{position}",
                "when": plan["when"],
                "i_will": plan["i_will"],
                "position": position,
            },
        )
        if len(made) != 1:
            raise RuntimeError(f"an obstacle plan was not stored: goal {goal_id}, plan {position}")
    return True


def migrate_text_to_nodes(tx):
    """Schema 3 to 4: each goal's `obstacles_json` becomes Obstacle nodes and the text is cleared.

    A goal that already has Obstacle nodes gets none again (its text, if any, is cleared); a text that does not parse is left in place and logged
    with its goal and the field, and the rest still moves.
    """
    for row in tx.query(q.GOALS_WITH_OBSTACLE_TEXT):
        goal = row["id"]
        try:
            listed = json.loads(row["text"])
            plans = [{"when": p["when"], "i_will": p["i_will"]} for p in listed]
        except (ValueError, TypeError, KeyError):
            LOG.error(
                "damaged saved JSON left in place, not moved to obstacle nodes: node %s, field obstacles_json", goal
            )
            continue
        if not tx.query(q.COUNT_OBSTACLES_OF, {"goal": goal})[0]["n"]:
            put_plans(tx, goal, plans)
        tx.query(q.CLEAR_OBSTACLE_TEXT, {"goal": goal})
