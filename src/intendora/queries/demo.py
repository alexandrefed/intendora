"""The Cypher of `intendora demo`: reading every record and link that carries dates, and writing the moved dates back.

The label, the key and the link type come from these fixed tables only, never from data; every value is a $parameter.
`SET x += $moved` writes only the properties named in the map, so one statement per record replaces one per property.
"""

_records = (("Node", "id"), ("Event", "id"), ("Meta", "key"), ("Settings", "key"))
_links = ("SUPPORTS", "REQUIRES", "BLOCKS", "STEP_OF", "FOLLOWS")

DEMO_RECORDS = {label: f"MATCH (n:{label}) RETURN n.{key} AS k, properties(n) AS p" for label, key in _records}
DEMO_MOVE_RECORD = {
    label: f"MATCH (n:{label} {{{key}: $k}}) SET n += $moved RETURN count(n) AS n" for label, key in _records
}
DEMO_LINKS = {
    link: f"MATCH (a:Node)-[r:{link}]->(b:Node) RETURN a.id AS a, b.id AS b, properties(r) AS p" for link in _links
}
DEMO_MOVE_LINK = {
    link: f"MATCH (a:Node {{id: $a}})-[r:{link}]->(b:Node {{id: $b}}) SET r += $moved RETURN count(r) AS n"
    for link in _links
}
DEMO_ANCHOR_DAY = "MATCH (m:Meta {key: 'schema'}) RETURN m.demo_anchor_day AS a"
DEMO_SET_ANCHOR_DAY = "MATCH (m:Meta {key: 'schema'}) SET m.demo_anchor_day = $d RETURN count(m) AS n"
