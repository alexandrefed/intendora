"""What the person has met (a kind of square, a key, a line said once) is one list on the Settings, read by every AI and every device."""

from intendora import queries as q

KINDS = ("pillar", "milestone", "quest", "step", "habit")
KEYS = (*KINDS, "done", "undo", "not_today", "reached", "why", "size", "whole_board")
PAGE_KINDS = (
    "main",
    "lasting",
    "finishing",
    "goal",
    "milestone",
    "quest",
    "step",
    "habit",
)  # the kinds a sheet's line names


def known(key):
    return key in KEYS or (key.startswith("kind:") and key[5:] in PAGE_KINDS)


def kinds_of(typ, props):
    """The kind a new node adds: a Goal made without a role is a pillar (as the store reads it); the centre is not one of the five."""
    kind = "pillar" if typ == "Goal" and props.get("role", "pillar") == "pillar" else typ.lower()
    return [kind] if kind in KINDS else []


def add(tx, keys):
    """Append the keys not yet met, in the order given. Returns the ones that were new."""
    rows = tx.query(q.GET_SETTINGS)
    held = list((rows[0]["props"] if rows else {}).get("met") or ())
    new = [k for k in dict.fromkeys(keys) if k not in held]
    if new:
        tx.query("MATCH (s:Settings {key: 'settings'}) SET s.met = $met RETURN s.key AS key", {"met": [*held, *new]})
    return new
