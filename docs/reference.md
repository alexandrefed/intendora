# Reference

The details behind the README's command list: who may call, the public sign-in, exit codes, the grid file, what is stored, the layout, the page, and the settings read from the environment. Moved here word for word from the README; nothing in it has changed except where a line says so.

## Settings read from the environment

`INTENDORA_HOME` (the data folder), `INTENDORA_DEMO_VAR` (where `intendora demo` keeps its copy), `INTENDORA_TODAY` (the day `intendora demo` is dated to), `INTENDORA_AGENT` (the agent name on the command line) and `INTENDORA_URL` (the service address the command line asks; `http://127.0.0.1:8771` when unset) and `INTENDORA_APP_URL` (the address of the page when it lives somewhere other than the public address, for example a Tailscale address: an `http` or `https` address, no trailing path needed; when no app address is known, your AI says so and never guesses one).

`INTENDORA_TODAY=YYYY-MM-DD` names the day `intendora demo` dates its copy to, when it should not be the machine's day (a malformed value stops the command and names the setting).

## Who may call, the public sign-in and exit codes

Who may call. `serve` listens on loopback only. Behind a proxy that sets `X-Forwarded-For` (Tailscale Serve does), the door answers this machine and the devices named with `--person-device <ip>` (repeat it for each); any other device gets 403 `this_device_cannot_open_this_grid`. A write must name its door: an `Origin` the service serves (the page), `Intendora-Client: cli` (the command line) or `Intendora-Agent`; otherwise it is refused with `a_write_names_its_door`. On the command line, a Claude session (`CLAUDECODE` set) must name its agent with `--agent` or `INTENDORA_AGENT`, or pass `--as-person` to say on purpose that the words are the person's own; `--as-person` together with an agent name is refused.

The public sign-in. Beside its private tokens the connector can accept Sign in with GitHub, for one GitHub account only. It is on when all seven settings are in the environment, and off when none is; some of them without the others stops `serve` with exit 2 and names the missing ones, never a value. The settings are `INTENDORA_PUBLIC_BASE_URL` (the public address, no trailing slash needed), `INTENDORA_OWNER_GITHUB_ID` (the digits of the one account), `INTENDORA_OAUTH_STATE_DIR` (where the registered clients are kept, encrypted), `INTENDORA_GITHUB_CLIENT_ID`, `INTENDORA_GITHUB_CLIENT_SECRET`, `INTENDORA_JWT_SIGNING_KEY` and `INTENDORA_STORAGE_ENCRYPTION_KEY`. `--connector-device <ip>` names a device (the VPS, through Serve) that reaches only the eight connector paths, and `--public-host <name>` names a host that answers only those eight paths and 404 everywhere else; both repeat. A private token is refused on the public route with `a_private_token_works_only_on_your_network`. The first call of a signed-in AI makes it a connection that may write at once; the person can disconnect it in the app. `GET /api/connector` (the person only) gives the private path and the public address.

Exit codes: 0 done, 2 the file is refused (nothing is written), 5 the store is held by another process (stop the service first, then load again).

## The grid file `intendora-grid/1`

One JSON object with `format` (exactly `intendora-grid/1`), `settings`, `nodes` and `links`, and an optional `note` that is read and never stored. A `null` on an optional field means "not set"; a `null` on a required field is refused. Any key the format does not define is refused, naming its path, except `title_original` on a node.

- `settings`: `time_zone`, `day_start` (default `04:00`), `daily_time`, `worst_day` (Habit ids), `review_weekday`, `grid_time_and_place`, `morning_sentence`, `worst_day_note`, `agent_company`, `sharpest_hours`, `path`, `start_goal`.
- `nodes[]`: an explicit `id` (lowercase letters, digits and `-`, 2 to 64 characters, never derived from the title), `type`, `title`, `important`, `urgent`, `owner` (`person` or `agent:<name>`), and the fields of its type. Exactly one Goal has `"centre": true`, and it always has a `test_of_done`.
- `links[]`: `SUPPORTS` (`from`, `to`, `reason`, `position` 1 to 8 or null, `rank`), `REQUIRES` and `BLOCKS` (`from`, `to`, `reason`), and `STEP_OF` (`step`, `quest`, `pos`).

`intendora check` names every broken rule, for example `links[3].reason  a_reason_cannot_be_empty`. The whole file is checked before the store is touched.

## What is stored

Every grid node is `:Node` plus its type. Nested file objects are flattened into properties (`schedule_kind`, `purpose_*`) or kept as JSON text (`look_back_json`, `obstacles_json`). A SUPPORTS link stores its own `id`, `parent_id`, `reason`, `rank` and, when it has one, `position`. A FOLLOWS link stores `id`, `after_id`, `follower_id`, `reason` and `reason_source`; an ended one keeps `ended_at` with `after_id_was` and `follower_id_was`. Settings is one record and Meta is one record (`version`, `app_version`, and `seq`, the event counter).

Each node, each link and the Settings record that is created or changed appends exactly one `Event` (`kind: changed`, `actor: person`, `via: loader`) holding its state before and after, with a `seq` and an idempotency key. All of a load is one transaction: it lands whole or not at all. Loading a file that changes nothing writes nothing. The loader never removes anything by itself. If the store holds a live node or link that the service created and the file no longer lists, the load is refused before anything is written (exit 2, rule `the_store_holds_things_this_file_lacks`, one line per thing). `--retire-missing` ends them instead, in the same transaction: a link gets `ended_at` (and `position_was`, or `pos_was` for a place in a Quest, and loses the position), a node gets `archived_at`, each with one `changed` event, and the position or place they held is free for a new child in the same load. A file that lists a retired node or link again brings it back: the node loses `archived_at`, the link keeps its id and loses `ended_at` and `position_was` (a Step's place gets its `pos` back), each with one `changed` event; if the returning position is now held by another live child the load is refused (`one_node_per_position_under_a_parent`). Records made by hand in the database, without the service's creation stamp, are left alone.

The operations layer enforces the layer rules itself (an empty reason, a position outside 1 to 8, a disallowed pair, a Habit as blocker, a ninth positioned child, a successor loop) and raises `intendora.ops.Refused`; a load turns that into a refusal of the file and writes nothing.

The database refuses by itself what the file check should already have caught, naming a plain-English rule (`a_link_needs_a_reason`, `one_node_per_position_under_a_parent`, and the others in `src/intendora/schema.py`).

## Layout

```
src/intendora/
  model.py     the fixed vocabulary: labels, link types, allowed pairs
  gridfile.py  validate(data) and GridFileInvalid
  schema.py    constraints, the lookups, the schema version (the only file that runs DDL)
  store.py     the one-owner-thread wrapper, with transactions
  queries/     every Cypher string, as named constants
  ops/         the functions that write (events, nodes, links, settings), and ops/guide_graph.py that puts the setup's script in the store
  content/     the setup's script and the connector's instructions as shipped with the package
  loader.py    load_grid and load_file
  web/         the service (Starlette) and the page: web/app.py, web/static/
  ops/page_grid.py  the page's read
  cli/         the `intendora` command
```

## The page

`./run` serves the page from `./store`, and the same data as JSON: `/api/day` (the day) and `/api/grid`, `/api/grid/<id>` (nine blocks of nine cells in reading order). A press on a square opens its card; Done on a square records it, and the notice that follows offers Undo for ten seconds; only the squares that changed are repainted.

The page shows the graph as it is: a change made elsewhere, an AI saving through the connector, appears on the page at once, with no click, focus or reload. While the page is visible it checks the store's stamp (`seq` on `GET /api/health`) every second or two and reads the day, or the setup's question, again only when the stamp moved; words being typed in a box are never replaced.

## Connecting an AI on your network

`intendora connect-ai --name <name>` prints a private token once. An AI on your own network connects to `http://<this machine>:8771/mcp` as an MCP server over streamable HTTP, sending the token as `Authorization: Bearer <token>`. The connector lives in the same service as the page, so it answers only the devices and hosts the page answers. Every tool result passes through one filter that removes obstacle plans always, and your private answers while "Let connected AIs read my why and my look back" is off. Disconnecting an AI in the app refuses its token on the next call.
