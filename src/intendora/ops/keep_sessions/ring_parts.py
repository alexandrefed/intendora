"""The parts that write the related goals around the centre (slice keep-v2): `ring`, `start`, `next-goals`, `ring-check`, `what-waits` and `month-choice`.

`ring` writes every goal the person named as an unfinished goal (no test of done, `live: false`) in its square, with its reason, its rank (4.2's list first, then 4.1's order) and its
position (4.6's own, then the lowest free one in rank order). `start` makes exactly one of them live with its 4.4 and writes `4.7`'s because as `leverage` on its link. The later parts
make goals live or parked (`next-goals`, `month-choice`), change the ring (`ring-check`) or write why a goal waits (`what-waits`). No Keep is refused for the number of live goals; the
advice comes once (`say_once`).
"""

from intendora import queries as q
from intendora.ops import Refused, nodes
from intendora.ops import links as links_mod
from intendora.ops.events import append_event

from . import _v2 as v2

EIGHT_FIT = "Eight fit around the centre. Which of these belong inside another one?"
OP = v2.OP


# ================================================================ ring
def _handles(h, drafts):
    """`(titles, ranked)`: `{handle: title}` and the handles in rank order (4.2's list first, then 4.1's order)."""
    titles, from_41 = {}, []
    for item, _ in h.items(drafts, "4.1"):
        text = h.answered(drafts, "4.1", item)
        if isinstance(text, str) and text.strip():
            handle = f"new:4.1.{item}"
            titles[handle] = text
            from_41.append(handle)
    listed = []
    for place, entry in enumerate(v2.as_list(h.answered(drafts, "4.2")), 1):
        if not isinstance(entry, dict):
            continue
        if entry.get("title"):
            handle = f"new:4.2.{place}"
            titles[handle] = entry["title"]
        elif entry.get("item") in titles:
            handle = entry["item"]
        else:
            continue
        if handle not in listed:
            listed.append(handle)
    return titles, [*listed, *[x for x in from_41 if x not in listed]]


def _inside(h, drafts, titles):
    """`{item handle: handle it sits inside}`; each `inside` must be a related goal that is itself left around the centre."""
    placed = {}
    for entry in v2.as_list(h.answered(drafts, "4.b1")):
        if isinstance(entry, dict):
            placed[entry.get("item")] = entry.get("inside")
    for item, parent in placed.items():
        if item not in titles or parent not in titles or parent == item or parent in placed:
            raise Refused(
                "an_inside_goal_names_a_related_goal",
                "A goal can only sit inside a related goal that stays around the centre.",
                "4.b1",
                "Name a goal that is not itself placed inside another.",
            )
    return placed


def _words(h, drafts, qid, handle):
    value = h.answer(drafts, qid, handle)
    if value is None or h.is_marker(value):
        return None
    return value


def _positions(h, around, titles, places):  # noqa: ARG001
    """4.6's own positions first (no two at one place), then the lowest free one for the others, in rank order."""
    taken, seen = {}, {}
    for handle in around:
        place = places.get(handle)
        if isinstance(place, int) and not isinstance(place, bool):
            if place in seen:
                raise Refused(
                    "one_node_per_position_under_a_parent",
                    f"Position {place} holds '{titles[seen[place]]}' already; '{titles[handle]}' needs another one.",
                    "4.6",
                    f"Give '{titles[handle]}' another position.",
                )
            seen[place] = handle
            taken[handle] = place
    return taken


def build_ring(tx, ctx, drafts, lines, h):  # noqa: ARG001
    centre = h.centre()
    titles, ranked = _handles(h, drafts)
    inside = _inside(h, drafts, titles)
    around = [x for x in ranked if x not in inside]
    if len(around) > 8:
        raise Refused(
            "a_parent_has_at_most_eight_positioned_children",
            EIGHT_FIT,
            "4.b1",
            "Name the goals that sit inside another one.",
        )
    rank = {handle: n for n, handle in enumerate(around, 1)}
    places = h.answered(drafts, "4.6")
    taken = _positions(h, around, titles, places if isinstance(places, dict) else {})
    used = set(taken.values())
    for handle in around:
        if handle in taken:
            continue
        place = h.lowest_free_position(centre["id"], used)
        if place is not None:
            used.add(place)
        taken[handle] = place

    seq = v2.seq_now(tx)
    made = {
        handle: h.made_as(handle) for handle in [*around, *inside]
    }  # a reopened ring keeps its goals: it edits them
    new_id = {handle: made[handle] or h.new_id("Goal") for handle in made}
    nodes_out, links = [], []
    for handle, goal_id in new_id.items():
        if made[handle]:
            nodes_out.append(
                {"id": goal_id, "type": "Goal", "title": titles[handle]}
            )  # the title only: live and the test of done stay
            continue
        spec = v2.create_goal(tx, ctx, goal_id, titles[handle], handle)
        if handle.startswith(
            "new:4.2."
        ):  # a 4.2 title pick: a foundation the goal depends on (brief 3: 4.8b asks of it when it waits)
            spec = {**spec, "foundation": True}
        nodes_out.append({**spec, "live": False} if handle in around else spec)
    for handle in around:
        reason = _words(h, drafts, "4.3", handle)
        said = isinstance(reason, str) and bool(reason.strip())
        links.append(
            {
                "type": "SUPPORTS", "from": new_id[handle], "to": centre["id"],
                "reason": reason if said else h.NOT_YET_KNOWN, "reason_source": "person" if said else "not_yet_known",
                "rank": rank[handle], "position": taken[handle],
            }
        )  # fmt: skip
    parked = []
    for handle, parent in inside.items():
        links.append(
            {
                "type": "SUPPORTS", "from": new_id[handle], "to": new_id[parent],
                "reason": h.NOT_YET_KNOWN, "reason_source": "not_yet_known",
            }
        )  # fmt: skip
        parked += [k for k in (h.key("4.3", handle), h.key("4.4", handle)) if k in drafts]
    parked += _ideas_captured(drafts)
    v2.came_through(tx, drafts, seq)
    return {"nodes": nodes_out, "links": links, "parked": parked}


def _ideas_captured(drafts):
    """L.0 is a capture, never consumed by a Keep: its drafts stay parked."""
    return [d["key"] for d in drafts.values() if d["question"] == "L.0"]


# ================================================================ start
def build_start(tx, ctx, drafts, lines, h):  # noqa: ARG001
    centre = h.centre()
    pick = h.answer(drafts, "4.7")
    goal_id = pick.get("item") if isinstance(pick, dict) else None
    around = v2.related(tx)
    kept_as = {p.get("setup_handle"): g for g, p in around.items() if p.get("setup_handle")}
    goal_id = kept_as.get(goal_id, goal_id)
    if goal_id not in around:
        if goal_id is None:
            return {"held_back": [{"key": h.key("4.7"), "missing": "the goal to start with", "blocks": True}]}
        raise Refused(
            "a_start_goal_is_a_related_goal",
            "Start with one of the goals around the centre.",
            h.key("4.7"),
            "Pick one of the goals of your ring.",
        )
    spec, held = v2.made_live(h, drafts, goal_id, around[goal_id])
    if held is not None:
        return {"held_back": [{**held, "blocks": True}]}
    because = pick.get("because")
    leverage = because if isinstance(because, str) and because.strip() else h.NOT_YET_KNOWN
    tx.query(v2.SET_LEVERAGE, {"child": goal_id, "parent": centre["id"], "leverage": leverage})
    parked = [d["key"] for d in drafts.values() if d["question"] == "4.4" and d["item"] != goal_id]
    newly = [] if v2.is_live(around[goal_id]) else [goal_id]
    return v2.merged({"nodes": [spec], "parked": parked}, v2.advice(tx, ctx, newly))


# ================================================================ next-goals (4.5)
def build_next_goals(tx, ctx, drafts, lines, h):  # noqa: ARG001
    around = v2.related(tx)
    listed = [x for x in v2.as_list(h.answered(drafts, "4.5")) if isinstance(x, str)]
    for goal_id in listed:
        if goal_id not in around:
            raise Refused(
                "a_live_goal_is_a_related_goal",
                "A live goal is one of the goals around the centre.",
                h.key("4.5"),
                "Pick goals from your ring.",
            )
    specs, held, newly = [], [], []
    for goal_id in dict.fromkeys(listed):
        spec, lacks = v2.made_live(h, drafts, goal_id, around[goal_id])
        if lacks is not None:
            held.append(lacks)
            continue
        specs.append(spec)
        if not v2.is_live(around[goal_id]):
            newly.append(goal_id)
    if not specs:
        raise Refused(
            "a_live_goal_is_needed",
            "Pick at least one goal to work on first.",
            h.key("4.5"),
            "Choose a live goal among those with a test of done.",
        )
    kept = {s["id"] for s in specs}
    parked_now = [g for g, p in around.items() if g not in kept and v2.is_live(p)]
    specs += [{"id": g, "type": "Goal", "live": False} for g in parked_now]
    return v2.merged({"nodes": specs, "held_back": held}, v2.advice(tx, ctx, newly, parked_now))


# ================================================================ ring-check (4.10)
def _centre_drafts(tx, drafts, h):
    """Drafts of this part saved under `centre` (where `save_draft` stores them) are added to the drafts of the run, so Keep reads and closes them whatever scope the caller sends. Returns the scope the answers are under."""
    if h.scope == "centre":
        return h.scope
    from intendora.ops.keep import _draft_views  # late: keep.py loads this package

    for key, view in _draft_views(tx, h.session, "centre", [], h.questions).items():
        if view["question"] != "L.0":
            drafts.setdefault(key, view)
    return h.scope if h.items(drafts, "4.10") else "centre"


def build_ring_check(tx, ctx, drafts, lines, h):  # noqa: ARG001
    centre = h.centre()
    scope = _centre_drafts(tx, drafts, h)
    around = v2.related(tx)
    nodes_out, links, used = [], [], set()
    seq = v2.seq_now(tx)
    for item, draft in h.items(drafts, "4.10", scope):
        entry = draft["value"]
        if not isinstance(entry, dict) or h.is_marker(entry):
            continue
        choice = entry.get("choice")
        if choice == "Change one":
            goal_id = entry.get("item")
            if goal_id not in around:
                raise Refused(
                    "a_change_names_a_related_goal",
                    "Change one of the goals around the centre.",
                    h.key("4.10", item, scope),
                    "Name a goal of your ring.",
                )
            if entry.get("remove"):
                _retire(tx, ctx, centre["id"], goal_id, around[goal_id])
            elif v2.text(entry.get("title")):
                nodes_out.append({"id": goal_id, "type": "Goal", "title": entry["title"]})
        elif choice == "Add one" and v2.text(entry.get("title")):
            handle = f"new:4.10.{item}"
            place = entry.get("position")
            wanted = place if isinstance(place, int) and not isinstance(place, bool) else None
            goal_id = h.new_id("Goal", handle)  # a goal this part added before is found again, and edited
            kept = v2._live_link_between(tx, goal_id, centre["id"])  # noqa: SLF001
            taken = {r["position"] for r in tx.query(q.KEEP_USED_POSITIONS, {"parent": centre["id"]})} | used
            if kept is not None and kept.get("position") is not None:
                taken.discard(kept["position"])  # its own square is not in its way
                wanted = wanted if wanted is not None else kept["position"]
            if wanted is not None and wanted in taken:
                raise Refused(
                    "one_node_per_position_under_a_parent",
                    f"Position {wanted} is used already.",
                    h.key("4.10", item, scope),
                    "Give the goal another position.",
                )
            if wanted is None:
                wanted = h.lowest_free_position(centre["id"], used)
            if wanted is not None:
                used.add(wanted)
            spec = v2.create_goal(tx, ctx, goal_id, entry["title"])
            nodes_out.append(spec if kept is not None else {**spec, "live": False})  # a kept goal keeps its live mark
            reason = v2.text(h.answered(drafts, "4.3", handle, scope))
            rank = (
                kept["rank"]
                if kept is not None and kept.get("rank") is not None
                else v2.next_rank(tx, centre["id"]) + len(links)
            )
            links.append(
                {
                    "type": "SUPPORTS", "from": goal_id, "to": centre["id"],
                    "reason": reason or h.NOT_YET_KNOWN, "reason_source": "person" if reason else "not_yet_known",
                    "rank": rank, "position": wanted,
                }
            )  # fmt: skip
    v2.came_through(tx, drafts, seq)
    return {"nodes": nodes_out, "links": links, "parked": _ideas_captured(drafts)}


def _retire(tx, ctx, centre_id, goal_id, props):
    """`Change one` with `remove`: the goal is archived and its link ends, so its square is free."""
    at = ctx.clock()
    link = tx.query(q.KEEP_SUPPORTS_BETWEEN, {"from_id": goal_id, "to_id": centre_id})
    nodes.retire_node(tx, ctx, goal_id, props, at)
    if link:
        links_mod.retire_link(tx, ctx, "SUPPORTS", goal_id, centre_id, link[0]["props"], at)


# ================================================================ what-waits (4.8)
def build_what_waits(tx, ctx, drafts, lines, h):  # noqa: ARG001
    around = v2.related(tx)
    fields = {
        "4.8": "parked_reason",
        "4.8b": "parked_floor",
    }  # 4.8b: the least kept up for a waiting foundation or ongoing goal (brief 3)
    by_goal = {}
    for draft in drafts.values():
        if draft["question"] not in fields or draft["item"] not in around:
            continue
        said = v2.text(draft["value"])
        if said is not None:
            by_goal.setdefault(draft["item"], {"id": draft["item"], "type": "Goal"})[fields[draft["question"]]] = said
    return {"nodes": list(by_goal.values())}


# ================================================================ month-choice (4.9, L.1)
def choosable_goals(around):
    """The goals 4.9 may name as moved most, made live or parked: the related goals of the centre, live or waiting. The one rule, for Keep and for the list the page is given."""
    return list(around)


def build_month_choice(tx, ctx, drafts, lines, h):  # noqa: ARG001
    around = v2.related(tx)
    out = {"nodes": [], "held_back": []}
    newly, parked_now = [], []
    choice = h.answer(drafts, "4.9")
    if isinstance(choice, dict) and not h.is_marker(choice):
        live_in, parked_in = choice.get("make_live"), choice.get("park")
        if (live_in is None) != (parked_in is None):
            raise Refused(
                "a_swap_has_two_sides",
                "A swap makes one goal live and parks another; give both or neither.",
                h.key("4.9"),
                "Name the goal to make live and the goal to park.",
            )
        for goal_id in (choice.get("moved_most"), live_in, parked_in):
            if goal_id is not None and goal_id not in choosable_goals(around):
                raise Refused(
                    "a_month_choice_names_a_related_goal",
                    "A choice names one of the goals around the centre.",
                    h.key("4.9"),
                    "Name a goal of your ring.",
                )
        if choice.get("moved_most") is not None:
            held = [d for d in v2.as_list(around[choice["moved_most"]].get("moved_most_on"))]
            today = ctx.today().isoformat()  # kept again the same day (a reopened part), the day is noted once
            out["nodes"].append(
                {"id": choice["moved_most"], "type": "Goal", "moved_most_on": held if today in held else [*held, today]}
            )
        if live_in is not None:
            spec, lacks = v2.made_live(h, drafts, live_in, around[live_in])
            if lacks is not None:
                return {"held_back": [{**lacks, "blocks": True}]}
            out["nodes"].append(spec)
            if not v2.is_live(around[live_in]):
                newly.append(live_in)
            parked = {"id": parked_in, "type": "Goal", "live": False}
            if v2.text(choice.get("reason")):
                parked["parked_reason"] = choice["reason"]
            out["nodes"].append(parked)
            parked_now.append(parked_in)
    out["parked"] = _ideas(tx, ctx, drafts, h, out)
    return v2.merged(out, v2.advice(tx, ctx, newly, parked_now))


def _ideas(tx, ctx, drafts, h, out):
    """L.1 by idea: `Let it go` removes the L.0 draft, `Keep it for later` leaves it parked, `Place it now` leaves it for the page's add flow."""
    for item, draft in h.items(drafts, "L.1"):
        picked = h.mapped("L.1", draft["value"])
        key = h.key("L.0", item)
        if picked == "let_go":
            gone = tx.query(q.GET_DRAFT, {"key": key})
            if gone:  # one `changed` event on Settings holds the idea whole, so `reverse_event` can bring it back
                event = append_event(
                    tx, ctx, "let_it_go", on_settings=True, kind="changed",
                    before={"let_it_go": gone[0]["props"]}, after={"let_it_go": None},
                )  # fmt: skip
                out.setdefault("let_go", []).append(
                    {"key": key, "undo": {"operation": "reverse_event", "event_id": event["id"]}}
                )  # the page undoes `Let it go` through this
            tx.query(q.DELETE_DRAFTS, {"keys": [key]})
        elif picked == "keep":
            tx.query(q.SET_DRAFT_STATUS, {"key": key, "status": "parked"})
    return []


SESSIONS = {
    "ring": build_ring,
    "start": build_start,
    "next-goals": build_next_goals,
    "ring-check": build_ring_check,
    "what-waits": build_what_waits,
    "month-choice": build_month_choice,
}
