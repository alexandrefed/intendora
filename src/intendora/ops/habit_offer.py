"""The person's answer to the offer of a Habit for a Step that comes back.

The AI saves a Step with `comes_back` when it hears the person say it comes back; the page offers the card until this answer is given.
No: the Step stays and the card never shows again. Yes: a weekly count Habit takes the Step's square and the Step is archived, in one write.
"""

from intendora import queries as q
from intendora.ops import Conflict, Invalid, NotFound, Refused, ids, run
from intendora.ops.events import NothingMatched, append_event
from intendora.ops.links import check_for_door
from intendora.ops.nodes import archive_in_tx, make_node


def habit_home(query, step_id):
    """Where a Habit for this Step goes: `(goal_id, position, link)`, or None when it has no place.

    The Habit takes the Step's own square when the Step sits under a Goal; under a Milestone it goes under the nearest Goal above,
    in that Goal's lowest free place, and None when that Goal's eight places are full. `link` is the Step's own live link (its reason).
    """
    first = query(q.LIVE_PARENT_OF, {"id": step_id})
    if not first:
        return None
    link, up = first[0]["link"], first[0]
    for _ in range(20):  # a chain of Milestones is short; the bound only guards a broken store
        if "Goal" in up["labels"]:
            break
        rows = query(q.LIVE_PARENT_OF, {"id": up["id"]})
        if not rows:
            return None
        up = rows[0]
    if "Goal" not in up["labels"]:
        return None
    if up["id"] == first[0]["id"]:
        return up["id"], link.get("position"), link
    used = {r["position"] for r in query(q.KEEP_USED_POSITIONS, {"parent": up["id"]})}
    free = next((p for p in range(1, 9) if p not in used), None)
    return (up["id"], free, link) if free is not None else None


def answer_habit_offer(store, body, *, actor, via, now=None, connection=None, centre=None):
    from intendora.ops import record

    key = record.check_body(body, ("node_id", "answer", "version"))
    node_id = record._required_text(body, "node_id")
    answer, version = body.get("answer"), body.get("version")
    if answer not in ("yes", "no"):
        raise Invalid("an_answer_is_yes_or_no", "The answer is yes or no.", "answer")
    if isinstance(version, bool) or not isinstance(version, int) or version < 0:
        raise Invalid("a_version_is_needed", "'version' is the node's seq as it was read: a whole number.", "version")
    if actor != "person":
        raise Refused("the_person_answers_the_offer", "The offer of a Habit is answered by the person.", "node_id")
    command = {"node_id": node_id, "answer": answer, "version": version}

    def work(tx, ctx, seen):
        typ, props = record._node(tx, node_id)
        if typ != "Step" or props.get("comes_back") is not True or props.get("archived_at") is not None:
            raise NotFound("no_offer_for_this_node", "This is not a Step that comes back.", "node_id")
        if props.get("habit_offer_answered") is not None:
            raise Refused("the_offer_was_answered", "The offer of a Habit for this Step was answered.", "node_id")
        state = record._state_for(tx, ctx, seen, node_id)
        if (state["seq"] if state else 0) != version:
            raise Conflict(
                "the_node_changed_since_it_was_read",
                "This node changed after you read it. Read it again and answer again.",
                "version",
            )
        if answer == "no":
            if not tx.query(q.UPDATE_NODE, {"id": node_id, "props": {**props, "habit_offer_answered": "no"}}):
                raise NothingMatched(f"node {node_id} was not found")
            event = append_event(
                tx, ctx, "answer_habit_offer", node_id=node_id, idempotency_key=key,
                before={"id": node_id}, after={"id": node_id, "habit_offer_answered": "no"},
            )  # fmt: skip
            return {"replayed": False, "node_id": node_id}, [event]
        home = habit_home(tx.query, node_id)
        if home is None:
            raise Refused(
                "this_step_has_no_free_place_for_a_habit",
                "There is no free place for a Habit above this Step.",
                "node_id",
            )
        parent_id, position, link = home
        _, at, _ = archive_in_tx(tx, ctx, node_id)  # its square is free for the Habit; the Step keeps its answer below
        if not tx.query(
            q.UPDATE_NODE, {"id": node_id, "props": {**props, "archived_at": at, "habit_offer_answered": "yes"}}
        ):
            raise NothingMatched(f"node {node_id} was not found")
        wanted = {"schedule_kind": "weekly", "schedule_per_week": 1, "mode": "count", "daily_target": 1}
        habit_id, habit, _ = make_node(tx, ctx, "Habit", props["title"], wanted, op="answer_habit_offer", record=False)
        desired = {
            "parent_id": parent_id,
            "reason": link.get("reason") or "",
            "reason_source": link.get("reason_source"),
        }
        if position is not None:
            desired["position"] = position
        check_for_door(tx, "SUPPORTS", habit_id, parent_id, desired)
        link_id = ids.link_id()
        made = {**desired, "id": link_id, "waiting": False, "created_at": ctx.clock(), "created_by": ctx.actor}
        if tx.query(q.CREATE_LINK["SUPPORTS"], {"from_id": habit_id, "to_id": parent_id, "props": made})[0]["n"] != 1:
            raise NothingMatched(f"the nodes {habit_id} and {parent_id} were not found")
        event = append_event(
            tx, ctx, "answer_habit_offer", node_id=habit_id, link_id=link_id, idempotency_key=key,
            before={"id": node_id, "type": "Step"},
            after={"command": command, "node": habit, "step_archived": node_id, "type": "SUPPORTS", "from": habit_id,
                   "to": parent_id, "id": link_id, **desired},
        )  # fmt: skip
        return {"replayed": False, "node_id": habit_id, "step_id": node_id, "link_id": link_id}, [event]

    return run.write(
        store, actor=actor, via=via, op="answer_habit_offer", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


OPERATIONS = {"answer_habit_offer": answer_habit_offer}
