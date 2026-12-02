# Coding standards

The rules a reviewer checks by reading, for what a linter or a test does not check yet. Every builder and tester reads this file and `docs/GLOSSARY.md` before the first edit. Each rule below says where it came from: a test or a file in this repository, or a review of a build step, in words. When a rule here and a test disagree, the test is checked against the rule and corrected by the tester, never by the builder.

What the machines check, so this file does not repeat it: `ruff` with the rules in `pyproject.toml` (`E`, `F`, `B`, `I`, `N`, `C901` with a complexity limit of 15, `ARG`, `SIM`, `UP`, `RET`, `T20`) and `ruff format`; Biome's recommended rules for the page (`biome.json`); a cap on fixed waits in browser tests. Findings older than 30 Nov 2026 are marked where they stand (`# noqa` and `// biome-ignore`, "existing finding, ratchet of 30 Nov"); new code gets none. Five functions (`record_event`, `keep_session`, `decide_proposal`, `create_app` and the phone page's `routes`) are pinned by characterisation tests that record today's answers (`tests/service/test_characterise_*.py`); a deliberate change to what one of them answers is re-recorded with `tests/service/characterise_record.py <name>`, and the re-recorded diff is read before it is committed.

The decisions behind the bigger rules are in `docs/adr/`.

## 1. The page's features/ contract

Moved here from the build's planning notes on 29 Nov 2026, word for word. The step labels in brackets (9a, 10c, …) say which build step added each hook.

- A feature is `src/intendora/web/static/features/<name>.js`, plus `<name>.css` with the same name, picked up automatically. Never edit app.html, main.js or app.css for a feature; app.css holds no rule of a feature.
- The `.js` exports `async function mount(app)`.
- main.js builds `app = { day, shell, sheet, notice, main, trail, slot, setupDue, applyPatch, write }` and awaits `mountAll(app)` before the board goes in:
  - `main`: the overview grid's context `{centre, grid, board, el, views}`;
  - `trail`: the open grids, the last one visible;
  - `applyPatch(ctx, patch)`: patches every open grid;
  - `write`: api.js's write (CSRF header, idempotency key, refusal shape);
  - `slot`: the board's place before it is replaced;
  - `setupDue`: the setup questions are shown instead of the grid.
- Features mount in file-name order. A feature whose place matters takes a numeric prefix (`20-marked_ai.js` mounts above the board); others take a plain name. An order that matters is pinned by a test.
- A module that setup.js or menu.js imports as code stays in `js/`; only its stylesheet goes to `features/`.
- Underscore-prefixed files are left out.
- GET /app-features.js and GET /app-features.css are phone routes, in the route golden, and in 17b's offline list once 17b lands.
- Shared hooks a feature may rely on (added by the step that needed them; nothing step-specific in shared code):
  - the panel decorator: showPanel calls `decorate("panel", content, node)` right after the panel is built (content = the panel, node = the square's state), same registry (9a);
  - row decorators: `app.decorate(kind, fn)` registers `fn(row, info)`, which the code that renders a row of that kind calls as it builds the row; the first kind is `reason`, with info `{link_id, node_id, reason, source}` (10c). A feature never watches the page for rows (no MutationObserver): it registers a decorator;
  - api.js `write()`'s failure carries `code` and `rule` beside `message` (10a2), and every write's answer reaches `onAnswer` listeners (page-sync-7).
  - page events between features (dispatched on `document`, listened for on `document`): `intendora:menu` (a menu row whose screen another feature owns), `intendora:group-middle` {detail: {parent_id}} (opens grouping under a new middle Goal), `intendora:break-down` {detail: {node_id}} (the panel's `Break this goal down` opens the block part for that goal, 13b2);
  - setup.js's `placed()` context hook: the taken positions of the block being set up (13b2, used by the full-block screens).
  - `app.sheet.open(content, {snap: "full", ...})` rests a sheet at the top of the screen (for a form whose keys must be reachable at 390); without it a sheet behaves as before (9d; group-middle uses it);
  - `app.applyPatch(ctx, patch, true)` also applies the patch's changed cells to the grid the write was made for (9d);
  - a feature never paints cells itself: it goes through applyPatch.
  - menu rows: a feature adds its own row with menu.js's `registerMenuRow(...)` (12a2); no row is hard-coded in menu.js for a feature's screen.
  - `registerMenuRow(..., {before: "<row>"})` places a row in front of a named row (16c), when the tests fix the menu's order.
  - a feature's `mount(app)` never awaits the network: it starts its reads and returns, and paints when they answer. main.js awaits every mount before registering the offline worker (/sw.js), so one held or slow read in a mount stops offline mode (10f, 29 Nov). Enforced by a browser test that holds every /api request open and expects every mount to finish and the worker to register.
  - a registered menu row may carry `when(header)`: it is listed only while that returns true (the monthly revision while a monthly review is due), so a row never offers a screen the server would refuse (walk-15, 29 Nov).

## 2. How server code is laid out

- One file per route family: a route module declares `ROUTES`, `OPERATIONS`, `DEMO_ONLY` or `START_CHECKS`, and `src/intendora/web/routes/__init__.py` gathers every sibling module in file-name order. A duplicate path or operation name refuses at start, naming both declarers. Source: the header of `src/intendora/web/routes/__init__.py`.
- One file per query family under `src/intendora/queries/`; a statement is an uppercase name bound to a string; Cypher appears nowhere else. Source: `tests/unit/test_queries_package.py` and ADR 0002's server half.
- Every write is one transaction on the store's owner thread: validate, write the projection and its events, check the rows, commit, or roll back and return the refusal. Source: `src/intendora/store.py` (`Store.transaction`), architecture decision AD-3.
- Who did a thing (`actor`) and through which door (`via`) come from the caller, never from the input. A route reads `request.scope["state"]["caller"]`. Source: `src/intendora/web/routes/__init__.py`, architecture decision AD-7.
- A draft or a proposal is a service record (`:Draft`, `:Proposal`), never a `:Node`; every grid query starts from `:Node`. Source: architecture decision AD-8.
- The page has no framework, no bundler and no request off its own origin. Source: architecture decision AD-10b; the Content-Security-Policy `default-src 'self'`.

## 3. Rules found by reviews and walks

A *walk* is an agent using the app at phone size like a person; the walks of 29 Nov 2026 are named by what they covered.

### 3.1 A refused write always shows its words

- Do: when `write()` returns `ok: false`, show `failure.message` where the person acted (inside the panel or sheet that sent it, above its keys), and leave the screen as it was.
- Don't: leave a screen open with no word after a refusal, or show the words far from the finger.
- Source: review of step 7, finding 8 (the refusal showed at the top of the screen, not in the panel); the walk of the monthly revision, finding 1 (a refused `Done` left the screen open with no word). The refusal shape is ADR 0004.

### 3.2 A view refreshes after every write's answer

- Do: a feature that shows state listens with `onAnswer` (`src/intendora/web/static/js/api.js`) or goes through `applyPatch`, so a write made anywhere on the page reaches it.
- Don't: keep a view's own copy of the day that only a reopen refreshes.
- Source: review of step 7, finding 4 (the page never noticed other writes); the walk of the glance view, finding 1 (the open glance kept a finished square after a Done from a panel); the walk of the morning strip, finding 3.

### 3.3 No handle, placeholder or raw value in any visible text

- Do: name a thing by its words (`titles[handle]`, a draft's own value); fill every `[placeholder]` with `fill_placeholders` before showing or sending it; drop a line rather than show a raw value.
- Don't: put `new:5.1.1`, `g-…`, `[centre goal]`, `PLACEHOLDER`, `undefined`, `null`, `NaN`, `[object Object]`, a JSON fragment or a doubled `.?` in text a person or an AI reads.
- Source: the walk of the whole setup, finding 3 and its second walk's finding 2 (raw ids as the line above a question); the walk of copy and paste, findings 3 and 4 (unfilled placeholders and internal text in the prompt); the walks of the grid, the demo and the strip (a placeholder notice line).

### 3.4 Panels show the server's `actions`

- Do: build a panel's keys from `node.actions`, in the server's order (`src/intendora/web/static/js/panel.js`), with the words for each action in one table.
- Don't: type a list of keys per node type in the page, or drop an action the server sends.
- Source: review of step 7, findings 13 and 14 (the panel dropped `acknowledge` and `confirm_achieved` although the server sent them).

### 3.5 Colour maths in two files only

- Do: compute colour at runtime only in `src/intendora/web/static/js/colour.js`; `src/intendora/colour.py` is its test oracle.
- Don't: write a second `mix`, `contrast` or luminance function, or mix colours in CSS with `color-mix`.
- Source: review of step 6, finding 13; architecture decision AD-11; `tests/unit/test_colour_oracle.py`.

### 3.6 Dates in English

- Do: format every date and time with `"en-GB"`.
- Don't: call `toLocaleDateString(undefined, …)` or let the browser's language pick.
- Source: review of step 6, finding 14; `tests/service/test_page_static_fixpage2.py`.

### 3.7 Sizes and timings from the tokens

- Do: take sizes, radii, durations and colours from `src/intendora/web/static/css/tokens.css`, generated from `design/tokens.json` by `scripts/gen_tokens.py`.
- Don't: type a value from memory or from a mock-up; when a token is missing, add it to the tokens, not to the CSS.
- Source: review of step 6, finding 15; `tests/unit/test_tokens_css.py`, `tests/unit/test_design_tokens.py`.

### 3.8 Keys are at least 44 px and never covered

- Do: give every key, tile and square a touch area of 44 px or more, and check with `document.elementFromPoint` at its centre that nothing is drawn over it.
- Don't: ship a 28 or 32 px key, or a bar that sits over another key at rest. A key that scrolls clear of a sticky bar is allowed: that is the agreed design.
- Source: review of step 7, finding 9 (a 32 px Undo); the walk of the whole setup, findings 5 and 9; the walk of the grid, findings 1 to 3; the walk of the glance view, finding 2.

### 3.9 Every page event is answered

- Do: send page events on `document` with an `intendora:` name, and add the listener in the same piece of work.
- Don't: dispatch an event nothing listens for.
- Source: the walk of acknowledge, confirm and undo, finding 1 (the receipt's `Undo` sent `undo-confirmation` and nothing listened). The decision is ADR 0003.

## 4. Rules for tests

### 4.1 Compare with the server's answer or the served script

- Do: take the expected list from the service's answer, the served setup script (`src/intendora/content/sessions-v2.json`) or the projection, and assert on it.
- Don't: type a list of keys, actions or questions into the test.
- Source: review of step 7, finding 13 (tests checked existence, not correctness); review of step 8, finding 1; ADR 0005.

### 4.2 Check where a thing is drawn, not only that it exists

- Do: assert the drawn row and column of a square against its cell, the order of keys, and what covers what.
- Don't: assert only that a set of elements is present.
- Source: review of step 6, finding 1 (20 of 20 browser tests passed while 10 of 17 squares were drawn in the wrong place); `tests/browser/test_square_positions.py`.

### 4.3 No fixed waits in browser tests

- Do: wait for the condition the test then asserts (`expect(...).to_be_visible()`, the page class's `poll`, a request seen).
- Don't: add `time.sleep(` or `wait_for_timeout(`; they fail on a loaded test machine. The existing ones are counted and may only go down.
- Source: the review of 28 Nov on why the build was slow (3 of 26 second passes were timing); ADR 0005.

### 4.4 Never key squares by node id

- Do: find a square by its cell (`#sq-<r>-<c>` or `data-cell`).
- Don't: look a square up by `data-node` alone: a related Goal shows twice, in the ring and at the centre of its own block.
- Source: the testers' rules of 28 Nov; `tests/browser/test_square_positions.py` ("a node in two cells has two squares, two ids").

### 4.5 Compare cells, not drawn boxes

- Do: compare positions by cell or by layout offsets without transforms.
- Don't: compare bounding boxes: a Done square is drawn raised (translated and scaled).
- Source: the testers' rules of 28 Nov; `tests/browser/test_square_positions.py` (measured from layout offsets).

### 4.6 Which tests may pin a list

- Do: pin an exact list only in the hosted sign-in golden (`tests/fixtures/hosted-signin-golden/`, checked by `tests/service/test_hosted_signin_pin.py`), because it guards a security boundary.
- Don't: pin route lists, module names or key lists anywhere else; check the behaviour of the routes the test cares about instead.
- Source: ADR 0005.

### 4.7 A test must be able to fail

- Do: assert a count or a value the test could have missed: a test never passes on an empty store or an empty result.
- Don't: write a check that is green whatever the code does.
- Source: architecture section 13 (testing strategy); review of step 6, finding 1.

## 5. The smallest complete change

How every builder sizes a change: solve the whole task with the least new code, and never leave out a part the task needs. Adapted from Ponytail by Dietrich Gebert (github.com/dietrichgebert/ponytail, MIT licence), in this project's terms.

### 5.1 Before the first edit

- Read the code the change touches, then list every place it must reach: the callers (grep the function or operation name across `src/` and `tests/`), the tests and fixtures that exercise it, the features that listen for its page events, the routes or tools that serve it.
- List what it could break for the person: data it would lose or expose, a door that stops working, a screen that goes stale. That list is the scope; anything beyond it is not.

### 5.2 The ladder

Take the first step that fully works:

1. **Does it need to exist?** Leave out options, settings and flexibility nobody asked for, and name what was left out in one line of the hand-off.
2. **Is it already in this codebase?** Use the existing operation in `src/intendora/ops/`, the named query in `src/intendora/queries/`, the shared page hook of the features contract (section 1), `write()` and `onAnswer` in `api.js`, `applyPatch`, `colour.js`, the tokens. Use it the way the code around it does.
3. **Does the standard library or the browser do it?** Use that, unless the project has its own version (dates go through `"en-GB"`, colour through `colour.js`).
4. **Does an installed dependency do it?** Use it. Never add a dependency for a few lines; on the page there is none to add (architecture decision AD-10b).
5. **Can it be one line a reader understands at a glance?** One line.
6. **Otherwise:** the least code that works, in the layout the codebase already has: a new screen is a new feature file pair, a new route a new family module, a new query a named statement (ADR 0002).

### 5.3 While writing

- Finish every part the task needs, including the callers, tests and fixtures the change breaks. Small means the solution, never an unfinished change.
- No abstraction, wrapper, option, configuration or "for later" code nobody asked for. Keep values in the form the server or the platform already gives them. Removing code beats adding it.
- A rule lives once. A server rule is checked inside its operation, never copied into a door, the page or the grid file validator (architecture decision AD-2); a word shown to the person is composed in one place (`src/intendora/view.py` for labels). A second copy is a fault even when it is small.
- Fix a bug at its root, once, in the shared code, after grepping every caller of what you change; never patch one screen around a fault of the operation it calls.
- Code that is moved or merged keeps its error handling and its validation.
- Between two options of the same size, take the one that is right on edge cases (an empty store, a node shown in two cells, a passed date, a refusal).
- Comment only the why the code cannot show, in one line.
- New logic that is not trivial (a branch, a loop, a parser, anything touching sign-in, tokens or stored data) leaves one small test beside it. A tester's failing tests usually cover this; when they do not, say so in the hand-off rather than skip it.
- A shortcut with a known limit carries a comment in this form: `shortcut: <the limit>, <when to upgrade>`, for example `# shortcut: reads the whole history, upgrade when a day read passes 100 ms`.

### 5.4 Never cut

- Validation where input crosses a trust boundary: every door, every operation's input, a pasted answer, a connected AI's call.
- Handling that keeps the person's data from being lost: one transaction per write, nothing written on a refusal, backups.
- Security: sign-in, tokens, the privacy filter on every AI read, the one-way doors of ADR 0006.
- Accessibility: keys of 44 px or more, labels from `label`, no information by colour alone, reduced motion.
- A mount that returns without awaiting the network, and a refusal that shows its words (rules 3.1 and section 1).
- Anything the task asked for.

Hand-off: end the builder's reply with one or two lines on what was left out or not checked, and any risk the reviewer must know.

## 6. In review

A reviewer reads each change against its story (was the right thing built, nothing missing, nothing extra) and against this file (was it built the right way), and returns findings with file and line. On every piece of new code it also asks one question, from section 5:

- **Does this need to exist, and is it already in the codebase, the standard library or an installed dependency?**

A yes to the second half is a finding: name what already does it and where. A change that adds an option, a wrapper or a second copy of a rule nobody asked for is a finding too.
