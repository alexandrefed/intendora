"""The parts that break one goal down (slice keep-v2): `block`, `after-this-goal`, `ongoing-target` and `next-step-unclear`; each is kept once per goal, `scope` being a goal around the centre.

`block` asks the goal's 4.4 first when it has no test of done (an unfinished goal), then writes the Milestones, the first Step and the Steps the person picked, and makes the goal live.
5.3's items are named working backwards, so the last item is the nearest Milestone: it takes a position under the goal and a SUPPORTS link carrying its 5.r reason. Each earlier item waits
behind the one after it (`predecessor_id`, its 5.r as `placement_reason`) and has no link of its own. A later Milestone with a field `Not yet known` is held back with every item before it in
the list; the nearest with a test of done or a date `Not yet known` refuses the whole Keep. Positions under the goal go, in this order, to 5.6's Step (the one he gave, else the lowest free),
the nearest Milestone and 5.9's Steps. 5.1's items typed `repeated`, the `once` items 5.9 did not pick and the items crossed out at 5.1b are parked with their 5.2 and 5.r drafts: the routine
makes the Habits from them. A goal that is ongoing has no Milestone here.

The Quest, its Steps (joined by STEP_OF) and a node whose link waits are written in the build, because the engine writes neither STEP_OF nor `waiting`; the rest goes back to the engine.
"""

from datetime import date

from intendora import model as m
from intendora import queries as q
from intendora.ops import Refused, nodes, swap
from intendora.ops import links as links_mod
from intendora.ops.setup_write import _nearest_of

from . import _v2 as v2

OP = v2.OP
NEAREST_RULE = "the_nearest_milestone_needs_a_test_of_done_and_a_date"
NO_TEST = v2.NO_TEST
_text = v2.text


def _goal(tx, h):
    """The goal this part is about: a goal around the centre."""
    props = v2.related(tx).get(h.scope)
    if props is None:
        raise Refused(
            "this_part_needs_another_first",
            "This part is for one of the goals around the centre.",
            "scope",
            "Name a goal of your ring.",
        )
    return props


def _reason(h, drafts, handle, quiet=False):
    """`(reason, source)` of a node: its 5.r, or `Not yet known`. With `quiet` (a Step picked at 5.9, which 5.r never asks about) a node
    that has no 5.r draft at all gets an empty reason (source `not_asked`), so the page shows no reason line; an answered `Not yet known` still says it."""
    text = _text(h.answered(drafts, "5.r", handle))
    if text:
        held = h.draft(drafts, "5.r", handle) or {}
        if held.get("used_suggestion") and held.get("suggested_by"):
            return (
                text,
                f"suggested:{held['suggested_by']}",
            )  # `Use these words` took the suggestion: the suggester is the source (AD-20)
        return text, "person"
    if quiet and not h.is_unknown(drafts, "5.r", handle):
        return "", h.NOT_ASKED
    return h.NOT_YET_KNOWN, "not_yet_known"


def _missing_of(value):
    """What a Milestone value lacks, in words; empty when it is whole."""
    value = value if isinstance(value, dict) else {}
    lacks = []
    if not _text(value.get("test_of_done")):
        lacks.append("a test of done")
    when = value.get("target_date")
    try:
        ok = isinstance(when, str) and bool(date.fromisoformat(when))
    except ValueError:
        ok = False
    if not ok:
        lacks.append("a date")
    if not _text(value.get("title")):
        lacks.append("a title")
    return " and ".join(lacks)


def _milestones(h, drafts):
    """`(kept, held)`: the Milestones to write, the nearest first, and the held-back entries."""
    found = [(item, d["value"]) for item, d in h.items(drafts, "5.3")]
    nearest = _nearest_of(
        [{"item": item} for item, _ in found]
    )  # the one rule for the nearest Milestone, shared with save_draft
    last = next((i for i, (item, _) in enumerate(found) if nearest and item == nearest["item"]), len(found) - 1)
    if not found or _missing_of(found[last][1]):
        item = found[last][0] if found else "0"
        raise Refused(
            NEAREST_RULE,
            "The nearest Milestone needs a test of done and a date.",
            h.key("5.3", item, h.scope),
            "Give the nearest Milestone its test of done and its date.",
        )
    kept = [found[last]]
    cut = last  # the entries before `cut` are held back
    for index in range(last - 1, -1, -1):
        if _missing_of(found[index][1]):
            break
        kept.append(found[index])
        cut = index
    held = []
    for index in range(cut):
        item, value = found[index]
        missing = _missing_of(value) or "the Milestone it follows to have a test of done and a date"
        key = h.key("5.3", item, h.scope)
        held.append({"key": key, "missing": missing, "keys": [key]})
    return [(f"new:5.3.{item}", item, value) for item, value in kept], held


def _second_links(h, drafts, entries, kept, ids):
    """A node's second SUPPORTS link to the nearest Milestone, from a 5.r draft whose item is `<node handle>><Milestone handle>` (Story 7.6):
    the person's reason, no position. Returns `(links, keys to park)`: a draft whose node was not kept, or whose Milestone is no longer the nearest, is parked."""
    nearest = kept[0] if kept else None
    by_handle = {e.get("handle"): e for e in entries if e.get("link", True) and e["kind"] != "Milestone"}
    links, parked = [], []
    for key, draft in sorted(drafts.items()):
        if draft["question"] != "5.r" or ">" not in draft["item"] or draft["scope"] != h.scope:
            continue
        handle, _, target = draft["item"].partition(">")
        reason = _text(draft["value"]) if not h.is_marker(draft["value"]) else None
        entry = by_handle.get(handle)
        if entry is None or nearest is None or target != nearest[0] or not reason:
            parked.append(key)
            continue
        links.append(
            {
                "type": "SUPPORTS",
                "from": entry["spec"]["id"],
                "to": ids[nearest[1]],
                "reason": reason,
                "reason_source": "person",
            }
        )
    return links, parked


def _park_keys(h, drafts, handle):
    n = handle.rsplit(".", 1)[1]
    keys = [h.key("5.1", n, h.scope), h.key("5.2", handle, h.scope), h.key("5.r", handle, h.scope)]
    return [k for k in keys if k in drafts]


def _link(entry, goal_id):
    link = {
        "type": "SUPPORTS", "from": entry["spec"]["id"], "to": goal_id, "reason": entry["reason"],
        "reason_source": entry["source"],
    }  # fmt: skip
    if entry["rank"] is not None:
        link["rank"] = entry["rank"]
    if entry["position"] is not None:
        link["position"] = entry["position"]
    return link


def _props(spec):
    props = nodes.node_properties(
        {"title": "", **{k: v for k, v in spec.items() if k not in ("not_yet_known", "known")}}
    )
    wanted = list(dict.fromkeys(spec.get("not_yet_known", [])))
    if wanted:
        props["not_yet_known"] = wanted
    return props


def _write_here(tx, ctx, entry, goal_id, h):
    """A node the engine cannot write whole: the Quest with its Steps, or a node whose link waits."""
    spec = entry["spec"]
    existing = tx.query(q.NODE_BY_ID, {"id": spec["id"]})
    if existing:  # a part kept again: the node it made is edited by what the answers say now
        from intendora.ops.keep import _spec_properties  # late: keep.py loads this package

        props = _spec_properties(spec, existing[0]["props"])[1]
        nodes.put_node(tx, ctx, props, spec["type"], existing[0]["props"], op=OP)
    else:
        nodes.put_node(tx, ctx, _props(spec), spec["type"], None, op=OP)
    link = _link(entry, goal_id)
    kept_link = v2._live_link_between(tx, spec["id"], goal_id)  # noqa: SLF001
    links_mod.put_link(tx, ctx, "SUPPORTS", spec["id"], goal_id, links_mod.link_properties(link), kept_link, op=OP)
    if entry["position"] is None:
        stored = tx.query(q.KEEP_SUPPORTS_BETWEEN, {"from_id": spec["id"], "to_id": goal_id})[0]["props"]
        tx.query(
            q.UPDATE_LINK["SUPPORTS"], {"from_id": spec["id"], "to_id": goal_id, "props": {**stored, "waiting": True}}
        )
    held = {r["pos"]: (r["step"], r["title"]) for r in tx.query(q.QUEST_STEPS, {"ids": [spec["id"]]})}
    for pos, title in enumerate(entry.get("steps", ()), 1):
        if pos in held:  # the Step it made at this place: its title is what the answers say now
            step_id, was = held[pos]
            if was != title:
                found = tx.query(q.NODE_BY_ID, {"id": step_id})[0]["props"]
                nodes.put_node(
                    tx,
                    ctx,
                    {**{k: v for k, v in found.items() if k in m.NODE_FILE_KEYS}, "title": title},
                    "Step",
                    found,
                    op=OP,
                )
            continue
        step = {"id": h.new_id("Step", f"{entry['handle']}#{pos}"), "type": "Step", "title": title}
        nodes.put_node(tx, ctx, _props(step), "Step", None, step_after={"quest_id": spec["id"], "pos": pos}, op=OP)
        nodes.put_step_of(tx, step["id"], spec["id"], pos)


def _came_through(tx, drafts, seq):
    """The AI name on the events written here, as the engine puts it on the rest: the engine reads events after its own start."""
    v2.came_through(tx, drafts, seq)


def _demote_holder(tx, ctx, goal_id, position, new_id):
    """A swap: the Step at `position` waits for a place (the one swap, `ops/swap.py`, recorded by one event that reverse_event can undo)."""
    demoted = swap.demote_holder(tx, goal_id, position)
    if demoted:
        swap.write_event(tx, ctx, OP, demoted, new_id)


def _give_positions(h, entries, goal_id, used):
    """5.6 keeps its own position, then the others take the lowest free one in order; a node that finds none has no position."""
    for entry in entries:  # what an earlier Keep placed keeps its square (and a square it left waiting stays waiting)
        kept = v2._live_link_between(h.tx, entry["spec"]["id"], goal_id) if entry["spec"].get("id") else None  # noqa: SLF001
        if kept is not None and entry.get("link") is not False:
            entry["kept_place"] = kept.get("position")
    for entry in entries:
        if entry.get("link") is False:
            continue
        if "kept_place" in entry:
            entry["position"] = entry["kept_place"]
            continue
        wanted = entry.get("wanted")
        if wanted is not None:
            entry["position"] = wanted
            continue
        if entry.get("wait"):  # asked to wait: no place is given even when one is free
            entry["position"] = None
            continue
        place = h.lowest_free_position(goal_id, used)
        if place is not None:
            used.add(place)
        entry["position"] = place


def _write_out(tx, ctx, h, drafts, entries, goal_id, first):  # noqa: ARG001
    """Ids, then what the engine writes and what is written here. Returns `(nodes, links)` for the engine."""
    for entry in entries:
        entry["spec"].setdefault("id", h.new_id(entry["kind"]))
    out_nodes, out_links = [], []
    here = [e for e in entries if e.get("direct") or (e.get("link", True) and e["position"] is None)]
    for entry in entries:
        if entry in here:
            continue
        out_nodes.append(entry["spec"])
        if entry.get("link", True):
            out_links.append(_link(entry, goal_id))
    seq = v2.seq_now(tx)
    for entry in here:
        _write_here(tx, ctx, entry, goal_id, h)
    _came_through(tx, drafts, seq)
    return out_nodes, out_links


def _add(h, drafts, entries, kind, spec, rkey, rank=None, direct=False, quiet=False):
    reason, source = _reason(h, drafts, rkey, quiet)
    spec.setdefault("id", h.new_id(kind, rkey))
    entries.append(
        {
            "kind": kind,
            "spec": spec,
            "reason": reason,
            "source": source,
            "rank": rank,
            "position": None,
            "direct": direct,
            "handle": rkey,
        }
    )
    return entries[-1]


# ================================================================ block
def build_block(tx, ctx, drafts, lines, h):  # noqa: ARG001, C901
    goal_id = h.scope
    goal = _goal(tx, h)
    goal_spec = {"id": goal_id, "type": "Goal", "live": True}
    if v2.is_unfinished(goal):
        answer = _text(h.answered(drafts, "4.4", goal_id))
        if answer is None:
            raise Refused(
                "an_unfinished_goal_is_not_broken_down",
                "This goal has no test of done yet; answer that first, then break it down.",
                h.key("4.4", goal_id, h.scope),
                "Give the goal its test of done, or say `ongoing`.",
            )
        v2.finish(goal_spec, answer)
        ongoing = answer == "ongoing"
    else:
        ongoing = bool(goal.get("ongoing"))
        if goal.get("unfinished") is True:
            goal_spec["unfinished"] = False

    texts, kinds = {}, {}
    for item, _ in h.items(drafts, "5.1"):
        text = _text(h.answered(drafts, "5.1", item))
        if text:
            texts[f"new:5.1.{item}"] = text
    for handle in texts:
        kinds[handle] = h.answered(drafts, "5.2", handle)
    crossed = h.answered(drafts, "5.1b")
    crossed = set(crossed) if isinstance(crossed, list) else set()

    kept, held = ([], []) if ongoing else _milestones(h, drafts)
    entries, used_handles = [], set()
    used = {r["position"] for r in tx.query(q.KEEP_USED_POSITIONS, {"parent": goal_id})}

    first = h.answered(drafts, "5.6")
    if isinstance(first, dict):
        handle = first.get("item")
        title = _text(first.get("title")) or texts.get(handle)
        swap_id = None
        if title:
            wanted = first.get("position")
            wanted = wanted if isinstance(wanted, int) and not isinstance(wanted, bool) else None
            first_id = h.new_id("Step", "new:5.6.0")
            kept_first = v2._live_link_between(tx, first_id, goal_id)  # noqa: SLF001
            if kept_first is not None and kept_first.get("position") is not None:
                used.discard(kept_first["position"])  # its own square is not in its way
            if wanted is not None and wanted in used and first.get("swap") is True:
                swap_id = h.new_id("Step")
                _demote_holder(tx, ctx, goal_id, wanted, swap_id)  # the Step there waits; the new one takes its place
                used.discard(wanted)
            if wanted is not None and wanted in used:
                raise Refused(
                    "one_node_per_position_under_a_parent",
                    f"Position {wanted} is used under this goal already.",
                    h.key("5.6", "0", h.scope),
                    "Give the first Step another position.",
                )
            if handle in texts:
                used_handles.add(handle)
            entry = _add(
                h,
                drafts,
                entries,
                "Step",
                {"type": "Step", "title": title, **({"id": swap_id} if swap_id else {})},
                "new:5.6.0",
            )
            entry["wanted"] = wanted
            entry["wait"] = first.get("waiting") is True
            if wanted is not None:
                used.add(wanted)

    ids, chain = {}, []
    for index, (rkey, item, value) in enumerate(kept):
        ids[item] = h.new_id("Milestone", rkey)
        chain.append((index, rkey, item, value))
    for index, rkey, item, value in chain:
        spec = {
            "id": ids[item], "type": "Milestone", "title": value["title"], "test_of_done": value["test_of_done"],
            "target_date": value["target_date"],
        }  # fmt: skip
        if index == 0:
            _add(h, drafts, entries, "Milestone", spec, rkey)
        else:
            spec["predecessor_id"] = ids[chain[index - 1][2]]
            spec["placement_reason"], spec["placement_reason_source"] = _reason(h, drafts, rkey)
            entries.append({"kind": "Milestone", "spec": spec, "link": False})

    picks = h.answered(drafts, "5.9")
    rank = 0
    for pick in picks if isinstance(picks, list) else []:
        handle = pick.get("item") if isinstance(pick, dict) else None
        if handle not in texts or handle in used_handles or handle in crossed or kinds.get(handle) == "repeated":
            continue
        used_handles.add(handle)
        rank += 1
        spec = {"type": "Step", "title": texts[handle]}
        if h.is_unknown(drafts, "5.9") or h.is_marker(pick.get("due_date")):
            h.unknown(spec, "due_date")
        elif _text(pick.get("due_date")):
            spec["due_date"] = pick["due_date"]
        _add(h, drafts, entries, "Step", spec, handle, rank=rank, quiet=True)

    _give_positions(h, entries, goal_id, used)
    out_nodes, out_links = _write_out(tx, ctx, h, drafts, entries, goal_id, first)
    second_links, second_parked = _second_links(h, drafts, entries, kept, ids)
    out_links += second_links

    parked = list(second_parked)
    for (
        entry
    ) in held:  # a held-back Milestone's reason is parked with it and comes back when the Milestone is completed
        reason_key = h.key("5.r", f"new:5.3.{entry['key'].rsplit('|', 1)[1]}", h.scope)
        if reason_key in drafts:
            parked.append(reason_key)
    for handle in texts:
        if handle not in used_handles:
            parked += _park_keys(h, drafts, handle)
    newly = [] if v2.is_live(goal) else [goal_id]
    return v2.merged(
        {"nodes": [goal_spec, *out_nodes], "links": out_links, "held_back": held, "parked": parked},
        v2.advice(tx, ctx, newly),
    )


# ================================================================ after-this-goal (5.5)
def build_after_this_goal(tx, ctx, drafts, lines, h):  # noqa: ARG001
    """The successor stays a parked draft with its reason until it has its own test of done; no Goal is made here and `Not yet known` stores nothing."""
    parked = [h.key("5.5", "0", h.scope), h.key("5.r", "new:5.5.0", h.scope)]
    return {"parked": [k for k in parked if k in drafts and _text(h.answered(drafts, *_split(k, h)))]}


def _split(key, h):  # noqa: ARG001
    _, qid, item = key.split("|", 2)
    return qid, item


# ================================================================ ongoing-target (5.o1)
def build_ongoing_target(tx, ctx, drafts, lines, h):  # noqa: ARG001
    goal_id = h.scope
    value = h.answered(drafts, "5.o1")
    if value is None:
        return {}
    if _missing_of(value):
        raise Refused(
            NEAREST_RULE,
            "The Milestone needs a title, a test of done and a date.",
            h.key("5.o1", "0", h.scope),
            "Give the Milestone its test of done and its date.",
        )
    used = {r["position"] for r in tx.query(q.KEEP_USED_POSITIONS, {"parent": goal_id})}
    spec = {
        "id": h.new_id("Milestone", "new:5.o1.0"),
        "type": "Milestone",
        "title": value["title"],
        "test_of_done": value["test_of_done"],
        "target_date": value["target_date"],
    }  # fmt: skip  (kept again, the Milestone it made is edited and keeps its square)
    kept = v2._live_link_between(tx, spec["id"], goal_id)  # noqa: SLF001
    place = (
        kept["position"]
        if kept is not None and kept.get("position") is not None
        else h.lowest_free_position(goal_id, used)
    )
    reason, source = _reason(h, drafts, "new:5.o1.0")
    link = {
        "type": "SUPPORTS", "from": spec["id"], "to": goal_id, "reason": reason, "reason_source": source,
    }  # fmt: skip
    if place is not None:
        link["position"] = place
    return {"nodes": [spec], "links": [link]}


# ================================================================ next-step-unclear (5.7, 5.8a to 5.8c)
def build_next_step_unclear(tx, ctx, drafts, lines, h):  # noqa: ARG001
    goal_id = h.scope
    entries = []
    quest = h.answered(drafts, "5.7")
    if isinstance(quest, dict) and _text(quest.get("title")):
        spec = {"type": "Quest", "title": quest["title"]}
        if _text(quest.get("result")):
            spec["result"] = quest["result"]
        elif h.is_marker(quest.get("result")):
            h.unknown(spec, "result")
        entry = _add(h, drafts, entries, "Quest", spec, "new:5.7.0", direct=True)
        entry["steps"] = [s for s in quest.get("steps") or [] if _text(s)]
    research = _text(h.answered(drafts, "5.8a"))
    if research:
        spec = {"type": "Step", "title": research}
        for qid, field in (("5.8b", "due_date"), ("5.8c", "decision")):
            if h.is_unknown(drafts, qid):
                h.unknown(spec, field)
            elif _text(h.answered(drafts, qid)):
                spec[field] = h.answered(drafts, qid)
        _add(h, drafts, entries, "Step", spec, "new:5.8a.0")
    used = {r["position"] for r in tx.query(q.KEEP_USED_POSITIONS, {"parent": goal_id})}
    _give_positions(h, entries, goal_id, used)
    out_nodes, out_links = _write_out(tx, ctx, h, drafts, entries, goal_id, None)
    return {"nodes": out_nodes, "links": out_links}


SESSIONS = {
    "block": build_block,
    "after-this-goal": build_after_this_goal,
    "ongoing-target": build_ongoing_target,
    "next-step-unclear": build_next_step_unclear,
}
