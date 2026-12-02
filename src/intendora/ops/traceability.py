"""The first traceability lists: what is unreasoned, unknown, carried or suggested, and what was done with no goal to trace to (8.2 `read_traceability`).

A read only; lists by name, nothing graded (A-10, A-23, AD-20). Every list is always present, empty when there is nothing to say.
"""

from intendora import queries as q
from intendora.ops import run
from intendora.ops.day import parse_date


def _centre_reaches(ways, centre):
    """The ids that have a live way up to the centre Goal (the centre itself included)."""
    parents = {}
    for row in ways:
        parents.setdefault(row["child"], []).append(row["parent"])
    reaching, changed = {centre}, True
    while changed:
        changed = False
        for child, ups in parents.items():
            if child not in reaching and any(p in reaching for p in ups):
                reaching.add(child)
                changed = True
    return reaching


def read_traceability(store, day=None, *, actor="person", via="web", now=None):
    """`{lists: {...}}`: the six lists of 8.2, for `day` (default the person's today)."""

    def work(query, ctx):
        the_day = parse_date(day) if day is not None else ctx.today()
        blocked = {}
        for row in query(q.TRACE_BLOCKING):
            blocked.setdefault(row["milestone"], []).append(row["blocker"])
        no_reason, unknown, carried, suggested = [], [], [], []
        for kind in ("SUPPORTS", "REQUIRES", "BLOCKS"):
            for row in query(q.TRACE_LINKS[kind]):
                pair = {"from": row["from_id"], "to": row["to_id"]}
                source = row["source"] or ""
                if row["reason"] is None or str(row["reason"]).strip() == "":
                    no_reason.append(pair)
                elif source == "not_yet_known":
                    unknown.append(pair)
                elif source.startswith("carried:"):
                    carried.append(pair)
                elif source.startswith("suggested:"):
                    suggested.append(pair)
        centre = query(q.TRACE_CENTRE)
        reaching = _centre_reaches(query(q.TRACE_WAYS_UP), centre[0]["id"]) if centre else set()
        lost = [{"node_id": r["id"]} for r in query(q.TRACE_DONE_ON_DAY, {"day": the_day}) if r["id"] not in reaching]
        return {
            "lists": {
                "blocking_milestones": [{"milestone": m, "blocked_by": b} for m, b in blocked.items()],
                "links_with_no_reason": no_reason,
                "links_not_yet_known": unknown,
                "links_with_carried_reason": carried,
                "links_with_suggested_reason": suggested,
                "done_today_tracing_to_no_goal": lost,
            }
        }

    return run.read(store, actor=actor, via=via, work=work, now=now)


def _named(lists):
    """Every node id a traceability answer names."""
    found = set()
    for item in lists["blocking_milestones"]:
        found.add(item["milestone"])
        found.update(item["blocked_by"])
    for key in (
        "links_with_no_reason",
        "links_not_yet_known",
        "links_with_carried_reason",
        "links_with_suggested_reason",
    ):
        for pair in lists[key]:
            found.update((pair["from"], pair["to"]))
    found.update(item["node_id"] for item in lists["done_today_tracing_to_no_goal"])
    return sorted(found)


def traceability_with_titles(store, day=None, *, actor="person", via="web", now=None):
    """`{lists, titles}`: `read_traceability`'s answer and the title of every node it names, for the page. The connector's own answer is unchanged.

    Run for an agent or through an AI, the answer passes the same privacy filter as every connector read (AD-23).
    """
    answer = read_traceability(store, day, actor=actor, via=via, now=now)
    ids = _named(answer["lists"])
    titles = {r["id"]: r["title"] for r in store.query(q.TRACE_TITLES, {"ids": ids})} if ids else {}
    result = {"lists": answer["lists"], "titles": titles}
    if not (str(via).startswith("ai:") or str(actor).startswith("agent:")):
        return result
    from intendora import content, view

    settings = store.query(q.GET_SETTINGS)
    stored = settings[0]["props"].get("ai_reads_why") if settings else None
    return view.ai_filter(
        result, True if stored is None else bool(stored), content.private_questions(content.load_script())
    )
