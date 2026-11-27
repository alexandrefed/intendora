"""The list of agent work that waits for acknowledgement (architecture 8.2 `read_agent_work`; H1, A-28, FR-30).

Every agent's `done` in the whole store that no acknowledgement and no reversal has settled, oldest first, whether or not its
node has a square on any grid. One read of one named query; nothing is stored.
"""

from intendora import queries as q
from intendora.ops import run


def waiting_rows(query):
    """The agent Dones that wait, oldest first: the whole-store set (the query keeps every agent event that is effective and unsettled)."""
    return [r for r in query(q.AGENT_WORK_WAITING) if r["kind"] == "done"]


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else (None if value is None else str(value))


def _item(r):
    label = next((t for t in ("Goal", "Milestone", "Quest", "Step", "Habit") if t in r["labels"]), "Step")
    return {
        "event_id": r["event_id"],
        "node_id": r["node_id"],
        "title": r["title"],
        "type": label.lower(),
        "agent": r["actor"][len("agent:") :],
        "day": _iso(r["day"]),
        "at": _iso(r["at"]),
        "evidence": r["evidence"],
        "note": r["note"],
    }


def read_agent_work(store, *, actor="person", via="web", now=None):
    """`{"items": [...]}`, oldest first, plus `empty_reason: "nothing_waiting"` when there are none."""

    def work(query, _ctx):
        items = [_item(r) for r in waiting_rows(query)]
        return {"items": items} if items else {"items": [], "empty_reason": "nothing_waiting"}

    return run.read(store, actor=actor, via=via, work=work, now=now)
