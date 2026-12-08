# Installing Intendora for a person (instructions for an AI agent)

When a person asks you to set up or install this repo, they want to use Intendora: install it for them as below. Do not run `uv sync`, tests or linters, and do not change any code, unless they ask you to work on the code (then read CONTRIBUTING.md). Do the install and the connection, then stop: the person does the setup, with their own AI.

## How to talk to the person

Use plain words. Name only the commands the person must run themselves, and no other command name. Never show task ids, tool names, file paths, log text or error text, process ids (PID) or PATH; if something failed, say in a sentence what did not work and what you did about it.

Your shell is not a terminal. So `intendora` asks nothing there: it starts at once, with no question, and `intendora connect` with no app only lists the apps. The questions (where it runs, which AI) are for the person, in their own terminal. Everything below runs without any question.

## What Intendora is

A goal tool on the 9x9 method. One main goal sits in the centre of a grid; each day shows the few small steps that move it. It runs on the person's computer, keeps the grid in one folder, and never calls an AI itself: the person's own AI app asks the setup questions through a connector.

## 1. Install

- With uv: `uv tool install intendora`
- Without uv, macOS or Linux: `curl -LsSf https://intendora.sursora.com/install.sh | sh`. Without a terminal it ends by starting Intendora in the foreground, which blocks your shell. Run it as a background command, or stop it once it says "Starting Intendora", then start Intendora as in step 2.
- Without uv, Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://intendora.sursora.com/install.ps1 | iex"`

Supported: macOS, 64-bit Linux (x86 or ARM), 64-bit Windows on Intel or AMD. Not supported: 32-bit ARM, Windows on ARM.

## 2. Start the person's own Intendora

Run `intendora start --no-browser` as a background process: it never returns. It opens the person's own, empty grid at `http://127.0.0.1:8771`, or the next free port; its first lines name the page (`Page: http://127.0.0.1:<port>/`). Read that line; do not assume the port.

Intendora lives only while that process lives. If your session will end, say so to the person and give them the one command for their own terminal: `intendora`.

Never start the demo as the person's grid. `intendora demo` only shows an example, on a copy that is thrown away; do not use `demo.make_copy`, `app.serve` or any packaged demo for a person.

## 3. Ask which AI, then connect it

Before you connect anything, ask the person this one question, in these words, and wait for the answer:

```
Which AI do you want to do your Intendora setup with?
1. Me, in a new chat (only if you are Claude Code, Claude Desktop or Cursor)
2. Claude on the web or the Claude app
3. ChatGPT (paid plans only)
```

If you cannot take Intendora's connector, say so in one line and offer only 2 and 3.

Start Intendora first: the connect commands find it by its port. If the person chose you, connect yourself:

- Claude Code: `intendora connect claude-code --yes`. It runs `claude mcp add`.
- Claude Desktop: `intendora connect claude-desktop --yes`. The person quits Claude Desktop completely first, and needs Node.js; the command says so.
- Cursor: `intendora connect cursor --yes`. The person restarts Cursor.

Each command prints what it changed and how to undo it. Any private key it prints is shown once: pass it to the person, do not keep or paste it anywhere else.

If the person chose Claude on the web, the Claude app or ChatGPT, connect nothing: they need a public address and a sign-in only they can do, in their own terminal. Never build a tunnel yourself, and never write Python that calls the package.

## 4. Your closing message

Do not start the setup in this session: your tools for it are not loaded here. End with one message in the shape of the person's choice, in these plain words, with the blanks filled in. It is your last message: nothing comes before it in the same turn but your work, and nothing after it. Add nothing about tunnels, Tailscale Funnel, ngrok, authtokens or domains (the guide explains those when the person runs `intendora`).

The person chose you:

```
Intendora is installed and running. Open it here: <the address from the Page: line>. That address opens only on this computer, not on a phone.

Next, start a new chat with me and say: Set up my Intendora

I have to be in a new chat because my Intendora tools only load when a chat starts.
```

The person chose a web or phone app:

```
Intendora is installed. Next, run intendora in your own terminal and choose <Claude on the web, the Claude app or ChatGPT>. It walks you through the rest and shows you the address of your Intendora, on this computer and on your phone. Then, in that app, say: Set up my Intendora
```

(Here you stop your own copy first, as below, so the address comes from the person's own run of `intendora`, not from you.)

If you could not keep Intendora running, add one line with the command that starts it again: `intendora`. If something failed, add one line saying so, and nothing else.

If a copy of Intendora you started in the background would clash with the person running `intendora` themselves, stop your own copy yourself, before you give the closing message. Never ask the person to stop it, and never give them a process id.

## 5. Then stop

- Never create goals, pillars, milestones, steps or habits for the person.
- Never write to the store, never run `intendora load` or `intendora done`, never load a grid file as the person's grid, and never answer the setup's questions on the page for the person.
- Never use the demo as the person's grid.
- The setup is the person's, with their own AI: it asks one question at a time and saves the person's own words.

Until the setup is finished the page shows a line saying the grid is not set up yet. That is correct: it goes away by itself.

## Where the data lives

One folder: `INTENDORA_HOME` if set, else `~/Library/Application Support/Intendora` (macOS), `%APPDATA%\Intendora` (Windows), `~/.local/share/intendora` (Linux). The store is the `store` folder inside it. Nothing leaves the computer except what the person's own AI app is shown through its tools.

## Check that it works

- `intendora connect --list` runs and names the apps.
- `curl http://127.0.0.1:8771/api/health` (use the port from the `Page:` line) answers `"ok": true`; `"setup_complete"` stays `false` until the person has done the setup.
- `intendora backup` copies the store and proves the copy opens.

More: README.md ("Setup and run", "Connect your own AI", "Where the data lives").
