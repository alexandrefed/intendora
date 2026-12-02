"""Slice keep-v2: helpers shared by the tests of Keep on script 2.0's parts (ring, start, block, routine and the later parts). Written by the tester; the builder never edits tests/.

It holds no assertion of its own. Every question id and part id is read from the served script or the version 2 fixture, never typed from script 1.5.

What it gives:

    TITLES, SEED_IDS               `{handle: title}` and `{handle: id}` of the invented person's related goals (`new:4.1.n`, `new:4.2.1`); the seeded store
                                   uses the ids `g-a` (the hull) to `g-f`; a real run learns the ids from the store by title
    entries(part, ...)             the fixture's main-run answers of one part in order, `then` lines expanded (suggestions saved as the person's value)
    save_entries(store, ents, ids, who)  the entries as `save_draft` bodies, the `<id:HANDLE>` placeholders replaced by `ids[HANDLE]`
    seeded(path, stage)            a store as the parts before leave it, written directly (so a slice does not wait for the one before):
                                     "centre"  the centre kept (`setup_kept` = [centre])
                                     "ring"    + the six related goals, all unfinished and not live, with reason, rank and position (`ring` kept)
                                     "start"   + the hull chosen: test of done, live, `leverage` on its link (`start` kept)
                                     "block"   + the hull broken down: `block:g-a` kept, its repeated items parked as drafts (what `routine` reads)
                                   returns `(store, who)`; `who` is the approved AI `intendora-replay`
    unfinish(store, goal)          make a seeded goal unfinished (no test of done, `unfinished: true`, not live)
    Sitting(path)                  a real run from an empty store: `.save(part, scope)`, `.keep(part, scope)`, `.ids`, `.store`, `.who`
    goal(store, id) / goal_by(store, title) / link(store, child, parent) / children(store, parent) / state(store)
    cells_of(store, node_id)       the cells of `/api/day` that show a node

Names the builder must implement (derived from the version-2 note, rules N1, N13, N14, N17, N20, N21, N23, and the served script):

    `intendora.ops.keep.load_sessions()` has a key for every part of the script whose Keep is `own`; a Keep names the part id as `session` and, for a part
    repeated for a goal (`block`, `routine`), the goal's id as `scope`; the key in `Settings.setup_kept` is `<part id>:<goal id>` for those.
    a related goal that has no test of done yet is a Goal with `unfinished: true`, `live: false` (N17); `leverage` is a field of its SUPPORTS link to the centre.
"""

import re

from support_keep_session import REPLAY, ai_store, inner, keep, settings
from support_record_and_patch import LOADED_AT, day_body
from support_setup_drafts_and_tools import ANSWERS, body, body_of, connect_who, set_setting
from support_setup_drafts_and_tools import save as _save

from conftest import mod

MARK = {"not_yet_known": True}
CENTRE = "g-centre"
HULL, SAND, SAILS, LEARN, TRAILER, PEOPLE = "g-a", "g-b", "g-c", "g-d", "g-e", "g-f"
SEED_IDS = {
    "new:4.1.1": HULL,
    "new:4.1.2": SAND,
    "new:4.1.3": SAILS,
    "new:4.1.4": LEARN,
    "new:4.1.5": TRAILER,
    "new:4.2.1": PEOPLE,
    "new:4.10.1": "g-h",
}
NOT_MAPPED_YET = {
    "6.10"
}  # kept by `two-weeks-in`, not by a part this slice covers (1.9, 3.9 and 3.9b are mapped by this slice since the builder added them)

_PLACEHOLDER = re.compile(r"<id:(new:[0-9a-z.]+)>")


def _fx(qid, item, part=None):
    return next(
        e
        for e in ANSWERS
        if e["id"] == qid and e.get("draft_item") == item and "run" not in e and (part is None or e["part"] == part)
    )["value"]


TITLES = {f"new:4.1.{n}": _fx("4.1", str(n)) for n in range(1, 6)}
TITLES["new:4.2.1"] = "relationships and community"
REASON = {handle: _fx("4.3", handle) for handle in [*(f"new:4.1.{n}" for n in range(1, 6)), "new:4.2.1"]}
POSITION_OWN = {HULL: 2, LEARN: 3, PEOPLE: 8}  # 4.6's answer
POSITION = {
    HULL: 2,
    LEARN: 3,
    PEOPLE: 8,
    SAND: 1,
    SAILS: 4,
    TRAILER: 5,
}  # then the lowest free place for the others, in rank order
RANK = {PEOPLE: 1, HULL: 2, SAND: 3, SAILS: 4, LEARN: 5, TRAILER: 6}  # 4.2's list first, then 4.1's order
HULL_TEST = _fx("4.4", "<id:new:4.1.1>", "start")
LEARN_TEST = _fx("4.4", "<id:new:4.1.4>", "block")
BECAUSE = _fx("4.7", "0")["because"]


HULL_SCOPE, LEARN_SCOPE = (
    "<id:new:4.1.1>",
    "<id:new:4.1.4>",
)  # the fixture's own way of naming the scope of a goal's block or routine


def fx(qid, item, scope=HULL_SCOPE, part=None):
    """The fixture's main-run value of the first answer to `qid` at `item` in `scope` (the whole entry's `value`)."""
    return next(
        e
        for e in ANSWERS
        if e["id"] == qid
        and e.get("draft_item") == item
        and e.get("scope") == scope
        and "run" not in e
        and (part is None or e["part"] == part)
    )["value"]


def block_items(scope=HULL_SCOPE):
    """`{item number as text: title}` of 5.1's brainstorm for one goal."""
    first = next(e for e in ANSWERS if e["id"] == "5.1" and e.get("scope") == scope)
    found = {first["draft_item"]: first["value"]}
    found.update({t["draft_item"]: t["value"] for t in first["then"] if "value" in t and t["draft_item"] != "end"})
    return found


def save(store, payload, who=None, now=None):
    """`save_draft` that overwrites: when the draft already exists its current `rev` is sent as `base_rev`, so the new value replaces the old one (a save at rev 0 over an existing draft is kept as a conflicting alternative)."""
    item = "end" if payload.get("that_is_all") else str(payload.get("item") if payload.get("item") is not None else "0")
    key = f"{payload.get('scope') or 'centre'}|{payload['question']}|{item}"
    rows = store.query("MATCH (d:Draft {key: $k}) RETURN d.rev AS rev", {"k": key})
    if rows and "base_rev" not in payload:
        payload = {**payload, "base_rev": rows[0]["rev"] or 0}
    return _save(store, payload, who) if now is None else _save(store, payload, who, now)


# ---------------------------------------------------------------- the invented person's answers
def subst(value, ids):
    """Replace `<id:HANDLE>` placeholders (the fixture's way of naming a goal Keep has made) by `ids[HANDLE]`, inside any JSON-like value."""
    if isinstance(value, str):
        return _PLACEHOLDER.sub(lambda m: ids[m[1]], value)
    if isinstance(value, list):
        return [subst(v, ids) for v in value]
    if isinstance(value, dict):
        return {k: subst(v, ids) for k, v in value.items()}
    return value


def entries(part, *, scope=None, qids=None, run=None, part_run=None, skip=()):
    """The fixture's answers saved in `part` in the main run (or in the variant run named `run`), in order, `then` lines expanded.

    `scope` is a handle such as `new:4.1.4`: only the entries about that goal. An entry the fixture marks `expect` (a refused case), `saved_by` (the page's own)
    or `skip` is left out; one that carries a `suggestion` is saved as the person's own value (the adopted-suggestion case has its own test).
    """
    wanted = f"<id:{scope}>" if scope else None
    out = []
    for e in ANSWERS:
        if e.get("part") != part or e.get("run") != run or "expect" in e or "saved_by" in e or e.get("skip"):
            continue
        if part_run is not None and e.get("part_run") != part_run:
            continue
        if wanted is not None and e.get("scope") != wanted:
            continue
        if qids is not None and e["id"] not in qids:
            continue
        if e["id"] in skip or e["id"] in NOT_MAPPED_YET:
            continue
        out.append(e)
        out += [{"id": e["id"], "part": part, "scope": e.get("scope"), **t} for t in e.get("then", [])]
    return out


def save_entries(store, ents, ids, who=None):
    """Save entries as drafts. Returns the bodies sent."""
    sent = []
    for e in ents:
        payload = body_of(subst({k: v for k, v in e.items() if k not in ("suggestion", "use_suggestion")}, ids))
        save(store, payload, who)
        sent.append(payload)
    return sent


# ---------------------------------------------------------------- a store as the parts before leave it
def _grid():
    base = {"important": False, "urgent": False, "owner": "person"}
    nodes = [
        {"id": CENTRE, "type": "Goal", "title": "Sail the Wren across the Sound", "centre": True, "live": True,
         "test_of_done": "She is on Cawsand beach and I sailed her there alone.", **base},
    ]  # fmt: skip
    return {
        "format": "intendora-grid/1",
        "settings": {"time_zone": "Europe/London", "day_start": "04:00"},
        "nodes": nodes,
        "links": [],
    }


def _related_grid():
    grid = _grid()
    for handle, gid in SEED_IDS.items():
        if handle == "new:4.10.1":
            continue
        grid["nodes"].append(
            {
                "id": gid,
                "type": "Goal",
                "title": TITLES[handle],
                "live": False,
                "test_of_done": "placeholder",
                "important": False,
                "urgent": False,
                "owner": "person",
            }
        )
        grid["links"].append(
            {
                "type": "SUPPORTS",
                "from": gid,
                "to": CENTRE,
                "reason": REASON[handle],
                "position": POSITION[gid],
                "rank": RANK[gid],
            }
        )
    return grid


def unfinish(store, goal):
    store.query(
        "MATCH (n:Node {id: $id}) REMOVE n.test_of_done REMOVE n.ongoing SET n.unfinished = true, n.live = false RETURN n.id AS id",
        {"id": goal},
    )


def seeded(path, stage="ring"):
    """Returns `(store, who)`. See the module docstring for the stages."""
    store = mod("store").open_store(str(path))
    mod("loader").load_grid(store, _grid() if stage == "centre" else _related_grid(), now=LOADED_AT)
    mod("schema").ensure(store)
    kept = ["centre"]
    if stage != "centre":
        for gid in SEED_IDS.values():
            if gid != "g-h":
                unfinish(store, gid)
        kept.append("ring")
    if stage in ("start", "block"):
        store.query(
            "MATCH (n:Node {id: $id}) SET n.test_of_done = $t, n.unfinished = false, n.live = true RETURN n.id AS id",
            {"id": HULL, "t": HULL_TEST},
        )
        store.query(
            "MATCH (:Node {id: $c})-[r:SUPPORTS]->(:Node {id: $p}) SET r.leverage = $b RETURN count(r) AS n",
            {"c": HULL, "p": CENTRE, "b": BECAUSE},
        )
        kept.append("start")
    if stage == "block":
        kept.append(f"block:{HULL}")
    who = connect_who(store, REPLAY)
    if (
        stage == "block"
    ):  # what the block left for the routine: the repeated items, with their type and their reason, parked
        for e in entries("block", scope="new:4.1.1", qids={"5.1", "5.2", "5.r"}):
            if e["draft_item"] in ("3", "4", "new:5.1.3", "new:5.1.4"):
                save_entries(store, [e], SEED_IDS, who)
        store.query("MATCH (d:Draft {scope: $g}) SET d.status = 'parked' RETURN count(d) AS n", {"g": HULL})
    set_setting(store, "setup_kept", kept)
    return store, who


# ---------------------------------------------------------------- a real run, from an empty store
class Sitting:
    """The first sitting kept for real, part by part, from an empty store. `ids` learns the goals' ids by their titles after `ring` is kept."""

    def __init__(self, path):
        self.store, self.who = ai_store(path)
        self.ids = {}

    def close(self):
        self.store.close()

    def learn_ids(self):
        for handle, title in TITLES.items():
            rows = self.store.query("MATCH (g:Goal {title: $t}) RETURN g.id AS id", {"t": title})
            if len(rows) == 1:
                self.ids[handle] = rows[0]["id"]
        rows = self.store.query("MATCH (g:Goal {title: 'body'}) RETURN g.id AS id")
        if len(rows) == 1:
            self.ids["new:4.10.1"] = rows[0]["id"]

    def save(self, part, scope=None, **where):
        self.learn_ids()
        save_entries(self.store, entries(part, scope=scope, **where), self.ids, self.who)

    def keep(self, part, scope="centre", **more):
        out = inner(keep(self.store, part, scope=scope, **more))
        if part == "ring":
            self.learn_ids()
        return out

    def centre(self):
        self.save("centre")
        save(self.store, body("1.4b", "Yes"))
        return self.keep("centre")

    def through(self, last):
        """Keep the main run's parts in order up to and including `last`: centre, ring, start, block and routine of the hull, then of learning to sail."""
        steps = [
            ("centre", None, None),
            ("ring", None, None),
            ("start", None, None),
            ("block", "new:4.1.1", HULL),
            ("routine", "new:4.1.1", HULL),
            ("block", "new:4.1.4", LEARN),
            ("routine", "new:4.1.4", LEARN),
        ]
        done = []
        kept_already = self.__dict__.setdefault("_through", set())
        for part, handle, _ in steps:
            label = part if not handle else f"{part}:{handle}"
            if label not in kept_already:  # each part is kept once, however often `through` is called
                if part == "centre":
                    self.centre()
                else:
                    self.save(part, scope=handle)
                    self.keep(part, scope=self.ids[handle] if handle else "centre")
                kept_already.add(label)
            done.append(label)
            if label == last:
                break
        return done


# ---------------------------------------------------------------- reads of the store
def with_kept_keys(store, *keys):
    """Add keys to `Settings.setup_kept` (a part is kept when its needs hold, whatever else was kept)."""
    held = [str(k) for k in settings(store)["setup_kept"]]
    store.query("MATCH (s:Settings {key:'settings'}) SET s.setup_kept = $k RETURN s.key AS k", {"k": [*held, *keys]})


def goal(store, node_id):
    rows = store.query("MATCH (n:Node {id: $id}) RETURN properties(n) AS p", {"id": node_id})
    assert len(rows) == 1, f"expected one node {node_id}, found {len(rows)}"
    return rows[0]["p"]


def goal_by(store, title, typ="Goal"):
    rows = store.query(
        f"MATCH (n:{typ} {{title: $t}}) WHERE n.archived_at IS NULL RETURN properties(n) AS p", {"t": title}
    )
    assert len(rows) == 1, f"expected one {typ} titled {title!r}, found {len(rows)}"
    return rows[0]["p"]


def link(store, child, parent=CENTRE):
    rows = store.query(
        "MATCH (:Node {id: $c})-[r:SUPPORTS]->(:Node {id: $p}) WHERE r.ended_at IS NULL RETURN properties(r) AS p",
        {"c": child, "p": parent},
    )
    assert len(rows) == 1, f"expected one SUPPORTS link {child} to {parent}, found {len(rows)}"
    return rows[0]["p"]


def children(store, parent):
    """`{child id: link properties}` of the live SUPPORTS links into `parent`."""
    rows = store.query(
        "MATCH (c:Node)-[r:SUPPORTS]->(:Node {id: $p}) WHERE r.ended_at IS NULL RETURN c.id AS id, properties(r) AS p",
        {"p": parent},
    )
    return {r["id"]: r["p"] for r in rows}


def live_goals(store):
    rows = store.query(
        "MATCH (g:Goal) WHERE g.live = true AND coalesce(g.centre, false) = false RETURN g.id AS id ORDER BY g.id"
    )
    return [r["id"] for r in rows]


def drafts_by_status(store, scope=None):
    q = (
        "MATCH (d:Draft) RETURN d.key AS k, d.status AS s"
        if scope is None
        else "MATCH (d:Draft {scope: $s}) RETURN d.key AS k, d.status AS s"
    )
    return {r["k"]: r["s"] for r in store.query(q, {"s": scope})}


def cells_of(store, node_id):
    return [c["cell"] for c in day_body(store)["cells"] if c["node_id"] == node_id]


def state(store):
    """What a refused Keep must leave exactly as it was: events, `Meta.seq`, nodes, links, drafts (key and status) and the Settings."""
    events = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    seq = store.query("MATCH (m:Meta {key:'schema'}) RETURN m.seq AS seq")[0]["seq"]
    nodes = sorted((r["i"], str(r["p"])) for r in store.query("MATCH (n:Node) RETURN n.id AS i, properties(n) AS p"))
    links = store.query("MATCH (:Node)-[r]->(:Node) RETURN count(r) AS n")[0]["n"]
    return events, seq, nodes, links, sorted(drafts_by_status(store).items()), str(settings(store))


def say_once(out):
    """`say_once` of a Keep's result, wherever the result puts it (on the result or on its envelope), or None."""
    for place in (out, out.get("result") if isinstance(out, dict) else None):
        if isinstance(place, dict) and place.get("say_once"):
            return place["say_once"]
    return None
