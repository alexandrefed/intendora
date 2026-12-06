"""Load a grid file `intendora-grid/1` into a store.

The whole file is validated first. Then, in one transaction, every node, link and the Settings record that is new or
different is written, each with one `changed` event (actor `person`, via `loader`). A file that changes nothing writes
nothing. The loader never deletes. A live node or link the file no longer lists makes the load refuse; with `retire_missing`
it is ended (`ended_at`, `archived_at`) in the same transaction, after which its position or place is free.
"""

from dataclasses import dataclass

from intendora import model as m
from intendora import queries as q
from intendora import schema
from intendora.gridfile import GridFileInvalid, load_json, validate
from intendora.ops import Refused, obstacles
from intendora.ops import links as link_ops
from intendora.ops import nodes as node_ops
from intendora.ops import settings as settings_ops
from intendora.ops.context import Ctx, context_for


@dataclass
class LoadResult:
    nodes: int = 0
    links: int = 0
    events: int = 0
    settings: bool = False

    @property
    def changed(self):
        return bool(self.events)


def load_file(store, path, now=None, retire_missing=False, actor="person"):
    return load_grid(store, load_json(path), now=now, retire_missing=retire_missing, actor=actor)


def load_grid(store, data, now=None, retire_missing=False, actor="person"):
    """Validate the whole file, then write it in one transaction. Raises GridFileInvalid with nothing written.

    `actor` is who loads: `person` or `agent:<name>`, set by the door and never by the file. The day each event
    carries comes from the Settings already stored, or from the file's own settings on a first load.
    """
    if not isinstance(actor, str) or not m.ACTOR_FORM.match(actor):
        raise ValueError(f"A load is run by 'person' or 'agent:<name>', not {actor!r}.")
    problems = validate(data)
    if problems:
        raise GridFileInvalid(problems)
    _refuse_type_changes(store, data)
    schema.ensure(store)
    try:
        return store.transaction(lambda tx: _write(tx, data, retire_missing, actor, now))
    except Refused as r:  # a rule of the operations layer, hit part-way: the whole load was rolled back
        raise GridFileInvalid([{"path": r.path, "rule": r.rule, "message": r.message}]) from r


def _refuse_type_changes(store, data):
    """An id keeps its type for good: a file that gives a stored node another type is refused before any write."""
    stored = {r["id"]: set(r["labels"]) for r in store.query(q.ALL_NODES)}
    problems = [
        {
            "path": f"nodes[{i}].type",
            "rule": "a_node_type_never_changes",
            "message": f"The node '{n['id']}' is already stored as a {sorted(stored[n['id']] - {'Node'})[0]}; "
            f"a node keeps its type. Give the new {n['type']} a new id.",
        }
        for i, n in enumerate(data["nodes"])
        if n["id"] in stored and n["type"] not in stored[n["id"]]
    ]
    if problems:
        raise GridFileInvalid(problems)


def _live(props):
    return props.get("ended_at") is None and props.get("archived_at") is None


def _missing(data, existing_nodes, existing_links):
    """The live nodes and links the service created that the file does not list: [(kind, key, path)].

    Only things carrying the service's own creation stamp count. A record made by hand in the database is not the
    file's to retire, and a Step's place in a Quest counts when its Step carries the stamp.
    """
    in_file = {n["id"] for n in data["nodes"]}
    found = [
        ("node", node_id, f"nodes[{node_id}]")
        for node_id, r in existing_nodes.items()
        if node_id not in in_file and _live(r["props"]) and r["props"].get("created_at") is not None
    ]
    listed = {
        (link["type"], link.get("from", link.get("step")), link.get("to", link.get("quest"))) for link in data["links"]
    }
    moved_steps = {link["step"] for link in data["links"] if link["type"] == "STEP_OF"}  # handled as a move, not a loss
    for typ, links in existing_links.items():
        for (frm, to), props in links.items():
            if not _live(props) or (typ, frm, to) in listed:
                continue
            if typ == "STEP_OF":
                owner = existing_nodes.get(frm, {"props": {}})["props"]
                stamped = owner.get("created_at") is not None and frm not in moved_steps
            else:
                stamped = props.get("created_at") is not None
            if stamped:
                found.append((typ, (frm, to), f"links[{typ} {frm}->{to}]"))
    return found


def _write(tx, data, retire_missing, actor, now):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    result = LoadResult()
    stored_settings = tx.query(q.GET_SETTINGS)
    if stored_settings:
        ctx = context_for(tx.query, actor, "loader", now=now)
    else:  # a first load: the file's own settings say which day it is
        ctx = Ctx(actor=actor, via="loader", settings=settings_ops.settings_properties(data["settings"]), now=now)
    seq_before = tx.query(q.GET_SEQ)[0]["seq"]

    existing_nodes = {r["id"]: r for r in tx.query(q.ALL_NODES)}
    existing_links = {
        t: {(r["from_id"], r["to_id"]): r["props"] for r in tx.query(q.ALL_LINKS[t])}
        for t in ("SUPPORTS", "REQUIRES", "BLOCKS", "STEP_OF")
    }
    step_of_before = {
        step: {"quest_id": p["quest_id"], "pos": p["pos"]}
        for (step, _quest), p in existing_links["STEP_OF"].items()
        if _live(p)
    }
    step_links = {k["step"]: k for k in data["links"] if k["type"] == "STEP_OF"}

    missing = _missing(data, existing_nodes, existing_links)
    if missing and not retire_missing:
        raise GridFileInvalid(
            [
                {
                    "path": path,
                    "rule": "the_store_holds_things_this_file_lacks",
                    "message": "The store holds this and the file does not list it. Add it back, or load with --retire-missing "
                    "to end it (nothing is ever deleted).",
                }
                for _kind, _key, path in missing
            ]
        )

    result.settings = settings_ops.put_settings(
        tx,
        ctx,
        settings_ops.settings_properties(data["settings"]),
        stored_settings[0]["props"] if stored_settings else None,
    )

    if retire_missing:  # first, so a position or a place it frees can be taken by something new in this same file
        at = ctx.clock()
        for kind, key, _path in missing:
            if kind == "node":
                node_ops.retire_node(tx, ctx, key, existing_nodes[key]["props"], at)
                result.nodes += 1
            else:
                link_ops.retire_link(tx, ctx, kind, key[0], key[1], existing_links[kind][key], at)
                result.links += 1

    for index, n in enumerate(data["nodes"]):
        old = existing_nodes.get(n["id"])
        link = step_links.get(n["id"])
        after = {"quest_id": link["quest"], "pos": link["pos"]} if link else None
        stored = old["props"] if old else None
        try:
            desired = node_ops.placement_source(
                node_ops.node_properties(n), stored, ctx.actor, f"nodes[{index}].placement_reason_source"
            )
            wrote = node_ops.put_node(
                tx,
                ctx,
                desired,
                n["type"],
                stored,
                step_of_before.get(n["id"]),
                after,
                plans=obstacles.plans_in(n),
            )
        except Refused as r:
            r.path = (
                r.path if r.path.startswith("nodes[") and r.path.endswith("]") and "." in r.path else f"nodes[{index}]"
            )
            raise
        result.nodes += wrote

    # a position being vacated by one link may be taken by another in the same file: free those first
    for link in (x for x in data["links"] if x["type"] == "SUPPORTS"):
        old = existing_links["SUPPORTS"].get((link["from"], link["to"]))
        if link_ops.needs_position_cleared(old, link_ops.link_properties(link)):
            link_ops.clear_position(tx, link["from"], link["to"])

    # a place in a Quest vacated by one Step may be taken by another, or a Step may move Quest: end the changed ones first
    in_place = set()
    for (step, quest), props in existing_links["STEP_OF"].items():
        wanted = step_links.get(step)
        if not _live(props):
            continue
        if wanted is not None and (wanted["quest"], wanted["pos"]) != (quest, props["pos"]):
            node_ops.drop_step_of(tx, step, quest)
        else:
            in_place.add((step, quest))

    for index, link in enumerate(data["links"]):
        typ = link["type"]
        if typ == "STEP_OF":
            if (link["step"], link["quest"]) not in in_place:
                stored = existing_links["STEP_OF"].get((link["step"], link["quest"]))
                retired = stored is not None and not _live(stored)  # a place that was ended (not one just dropped)
                node_ops.put_step_of(tx, link["step"], link["quest"], link["pos"], retired=retired)
            continue
        old = existing_links[typ].get((link["from"], link["to"]))
        try:
            wrote = link_ops.put_link(tx, ctx, typ, link["from"], link["to"], link_ops.link_properties(link), old)
        except Refused as r:
            r.path = f"links[{index}]"  # name the link by its place in the file
            raise
        result.links += wrote

    node_ops.check_live_goals(tx)
    seq_after = tx.query(q.GET_SEQ)[0]["seq"]
    result.events = seq_after - seq_before
    return result
