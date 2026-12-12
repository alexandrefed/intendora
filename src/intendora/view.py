"""How a square is described: its label, badge, state and cell.

The wording lives here and nowhere else, so it is unit-tested in one place.
"""

from intendora import model as m

COUNTED = frozenset(
    {"habit", "step", "quest", "milestone"}
)  # the types whose square shows a count (square.js has the same set)


def label(state):
    """The accessible name: "Read, Habit, 1 of 2 today, Morning skipped, Evening done"."""
    kind = {"main": "Main goal", "lasting": "Pillar", "finishing": "Pillar"}.get(
        state.get("goal_kind"), state["type"].capitalize()
    )  # a screen reader says what the page says: a pillar is a Pillar, the centre the Main goal
    parts = [state["title"], kind]
    if (
        state["type"].lower() in COUNTED and state["target"] > 0
    ):  # a Goal, a Milestone or a square due 0 times has no count
        parts.append(
            f"{min(state['done_today'], state['target'])} of {state['target']} today"
        )  # a count never passes its number for the day
    parts += [f"{slot['name']} {slot['status']}" for slot in state.get("time_slots") or []]
    return ", ".join(parts)


def badge(target, done_today):
    if target == 0:
        return "0 due"
    if done_today > target:
        return f"{target}+"
    return f"{done_today}/{target}"


def node_state(node, *, target, done_today, state, **more):
    """The state of one node, with exactly the keys the page reads. Every key of `more` is optional."""
    out = {
        "node_id": node["id"],
        "type": node["type"].lower(),
        "state": state,
        "title": node["title"],
        "owner": node.get("owner") or "person",
        "icon": more.get("icon", node.get("icon")),
        "image": node.get(
            "image"
        ),  # the name of the photo in place of the icon, if the person set one (never its bytes)
        "priority": {(True, True): "iu", (True, False): "i", (False, True): "u"}.get(
            (bool(node.get("important")), bool(node.get("urgent"))), "n"
        ),
        "target": target,
        "done_today": done_today,
        "level": min(done_today, target) / target if target else 0,
        "badge": badge(target, done_today),
        "time_slots": more.get("time_slots", []),
        "next_step": more.get("next_step"),
        "ready": more.get("ready", False),
        "waiting_ack": more.get("waiting_ack", False),
        "through_ai": more.get("through_ai", False),
        "ai_name": more.get("ai_name"),
        "even_just": more.get("even_just"),
        "suggested_next": more.get("suggested_next", False),
        "goal_colour": more.get("goal_colour"),
        # GR48 B: what a Goal is to the person, so the page can name it: "main", a "lasting" or "finishing" pillar, or None
        "goal_kind": "main"
        if node.get("role") == "centre"
        else "lasting"
        if m.lasting_pillar(node)
        else "finishing"
        if m.finishing_pillar(node)
        else None,
        "actions": more.get("actions", []),
        "undo_event_id": more.get("undo_event_id"),
        "ack_event_id": more.get("ack_event_id"),
        "seq": more.get("seq", 0),
    }
    for key in (
        "later",
        "held",
        "released",
        "aged",
        "due_date",
        "target_date",
        "date_precision",
    ):  # only on the squares that carry them
        if more.get(key) is not None:
            out[key] = more[key]
    out["label"] = label(out)
    return out


def cell_of(block, inner):
    """The cell `"<row>-<col>"` of reading index `inner` (0 to 8) inside the block at reading index `block`."""
    return f"{3 * (block // 3) + inner // 3 + 1}-{3 * (block % 3) + inner % 3 + 1}"


# ---- what an AI may read (m-split): the one filter every connector result passes through
ALWAYS_REMOVED = frozenset({"obstacle_plans", "obstacles_json", "obstacles", "when_words", "i_will_words"})
PRIVATE_KEYS = frozenset(
    {
        "sentence_by_date",
        "sentence_for_others",
        "named_person",
        "why_more",
        "price",
        "price_worth_it",
        "look_back_json",
    }
)


def ai_filter(result, ai_reads_why, private_questions):
    """A filtered copy of `result` for an AI; the input is never changed.

    Always dropped, at any depth: the obstacle plans. While `ai_reads_why` is false, also dropped at any depth: the keys that
    start with `purpose_` or `look_back_`, the other private keys, and every list item that is a dict whose `question` is one of
    `private_questions`. With it true everything else comes back as it was.
    """
    private = frozenset(private_questions)

    def hidden_key(key):
        if key in ALWAYS_REMOVED:
            return True
        return not ai_reads_why and (
            key in PRIVATE_KEYS or (isinstance(key, str) and key.startswith(("purpose_", "look_back_")))
        )

    def walk(value, in_list=False):
        if isinstance(value, dict):
            if in_list and not ai_reads_why and value.get("question") in private:
                return _DROP
            return {k: walk(v) for k, v in value.items() if not hidden_key(k)}
        if isinstance(value, (list, tuple)):
            kept = (walk(item, True) for item in value)
            return [item for item in kept if item is not _DROP]
        return value

    return walk(result)


_DROP = object()
