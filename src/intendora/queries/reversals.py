"""The Cypher of reversals: one file per subject (folded from step10_10e1, step10_10d, step15_15d1).

Each block below keeps the words of the file it came from; no statement changed.
"""

# ---- Statements: an event with what it changed, and the events of the days after one.
_COLUMNS = (
    "e.id AS id, e.seq AS seq, e.kind AS kind, e.op AS op, e.actor AS actor, e.day AS day, e.link_id AS link_id, "
    "e.before_json AS before_json, e.after_json AS after_json, "
    "head([(e)-[:ON]->(n:Node) | n.id]) AS node_id, head([(u:Event)-[:REVERSES]->(e) | u.id]) AS reversed_by"
)
EVENT_FOR_REVERSAL = f"MATCH (e:Event {{id: $id}}) RETURN {_COLUMNS}"
EVENTS_AFTER_DAY = f"MATCH (e:Event) WHERE e.day > $day RETURN {_COLUMNS} ORDER BY e.seq DESC"
DELETE_EVENTS_AFTER_DAY = "MATCH (e:Event) WHERE e.day > $day DETACH DELETE e RETURN count(e) AS n"

# ---- Statements: undoing a decision on a proposal puts the proposal back as it waited.
PROPOSAL_WAITS_AGAIN = (
    "MATCH (p:Proposal {id: $id}) REMOVE p.result_id, p.reason, p.reason_source, p.decided_at, p.decision_reason "
    "SET p.status = 'waiting' RETURN p.id AS id"
)
EVENT_RECORD = (
    "MATCH (e:Event {id: $id}) RETURN e.kind AS kind, e.before_json AS before_json, e.after_json AS after_json"
)


# ---- Statements: what `reverse_event` needs to know about an event to take back an answer to a passed date or a research Step.
EVENT_FOR_UNDO_OF_ANSWER = (
    "MATCH (e:Event {id: $id}) "
    "RETURN e.id AS id, e.kind AS kind, e.op AS op, e.before_json AS before_json, e.actor AS actor, "
    "head([(e)-[:ON]->(n:Node) | n.id]) AS node_id, "
    "head([(u:Event)-[:REVERSES]->(e) | u.id]) AS reversed_by"
)

# the answers given to a node's date question, with whether an undo took each back: "answered for this date" is read from these, never from `date_question_for` (that means "asked")
DATE_ANSWERS_OF_NODE = (
    "MATCH (e:Event {op: 'answer_date_question'})-[:ON]->(n:Node {id: $id}) "
    "RETURN e.after_json AS after_json, head([(u:Event)-[:REVERSES]->(e) | u.id]) AS reversed_by"
)
