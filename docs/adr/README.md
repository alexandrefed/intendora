# Architecture decision records

Short notes of technical decisions that are hard to reverse, so that an agent or a contributor reads them instead of deciding them again. Each has a Status, the Context, the Decision, its Consequences and what was Rejected, in under 60 lines.

| No. | Decision | Status |
|---|---|---|
| [0001](0001-cell-coordinates.md) | A cell is row and column of the 9x9 (`sq-<r>-<c>`); positions 1 to 8 map through `READING_INDEX` | Accepted 24 Nov 2026 |
| [0002](0002-the-features-plug-in.md) | The page grows by features that plug in, and the server by family files | Accepted 28 Nov 2026 |
| [0003](0003-page-events-between-features.md) | Features talk through named page events on `document`, and every event is answered | Accepted 28 Nov 2026, amended 29 Nov |
| [0004](0004-the-refusal-shape.md) | One refusal shape everywhere, and the refusal shows where the person acted | Accepted 24 Nov 2026, amended 28 and 29 Nov |
| [0005](0005-what-a-test-may-pin.md) | Tests check behaviour against the server or the script; only the sign-in golden pins a list | Accepted 29 Nov 2026 |
| [0006](0006-one-way-and-two-way-doors.md) | Changes are sorted into two-way and one-way doors; only one-way doors wait for a deep review | Accepted 28 Nov 2026 |
| [0007](0007-relate-store-format-is-one-way.md) | The store moved to relate-db 1.5.0's format; going back means restoring the backup made before | Accepted 1 Dec 2026 |
| [0008](0008-json-text-only-for-records-and-obstacles-are-nodes.md) | JSON text is only for records; the obstacle plans become nodes | Accepted 3 Dec 2026 |
| [0009](0009-what-comes-next-is-a-follows-link.md) | What comes next is a FOLLOWS link in the graph, with the person's reason, and not a node property | Accepted 9 Dec 2026 |
| [0010](0010-relate-1-6-0-is-another-one-way-door.md) | Relate 1.6.0 rewrites a store once on its first writable open, and 1.5.0 cannot open it after; going back means restoring the backup made before | Proposed 12 Dec 2026 |

## When to add one

Add a record when a decision is hard to reverse, or when agents keep deciding it again (the same question comes up in two reviews or two briefs). Record a decision already taken, with where it was taken; a record is not the place to make a new one.

## How

- Number it after the last one, `NNNN-short-name.md`, and add its row above.
- A record is never rewritten to say something else. When a decision changes, add a new record and set the old one's Status to `Superseded by NNNN`.
- Words follow `docs/GLOSSARY.md`; rules that follow from a record go into `docs/coding-standards.md`.
