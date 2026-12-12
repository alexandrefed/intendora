"""Confirming a Goal or Milestone: `confirm_achieved`.

One write, one transaction. `yes` and `another_way` mark the node achieved and write one `achieved` event (the caller's
key); the SUPPORTS links of the node that hold a position end and keep it as `position_was`; the REQUIRES and BLOCKS links
whose blocker is the node get `satisfied_at`; each successor takes the freed position with the reason written for it
(`replaced` event). `another_way` also archives or keeps the open children. The centre Goal hands its two review Habits to
its successor. `not_yet` writes nothing. Any refusal, a placement the rules refuse included, keeps nothing.
"""

import json
import logging

from intendora import model as m
from intendora import queries as q
from intendora.ops import Invalid, Refused, events, history, links, placement, rewards, run
from intendora.ops.events import NothingMatched
from intendora.ops.record import _fields, _node, _required_text, _text

OUTCOMES = ("yes", "not_yet", "another_way")
CHOICES = ("archive", "keep")
LOG = logging.getLogger("intendora.errors")
OP = "confirm_achieved"


def _open_children(tx, node_id):
    """The live SUPPORTS children that are not archived, achieved, delivered or (a Step) done."""
    rows = tx.query(q.CONFIRM_OPEN_CHILDREN, {"id": node_id})
    steps = [r["id"] for r in rows if "Step" in r["labels"]]
    done = set()
    if steps:
        done = {r["id"] for r in tx.query(q.READINESS_EVENTS, {"ids": steps}) if r["kind"] == "done"}
    return [
        r["id"]
        for r in rows
        if r["props"].get("status") != "achieved" and not r["props"].get("delivered_at") and r["id"] not in done
    ]


def _end(tx, link, at):
    ended = {k: v for k, v in link.items() if k != "position"}
    ended["ended_at"], ended["position_was"] = at, link["position"]
    if tx.query(q.UPDATE_SUPPORTS_BY_ID, {"id": link["id"], "props": ended})[0]["n"] != 1:
        raise NothingMatched(f"the link {link['id']} was not found")


def _habits_to_hand_over(tx, node_id, successor_id):
    """The centre's review Habits and the live link each has to it, as the confirmation's event records them: `[{habit, old_link, to}]`."""
    out = []
    for habit in tx.query(q.ROLE_HABITS):
        live = [r["link"] for r in tx.query(q.LIVE_LINKS_BETWEEN, {"child": habit["id"], "parent": node_id})]
        if live:
            out.append({"habit": habit["id"], "old_link": live[0]["id"], "to": successor_id})
    return out


def _hand_over_habits(tx, ctx, node_id, successor_id, at):
    """The centre's review Habits move to its successor, with their position, rank and reason."""
    for habit in tx.query(q.ROLE_HABITS):
        live = [r["link"] for r in tx.query(q.LIVE_LINKS_BETWEEN, {"child": habit["id"], "parent": node_id})]
        if not live:
            continue
        old = live[0]
        links.retire_link(tx, ctx, "SUPPORTS", habit["id"], node_id, old, at)
        source = old.get("reason_source") if old.get("reason_source") == m.NOT_ASKED else f"carried:{old['id']}"
        desired = {"parent_id": successor_id, "reason": old["reason"], "reason_source": source}
        for key in ("rank", "position"):
            if old.get(key) is not None:
                desired[key] = old[key]
        links.put_link(tx, ctx, "SUPPORTS", habit["id"], successor_id, desired, None, op=OP)


def confirm_achieved(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    key = _fields(body, ("node_id", "outcome", "note", "open_children", "reason"))
    node_id = _required_text(body, "node_id")
    outcome, note, reason = body.get("outcome"), _text(body, "note"), _text(body, "reason")
    choice = body.get("open_children")
    if outcome not in OUTCOMES:
        raise Invalid("an_outcome_is_yes_not_yet_or_another_way", "Choose Yes, Not yet or Another way.", "outcome")
    if choice is not None and choice not in CHOICES:
        raise Invalid(
            "open_children_is_archive_or_keep", "What happens to open children is archive or keep.", "open_children"
        )
    if via != "web" or actor != "person":
        raise Refused(
            "confirming_happens_in_the_app", "Confirming a goal happens in the app, by the person.", "node_id"
        )
    command = {"node_id": node_id, "outcome": outcome, "note": note, "open_children": choice, "reason": reason}

    def work(tx, ctx, _before):
        typ, props = _node(tx, node_id)
        if typ not in ("Goal", "Milestone"):
            raise Refused(
                "only_a_goal_or_milestone_is_confirmed", "Only a Goal or a Milestone is confirmed.", "node_id"
            )
        if typ == "Goal" and m.lasting_pillar(props):  # GR37: only a finishing pillar is reached
            raise Refused(
                "a_pillar_is_never_confirmed",
                "A lasting pillar is never reached: confirm one of its Milestones instead.",
                "node_id",
            )
        if props.get("status") == "achieved" or props.get("achieved_at") is not None:
            raise Refused("a_node_is_confirmed_once", "This was already confirmed.", "node_id")
        result = {"replayed": False, "node_id": node_id, "outcome": outcome}
        if outcome == "not_yet":
            return result, []
        result["line"] = rewards.reached_line()
        at = ctx.clock()
        kids = _open_children(tx, node_id) if outcome == "another_way" else []
        if kids and choice is None:
            raise Invalid(
                "open_children_is_archive_or_keep",
                "Say what happens to the open children: archive or keep.",
                "open_children",
            )
        if tx.query(q.CONFIRM_SET_ACHIEVED, {"id": node_id, "at": at})[0]["n"] != 1:
            raise NothingMatched(f"the node {node_id} was not found")
        positioned = tx.query(q.CONFIRM_POSITIONED_LINKS, {"id": node_id})
        for row in positioned:
            _end(tx, row["link"], at)
        satisfied = [
            row["id"]
            for typ_ in ("REQUIRES", "BLOCKS")
            for row in tx.query(q.CONFIRM_SATISFY[typ_], {"id": node_id, "at": at})
        ]
        successors = [
            r for r in tx.query(q.SUCCESSORS_OF, {"id": node_id}) if any(t in r["labels"] for t in m.NODE_TYPES)
        ]
        heirs = [r["id"] for r in successors if "Goal" in r["labels"]] if props.get("role") == "centre" else []
        handed = _habits_to_hand_over(tx, node_id, heirs[0]) if heirs else []
        archived = kids if choice == "archive" else []
        achieved = events.append_event(
            tx, ctx, OP, node_id=node_id, kind="achieved", outcome=outcome, note=note, idempotency_key=key,
            before={"status": props.get("status")},
            after={
                "status": "achieved", "achieved_at": at, "ended_links": [r["link"]["id"] for r in positioned],
                "satisfied_links": satisfied, "archived_children": archived, "handed_habits": handed,
                "command": command,
            },
        )  # fmt: skip
        written = [achieved]
        for row in positioned:
            for succ in successors:
                placed = placement.place_successor(
                    tx,
                    ctx,
                    succ["id"],
                    row["parent"],
                    row["link"]["position"],
                    row["link"],
                    op=OP,
                    strict=True,
                    reason=reason,
                )
                if placed:
                    written += placed
                    break
        if choice == "archive":
            for kid in kids:
                if tx.query(q.CONFIRM_SET_ARCHIVED, {"id": kid, "at": at})[0]["n"] != 1:
                    raise NothingMatched(f"the node {kid} was not found")
                written.append(
                    events.append_event(
                        tx,
                        ctx,
                        OP,
                        node_id=kid,
                        kind="changed",
                        before={"archived_at": None},
                        after={"archived_at": at},
                    )
                )
        if handed:
            _hand_over_habits(tx, ctx, node_id, heirs[0], at)
        return result, written

    return run.write(
        store, actor=actor, via=via, op=OP, idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


# ---------------------------------------------------------------- reopening: undo of a confirmation, and the same by the node
AGAIN = history.AGAIN  # "This was changed again since. Reverse the later change first."


def _load(raw, node_id, field):
    """The saved JSON of an event, `{}` when it is empty. Damaged text is logged (node and field) and read as `{}`, never silently."""
    try:
        return json.loads(raw) if raw else {}
    except ValueError:
        LOG.error("damaged saved JSON read as empty: node %s, field %s", node_id, field)
        return {}


def _check_successor(tx, held, achieved_seq):
    """What a successor that took a freed position was given, refused when its link changed since: `(link, event before, event after)`. Reads only."""
    link = held["link"]
    placed = tx.query(q.PLACEMENT_EVENT, {"link": link["id"], "seq": achieved_seq})
    if not placed:
        raise Refused("this_was_changed_again_since", AGAIN, "event_id")  # someone else holds the position now
    before, after = (
        _load(placed[0]["before_json"], link["id"], "before_json"),
        _load(placed[0]["after_json"], link["id"], "after_json"),
    )
    if (link.get("reason"), link.get("reason_source"), link.get("position")) != (
        after.get("reason"),
        after.get("reason_source"),
        after.get("position"),
    ) or link.get("waiting") is True:
        raise Refused(
            "this_was_changed_again_since", AGAIN, "event_id"
        )  # the link was edited, moved or made to wait since
    return link, before, after


def _put_back_successor(tx, ctx, held, before):
    """The successor that took the freed position waits again: its link ends (kept as history) and, when its words came from its
    `placement_reason`, they go back there with their source."""
    link, successor = held["link"], held["id"]
    existing = before.get("link")
    if existing is not None:  # a waiting link that was reused: it waits again, as it was
        stored = {k: v for k, v in link.items() if k != "position"}
        stored["waiting"] = bool(existing.get("waiting"))
        if existing.get("reason") is not None:
            stored["reason"] = existing["reason"]
        if tx.query(q.UPDATE_SUPPORTS_BY_ID, {"id": link["id"], "props": stored})[0]["n"] != 1:
            raise events.NothingMatched(f"the link {link['id']} was not found")
    else:
        history.end_links(tx, [link["id"]], ctx.clock())
    if "placement_reason" in before:  # its own words went back to the node when it was placed: put them back
        node = tx.query(q.NODE_BY_ID, {"id": successor})[0]["props"]
        node = {**node, "placement_reason": before["placement_reason"]}
        if before.get("placement_reason_source") is not None:
            node["placement_reason_source"] = before["placement_reason_source"]
        tx.query(q.UPDATE_NODE, {"id": successor, "props": node})


def check_reopen(tx, achieved_id):
    """Refuse (raise) what putting a confirmation back would refuse: the node, its ended links, the successors' links, the archived children
    or the handed Habits changed since. Reads only, so the History page can ask it of every row; returns what `reopen_in_tx` needs.
    `tx` may be the store."""
    found = tx.query(q.EVENT_FOR_REVERSAL, {"id": achieved_id})[0]
    node_id = found["node_id"]
    after, before = (
        _load(found["after_json"], node_id, "after_json"),
        _load(found["before_json"], node_id, "before_json"),
    )
    typ_props = tx.query(q.NODE_BY_ID, {"id": node_id})
    props = typ_props[0]["props"] if typ_props else {}
    if props.get("status") != "achieved" or not history._same(props.get("achieved_at"), after.get("achieved_at")):
        raise Refused("this_was_changed_again_since", AGAIN, "event_id")
    ended = list(after.get("ended_links") or [])
    for link_id in ended:  # each of the node's own links is still ended, as the confirmation left it
        rows = tx.query(q.LINK_BY_ID["SUPPORTS"], {"id": link_id})
        if not rows or rows[0]["props"].get("ended_at") is None:
            raise Refused("this_was_changed_again_since", AGAIN, "event_id")
    successors = {r["id"] for r in tx.query(q.SUCCESSORS_OF, {"id": node_id})}
    held = []
    for link_id in ended:
        row = tx.query(q.LINK_BY_ID["SUPPORTS"], {"id": link_id})[0]
        position, parent = row["props"].get("position_was"), row["to_id"]
        if position is None:
            continue
        taker = tx.query(q.HOLDER_OF_POSITION_FULL_BLOCK, {"parent": parent, "position": position})
        if taker:
            if taker[0]["id"] not in successors:
                raise Refused(
                    "this_was_changed_again_since", AGAIN, "event_id"
                )  # something else took the position since
            held.append((taker[0], _check_successor(tx, taker[0], found["seq"])[1]))
    # a confirmation made before these two lists were recorded has neither field: a missing list is an empty one (nothing to give back)
    kids = []
    for kid_id in after.get("archived_children") or []:  # exactly the children this confirmation archived
        kid = tx.query(q.NODE_BY_ID, {"id": kid_id})
        if not kid or kid[0]["props"].get("archived_at") is None:
            raise Refused("this_was_changed_again_since", AGAIN, "event_id")
        kids.append(kid)
    handed = []
    for hand in after.get("handed_habits") or []:  # the review Habits go back to the node they were handed from
        new = tx.query(q.LIVE_LINKS_BETWEEN, {"child": hand["habit"], "parent": hand["to"]})
        if not new:
            raise Refused("this_was_changed_again_since", AGAIN, "event_id")
        handed.append((hand, new[0]["link"]["id"]))
    return {
        "found": found, "node_id": node_id, "props": props, "before": before, "after": after, "ended": ended,
        "held": held, "kids": kids, "handed": handed,
    }  # fmt: skip


def reopen_in_tx(tx, ctx, achieved_id, key, *, op="reverse_event"):
    """Put a confirmation back as it was, in the caller's transaction: the node is no longer achieved, the successor waits again with its reason
    and source, the node's own links are restored (the successor's ended first, so no position is held twice), the links its confirmation
    satisfied are open again and the children it archived are back. One `reopened` event on the node REVERSES the `achieved` one."""
    plan = check_reopen(tx, achieved_id)
    node_id, props, before, after = plan["node_id"], plan["props"], plan["before"], plan["after"]
    for one, was in plan["held"]:  # the successor's link ends before the old link is restored
        _put_back_successor(tx, ctx, one, was)
    history.reopen_links(tx, plan["ended"])
    for link_id in after.get("satisfied_links") or []:
        for typ_ in ("REQUIRES", "BLOCKS"):
            rows = tx.query(q.LINK_BY_ID[typ_], {"id": link_id})
            if rows:
                stored = {k: v for k, v in rows[0]["props"].items() if k != "satisfied_at"}
                tx.query(q.UPDATE_LINK_BY_ID[typ_], {"id": link_id, "props": stored})
                break
    for kid in plan["kids"]:
        tx.query(
            q.UPDATE_NODE,
            {"id": kid[0]["props"]["id"], "props": {k: v for k, v in kid[0]["props"].items() if k != "archived_at"}},
        )
    for hand, new_link in plan["handed"]:
        history.end_links(tx, [new_link], ctx.clock())
        history.reopen_links(tx, [hand["old_link"]])
    node = {k: v for k, v in props.items() if k not in ("achieved_at", "status")}
    if before.get("status") is not None:
        node["status"] = before["status"]
    tx.query(q.UPDATE_NODE, {"id": node_id, "props": node})
    return [
        events.append_event(
            tx, ctx, op, node_id=node_id, kind="reopened", reverses=achieved_id, idempotency_key=key,
            before={"status": "achieved", "achieved_at": after.get("achieved_at")},
            after={"status": before.get("status"), "command": {"node_id": node_id}},
        )
    ]  # fmt: skip


def reopen(store, body, *, actor, via, now=None, connection=None, centre=None):
    """`reopen`: a confirmed Goal or Milestone is put back as it was. The person, in the app; a node that is not achieved is refused."""
    key = _fields(body, ("node_id",))
    node_id = _required_text(body, "node_id")
    if via != "web" or actor != "person":
        raise Refused("reopening_happens_in_the_app", "Reopening a goal happens in the app, by the person.", "node_id")
    command = {"node_id": node_id}

    def work(tx, ctx, _before):
        typ, props = _node(tx, node_id)
        if typ not in ("Goal", "Milestone"):
            raise Refused("only_a_goal_or_milestone_is_reopened", "Only a Goal or a Milestone is reopened.", "node_id")
        latest = tx.query(q.ACHIEVED_EVENT_OF_NODE, {"id": node_id})
        if props.get("status") != "achieved" or not latest:
            raise Refused(
                "this_node_is_not_achieved", "This was not confirmed, so there is nothing to reopen.", "node_id"
            )
        written = reopen_in_tx(tx, ctx, latest[0]["id"], key, op="reopen")
        return {"replayed": False, "node_id": node_id}, written

    return run.write(
        store, actor=actor, via=via, op="reopen", idempotency_key=key, command=command, work=work, now=now,
        connection=connection, centre=centre,
    )  # fmt: skip


OPERATIONS = {OP: confirm_achieved, "reopen": reopen}
