"""The guide graph's Cypher. Parameters only; the labels sit outside `:Node`."""

from intendora import model as m

GUIDE_CONSTRAINTS = {
    "there_is_one_guide": "CREATE CONSTRAINT there_is_one_guide IF NOT EXISTS FOR (g:Guide) REQUIRE g.key IS UNIQUE",
    "a_guide_part_has_one_key": "CREATE CONSTRAINT a_guide_part_has_one_key IF NOT EXISTS FOR (p:GuidePart) REQUIRE p.key IS UNIQUE",
    "a_guide_question_has_one_key": "CREATE CONSTRAINT a_guide_question_has_one_key IF NOT EXISTS FOR (q:GuideQuestion) REQUIRE q.key IS UNIQUE",
    "a_guide_moment_has_one_key": "CREATE CONSTRAINT a_guide_moment_has_one_key IF NOT EXISTS FOR (m:GuideMoment) REQUIRE m.key IS UNIQUE",
    "a_guide_method_has_one_key": "CREATE CONSTRAINT a_guide_method_has_one_key IF NOT EXISTS FOR (m:GuideMethod) REQUIRE m.key IS UNIQUE",
    "a_starting_point_has_one_key": "CREATE CONSTRAINT a_starting_point_has_one_key IF NOT EXISTS FOR (s:StartingPoint) REQUIRE s.key IS UNIQUE",
    "a_path_has_one_key": "CREATE CONSTRAINT a_path_has_one_key IF NOT EXISTS FOR (p:Path) REQUIRE p.key IS UNIQUE",
}

GUIDE_EXISTS = "MATCH (g:Guide {key: 'guide'}) RETURN g.version AS version, g.seed_sha256 AS seed_sha256"
GUIDE_CREATE = "CREATE (g:Guide) SET g = $props RETURN g.key AS key"

GUIDE_CREATE_BY_LABEL = {
    label: f"UNWIND $rows AS r CREATE (n:{label}) SET n = r"
    for label in ("GuidePart", "GuideQuestion", "GuideMoment", "GuideMethod", "StartingPoint", "Path")
}

# one statement per (from label, edge, to label); every edge row is {a, b, props}
GUIDE_CREATE_EDGE = {
    f"{a}.{edge}.{b}": f"UNWIND $rows AS r MATCH (x:{a} {{key: r.a}}), (y:{b} {{key: r.b}}) CREATE (x)-[e:{edge}]->(y) SET e = r.props"
    for a, edge, b in (
        ("Guide", "HAS_PART", "GuidePart"),
        ("Guide", "HAS_MOMENT", "GuideMoment"),
        ("GuidePart", "ASKS", "GuideQuestion"),
        ("GuidePart", "NEEDS", "GuidePart"),
        ("GuideMoment", "OFFERS", "GuidePart"),
        ("Path", "FROM", "StartingPoint"),
        ("Path", "STARTS", "GuideQuestion"),
        ("Path", "ADDS", "GuideQuestion"),
        ("Path", "LEAVES_OUT", "GuideQuestion"),
        ("Path", "USES", "GuideMethod"),
        ("StartingPoint", "USES", "GuideMethod"),
        ("GuideQuestion", "USES", "GuideMethod"),
    )
}

GUIDE_PROPS = "MATCH (g:Guide {key: 'guide'}) RETURN properties(g) AS props"
GUIDE_ALL_OF = {
    label: f"MATCH (n:{label}) RETURN properties(n) AS props"
    for label in ("GuidePart", "GuideQuestion", "GuideMoment", "GuideMethod", "StartingPoint", "Path")
}
GUIDE_HAS_PART_ORDER = "MATCH (:Guide)-[r:HAS_PART]->(p:GuidePart) RETURN p.key AS key, r.order AS ord"
GUIDE_HAS_MOMENT_ORDER = "MATCH (:Guide)-[r:HAS_MOMENT]->(m:GuideMoment) RETURN m.key AS key, r.order AS ord"
GUIDE_ASKS_ORDER = "MATCH (p:GuidePart)-[r:ASKS]->(q:GuideQuestion) RETURN p.key AS part, q.key AS key, r.order AS ord"

GUIDE_SET_QUESTION_FIELD = "MATCH (q:GuideQuestion {key: $key}) SET q += $props RETURN q.key AS key"
GUIDE_SET_PART_FIELD = "MATCH (p:GuidePart {key: $key}) SET p += $props RETURN p.key AS key"
GUIDE_STAMP = (
    "MATCH (g:Guide {key: 'guide'}) RETURN g.version AS version, g.seed_sha256 AS sha, toString(g.edited_at) AS edited"
)
GUIDE_TOUCH = "MATCH (g:Guide {key: 'guide'}) SET g.edited_at = $at RETURN g.key AS key"

# the checks the start runs
GUIDE_METHODS_WITHOUT_USE = "MATCH (m:GuideMethod) WHERE NOT ()-[:USES]->(m) RETURN m.key AS key"
GUIDE_PATHS = "MATCH (p:Path) RETURN p.key AS key, p.name AS name ORDER BY p.pos"
GUIDE_PATHS_WITHOUT_STARTING_POINT = "MATCH (p:Path) WHERE NOT (p)-[:FROM]->(:StartingPoint) RETURN p.key AS key"
GUIDE_EDGE_COUNT = {
    edge: f"MATCH ()-[r:{edge}]->() RETURN count(r) AS n"
    for edge in (
        "HAS_PART",
        "ASKS",
        "NEEDS",
        "OFFERS",
        "HAS_MOMENT",
        "FROM",
        "STARTS",
        "ADDS",
        "LEAVES_OUT",
        "USES",
    )
}
GUIDE_NODE_COUNT = {
    label: f"MATCH (n:{label}) RETURN count(n) AS n"
    for label in ("GuidePart", "GuideQuestion", "GuideMoment", "GuideMethod", "StartingPoint", "Path")
}

GUIDE_EVENT = "MATCH (t:Guide {key: 'guide'}) CREATE (e:Event) SET e = $props CREATE (e)-[:ON]->(t) RETURN e.seq AS seq"
GUIDE_QUESTIONS_NOT_ASKED = (
    "MATCH (q:GuideQuestion) WHERE q.slot <> 'capture' AND NOT (:GuidePart)-[:ASKS]->(q) RETURN q.key AS key"
)

# ---- the person's setup: a node the setup saved (it carries `said`, the person's first words) means a setup has started
GUIDE_DROP = {
    label: f"MATCH (n:{label}) DETACH DELETE n RETURN count(n) AS n"
    for label in ("Guide", "GuidePart", "GuideQuestion", "GuideMoment", "GuideMethod", "StartingPoint", "Path")
}
SETUP_GOING_ON = "MATCH (n) WHERE n.said IS NOT NULL OR n.path IS NOT NULL RETURN count(n) AS n"  # a node the setup saved, or the settings once they hold the path
FIRST_SAVED_DAY = (
    "MATCH (n) WHERE (n:Goal OR n:Milestone OR n:Quest OR n:Step OR n:Habit) AND n.created_at IS NOT NULL "
    "RETURN min(substring(toString(n.created_at), 0, 10)) AS day"
)  # the day the first thing of the person's was saved: the main goal or anything under it
GUIDE_HAND_EDITS = "MATCH (e:Event {kind: 'guide_edited'}) WHERE e.actor <> 'system' RETURN count(e) AS n"

# ---- what the setup reads: every typed node and the links that join them
SETUP_NODES = f"MATCH (n) WHERE any(l IN labels(n) WHERE l IN {list(m.NODE_TYPES)}) RETURN labels(n) AS labels, properties(n) AS props"
SETUP_LINKS = (
    "MATCH (a)-[r:SUPPORTS]->(b) WHERE r.ended_at IS NULL "
    "RETURN a.id AS from_id, b.id AS to_id, type(r) AS type, properties(r) AS props"
)

# ---- what a part needs and is about: its moment, the goals it is run for, and the parts it needs (its NEEDS links)
PART_FACTS = """
MATCH (p:GuidePart)
OPTIONAL MATCH (p)-[:NEEDS]->(d:GuidePart)
RETURN p.key AS part, p.scope AS scope, p.scope_is AS scope_is, p.trigger AS trigger, p.needs_exists AS exists, collect(d.key) AS needs
"""

# ---- what the setup still asks: one row for every question of the guide whose field is empty on a node it is about
# $goal: the goal a part about a goal is run for (null: every goal); $first: the goal the first block is for; $month and $done_on:
# this month and the first sitting's day. A question's nodes come from its `entity`, its field is `fills_field`, on the node or its live link.
OPEN_QUESTIONS = """
MATCH (p:GuidePart)-[a:ASKS]->(q:GuideQuestion)
WHERE q.fills_field IS NOT NULL AND (q.part = p.key OR NOT EXISTS { MATCH (:GuideQuestion {part: p.key}) })
OPTIONAL MATCH (cg:Goal {role: 'centre'})
WITH p, a, q, cg, CASE WHEN p.scope = 'live_goal' THEN $goal END AS goal, CASE WHEN p.scope = 'live_goal' THEN $goal ELSE cg.id END AS own
OPTIONAL MATCH (gn:Goal {id: goal})
OPTIONAL MATCH (n:$(coalesce(q.fills_type, 'NoNode'))) WHERE CASE  // a label scan of the question's own type, not a test of every node
    WHEN q.fills_type = 'Note' THEN EXISTS { (n)-[:ANSWERS]->(q) }
    WHEN q.for_each STARTS WITH 'parked' THEN n.role = 'later'
    WHEN q.entity = 'centre' THEN n.role = 'centre'
    WHEN q.entity = 'related_goal' THEN n.role = 'pillar' AND (q.fills_field <> 'reason' OR size([(n)-[f:FOLLOWS]->(:Node) WHERE f.ended_at IS NULL | f]) = 0)  // a pillar that waits behind its predecessor is placed: no reason to the main goal is asked
    WHEN q.entity = 'settings' THEN true
    WHEN q.entity = 'habit' THEN n.role IS NULL AND (goal IS NULL OR (n)-[:SUPPORTS]->(:Goal {id: goal}))
    ELSE (own IS NULL OR (n)-[:SUPPORTS]->(:Goal {id: own}) OR (q.entity = 'step' AND (n)-[:SUPPORTS]->(:Milestone)-[:SUPPORTS]->(:Goal {id: own})))
      AND (p.moment = 'first_sitting' OR q.entity <> 'milestone' OR substring(coalesce(toString(n.created_at), ''), 0, 10) > $done_on)
  END
OPTIONAL MATCH (n)-[l:SUPPORTS]->() WHERE l.ended_at IS NULL
OPTIONAL MATCH (st:Settings {key: 'settings'})
WITH p, a, q, cg, goal, n, l, st,
     coalesce(n[q.fills_field], l[q.fills_field], CASE WHEN q.fills_field = 'obstacles' AND EXISTS { (:Obstacle)-[:OBSTACLE_OF]->(n) } THEN true END) AS v,
     CASE WHEN n IS NOT NULL THEN n[q.when_field] ELSE gn[q.when_field] END AS w
WHERE CASE WHEN cg IS NOT NULL AND cg.title <> $no_goal THEN NOT EXISTS { MATCH (:Path)-[:ADDS]->(q) }  // a path's own questions and omissions hold while no goal exists
    ELSE NOT EXISTS { MATCH (:Path {key: st.path})-[:LEAVES_OUT]->(q) }
      AND (NOT EXISTS { MATCH (:Path)-[:ADDS]->(q) } OR EXISTS { MATCH (:Path {key: st.path})-[:ADDS]->(q) }) END
  AND (q.when_field IS NULL OR coalesce(toString(w), CASE q.when_value WHEN 'false' THEN 'false' ELSE '' END) = q.when_value)
  AND (q.when_set IS NULL OR w IS NOT NULL)  // a question that waits for a value the node has been given (the pillar's kind)
  AND CASE WHEN q.when_exists IS NULL THEN true ELSE EXISTS { MATCH (h:Habit) WHERE h.role IS NULL AND (goal IS NULL OR (h)-[:SUPPORTS]->(:Goal {id: goal})) } END  // CASE, so the Habit scan runs only for the questions that ask for it
  AND CASE
    WHEN q.fills_field = 'title' THEN n IS NULL
    WHEN q.fills_via IS NOT NULL THEN NOT EXISTS { MATCH (:Habit {role: q.fills_via}) } AND NOT (q.fills_field IN coalesce(st.not_yet_known, []))
    ELSE n IS NOT NULL AND (
      ((v IS NULL OR v = '' OR v = [] OR (q.fills_field = 'reason' AND v = 'Not yet known')) AND NOT (q.fills_field IN coalesce(n.not_yet_known, []) AND NOT coalesce(q.real = true OR q.real = st.path, false)))
      OR (q.refresh = 'month' AND substring(coalesce(toString(v), ''), 0, 7) < $month))
  END
RETURN p.key AS part, p.scope AS scope, q.key AS question, coalesce(n.id, n.key) AS target, q.fills_field AS field,
       q.required AND NOT coalesce(n[q.required_unless], false) AS required
ORDER BY a.order, coalesce(l.rank, 99), coalesce(n.id, n.key)
"""
# The same for a goal other than the first: only the parts about a goal depend on which goal it is, so only those are read again.
OPEN_QUESTIONS_ABOUT_A_GOAL = OPEN_QUESTIONS.replace(
    "WHERE q.fills_field IS NOT NULL AND (", "WHERE q.fills_field IS NOT NULL AND p.scope = 'live_goal' AND (", 1
)
assert OPEN_QUESTIONS_ABOUT_A_GOAL != OPEN_QUESTIONS
