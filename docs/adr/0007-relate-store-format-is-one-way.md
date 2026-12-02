# ADR 0007: The store moved to relate-db 1.5.0's format, and there is no going back without a backup

## Status

Accepted 1 Dec 2026, in the change that moved the pin from relate-db 1.3.0 to 1.5.0 (commit 5589eb16). In force.

## Context

The grid lives in a relate-db store. Version 1.5.0 changes the format on disk: the first time it opens a store written by 1.3.0 it adopts it (a writable open, once), and 1.3.0 cannot open an adopted store afterwards. 1.5.0 also refuses a read-only open of a store that is not yet adopted, which a restore uses to prove a backup opens. No setting makes the change reversible; it is one of the one-way doors of ADR 0006 (the person's stored data).

## Decision

- Intendora pins relate-db 1.5.0 exactly, and at start-up refuses any other version (1.3.0, 1.4.0, 1.5.1, 2.0.0), so a store is never opened by a version that could damage it.
- A restore of a backup taken under 1.3.0 adopts that backup (one writable open) before its read-only proof.
- The two demo stores in `demo/` are rebuilt in the 1.5.0 format with `scripts/build_demo_stores.py`; their content is the same.
- Going back to a release that uses 1.3.0 means restoring a backup made before the upgrade. It does not mean downgrading the package over the same store.

## Consequences

- Someone upgrading from a release before 0.2.0 should run `intendora backup` first. It copies the store while it is open and proves the copy opens, and the copy is the only way back.
- After the first start on the new version, a store made under 1.3.0 is adopted and cannot return to the old version. Older backups still restore, because the restore adopts them.
- Moving to another relate-db version is a one-way door every time, and is reviewed as one (ADR 0006): the pin, the lock file, the start-up check, a test that opens a real store written by the older version, and a note here or in a new record.

## Rejected

- **Downgrading the package over an adopted store.** relate-db 1.3.0 cannot open it.
- **Leaving the pin loose.** The start-up check names 1.5.0 and refuses the versions around it, so a store is only ever opened by the version this record describes.
