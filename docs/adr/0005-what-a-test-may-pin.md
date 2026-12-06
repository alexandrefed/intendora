# ADR 0005: Tests check behaviour against the server or the script; only the sign-in golden pins a list

## Status

Accepted 29 Nov 2026 in the clean-code plan of that day, from rules testers already followed since 28 Nov (never key squares by node id; compare cells, not drawn boxes) and from the architecture's testing strategy (section 13: a test may not pass on an empty store or an empty result). The removal of route-list pins outside the golden is planned for after the build. In force for every new test.

## Context

Tests are written first, by a tester, and the builder never edits them. That only works if the tests check the right thing. Three patterns went wrong during the build:

- Tests that checked that something exists, not that it is right: step 6 passed 20 of 20 browser tests with 10 of 17 squares in the wrong place (review of step 6, finding 1); step 7 passed with four blocking faults (review of step 7, finding 13).
- Tests written against a list typed into the test or the tester's own reading of the contract: the review of 28 Nov on why the build was slow counted 8 of 26 second passes that corrected a test written against the wrong contract.
- Tests that pin an exact list (routes, module names): every honest change needs a pin update; 4 of the 26 second passes were only that.

## Decision

- A test takes what it expects from the service's answer, the served setup script (`src/intendora/content/sessions.json`), the projection or the story's own words, never from a list typed into the test.
- A test checks where a thing is drawn and what it does, not only that it exists: a square's drawn row and column against its cell (ADR 0001), a panel's keys against the node's `actions`, a refusal by its `rule`.
- An exact list of routes is pinned only by the hosted sign-in golden (`tests/fixtures/hosted-signin-golden/`, checked by `tests/service/test_hosted_signin_pin.py`), because it guards a security boundary: a change to the public sign-in route table must be seen and agreed.
- The one other kind of test that records answers is the characterisation test, and only for the five functions that were refactored under it: `record_event`, `keep_session`, `decide_proposal`, `create_app` and the phone page's `routes` (`tests/service/test_characterise_*.py`). Its expected answers are what the code answered on the day it was recorded, not what a story says, so it guards a refactor (the answer did not change), never a behaviour (the answer is right). When a function's answer changes on purpose, the test is re-recorded with `uv run python tests/service/characterise_record.py <name>` (the name after `test_characterise_`) in a reviewed change, and the diff of the recorded answers is read before it is committed. No other test records answers.
- Every other test that pins a route list is replaced by a request to the routes it cares about and a check of their answers.
- Browser tests wait for a condition, never for a fixed time. The fixed waits that exist are counted and the count may only go down.
- Every test could have failed: it asserts a count or a value, and never passes on an empty store or an empty result.

## Consequences

- A change of behaviour that the story asks for does not need a pin update; a change the story does not ask for fails a behaviour check.
- Tests are slower to write and cheaper to keep.
- The golden changes only by regenerating it with `tests/fixtures/hosted-signin-golden/make_golden.py`, in a change reviewed as a one-way door (ADR 0006).

## Rejected

- **Pinning everything to catch any change.** It catches honest changes as often as faults, and the cost was measured.
- **Snapshots of whole pages.** Same cost, and a snapshot says nothing about which difference matters.
- **Fixed waits sized for the fastest machine.** They fail on a loaded test machine.
