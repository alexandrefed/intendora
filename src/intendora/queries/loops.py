"""What the layer looks at before a SUPPORTS link is written: no live chain that leads back to it."""

LIVE_WAY_UP = (  # a live way up from the would-be child's parent to the would-be child: the new link would close a loop
    "MATCH path = (p:Node {id: $parent})-[:SUPPORTS*1..16]->(c:Node {id: $child}) "
    "WHERE all(r IN relationships(path) WHERE r.ended_at IS NULL) RETURN count(path) AS n"
)
