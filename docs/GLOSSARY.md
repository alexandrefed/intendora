# Glossary

One name per thing. The product, the code, the tests and the screens use each word below in exactly one meaning. When a test, a brief or a review uses a word in another meaning, the glossary wins and the other text is corrected. Product words come from the product requirements' own glossary; this file adds the code name each one uses and the words that are never used for it.

Read with `docs/coding-standards.md` and the decision records in `docs/adr/`.

## The grid

| Term | Its one meaning | Code name | Never used for it |
|---|---|---|---|
| Square | What one square of the grid asks of the person today: a few minutes of one thing. Doing a Square is doing it and pressing Done. | no field of its own: the day projection's entry for a square (`src/intendora/view.py`) | chore, errand |
| square | One of the 81 places of the 9x9; it shows exactly one node, or nothing. | DOM element `.sq` with `role="gridcell"`, `data-node`, `data-cell` and id `sq-<r>-<c>` (`src/intendora/web/static/js/square.js`) | tile (a tile is a setup choice), slot, box |
| cell | Where a square is on the 9x9: row `r` and column `c`, both 1 to 9, row 1 at the top, column 1 at the left. Written `"<r>-<c>"`. See ADR 0001. | `cell` in the day projection; `cell_of(block, inner)` in `src/intendora/view.py`; element id `sq-<r>-<c>` | block-position, `<block>-<position>`, index, slot |
| block | A group of 3x3 squares. The 9x9 has nine blocks; the middle block holds the centre goal and its ring. | block index 0 to 8 in reading order, the first argument of `cell_of` | sector, quadrant, cell |
| position | Where a node sits around its parent: 1 to 8, clockwise from the top-left, the centre of the block being the parent itself. Stored on the link to the parent. | `position` on the link; mapped to reading order by `READING_INDEX` in `src/intendora/model.py` | slot (the stored field named `slot` in older text means position), cell, index |
| reading order | The order of the nine squares of a block read row by row, 0 to 8; 4 is the centre. | `READING_INDEX = {1:0, 2:1, 3:2, 4:5, 5:8, 6:7, 7:6, 8:3}` | position |
| overview | The whole 9x9 of nine blocks, the screen the app opens on once the ring is saved. | `main` context in `main.js` (`app.main`) | home, board (the board is only the DOM container) |
| a goal's 3x3 | The block of one Goal or Milestone shown on its own, reached by pressing that Goal; the open ones are the trail. | `trail` in the features contract; `centre` query parameter on a write | zoom, detail view, sub-grid |
| centre goal | The one main goal at the centre of the whole grid, until it is reached. | node `state: "centre"`; the goal's `role` is `centre` | main goal on screen only; never "root" |
| lasting pillar | One of the eight areas around the main goal that is kept up for good: it has no test of done and no successor, and it is never ready or confirmed; the Milestones under it carry the finish lines. It shows twice: in the ring and as the centre of its own outer block. A pillar with no `lasting` yet is one. | a Goal whose `role` is `pillar` and whose `lasting` is not false (`model.lasting_pillar`) | sub-goal, child goal, ring goal, ongoing goal |
| finishing pillar | One of the eight areas around the main goal that is finished and then replaced: it has a test of done, it can be confirmed reached, and the next pillar named takes its square. | a Goal whose `role` is `pillar` and whose `lasting` is false (`model.finishing_pillar`); its successor is placed by `place_successor` | sub-goal, child goal, ring goal |
| ring | The eight squares in the middle block that hold the pillars. In the first sitting it can still change. | the part `ring` of the setup script | circle |
| live | A pillar (and its branch) the person works on now; only live branches are broken down to the day. | `live` property; operation `set_live` | active (that is a square state), current |
| parked | A branch set aside: visible, quiet, asks nothing. | `state: "parked"`; `parked_reason` | archived, paused, inactive |
| archived | A node taken off the grid: its link ends, its square is freed, and it stays in History; it can be reopened from History. Offered beside parked when a pillar with children is removed or set aside. | `archived_at` set; `nodes.retire_node` | parked, deleted |
| resting | A square whose daily target is 0 today: visible, openable, no obligation. | `state: "resting"` | done, empty, off |
| empty | A square with no node. On screen it shows `+` where a node can be added. | `state: "empty"` | blank goal, placeholder |

## Nodes

| Term | Its one meaning | Code name | Never used for it |
|---|---|---|---|
| node | A Goal, Milestone, Quest, Step or Habit: the person's graph. A save during the setup makes it final at once. | label `:Node`; `node_id` | item (an item belongs to a setup answer), proposal |
| Goal | An outcome pursued for its own value; reached once, when its test of done is met and the person confirms. A lasting pillar has no test of done and is never ready; a finishing pillar has both and can be confirmed reached. | `type: "goal"`, id prefix `g-` | objective, target |
| Milestone | An intermediate outcome that shows progress toward a Goal; same rules as a Goal, and it carries a date. Its square shows the next Step among its own Steps and its Quests' Steps, in planned order, with a count for today (its daily number, 1 when none): Done records that Step, and with no Step left the square offers Confirm reached. Its routine (a Habit under it) keeps its own square. | `type: "milestone"`, id prefix `m-`; `daily_target` | checkpoint, phase |
| Quest | A finite series of Steps with a one-line result; its square shows the next Step. | `type: "quest"`, id prefix `q-` | project, task list |
| Step | One concrete one-time action. | `type: "step"`, id prefix `s-` | task, todo |
| picked | The order in which the person dated a Step first during the setup, at "Which of these will you start this week", 1 first; the day's first square is the open Step picked first | `picked` on the Step, written by `src/intendora/ops/setup_effects.py`; read by `_mark_next` in `src/intendora/ops/day.py` | — |
| Habit | An action repeated on a schedule, with a written minimum, a count and optional time slots. Never "done" as a whole. | `type: "habit"`, id prefix `h-` | routine, daily action (retired on 1 Dec 2026: "Habit" is the one name a person reads, in the setup too) |
| time slot | A scheduled chance of a Habit (morning, lunch, evening) with a status of pending, done, skipped or not scheduled. | `time_slots[]`, operation `skip_time_slot` | slot on its own |
| test of done | One line, written when a Goal or Milestone is created, that someone else could check. | `test_of_done` | criteria, definition of done |
| successor | The node that takes a reached Goal's or Milestone's place in one parent relationship. | the FOLLOWS link from it to the node it follows, written by `src/intendora/ops/follows.py` (a grid file and a setup save name it with `predecessor_id`); the helper `place_successor` in `src/intendora/ops/placement.py` | next goal, replacement |
| link | A typed connection between nodes (SUPPORTS, REQUIRES, BLOCKS) that carries a reason; a Step joins its Quest by STEP_OF; what comes next is a FOLLOWS link from the next node to the one it follows, with a reason. | `LINK_TYPES` in `src/intendora/model.py`; link id prefix `l-` | edge on screen, relation |
| reason | Why a link holds, in someone's words, with whose words they are. | `reason` and `reason_source` (the person's, `suggested:`, `carried:`, `not_yet_known`) | comment |

## The setup

| Term | Its one meaning | Code name | Never used for it |
|---|---|---|---|
| session (code) / part (screen) | One named unit of the setup script that whose answers are saved at once; 22 of them, some repeated per goal. The code calls it a session; the screen calls it a part. | `sessions[]` in `src/intendora/content/sessions.json` (`id` such as `centre`, `ring`); `read_session_script`, `next_session`, the body field `session` | sitting, step, stage, module |
| sitting | A moment at which several parts run one after another, such as the first sitting (six parts). The screen counts parts inside it: `First sitting · 1 of 6`. | a session's `moment`, such as `first_sitting`; its `label` | session, part |
| question id | The number of a question in the script, such as `4.2` or `5.1b`. Shown to no one. | `id` of a question; `question_id` in the setup position; body field `question` | question number on screen |
| item | One answer of a question that is asked once per thing, numbered 1, 2 and so on, or the end mark `end`. | the saved answer's `item`; a question asked per item carries `repeat`, one asked once per thing carries `for_each` | node, entry |
| handle | Any internal id: a node id (`g-…`, `m-…`, `q-…`, `s-…`, `h-…`), a link or event id. Never shown to a person. | `handle`; `titles[handle]` gives the person's words for it | name, label, title |
| reminder line | The line above a question that says which thing it is about, in the person's own words. | `reminderFor` in `src/intendora/web/static/js/setup.js`; `position.reminder` | caption, subtitle, raw handle |
| placeholder | A bracketed slot in a question's words, such as `[centre goal]` or `[test of done]`, filled from the store before the words are shown or sent to an AI. An unfilled placeholder is never shown. | `fill_placeholders` in `src/intendora/ops/setup_read.py` | variable, template tag |
| the reason is the confirmation | A goal is linked to another goal only when the save carries the person's reason in their own words; until then it stands with no link and the next question asks how it helps. Since 0.3.4 the same holds, during the setup, for a milestone, step, quest or habit saved under a pillar or a milestone (it waits, unlinked, under `waits_for_id`). | `SUPPORTS` link with `reason`, `reason_source` | save (a save is the AI's write; the confirmation is the person's words) |
| note | The person's own words as said, one thing per note, with no parent, no status, never on the grid. | label `:Note`, field `title` | — |
| let go | A note the person has let go: hidden at once, erased after 30 days unless brought back; only the person's answer does it. | `let_go_at` | — |
| FILLED_FROM | After the filing. A link from a Goal, Milestone, Step or Habit to the note whose exact words filled one of its fields. | relationship `FILLED_FROM {field}` | — |
| CONTEXT_OF | After the filing. A link from a note to a Goal or Settings; refused until Settings exists. | relationship `CONTEXT_OF` | — |
| proposal | Something an AI suggests that waits for the person to confirm or refuse; a service record, never a node. | label `:Proposal`; operations `propose`, `read_proposals`, `decide_proposal` | draft, suggestion on its own |
| draft block | Retired 4 Dec 2026, replaced by: saved at once (K1). It was the real block drawn with the waiting drafts laid over it. | `src/intendora/web/static/js/draftblock.js` | grid, squares (a draft is never a square of the grid) |
| paste prompt | The words the app writes for the person to paste into their own chat assistant, built by the service with every placeholder filled; the answer pasted back becomes waiting proposals. | `read_paste_prompt`, `propose_pasted` in `src/intendora/ops/paste.py` | script, template |

## Actions and answers

| Term | Its one meaning | Code name | Never used for it |
|---|---|---|---|
| Done | Records that a Step, a Quest's next Step or a Habit's time slot is complete. | event kind `done`; operation `record_event` | validate, complete, check off |
| Undo | Reverses one recorded event with a new event; nothing is deleted. | operation `reverse_event` with the `event_id` given as `undo`; `undo_event_id` on a node | delete, cancel |
| Confirm | The person's judgement that a Goal or Milestone is reached (or that a proposal is accepted). | operation `confirm_achieved`; for a proposal, `decide_proposal` | validate, approve |
| Harvest | The person accepting work an agent recorded, so that it moves the square. Shown as the button Harvest and the line Waiting for your harvest. | operation `acknowledge` with `outcome: accepted`, event kind `acknowledged`; `ack_event_id`, `waiting_ack` | acknowledge, approve, validate |
| Reopen | Undoing a reached Goal or Milestone, or sending an agent's work back; it restores what Confirm changed. | operation `reopen`; `acknowledge` with outcome reopen | reject, revert |
| actions | The list of what a node's panel offers, decided by the server. | `actions` on each node's state | buttons, menu |
| refusal | A write the service did not make, with its reason. See ADR 0004. | `{"ok": false, "error": {code, rule, message, field, fix, nothing_written}}`; `failure.code`, `failure.rule`, `failure.message` in `api.js` | error on its own, exception, crash |
| event | One append-only record of one kind from a closed list. | event id prefix `e-`; `seq`; `idempotency_key`; `actor`, `via` | log line, history row |
| patch | The exact difference in squares and header that a write returns, applied by id. | `patch`, `applyPatch(ctx, patch)` | refresh, re-render |
| base_seq | The event number a patch was computed from; when it differs from the page's own, the page reads the day again. | `patch.base_seq` | version, revision |
| page event | A named signal one feature of the page sends to another, on `document`. See ADR 0003. | `intendora:<name>` with `CustomEvent` | message, hook |

## Starting and connecting

| Term | Its one meaning | Code name | Never used for it |
|---|---|---|---|
| guide | The few questions `intendora` asks on a terminal (where it runs, which AI), ending with the one message to send the AI. Run again with `intendora connect`. | `guide.run` in `src/intendora/guide.py`; the wording in `src/intendora/guide_words.py` | wizard, onboarding, installer, share |
| connection (remembered) | What the guide remembers about the last answers (where it runs, the AI, the address), so the next `intendora` starts without questions. | the connection record read by `ops/connections.py` | profile, preset, saved setup |
| local route | The way an AI app on the same computer reaches Intendora: the private address on this machine, with a private key shown once. | `intendora connect <app>`; the local path `/mcp` on the service port | localhost link, private tunnel |
| public address | The https address that lets an AI app on the web reach Intendora: Tailscale Funnel, ngrok or the person's own domain; it ends in `/mcp` when given to an AI app. | `--public-url` of `start`; the engine in `src/intendora/share.py` | tunnel link, URL on its own, public link |
| the app | Intendora's page that a person opens on a phone and adds to the home screen (the PWA), at its app address. | the page at `/` and `/app`; `INTENDORA_APP_URL` or the public address when phones sign in there | website, web app |
| connector address | What a person reads for the address an AI app uses to reach Intendora: the public address ending in `/mcp` (the technical row is public address; the same address on this computer is the local route). | `addresses.build` in `src/intendora/addresses.py`; `GET /api/connector` | endpoint, server address |
| your graph | The person's own Relate store: a folder on their disk that holds everything they set up. Its path is given when they ask where their data is. | the `store` folder of the data home; `Store.path` | vault |
| web AI | An AI app that runs on its company's servers (Claude on the web, ChatGPT, Gemini, Grok, Perplexity, Le Chat), so it needs a public address. | the places `chatgpt`, `claude-web` and `other-web` of `intendora connect` | cloud app, remote AI, hosted AI |
| starting square | A square that must hold something before the person starts working: the centre square, the ring's squares, and in the started goal's block its Milestone's, first Step's and Habits' squares. The weekly review day and the time to look at the grid are setup settings, not starting squares. | `StartingGroup` in the store; `ops/starting_squares.py` | setup piece, setup block, required block |
| setup setting | Something the setup needs before work starts that is not a square: the weekly review day (the weekly review Habit's schedule) and the time and place to look at the grid tomorrow (`grid_time_and_place`, the first day's reminder). | Settings fields | (none) |
