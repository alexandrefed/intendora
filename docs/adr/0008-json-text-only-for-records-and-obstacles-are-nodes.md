# ADR 0008: JSON text is for records, not for state; the obstacle plans become nodes

## Status

Superseded in part on 4 Dec 2026 by K1: every save is final at once; Keep is removed.

Accepted 3 Dec 2026, from the assessment of review finding 12. Built 3 Dec 2026 on `quality/obstacle-nodes`: the checks in `tests/service/test_obstacle_nodes.py` pass.

## Context

The store is a graph, yet 20 properties hold JSON text. Most are records that are never queried as a graph; two are the person's own structure: the centre Goal's `obstacles_json` (a list of "When ___, I will ___" plans) and `look_back_json` (a record of fixed keys). For a project that shows what a graph database does, structure the app reads as part of the grid should be nodes, links and plain properties.

## Decision

- A property may hold JSON text only for: a snapshot of the past (an event's `before_json` and `after_json`); a message awaiting a decision (a proposal's `payload_json`); an answer as typed whose shape depends on the question (a draft's `value_json`, `alts_json`, `suggestion_json`, `old_answers_json`); the bookkeeping of one setup run (`flags_json`, `history_json`, `named_goals_json`, `same_as_json`, `derived_flags_json`, `flag_history_json`, `missing_json`); and the order of a round trip (a guide item's `order_json`, `when_json`). A research reference's `sources_json` stays text until it is touched.
- State the app reads as part of the grid is nodes, links and plain properties.
- Each obstacle plan becomes one node: `(:Obstacle {id, when_words, i_will_words, position})-[:OBSTACLE_OF]->(:Goal)`. It carries the person's words exactly. It is not a `Node`, so it is never a square, a count or a grid cell.
- Keep writes the nodes (the plans of question 3.7, in item order); the day header's `obstacle_plans` is read from them; the grid file's `obstacles` is exported from and imported into them.
- The privacy rule is unchanged and now named by label: an Obstacle node and its words reach the person's page and nobody else, whatever `ai_reads_why` says. No connector tool, no `/api` read as an agent, no paste prompt and no command-line read as an agent returns one.
- The store moves from schema 3 to 4 in `schema.MIGRATIONS`. The migration reads each goal's `obstacles_json`, creates the nodes and clears the property; it creates nothing for a goal that already has Obstacle nodes, and a text that does not parse is left in place and logged on `intendora.errors` with the goal and the field. The backup before a migration is taken first, as for every migration. This is a one-way door (ADR 0006).
- `look_back_json` stays as it is: it is a fixed-key record the graph does not need.

## Consequences

- About eight source files change (`model.py`, `ops/keep.py`, `ops/nodes.py`, `ops/header.py`, `view.py`, `web/middleware.py`, `gridfile.py`, the queries) and the tests that name `obstacles_json`. The old name stays in `view.ALWAYS_REMOVED` until a read of an older store is impossible.
- Opening a store written before the conversion migrates it; going back means restoring the backup, as in ADR 0007.
- A new JSON text property needs a line in this record saying which of the five kinds it is.

## Rejected

- **Converting every `*_json` property.** Snapshots, messages and typed answers would lose what they are for: a faithful copy of one moment.
- **Flattening `look_back_json` now.** It makes the data tidier and the graph no richer, and the privacy list would need another pass days before the filing.
- **Keeping the plans as text and saying why.** The plans are the one structure a person sees in their grid and a judge can see in the graph; this is the cheapest conversion that shows it.
