# Changelog

All notable changes to Intendora are written here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the version numbers follow [Semantic Versioning](https://semver.org/).

## [1.0.1] - 2026-12-12

Intendora 1.0.1 opens the demo on a finished grid with a replay of how it was built, adds a command that takes Intendora off a computer, fixes four places where two things were drawn on top of each other, and moves the database library to Relate 1.6.0.

### Added
- `intendora remove`: takes Intendora and everything it put on a computer away, for someone who only tried it. It says first what it found (the running Intendora, found through the notes it keeps of itself and never by name; the service; its own entry in the settings of Claude Code, Claude Desktop, Cursor and Gemini CLI; the data folder and the demo's copy, with sizes), asks one question (the word `remove` when a grid of your own is there), does it in an order that leaves nothing half running, says what it could not remove with the line that finishes it, and ends with the one line that drops the downloaded program. `--dry-run` changes nothing; `--yes` skips the question only for a demo's copy. `intendora demo --play` is stopped and its temporary copy and its Claude Code entry are taken away too. The data folder now carries a marker file (an installed demo writes it as well), and a running start or demo keeps a note of its process in a `running` folder.
- `intendora demo` now opens straight on Doug's grid; the start page that offered the plan for building Intendora, Doug's grid or the questions is gone (`--grid build` still opens the plan). A line at the top says who Doug is and has two keys: "See how his AI built it", a replay of the turns of his first sitting stepped with Previous, Next and the arrow keys beside the grid they fill, and "Start your own", which shows `uvx intendora`.
- Doug's grid, the demo's example, is now filled by a conversation: nine sittings between an invented Doug and an AI connected to Intendora, replayed step by step beside the grid they build, and a square's title uses all the room it has before it is cut.

### Changed
- `intendora demo` ends with one sentence that says where its copy stays and names `intendora remove` for the rest; `intendora demo --play` says its copy is deleted and names it too.
- The README's picture of how Intendora uses Relate is one diagram you step through, drawn in Intendora's colours.
- The database library is Relate 1.6.0 (was 1.5.0): faster graph matching, full-text search and store open, stricter checks in its query language, and no change to any word or screen a person sees. A store opened by 1.6.0 for the first time is rewritten once, by itself, in 1.6.0's format (every node, link, event and constraint stays; a backup and its restore check pass), and 1.5.0 cannot open it afterwards: going back means restoring the backup made before the move. The start-up check now names 1.6.0 and refuses 1.5.0 and every other version. A recorded decision: `docs/adr/0010-relate-1-6-0-is-another-one-way-door.md`.

### Fixed
- On a phone, the line "Tap a square to see what it is and why it is there" no longer shows over the keys of a sheet opened from Settings (Time zone, Drawings in the squares and the others): it stays under the sheet.
- In the setup, on the question that shows the paths, the "Not yet known" key now comes after the last path instead of sticking to the bottom of the screen and printing over the paths.

### For people who read the repository
- Public commits carry GitHub's no-reply address, and the README says what the public history shows: one commit per release.
- The Goal button on a square is built without inner HTML, so a square's name never passes through it.
- The checks run on Python 3.13, 3.14 and 3.15; the publish workflow refuses a tag that is not on main, publishes only for x.y.z tags and attests the build's provenance; Dependabot watches the dependencies and the actions every week.
- The code of conduct sends a conduct report through the private form first; CONTRIBUTING says what the workflow runs and what becomes of an accepted pull request.
- The method guide's and the setup script's headers no longer name internal sources and decisions (the questions and rules are unchanged); the changelog's compare links, the Production/Stable classifier and a few small metadata slips are fixed.

## [1.0.0] - 2026-12-11

Intendora 1.0.0 is the first version meant to be read, tried and judged as a whole. Since 0.3.10, a press on a square opens a card with its words, why it matters and the neighbouring cards for what comes before and after; the setup's script (2.2.8) takes notes the person hands over, keeps a problem of today for later without losing it, gives its instructions why first, and lets a person list their things as a brainstorm; the two example grids come with a finished setup and `intendora demo --play` runs one with an AI connected; two pages for judges show a whole setup and the graph underneath; small squares carry only their colour and one icon, with optional drawings; and the README is rebuilt for a reader who has never seen the app.

### Removed
- The Glance view: its menu row, its screen and its link target. `#see=glance` now opens the board with the Today tray, as `#see=today` does; Today already shows the same keys.

### Changed
- One maximum height for every square: the main goal, the pillars and a finished Step, Quest or Habit all stand at 5 px, and a square part way through its day stands in between, rounded. A raised square's side is drawn joined to its face at every corner, in the app, the icon and the README's pictures; a check refuses a side drawn apart from its square.
- The page follows the graph: when your AI, or another window, changes the store, the open page shows it within about two seconds, with one reader for every screen and less code than before. Words being typed in a box are kept.
- In the setup page, a person who has just typed their goal is no longer asked for it again "in your own words": the words they typed are kept as their own words. With an AI nothing changes.
- The Today tray gives a Milestone whose Steps are all done its "Reached?" key.
- Settings has its Back key at the top as well, and Esc takes it too.
- The dependencies are raised to their current versions, and the public checks run on Ubuntu 26.04.
- The README opens on the film and three explained steps, with the app's own screens as loops at the end.
- Visual repairs found by looking at every screen: the tap hint and the notices band no longer print over text as a screen scrolls and an empty band takes no room; Back keys follow their content; History, the weekly review and Waiting for your harvest are cut from the one slab; the main goal is gold in its own 3x3 and in the setup picture; each menu row has its own icon; History and the passed-date field are pits; Traceability rows carry a small square of their kind; History and the deep dive's audits speak in plain words; the secondary text colour is darker; the legend lists the marks the board shows; the 3x3's moves are icons of one size and its Overview key wraps instead of squeezing.
- A new walk test visits every surface of both demo grids at both sizes in both colour schemes and fails on overlapping, clipped, tiny, covered, browser-default or low-contrast text.
- No square, tile or small square carries a mark for important or urgent any more (the three strokes and the filled corner): the colour says it, and the words on the Today key and in the card. On a phone a Today key's title takes at most two lines and each quiet line one.
- A tile of an opened 3x3 shows a counted square's count ("1/3") where its kind icon was and never repeats the icon beside it; a Milestone's tile never holds the flag (its folded corner says what it is). A tile ends a text in three dots only when it is full, at a whole word.
- A board square under 48 px (the phone's, and a laptop's narrow board) is its face colour, its contour and one icon, centred: no mark, count, fill, title or doubled frame. A Habit, Step, Quest or Milestone always shows the icon of its kind. The Today badges on the board are 16 px, on a square's top-left corner, clear of every icon and of each other. A Today key's square shows the icon of its kind with its count as words under the title and none of the important or urgent marks.
- Today is the Today Tray again, as chosen: the tray of the day's keys stands under the board, with the name, a sentence about the goal and the legend at the left of the board and the chain of why the next one matters at its right (on a phone, the count in the top bar, the keys as a list, the legend last). Each key shows its own square, its priority or time in words and its own Done (the raised one wide and green, the others small, with Not today beside or under it). A count block reads how many of the day's things are done, and today's squares on the board carry small numbers that match the keys. The board is sized so the raised key and its Done are on the first screen.

### Added
- The setup's script, version 2.2.8, says why first and trusts the AI with the how: the first-goal question keeps what the person says with its typos corrected, the "I don't know" line reads how it was said, and question 5.1 lets the person list their things as a brainstorm or one by one, then says the list back with a kind for each before saving each on its own.
- Kept for later: a problem of today brought up in the middle of a question is kept as a note in the person's words and the AI goes back to the question; each kept thing is offered back once, at the pillars or at a breakdown, and to solve it now the AI suggests a separate conversation. The tray folds the kept things under one quiet line.
- `intendora demo --play` starts the demo with a finished setup (Doug's) and prints the line to connect an AI, in a copy that is deleted when it stops. Two example grids with a finished setup ship with the app.
- Two pages for judges: a replay of a whole setup, and the graph that lies under the page.
- The darker lower half is no longer drawn in any style: part way to its count a square's kind icon gives way to the kind's own drawing in Illustrated only; Plain, the default, keeps its kind icon at every count. A 3x3 tile draws its progress (a Habit's closing ring) in the free area between its words and its bottom row, never under a key or across a line of text, and leaves it out under 40 px of free area. A tile of about 90 px shows its title in two lines, its count beside a Done key, and nothing else.
- A title your AI saves is a few whole words (28 characters at most) with your own words kept beside it; a longer title, or one that ends in a cut, is refused with the fix said in plain words. The square shows the short title and its sheet shows your whole words under "In your words".
- A pillar's icon: your AI can save one from the app's own list and is told once to give each pillar one that fits it.
- Hand over your notes to the setup: at any moment the person may give their AI a summary or a file; the AI maps it to the setup's questions (the new read-only tool `read_setup_questions` lists every question with what it saves), confirms each in the person's own words, and saves it. `intendora notes` writes what a graph holds as one Markdown file to hand over. Setup script 2.2.3 (rule 16).
- A press on a square opens a card in the middle of the screen over the dimmed board, in place of the right-hand sheet and the bottom sheet. Its top is the square made big; under it the person's words, the date and why it matters; one green key and a quiet More that holds the rest, with plain words for what each does. Around it are smaller cards for what comes before, what comes next, what it leads toward and what is inside it; pressing one makes that square the card. A Done leaves the card open and shows the change at once, with the notice and its Undo above it.
- Every form, list or question a square's card opens (Add what comes after this, Reached?, Colour and icon, the form to add a square, Make live, the full list of what is inside) has a Back key at its top left that returns to the card as it was; Esc goes back one level and closes the card only from the first.
- Settings has a row "Drawings in the squares" with five choices, each shown with a small live sample square and kept on this device: Plain (the default, stored as fill; an old stored "plain" is the same choice), Dots, Ring, Bars and Illustrated. A Habit, Step, Quest or Milestone always shows the icon of its kind and shows its progress while it is part way through its count (Dots, Ring and Bars draw it in the icon's place). Plain keeps the icon at every count, the colour, the height and the count carrying the progress; Dots, Ring and Bars draw in the middle of the square, empty at nothing done (so it says how many it takes) and whole at done, with Dots and Bars holding up to five counts (past five they keep the plain icon). In Illustrated, Dots and Bars the corner count is not shown. Illustrated draws a large glyph of each kind, traced from a reference sheet, that shows the kind and the progress in itself and is whole at done with no check over it: a page inside a ring of three thick segments that fill dark one by one, a loop arrow around a pencil whose arc darkens as it closes, stairs that fill from the bottom under an outlined star that lights when all are filled, and a flag on a pole with a ball and a base that rises to the top, plus the duotone weight of the same goal icons. A square drawn under 40 px shows no progress drawing. All are vector drawings in the square's own text colour.
- `scripts/fetch_icons.py --weight duotone` builds `icons-duotone.js` from the Phosphor duotone files; the page asks for it only in the Illustrated style.
- The day says which squares fit the minutes the person has, how long each Step takes, and how many days of Steps are ready under each pillar. A save can set a Step's size and its place in the order, what is important and urgent, an evening Habit, a weekly count and the days of the week.
- The morning strip shows last night's evening Habit at the top with one Done key that records it for yesterday.
- Today folds the Notes kept for later under one quiet line that opens to them.
- Another day sets a Step aside for the rest of today and says "Moved off today" with an Undo.
- A Done the person reports through their AI earns the app's dry line, which goes back to the AI to say.
- The time zone picker finds a city without accents or capital letters and offers this device's zone first. A save accepts a time zone name, and says in plain words when it does not know one.
- The app can say which page view is due (a 3x3, Today or Settings), and the page opens it from a link.
- A Step that comes back is offered once as a weekly Habit in its sheet: Yes puts the Habit in the Step's square, No keeps the Step and the offer is gone. A Step under a Milestone is offered a Habit under the nearest Goal above it, and with no free place there the card does not show.
- A Step's sheet has a row of four size keys (5 min, 15 min, 30 min, 1 h) below its action keys, so Done and Undo stay first, and a size changes in one press.
- One save can carry several things at once, keeping the person's own words beside a reason, and a Step saved with no size says how it is counted.
- The weekly sitting: one read gives the AI the week to draft with the person, three offers let the plan follow what the person says about their rhythm, and the answer to the finish line is kept by day.
- What the person has met (the kinds of square, the keys and the lines in a sheet) is kept in their store, so a second device or browser does not say them again.
- A press on an empty place in the 9x9 opens its sheet when the block has a Goal.

### Changed
- An opened 3x3's tile reads from the top: the title (three lines, whole), its date on a line of its own, what is inside (the next step for a Milestone or Quest, the smallest version for a Habit, and today's count in words), then the count on the left and one Done key on the right on one line. A Milestone's key reads "Done" and the next step is the line above it; a short tile loses the count in words first, then the next step's second line.
- A square under 40 px holds its face colour, its contour and one icon and nothing else; a title and the marks of a raised square rise with its face; a goal on the phone's board draws no urgent ticks over its icon and no doubled frame; a count is never under 11 px, and the bar under it is dropped where a count stands.
- A goal that is not broken down keeps its title in its 3x3 tile, and a tile's icon takes the colour of its title instead of black.
- Titles read whole in the squares: they wrap between words and are hyphenated only when a word alone is wider than its square, the title has the room before the icon (the icon shrinks), a count sits in the face and never in a corner mark, an opened 3x3's tile gives its title the whole width on up to three lines with the date on its own short line ("By 14 Dec"), and the demo grids hold short titles and an icon on every pillar.
- Only the main goal carries the target: a pillar with no icon of its own shows a neutral compass.
- A square's sheet lists its keys with the most used first: Done, or Reached? when the square has no Done, then what is done most, then What comes next, Details, Why and History, and after a gap Move, Retire and Archive as quieter rows. No key changes its words.
- A square's face follows one five-colour ramp, from red to green. An important and urgent square starts at the reddest colour and every other square one step later; each press takes the count one colour closer to green, and a square that is done is green. A Milestone with a count takes the ramp too; one with no count keeps its quiet face.
- The main goal is gold. The eight goals around it take eight colours that run from night blue to sea green, clockwise from the top left, and a goal keeps its colour in the middle block and at the centre of its own block. A goal with a colour of its own keeps it.
- The legend names the ramp, where important and urgent squares start, the main goal and a pillar.
- Each kind of square has its own contour: a Step is solid, a Habit dashed, a Quest a double line, a Milestone solid with a folded corner. The contour is the square's face a good deal darker, so it reads against any face.
- A resting square (a Habit off its day, for one) is flush and draws its contour in the resting line colour with the moon; a parked square draws its contour at half strength. The old dashed frame of a resting square and the inset frame of a Milestone are gone.
- The legend shows the four contours with their words, and says what rests today.
- Today stands above the board and lists only today. Steps dated later wait under a closed Coming up line, and a Step with no day waits under its pillar in Waiting, no day yet. With nothing dated for today, one open Step is suggested so the morning is never empty. On a phone, Today folds to its first key with an "and N more" line while a 3x3 is open.
- Today's keys follow the day's order: what is important and urgent first, then a date within the week, then the order the person picked. Habits with a time of day come in that order, morning first. The keys show sizes, weekly counts and evening Habits, and a key with a count of one shows no count. A Milestone's key names the Step it now asks for.
- Weekly Habits, evening Habits and Habits resting off their day each behave as they say: an evening Habit is asked the next morning and counts for yesterday, a resting Habit says on which days it is scheduled and offers Done yesterday instead of Plan for today.
- The first Done has no line of its own; it takes the dry line any Done may take. The day's closing sentence follows only a Done of what the person marked as important.
- What the AI is told is shorter and plainer: a short stance that welcomes dry humour, a first Done asked for in the answer that saves the first Step, a short queue of ready Steps before a short sitting ends, links that use the public address, kinds of square said in plain words, and each read or save handing back one part for the AI and the lines to say once for the person.
- A pillar or Step named without its reason is placed on the grid at once and its reason is still asked for; an item that still owes its reason is listed as missing it.
- The page no longer says "Not set up yet" once a goal is on the grid and an AI is connected; an unfinished setup folds to one line under Today.
- The demo grids give no goal a colour of its own, so the demo shows the night-to-sea pillars.
- A goal with one side opens on that side's 3x3, or on the main goal's own 3x3 while it has none. The Overview key is always there, and a second pillar brings the whole grid with one sentence that says so.
- Reaching a Milestone is two presses, with one line and one Undo in the notice.
- Today's keys show Not today on every key but the first, a row asks for more steps when fewer than two days are ready, and a line speaks to the two mornings after the setup. Today adds no height above the grid, and opening a sheet moves nothing above it.
- The AI is told the time first, tonight's count, the cards and the batch of reasons, in fewer words.

### Removed
- The Palette row of Settings: there is one ramp now. The saved palette setting is left alone.

### Fixed
- Undo in the notice puts a square back exactly as it was, including the order of its drawing properties.
- A pillar that still waits for its reason no longer stops the main goal's title from being corrected.
- A meeting point counts as handed only when the answer carried a link.
- A decided proposal's answer keeps the held mark of an undated Step.

## [0.3.10] - 2026-12-09

### Changed
- The end of the setup hands over what is live, what waits and until when, and where to start, in the person's own language. Before it finishes, it offers to break down another pillar now and asks when the grid will be looked at tomorrow; the page shows those words.
- The page drops its "Not set up yet" line as soon as the setup finishes, without a reload. Whether the setup is finished is judged from the saved settings, so the two never disagree.
- The day's first square follows the order the person picked during the setup ("Which of these will you start this week"), not the order the steps were written in. A Step with a real date goes before one without, and the square says why it comes first.
- A resting Habit says on which days it is scheduled, in plain words.
- The day's closing sentence comes only on the Done of the day's first square, whatever that square's place among its siblings.

### Fixed
- A server that listens on one address (a private network address) now treats that address as its own computer, so its own page opens there instead of being refused.

## [0.3.9] - 2026-12-09

### Changed
- What comes next is now a link in the graph: the Milestone or pillar that takes a reached one's square points to it with a FOLLOWS link carrying the person's reason, so the chain is one hop in Relate and shows in the deep dive and the export. The store moves from schema 6 to 7 at start, after its automatic backup; this is one-way, and 0.3.8 cannot open a store that 0.3.9 has opened. The order of a Milestone's own steps is unchanged (their place on the link up to it).

### Added
- `intendora connect --check` prints what Intendora detects on this computer (AI apps, Node and npx, Tailscale, ngrok, reverse proxy, service manager, the remembered connection) and changes nothing.
- `intendora connect <app> --remove` removes only Intendora's entry from that app's settings, after a backup.
- `intendora --help` lists the exit codes.
- The sign-in code also goes to `signin-codes.log` in the data folder, readable by its owner only; the README names it.
- After installing, `install.sh` says the `intendora` command works in a new terminal; the README says curl must be installed first.
- Without systemd, the guide says the app stops with the session and shows how to keep it running (tmux, nohup).

### Fixed
- A wrong storage key stops the start with one sentence naming the setting, instead of clients quietly vanishing.
- Sign-in deletes expired access and refresh records, and grants that ended 30 days ago.

## [0.3.8] - 2026-12-08

### Changed
- During the setup, your AI and the page now explain each term in one sentence, once, in front of the first question that uses it (pillar, milestone, step, Habit, quest, 3x3, test of done); milestone, step and Habit come together with the 3x3, before anything can be saved; in a chat the 9x9 is explained before the first question; the question that offers to set a goal aside says what that means (kept in your words, off your grid). A pillar's panel names it lasting or finishing, and the main goal is named as such wherever its panel opens.
- The page explains a term once, the first time it shows it: a line in a square's panel for each kind of square, the five kinds' icons in the legend, and an opening line for Harvest and Proposals. One name per thing: the panel's "Open block" is "Open its 3x3", and the setup's "Done when" is "Test of done".

## [0.3.7] - 2026-12-08

### Changed
- The README is checked against 0.3.6: Gemini on the web is no longer listed as working (Gemini CLI is), the setting's name, the build demo's node count, the pictures' descriptions and the day's description are corrected, and the pillar kinds are named.

## [0.3.6] - 2026-12-08

### Changed
- `AGENTS.md`: the installing agent asks the person which AI they want to do the setup with (itself first when it can take the connector, else Claude on the web or the Claude app, or ChatGPT) before it connects anything, and its closing message follows the answer.

## [0.3.5] - 2026-12-08

### Fixed
- A pillar that waits behind a finishing pillar (placed as what comes next) is no longer asked how it helps the main goal: answering would have linked it to the main goal and undone the chain. The setup no longer counts it as missing from the first draft of the pillars, and lists it under the pillar it waits behind. This was so in 0.3.3 and 0.3.4 too.
- The setup's opening words told an AI to answer advice on the work in three lines. They now say to keep it as a note for after the setup and go on with the next setup question, as the clarity rule says.
- `AGENTS.md`: the closing message is the agent's last message and nothing else; the plain-words rule also forbids process ids, PATH and command names the person does not type; an agent stops its own background copy before the closing message, and never asks the person to stop it by process id.

## [0.3.4] - 2026-12-08

### Added
- `AGENTS.md` for an AI agent that installs Intendora for a person: install, start the person's own Intendora (never the demo as their grid), keep it running, connect their own AI, give them the app's address, then stop and leave the setup to the person and their AI. The README links to it in its first line.
- `CLAUDE.md`, three lines: an agent asked to install Intendora reads `AGENTS.md` first; a contributor reads `CONTRIBUTING.md`.
- A grid whose setup is not finished shows one plain line at the top of every screen: it is not set up yet, and what to do (open the connected AI app and say "Set up my Intendora", or run `intendora connect` first when no AI is connected). Never on the demo; it goes away once the setup is finished.
- A phone's one-time sign-in code now shows on the Intendora page on the computer, as an AI's code does, and the phone's sign-in page says so.

### Changed
- `AGENTS.md` and `CLAUDE.md` now say that "set up this repo" means installing Intendora for the person (no `uv sync`, tests or linters), and `AGENTS.md` gives a fixed closing message in plain words (the address, "Set up my Intendora", the phone command) and a rule to talk plainly to the person.
- During the setup, a milestone, step, quest or habit saved under a pillar or a milestone without your reason is saved unlinked, and the next question asks how it helps what it sits under, as a goal already is. Your reason, in your words, links it.
- During the setup, a pillar you name without saying how it helps your main goal is now saved at once, waits unlinked beside the main goal, and is asked "How does it help...?" again before the setup can finish ("not yet known" is an answer); your AI no longer keeps it only in a note when you skip its reason.
- During the setup, a milestone, step, quest or habit saved directly under your main goal without your reason is saved unlinked too, and the next question asks how it helps your main goal ("not yet known" links it).
- During the setup, when you ask your AI something tactical, it keeps it as a note and says "I've kept that for after your setup; it's in your notes. Back to your goal:" before the next question, instead of answering it or searching the web.
- When your phone asks for a new sign-in code, the Intendora page on the computer shows the newest one, and the phone's older code stops working, so the code you read is always the one that signs in.
- The README says in its first lines that Intendora runs on a computer and the phone opens it once it is set up.
- The setup does not finish until the nearest milestone of the pillar you start with has at least as many steps as its daily number, or you have said that its steps are not yet known. The question is the first-step question you already know.

- When the setup finishes, your AI now always has an address for you to open, on this computer if you have not set up a public one, and it says what to run if your phone cannot reach Intendora.
- The demo now shows Doug's grid, built by the real setup, in place of Ohtani's chart.
- The demo now says on every page that its copy is not kept and that running `intendora` gives you a grid of your own.
- The not-set-up line, when no AI is connected, first asks whether one is being connected (finish its steps in the terminal; its sign-in code shows on the page) and otherwise says to run `intendora connect`. The line takes priority over the phone install line until the setup is finished.
- The offline line says Intendora runs on your computer and that waking it, or running `intendora` there again, brings it back; your last saved view stays and changes wait.
- After `intendora connect` for Claude Code, the last line also says to allow Intendora's tools when Claude Code asks.
- `AGENTS.md` is written as commands an agent can run without a terminal: install with `uv tool install intendora`, start with `intendora start --no-browser` as a background process, connect Claude Code, Claude Desktop or Cursor with `--yes`, and hand the phone and web AIs to the person's own terminal. It no longer pins a release number.
- The README no longer says the person confirms every link, that a signed-in AI is read-only until approved, or that the eight around the main goal are "related goals" (they are pillars). It says the sign-in code also shows on the Intendora page, and that Intendora runs only while its terminal is open and how to reach it from the phone.
- On a computer screen the squares of the day grid are easier to read: the icons are three times larger (they were drawn at 6 px by mistake), the board grows on a large screen, the titles are sized to the squares, and the nine blocks are 14 px apart instead of 5 px. The phone is unchanged.
- Every key on the day screen is now one of the two keys of the design: the morning strip's Done is the green key, its other keys are the low keys, and a key that cannot be used keeps its shape and fades. An empty place in the grid is fainter, with a smaller plus.
- A short legend under the day grid says what the colours and the raised squares mean, and on a computer the right-hand column now shows the one next thing to do, with its own Done key, until you pick a square.
- Today's squares now stand as large keys in a tray under the day grid, the next one raised with its Done key, and beside the grid (on a phone, as one line under the tray) a short chain says why that next square matters, from the square up to your main goal, with the reason for each link; it takes the place of the right-hand "next thing" card, and every key is the same solid raised block as the squares of the grid.
- On the first opening of the day the morning strip no longer repeats the first thing to do: that is the tray's raised key, with its Done and its smallest version ("Even just: ..."), and on a phone the board, the raised key, its Done and the line that says why it matters all fit in the first screen; the strip keeps "Last night and yesterday" and the low-energy question.

### Fixed
- The save that finishes the setup now reads what comes next on its own clock, so it always carries the closing words (the app's address and the other-agents sentence) even if the day turns over between the save and the read.
- When the one-line installer starts the guide on a Mac, choosing Claude Code no longer fails with `EINVAL: invalid argument, kqueue`: the `claude mcp` commands the guide runs are given no terminal input.

## [0.3.3] - 2026-12-07

### Added
- Two kinds of pillar. A lasting pillar is kept up for good: it has no test of done and no successor, and it is never ready or confirmed. A finishing pillar has a test of done, can be confirmed reached, and the next pillar named takes its square. A pillar with no kind yet is a lasting one. Your store is updated when Intendora starts, after a backup: a finish line that 0.3.2 moved into a note comes back as the pillar's test of done (and its date) and the pillar becomes a finishing one; the note stays. Your AI decides the kind from what you said, tells you in one line, and you can change it; a finishing pillar is asked how you will know it is done, and is refused without a test of done.
- A milestone's square works as a quest's: it shows the next step among its own steps and its quests' steps, in planned order, with a count for today (its daily number, 1 when none). Done records that step, the square shows done for today once the number is reached, and when no step is left it offers Confirm reached. Its routine keeps its own square.

### Changed
- What your AI must tell you is handed to it by Intendora in the words to say, instead of being left to its instructions: which path the setup took (once, at the start of the next question's own words, and counted as said only when the AI saves your answer to that question) and, in the answer to the save that finishes the setup, the app's address to open on your phone and the sentence that you can connect other agents.
- At a breakdown, a list saved as one note is refused with a plain sentence asking your AI to save each item on its own: something you repeat as a habit under its pillar, the rest as milestones. Before your pillars exist, a list of goals is still kept as one note.
- When the setup asks which things you repeat and you say nothing repeats yet, your AI's note of those words answers the question, so the setup can finish.
- At a breakdown, each thing you list is saved as what it is (a habit, a step, a quest or a milestone), your AI says which in one line, and asks how each helps. A long piece of work, a backlog or work for an agent is not a step: it stays in your own to-do list, with a note of the milestone it serves.
- The setup proposes the milestones of the next few months, each with a date, and for the nearest one its few-minute steps in order for about two weeks, with how many a day. Nothing is saved until you say yes.
- Which path the setup took is now a question asked once: it says why, and you keep it or change it. The proposals line still comes first in the next question.
- A step whose date is not yet known is accepted, and your answer is kept in your words without a label in front of it. Refusals no longer talk about how Intendora works inside. When the app's address is local (localhost), the closing words say it opens only on this computer, not on a phone.
- The guide moves to 2.1.2.

## [0.3.2] - 2026-12-07

### Changed
- The eight around your main goal are pillars, not goals. A pillar is an area you keep working on: it is never "reached", has no test of done and no successor; the milestones under it carry the finish lines. Your store is updated when Intendora starts, after a backup: a pillar's old finish line is kept as a note in your words.
- The setup chooses its path for you from what you already said, tells you in one line which path it took and why, and lets you change it.
- The setup is for clarity, not for doing the work: your AI does not start a task during the setup. A task you raise is saved where it belongs, and the work comes after you have a clear main goal, pillars and a few well-built blocks.
- At the first breakdown, each item of a list is saved on its own: something you repeat becomes a habit under its pillar, the rest become milestones.
- What you agree to in the chat during the setup is saved at once, never left as a proposal. Proposals already waiting are offered back once, and one you then save is closed.
- The guide moves to 2.1.1. In grid files, the `ongoing` key is gone and the eight around the centre use the role `pillar`.

## [0.3.1] - 2026-12-06

### Added
- At the end of the setup, your AI gives you the app's address, to open on your phone and add to your home screen, and tells you that you can connect other agents so they know where you are with your goals. It gives the connector's address and your graph's folder when you ask.
- On a phone where Intendora is not installed yet, one line shows how to add it to the home screen (Share, then Add to Home Screen on iPhone; an Install button on Android).
- The setup asks whether you have other goals, right after your main goal, with "No other goals" as an answer.
- When Intendora runs in the background with no terminal, the one-time sign-in code for an AI shows on your Intendora page on the same computer (never through the public address).
- `INTENDORA_APP_URL` names the app's address when the page lives somewhere other than the public address.

### Changed
- An AI that cannot save yet is asked no setup question: it tells you why and what to do, so no answer is ever collected without being saved. Every AI always sees every tool, so approving it takes effect on its next save without reconnecting.
- Signing an AI in with the owner's GitHub account allows it to save at once, as typing the one-time code does.
- An agent's finished work waits for your "Harvest" (it said "Acknowledge").
- "It's part of <old main goal>" keeps the goal's own earlier reason instead of a stock sentence.
- The glossary and README name three addresses: the app, the connector and your graph.

### Fixed
- The AI was shown a question's internal number on questions that save a note.
- A note that repeats a reason already kept on a link is no longer saved twice.

## [0.3.0] - 2026-12-06

### Added
- When you change your main goal, each goal that was around the old one is asked how it helps the new one. You can answer "It doesn't: set it aside for later", or "It's part of" the old main goal, which moves it into that goal's own block in one tap.
- A goal, a milestone or a habit can now help a second goal, through a second link with its own reason. The Why chain shows every path up to your main goal.
- A README that follows the Relate hackathon's headings (use case, how it uses Relate, setup and run, where the data lives), with a short block for judges: the demo needs no key, no account and no AI.
- A statement in the README of the AI tools used to build Intendora and of when the work began.

### Changed
- The setup no longer has a separate step where your answers wait to be confirmed. Each answer is saved at once, in your own words, exactly as you said it.
- The setup's questions, the order of its parts, what each part needs first and the rules it applies now live in the same Relate graph as your grid. The page and your AI both read them from there, so they always ask the same next question, even right after your AI saves something.
- A list of goals you say all at once is saved at once, word for word, as one note. Each goal is made when you give its reason. Anything said with no place to hold it (a time, a pace) is saved as a note too, so nothing you say is dropped.
- A goal cannot be saved without a real reason; if it has none yet, it is set aside for later, and a goal for later with no real date is kept as a note.
- Your main goal is never turned into a different goal by your AI editing its title. To change it, you press "Make this the main goal" in the app.
- A habit hangs under the goal it serves, never under a milestone, because a routine goes on after the milestone is reached.
- Breaking a goal down waits until you have chosen the one to start with, and that one has to be a goal around your main goal.
- A refusal is written in plain words, never in a code name or a raw choice value. A ninth goal around the main goal is refused with a way out: set it aside for later, or swap it with one on the ring.
- The two demo grids are rebuilt for the new setup.
- Internal tidying with no change to how Intendora works: unused leftovers of the old setup removed, and the long replay test replaced by three short checks that a setup finishes, never goes backwards and never asks the same thing twice.

### Fixed
- No link can make a loop, whichever way it is written.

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

[1.0.1]: https://github.com/alexandrefed/intendora/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/alexandrefed/intendora/compare/v0.3.10...v1.0.0
[0.3.10]: https://github.com/alexandrefed/intendora/compare/v0.3.9...v0.3.10
[0.3.9]: https://github.com/alexandrefed/intendora/compare/v0.3.8...v0.3.9
[0.3.8]: https://github.com/alexandrefed/intendora/compare/v0.3.7...v0.3.8
[0.3.7]: https://github.com/alexandrefed/intendora/compare/v0.3.6...v0.3.7
[0.3.6]: https://github.com/alexandrefed/intendora/compare/v0.3.5...v0.3.6
[0.3.5]: https://github.com/alexandrefed/intendora/compare/v0.3.4...v0.3.5
[0.3.4]: https://github.com/alexandrefed/intendora/compare/v0.3.3...v0.3.4
[0.3.3]: https://github.com/alexandrefed/intendora/compare/v0.3.2...v0.3.3
[0.3.2]: https://github.com/alexandrefed/intendora/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/alexandrefed/intendora/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/alexandrefed/intendora/compare/v0.2.2...v0.3.0
[0.2.2]: https://github.com/alexandrefed/intendora/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/alexandrefed/intendora/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/alexandrefed/intendora/compare/v0.1.2...v0.2.0
[0.1.2]: https://github.com/alexandrefed/intendora/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/alexandrefed/intendora/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/alexandrefed/intendora/releases/tag/v0.1.0
