"""Every Cypher string, as a named constant with $parameters only.

A label or link type is placed in the text only from the fixed tables in intendora.model, so no file text can reach
a query as code. Constants that depend on a type are dicts keyed by that type.
"""

from intendora import model as m

# ---- reads
ALL_NODES = "MATCH (n:Node) RETURN n.id AS id, labels(n) AS labels, properties(n) AS props"
ALL_LINKS = {
    t: f"MATCH (a:Node)-[r:{t}]->(b:Node) RETURN a.id AS from_id, b.id AS to_id, properties(r) AS props"
    for t in m.LINK_TYPES
}
GET_SETTINGS = "MATCH (s:Settings {key: 'settings'}) RETURN properties(s) AS props"

# ---- what the layer rules look at
NODE_LABELS = "MATCH (n:Node {id: $id}) RETURN labels(n) AS labels"
PREDECESSOR_OF = "MATCH (n:Node {id: $id}) RETURN head([(n)-[f:FOLLOWS]->(p:Node) WHERE f.ended_at IS NULL | p.id]) AS predecessor_id"
LIVE_POSITIONED_CHILDREN = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $parent}) "
    "WHERE r.position IS NOT NULL AND r.ended_at IS NULL AND c.id <> $child RETURN count(r) AS n"
)
LIVE_CHILDREN_AT_POSITION = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $parent}) "
    "WHERE r.position = $position AND r.ended_at IS NULL AND c.id <> $child RETURN count(r) AS n"
)

# ---- nodes
CREATE_NODE = {t: f"CREATE (n:Node:{m.LABELS[t]}) SET n = $props RETURN n.id AS id" for t in m.NODE_TYPES}
CREATE_NODE["Goal"] = (
    "CREATE (n:Node:Goal) SET n = $props, n.role = coalesce($props.role, 'pillar') RETURN n.id AS id"  # a goal made after the setup takes a role
)
UPDATE_NODE = "MATCH (n:Node {id: $id}) SET n = $props RETURN n.id AS id"

# ---- links
LIVE_PARENT_OF = (  # what a node sits under now: the other end of its live SUPPORTS link
    "MATCH (n {id: $id})-[r:SUPPORTS]->(p) WHERE r.ended_at IS NULL "
    "RETURN p.id AS id, p.title AS title, labels(p) AS labels, properties(r) AS link"
)
CREATE_LINK = {
    t: f"MATCH (a:Node {{id: $from_id}}), (b:Node {{id: $to_id}}) CREATE (a)-[r:{t}]->(b) SET r = $props RETURN count(r) AS n"
    for t in m.LINK_TYPES
}
UPDATE_LINK = {
    t: f"MATCH (a:Node {{id: $from_id}})-[r:{t}]->(b:Node {{id: $to_id}}) SET r = $props RETURN count(r) AS n"
    for t in m.LINK_TYPES
}
CLEAR_POSITION = (
    "MATCH (a:Node {id: $from_id})-[r:SUPPORTS]->(b:Node {id: $to_id}) REMOVE r.position RETURN count(r) AS n"
)

DELETE_STEP_OF = "MATCH (a:Node {id: $from_id})-[r:STEP_OF]->(b:Node {id: $to_id}) DELETE r RETURN count(*) AS n"

LINK_EVENT_TO_EVENT = {
    t: f"MATCH (a:Event {{id: $from_id}}), (b:Event {{id: $to_id}}) CREATE (a)-[:{t}]->(b) RETURN count(*) AS n"
    for t in ("REVERSES", "ACKNOWLEDGES")
}
GOALS_WITH_LIVE_OUTSIDE_THE_CENTRE = (
    "MATCH (g:Node:Goal) WHERE g.live IS NOT NULL AND g.role <> 'centre' AND g.archived_at IS NULL "
    "AND NOT (g)-[:SUPPORTS]->(:Node:Goal {role: 'centre'}) RETURN g.id AS id"
)
EVENTS_ON_NODE = "MATCH (e:Event)-[:ON]->(n:Node {id: $id}) RETURN e.seq AS seq, e.actor AS actor, e.after_json AS after_json ORDER BY e.seq DESC"
NODES_WITH_REASON_BUT_NO_SOURCE = (
    "MATCH (n:Node) WHERE n.placement_reason IS NOT NULL AND n.placement_reason_source IS NULL "
    "RETURN n.id AS id, n.placement_reason AS reason ORDER BY n.id"
)
SET_PLACEMENT_SOURCE = "MATCH (n:Node {id: $id}) SET n.placement_reason_source = $source RETURN n.id AS id"
SET_META_VERSION = "MATCH (m:Meta {key: 'schema'}) SET m.version = $version RETURN m.version AS version"

# ---- schema
GET_META = "MATCH (m:Meta {key: 'schema'}) RETURN m.version AS version, m.app_version AS app_version"
SET_APP_VERSION = (
    "MATCH (m:Meta {key: 'schema'}) WHERE m.app_version IS NULL OR m.app_version <> $app_version "
    "SET m.app_version = $app_version RETURN m.app_version AS app_version"
)

# ---- settings
CREATE_SETTINGS = "CREATE (s:Settings) SET s = $props RETURN s.key AS key"
UPDATE_SETTINGS = "MATCH (s:Settings {key: 'settings'}) SET s = $props RETURN s.key AS key"

# ---- events
GET_SEQ = "MATCH (m:Meta {key: 'schema'}) RETURN m.seq AS seq"
NEXT_SEQ = "MATCH (m:Meta {key: 'schema'}) SET m.seq = m.seq + 1 RETURN m.seq AS seq"
CREATE_EVENT_ON_NODE = (
    "MATCH (t:Node {id: $target}) CREATE (e:Event) SET e = $props CREATE (e)-[:ON]->(t) RETURN e.seq AS seq"
)
CREATE_EVENT_ON_SETTINGS = (
    "MATCH (t:Settings {key: 'settings'}) CREATE (e:Event) SET e = $props CREATE (e)-[:ON]->(t) RETURN e.seq AS seq"
)

# ---- the page (read only)
PAGE_CENTRE = "MATCH (n:Node:Goal {role: 'centre'}) RETURN n.id AS id, n.title AS title, labels(n) AS labels LIMIT 1"
PAGE_NODE = (
    "MATCH (n:Node {id: $id}) WHERE n.archived_at IS NULL RETURN n.id AS id, n.title AS title, labels(n) AS labels"
)
PAGE_PARENT = (
    "MATCH (n:Node {id: $id})-[r:SUPPORTS]->(p:Node) WHERE r.ended_at IS NULL AND p.archived_at IS NULL "
    "RETURN p.id AS id ORDER BY r.rank, r.id LIMIT 1"
)
PAGE_CHILDREN = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $id}) WHERE r.ended_at IS NULL AND r.position IS NOT NULL "
    "AND c.archived_at IS NULL RETURN c.id AS id, c.title AS title, labels(c) AS labels, r.reason AS reason, r.position AS position"
)

# ---- the day read: events first, one statement for the cells and the day's effective events
EFFECTIVE = "NOT EXISTS { MATCH (e)<-[:REVERSES]-(:Event) }"  # an event nothing reverses
# the outcome of the acknowledgement of `e` that nothing reverses (reversing an acknowledgement makes the done wait again)
ACK_OUTCOME = "head([(e)<-[:ACKNOWLEDGES]-(a:Event) WHERE NOT EXISTS { MATCH (a)<-[:REVERSES]-(:Event) } | a.outcome])"
DAY_CELLS = (
    "CALL () { MATCH (e:Event)-[:ON]->(x:Node) WHERE e.day = $day AND " + EFFECTIVE + " "
    "RETURN collect({id: x.id, eid: e.id, kind: e.kind, actor: e.actor, via: e.via, slot: e.time_slot, seq: e.seq, "
    "aside: e.op = 'edit_node' AND e.after_json CONTAINS '\"due_date\": null', "
    "ack: " + ACK_OUTCOME + "}) AS ev } "
    "MATCH (c:Node:Goal {role: 'centre'}) "
    "OPTIONAL MATCH (c)<-[r1:SUPPORTS]-(ring:Node) "
    "WHERE r1.ended_at IS NULL AND r1.position IS NOT NULL AND ring.archived_at IS NULL "
    "OPTIONAL MATCH (ring)<-[r2:SUPPORTS]-(ch:Node) "
    "WHERE r2.ended_at IS NULL AND r2.position IS NOT NULL AND ch.archived_at IS NULL "
    "RETURN ev, properties(c) AS centre, labels(c) AS centre_labels, "
    "collect({ring: ring.id, ring_position: r1.position, ring_rank: r1.rank, ring_props: properties(ring), "
    "ring_labels: labels(ring), child: ch.id, child_position: r2.position, child_rank: r2.rank, "
    "child_props: properties(ch), child_labels: labels(ch)}) AS rows"
)
# The 9x9 around another centre: `DAY_CELLS` with the centre named by `$centre` instead of the Goal whose role is centre.
DAY_CELLS_AROUND = DAY_CELLS.replace(
    "MATCH (c:Node:Goal {role: 'centre'}) ", "MATCH (c:Node {id: $centre}) WHERE c.archived_at IS NULL "
)
# Every agent's done that waits for acknowledgement, in the whole store, oldest first.
# Staged on purpose: the actor is the only filter on the scan, and the effectiveness and the acknowledgement are judged for the agent's
# events alone (26 ms on 50,000 events against 175 ms when the kind and both judgements shared one WHERE). The rows carry their kind:
# `ops/agent_work.py` keeps the dones, so the kind is not in the WHERE either.
AGENT_WORK_WAITING = (
    "MATCH (e:Event) WHERE e.actor STARTS WITH 'agent:' WITH e WHERE " + EFFECTIVE + " AND " + ACK_OUTCOME + " IS NULL "
    "MATCH (e)-[:ON]->(x:Node) WHERE x.archived_at IS NULL "
    "RETURN e.id AS event_id, e.kind AS kind, x.id AS node_id, x.title AS title, labels(x) AS labels, e.actor AS actor, "
    "e.day AS day, e.at AS at, e.evidence AS evidence, e.note AS note, e.seq AS seq ORDER BY e.seq"
)
# The role Habits (weekly review, monthly revision), whether or not they hold a position (finding 6).
ROLE_HABITS = (
    "MATCH (h:Node:Habit) WHERE h.role IS NOT NULL AND h.archived_at IS NULL RETURN h.id AS id, properties(h) AS props"
)
LIVE_EDGES = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node) "
    "WHERE r.ended_at IS NULL AND coalesce(r.waiting, false) = false AND c.archived_at IS NULL AND p.archived_at IS NULL "
    "RETURN c.id AS child, p.id AS parent, labels(c) AS child_labels, c.live AS child_live"
)
QUEST_STEPS = (
    "MATCH (s:Node)-[r:STEP_OF]->(q:Node) "
    "WHERE q.id IN $ids AND r.ended_at IS NULL AND r.pos IS NOT NULL AND s.archived_at IS NULL "
    "RETURN q.id AS quest, s.id AS step, s.title AS title, r.pos AS pos ORDER BY q.id, r.pos"
)
RESOLVED_BEFORE = (
    "MATCH (e:Event)-[:ON]->(s:Node) WHERE s.id IN $ids AND e.day < $day AND "
    + EFFECTIVE
    + " RETURN s.id AS id, e.kind AS kind, e.actor AS actor, "
    + ACK_OUTCOME
    + " AS ack"
)
# The same without the day: a range on `e.day` inside a transaction that has already written leaves the index (17 ms against
# 1 ms), so `ops/day.py` keeps the rows before the day itself. `RESOLVED_BEFORE` stays for the day roll.
RESOLVED_ON_STEPS = (
    "MATCH (e:Event)-[:ON]->(s:Node) WHERE s.id IN $ids AND "
    + EFFECTIVE
    + " RETURN s.id AS id, e.kind AS kind, e.actor AS actor, e.day AS day, "
    + ACK_OUTCOME
    + " AS ack"
)

# ---- recording and undo
NODE_BY_ID = "MATCH (n:Node {id: $id}) RETURN labels(n) AS labels, properties(n) AS props"
ID_TAKEN = "MATCH (n) WHERE n.id = $id RETURN n.id AS id LIMIT 1"  # every label, not only `Node`
EVENT_BY_KEY = (
    "MATCH (e:Event {idempotency_key: $key}) "
    "RETURN e.id AS id, e.seq AS seq, e.kind AS kind, e.op AS op, e.actor AS actor, e.after_json AS after_json, e.day AS day"
)
EVENT_FOR_UNDO = (
    "MATCH (e:Event {id: $id}) "
    "RETURN e.id AS id, e.kind AS kind, e.actor AS actor, head([(e)-[:ON]->(n:Node) | n.id]) AS node_id, "
    "head([(u:Event)-[:REVERSES]->(e) | u.id]) AS reversed_by"
)
SET_DELIVERED_AT = "MATCH (n:Node {id: $id}) SET n.delivered_at = $at RETURN count(n) AS n"
REMOVE_DELIVERED_AT = "MATCH (n:Node {id: $id}) REMOVE n.delivered_at RETURN count(n) AS n"
STEP_QUEST = (
    "MATCH (s:Node {id: $id})-[r:STEP_OF]->(q:Node) WHERE r.ended_at IS NULL AND q.archived_at IS NULL "
    "RETURN q.id AS quest LIMIT 1"
)
DAY_EVENTS_OF = (
    "MATCH (e:Event)-[:ON]->(x:Node) WHERE x.id IN $ids AND e.day = $day AND " + EFFECTIVE + " "
    "RETURN x.id AS id, e.id AS eid, e.kind AS kind, e.actor AS actor, e.via AS via, e.time_slot AS slot, e.seq AS seq, "
    + ACK_OUTCOME
    + " AS ack"
)

# ---- the morning lines
REFLECTION_ON_DAY = "MATCH (e:Event {kind: 'reflection'}) WHERE e.about_day = $day RETURN e.id AS id LIMIT 1"
REFLECTIONS_BETWEEN = (
    "MATCH (e:Event {kind: 'reflection'}) WHERE e.about_day >= $from_day AND e.about_day <= $to_day "
    "RETURN e.id AS id, e.seq AS seq, e.about_day AS about_day, e.after_json AS after_json ORDER BY e.seq"
)

# ---- the day roll
ROLL_GET = "MATCH (m:Meta {key: 'schema'}) RETURN m.rolled_through AS rolled"
ROLL_SET = "MATCH (m:Meta {key: 'schema'}) SET m.rolled_through = $day RETURN count(m) AS n"
ROLL_POSITIONED_STEPS = (
    "MATCH (s:Node:Step)-[r:SUPPORTS]->(p:Node) "
    "WHERE r.ended_at IS NULL AND r.position IS NOT NULL AND s.archived_at IS NULL "
    "RETURN s.id AS id, p.id AS parent, properties(r) AS link ORDER BY p.id, r.position, s.id"
)
SUCCESSORS_OF = (
    "MATCH (n:Node)-[f:FOLLOWS]->(:Node {id: $id}) WHERE f.ended_at IS NULL AND n.archived_at IS NULL "
    "RETURN n.id AS id, labels(n) AS labels, properties(n) AS props ORDER BY n.id"
)
LIVE_LINKS_BETWEEN = (
    "MATCH (c:Node {id: $child})-[r:SUPPORTS]->(p:Node {id: $parent}) WHERE r.ended_at IS NULL "
    "RETURN properties(r) AS link ORDER BY r.id"
)
UPDATE_SUPPORTS_BY_ID = "MATCH (a:Node)-[r:SUPPORTS {id: $id}]->(b:Node) SET r = $props RETURN count(r) AS n"
REMOVE_PLACEMENT_REASON = (
    "MATCH (n:Node {id: $id}) REMOVE n.placement_reason, n.placement_reason_source RETURN count(n) AS n"
)
WAITING_UNDER = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $parent}) "
    "WHERE r.ended_at IS NULL AND r.position IS NULL AND r.waiting = true AND c.archived_at IS NULL "
    "RETURN c.id AS id, properties(r) AS link"
)
LEFT_GRID_UNDER = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $parent}) "
    "WHERE r.ended_at IS NULL AND r.position IS NULL AND r.left_grid_on IS NOT NULL AND c.archived_at IS NULL "
    "RETURN c.id AS id, properties(r) AS link"
)
LEFT_GRID_LINKS_OF_STEP = (
    "MATCH (s:Node:Step {id: $id})-[r:SUPPORTS]->(p:Node) "
    "WHERE r.ended_at IS NULL AND r.position IS NULL AND r.left_grid_on IS NOT NULL "
    "RETURN p.id AS parent, properties(r) AS link ORDER BY r.id"
)
POSITION_TAKEN = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node {id: $parent}) "
    "WHERE r.ended_at IS NULL AND r.position = $position AND c.id <> $child RETURN count(r) AS n"
)
NODE_LINKS = {
    t: f"MATCH (a:Node)-[r:{t}]->(b:Node) WHERE a.id = $id OR b.id = $id "
    "RETURN a.id AS from_id, b.id AS to_id, properties(r) AS props ORDER BY r.id"
    for t in m.LINK_TYPES
}

# ---- readiness, acknowledging, the stacking rule and the invariant check
READINESS_SUPPORTERS = (
    "MATCH (c:Node)-[r:SUPPORTS]->(p:Node) WHERE p.id IN $ids AND r.ended_at IS NULL AND c.archived_at IS NULL "
    "RETURN p.id AS parent, properties(p) AS parent_props, c.id AS id, labels(c) AS labels, properties(c) AS props"
)  # the Steps of a Quest come from QUEST_STEPS: the comprehension that used to sit here cost 25 ms of 29
# No `e.kind IN [...]` in the next two WHEREs: any equality on the kind made the planner scan every Event (20 ms against 2 ms
# on 50,000); the callers read the kind of each row and ignore the ones that are neither a done nor a skipped.
READINESS_EVENTS = (
    "MATCH (e:Event)-[:ON]->(s:Node) WHERE s.id IN $ids AND "
    + EFFECTIVE
    + " RETURN s.id AS id, e.kind AS kind, e.actor AS actor, e.via AS via, e.seq AS seq, "
    + ACK_OUTCOME
    + " AS ack"
)
ACKNOWLEDGEMENT_OF = (
    "MATCH (a:Event)-[:ACKNOWLEDGES]->(d:Event {id: $id}) WHERE NOT EXISTS { MATCH (a)<-[:REVERSES]-(:Event) } "
    "RETURN a.id AS id LIMIT 1"
)
WAITING_AGENT_DONES_ON = (
    "MATCH (e:Event {kind: 'done'})-[:ON]->(s:Node {id: $id}) WHERE e.actor STARTS WITH 'agent:' AND "
    + EFFECTIVE
    + " AND "
    + ACK_OUTCOME
    + " IS NULL RETURN count(e) AS n"
)
EMPTY_REASON_LINKS_OF = (
    "MATCH (a:Node)-[r:SUPPORTS]->(b:Node) WHERE (a.id = $id OR b.id = $id) AND r.ended_at IS NULL "
    "AND r.reason IS NOT NULL AND trim(r.reason) = '' RETURN r.id AS id ORDER BY r.id"
)

# ---- the day header and the low-capacity day
# the days among $d0, $d1, $d2 that carry a low_capacity mark nothing reverses (the event is on Settings)
LOW_CAPACITY_DAYS = (
    "MATCH (e:Event {kind: 'low_capacity'}) WHERE (e.day = $d0 OR e.day = $d1 OR e.day = $d2) AND "
    + EFFECTIVE
    + " RETURN e.day AS day, e.id AS id"
)
LOW_CAPACITY_MARK_ON = (
    "MATCH (e:Event {kind: 'low_capacity'}) WHERE e.day = $day AND "
    + EFFECTIVE
    + " RETURN e.id AS id, e.seq AS seq ORDER BY e.seq DESC"
)
# the person's effective dones of two days (a Done yesterday carries yesterday's day): the quiet-day rule and the strip
# The kind and the actor are NOT in the WHERE: on a store of 50,000 events any equality on either one made the planner
# leave the `day` and `seq` index and scan every Event (105 ms against 1 ms); the caller keeps the person's dones.
# One day per statement: an OR of two days also left the index (91 ms against 1 ms for one day).
PERSON_DONES_OF_DAY = (
    "MATCH (e:Event)-[:ON]->(x:Node) WHERE e.day = $day AND "
    + EFFECTIVE
    + " RETURN e.day AS day, x.id AS id, e.kind AS kind, e.actor AS actor"
)
MARKED_THROUGH_AI = (
    "MATCH (e:Event)-[:ON]->(x:Node) "
    "WHERE e.via STARTS WITH 'ai:' AND e.seq > $seen AND " + EFFECTIVE + " "
    "RETURN e.id AS event_id, x.id AS node_id, e.via AS via, e.at AS at, e.seq AS seq, e.kind AS kind, "
    "e.actor AS actor ORDER BY e.seq"
)
KEPT_NOTES = (
    "MATCH (n:Note) WHERE NOT (n)-[:ANSWERS]->() AND n.archived_at IS NULL AND n.let_go_at IS NULL "
    "RETURN n.id AS id, n.title AS title ORDER BY n.title, n.id"
)
PROPOSALS_WAITING = "MATCH (p:Proposal) WHERE p.status = 'waiting' RETURN count(p) AS n"

# ---- backup, restore check and export
COUNT_NODES = "MATCH (n:Node) RETURN count(n) AS n"
COUNT_LINKS = {t: f"MATCH ()-[r:{t}]->() RETURN count(r) AS n" for t in m.LINK_TYPES}
COUNT_EVENTS = "MATCH (e:Event) RETURN count(e) AS n"
SHOW_CONSTRAINTS = "SHOW CONSTRAINTS"
META_VERSION_AND_SEQ = "MATCH (m:Meta {key: 'schema'}) RETURN m.version AS version, m.seq AS seq"
EXPORT_EVENTS_PAGE = (
    "MATCH (e:Event) WHERE e.seq > $after AND e.seq <= $top RETURN properties(e) AS props ORDER BY e.seq LIMIT $limit"
)
ALL_PROPOSALS = "MATCH (p:Proposal) RETURN properties(p) AS props"


# ---- one file per family: the statements of every sibling module are loaded here
# Two slices must never edit the same file, so a new slice ADDS `queries/<family>_<slice>.py` and never edits this one.
# Every sibling `*.py` whose name does not start with an underscore is imported (sorted by name) and each statement
# (an uppercase name bound to a str, or to a non-empty dict of str to str) is re-exported here. A bad value or a name
# that is already taken, here or in another family file, refuses the import and names the statement and the files.
def _load_family_files() -> None:
    import importlib
    import pathlib

    def is_statement(value: object) -> bool:
        if isinstance(value, str):
            return True
        return (
            isinstance(value, dict)
            and bool(value)
            and all(isinstance(k, str) and isinstance(v, str) for k, v in value.items())
        )

    here = globals()
    owner = {name: "__init__" for name in here if name.isupper()}
    stems = sorted({p.stem for folder in __path__ for p in pathlib.Path(folder).glob("*.py")} - {"__init__"})
    for stem in stems:
        if stem.startswith("_"):
            continue
        module = importlib.import_module(f".{stem}", __name__)
        for name, value in list(vars(module).items()):
            if not name.isupper():
                continue
            if not is_statement(value):
                raise ImportError(
                    f"queries/{stem}.py: {name} is not a statement (a str, or a non-empty dict of str to str)"
                )
            if name in owner:
                raise ImportError(f"statement {name} is defined twice: in {owner[name]} and in {stem}")
            owner[name] = stem
            here[name] = value


_load_family_files()
