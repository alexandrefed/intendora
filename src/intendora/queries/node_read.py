"""Statements of step 7b: reading a node and the title of what a link leaves from."""

LINK_FROM_TITLE = "MATCH (a:Node)-[r {id: $id}]->(b:Node) RETURN a.title AS title LIMIT 1"
