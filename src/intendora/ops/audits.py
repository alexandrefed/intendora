"""The audits of architecture 7.7 "Drift detection", and `read_audits` (Story 4.2, AD-23).

An audit only reads: it never undoes or changes a write. Each reports what it found as ids and a rule, and never quotes
the person's words, so what it returns is safe for an AI to read.
"""

import logging
import re

from intendora import model as m
from intendora import queries as q
from intendora.ops.context import context_for

AUDITS = (
    ("a_reason_is_never_empty", "A link with an empty reason"),
    ("a_link_names_its_real_parent", "A link whose parent_id is not its parent"),
    ("a_goal_never_supports_itself", "A chain of SUPPORTS links that loops back"),
    ("a_node_has_one_kind_of_label", "A node with a missing or extra label"),
    ("an_event_day_matches_its_moment", "An event whose day disagrees with its moment"),
    ("an_event_belongs_to_a_node", "An event that belongs to nothing"),
    ("two_nodes_do_not_share_a_title", "Nodes with the same title"),
)


def _finding(node_id, rule, **more):
    return {"node_id": node_id, "rule": rule, **more}


def _empty_reasons(query, _ctx):
    return [
        _finding(r["node_id"], "a_reason_is_never_empty", link_id=r["link_id"])
        for r in query(q.AUDIT_EMPTY_REASONS_5B2)
    ]


def _parent_lies(query, _ctx):
    return [
        _finding(r["node_id"], "a_link_names_its_real_parent", link_id=r["link_id"])
        for r in query(q.AUDIT_PARENT_LIES_5B2)
    ]


def _cycles(query, _ctx):
    parents = {}
    for r in query(q.LIVE_EDGES):
        parents.setdefault(r["child"], set()).add(r["parent"])
    found = set()
    for start in parents:
        seen, stack = set(), list(parents[start])
        while stack:
            node = stack.pop()
            if node == start:
                found.add(start)
                break
            if node in seen:
                continue
            seen.add(node)
            stack.extend(parents.get(node, ()))
    return [_finding(n, "a_goal_never_supports_itself") for n in sorted(found)]


def _labels(query, _ctx):
    out = []
    for r in query(q.ALL_NODES):
        kinds = [t for t in r["labels"] if t in m.NODE_TYPES]
        others = [t for t in r["labels"] if t != "Node" and t not in m.NODE_TYPES]
        if len(kinds) != 1 or others:
            out.append(_finding(r["id"], "a_node_has_one_kind_of_label"))
    return out


def _event_days(query, ctx):
    out = []
    for r in query(q.AUDIT_EVENT_DAYS_5B2):
        if str(ctx.day(r["at"]))[:10] != str(r["day"])[:10]:
            out.append(_finding(r["node_id"], "an_event_day_matches_its_moment", event_id=r["event_id"]))
    return out


def _orphans(query, _ctx):
    return [
        _finding(None, "an_event_belongs_to_a_node", event_id=r["event_id"]) for r in query(q.AUDIT_ORPHAN_EVENTS_5B2)
    ]


def _duplicate_titles(query, _ctx):
    groups = {}
    for r in query(q.AUDIT_TITLES_5B2):
        groups.setdefault(re.sub(r"\s+", " ", str(r["title"])).strip().casefold(), []).append(r["node_id"])
    return [
        _finding(node_id, "two_nodes_do_not_share_a_title")
        for ids in groups.values()
        if len(ids) > 1
        for node_id in sorted(ids)
    ]


_RUN = (_empty_reasons, _parent_lies, _cycles, _labels, _event_days, _orphans, _duplicate_titles)


def run_audits(query, ctx):
    """`{"audits": [{"name", "rule", "findings": [...]}]}`: every audit, in order; an empty `findings` is "found nothing"."""
    return {
        "audits": [
            {"name": name, "rule": rule, "findings": audit(query, ctx)}
            for (rule, name), audit in zip(AUDITS, _RUN, strict=True)
        ]
    }


def read_audits(store, *, actor="person", via="web", now=None):
    """Run every audit now and say what each found. Writes nothing and undoes nothing."""
    ctx = context_for(store.query, actor, via, now=now)
    found = run_audits(store.query, ctx)
    after = getattr(
        store, "_last_audits", None
    )  # what the audits found right after the latest agent write, and its seq
    if after is not None:
        found["after_agent_write"] = {"seq": after["seq"], "audits": after["audits"]}
    return found


def after_agent_write(store, written):
    """Run every audit once an agent's write has committed, and keep what they found with the `seq` of that write.

    Never inside the write and never able to fail or undo it: an audit only reports, and an error in one is logged and dropped.
    """
    try:
        ctx = context_for(store.query, "person", "web")
        store._last_audits = {"seq": written, **run_audits(store.query, ctx)}
    except Exception:  # noqa: BLE001 - an audit never fails a write that has already committed
        logging.getLogger(__name__).exception("the audits after an agent write failed")
