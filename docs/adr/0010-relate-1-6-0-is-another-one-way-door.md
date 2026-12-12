# ADR 0010: Relate 1.6.0 rewrites a store once, and there is no going back without a backup

## Status

Proposed 12 Dec 2026, for the owner's yes before his own install moves. It follows ADR 0007 (the same kind of door, one release later) and ADR 0006 (one-way doors wait for a deep review).

## Context

Relate 1.6.0 (released 7 Dec 2026) stores vectors and wide-column checkpoints in a new form. The first writable open of a store written by 1.5.0 rewrites its checkpoint in the new form (snapshot version 9) and nothing else; a read-only open of an unrewritten store works and writes nothing. Relate's own changelog says the new format is refused by older binaries, and it is: 1.5.0 answers `unsupported snapshot version 9` to a read-only and to a writable open. The research page `docs/research/2026-12-12-relate-1-6-0-what-changed.md` has the reading and the trial on copies of the two demo stores and of a real store (every node, link, event and constraint kept, backup and restore check pass).

## Decision

- Intendora pins relate-db 1.6.0 exactly and refuses at start-up any other version, 1.5.0 included, so a rewritten store is never opened by a build that cannot read it.
- The committed demo stores stay in 1.5.0's format: they open read-only under 1.6.0 and `intendora demo` copies one before the first writable open, so the committed bytes never change.
- A person's own store moves when their install moves, once, and the labelled backup `intendora backup --label before-relate-1-6-0` taken just before is the only way back (with the release that pins 1.5.0).

## Consequences

- Backups taken before the move still restore under 1.6.0; backups taken after it cannot be read by a 1.5.0 release.
- Going back to a release that pins 1.5.0 means restoring the backup made before the move.
