# Contributing to Intendora

Thank you for helping. This page tells you how to run Intendora, how to run the checks a pull request must pass, where things are, and gives you a few small first issues.

## Run it

You need [uv](https://docs.astral.sh/uv/). From a copy of this repository:

```
uv run intendora start
```

It opens in your browser. `uv run intendora demo` opens a finished example grid that never touches a grid of your own. Stop either with Control-C. The README has the rest (connecting an AI app, where your data lives).

## Run the checks

The pull-request workflow (`.github/workflows/checks.yml`) runs the linters, the unit tests, twenty named service tests and ten browser tests, on three Python versions. The whole suite is larger and runs on the maintainers' own machines, so run it before you push; these are the commands:

```
uv run ruff check .
uv run pytest tests/unit tests/service -q
```

It also runs these two, which keep the code uniform; run them before you push:

```
uv run ruff format --check .
npx --yes @biomejs/biome@2.6.10 lint src/intendora/web/static
```

The browser tests are optional. They need Playwright (`uv run playwright install chromium`) and `INTENDORA_BROWSER=1`:

```
INTENDORA_BROWSER=1 uv run pytest tests/browser -q
```

## The rules a pull request is held to

Read these, do not look for them restated here:

- [docs/coding-standards.md](docs/coding-standards.md): the rules a reviewer checks by reading.
- [docs/GLOSSARY.md](docs/GLOSSARY.md): the words the code and the page use, and what each means.
- [docs/adr/](docs/adr/): the decisions behind the bigger rules.

A change that touches how something looks or behaves comes with a test that would fail without it.

## What happens to an accepted pull request

This repository's files are published from a private source, one release at a time, and each release replaces the whole tree. A maintainer therefore carries an accepted pull request into the source by hand, and it appears here with the next release. The changelog names the author by their GitHub name, so you are credited even though the release commit does not carry your name.

## Where things are

- `src/intendora/web/routes/`: one file per route family.
- `src/intendora/mcp/`: the tools your AI app calls.
- `src/intendora/ops/`: the operations that change the grid (every write goes through one).
- `src/intendora/queries/`: the reads.
- `src/intendora/web/static/js/`: the page's own code. `square.js` draws a square: change `paintSquare` there to redraw it, and nothing else.
- `src/intendora/web/static/features/`: one file per feature, picked up automatically (the contract is in section 1 of the coding standards).
- `tests/unit`, `tests/service`, `tests/browser`: tests by kind.

## Settings that exist only for the checks

Five settings exist only so the checks can run the real command against a stand-in; none is for a person to use. They are read in one file, `src/intendora/seams.py`, which says what each replaces and why it has to be set in the environment (the checks run the tunnel command, `start` and `service` as child processes, which a function argument cannot reach): `INTENDORA_SHARE_START_COMMAND` (the command the tunnel command starts in place of `intendora start`), `INTENDORA_ADDRESS_CHECK_BASE` (the base the own-address check asks in place of `https://<host>`), `INTENDORA_PROXY_SLOW_AFTER` (seconds before the tunnel command says the proxy is slow), `INTENDORA_TAILSCALE_APP_BINARY` (the Tailscale command used when none is on the PATH) and `INTENDORA_SERVICE_HEALTH_WAIT` (seconds `intendora service` waits for the started service).

## Code of conduct

Everyone who takes part in this project is asked to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Security

For anything that could be a security problem, do not open a public issue: follow [SECURITY.md](SECURITY.md).

## First issues

Small, self-contained, each in one file. Each is a lint finding that is switched off today by a `biome-ignore` comment; the fix is to make the code clean and delete the comment, then run the Biome check above.

1. Remove the unused import `write` in `src/intendora/web/static/features/acknowledge.js` (line 4).
2. Remove the unused import in `src/intendora/web/static/features/passed_date.js` (line 5).
3. Replace the string joins with template strings in `src/intendora/web/static/js/colour.js` (line 37) and `src/intendora/web/static/js/sheet.js` (line 10).
4. Remove or use the unused `setup` variable in `src/intendora/web/static/features/weekly_review.js` (line 250).
5. Remove the unused parameter `row` of `reversing` in `src/intendora/web/static/features/history.js` (line 108).

Open an issue to say you are taking one, so two people do not do the same.
