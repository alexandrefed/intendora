"""Create or change a grid node, and record it.

`node_properties` turns a node of the grid file into the properties that are stored: nested objects are flattened
(`schedule_*`, `purpose_*`) or kept as JSON text (`look_back_json`), null means not stored.
"""

import json
from datetime import date

from intendora import model as m
from intendora import queries as q
from intendora.ops import Conflict, Invalid, NotFound, Refused, follows, ids, met, obstacles, run
from intendora.ops.events import NothingMatched, append_event, to_json
from intendora.ops.links import MANAGED, check_for_door, source_for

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
        props.setdefault(
            "role", "centre" if n.get("centre") is True else "pillar"
        )  # the file's `centre` flag is the role here, stored nowhere else
        props.pop("centre", None)
        _flatten_goal(n, props)
    if typ == "Habit":
        _flatten_habit(n, props)
    return props


def _flatten_goal(n, props):
    for key, value in (n.get("purposes") or {}).items():
        if value is not None:
            props[m.purpose_property(key)] = value
    if n.get("look_back") is not None:
        props["look_back_json"] = json.dumps(n["look_back"], sort_keys=True, ensure_ascii=False)


def _flatten_habit(n, props):
    props["mode"] = "time_slots" if n.get("mode") in ("slot", "time_slots") else "count"
    props.setdefault("time_slots", [])
    sch = n.get("schedule") or {"kind": "daily"}
    props["schedule_kind"] = sch["kind"]
    if sch["kind"] == "weekdays":
        props["schedule_weekdays"] = list(sch["weekdays"])
    if sch["kind"] == "weekly":  # a number of times a week on any day, once unless the file says otherwise
        props["schedule_per_week"] = sch.get("per_week") or 1
    if sch["kind"] == "monthly":  # one weekday of the month; the first Monday unless the file says otherwise
        props["schedule_nth"] = sch.get("nth") if sch.get("nth") is not None else 1
        props["schedule_weekday"] = sch.get("weekday") or "monday"


def placement_source(desired, existing, actor, path=""):
    """`desired` with its `placement_reason_source` settled: the file's, checked, or derived from who writes."""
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
    """`live` means something only on the centre's direct children: refuse it anywhere else."""
    rows = tx.query(q.GOALS_WITH_LIVE_OUTSIDE_THE_CENTRE)
    if rows:
        raise Refused(
            "live_is_only_for_a_related_goal",
            "Only a pillar around your centre can be live.",
            f"nodes[{rows[0]['id']}]",
        )


def put_node(tx, ctx, desired, typ, existing, step_before=None, step_after=None, op="load_node", plans=None):
    """Write the node when it is new or differs; one `changed` event (named `op`) in either case. Returns True when it wrote.

    `plans` is the goal's obstacle plans as the file lists them (None when it lists none): they are written as Obstacle nodes, and the event
    carries them as `obstacles` in its before and after, so History still shows what the plans were.
    """
    if desired.get("placement_reason") is not None and desired.get("placement_reason_source") is None:
        raise Refused(
            "a_placement_reason_needs_its_source",
            "A placement reason records whose words it is.",
            f"nodes[{desired['id']}]",
        )
    predecessor = desired.get("predecessor_id")
    stored = {
        k: v for k, v in desired.items() if k != "predecessor_id"
    }  # the chain is a FOLLOWS link, never a property
    after = dict(desired)
    if step_after is not None:
        after["step_of"] = step_after
    plans_before = obstacles.plans_of(tx.query, desired["id"]) if plans is not None and existing is not None else None
    if plans is not None:
        after["obstacles"] = plans
    if existing is None:
        stamped = {**stored, "created_at": ctx.clock(), "created_by": ctx.actor}
        if not tx.query(q.CREATE_NODE[typ], {"props": stamped}):
            raise NothingMatched(f"node {desired['id']} was not created")
        follows.put(
            tx, ctx, desired["id"], predecessor,
            reason=desired.get("placement_reason"), source=desired.get("placement_reason_source"),
        )  # fmt: skip
        if plans is not None:
            obstacles.put_plans(tx, desired["id"], plans)
        append_event(tx, ctx, op, node_id=desired["id"], after=after)
        return True
    current = follows.predecessor_of(tx.query, desired["id"])
    if current is not None:  # for the comparison only: the node reads as the file words it
        existing = {**existing, "predecessor_id": current}
    managed = {k: v for k, v in existing.items() if k in m.NODE_FILE_KEYS and (k in desired or k not in m.SETUP_FIELDS)}
    revived = existing.get("archived_at")  # a file that lists an archived node brings it back
    if managed == desired and step_before == step_after and revived is None and plans_before == plans:
        return False
    if managed != desired or revived is not None:
        kept = {k: v for k, v in existing.items() if k not in managed and k not in ("archived_at", "predecessor_id")}
        if not tx.query(q.UPDATE_NODE, {"id": desired["id"], "props": {**kept, **stored}}):
            raise NothingMatched(f"node {desired['id']} was not found")
        follows.put(
            tx, ctx, desired["id"], predecessor,
            reason=desired.get("placement_reason"), source=desired.get("placement_reason_source"),
        )  # fmt: skip
    before = dict(managed)
    if revived is not None:
        before["archived_at"] = revived
    if step_before is not None:
        before["step_of"] = step_before
    if plans is not None:
        before["obstacles"] = plans_before
        obstacles.put_plans(tx, desired["id"], plans)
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
    follows.end(tx, ctx, node_id)
    append_event(tx, ctx, "retire_node", node_id=node_id, before=managed, after={**managed, "archived_at": at}, at=at)


# ---------------------------------------------------------------- edit_node
_NOT_EDITED = {"id", "type", "centre", "live", "role", "predecessor_id", "placement_reason", "placement_reason_source"}
_SCHEDULE_FIELDS = ("schedule_kind", "schedule_weekdays", "schedule_nth", "schedule_weekday", "schedule_per_week")
_BOOLS = ("important", "urgent", "lasting", "evening")
_WHOLE_NUMBERS = {  # name -> (the words when it is wrong, least, greatest)
    "minutes": ("A step takes 5, 15, 30 or 60 minutes.", None, None),
    "picked": ("The place in the day is a whole number, 1 or more.", 1, None),
    "schedule_per_week": ("Choose how many times a week, 1 to 7.", 1, 7),
}
_TEXTS = (
    "title", "description", "title_original", "test_of_done", "told_as", "floor", "stretch", "colour", "icon", "result",
    "decision", "minimum", "when_where", "month_result",
)  # fmt: skip
_CLEARABLE = ("description", "title_original", "test_of_done", "told_as", "floor", "floor_date", "stretch", "target_date",
              "colour", "icon", "due_date", "decision", "when_where", "month_result")  # fmt: skip


def editable_fields(typ):
    """The properties an edit may change on a node of this type."""
    keys = set(m.COMMON_KEYS) | set(m.TYPE_KEYS[typ])
    if typ == "Habit":
        keys |= set(_SCHEDULE_FIELDS)
    return keys - _NOT_EDITED - set(_NESTED)


def _clean_whole_number(name, value, where):
    """A step's size, its place in the day or a habit's times a week: a whole number as the field takes it; None clears a size or a place."""
    words, least, most = _WHOLE_NUMBERS[name]
    if value is None and name != "schedule_per_week":
        return None
    sizes = m.STEP_MINUTES if name == "minutes" else None
    whole = isinstance(value, int) and not isinstance(value, bool)
    if not whole or (sizes and value not in sizes) or (least and value < least) or (most and value > most):
        raise Invalid("a_value_has_the_wrong_type", words, where)
    return value


def _clean_value(_typ, name, value):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    """The stored form of one edited value, or Invalid/Refused. None means 'no value' (the property is removed)."""
    where = f"fields.{name}"
    if name in _BOOLS:
        if not isinstance(value, bool):
            raise Invalid("a_value_has_the_wrong_type", f"'{name}' is true or false.", where)
        return value
    if name in m.DATE_KEYS:
        if value is None or value == "":
            return None
        try:
            return date.fromisoformat(value) if isinstance(value, str) else (_ for _ in ()).throw(ValueError())
        except ValueError:
            raise Invalid("a_date_is_written_yyyy_mm_dd", f"'{name}' is a day written YYYY-MM-DD.", where) from None
    if name == "owner":
        if not isinstance(value, str) or not m.OWNER_FORM.match(value):
            raise Invalid("an_owner_is_person_or_an_agent", "A square belongs to you or to an agent.", where)
        return value
    if name == "daily_target":
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise Invalid("a_value_has_the_wrong_type", "How many times a day is a whole number, 0 or more.", where)
        return value
    if name == "mode":
        if value not in m.MODES:
            raise Invalid("a_mode_is_count_or_time_slots", "Choose a count or times of day.", where)
        return value
    if name == "time_slots":
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            raise Invalid("a_value_has_the_wrong_type", "Name the times of day as a list.", where)
        return value
    if name == "schedule_kind":
        if value not in m.SCHEDULE_KINDS:
            raise Invalid(
                "a_schedule_is_daily_weekdays_or_monthly", "A schedule is daily, weekdays, weekly or monthly.", where
            )
        return value
    if name in _WHOLE_NUMBERS:
        return _clean_whole_number(name, value, where)
    if name == "schedule_weekdays":
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise Invalid("a_value_has_the_wrong_type", "Choose the days of the week by name.", where)
        return value
    if name == "schedule_nth":
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
            raise Invalid("a_value_has_the_wrong_type", "Choose which week of the month, 1 to 5.", where)
        return value
    if name in _TEXTS or name == "schedule_weekday":
        if value is None:
            return None
        if not isinstance(value, str):
            raise Invalid("a_value_has_the_wrong_type", f"'{name}' is text.", where)
        if name == "title" and not value.strip():
            raise Invalid("a_title_is_not_empty", "A title cannot be empty.", where)
        if name == "colour" and value and not m.COLOUR_FORM.match(value):
            raise Refused("a_colour_is_a_hex_value", "A colour is written #RRGGBB.", where)
        return value if value.strip() or name == "title" else None
    raise Invalid("an_unknown_field_is_refused", f"'{name}' is not a field of this command.", where)


def _edit_rules(typ, desired, fields, _node_id):
    """The rules of the type that the touched fields can break, judged on the node as it would be stored."""
    where = "fields"
    touched = set(fields)
    role = desired.get("role", "pillar")  # a goal made without a role is a pillar
    pillar = typ == "Goal" and role == "pillar" and not desired.get("predecessor_id")
    desired = {**desired, "role": role}  # a goal made without a role is a pillar, lasting until it says otherwise
    if (
        pillar
        and m.lasting_pillar(desired)
        and touched & {"test_of_done", "target_date", "lasting"}
        and any(desired.get(k) not in (None, "") for k in ("test_of_done", "target_date"))
    ):  # GR37
        raise Refused(
            "a_pillar_has_no_test_of_done",
            "A lasting pillar has no test of done or date: the Milestones under it carry the finish lines. Save that line as a Milestone under the pillar, with its date, or make the pillar a finishing one.",
            where,
        )
    if (
        pillar
        and m.finishing_pillar(desired)
        and touched & {"test_of_done", "lasting"}
        and not (desired.get("test_of_done") or "").strip()
    ):
        raise Refused("a_finishing_pillar_needs_a_test_of_done", "A finishing pillar needs a test of done.", where)
    if (
        typ == "Goal"
        and role == "centre"
        and "test_of_done" in touched
        and not (desired.get("test_of_done") or "").strip()
    ):
        raise Refused("the_centre_needs_a_test_of_done", "The centre goal needs a test of done.", where)
    if typ == "Milestone":
        if "test_of_done" in touched and not (desired.get("test_of_done") or "").strip():
            raise Refused("a_milestone_needs_a_test_of_done", "A milestone needs a test of done.", where)
        if "target_date" in touched and desired.get("target_date") is None:
            raise Refused("a_milestone_needs_a_date", "A milestone needs a target date.", where)
    if typ == "Quest" and "result" in touched and not (desired.get("result") or "").strip():
        raise Refused("a_quest_needs_a_result", "A quest needs a result.", where)


def _json_form(value):
    return json.loads(to_json({"v": value}))["v"]


def edit_node(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    """Change properties of one node in place, refused when it changed since the caller read it."""
    from intendora.ops import record

    key = record.check_body(body, ("node_id", "version", "fields", "reason"))
    node_id = record._required_text(body, "node_id")
    why = record._text(body, "reason")  # the one line of why, optional; blank is refused
    if why is not None and not why.strip():
        raise Invalid("a_reason_cannot_be_empty", "A reason says why in words, or is left out.", "reason")
    version = body.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 0:
        raise Invalid("a_version_is_needed", "'version' is the node's seq as it was read: a whole number.", "version")
    fields = body.get("fields")
    if not isinstance(fields, dict) or not fields:
        raise Invalid("fields_are_needed", "'fields' names at least one property to change.", "fields")
    command = {"node_id": node_id, "fields": _json_form(fields)}
    if why is not None:
        command["reason"] = why

    def matches(first):
        try:
            after = json.loads(first["after_json"] or "")
        except ValueError:
            return False
        changed = {k: v for k, v in after.items() if k != "id"}
        return after.get("id") == node_id and all(command["fields"].get(k) == v for k, v in changed.items())

    def work(tx, ctx, seen):
        typ, props = record._node(tx, node_id)
        state = record._state_for(tx, ctx, seen, node_id)
        if (state["seq"] if state else 0) != version:
            raise Conflict(
                "the_node_changed_since_it_was_read",
                "This node changed after you read it. Read it again and redo the edit.",
                "version",
            )
        if "type" in fields and fields["type"] != typ:
            raise Refused(
                "a_node_type_never_changes", f"A {typ} stays a {typ}. Make a new node instead.", "fields.type"
            )
        allowed = editable_fields(typ)
        wanted = {}
        for name, value in fields.items():
            if name == "type":
                continue
            if name == "id":
                raise Invalid("a_node_id_is_never_edited", "A node keeps its id.", "fields.id")
            if name not in allowed:
                raise Invalid("an_unknown_field_is_refused", f"'{name}' is not a field a {typ} has.", f"fields.{name}")
            wanted[name] = _clean_value(typ, name, value)
        desired = {**props, **{k: v for k, v in wanted.items() if v is not None}}
        for name, value in wanted.items():
            if value is None:
                desired.pop(name, None)
        if "target_date" in wanted and "date_precision" not in wanted and "date_precision" in desired:
            desired.pop("date_precision")  # a month date edited to a day is a day: it no longer reads as a month
            wanted["date_precision"] = None
        _edit_rules(typ, {**desired, "predecessor_id": follows.predecessor_of(tx.query, node_id)}, wanted, node_id)
        changed = [k for k in wanted if props.get(k) != desired.get(k)]
        if not changed:
            return {"replayed": False, "node_id": node_id, "changed": False}, []
        if not tx.query(q.UPDATE_NODE, {"id": node_id, "props": desired}):
            raise NothingMatched(f"node {node_id} was not found")
        event = append_event(
            tx, ctx, "edit_node", node_id=node_id, idempotency_key=key,
            before={"id": node_id, **{k: props.get(k) for k in changed}},
            after={"id": node_id, **{k: desired.get(k) for k in changed}},
            why=why,
        )  # fmt: skip
        return {"replayed": False, "node_id": node_id, "changed": True}, [event]

    return run.write(
        store, actor=actor, via=via, op="edit_node", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre, matches=matches,
    )  # fmt: skip


# ---------------------------------------------------------------- create_node, archive_node and set_live
_NEEDED_ON_CREATION = {"test_of_done", "target_date", "result"}
_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
# What the page offers when a parent's eight positions are held: the three choices, by the keys the create_node call takes for each.
FULL_CHOICES = {
    "group": {"event": "intendora:group-middle"},
    "wait": {"waiting": True},
    "swap": {"swap": True, "position": "the position of a node already placed"},
}


def _new_node_id(tx):
    import secrets

    while True:
        node_id = "n-" + "".join(secrets.choice(_ALPHABET) for _ in range(8))
        if not tx.query(q.NODE_BY_ID, {"id": node_id}):
            return node_id


def clean_fields(typ, fields, *, title=False):
    """The stored form of the fields given for a node of this type; a field the type does not have is refused.
    The title is its own argument when a node is made, so it is a field here only with `title=True` (an edit)."""
    allowed = editable_fields(typ) - (set() if title else {"title"})
    wanted = {}
    for name, value in fields.items():
        if name not in allowed:
            raise Invalid("an_unknown_field_is_refused", f"'{name}' is not a field a {typ} has.", f"fields.{name}")
        clean = _clean_value(typ, name, value)
        if clean is not None:
            wanted[name] = clean
    return wanted


def make_node(tx, ctx, typ, title, wanted, *, op, key=None, after=None, record=True):
    """Make one node inside the caller's transaction: its id, the defaults of its type, the rules every new node meets, the stamp and its event.

    `wanted` is what `clean_fields` returned. `key` is the call's idempotency key (for the event that carries it) and `after` what that event
    records beside the node. With `record=False` no event is written here (the caller writes one event for the node and its link); the
    event returned is then None. Returns `(node_id, props, event)`.
    """
    node_id = _new_node_id(tx)
    props = {"id": node_id, "title": title, "important": False, "urgent": False, "owner": "person", **wanted}
    follows_id = props.pop("predecessor_id", None)  # the chain is a FOLLOWS link, never a property
    if typ == "Habit":
        props.setdefault("mode", "count")
        props.setdefault("time_slots", [])
        props.setdefault("schedule_kind", "daily")
        props.setdefault("daily_target", 1)
    _edit_rules(typ, {**props, "predecessor_id": follows_id}, _NEEDED_ON_CREATION, node_id)
    stamped = {**props, "created_at": ctx.clock(), "created_by": ctx.actor}
    if not tx.query(q.CREATE_NODE[typ], {"props": stamped}):
        raise NothingMatched(f"node {node_id} was not created")
    follows.put(
        tx, ctx, node_id, follows_id, reason=props.get("placement_reason"), source=props.get("placement_reason_source")
    )
    if follows_id is not None:
        props = {**props, "predecessor_id": follows_id}  # the event's record keeps the word
    event = (
        append_event(tx, ctx, op, node_id=node_id, idempotency_key=key, after={**(after or {}), "node": props})
        if record
        else None
    )
    return node_id, props, event


def create_node(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    """ "Add here": a new node and its SUPPORTS link under its parent, in one transaction."""
    from intendora.ops import record

    key = record.check_body(body, ("type", "title", "fields", "parent_id", "position", "waiting", "swap", "reason"))
    typ = body.get("type")
    if not isinstance(typ, str) or typ not in m.NODE_TYPES:
        raise Invalid(
            "a_type_is_goal_milestone_quest_step_or_habit", "A node is a Goal, Milestone, Quest, Step or Habit.", "type"
        )
    title = body.get("title")
    if not isinstance(title, str) or not title.strip():
        raise Invalid("a_title_is_not_empty", "A title cannot be empty.", "title")
    fields = body.get("fields", {})
    if not isinstance(fields, dict):
        raise Invalid("a_value_has_the_wrong_type", "'fields' is an object.", "fields")
    parent_id = record._required_text(body, "parent_id")
    reason, position = body.get("reason"), body.get("position")
    if not isinstance(reason, str):
        raise Invalid("reason_is_needed", "'reason' is needed, as text.", "reason")
    for flag in ("waiting", "swap"):  # a flag is exactly true when it is there
        if flag in body and body[flag] is not True:
            raise Invalid(f"{flag}_is_true_when_present", f"'{flag}' is true, or left out.", flag)
    waiting, swap = body.get("waiting") is True, body.get("swap") is True
    if waiting and swap:
        raise Invalid(
            "a_node_waits_or_swaps_not_both", "A node waits, or takes a position and swaps; not both.", "swap"
        )
    if swap and position is None:
        raise Invalid("a_swap_names_a_position", "A swap names the position to take.", "position")
    if waiting and position is not None:
        raise Invalid("a_waiting_link_has_no_position", "A waiting node takes no position.", "position")
    command = json.loads(to_json({"type": typ, "title": title, "fields": fields, "parent_id": parent_id,
                                  "position": position, "waiting": waiting, "reason": reason,
                                  **({"swap": True} if swap else {})}))  # fmt: skip

    def work(tx, ctx, _seen):
        from intendora.ops import swap as swap_mod

        if not tx.query(q.NODE_BY_ID, {"id": parent_id}):
            raise NotFound("no_such_node", f"There is no node '{parent_id}'.", "parent_id")
        if (
            position is None
            and not waiting
            and not swap
            and tx.query(q.LIVE_POSITIONED_CHILDREN, {"parent": parent_id, "child": ""})[0]["n"] >= 8
        ):
            raise Refused(
                "the_eight_positions_are_full",
                "Some of these belong under a new middle Goal.",
                "position",
                "Group some under a new middle Goal, keep this one off the grid, or swap it with one already placed.",
                detail=FULL_CHOICES,
            )
        wanted = clean_fields(typ, fields)
        one = (
            waiting or swap
        )  # a node that waits or swaps is ONE event: the node, its link and, for a swap, the holder that stepped aside
        node_id, props, made = make_node(
            tx, ctx, typ, title, wanted, op="create_node", key=key, after={"command": command}, record=not one
        )
        met.add(tx, met.kinds_of(typ, props))
        stepped = None
        if swap:
            stepped = swap_mod.demote_holder(tx, parent_id, position)  # the holder waits first, so the eight are seven
        square = position
        if square is None and not waiting:  # a node given no square takes the lowest free one, as the setup's links do
            used = {r["position"] for r in tx.query(q.KEEP_USED_POSITIONS, {"parent": parent_id})}
            square = next((p for p in range(1, 9) if p not in used), None)
        desired = {
            "parent_id": parent_id,
            "reason": reason,
            "reason_source": source_for(ctx.actor, reason, None, None, None, "reason"),
        }
        if square is not None:
            desired["position"] = square
        check_for_door(tx, "SUPPORTS", node_id, parent_id, desired)
        link_id = ids.link_id()
        link = {**desired, "id": link_id, "waiting": waiting, "created_at": ctx.clock(), "created_by": ctx.actor}
        if tx.query(q.CREATE_LINK["SUPPORTS"], {"from_id": node_id, "to_id": parent_id, "props": link})[0]["n"] != 1:
            raise NothingMatched(f"the nodes {node_id} and {parent_id} were not found")
        summary = {"type": "SUPPORTS", "from": node_id, "to": parent_id, "id": link_id, **desired, "waiting": waiting}
        if one:
            written = [
                append_event(
                    tx, ctx, "create_node", node_id=node_id, link_id=link_id, idempotency_key=key,
                    after={"command": command, "node": props, **summary, **({"swap": swap_mod.with_new(stepped, node_id)} if stepped else {})},
                )
            ]  # fmt: skip
        else:
            linked = append_event(tx, ctx, "create_node", node_id=node_id, link_id=link_id, after=summary)
            written = [made, linked]
        return {"replayed": False, "node_id": node_id, "link_id": link_id}, written

    return run.write(
        store, actor=actor, via=via, op="create_node", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


def archive_in_tx(tx, ctx, node_id):
    """Take a node off the grid inside the caller's transaction: its links ended, `archived_at` set, nothing deleted. Returns `(type, at, ended link ids)`."""
    from intendora.ops import record

    typ, props = record._node(tx, node_id)
    if props.get("role") == "centre":
        raise Refused("the_centre_is_never_archived", "The centre Goal stays.", "node_id")
    if props.get("archived_at") is not None:
        raise Refused("that_node_is_already_archived", "This node is already archived.", "node_id")
    if tx.query(q.LIVE_SUPPORT_CHILDREN, {"id": node_id})[0]["n"]:
        raise Refused(
            "a_node_with_live_children_is_archived_after_them",
            "Something still supports this node. Move or archive that first.",
            "node_id",
        )
    from intendora.ops import successors

    waiting = follows.predecessor_of(tx.query, node_id) is not None and not successors.is_placed(tx.query, node_id)
    if waiting:  # a waiting follow-up: archiving it is its removal, the chain closing up behind its predecessor (the one close-up)
        successors.leave_chain(tx, ctx, node_id, props)
    elif any(
        any(t in r["labels"] for t in m.NODE_TYPES) for r in tx.query(q.SUCCESSORS_OF, {"id": node_id})
    ):  # a square with a follow-up waiting behind it: the chain is never lost by archiving
        raise Refused(
            "a_node_with_something_waiting_after_it_is_archived_after_it",
            "Something waits to come after this. Remove it under Comes next first, or confirm this one.",
            "node_id",
        )
    else:
        follows.end(tx, ctx, node_id)  # a placed node that follows something: its link ends with it
    at = ctx.clock()
    ended = []
    for link_type in MANAGED:
        for row in tx.query(q.LIVE_LINKS_TOUCHING[link_type], {"id": node_id}):
            stored = row["props"]
            updated = {k: v for k, v in stored.items() if k != "position"}
            updated["ended_at"] = at
            if "position" in stored:
                updated["position_was"] = stored["position"]
            if tx.query(q.UPDATE_LINK_BY_ID[link_type], {"id": stored["id"], "props": updated})[0]["n"] != 1:
                raise NothingMatched(f"the link {stored['id']} was not found")
            ended.append(stored["id"])
    if not tx.query(q.CONFIRM_SET_ARCHIVED, {"id": node_id, "at": at}):
        raise NothingMatched(f"node {node_id} was not found")
    return typ, at, ended


def archive_node(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Take a node off the grid: `archived_at` set and its links ended, nothing deleted."""
    from intendora.ops import record

    key = record.check_body(body, ("node_id",))
    node_id = record._required_text(body, "node_id")
    command = {"node_id": node_id}

    def work(tx, ctx, _seen):
        typ, at, ended = archive_in_tx(tx, ctx, node_id)
        event = append_event(
            tx, ctx, "archive_node", node_id=node_id, idempotency_key=key, before={"id": node_id, "type": typ},
            after={"command": command, "id": node_id, "archived_at": at, "links_ended": ended},
        )  # fmt: skip
        return {"replayed": False, "node_id": node_id}, [event]

    return run.write(
        store, actor=actor, via=via, op="archive_node", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


def set_live(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Make a related Goal live or park it; more live goals than the limit is said once and accepted."""
    from intendora.ops import record

    key = record.check_body(body, ("node_id", "live"))
    node_id = record._required_text(body, "node_id")
    live = body.get("live")
    if not isinstance(live, bool):
        raise Invalid("live_is_true_or_false", "'live' is true or false.", "live")
    command = {"node_id": node_id, "live": live}

    def work(tx, ctx, _seen):
        typ, props = record._node(tx, node_id)
        if typ != "Goal" or not tx.query(q.IS_RELATED_GOAL, {"id": node_id})[0]["n"]:
            raise Refused(
                "only_a_related_goal_is_live_or_parked",
                "Only a Goal that supports the centre is made live or parked.",
                "node_id",
            )
        if bool(props.get("live", True)) == live:
            return {"replayed": False, "changed": False}, []
        if not tx.query(q.SET_LIVE, {"id": node_id, "live": live}):
            raise NothingMatched(f"node {node_id} was not found")
        event = append_event(
            tx, ctx, "set_live", node_id=node_id, idempotency_key=key, before={"id": node_id, "live": not live},
            after={"command": command, "id": node_id, "live": live},
        )  # fmt: skip
        result = {"replayed": False, "changed": True}
        count = tx.query(q.LIVE_RELATED_GOALS)[0]["n"]
        limit = ctx.settings.get("live_limit", 3)
        if live and count > limit:
            result["message"] = f"That makes {count} live goals. Keep it, or park one?"
        return result, [event]

    return run.write(
        store, actor=actor, via=via, op="set_live", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip
