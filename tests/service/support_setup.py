"""A setup the downstream tests stand on: the centre, its related goals, the hull chosen and broken down, as the loader writes them (never through the old draft sessions).
Holds no assertion of its own. A test of the setup itself builds its store through `save`, as the page and the AI do.

    seeded(path, stage)     `(store, who)`: "centre" the centre alone; "ring" + the six related goals, unfinished and not live, each with its reason, rank and position;
                            "start" + the hull chosen (test of done, live, `leverage` on its link); "block" is "start" (the block's squares are the test's own to add)
    unfinish(store, goal)   make a seeded goal unfinished (no test of done, `unfinished: true`, not live)
    goal / goal_by / link / children / live_goals / cells_of / state   plain reads of the store
"""

from support_record_and_patch import LOADED_AT, day_body
from support_store import MARK, PAGE, blank_store, connect_who, settings_of  # noqa: F401  (MARK is re-exported to the tests)

from conftest import mod

REPLAY = "intendora-replay"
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
TITLES = {
    "new:4.1.1": "Repair the hull: the two cracked planks and the transom.",
    "new:4.1.2": "Sanding and varnishing, inside and out.",
    "new:4.1.3": "New sails and rigging, fitted by me.",
    "new:4.1.4": "Learn to sail a dinghy alone, including getting back in after a capsize.",
    "new:4.1.5": "A trailer and somewhere to launch from.",
    "new:4.2.1": "relationships and community",
}
REASON = {
    "new:4.1.1": "No sound hull, no boat. Everything else waits for this.",
    "new:4.1.2": "Bare wood rots. Once the planks are in, the varnish is what keeps her sound.",
    "new:4.1.3": "She needs to go somewhere once she floats, and I want to have rigged her myself.",
    "new:4.1.4": "The goal is sailing her alone, so I have to be able to, including getting back in after a capsize.",
    "new:4.1.5": "I have to get her from the garage to the water somehow.",
    "new:4.2.1": "I can't do it all alone, whatever I said. I need the club people and my family on side.",
}
POSITION = {"g-a": 2, "g-d": 3, "g-f": 8, "g-b": 1, "g-c": 4, "g-e": 5}
RANK = {PEOPLE: 1, HULL: 2, SAND: 3, SAILS: 4, LEARN: 5, TRAILER: 6}
HULL_TEST = "Done when the club's surveyor has looked her over and signed my sheet saying she's sound."
BECAUSE = "No sound hull, no boat: the rigging, the trailer and the sailing all wait for it."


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
                "role": "later",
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
        "MATCH (n:Node {id: $id}) REMOVE n.test_of_done SET n.unfinished = true, n.live = false RETURN n.id AS id",
        {"id": goal},
    )


def seeded(path, stage="ring"):
    """Returns `(store, who)`. See the module docstring for the stages."""
    store = mod("store").open_store(str(path))
    mod("loader").load_grid(store, _grid() if stage == "centre" else _related_grid(), now=LOADED_AT)
    mod("schema").ensure(store)
    if stage != "centre":
        for gid in SEED_IDS.values():
            if gid != "g-h":
                unfinish(store, gid)
    if stage in ("start", "block"):
        store.query(
            "MATCH (n:Node {id: $id}) SET n.test_of_done = $t, n.unfinished = false, n.live = true RETURN n.id AS id",
            {"id": HULL, "t": HULL_TEST},
        )
        store.query(
            "MATCH (:Node {id: $c})-[r:SUPPORTS]->(:Node {id: $p}) SET r.leverage = $b RETURN count(r) AS n",
            {"c": HULL, "p": CENTRE, "b": BECAUSE},
        )
    return store, connect_who(store, REPLAY)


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


def cells_of(store, node_id):
    return [c["cell"] for c in day_body(store)["cells"] if c["node_id"] == node_id]


def state(store):
    """What a refused write must leave exactly as it was: events, `Meta.seq`, nodes, links and the Settings."""
    events = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    seq = store.query("MATCH (m:Meta {key:'schema'}) RETURN m.seq AS seq")[0]["seq"]
    nodes = sorted((r["i"], str(r["p"])) for r in store.query("MATCH (n:Node) RETURN n.id AS i, properties(n) AS p"))
    links = store.query("MATCH (:Node)-[r]->(:Node) RETURN count(r) AS n")[0]["n"]
    return (events, seq, nodes, links, str(settings_of(store)))


# ---------------------------------------------------------------- a real run: the first sitting through `save`, as the AI and the page do it
CENTRE_TITLE = "Sail the Wren across the Sound"
CENTRE_TEST = "She is on Cawsand beach and I sailed her there alone."


class Sitting:
    """The first sitting kept for real, from an empty store: the AI saves. `ids` maps the handles (`new:4.1.n`) to the ids the store made."""

    def __init__(self, path):
        self.store = blank_store(path)
        self.who = connect_who(self.store, REPLAY)
        self.ids = {}

    def close(self):
        self.store.close()

    def _save(self, body):
        out = mod("ops.setup_save").save(self.store, body, **self.who.kw)
        assert out["ok"], out
        return out["result"]["node"]["id"]

    def centre(self):
        self.ids["centre"] = self._save(
            {
                "type": "Goal",
                "fields": {
                    "title": CENTRE_TITLE,
                    "role": "centre",
                    "test_of_done": CENTRE_TEST,
                    "target_date": "2028-09",
                },
            }
        )

    def ring(self):
        for handle in (h for h in TITLES if h != "new:4.2.1"):
            self.ids[handle] = self._save(
                {
                    "type": "Goal",
                    "reason": REASON[handle],
                    "fields": {
                        "title": TITLES[handle],
                        "role": "pillar",
                        "test_of_done": "placeholder",
                        "target_date": "Not yet known",
                    },
                }
            )

    def block(self, handle="new:4.1.1"):
        goal = self.ids[handle]
        for i, title in enumerate(("Buy the marine ply", "Scarf in the two planks"), start=1):
            self._save(
                {
                    "type": "Step",
                    "under": goal,
                    "reason": "It is the first thing the hull needs.",
                    "square": SQUARE_NAMES[i],
                    "fields": {"title": title},
                }
            )

    def routine(self, handle="new:4.1.1"):
        goal = self.ids[handle]
        self._save(
            {
                "type": "Habit",
                "under": goal,
                "reason": "Short sessions keep the work going.",
                "fields": {
                    "title": "Work on the hull",
                    "minimum": "Ten minutes",
                    "schedule": ["monday", "wednesday", "friday"],
                },
            }
        )

    def through(self, last):
        """Keep the sitting up to and including `last`: `centre`, `ring`, `block:<handle>` or `routine:<handle>` (the handle names the goal; the first goal when it is left out)."""
        part, _, handle = last.partition(":")
        self.centre()
        if part == "centre":
            return
        self.ring()
        if part == "ring":
            return
        self.block(handle or "new:4.1.1")
        if part == "routine":
            self.routine(handle or "new:4.1.1")


SQUARE_NAMES = {
    1: "Top left",
    2: "Top middle",
    3: "Top right",
    4: "Right",
    5: "Bottom right",
    6: "Bottom middle",
    7: "Bottom left",
    8: "Left",
}
