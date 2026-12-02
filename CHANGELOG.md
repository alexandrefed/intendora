# Changelog

All notable changes to Intendora are written here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the version numbers follow [Semantic Versioning](https://semver.org/).

## [0.2.2] - 2026-12-02

### Added
- A code of conduct, issue forms for bugs and ideas, a pull request template, and a private route for security reports from the issue page.
- A recorded decision: the store's format moved with Relate 1.5.0, and going back past that change means restoring the backup made before it.

### Changed
- The one-line installers check uv's own installer against a fixed SHA-256 fingerprint before running it; if it does not match, or the computer has no tool to check it, nothing is installed and the by-hand route is shown.

### Fixed
- When the ngrok key saved on your computer no longer works (for example after you reset it on the ngrok website), the guided first run now takes the new key you type and starts: before, ngrok kept using the dead saved key and the new one was refused every time.
- A key you just typed that ngrok refuses is now named as the key you typed, not as the one saved on your computer.
- The offer to save a new ngrok key in ngrok's own settings now comes only after ngrok has accepted it.

## [0.2.1] - 2026-12-02

### Fixed
- On a laptop-sized screen, a Milestone's panel now shows every key: Why and History used to be cut off below the window and could not be tapped.

### Changed
- Internal tidying with no change to how Intendora works: test data the checks rely on repaired, unused lint suppressions removed.

## [0.2.0] - 2026-12-02

### Added
- A guided first run: `uvx intendora` asks a few questions and connects your AI app for you.
- Every place it can run: your own computer, a server you reach with ssh, or another computer on your network. AI apps on the web and your phone reach it through Tailscale Funnel, a free ngrok address or your own domain.
- A background service for servers, so Intendora keeps running and starts again after a restart.
- A path for people who have no goal yet: your AI helps you find one, and it goes in the centre once you have it.
- Any AI can ask the chain from a piece of work up to your centre goal, with your reason on each link (`goal_chain`).
- A pause to look back after you reach a goal, your sharpest hours of the day, and a worst-day list for low days.
- A colour, an icon or a photo for each goal.
- Undo right after you press Done, and a line that tells you when the day has refreshed.
- A new README, with pictures, a start-here section and a list of questions people ask.
- A changelog, a contributing guide, a security policy and a credits page.

### Changed
- `intendora share` is folded into `intendora connect` and the guided first run.
- The squares of a block are all the same size, and the grid fits the screen on a second opening.
- Refusals are written in plain words, and appear next to the key you pressed.
- The page keeps working offline and offers the new version when one is ready.
- The graph database, Relate, is now version 1.5.

### Fixed
- An AI app you disconnected and then connected again can write to your grid once you approve it, instead of staying read-only.
- An empty message line no longer leaves an empty dark pill under the date.
- Several wording and layout slips on the setup screens and the review screens.

### Security
- The Claude Desktop bridge is pinned to a fixed version.
- Your data folder and the key files in it are private to your user, and exports and photos are written private from the start.
- A web address with dot segments, however it is spelled, never opens a page without a sign-in.

## [0.1.2] - 2026-11-28

### Added
- Publishing to PyPI when a version tag is pushed, through trusted publishing, with no stored token.
- Two demo grids to look at: the plan for building Intendora itself, and Shohei Ohtani's 2010 chart.

### Changed
- The look of the page now comes from one file of design values.
- The installers carry a marker so the pinned `uv` version can be kept up to date.

## [0.1.1] - 2026-11-27

### Fixed
- The installers print the starting line without a stop key.

## [0.1.0] - 2026-11-27

### Added
- The first release: a goal grid of nine blocks of nine squares, kept in an embedded graph database on your own disk.
- A page for your phone and your computer, with a Done key on each habit and step.
- A server your AI app can connect to, so it can propose goals and steps and you confirm each one.
- Installers for macOS, Linux and Windows.

[0.2.2]: https://github.com/alexandrefed/intendora/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/alexandrefed/intendora/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/alexandrefed/intendora/compare/v0.1.2...v0.2.0
[0.1.2]: https://github.com/alexandrefed/intendora/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/alexandrefed/intendora/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/alexandrefed/intendora/releases/tag/v0.1.0
