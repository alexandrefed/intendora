"""One node and what touches it: its links, what has left its grid and what waits for a position.

This is `read_node`. It runs through `run.read`, so the day roll
has run first.
"""

from datetime import date, datetime

from intendora import model as m
from intendora import queries as q
from intendora.ops import NotFound, follows, obstacles, readiness, research_refs, run

NO_RANK = 10**9


def _plain(value):
    """JSON-ready: dates and times as ISO text."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def _plans_of(query, node_id, typ):
    """A goal's obstacle plans as `obstacles` on its node, when it has any: the person's page may read them, and every other caller's read drops the key."""
    plans = obstacles.plans_of(query, node_id) if typ == "Goal" else []
    return {"obstacles": plans} if plans else {}


def _kind(labels):
    return next(t for t in m.NODE_TYPES if t in labels).lower()


def _sheet(query, ctx, node_id, props):
    """What the confirmation sheet shows beneath and after a node: evidence, open work, what waits, what stays, the successor.
    What counts is decided by `readiness.supporters` alone; this only sorts its verdicts into lists."""
    found = readiness.supporters(query, ctx, node_id)
    ids = [r["id"] for r, _, _ in found]
    extra, by_node = {}, {}  # what the readiness events do not carry (their id, day and link), joined on `seq`
    for e in query(q.CONFIRM_SHEET_EVENTS, {"ids": ids}) if ids else []:
        extra[e["seq"]] = e
        by_node.setdefault(e["id"], []).append(e)
    shared = {r["id"] for r in query(q.CONFIRM_SHEET_OTHER_PARENTS, {"ids": ids, "id": node_id})} if ids else set()
    evidence, open_work, waiting = [], [], []
    for row, verdict, counting in found:
        kid_id, title, kind = row["id"], row["props"].get("title"), _kind(row["labels"])
        if kind == "habit":
            if counting:
                days = [extra[e["seq"]]["day"] for e in counting if e["seq"] in extra and extra[e["seq"]].get("day")]
                evidence.append(
                    {"kind": "habit_record", "node_id": kid_id, "title": title, "date": max(days) if days else None}
                )
        elif verdict == "done":
            if kind in ("goal", "milestone"):
                at = row["props"].get("achieved_at")
                days = [e["day"] for e in by_node.get(kid_id, []) if e["kind"] == "achieved"]
                evidence.append(
                    {
                        "kind": "milestone",
                        "node_id": kid_id,
                        "title": title,
                        "date": days[-1] if days else str(at or "")[:10] or None,
                    }
                )
            else:
                agent = [e for e in counting if str(e["actor"]).startswith("agent:")]
                if agent:
                    link = extra.get(agent[-1]["seq"], {}).get("evidence")
                    evidence.append({"kind": "agent_work", "node_id": kid_id, "title": title, "evidence": link})
                elif kind == "quest":
                    evidence.append({"kind": "quest", "node_id": kid_id, "title": title})
        elif verdict == "open":
            unacked = [
                e
                for e in by_node.get(kid_id, [])
                if e["kind"] == "done" and str(e["actor"]).startswith("agent:") and e["ack"] is None
            ]
            if kind == "step" and unacked:
                for e in unacked:
                    waiting.append(
                        {
                            "node_id": kid_id,
                            "title": title,
                            "event_id": e["eid"],
                            "agent": str(e["actor"])[len("agent:") :],
                        }
                    )
            else:
                open_work.append({"node_id": kid_id, "title": title, "type": kind})
    stays = [{"node_id": r["id"], "title": r["props"].get("title")} for r, _, _ in found if r["id"] in shared]
    return {
        "evidence": evidence,
        "open_work": open_work,
        "awaiting_acknowledgement": waiting,
        "what_stays": stays,
        "successor": _successor(query, node_id, props),
    }


def _successor(query, node_id, props):
    """The node that takes this one's place, with the reason it would take and where a carried reason comes from."""
    for row in query(q.SUCCESSORS_OF, {"id": node_id}):
        if not any(t in row["labels"] for t in m.NODE_TYPES):
            continue
        written = row["props"].get("placement_reason")
        reason, carried = None, None
        if isinstance(written, str) and written.strip():
            reason = written
        else:
            old = query(q.CONFIRM_POSITIONED_LINKS, {"id": node_id})
            if old and old[0]["link"].get("reason"):
                reason = old[0]["link"]["reason"]
                carried = {"node_id": node_id, "title": props.get("title")}
        return {"node_id": row["id"], "title": row["props"].get("title"), "reason": reason, "carried_from": carried}
    return None


def read_node(store, node_id, *, actor="person", via="web", now=None):
    """`{node, links, left_grid: [ids], waiting: [ids], successors, titles, carried_from}`, and for a Goal or Milestone what its
    confirmation sheet shows (`evidence`, `open_work`, `awaiting_acknowledgement`, `what_stays`, `successor`). Raises NotFound
    `no_such_node` for an unknown id."""

    def work(query, ctx):
        rows = query(q.NODE_BY_ID, {"id": node_id})
        if not rows:
            raise NotFound("no_such_node", f"There is no node '{node_id}'.", "node_id")
        typ = next(t for t in m.NODE_TYPES if t in rows[0]["labels"])
        links = [
            {"type": t, "from": r["from_id"], "to": r["to_id"], **r["props"]}
            for t in m.LINK_TYPES
            if t != "FOLLOWS"  # the chain is `node.predecessor_id` and `successors`, as before
            for r in query(q.NODE_LINKS[t], {"id": node_id})
        ]
        left = sorted(
            query(q.LEFT_GRID_UNDER, {"parent": node_id}), key=lambda r: (str(r["link"]["left_grid_on"]), r["id"])
        )
        waiting = sorted(
            query(q.WAITING_UNDER, {"parent": node_id}),
            key=lambda r: (r["link"].get("rank") if r["link"].get("rank") is not None else NO_RANK, r["id"]),
        )
        pred = follows.predecessor_of(query, node_id)
        extra = _sheet(query, ctx, node_id, rows[0]["props"]) if typ in ("Goal", "Milestone") else {}
        successors = [
            {
                "id": r["id"],
                "title": r["props"].get("title"),
                "placement_reason": r["props"].get("placement_reason"),
                "placement_reason_source": r["props"].get("placement_reason_source"),
            }
            for r in query(q.SUCCESSORS_OF, {"id": node_id})
        ]
        left_ids = [r["id"] for r in left]
        waiting_ids = [r["id"] for r in waiting]
        wanted = {node_id}
        for link in links:
            wanted.update((link["from"], link["to"]))
        wanted.update(left_ids, waiting_ids)
        if pred:
            wanted.add(pred)
        titles = {}
        for other in sorted(wanted):
            found = rows if other == node_id else query(q.NODE_BY_ID, {"id": other})
            if found:
                titles[other] = found[0]["props"].get("title")
        carried = {}
        for link in links:
            source = str(link.get("reason_source") or "")
            if source.startswith("carried:"):
                old = query(q.LINK_FROM_TITLE, {"id": source[8:]})
                carried[link["id"]] = old[0]["title"] if old else None
        from intendora.ops import successors as chains

        chain = [
            {
                "id": cid,
                "type": ctype,
                "title": cprops.get("title"),
                "test_of_done": cprops.get("test_of_done"),
                "target_date": cprops.get("target_date"),
                "placement_reason": cprops.get("placement_reason"),
                "placement_reason_source": cprops.get("placement_reason_source"),
            }
            for cid, ctype, cprops in chains.chain_after(query, node_id)
        ]
        held = chains.chain_parent(query, node_id)
        parent = None
        if held:
            found = query(q.NODE_BY_ID, {"id": held[0]})
            parent = {"id": held[0], "title": found[0]["props"].get("title") if found else None}
        return _plain(
            {
                **extra,
                "research": research_refs.references_of(query, node_id) if typ == "Goal" else [],
                "chain": chain,
                "chain_parent": parent,
                "offers_add_successor": chains.why_not_add(typ, rows[0]["props"]) is None,
                "offers_change_successor": chains.why_not_change(query, node_id, rows[0]["props"]) is None,
                "node": {
                    "id": node_id,
                    "type": typ,
                    **rows[0]["props"],
                    **({"predecessor_id": pred} if pred else {}),
                    **_plans_of(query, node_id, typ),
                },
                "links": links,
                "left_grid": left_ids,
                "waiting": waiting_ids,
                "successors": successors,
                "titles": titles,
                "carried_from": carried,
            }
        )

    return run.read(store, actor=actor, via=via, work=work, now=now)
