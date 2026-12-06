# ADR 0006: Changes are sorted into two-way and one-way doors, and only one-way doors wait for a deep review

## Status

Accepted 28 Nov 2026 in the build's merge rules (page-only pieces merge after the gate alone; sign-in, tokens, privacy, server code and deploys also need the owner of the merge), confirmed 29 Nov 2026. The list of one-way paths below was written in the clean-code plan of 29 Nov 2026, for a label the merge gate prints on each branch; that label is planned. In force.

## Context

Every piece of work waited in one line for the gate, whatever it changed. Most pieces change only the page and its tests: a revert undoes them with nothing left behind. A few change what cannot be undone by a revert: who may sign in, the tokens of connected AIs, the person's stored data, what is published. Reviewing all of them with the same depth either slows the safe ones or under-reviews the risky ones.

## Decision

- A **two-way door** is a change a revert undoes completely. A branch that touches only page files (`src/intendora/web/static/`) and tests is a two-way door: it is checked by the gate and merged without a deep review.
- A **one-way door** is a change that is hard to undo. A branch is a one-way door when it touches any of:
  - `src/intendora/signin/`, `src/intendora/mcp/auth.py`, `src/intendora/web/phone_door.py`, `src/intendora/web/phone_reach.py` (who may come in);
  - `src/intendora/store.py`, `src/intendora/schema.py`, `src/intendora/ops/backup.py`, `src/intendora/restore_check.py` (the person's stored data);
  - `src/intendora/share.py` and its `share_*.py` parts, `scripts/release-public.sh`, `install.sh`, `install.ps1`, `.github/` (what is published or installed);
  - `pyproject.toml`, `uv.lock` (what the app runs on).
- A one-way door is merged only by the owner of the merge, after a review whose job is to try to break it.
- Any other server code is merged by the owner of the merge after the gate; it is not a one-way door unless it touches the list above.
- Making the repository public is a one-way door that only the project owner decides.

## Consequences

- The gate labels each branch `door: one-way` with the matching paths, or `door: two-way`; the label changes who reviews, not whether the tests run.
- A new path that guards sign-in, tokens, stored data or publication is added to this list in the same change that creates it.
- The hosted sign-in golden (ADR 0005) is regenerated only in a one-way-door change.

## Rejected

- **One review depth for every change.** It made safe page changes wait a median of about two hours in the queue on 28 Nov.
- **No review at all for one-way doors when the tests pass.** Tests check what someone thought of; a reviewer trying to break sign-in looks for what nobody thought of.
- **Sorting by the size of the diff.** A one-line change to sign-in is riskier than a new screen.
