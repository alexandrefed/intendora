# ADR 0003: Features talk through named page events on `document`, and every event is answered

## Status

Accepted 28 Nov 2026 with the features contract (page events are dispatched on `document` and listened for on `document`). The second half, that every event sent has a listener and a check proves it, was added on 29 Nov 2026 after the walk of acknowledge, confirm and undo. In force; the check runs report-only until it is made blocking.

## Context

Features are separate files (ADR 0002) and may not import each other's code to open each other's screens. When one feature needs another's screen (a menu row whose screen another feature owns, the panel's `Break this pillar down`), it needs a way to ask that does not couple the two files.

On 29 Nov a walk found the confirmation receipt's `Undo` dead: `features/50-confirm.js` sends `undo-confirmation` and nothing listens, so a person who confirms by mistake cannot take it back from the receipt. A scan of the page the same day found a second event with no listener, `intendora:idea-placed`, sent when an idea set aside was placed; it was dead code, since the write's own answer already paints the placed square and the grid is drawn fresh when the person returns to it, so the dispatch was removed and no listener was needed.

## Decision

- A feature asks another for something by dispatching a `CustomEvent` on `document`, and the feature that answers listens on `document`. An event fired on a key with `bubbles: true` reaches `document` and counts.
- The events in use, with their `detail`: `intendora:menu` `{item}` (a menu row whose screen another feature owns), `intendora:group-middle` `{parent_id}` (opens grouping under a new middle Goal), `intendora:break-down` `{node_id}` (the panel's `Break this pillar down` opens the block part for that goal), `intendora:first-day`, `intendora:place-idea` `{key, words}`.
- A new event is added to the features contract (`docs/coding-standards.md`, section 1) with its name and detail, in the same piece of work as its listener.
- Every event a file under `src/intendora/web/static/` sends has an `addEventListener` for that name somewhere under `static/`. A unit test reads the files and fails naming the event and the file that sends it.

## Consequences

- A feature can be removed or replaced without editing the ones that ask it for something; an unanswered ask is caught by the test, not by a person tapping a dead key.
- Event names are part of the page's interface: renaming files never renames an event.
- The faults found on 29 Nov are fixed in the page, not by deleting the check: `undo-confirmation` has its listener, and `intendora:idea-placed` was dead code and is removed.
- The older page under `src/intendora/web/static/modules/` uses `intendora:refetch` on `window`; it is outside the features contract and not a model for new code.

## Rejected

- **Importing another feature's functions.** It couples two files that two pieces of work build side by side.
- **A shared event-bus object.** `document` already is one, with nothing to build or load.
- **Events on a feature's own element only.** A feature elsewhere on the page cannot hear them without knowing that element.
