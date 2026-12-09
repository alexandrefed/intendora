# ADR 0009: What comes next is a FOLLOWS link in the graph

## Status

Accepted 9 Dec 2026, from the owner's ruling of that day.

## Context

What comes next after a reached Goal or Milestone was a property, `predecessor_id`, on the waiting node. The graph did not show the chain, and the person's reason for it lived in a second property. A store that is meant to show what a graph database does should hold the chain as a relationship.

## Decision

- The next node has a relationship `(next)-[:FOLLOWS]->(the node it follows)`, in the same direction as `SUPPORTS` (child to parent). It stores `id`, `after_id`, `follower_id`, `reason`, `reason_source`, `created_at` and `created_by`.
- An ended link is kept, never deleted: it sets `ended_at` and renames `after_id` and `follower_id` to `after_id_was` and `follower_id_was`, so the store's rules only see live links.
- The store holds three rules: `a_node_has_one_successor` (`after_id` is unique), `a_node_follows_one_node` (`follower_id` is unique) and `what_comes_next_needs_a_reason`. The operation-level refusal keeps its name, `one_successor_per_node`.
- Every link carries a reason: the person's words when they gave them, else the file's or the setup's placement reason, else an empty reason with the source `not_asked`.
- `FOLLOWS` is in `model.LINK_TYPES` but not in the managed links, so the generic link operations never touch it; only `src/intendora/ops/follows.py` writes it. It stays live after the follower takes the square: it is the record of the chain.
- `predecessor_id` is no longer stored. It stays the word a grid file, a setup save and the event records use, so the file format and History do not change.
- The store moves from schema 6 to 7 in `schema.MIGRATIONS`: each `predecessor_id` becomes a link, an archived node's link is ended, and no events are written.

## Consequences

- This is a one-way door (ADR 0006): a store opened by this version is refused by the one before it, and the way back is the backup taken before the migration (ADR 0007's pattern).
- While a follower waits, its reason is held twice (`placement_reason` on the node and the link), and every write that changes one changes the other. Removing `placement_reason` in favour of the link is left for later.
- Steps that follow a Step keep working through the same link; no link joins a Milestone's planned steps, whose order stays `SUPPORTS.position`.

## Rejected

- A mirror property `predecessor_id` for one release: two truths, and the app would still not use the link.
- A `FOLLOWS` entry in a grid file's `links[]`: the file format does not change.
- Links between a Milestone's planned steps: their order is already `SUPPORTS.position`.
