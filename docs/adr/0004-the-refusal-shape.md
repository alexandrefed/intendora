# ADR 0004: One refusal shape everywhere, and the refusal shows where the person acted

## Status

The shape was accepted on 24 Nov 2026 in the architecture (section 8.1, "Rules every operation follows"). The page's `write()` carrying `code` and `rule` beside `message` was added in step 10. Where a refusal shows was settled by the review of step 7 on 28 Nov 2026 (finding 8), and that it is never silent by the walk of the monthly revision on 29 Nov 2026 (finding 1). In force.

## Context

The same operations are reached through three doors: the web page, the command line and the AI connector. If each door reported failures its own way, the same rule would read differently in each, and a page could not tell a refusal from a lost connection.

Two faults showed what happens on the page when the shape is right but the display is not: in step 7 a refusal's words appeared in a pill at the top of the screen while the panel that sent the write stayed open at the bottom; on 29 Nov the monthly revision's `Done` was refused and the screen stayed open with no word at all.

## Decision

Every refused write, in every door, answers:

```json
{"ok": false, "error": {"code": "refused", "rule": "one_node_per_position_under_a_parent", "message": "This position is already used under this Goal. Choose another position.", "field": "position", "fix": "Choose a free position, or swap with the square there.", "nothing_written": true}}
```

- `code` is one of `invalid` (HTTP 422), `refused` (409), `not_found` (404), `conflict` (409), `unavailable` (503) and `internal` (500); the command line maps them to its exit codes; the connector returns the same JSON as the tool's error text. It is built in one place, `src/intendora/ops/result.py`.
- `rule` is a plain-English snake_case sentence (`a_link_needs_a_reason`); `message` is plain words, using the product's own wording where it exists.
- A refusal writes nothing, and says so.
- On the page, `write()` in `src/intendora/web/static/js/api.js` turns every failure into `{ok: false, message}`, with `code` and `rule` when the server sent them and `offline: true` when the server could not be reached.
- The page shows `message` inside the panel or sheet that sent the write, above its keys, and leaves that screen as it was. The pill at the top of the screen is only for a lost connection or when no panel is open.
- A refusal is never silent: a screen that sends a write shows the words of its refusal.

## Consequences

- Tests check refusals by `rule`, not by the words, so wording can change without rewriting tests.
- A feature never parses HTTP statuses itself; it reads `ok`, `message`, `code` and `rule`.
- When the page offers a key the server would refuse, that is a fault of the page (it should not offer it), not only of the message: a menu row carries `when(header)` for that reason.

## Rejected

- **The HTTP status alone.** It cannot say which rule refused or how to fix it.
- **A stack trace or exception text on screen.** It is internal text (`docs/coding-standards.md`, rule 3.3).
- **One global error banner for every refusal.** It shows the words far from where the person acted.
