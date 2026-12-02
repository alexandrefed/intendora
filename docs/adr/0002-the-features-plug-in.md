# ADR 0002: The page grows by features that plug in, and the server by family files

## Status

Accepted 28 Nov 2026 with the page split (the page's features contract). Amended 29 Nov 2026: a mount never awaits the network, and a menu row may carry `when(header)`. The server half (one file per route family and per query family) was accepted earlier in the build and is written at the top of `src/intendora/web/routes/__init__.py`. In force.

## Context

The page and the server were built by many pieces of work at the same time, each in its own copy of the code. When two pieces edit the same file (the page's shell, `main.js`, `app.css`, the route table), one of them has to redo its merge. The review of 28 Nov on why the build was slow counted 3 of 26 second passes that only redid merges.

## Decision

On the page:

- A feature is `src/intendora/web/static/features/<name>.js`, plus `<name>.css` of the same name, picked up automatically and served at `GET /app-features.js` and `GET /app-features.css`.
- The `.js` exports `async function mount(app)`. `main.js` builds `app` and awaits every mount before the board goes in.
- Features mount in file-name order. A feature whose place matters takes a numeric prefix (`10-strip.js`, `20-marked_ai.js`, `50-confirm.js`); that prefix is its mount order and stays.
- A feature never edits `app.html`, `main.js` or `app.css`. It uses only the shared hooks listed in the contract: decorators, menu rows, `app.sheet`, `app.applyPatch`, `write` and `onAnswer`, and page events (ADR 0003).
- A feature never paints cells itself, never watches the page with a MutationObserver, and its `mount` never awaits the network.

On the server:

- A route module declares `ROUTES`, `OPERATIONS`, `DEMO_ONLY` or `START_CHECKS`; `web/routes/__init__.py` gathers them in file-name order, and a duplicate path or operation refuses at start naming both declarers.
- Every query is a named statement in a family file under `src/intendora/queries/`, re-exported by the package (`tests/unit/test_queries_package.py`).

The full contract is section 1 of `docs/coding-standards.md`.

## Consequences

- Two pieces of work never edit the same file; a new screen is a new pair of files.
- A hook that more than one feature needs is added once to shared code, by the piece that needs it, and written into the contract; nothing piece-specific goes into shared code.
- During the build, files were named after the piece that added them. Once the build is done that stops paying; renaming by job keeps the mount prefixes, the URLs, the operation names and the event names.
- An order that matters (menu rows, the strip above the board) is fixed by a test, not by editing another feature.

## Rejected

- **Editing `main.js` or the shell per feature.** Every parallel piece would touch the same file.
- **A framework or a bundler** to assemble the page. The page has no build step (architecture decision AD-10b).
- **A feature watching the page for rows it wants to change.** It registers a decorator instead, so the code that builds a row calls it.
