"""The whole graph, in pages, for the deep dive: each node with where it sits and its live links with their reasons.

A read only. The order is the grouping the screen shows: a parent, then its children in position order (the ones with no position after
them), each followed by its own children, so a node never comes before its parent and a page is a slice of that one order. Nodes that sit
under nothing (and are not the centre) follow, in id order. An ended link is history, not a link; an archived node is not in the graph.
"""

from intendora import content, view
from intendora import model as m
from intendora import queries as q
from intendora.ops import Invalid

PAGE_SIZE = 50
_NO_POSITION = 99


def _is_ai(actor, via):
    return str(via).startswith("ai:") or str(actor).startswith("agent:")


def graph_nodes(store):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    """Every node of the graph in the deep dive's order: `[{id, type, title, parent_id, position, links}]`."""
    found = store.query(q.ALL_NODES)
    nodes = {}
    for row in found:
        props = row["props"]
        if props.get("archived_at") is not None:
            continue
        typ = next((t for t in m.NODE_TYPES if t in row["labels"]), None)
        nodes[row["id"]] = {
            "id": row["id"],
            "type": typ,
            "title": props.get("title"),
            "centre": props.get("role") == "centre",
        }
    links = {nid: [] for nid in nodes}
    for kind in m.LINK_TYPES:
        for row in store.query(q.ALL_LINKS[kind]):
            props = row["props"]
            if props.get("ended_at") is not None or row["from_id"] not in nodes or row["to_id"] not in nodes:
                continue
            links[row["from_id"]].append(
                {
                    "type": kind, "to": row["to_id"], "reason": props.get("reason"),
                    "reason_source": props.get("reason_source"), "_position": props.get("position"), "_rank": props.get("rank"),
                }
            )  # fmt: skip
    for nid, node in nodes.items():
        supports = [link for link in links[nid] if link["type"] == "SUPPORTS"]
        supports.sort(
            key=lambda link: (link["_position"] if link["_position"] is not None else _NO_POSITION, link["to"])
        )
        node["parent_id"] = supports[0]["to"] if supports else None
        node["position"] = supports[0]["_position"] if supports else None
        node["_rank"] = supports[0]["_rank"] if supports else None
    children = {}
    for nid, node in nodes.items():
        if node["parent_id"] is not None:
            children.setdefault(node["parent_id"], []).append(nid)
    for kids in children.values():
        kids.sort(
            key=lambda c: (
                nodes[c]["position"] if nodes[c]["position"] is not None else _NO_POSITION,
                nodes[c]["_rank"] if nodes[c]["_rank"] is not None else _NO_POSITION,
                c,
            )
        )
    ordered, seen = [], set()

    def walk(nid):
        if nid in seen:
            return
        seen.add(nid)
        ordered.append(nid)
        for kid in children.get(nid, ()):
            walk(kid)

    roots = [nid for nid, n in nodes.items() if n["centre"]] + sorted(
        nid for nid, n in nodes.items() if not n["centre"] and n["parent_id"] is None
    )
    for root in roots:
        walk(root)
    for nid in sorted(nodes):  # a loop of SUPPORTS links would leave nodes out of the walk: they still count, once
        walk(nid)
    out = []
    for nid in ordered:
        node = nodes[nid]
        out.append(
            {
                "id": nid, "type": node["type"], "title": node["title"], "parent_id": node["parent_id"],
                "position": node["position"],
                "links": [{k: v for k, v in link.items() if not k.startswith("_")} for link in links[nid]],
            }
        )  # fmt: skip
    return out


def read_graph(store, *, actor="person", via="web", page=1, now=None):
    """`{nodes, page, page_size, total}`: one page of the graph. Past the last page there is nothing, not a refusal.

    Run for an agent or through an AI, the answer passes the same privacy filter as every connector read.
    """
    del now  # unused: the signature is fixed by its callers
    if isinstance(page, bool) or not isinstance(page, int) or page < 1:
        raise Invalid("a_page_is_a_whole_number_from_1", "A page is a whole number from 1.", "page")
    everything = graph_nodes(store)
    answer = {
        "nodes": everything[(page - 1) * PAGE_SIZE : page * PAGE_SIZE],
        "page": page,
        "page_size": PAGE_SIZE,
        "total": len(everything),
    }
    if not _is_ai(actor, via):
        return answer
    settings = store.query(q.GET_SETTINGS)
    stored = settings[0]["props"].get("ai_reads_why") if settings else None
    reads_why = True if stored is None else bool(stored)
    return view.ai_filter(answer, reads_why, content.private_questions(content.load_script()))
