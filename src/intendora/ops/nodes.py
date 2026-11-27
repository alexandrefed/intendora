"""Create or change a grid node, and record it (architecture 7.2, 7.3 and 21).

`node_properties` turns a node of the grid file into the properties that are stored: nested objects are flattened
(`schedule_*`, `purpose_*`) or kept as JSON text (`look_back_json`, `obstacles_json`), null means not stored.
"""

import json
from datetime import date

from intendora import model as m
from intendora import queries as q
from intendora.ops import Refused
from intendora.ops.events import NothingMatched, append_event
from intendora.ops.links import source_for

_NESTED = ("purposes", "look_back", "obstacles", "schedule")


def node_properties(n):
    """The stored properties of a file node (a dict as `validate` accepted it)."""
    typ = n["type"]
    props = {"id": n["id"]}
    for key in m.COMMON_KEYS:
        if key not in ("id", "type") and n.get(key) is not None:
            props[key] = n[key]
    props.setdefault("important", False)
    props.setdefault("urgent", False)
    props.setdefault("owner", "person")
    for key in m.TYPE_KEYS[typ]:
        v = n.get(key)
        if key in _NESTED or v is None or (key == "live" and n.get("centre") is True):
            continue  # `live` means nothing on the centre: accepted in the file, never stored there
        props[key] = date.fromisoformat(v) if key in m.DATE_KEYS else v
    if typ == "Goal":
        _flatten_goal(n, props)
    if typ == "Habit":
        _flatten_habit(n, props)
    return props


def _flatten_goal(n, props):
    for key, value in (n.get("purposes") or {}).items():
        if value is not None:
            props[m.purpose_property(key)] = value
    for key in ("look_back", "obstacles"):
        if n.get(key) is not None:
            props[f"{key}_json"] = json.dumps(n[key], sort_keys=True, ensure_ascii=False)


def _flatten_habit(n, props):
    props["mode"] = "time_slots" if n.get("mode") in ("slot", "time_slots") else "count"
    props.setdefault("time_slots", [])
    sch = n.get("schedule") or {"kind": "daily"}
    props["schedule_kind"] = sch["kind"]
    if sch["kind"] == "weekdays":
        props["schedule_weekdays"] = list(sch["weekdays"])
    if sch["kind"] == "monthly":  # one weekday of the month; the first Monday unless the file says otherwise (A-5)
        props["schedule_nth"] = sch.get("nth") if sch.get("nth") is not None else 1
        props["schedule_weekday"] = sch.get("weekday") or "monday"


def _check_successor_chain(tx, desired):
    """A node cannot wait behind itself, nor behind something that (however far back) waits behind it."""
    pred = desired.get("predecessor_id")
    seen = set()
    while pred is not None:
        if pred == desired["id"]:
            raise Refused(
                "a_successor_chain_cannot_loop",
                "This node is its own ancestor in the chain.",
                f"nodes[{desired['id']}]",
            )
        if pred in seen:
            return
        seen.add(pred)
        rows = tx.query(q.PREDECESSOR_OF, {"id": pred})
        pred = rows[0]["predecessor_id"] if rows else None


def placement_source(desired, existing, actor, path=""):
    """`desired` with its `placement_reason_source` settled: the file's, checked, or derived from who writes (AD-20)."""
    reason = desired.get("placement_reason")
    if reason is None:
        return {k: v for k, v in desired.items() if k != "placement_reason_source"}
    stored = existing or {}
    source = source_for(
        actor, reason, desired.get("placement_reason_source"), stored.get("placement_reason"),
        stored.get("placement_reason_source"), path,
    )  # fmt: skip
    return {**desired, "placement_reason_source": source}


def check_live_goals(tx):
    """`live` means something only on the centre's direct children (AD-18): refuse it anywhere else."""
    rows = tx.query(q.GOALS_WITH_LIVE_OUTSIDE_THE_CENTRE)
    if rows:
        raise Refused(
            "live_is_only_for_a_related_goal",
            f"'live' belongs to the goals that support the centre; '{rows[0]['id']}' is not one of them.",
            f"nodes[{rows[0]['id']}]",
        )


def put_node(tx, ctx, desired, typ, existing, step_before=None, step_after=None, op="load_node"):
    """Write the node when it is new or differs; one `changed` event (named `op`) in either case. Returns True when it wrote."""
    if desired.get("placement_reason") is not None and desired.get("placement_reason_source") is None:
        raise Refused(
            "a_placement_reason_needs_its_source",
            "A placement reason records whose words it is.",
            f"nodes[{desired['id']}]",
        )
    _check_successor_chain(tx, desired)
    after = dict(desired)
    if step_after is not None:
        after["step_of"] = step_after
    if existing is None:
        stamped = {**desired, "created_at": ctx.clock(), "created_by": ctx.actor}
        if not tx.query(q.CREATE_NODE[typ], {"props": stamped}):
            raise NothingMatched(f"node {desired['id']} was not created")
        append_event(tx, ctx, op, node_id=desired["id"], after=after)
        return True
    managed = {k: v for k, v in existing.items() if k in m.NODE_FILE_KEYS}
    revived = existing.get("archived_at")  # a file that lists an archived node brings it back
    if managed == desired and step_before == step_after and revived is None:
        return False
    if managed != desired or revived is not None:
        kept = {k: v for k, v in existing.items() if k not in m.NODE_FILE_KEYS and k != "archived_at"}
        if not tx.query(q.UPDATE_NODE, {"id": desired["id"], "props": {**kept, **desired}}):
            raise NothingMatched(f"node {desired['id']} was not found")
    before = dict(managed)
    if revived is not None:
        before["archived_at"] = revived
    if step_before is not None:
        before["step_of"] = step_before
    append_event(tx, ctx, op, node_id=desired["id"], before=before, after=after)
    return True


def step_of_properties(quest_id, pos):
    return {"quest_id": quest_id, "pos": pos}


def drop_step_of(tx, step_id, quest_id):
    """End a Step's place in a Quest, so another Step may take that place or the Step may join another Quest."""
    if tx.query(q.DELETE_STEP_OF, {"from_id": step_id, "to_id": quest_id})[0]["n"] != 1:
        raise NothingMatched(f"the Step {step_id} has no place in the Quest {quest_id}")


def put_step_of(tx, step_id, quest_id, pos, retired=False):
    """Give the Step its place in its Quest. It has no id and no event of its own: the Step's event records it.

    `retired` brings back the Step's ended place in this same Quest, as the same link, instead of making a second one.
    """
    statement = q.UPDATE_LINK["STEP_OF"] if retired else q.CREATE_LINK["STEP_OF"]
    if (
        tx.query(statement, {"from_id": step_id, "to_id": quest_id, "props": step_of_properties(quest_id, pos)})[0]["n"]
        != 1
    ):
        raise NothingMatched(f"the Step {step_id} or its Quest was not found")


def retire_node(tx, ctx, node_id, existing, at):
    """Archive a node the file no longer lists: `archived_at`, one `changed` event. Never deletes."""
    managed = {k: v for k, v in existing.items() if k in m.NODE_FILE_KEYS}
    if not tx.query(q.UPDATE_NODE, {"id": node_id, "props": {**existing, "archived_at": at}}):
        raise NothingMatched(f"node {node_id} was not found")
    append_event(tx, ctx, "retire_node", node_id=node_id, before=managed, after={**managed, "archived_at": at}, at=at)
