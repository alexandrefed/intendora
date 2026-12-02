<p align="center">
  <img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/src/intendora/web/static/icons/icon-192.png" width="96" height="96" alt="Intendora's icon: a small grid of squares">
</p>

<h1 align="center">Intendora</h1>

<p align="center">
  <strong>Set your goal. Do your Squares. Reach it.</strong><br>
  One goal in the middle. Each morning, the few Squares that move it today. Do them, press Done, close the app.
</p>

<p align="center">
  <a href="https://github.com/alexandrefed/intendora/tags"><img src="https://img.shields.io/github/v/tag/alexandrefed/intendora?label=release" alt="Latest release"></a>
  <a href="https://github.com/alexandrefed/intendora/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue" alt="License: Apache 2.0"></a>
  <img src="https://img.shields.io/badge/python-3.13%2B-blue" alt="Python 3.13 or later">
  <a href="https://pypi.org/project/relate-db/"><img src="https://img.shields.io/badge/built%20on-Relate-6B4FA3" alt="Built on Relate"></a>
  <img src="https://img.shields.io/badge/works%20with-Claude%20%C2%B7%20ChatGPT%20%C2%B7%20Gemini-0E7C6B" alt="Works with Claude, ChatGPT and Gemini">
</p>

<p align="center">
  <a href="#start-here">Start here</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#what-you-get">What you get</a> ·
  <a href="#questions">Questions</a> ·
  <a href="#commands">Reference</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/hero-pair-dark.png">
  <img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/hero-pair-light.png" alt="The same 9x9 grid twice. Left, in the morning: today's habits and steps are red and orange, nothing done yet. Right, in the evening: every square is filled and every Habit and Step of the day is done, green" width="100%">
</picture>

<p align="center"><em>One real day in an invented person's grid: the morning, and the same grid that evening.</em></p>

**Who it is for.** You have read the books, bought the planner, and tried the app that was going to fix the other apps. Some of it worked for a week. You have had fourteen-hour days and zero days, and could not say which of them moved anything. Intendora is for you, and for anyone who cannot fix a goal or keep walking toward it: no goal yet, too many goals at once, or one goal and no path to it.

**What it does.** Your centre goal goes in the middle of a 9x9 grid and stays there until you reach it. Around it are eight related goals that serve it, each linked to the goal with your reason, and each broken into Milestones, Quests and Habits. You make the plan once, with your own AI asking the questions, and the plan stays in the grid, not in your head. Each morning you see today's Squares: the next thing on each goal you are working on now, a few minutes each. Do one, press Done. That is the whole daily part.

**How.** Your own AI (Claude Code, Claude, ChatGPT, Gemini and others) asks the questions; you decide every answer and every link. The guided setup carries what the goal books agree on, so you do not spend hours reading them. It runs on your own computer: your grid is a Relate graph in a folder on your disk. No streaks, no chain to break, no score. Any AI can also ask the grid what a piece of work is for: the chain up to your centre goal, with your reason on each link (`goal_chain`), so an AI that does the next thing well does not lose what it is for.

**Who it is not for.** It is not for teams, and not for anyone who wants an AI to choose their goal. If you already know where you are going and how, you do not need it. If you enjoy tuning your productivity setup, it will bore you. It is no magic trick, just a tool, and a real mentor may do this better.

## Start here

In a terminal:

`uvx intendora`

No uv? On macOS or Linux: `curl -LsSf https://intendora.sursora.com/install.sh | sh` · on Windows, in PowerShell: `powershell -ExecutionPolicy ByPass -c "irm https://intendora.sursora.com/install.ps1 | iex"`

It asks you a few questions (where it runs and which AI you use), connects that AI for you, and ends with the one message to send your AI: `Set up my Intendora`. Next time, the same command starts it with no questions; `intendora connect` connects another AI. Stop it with Control-C.

Run Intendora on a computer only you use: the page on 127.0.0.1 trusts every program on it.

<details><summary>Like to read the script first, or do it by hand?</summary>

Open the script's address in a browser to read it first. The script is short: it installs uv (Astral's tool that runs Python apps, pinned to one version), then Intendora, and it never asks for administrator rights. To install it by hand instead, install uv (on macOS or Linux `curl -LsSf https://astral.sh/uv/install.sh | sh`, on Windows `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`), open a new terminal, then run `uv tool install "intendora @ https://github.com/alexandrefed/intendora/archive/refs/tags/v0.2.0.tar.gz"` and `intendora start`. From a copy of this repository, `uv run intendora` works too.

</details>

<details><summary>What it does for each AI app</summary>

**An AI app on your computer** (Claude Code, Claude Desktop, Cursor, VS Code, Gemini CLI): after a yes, and with a backup of the file it changes, the questions write the app's settings for you. By hand: `intendora connect claude-code` (or `claude-desktop`, `cursor`, `vscode`, `gemini-cli`) prints what that app needs, with a private key shown only once: keep it to yourself. `intendora connect --list` names them all.

**An AI app on the web or your phone** (Claude, ChatGPT, Gemini, Grok, Perplexity, Le Chat): these run on their companies' servers, so they cannot reach a program on your computer by themselves. The questions give your Intendora a public address that only your signed-in AI can use. It comes from Tailscale Funnel if you already use Tailscale, or from a free ngrok account (install ngrok from [ngrok.com/download](https://ngrok.com/download), sign up, and keep your authtoken and your static domain, which looks like `quiet-otter-17.ngrok-free.dev`). Then:

1. The questions print the address to use, ending in `/mcp`. In your AI app, add a connector named Intendora with that address (in Claude: Settings, then Connectors; in ChatGPT, which needs a paid plan for this: Plugins, Add, Add custom MCP server, tick I understand, Create, then Connect). Added once on the web, the connector also works in the desktop and mobile apps of the same account.
2. The app opens a sign-in page (ngrok may first show a warning page: choose Visit Site); press Connect, and your terminal prints a one-time code. Type it there.
3. In a new chat, pick Intendora (in ChatGPT, from the + list, near its bottom) and send one message: `Set up my Intendora`.

Keep the terminal open and your computer awake while you use it. Web AIs only reach a public address on the standard https port, so Funnel takes port 443 of your computer's Tailscale name: if you already serve something there, the questions use ngrok instead.

**On a server** (a VPS you reached with ssh): the address comes from Tailscale Funnel, from ngrok, or from your own domain, in which case the questions print the Caddy block to add to your server, forwarding the whole domain to Intendora's public port. They also offer to install Intendora as a service that starts again by itself, and the one-time sign-in codes appear in that service's log. `intendora service --remove` stops the service.

**On another computer on your network** (not the one you chat on): the address is private, through Tailscale, so nothing is open to the internet. On your own computer, run `uvx intendora connect <app> --to <address>` with the address the questions printed.

**On your phone** (optional): open the public address (the one without `/mcp`) in the phone's browser, press `Show a code on my computer`, and type the code your terminal then shows (it works once, for 10 minutes); the phone stays signed in. Add it to your home screen and it opens like an app. `intendora phones` lists the phones signed in, and signs one out.

ChatGPT Free and Microsoft Copilot do not accept connectors today. Use one of the apps above.

</details>

**Just looking?** `uvx intendora demo` opens a finished example in your browser: the build grid, or Ohtani's own chart, with its dates moved to today and a few things already marked done, so you see the grid in colour at once. It is synthetic data, marked as such on the page, and it never touches a grid of your own: each run makes a fresh copy (see Where your data lives). From a copy of this repository, `uv run intendora demo` does the same. Stop it with Control-C. `intendora start --demo` opens Ohtani's chart with the AI connector too, in a store kept apart from yours.

## How it works

```mermaid
flowchart LR
    you(["You"])
    ai["Your AI app<br/>Claude, ChatGPT, Gemini, Cursor…"]
    app["Intendora<br/>on your computer"]
    grid[("Your grid<br/>a Relate store, one folder")]
    you -- "talks with" --> ai
    ai -- "connector: reads the script,<br/>saves your answers as drafts" --> app
    you -- "keeps answers, marks Done,<br/>in the browser or on the phone" --> app
    app --> grid
```

1. **Your AI asks, one question at a time.** The setup is a script of short questions (your goal, how you will know it is done, the eight related goals, the first steps, the Habits). The AI reads one question, says in a line why it is asked, and saves your words as a draft.
2. **You keep what is right.** Nothing becomes part of your grid until you keep it in Intendora. Your AI proposes; you confirm every square and every link, each with a reason.
3. **Each day shows what comes next.** The grid of the day holds your Habits and the Milestones in progress. Marking a milestone done brings the next one in; every Habit is counted with its date. History shows who did what, and can undo it.

Your main goal stays in the centre until you reach it. Around it are eight related goals that serve it, each broken into milestones and steps of a few minutes. Your AI reads only what you allow (a switch in Settings), and the grid never leaves your computer.

## What you get

<table>
  <tr>
    <td width="33%" align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/phone-day.png" alt="Today's grid on a phone, with the first action of the day and a Done key"><br><strong>Today, at a glance.</strong> The first thing of the day, and the whole grid behind it.</td>
    <td width="33%" align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/phone-block.png" alt="One goal's 3x3 block with nine equal squares and Done keys on its Habits"><br><strong>One goal at a time.</strong> Open a goal to see its Milestones and Habits, and tick them off.</td>
    <td width="33%" align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/glance.png" alt="The glance view: one large Done key and the list of today's habits"><br><strong>The glance view.</strong> One big Done for the next thing, for the phone in your hand.</td>
  </tr>
  <tr>
    <td width="33%" align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/setup.png" alt="The first setup question of the first sitting"><br><strong>A guided setup.</strong> Answer in the app, or let your AI take you through it.</td>
    <td width="33%" align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/picker.png" alt="A goal's colour and icon sheet with eight colours and a list of icons"><br><strong>Make it yours.</strong> A colour, an icon or a photo for each goal.</td>
    <td width="33%" align="center"><strong>And under the hood</strong><br><br>Undo for ten seconds, and History for good · a weekly review · a quiet day for bad days · reminders in your calendar · backups that prove they open · an export of everything in one file</td>
  </tr>
</table>


## Questions

**Which AI apps work?** Claude (web, desktop and Claude Code), ChatGPT on a paid plan, Gemini, Grok, Perplexity, Le Chat, Cursor, VS Code and Gemini CLI. ChatGPT Free and Microsoft Copilot do not accept connectors today.

**Does it cost anything?** Intendora is free and open source (Apache 2.0). You use the AI app you already have. For a cloud AI app, the address that lets it reach your computer comes from a free ngrok account, or from Tailscale if you already use it.

**Does my data leave my computer?** Your grid is a folder on your disk. Your AI sees only what its tools return, through a filter: plans for obstacles are never shared, and your private answers (your why) only while "AIs may read my why" is on in Settings.

**Can I try it without setting anything up?** Yes: `intendora demo` opens a finished example chart in your browser, on a fresh copy each time, and never touches a grid of your own.

**Where does the method come from?** <a id="where-does-the-method-come-from"></a>From goal-setting research and a few good books, kept for what works and put in plain words; the authors are on the [credits page](https://github.com/alexandrefed/intendora/blob/main/CREDITS.md). You do not need to know any of it to use the grid.

**What happens when my AI gets something wrong?** It cannot make anything final. Its answers are drafts until you keep them, a refused write says why in plain words, and every change it makes is marked as the AI's in History, where you can undo it.

## How Intendora uses Relate

The grid is a graph, so it lives in a graph database: [Relate](https://pypi.org/project/relate-db/) (`relate-db`, pinned in `pyproject.toml`), embedded in the same Python process. There is no database server to install or run; the store is a folder on your disk.

- **The rules are the database's own.** The store declares 26 named constraints (`src/intendora/schema.py`), so a rule holds whoever writes: for example `one_node_per_position_under_a_parent` (one square per place), `a_link_needs_a_reason` (every link says why), `one_successor_per_node` (one thing comes next) and `a_command_is_recorded_once` (a repeated request is answered, not done twice). A write that breaks one is refused with the rule's name, and nothing is kept.
- **Done is an event.** Nothing is ever overwritten to say what happened: every Done, Undo, link and change is an event with its time, its author and its place in order, and a square's state is read from those events. That is how History can reverse a change, and how your AI's work stays apart from yours.
- **One writer.** One process holds the store, and every write goes through one thread, inside one transaction: writes never interleave, and each one sees the one before. A second program that tries to write is refused with `storage locked`. Backups copy the folder while the store stays open, then prove the copy opens with every node and constraint (`intendora backup`).
- **Your AI reads through the same door.** The connector calls the same operations as the page, under the same constraints, through a privacy filter you control in Settings.
- **See a real store.** The two demo charts are committed as Relate stores, `demo/store-build` and `demo/store-ohtani` (made from `demo/build-grid.json` and `demo/ohtani-grid.json`); `intendora demo` opens a fresh copy of one, so you can look at the graph Intendora keeps without setting anything up.

## Where your data lives

- **Your grid:** one folder, named by `INTENDORA_HOME` if you set it, otherwise `~/Library/Application Support/Intendora` on macOS, `%APPDATA%\Intendora` on Windows, and `~/.local/share/intendora` on Linux. The store is the `store` folder inside it; backups and exports go beside it.
- **`intendora demo`:** a fresh copy of the chart each time, in `var/demo-store` inside the repository when you run it from a copy of the source, or in a `demo` folder inside the data folder above when installed (`INTENDORA_DEMO_VAR` names another place). The copy is replaced on the next run.
- **`intendora start --demo`:** a separate `demo-store` folder beside your own `store`, with its own phone sign-ins. Your grid is never opened.

## Commands

Everything from here on is the reference, for people who run Intendora from its source or want the details. Installed, the commands are `intendora …`; from a copy of the source, they run through `uv run` as below.

```
uv run intendora demo [--grid build|ohtani]          # a fresh copy of a demo chart, dates moved to today; nothing of yours is touched
uv run intendora start [--demo] [--port <n>] [--no-browser]   # everything: the store, the page and the AI connector (the default command)
uv run intendora connect <app> | --list              # connect an AI app (a private key, shown once)
uv run intendora phones [--demo] [--sign-out <id> | --sign-out-all]   # the phones signed in to your grid, or sign them out
uv run intendora tasks-check --adapter obsidian --path <folder>   # the tasks in a notes folder that point at an archived or missing goal
uv run intendora check <file.json>                 # is the file valid? exit 0, or 2 with each problem's path and rule
uv run intendora load <file.json> --store <dir> [--retire-missing]   # check the whole file, then write it
uv run intendora serve --store <dir> [--allow-host <name>]   # the page at http://127.0.0.1:8771/ (or ./run)
uv run intendora backup [--store <dir>] [--label <name>] [--keep 30]   # copy the store, prove the copy opens; through the service when it holds the store
uv run intendora restore <backup folder> --store <dir>   # service stopped; the old store is kept as <dir>.before-restore-<stamp>
uv run intendora export [--store <dir>] [--out-dir <dir>] [--keep 8]   # everything in one dated JSON file (the person only)
uv run intendora today | done <id> | undo <event_id> | reflect   # day to day; --store <dir> runs in-process, --json prints the result
uv run pytest -q                                   # the tests
```

Who may call. `serve` listens on loopback only. Behind a proxy that sets `X-Forwarded-For` (Tailscale Serve does), the door answers this machine and the devices named with `--person-device <ip>` (repeat it for each); any other device gets 403 `this_device_cannot_open_this_grid`. A write must name its door: an `Origin` the service serves (the page), `Intendora-Client: cli` (the command line) or `Intendora-Agent`; otherwise it is refused with `a_write_names_its_door`. On the command line, a Claude session (`CLAUDECODE` set) must name its agent with `--agent` or `INTENDORA_AGENT`, or pass `--as-person` to say on purpose that the words are the person's own; `--as-person` together with an agent name is refused.

The public sign-in. Beside its private tokens the connector can accept Sign in with GitHub, for one GitHub account only. It is on when all seven settings are in the environment, and off when none is; some of them without the others stops `serve` with exit 2 and names the missing ones, never a value. The settings are `INTENDORA_PUBLIC_BASE_URL` (the public address, no trailing slash needed), `INTENDORA_OWNER_GITHUB_ID` (the digits of the one account), `INTENDORA_OAUTH_STATE_DIR` (where the registered clients are kept, encrypted), `INTENDORA_GITHUB_CLIENT_ID`, `INTENDORA_GITHUB_CLIENT_SECRET`, `INTENDORA_JWT_SIGNING_KEY` and `INTENDORA_STORAGE_ENCRYPTION_KEY`. `--connector-device <ip>` names a device (the VPS, through Serve) that reaches only the eight connector paths, and `--public-host <name>` names a host that answers only those eight paths and 404 everywhere else; both repeat. A private token is refused on the public route with `a_private_token_works_only_on_your_network`. The first call of a signed-in AI makes it a connection that is read-only until the person approves it in the app. `GET /api/connector` (the person only) gives the private path and the public address.

Exit codes: 0 done, 2 the file is refused (nothing is written), 5 the store is held by another process (stop the service first, then load again).

## The grid file `intendora-grid/1`

One JSON object with `format` (exactly `intendora-grid/1`), `settings`, `nodes` and `links`, and an optional `note` that is read and never stored. A `null` on an optional field means "not set"; a `null` on a required field is refused. Any key the format does not define is refused, naming its path, except `title_original` on a node.

- `settings`: `time_zone`, `day_start` (default `04:00`), `daily_time`, `worst_day` (Habit ids), `review_weekday`, `grid_time_and_place`, `morning_sentence`, `worst_day_note`, `agent_company`.
- `nodes[]`: an explicit `id` (lowercase letters, digits and `-`, 2 to 64 characters, never derived from the title), `type`, `title`, `important`, `urgent`, `owner` (`person` or `agent:<name>`), and the fields of its type. Exactly one Goal has `"centre": true`, and it always has a `test_of_done`.
- `links[]`: `SUPPORTS` (`from`, `to`, `reason`, `position` 1 to 8 or null, `rank`), `REQUIRES` and `BLOCKS` (`from`, `to`, `reason`), and `STEP_OF` (`step`, `quest`, `pos`).

`intendora check` names every broken rule, for example `links[3].reason  a_reason_cannot_be_empty`. The whole file is checked before the store is touched.

## What is stored

Every grid node is `:Node` plus its type. Nested file objects are flattened into properties (`schedule_kind`, `purpose_*`) or kept as JSON text (`look_back_json`, `obstacles_json`). A SUPPORTS link stores its own `id`, `parent_id`, `reason`, `rank` and, when it has one, `position`. Settings is one record and Meta is one record (`version`, `app_version`, and `seq`, the event counter).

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
  ops/         the functions that write (events, nodes, links, settings)
  loader.py    load_grid and load_file
  web/         the service (Starlette) and the page: web/app.py, web/static/
  ops/page_grid.py  the page's read
  cli.py       the `intendora` command
```

## The page

`./run` serves the 3x3 around the centre, with positions running clockwise from the top-left, and "open its grid" on any square that has children. The same data is at `/api/grid` and `/api/grid/<id>` as JSON: nine blocks of nine cells in reading order. A Done button on a square records it and an Undo button takes it back for ten seconds; only the squares that changed are repainted.

## Connecting an AI on your network

`intendora connect-ai --name <name>` prints a private token once. An AI on your own network connects to `http://<this machine>:8771/mcp` as an MCP server over streamable HTTP, sending the token as `Authorization: Bearer <token>`. The connector lives in the same service as the page, so it answers only the devices and hosts the page answers. Every tool result passes through one filter that removes obstacle plans always, and your private answers while "AIs may read my why" is off. Disconnecting an AI in the app refuses its token on the next call.
