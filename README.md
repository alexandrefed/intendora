<p align="center">
  <img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/src/intendora/web/static/icons/icon-192.png" width="96" height="96" alt="Intendora's icon: a small grid of squares">
</p>

<h1 align="center">Intendora</h1>

<p align="center">
  <strong>Set your goal. Do your Squares. Reach it.</strong><br>
  One goal in the middle. Each morning, the few Squares that move it today. Do them, press Done, close the app.<br>
  Intendora runs on a computer, and your phone opens it once it is set up.
</p>

<p align="center">
  <a href="https://github.com/alexandrefed/intendora/tags"><img src="https://img.shields.io/github/v/tag/alexandrefed/intendora?label=release" alt="Latest release"></a>
  <a href="https://github.com/alexandrefed/intendora/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue" alt="License: Apache 2.0"></a>
  <img src="https://img.shields.io/badge/python-3.13%2B-blue" alt="Python 3.13 or later">
  <a href="https://pypi.org/project/relate-db/"><img src="https://img.shields.io/badge/built%20on-Relate-6B4FA3" alt="Built on Relate"></a>
  <img src="https://img.shields.io/badge/works%20with-Claude%20%C2%B7%20ChatGPT-0E7C6B" alt="Works with Claude and ChatGPT">
</p>

<p align="center">
  <a href="#use-case">Use case</a> ·
  <a href="#how-it-uses-relate">How it uses Relate</a> ·
  <a href="#setup-and-run">Setup and run</a> ·
  <a href="#where-the-data-lives">Where the data lives</a> ·
  <a href="#questions">Questions</a> ·
  <a href="#commands">Reference</a>
</p>

Installing this for someone with an AI agent? Read [AGENTS.md](AGENTS.md) first: an agent never opens the demo as the person's grid.

**For judges** (Relate hackathon). Three things, none of which needs a key, an account or an AI:

1. **Run the demo.** With [uv](https://docs.astral.sh/uv/) installed, run `git clone https://github.com/alexandrefed/intendora && cd intendora && uv run intendora demo`. It opens a finished example grid in your browser, on a fresh copy each time. Intendora itself never calls an AI model, so there is no key to supply.
2. **Open the committed Relate store.** From the clone, run `uv run python -c "from intendora.store import open_store; s = open_store('demo/store-build', read_only=True); print([r['title'] for r in s.query('MATCH (n:Node) RETURN n.title AS title LIMIT 3')]); s.close()"`. It opens `demo/store-build` read-only, changes no file, and prints three goal titles. `demo/store-doug` opens the same way.
3. **Relate version.** `relate-db==1.5.0`, pinned in `pyproject.toml`.

Want your own grid instead? That route connects your own AI app: see [Connect your own AI](#connect-your-own-ai).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/hero-pair-dark.png">
  <img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/hero-pair-light.png" alt="The same 9x9 grid twice. Doug's grid, an invented person's, with eight pillars around his one main goal. Left, in the morning: his Habit is still to do and his Milestone shows 1 of 3 steps. Right, in the evening: the Habit is done, green, and the Milestone shows 2 of 3" width="100%">
</picture>

<p align="center"><em>One real day in an invented person's grid: the morning, and the same grid that evening.</em></p>

## Use case

**Who it is for.** You have read the books, bought the planner, and tried the app that was going to fix the other apps. Some of it worked for a week. You have had fourteen-hour days and zero days, and could not say which of them moved anything. Intendora is for you, and for anyone who cannot fix a goal or keep walking toward it: no goal yet, too many goals at once, or one goal and no path to it.

**What it does.** Your centre goal goes in the middle of a 9x9 grid and stays there until you reach it. Around it are eight pillars that serve it, each linked to the goal with your reason, and each broken into Milestones, Quests and Habits. A pillar is either lasting (kept up for good) or finishing (it has a finish line, and the next pillar then takes its square). You make the plan once, with your own AI asking the questions, and the plan stays in the grid, not in your head. Each morning you see today's Squares: the next thing on each goal you are working on now, a few minutes each. Do one, press Done. That is the whole daily part.

**How.** Your own AI (Claude Code, Claude, ChatGPT and others) asks the questions; you decide every answer, and a link stands only with your reason. The guided setup carries what the goal books agree on, so you do not spend hours reading them. It runs on your own computer: your grid is a Relate graph in a folder on your disk. No streaks, no chain to break, no score. Any AI can also ask the grid what a piece of work is for: the chain up to your centre goal, with your reason on each link (`goal_chain`), so an AI that does the next thing well does not lose what it is for.

**Who it is not for.** It is not for teams, and not for anyone who wants an AI to choose their goal. If you already know where you are going and how, you do not need it. If you enjoy tuning your productivity setup, it will bore you. It is no magic trick, just a tool, and a real mentor may do this better.

## How it uses Relate

**Mode: directory.** The grid is a Relate store kept as a folder on disk, opened by the same Python process that serves the page (embedded: there is no database server). It is not an in-memory store, and not a single file.

**Why this mode.** A person's goals have to survive a restart, a power cut and a backup, so the store must live on disk. A folder lets one copy command back it up while it stays open, and lets a judge open a committed store with no setup. Embedded means nothing to install or run beside the app, which matters for someone who is not an engineer.

**What the graph models.** A goal tool is a graph by nature, so the graph is the product, not a store behind it:
- **Nodes** are the things in the plan: Goal, Milestone, Quest, Step and Habit, plus Notes for words that have no goal behind them yet. Each one has its own square (1 to 8) on its link to its parent, and the main goal sits in the centre.
- **Links** carry the meaning. A `SUPPORTS` link says "this helps that goal" and holds the person's reason; `REQUIRES` and `BLOCKS` say what depends on what, each with a reason too; a Step belongs to a Quest. What comes next after a reached goal or milestone is a `FOLLOWS` link from the next one to the one it follows, with the person's reason. A goal or milestone may support a second goal through a second link with its own reason, so the Why chain shows every path up to the centre goal; a link that would make a loop is refused. A Habit hangs under its pillar only, because a Habit goes on after the Milestone it helps reach is done. The 9x9 grid is drawn from these links and never stored.
- **Events** record every change: each Done, Undo, link and edit is an event with its time and its author (the person, or an AI). A square's state is read from its events, which is how History can undo a change and keep an AI's work apart from the person's.
- **The setup itself is in the graph.** The questions the setup asks, the order of its parts, what each part needs first and which refusals apply are nodes and links in the same store, read from there by the page and by your AI. There is no second copy of the guide in code.

**What Relate does for it.** The store declares 41 named constraints (`src/intendora/schema.py`), so a rule holds whoever writes, the page or an AI. Examples: `one_node_per_position_under_a_parent` (one square per place), `a_link_needs_a_reason` (every link says why), `a_node_has_one_successor` (one thing comes next) and `a_command_is_recorded_once` (a repeated request is answered, not done twice). A write that breaks a rule is refused with the rule's name and nothing is kept. Every write goes through one thread, inside one transaction, so writes never interleave; a second program that tries to write is refused with `storage locked`. Backups copy the folder while the store stays open, then prove the copy opens with every node and constraint (`intendora backup`). Your AI reads and writes through the same operations as the page, under the same constraints, and through a privacy filter you control in Settings.

**See a real store.** The two demo grids are committed as Relate stores, `demo/store-build` (38 nodes: the plan for building Intendora) and `demo/store-doug` (16 nodes: Doug's grid, with three weeks of synthetic history), made from `demo/build-grid.json` and `demo/doug-grid.json`. Each is under 200 KB. Both were opened read-only from a fresh clone before this release.

## Setup and run

### Run the demo (no key, no account, no AI)

From a clone of this repository, with [uv](https://docs.astral.sh/uv/) installed:

`uv run intendora demo`

It opens a finished example in your browser: the plan for building Intendora, or the grid of an invented person, Doug, a claims adjuster shipping his first paid app (ten paying users by the end of March, built by the real setup, with three weeks of lived-in history behind it), with its dates moved to today and a few things already marked done, so you see the grid in colour at once. Open a square and its Why shows the chain up to the centre goal, with the person's reason on each link. It is synthetic data, marked as such on the page, and it never touches a grid of your own: each run makes a fresh copy (see [Where the data lives](#where-the-data-lives)). Add `--grid doug` for Doug's grid, `--port <n>` to choose a port, `--no-browser` to skip opening the page. Stop it with Control-C.

Without a clone, `uvx intendora demo` does the same from the published release. `intendora start --demo` opens Doug's grid with the AI connector too, in a store kept apart from yours.

### Connect your own AI

This is the route for a grid of your own. Intendora does not call an AI itself: your AI app (Claude Code, Claude, ChatGPT and others) asks the questions through a connector, and uses your own account with it. No key is shared with anyone.

Open a terminal first. On Windows, open the Start menu, type PowerShell and press Return. On a Mac, press Command-Space (Spotlight), type Terminal and press Return. Then type this and press Return:

`uvx intendora`

On a Linux server you reached with ssh, `uvx` is usually missing, and curl must be installed first (on Ubuntu: `sudo apt-get install curl`). Then run `curl -LsSf https://intendora.sursora.com/install.sh | sh`. It installs uv and Intendora, then the questions start by themselves.

Supported: macOS (Intel and Apple silicon), Linux on 64-bit x86 or ARM, and Windows on 64-bit Intel or AMD. Not supported: 32-bit ARM (an older Raspberry Pi, for example) and Windows on ARM.

ChatGPT Free does not accept connectors, so it cannot be connected: use Claude or a paid ChatGPT plan, or look at the example first with `uvx intendora demo`.

No uv? On macOS or Linux: `curl -LsSf https://intendora.sursora.com/install.sh | sh` · on Windows, in PowerShell: `powershell -ExecutionPolicy ByPass -c "irm https://intendora.sursora.com/install.ps1 | iex"`

It asks you a few questions (where it runs and which AI you use), connects that AI for you, and ends with the one message to send your AI: `Set up my Intendora`. Next time, the same command starts it with no questions; `intendora connect` connects another AI. Stop it with Control-C.

Intendora runs on your computer while it is awake and its terminal is open; if your phone cannot reach it, run `intendora` there again. On an AI app on your computer (Claude Code, Claude Desktop), the page opens on that computer only; for the phone, run `intendora connect` and choose Claude on the web, which gives Intendora an address your phone can open.

Run Intendora on a computer only you use: the page on 127.0.0.1 trusts every program on it.

<details><summary>Like to read the script first, or do it by hand?</summary>

Open the script's address in a browser to read it first. The script is short: it installs uv (Astral's tool that runs Python apps, pinned to one version), then Intendora, and it never asks for administrator rights. To install it by hand instead, install uv (on macOS or Linux `curl -LsSf https://astral.sh/uv/install.sh | sh`, on Windows `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`), open a new terminal, then run `uv tool install "intendora @ https://github.com/alexandrefed/intendora/archive/refs/tags/v0.3.10.tar.gz"` and `intendora start`. From a copy of this repository, `uv run intendora` works too.

</details>

<details><summary>What it does for each AI app</summary>

**An AI app on your computer** (Claude Code, Claude Desktop, Cursor, VS Code, Gemini CLI): after a yes, and with a backup of the file it changes, the questions write the app's settings for you. By hand: `intendora connect claude-code` (or `claude-desktop`, `cursor`, `vscode`, `gemini-cli`) prints what that app needs, with a private key shown only once: keep it to yourself. `intendora connect --list` names them all, and `intendora connect --check` shows what Intendora detects on your computer without changing anything.

**An AI app on the web or your phone** (Claude and ChatGPT; Grok, Perplexity and Le Chat if they let you add a connector of your own; Gemini on the web does not, as far as we know): these run on their companies' servers, so they cannot reach a program on your computer by themselves. The questions give your Intendora a public address that only your signed-in AI can use. It comes from Tailscale Funnel if you already use Tailscale, or from a free ngrok account (install ngrok from [ngrok.com/download](https://ngrok.com/download), sign up, and keep your authtoken and your static domain, which looks like `quiet-otter-17.ngrok-free.dev`). Then:

1. The questions print the address to use, ending in `/mcp`. In your AI app, add a connector named Intendora with that address (in Claude: Plugins, then Add; in ChatGPT, which needs a paid plan for this: Plugins, Add, Add custom MCP server, tick I understand, Create, then Connect). Added once on the web, the connector also works in the desktop and mobile apps of the same account.
2. The app opens a sign-in page (ngrok may first show a warning page: choose Visit Site); press Connect. A one-time code shows on your Intendora page on this computer, and in your terminal. Type it there.
3. In a new chat, pick Intendora (in ChatGPT, from the + list, near its bottom) and send one message: `Set up my Intendora`.

Keep the terminal open and your computer awake while you use it. Web AIs only reach a public address on the standard https port, so Funnel takes port 443 of your computer's Tailscale name: if you already serve something there, the questions use ngrok instead.

**On a server** (a VPS you reached with ssh): the address comes from Tailscale Funnel, from ngrok, or from your own domain, in which case the questions print the Caddy block to add to your server, forwarding the whole domain to Intendora's public port. When systemd is there, they also offer to install Intendora as a service that starts again by itself, and the one-time sign-in codes appear in that service's log; `intendora service --remove` stops the service. When Intendora runs in the background (tmux, nohup or a service) and the sign-in code does not show in your terminal, read it in `signin-codes.log`, in the data folder; only you can read that file. Without systemd (a container, a minimal image) no service is offered, Intendora says it will stop when the ssh session ends, and shows how to keep it running with tmux (`tmux new -s intendora intendora start`) or nohup (`nohup intendora start > intendora.log 2>&1 &`).

**On another computer on your network** (not the one you chat on): the address is private, through Tailscale, so nothing is open to the internet. On your own computer, run `uvx intendora connect <app> --to <address>` with the address the questions printed.

**On your phone** (optional): open the public address (the one without `/mcp`) in the phone's browser, press `Show a code on my computer`, and type the code that then shows on the Intendora page on that computer or in its terminal (it works once, for 10 minutes); the phone stays signed in. Add it to your home screen and it opens like an app. `intendora phones` lists the phones signed in, and signs one out.

ChatGPT Free and Microsoft Copilot do not accept connectors today. Use one of the apps above.

</details>

## Where the data lives

- **Your graph:** one folder, named by `INTENDORA_HOME` if you set it, otherwise `~/Library/Application Support/Intendora` on macOS, `%APPDATA%\Intendora` on Windows, and `~/.local/share/intendora` on Linux. The store is the `store` folder inside it; backups and exports go beside it. Nothing leaves your computer except what your own AI app is shown through its tools. When the setup is finished your AI tells you the three names and where each one is: the app (the page you open on your phone and add to your home screen, at its app address), the connector (the address your AI apps use, ending in `/mcp`, the connector address) and your graph (this folder). The app address is the public address when phones sign in there; if your page lives elsewhere (a Tailscale address, for example) set `INTENDORA_APP_URL` to it, an `http` or `https` address with no trailing path needed. When no app address is known, the AI says so and never guesses one.
- **The committed demo stores:** `demo/store-build` and `demo/store-doug` in this repository, a few hundred kilobytes in all. They are only ever copied, never opened for writing by the demo.
- **`intendora demo`:** a fresh copy of the grid each time, in `var/demo-store` inside the repository when you run it from a copy of the source, or in a `demo` folder inside the data folder above when installed (`INTENDORA_DEMO_VAR` names another place). The copy is replaced on the next run.
- **`intendora demo` and the date:** it dates the copy to the machine's day; `INTENDORA_TODAY=YYYY-MM-DD` names another day (a malformed value stops the command and names the setting).
- **`intendora start --demo`:** a separate `demo-store` folder beside your own `store`, with its own phone sign-ins. Your grid is never opened.

### Connect other agents

One connector address serves several AI apps: run `intendora connect <app>` for each one, and each shows you its own line to paste. Each app you connect can know where you are with your goals; connect more at any time.

## Built with AI, and when

Intendora was built with AI tools: Claude Code, with Claude models (mostly Sonnet and Opus) writing code and tests, and its author deciding what to build and reviewing the results. Commits made with them say so in their messages. The repository's first commit is dated 22 November 2026, inside the contest window that opened on 11 November 2026, and all the code here was written after it. Each release builds on the one before it, and [CHANGELOG.md](CHANGELOG.md) lists what changed in each.

## How it works

```mermaid
flowchart LR
    you(["You"])
    ai["Your AI app<br/>Claude, ChatGPT, Cursor…"]
    app["Intendora<br/>on your computer"]
    grid[("Your grid<br/>a Relate store, one folder")]
    you -- "talks with" --> ai
    ai -- "connector: reads the script,<br/>saves your answers at once" --> app
    you -- "marks Done,<br/>in the browser or on the phone" --> app
    app --> grid
```

1. **Your AI asks, one question at a time.** The setup is a script of short questions (your goal, how you will know it is done, the eight pillars, the first steps, the Habits). The AI reads one question, says in a line why it is asked, and saves your words at once, as you said them.
2. **Your reason is the confirmation.** Your AI saves your words at once; a link between two goals stands only with your reason, in your own words. The main goal and where things sit change in the app, by you.
3. **Each day shows what comes next.** Today's squares stand as keys under the grid, the next one raised with its Done key and a line saying why it matters, up to your main goal. A Milestone's square shows its next step and a count for today: Done records that step, and when none is left it offers Confirm reached. Every Habit is counted with its date. History shows who did what, and can undo it.

Your main goal stays in the centre until you reach it. Around it are eight pillars that serve it, each broken into milestones and steps of a few minutes. Your AI reads only what you allow (a switch in Settings), and the grid never leaves your computer.

## What you get

<table>
  <tr>
    <td width="33%" align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/phone-day.png" alt="Doug's grid on a phone, on the first opening of the day. A one-row strip offers last night and yesterday. Under the grid, the next square, a Habit, is a raised key ringed in green with its smallest version and its Done key, and a line under the tray says why it matters, up to his main goal"><br><strong>Today, at a glance.</strong> The first thing of the day, and the whole grid behind it.</td>
    <td width="33%" align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/phone-block.png" alt="The block of one goal, Live and taking payments, in Doug's grid: the milestone square shows its next step, its count for today and a Done key"><br><strong>One goal at a time.</strong> Open a goal to see its Milestones and Habits, and tick them off.</td>
    <td width="33%" align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/glance.png" alt="The glance view: one large Done key for the next thing, a Habit, and under it the line Nothing else today"><br><strong>The glance view.</strong> One big Done for the next thing, for the phone in your hand.</td>
  </tr>
  <tr>
    <td width="33%" align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/setup.png" alt="The first setup question of the first sitting"><br><strong>A guided setup.</strong> Answer in the app, or let your AI take you through it.</td>
    <td width="33%" align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/picker.png" alt="A goal's colour and icon sheet with eight colours and a list of icons"><br><strong>Make it yours.</strong> A colour, an icon or a photo for each goal.</td>
    <td width="33%" align="center"><strong>And under the hood</strong><br><br>Undo for ten seconds, and History for good · a weekly review · a quiet day for bad days · reminders in your calendar · backups that prove they open · an export of everything in one file</td>
  </tr>
</table>


## Questions

**Which AI apps work?** Claude (web, desktop and Claude Code), ChatGPT on a paid plan, and on your own computer Cursor, VS Code and Gemini CLI. Grok, Perplexity and Le Chat may work if they let you add a connector of your own; they are not tested. Gemini on the web does not let you add one, as far as we know. ChatGPT Free and Microsoft Copilot do not accept connectors today.

**Does it cost anything?** Intendora is free and open source (Apache 2.0). You use the AI app you already have. For a cloud AI app, the address that lets it reach your computer comes from a free ngrok account, or from Tailscale if you already use it.

**Does my data leave my computer?** Your grid is a folder on your disk. Your AI sees only what its tools return, through a filter: plans for obstacles are never shared, and your private answers (your why) only while "Let connected AIs read my why and my look back" is on in Settings.

**Can I try it without setting anything up?** Yes: `intendora demo` opens a finished example chart in your browser, on a fresh copy each time, and never touches a grid of your own.

**Where does the method come from?** <a id="where-does-the-method-come-from"></a>From goal-setting research and a few good books, kept for what works and put in plain words; the authors are on the [credits page](https://github.com/alexandrefed/intendora/blob/main/CREDITS.md). You do not need to know any of it to use the grid.

**What happens when my AI gets something wrong?** It cannot make anything final. It saves your words as you said them, a refused write says why in plain words, and every change it makes is marked as the AI's in History, where you can undo it.

## Settings read from the environment

`INTENDORA_HOME` (the data folder), `INTENDORA_DEMO_VAR` (where `intendora demo` keeps its copy), `INTENDORA_TODAY` (the day `intendora demo` is dated to), `INTENDORA_AGENT` (the agent name on the command line) and `INTENDORA_STEP_LOG` (a file path: the setup tools append one JSON line per read and per save, `{at, door, suggested, saved}`, to follow what an AI was offered and what it kept; nothing is written when it is unset).

## Settings for tests

Five settings exist only so the checks can run the real command against a stand-in; none is for a person to use. They are read in one file, `src/intendora/seams.py`, which says what each replaces and why it has to be set in the environment (the checks run the tunnel command, `start` and `service` as child processes, which a function argument cannot reach): `INTENDORA_SHARE_START_COMMAND` (the command the tunnel command starts in place of `intendora start`), `INTENDORA_ADDRESS_CHECK_BASE` (the base the own-address check asks in place of `https://<host>`), `INTENDORA_PROXY_SLOW_AFTER` (seconds before the tunnel command says the proxy is slow), `INTENDORA_TAILSCALE_APP_BINARY` (the Tailscale command used when none is on the PATH) and `INTENDORA_SERVICE_HEALTH_WAIT` (seconds `intendora service` waits for the started service).

## Commands

Everything from here on is the reference, for people who run Intendora from its source or want the details. Installed, the commands are `intendora …`; from a copy of the source, they run through `uv run` as below.

```
uv run intendora demo [--grid build|doug]          # a fresh copy of a demo grid, dates moved to today; nothing of yours is touched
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
  ops/         the functions that write (events, nodes, links, settings)
  loader.py    load_grid and load_file
  web/         the service (Starlette) and the page: web/app.py, web/static/
  ops/page_grid.py  the page's read
  cli/         the `intendora` command
```

## The page

`./run` serves the 3x3 around the centre, with positions running clockwise from the top-left, and "open its grid" on any square that has children. The same data is at `/api/grid` and `/api/grid/<id>` as JSON: nine blocks of nine cells in reading order. A Done button on a square records it and an Undo button takes it back for ten seconds; only the squares that changed are repainted.

## Connecting an AI on your network

`intendora connect-ai --name <name>` prints a private token once. An AI on your own network connects to `http://<this machine>:8771/mcp` as an MCP server over streamable HTTP, sending the token as `Authorization: Bearer <token>`. The connector lives in the same service as the page, so it answers only the devices and hosts the page answers. Every tool result passes through one filter that removes obstacle plans always, and your private answers while "Let connected AIs read my why and my look back" is off. Disconnecting an AI in the app refuses its token on the next call.
