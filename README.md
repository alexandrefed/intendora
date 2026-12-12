<p align="center">
  <img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/src/intendora/web/static/icons/icon-192.png" width="64" height="64" alt="Intendora's icon: a small grid of squares">
</p>

<h1 align="center">Intendora</h1>

<p align="center">
  <strong>Set your goal. Do your Squares. Reach it.</strong>
</p>

<p align="center">
  <a href="https://github.com/alexandrefed/intendora/tags"><img src="https://img.shields.io/github/v/tag/alexandrefed/intendora?label=release" alt="Latest release"></a>
  <a href="https://github.com/alexandrefed/intendora/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue" alt="License: Apache 2.0"></a>
  <a href="https://pypi.org/project/relate-db/"><img src="https://img.shields.io/badge/built%20on-Relate-6B4FA3" alt="Built on Relate"></a>
</p>

https://github.com/user-attachments/assets/9a66599a-baf9-4fc5-afa5-f8047e4ba8aa

<p align="center"><em>What Intendora is, in two minutes. <a href="https://youtu.be/0zqZPGzgKCs">YouTube</a></em></p>

Inspired by the Harada method and other goal practices, build your daily 9x9 grid to achieve your ambitions.

```
uvx intendora demo    # a finished example: no key, no account, no AI
uvx intendora         # your own grid: several questions, then it connects your AI
```

No uv yet? [Setup and run](#setup-and-run) has a one-line command for each system. To look around first, [Try it](#try-it) says what a few minutes can show.

<p align="center">
  <a href="#use-case">Use case</a> ·
  <a href="#how-you-get-there">How you get there</a> ·
  <a href="#in-the-app">In the app</a> ·
  <a href="#try-it">Try it</a> ·
  <strong>For the judges:</strong>
  <a href="#how-it-uses-relate">How it uses Relate</a> ·
  <a href="#setup-and-run">Setup and run</a> ·
  <a href="#where-the-data-lives">Where the data lives</a> ·
  <a href="#built-with-ai-and-when">What it uses</a> ·
  <a href="#commands">Commands</a>
</p>

## Use case

**Who it is for.**

- If you have ambitions, but they stay as such.
- If you struggle to picture where you want to be.
- Or if you can picture it, but the days seem to fly and it doesn't feel like getting closer.

Then this app will help you bring focus, set your goal if you haven't, and break it into pieces to give you control over your destiny.

**What it does.** Your main goal goes in the centre of a 9x9 grid and stays there until you reach it. Around it are eight pillars that serve it, each linked to the main goal with your reason and broken into Milestones, Quests and Habits, down to Steps of a few minutes. Your AI asks the questions; you decide every answer. Each day then shows today's Squares. Your grid stays in one folder on your computer, as a Relate graph. Also there: Undo for ten seconds and History for good, a weekly review, a quiet day for bad days, reminders in your calendar, a colour or an icon for each pillar, backups that prove they open, and an export of everything in one file.

**Who it is not for.** It is not for teams, and not for anyone who wants an AI to choose their goal. If you already know where you are going and how, you do not need it. If you enjoy tuning your productivity setup, it will bore you. It is no magic trick, just a tool, and a real mentor may do this better.

**It takes time to get there.** A grid that is full and running, like the one below, is not one evening's work. The first sitting with your AI takes about 1 - 1.5 hours and gives you your main goal, your pillars and tomorrow's first Squares. The rest fills in over days and weeks, as you break each pillar down and do its Squares.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/grid-through-the-days-dark.gif">
    <img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/grid-through-the-days.gif" alt="An invented person's 9x9 grid over several days. On the first day only the gold main goal and one pillar stand in it. Each day new squares appear, and each day the squares of that day go from their morning colour to green by the evening, until all eight pillars and their blocks are filled" width="560">
  </picture>
</p>

<p align="center"><em>You fill per your needs, in the morning the Squares are reddish with colors based on priority and as you do the Squares through the day it gets green. You can use the Eisenhower Matrix prioritization (Important / Urgent or not).</em></p>

## How you get there

Three steps. Each one has its screens in the app at the bottom of this page: [In the app](#in-the-app).

### 1/3. One main goal, eight pillars

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/explain-main-goal-and-pillars-dark.gif"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/explain-main-goal-and-pillars.gif" alt="A drawing: the gold main goal appears alone in the centre, the eight pillars arrive around it one by one, then one pillar opens as its own 3x3" width="480"></picture></p>

Your own AI asks you the questions, one at a time, and saves your answers in your words. Your main goal goes in the centre and stays there until you reach it. Around it stand the eight pillars that hold it up, each linked to the main goal by your own reason. A **lasting pillar** is kept up for good, like your health or your craft. A **finishing pillar** has a finish line: you reach it once and confirm it, and the next one takes its square.

### 2/3. Inside a pillar

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/explain-inside-a-pillar-dark.gif"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/explain-inside-a-pillar.gif" alt="A drawing: a Step, a Quest, a Milestone and a Habit appear around a pillar, each with its name; then they form a chain from Steps to the Milestone, the pillar and the main goal, with a reason beside each arrow" width="480"></picture></p>

Each pillar opens as its own 3x3. Four kinds of squares live in it:

- A **Step** is one action of a few minutes, done once.
- A **Quest** is a short series of Steps with one result.
- A **Milestone** is a finish line someone could check, with a date. In its pillar's 3x3, its square shows the next Step toward it.
- A **Habit** is something you repeat, with a written minimum for bad days (we all have those).

Steps lead to a Milestone, the Milestone to its pillar, the pillar to your main goal, and every link carries the reason you gave.

### 3/3. One day

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/explain-one-day-dark.gif"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/explain-one-day.gif" alt="A drawing: today's keys under a small grid; Done is pressed on a Step, its square turns green and the next Step takes its place; then a Habit counts 1 of 2" width="480"></picture></p>

Each day shows a few Squares: the next thing on each pillar you are working on now, a few minutes each. Do one, press Done, and it turns green. The next morning a Habit starts again, and a Milestone shows its next Step. No streaks, no score.

### How long it takes, and what your AI does

| When | What happens | Time |
|---|---|---|
| The first sitting | Your main goal, your eight pillars, the first pillar broken down, tomorrow's first Squares | 1 h to 1 h 30 (or more) |
| The next three mornings | A few short questions each | 5 minutes |
| Each week | A review: what moved, what to break down next | 15 minutes |
| Each day | Your Squares | a few minutes each |

Your AI asks the questions the goal practices align on, so you do not spend hours reading them. What you control, and how:

- **The method.** It comes from several goal setting practices, but you can always ask your AI to tweak the process the way you want. The grid's own rules still hold: one main goal, a reason on every link.
- **What it understood.** It says it back to you so you can correct it in your own words.
- **Suggestions.** It suggests only when you ask. Your thinking process matters more, so you should ask for help or options only after you put in the effort.
- **What is saved.** Nothing you did not say or confirm.
- **The pace and the order.** "Not yet known" is always an answer, and you can open any part when you want it.

## How it uses Relate

**Mode: directory.** The grid is a Relate store kept as a folder on disk, opened by the same Python process that serves the page (embedded: there is no database server). It is not an in-memory store, and not a single file.

**Why this mode.** A person's goals have to survive a restart, a power cut and a backup, so the store must live on disk. A folder lets one copy command back it up while it stays open, and lets a judge open a committed store with no setup. Embedded means nothing to install or run beside the app, which matters for someone who is not an engineer.

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/explain-how-it-uses-relate-dark.gif"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/explain-how-it-uses-relate.gif" width="720" alt="A piece of Doug's grid inside its Relate store, a folder on disk, shown in nine steps. The main goal, two pillars, a Milestone with a Step, and a Habit are nodes. Each link says supports and holds Doug's own reason. One Done writes one event on the Habit. The day view asks the store for the day's events that nothing reversed and gets back today's squares."></picture></p>

<p align="center"><em>The same nine steps, at your own pace, with Previous and Next: <a href="docs/how-it-uses-relate.html"><code>docs/how-it-uses-relate.html</code></a> (open the file in a browser).</em></p>

**What the graph models.** A goal tool is a graph by nature, so the graph is the product, not a store behind it.

**Nodes** are the things in the plan.
- Goal, Milestone, Quest, Step and Habit, plus Notes for words that have no goal behind them yet.
- Each one has its own square (1 to 8) on its link to its parent, and the main goal sits in the centre.
- A pillar is either lasting (kept up for good) or finishing (it has a finish line, and the next pillar then takes its square).

**Links** carry the meaning.

| Link | What it says |
|---|---|
| `SUPPORTS` | "This helps that goal", and holds the person's reason |
| `REQUIRES`, `BLOCKS` | What depends on what, each with a reason too |
| `FOLLOWS` | What comes next after a reached goal or milestone: from the next one to the one it follows, with the person's reason |

- A Step belongs to a Quest.
- A goal or milestone may support a second goal through a second link with its own reason, so the Why chain shows every path up to the main goal.
- A link that would make a loop is refused.
- A Habit hangs under a Goal only (its pillar; the main goal for the two review Habits), because a Habit goes on after the Milestone it helps reach is done.
- The 9x9 grid is drawn from these links and never stored.

**Events** record every change.
- Each Done, Undo, link and edit is an event with its time and its author (the person, or an AI).
- A square's state is read from its events, which is how History can undo a change and keep an AI's work apart from the person's.

**The setup itself is in the graph.** The setup's script lives in the same store as the plan:
- 22 parts, 90 questions, 17 rules (the setup's promises, kept on the script's own record), 6 moments (the times a part is offered), 3 starting points, 4 paths and 17 method texts.
- The links that say which part asks which questions, which part needs which first, and which questions a path adds or leaves out.
- The page and your AI read the next question from there, and `intendora guide export` writes the script out as one file.

Not everything is in the store. Two things are Python and text in this repository:
- The general instructions an AI is given with its first read (`src/intendora/content/connector.md`, shipped with the package).
- The logic that picks the next question from the script and from what is already saved (`src/intendora/ops/setup_needs.py`).

```mermaid
flowchart TB
  subgraph SCRIPT["The setup's script, stored in Relate"]
    direction LR
    SP["3 starting points"] -->|"lead to"| PT["4 paths"]
    PT -->|"add or leave out"| QS["90 questions"]
    MO["6 moments"] -->|"offer"| PA["22 parts"]
    PA -->|"ask"| QS
    PA -->|"use"| ME["17 method texts"]
    RU["17 rules"] -.->|"hold for the whole setup"| PA
  end
  subgraph PLAN["The person's plan, in the same store"]
    direction LR
    EV["94 events, one per change"] -.->|"on"| ST["9 steps"]
    ST -->|"reason"| MI["16 milestones"]
    MI -->|"reason"| PI["8 pillars"]
    QU["1 quest"] -->|"reason"| PI
    HA["3 habits"] -->|"reason"| PI
    PI -->|"reason and square"| MG["1 main goal"]
  end
  SCRIPT ==>|"each answer is saved as"| PLAN
```

*What is in one store, counted in the committed example store `demo/store-build`: the setup's script above, the person's plan under it.*

```mermaid
sequenceDiagram
  participant P as Person
  participant A as Their AI
  participant S as Intendora + Relate
  participant W as The page
  P->>A: Set up my Intendora
  A->>S: read_setup
  S-->>A: next question, what to save, the rules
  A->>P: asks it in its own words
  P->>A: answers, with the reason
  A->>S: save, reason on the link
  Note over S: Relate checks its rules.<br/>A broken one is refused by name.
  S-->>A: saved, plus the next step
  W->>S: reads the same store
  S-->>W: what was saved
  W-->>P: shows it
```

*One exchange: the person's AI reads the next question, asks it, saves the answer with its reason, and the page reads the same store.*

**What Relate does for it.** The store declares 41 named constraints (`src/intendora/schema.py`), so a rule holds whoever writes, the page or an AI. Examples: `one_node_per_position_under_a_parent` (one square per place), `a_link_needs_a_reason` (every link says why), `a_node_has_one_successor` (one thing comes next) and `a_command_is_recorded_once` (a repeated request is answered, not done twice). A write that breaks a rule is refused with the rule's name and nothing is kept. Every write goes through one thread, inside one transaction, so writes never interleave; a second program that tries to open the store while it is held is refused as locked. Backups copy the folder while the store stays open, then prove the copy opens with every node and constraint (`intendora backup`). Your AI reads and writes through the same operations as the page, under the same constraints, and through a privacy filter you control in Settings. Any AI connected to the grid can also ask what a piece of work is for: the chain up to the main goal, with the reason on each link (`goal_chain`), so an AI that does the next thing well does not lose what it is for.

**See a real store.** The two demo grids are committed as Relate stores, `demo/store-build` (38 nodes: the plan for building Intendora) and `demo/store-doug` (52 nodes: Doug's grid, with three weeks of synthetic history), made from `demo/build-grid.json` and `demo/doug-grid.json`, each under 200 KB. [Try it](#try-it) shows how to open one.

## Setup and run

Installing this for someone with an AI agent? Point the agent at [AGENTS.md](AGENTS.md): it installs and connects Intendora, then stops, and never opens the demo as the person's grid.

### Run the demo (no key, no account, no AI)

From a clone of this repository, with [uv](https://docs.astral.sh/uv/) installed:

`uv run intendora demo`

It opens Doug's grid in your browser, a fresh copy with its dates moved to today, synthetic and marked as such, never touching a grid of your own (see [Where the data lives](#where-the-data-lives)). A line at the top says who Doug is and has two keys: *See how his AI built it* steps through the turns of his first sitting, with the squares each turn saved appearing in the grid, and *Start your own* shows the one command, `uvx intendora`. Add `--grid build` to open the plan for building Intendora instead, `--port <n>` to choose a port, `--no-browser` to skip opening the page. Stop it with Control-C. Without a clone, `uvx intendora demo` does the same from the published release. `intendora start --demo` opens Doug's grid with the AI connector too, in a store kept apart from yours. [Try it](#try-it), below, says what to look at, and how to play Doug with your own AI (`uv run intendora demo --play`).

### Connect your own AI

This is the route for a grid of your own. Intendora does not call an AI itself: your AI app asks the questions through a connector, with your own account; no key is shared with anyone. Use Claude (on the web, the desktop app or Claude Code) or a paid ChatGPT plan: ChatGPT Free does not accept connectors. [Questions](#questions) lists the other apps.

Open a terminal, type `uvx intendora` and press Return. It asks you a few questions, connects your AI, and ends with the one message to send it. Pick your computer to see how to open a terminal there and which systems are supported:

<details><summary><b>On a Mac</b></summary>

Press Command-Space (Spotlight), type Terminal and press Return. Then type this and press Return:

`uvx intendora`

No uv? Run this first: `curl -LsSf https://intendora.sursora.com/install.sh | sh`

Supported: macOS on Intel and Apple silicon.

</details>

<details><summary><b>On Windows</b></summary>

Open the Start menu, type PowerShell and press Return. Then type this and press Return:

`uvx intendora`

No uv? Run this first, in PowerShell: `powershell -ExecutionPolicy ByPass -c "irm https://intendora.sursora.com/install.ps1 | iex"`

Supported: Windows on 64-bit Intel or AMD. Not supported: Windows on ARM.

</details>

<details><summary><b>On Linux, or a server you reached with ssh</b></summary>

On your own Linux computer, open a terminal, type this and press Return:

`uvx intendora`

On a Linux server you reached with ssh, `uvx` is usually missing, and curl must be installed first (on Ubuntu: `sudo apt-get install curl`). Then run `curl -LsSf https://intendora.sursora.com/install.sh | sh`. It installs uv and Intendora, then the questions start by themselves.

Supported: Linux on 64-bit x86 or ARM. Not supported: 32-bit ARM (an older Raspberry Pi, for example).

</details>

It asks you a few questions (where it runs and which AI you use), connects that AI for you, and ends with the one message to send your AI: `Set up my Intendora`. Next time, the same command starts it with no questions. `intendora connect` connects another AI app at any time; one connector address serves them all. Stop it with Control-C.

Intendora runs on your computer while it is awake and its terminal is open; if your phone cannot reach it, run `intendora` there again. On an AI app on your computer (Claude Code, Claude Desktop), the page opens on that computer only; for the phone, run `intendora connect` and choose Claude on the web, which gives Intendora an address your phone can open.

Run Intendora on a computer only you use: the page on 127.0.0.1 trusts every program on it.


**While you set up.** The first sitting takes about an hour to an hour and a half; a few short questions follow on the next three mornings and at the first weekly reviews. If you have already written your goals down somewhere, hand the notes to your AI: see Handing your notes to the setup, below.

<details><summary>Like to read the script first, or do it by hand?</summary>

Open the script's address in a browser to read it first. The script is short: it installs uv (Astral's tool that runs Python apps, pinned to one version), then Intendora, and it never asks for administrator rights. To install it by hand instead, install uv (on macOS or Linux `curl -LsSf https://astral.sh/uv/install.sh | sh`, on Windows `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`), open a new terminal, then run `uv tool install "intendora @ https://github.com/alexandrefed/intendora/archive/refs/tags/v1.0.1.tar.gz"` and `intendora start`. From a copy of this repository, `uv run intendora` works too.

</details>

Pick where your AI runs. ChatGPT Free and Microsoft Copilot do not accept connectors today: use one of the apps below, or look at the example first with `uvx intendora demo`.

<details><summary><b>An AI app on your computer</b> (Claude Code, Claude Desktop, Cursor, VS Code, Gemini CLI)</summary>

After a yes, and with a backup of the file it changes, the questions write the app's settings for you. By hand: `intendora connect claude-code` (or `claude-desktop`, `cursor`, `vscode`, `gemini-cli`) prints what that app needs, with a private key shown only once: keep it to yourself. `intendora connect --list` names them all, and `intendora connect --check` shows what Intendora detects on your computer without changing anything.

</details>

<details><summary><b>An AI app on the web or your phone</b> (Claude, ChatGPT and others)</summary>

Claude and ChatGPT; Grok, Perplexity and Le Chat if they let you add a connector of your own; Gemini on the web does not, as far as we know. These run on their companies' servers, so they cannot reach a program on your computer by themselves. The questions give your Intendora a public address that only your signed-in AI can use. It comes from Tailscale Funnel if you already use Tailscale, or from a free ngrok account (install ngrok from [ngrok.com/download](https://ngrok.com/download), sign up, and keep your authtoken and your static domain, which looks like `quiet-otter-17.ngrok-free.dev`). Then:

1. The questions print the address to use, ending in `/mcp`. In your AI app, add a connector named Intendora with that address (in Claude: Plugins, then Add; in ChatGPT, which needs a paid plan for this: Plugins, Add, Add custom MCP server, tick I understand, Create, then Connect). Added once on the web, the connector also works in the desktop and mobile apps of the same account.
2. The app opens a sign-in page (ngrok may first show a warning page: choose Visit Site); press Connect. A one-time code shows on your Intendora page on this computer, and in your terminal. Type it there.
3. In a new chat, pick Intendora (in ChatGPT, from the + list, near its bottom) and send one message: `Set up my Intendora`.

Keep the terminal open and your computer awake while you use it. Web AIs only reach a public address on the standard https port, so Funnel takes port 443 of your computer's Tailscale name: if you already serve something there, the questions use ngrok instead.

</details>

<details><summary><b>Intendora on a server</b> (a VPS you reached with ssh)</summary>

The address comes from Tailscale Funnel, from ngrok, or from your own domain, in which case the questions print the Caddy block to add to your server, forwarding the whole domain to Intendora's public port. When systemd is there, they also offer to install Intendora as a service that starts again by itself, and the one-time sign-in codes appear in that service's log; `intendora service --remove` stops the service. When Intendora runs in the background (tmux, nohup or a service) and the sign-in code does not show in your terminal, read it in `signin-codes.log`, in the data folder; only you can read that file. Without systemd (a container, a minimal image) no service is offered, Intendora says it will stop when the ssh session ends, and shows how to keep it running with tmux (`tmux new -s intendora intendora start`) or nohup (`nohup intendora start > intendora.log 2>&1 &`).

</details>

<details><summary><b>Intendora on another computer on your network</b> (not the one you chat on)</summary>

The address is private, through Tailscale, so nothing is open to the internet. On your own computer, run `uvx intendora connect <app> --to <address>` with the address the questions printed.

</details>

<details><summary><b>The page on your phone</b> (optional)</summary>

Open the public address (the one without `/mcp`) in the phone's browser, press `Show a code on my computer`, and type the code that then shows on the Intendora page on that computer or in its terminal (it works once, for 10 minutes); the phone stays signed in. Add it to your home screen and it opens like an app. `intendora phones` lists the phones signed in, and signs one out.

</details>

<details><summary><b>Handing your notes to the setup</b></summary>

If you have already written down or talked through your goals somewhere else (a summary from another chat, a notes file), hand it to your AI at any point of the setup: paste it or attach the file and say so. The AI reads all of it and matches it against the whole map of the setup's questions (its `read_setup_questions` tool), tells you in one short message what it found for each question, in your own words, and saves it when you say yes; where your notes say nothing it asks as usual, and at the end it tells you what came from your notes and what is still open.
To make such a file from a graph you already have, run `uv run intendora notes --store <dir>`: it writes one Markdown file (the main goal, the pillars with their reasons, and what sits under each, with dates, smallest versions and cues, plus your settings) into `exports` beside the store, or where `--out <file>` says. Inside an AI session (Claude Code, for instance) add `--as-person`, to say the words are your own; the command refuses without it.

</details>

## Where the data lives

- **Your graph:** one folder, named by `INTENDORA_HOME` if you set it, otherwise `~/Library/Application Support/Intendora` on macOS, `%APPDATA%\Intendora` on Windows, and `~/.local/share/intendora` on Linux. The store is the `store` folder inside it; backups and exports go beside it.
- **What leaves it:** only what your own AI app is shown through its tools, and through a filter: plans for obstacles are never shown, and your private answers (your why and your look back) only while "Let connected AIs read my why and my look back" is on in Settings. An AI app on the web runs on its company's servers, so what it is shown goes there, as in any chat.
- **The three names your AI gives you at the end of the setup:** the app (the page you open on your phone and add to your home screen), the connector address (what your AI apps use, ending in `/mcp`) and your graph (this folder).
- **The committed demo stores:** `demo/store-build` and `demo/store-doug` in this repository, a few hundred kilobytes in all. They are only ever copied, never opened for writing by the demo.
- **`intendora demo`:** a fresh copy of the grid each time, in `var/demo-store` inside the repository when you run it from a copy of the source, or in a `demo` folder inside the data folder above when installed (`INTENDORA_DEMO_VAR` names another place). The copy is replaced on the next run, and dated to the machine's day.
- **`intendora start --demo`:** a separate `demo-store` folder beside your own `store`, with its own phone sign-ins. Your grid is never opened.

The settings read from the environment (`INTENDORA_APP_URL`, `INTENDORA_TODAY` and the others) are in [docs/reference.md](docs/reference.md).

## Updating

Your grid is the `store` folder in the data folder (see [Where the data lives](#where-the-data-lives)); an update never replaces it. When a newer release changes how the store is laid out, the store is brought up to date as Intendora starts, after a copy of it named `before-migration-…` is made in the backup folder. If that update fails three times in a row, Intendora stops with a message and your data unchanged. A store made by a newer release is refused by an older one, so do not go back to an older release once a newer one has started on your store.

- **`uvx intendora`:** run `uvx intendora@latest` to start the newest release; `uvx intendora` may reuse the copy it already has.
- **Installed with the one-line command or `uv tool install`:** run the one-line command again (`curl -LsSf https://intendora.sursora.com/install.sh | sh`, or the PowerShell line). The script installs the release it names with `uv tool install --upgrade`, so it replaces the one you have, then starts Intendora. Stop a running Intendora first (Control-C).
- **A clone of this repository, run with `uv run`:** run `git pull`, then `uv run intendora` as before; uv brings the environment up to date from `uv.lock` by itself. Release notes are in [CHANGELOG.md](CHANGELOG.md).
- **The background service** (installed by the questions on a Mac or a Linux server): to stop it and take it away, run `intendora service --remove`; your data is untouched.

## Questions

**Which AI apps work?** Claude (web, desktop and Claude Code), ChatGPT on a paid plan, and on your own computer Cursor, VS Code and Gemini CLI. Grok, Perplexity and Le Chat may work if they let you add a connector of your own; they are not tested. Gemini on the web does not let you add one, as far as we know. ChatGPT Free and Microsoft Copilot do not accept connectors today.

**Does it cost anything?** Intendora is free and open source (Apache 2.0). You use the AI app you already have. For a cloud AI app, the address that lets it reach your computer comes from a free ngrok account, or from Tailscale if you already use it.

**Where does the method come from?** <a id="where-does-the-method-come-from"></a>From goal-setting research and a few good books, kept for what works and put in plain words; the authors are on the [credits page](https://github.com/alexandrefed/intendora/blob/main/CREDITS.md). You do not need to know any of it to use the grid.

**What happens when my AI gets something wrong?** It cannot make anything final. It saves your words as you said them, a refused write says why in plain words, and every change it makes is marked as the AI's in History, where you can undo it.

## Try it

For judges, and for anyone who wants to look first. Intendora is made for weeks of use, for yourself: its value is in the daily Squares and the reasons you write, which a short visit cannot show. What a few minutes can show is how it looks once it is set up, how the setup works underneath, and what your own AI does to the graph. Only the last of these needs an AI app; none needs a key or an account of ours.

**Press around a finished grid.** From a clone of this repository, with uv installed:

```
git clone https://github.com/alexandrefed/intendora && cd intendora && uv run intendora demo
```

Doug's grid opens first: an invented person, a claims adjuster shipping his first paid app who aims at ten paying users by the end of March, his first sitting saved by the real setup on 7 December and the rest made in nine further sittings between an invented person and an AI connected to Intendora, 34 of 64 squares because that is what he honestly had, with three weeks of synthetic history. Press a Square to read its card and its why up to the main goal, press Done and then Undo, and open a pillar's 3x3. Intendora itself never calls an AI model, so there is no key to supply.

**Watch a setup, one step at a time.** In the demo, "See how his AI built it" steps through Doug's sittings with his AI: his words, the AI's, and the squares each turn saved appearing in the grid. The turns are a real exchange between a simulated Doug and an AI connected to Intendora (`demo/doug-exchange/`), and the replay is built from them (`uv run python scripts/build_doug_replay.py`), not written by hand. [`docs/graph-underneath.html`](docs/graph-underneath.html) shows the graph under a setup, one change at a time: the new node, its link and reason, the counts and the named rules Relate checked. It is a single file: open it in a browser from the clone, with no server and no outside request. It is generated from the setup's script and a real run on an empty store (`uv run python scripts/build_judge_pages.py`), not drawn by hand. It is a simplified setup: an AI that already knows you, your work and your history is likely to give a better setup than a blank one, and yours will be much richer.

**Play Doug for a few turns, with your own AI.** This needs an AI app that takes a connector (Claude Code does, with no paid plan beyond your own). Run:

```
uv run intendora demo --play
```

It puts a copy of Doug's grid in a temporary folder, serves it with the AI connector, and prints one line to paste into a terminal to connect Claude Code (for another AI app it prints the connector address and the header to add). Nothing of yours is read or written: the copy is thrown away when you press Control-C, and the committed store is never touched. Then talk to your AI as Doug, for example: "What is on my day today?", then "I shut the laptop at 7, mark it done", then "Add a step under Live and paid: call one tester, because hearing it from a user is the fastest way to learn." Watch the page change, and reload `/api/graph` on the printed address to see the graph underneath: a Done is an event on the page, not a node, so it shows in History and on the square; a step the AI adds after your yes is a new node and a new link with your reason, which `/api/graph` shows at once; a step the AI only proposes waits for you to confirm it on the page.

One tip. If your AI starts solving today's problem, say "refocus". It keeps the problem for later, comes back to the setup, and brings it back when you build the pillars. To solve it now, open a separate conversation.

**Open the committed Relate store.** Relate is `relate-db==1.6.0`, pinned in `pyproject.toml`. From the clone, this opens `demo/store-build` read-only, changes no file, and prints three titles from the plan; `demo/store-doug` opens the same way.

```
uv run python -c "from intendora.store import open_store; s = open_store('demo/store-build', read_only=True); print([r['title'] for r in s.query('MATCH (n:Node) RETURN n.title AS title LIMIT 3')]); s.close()"
```

**Read the setup's script.** The setup's questions are stored in the same Relate store as the plan. On a copy of a committed store, this writes the whole script (22 parts, 90 questions, 17 rules) as one JSON file; the copy keeps the committed store unchanged.

```
cp -R demo/store-build script-store && uv run intendora guide export --store script-store --as-person --out script.json
```

**What needs weeks** is what the tool is for: a setup with your own AI, mornings chosen from your own plan, and a Habit that holds or does not. `intendora notes` writes what a store holds as one Markdown file you can hand to your AI.

Want your own grid instead? That route connects your own AI app: see [Connect your own AI](#connect-your-own-ai).

## Remove it from your computer

If you tried Intendora and want your computer as it was before, run `intendora remove` (from a clone of the source, `uv run intendora remove`). It starts by saying what it found, and changes nothing until you answer:

- the Intendora that is running, found through the notes Intendora keeps of itself and never by its name, which it stops;
- the background service the questions may have installed, which it stops and takes away;
- Intendora's own entry in the settings of your AI apps (Claude Code, Claude Desktop, Cursor, Gemini CLI): every other line of each file stays, and a copy of the file is kept beside it until the end;
- the data folder and the demo's copy (see [Where the data lives](#where-the-data-lives)), with the size of each.

If only a demo's copy is there, it asks one question, `y/N`, and `--yes` answers it. If the data folder holds a grid of your own, it says so, suggests `intendora export --out-dir "<a folder of yours>"` first (the `exports` folder inside the data folder goes with the rest), and wants you to type the word `remove`; `--yes` does not skip that. `--dry-run` prints what it found and changes nothing.

It takes away only what Intendora made: it refuses a data folder that is your home folder, a root or not Intendora's, and a file in the data folder that is not Intendora's stays where it is.

The last line it prints is the one thing it cannot do while it runs, drop the downloaded program, and it prints only the line for how you ran it: `uv cache clean intendora` after `uvx intendora`, `uv tool uninstall intendora` after the one-line install, `pipx uninstall intendora`, `python -m pip uninstall intendora`, or, from a clone, removing that folder. It leaves uv itself, uv's cache and the Python versions uv downloaded, a `.vscode/mcp.json` you pasted into a folder of yours, what your browser saved for the address 127.0.0.1, and anything of your own in an AI app's settings or in ngrok or Tailscale; it names each of these when it ends. If something still answers that it has no record of (a start from before this command existed), it keeps your folders and says how to stop it.

## Built with AI, and when

Intendora was built with AI tools: Claude Code, with Claude models (mostly Sonnet and Opus) writing code and tests, and its author deciding what to build and reviewing the results. Work started on 22 November 2026, inside the contest window that opened on 11 November 2026, and all the code here was written after it. This public repository receives one commit per release, named after its version, so its history starts with Intendora 0.1.0 on 27 November 2026; the day-by-day history is kept in the author's private repository. Each release builds on the one before it, and [CHANGELOG.md](CHANGELOG.md) lists what changed in each.

**What it uses, in one place.**

| | What Intendora uses |
|---|---|
| Data | Relate (`relate-db` 1.6.0), directory mode: the only place anything is kept |
| Relate features | Property graph with labels and typed links · Cypher queries · constraints that refuse a write that breaks a rule |
| AI connector | FastMCP |
| Page | Starlette and Uvicorn · Phosphor icons |
| Install and run | uv |
| Address for a web AI app (optional) | ngrok or Tailscale |
| AI model, provider, key | None. Intendora calls no AI itself; the AI is the app you already use. A judge enters no key anywhere. |

## Commands

Installed, the commands are `intendora …`; from a copy of the source, they run through `uv run` as below.

```
uv run intendora demo [--grid build|doug]          # a fresh copy of a demo grid, dates moved to today; nothing of yours is touched
uv run intendora demo --play                      # Doug's copy with the AI connector in a temporary folder: one line connects your AI; thrown away at Control-C
uv run intendora start [--demo] [--port <n>] [--no-browser]   # everything: the store, the page and the AI connector (the default command)
uv run intendora connect <app> | --list              # connect an AI app (a private key, shown once)
uv run intendora remove [--dry-run] [--yes]        # take Intendora and everything it made off this computer; says what it found first and asks
uv run intendora phones [--demo] [--sign-out <id> | --sign-out-all]   # the phones signed in to your grid, or sign them out
uv run intendora tasks-check --adapter obsidian --path <folder>   # the tasks in a notes folder that point at an archived or missing goal
uv run intendora check <file.json>                 # is the file valid? exit 0, or 2 with each problem's path and rule
uv run intendora load <file.json> --store <dir> [--retire-missing]   # check the whole file, then write it
uv run intendora serve --store <dir> [--allow-host <name>]   # the page at http://127.0.0.1:8771/ (or ./run)
uv run intendora guide export --store <dir> --as-person [--out <file>]   # the setup's script in the store, written out as one JSON file; run it on a copy
uv run intendora backup [--store <dir>] [--label <name>] [--keep 30]   # copy the store, prove the copy opens; through the service when it holds the store
uv run intendora restore <backup folder> --store <dir>   # service stopped; the old store is kept as <dir>.before-restore-<stamp>
uv run intendora export [--store <dir>] [--out-dir <dir>] [--keep 8]   # everything in one dated JSON file (the person only)
uv run intendora notes [--store <dir>] [--out <file>]   # what the graph holds as one Markdown file to hand to your AI (the person only); inside an AI session add --as-person
uv run intendora today | done <id> | undo <event_id> | reflect   # day to day; --store <dir> runs in-process, --json prints the result
uv run intendora export-obsidian [--store <dir>] [--out-dir <dir>]   # one linked Markdown note per node, into a folder you name
uv run pytest -q                                   # the tests
```

The details (who may call and `--person-device`, the public sign-in, exit codes, the grid file `intendora-grid/1`, what is stored, the layout, the settings read from the environment) are in [docs/reference.md](docs/reference.md).

## In the app

Five short loops, each recorded on the app itself.

### 1. The whole grid

<p align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/journey-2-the-whole-grid.gif" alt="The whole 9x9 grid on a phone: the gold main goal in the centre, eight pillars around it, each repeated as the centre of its own block. A press on one pillar travels to its 3x3" width="320"></p>

### 2. Inside a pillar

<p align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/journey-3-inside-a-pillar.gif" alt="One pillar's 3x3 on a phone: the pillar in the centre, a Milestone with its date and count, a Habit and a Quest around it, each with a small Done key, and empty places that say Add here" width="320"></p>

### 3. A square opens as a card, and knows why it is there

<p align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/journey-4-a-square-is-a-card.gif" alt="A press on a Milestone opens its card: its finish line in the person's words, its date, why it matters, one green key, and small cards for the Steps inside it. A press on Toward opens the pillar it serves, and above that the main goal" width="320"></p>

### 4. One day

<p align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/journey-5-one-day.gif" alt="The day on a phone: Done is pressed on a Habit and its square turns green; Done next step is pressed on a Milestone's last Step, and its key then offers Reached?" width="320"></p>

### 5. The evening, and the next morning

<p align="center"><img src="https://raw.githubusercontent.com/alexandrefed/intendora/main/docs/images/journey-6-the-evening-and-the-next-morning.gif" alt="The same grid in the evening, with the day's squares green, then the next morning: the Habit is back to its start colour and the Milestone shows its next Step" width="320"></p>

## Contributing and license

Contributions are welcome: read [CONTRIBUTING.md](CONTRIBUTING.md) first. The method's sources are on the [credits page](CREDITS.md). Intendora is free and open source under the Apache 2.0 license.
