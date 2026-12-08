import "./phonedoor_17p.js";
// Reads the day the server embedded in the page and paints the board. A write goes through api.js; the one read the page
// makes is a Goal's own 9x9, when the person opens it.
import { buildGrid } from "./grid.js";
import { readTheme, applyDerived } from "./square.js";
import { createSheet } from "./sheet.js";
import { buildPanel, writeFor } from "./panel.js";
import { milestoneWords, prefetchLinks } from "./milestone.js";
import { write, read, offlineShell, OFFLINE } from "./api.js";
import { createNotice } from "./notice.js";
import { mountSigninCode } from "./signin_code.js";
import { createViews } from "./views.js";
import { mountAll } from "/app-features.js";
import { createMenu } from "./menu.js";
import { createFreshness } from "./freshness.js";
import { createLegend } from "./legend.js";
import { mountTray } from "./tray.js";
import { mountWhy } from "./why_column.js";

// GR29: Android offers its install prompt once, early; keep it for the Install button the notices band may show.
let installPrompt = null;
let onInstallPrompt = null;
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  installPrompt = e;
  if (onInstallPrompt) onInstallPrompt();
});

const day = JSON.parse(document.getElementById("day").textContent);
// The panel's and the keys' own colours derive from the board's tokens (colour.js) and are set on the page before anything draws, setup screens included.
applyDerived(readTheme());

// Every interface word is English: the date follows the person's locale setting, never the browser's.
// No such setting is stored yet, so the day carries none and English (en-GB) is used.
const DEFAULT_LOCALE = "en-GB";
const label = document.getElementById("day-label");
const paintLabel = (iso) => {
  if (!label || !iso) return;
  const [y, m, d] = iso.split("-").map(Number);
  label.textContent = new Date(y, m - 1, d).toLocaleDateString(day.locale || DEFAULT_LOCALE, { weekday: "long", day: "numeric", month: "long" });
};
paintLabel(day.day);
let fresh = null;

const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

const shell = document.querySelector(".shell");
let offline = offlineShell();

// A page painted from the copy the worker kept: read only, stamped with the time of that read.
const clock = (iso) => {
  const when = new Date(iso);
  if (Number.isNaN(when.getTime())) return "";
  return new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(when);
};
const lockedFields = [];
let band = null;
const stampOf = (iso) => {
  const at = clock(iso);
  return at ? `Offline · view only · ${at}` : "Offline · view only";
};
// The banner: the time of the last read, the plain words, and the one key that asks the server again.
function showBand(iso, lock = false) {
  if (band) return;
  band = make("div", "offline");
  band.setAttribute("role", "status");
  const retry = make("button", "low", "Retry");
  retry.type = "button";
  retry.addEventListener("click", () => tryAgain(retry));
  band.append(make("p", "offline-stamp", stampOf(iso)), make("p", "offline-words", OFFLINE), retry);
  shell.prepend(band);
  // A page opened from the kept copy has its fields off; a connection lost with the page open leaves them as they are
  // (the setup keeps taking the answers and says they are not saved yet).
  if (!lock) return;
  for (const field of document.querySelectorAll("input, textarea, select")) {
    if (field.disabled) continue;
    field.disabled = true;
    lockedFields.push(field);
  }
}
// A key that writes is off while the banner is up. Details and Why read from the server, so they are off too, and the panel says so.
function lockPanel(content) {
  for (const key of content.querySelectorAll("button[data-action]")) {
    key.disabled = true;
    key.setAttribute("aria-disabled", "true");
  }
  const reads = [...content.querySelectorAll('button[data-action="details"], button[data-action="why"]')];
  if (!reads.length || content.querySelector(".offline-note")) return;
  const note = make("p", "offline-note", "Details and Why need the connection.");
  note.id = `offline-note-${Math.random().toString(36).slice(2, 8)}`;
  for (const key of reads) key.setAttribute("aria-describedby", note.id);
  content.append(note);
}
function goOffline() {
  // The setup questions keep their own offline rule (the answer is kept and Retry saves it): no second banner on top of it.
  if (setupDue || (offline && band)) return;
  offline = true;
  showBand(fresh ? fresh.readAt() : day.generated_at);
  if (panel) lockPanel(panel.content);
}
let retrying = false;
async function tryAgain(key) {
  // Always tries the read: a read that fails keeps the banner and writes nothing.
  if (retrying) return;
  retrying = true;
  key.setAttribute("aria-busy", "true");
  let ok = false;
  try {
    ok = fresh ? await fresh.retry() : (await read("/api/day", { probe: true })).ok;
  } finally {
    retrying = false;
    key.removeAttribute("aria-busy");
  }
  if (!ok) return;
  offline = false;
  for (const m of document.querySelectorAll('meta[name="intendora-offline"]')) m.remove();
  for (const field of lockedFields.splice(0)) field.disabled = false;
  band.remove();
  band = null;
  sheet.close(); // the next panel is built with its keys on
}
if (offline) showBand(day.generated_at, true);
addEventListener("offline", goOffline);
// The notice is there before any message: a polite live region that a later "Recorded" is read out from.
const notice = createNotice(shell);
{
  const band = shell.querySelector(".notices"); // GR30: the sign-in code, on this computer's own page only
  if (band && !offlineShell()) mountSigninCode(band, { read });
}
const side = make("div", "side");
side.dataset.region = "panel";
shell.append(side);
const sheet = createSheet(side);
let openFor = null;
let panel = null; // the open panel: its `problem(message)` shows a refusal inside it
let today = null; // GR43 direction C: the tray of today's keys and the why-column (a phone's why-line), mounted once the grid is on show
let busy = false;
// Ctrl or Cmd+Z pressed while a change is still on its way to the server: asked for, and done the moment its answer offers the Undo.
let recording = false;
let undoWhenRecorded = false;

// A write's answer paints the squares it lists, in the grid it was made in and in every other grid the page holds.
// `cells` asks the writer's own grid to take the answer's changed cells too (a confirmation puts a successor in a place).
const applyPatch = (writer, patch, cells = false) => {
  for (const c of trail.length ? trail : [writer]) {
    c.grid.apply(patch, c === writer && (cells || c.centre !== null));
    c.views.refresh(patch);
  }
  menu.update(patch.header);
  if (fresh && writer.centre !== null) fresh.leftBehind(writer);
  if (today) today.refresh(); // a patch that moves a count or `suggested_next` repaints the tray and the why-column in place
};

const undoLast = async (ctx, eventId) => {
  if (busy || offline) return;
  busy = true;
  const out = await write("reverse_event", { event_id: eventId }, ctx.centre);
  busy = false;
  if (!out.ok) return notice.problem(out.message);
  applyPatch(ctx, out.answer.patch);
};

// A refusal shows inside the open panel when there is one; a lost connection, or no panel, uses the line at the top.
const refuse = (out) => {
  if (panel && sheet.isOpen && !out.offline) return panel.problem(out.message);
  notice.problem(out.message);
};

// A key in the panel: one write, then only the squares its answer lists are painted again.
async function perform(ctx, action, body) {
  if (action === "open_block" || action === "details" || action === "open_goal_grid") {
    const square = openFor;
    sheet.close();
    if (!square) return;
    if (action === "open_goal_grid") return openGoalGrid(ctx, square.dataset.node, square);
    return action === "open_block" ? ctx.views.openBlock(square.dataset.node, square) : ctx.views.openDetails(square.dataset.node, square);
  }
  if (offline) return;
  if (busy) return;
  busy = true;
  recording = true;
  undoWhenRecorded = false;
  notice.clearProblem();
  if (panel) panel.problem("");
  const reversing = action === "undo";
  const out = await write(reversing ? "reverse_event" : "record_event", body, ctx.centre);
  if (!out.ok) {
    busy = false;
    recording = false;
    undoWhenRecorded = false;
    return refuse(out);
  }
  sheet.close();
  applyPatch(ctx, out.answer.patch);
  if (reversing) {
    notice.clearNotice();
    busy = false;
    recording = false;
    undoWhenRecorded = false;
    return;
  }
  if (action === "done" && typeof navigator.vibrate === "function") {
    try {
      navigator.vibrate(10);
    } catch (_) {
      /* a browser that refuses is not a failure */
    }
  }
  const eventId = out.answer.undo?.event_id;
  // The first Done of the day that moves a Milestone says which one (EXPERIENCE: "Recorded. Moves [Milestone] forward. Undo").
  const words = eventId && (action === "done" || action === "do_it_anyway") ? await milestoneWords(ctx, body.node_id, day.day) : "";
  busy = false;
  recording = false;
  if (eventId) {
    notice.recorded(() => undoLast(ctx, eventId), words);
    if (undoWhenRecorded) notice.undoLast();
  }
  undoWhenRecorded = false;
}

const squareOf = (el) => el.closest('[role="gridcell"][data-node]');
let marked = null; // the square that carries the selection mark
const select = (square) => {
  if (marked && marked !== square) marked.removeAttribute("aria-selected");
  square.setAttribute("aria-selected", "true");
  marked = square;
};
// `own` is a Goal's panel opened from inside its own 3x3: there is no `Open block` to offer.
const showPanel = (ctx, square, byKeyboard, own = false) => {
  const node = ctx.grid.nodeOf(square.dataset.node);
  if (!node) return;
  if (sheet.isOpen && openFor === square) return;
  menu.close();
  if ((node.actions || []).includes("done")) prefetchLinks(node.node_id);
  select(square);
  openFor = square;
  const built = buildPanel(node, (action, body) => perform(ctx, action, body), {
    hide: own ? ["open_block"] : [],
    isMain: square.classList.contains("main"),
  });
  panel = built;
  decorate("panel", built.content, node); // a feature may add to the panel (the same registry as the rows)
  if (offline) lockPanel(built.content);
  sheet.open(built.content, {
    snap: built.content.dataset.snap === "full" ? "full" : undefined, // a feature that must show its keys on a phone asks for the full sheet
    labelledby: built.labelledby,
    from: square,
    keep: (target) => !!squareOf(target),
    focusInside: byKeyboard,
    onClose: () => {
      openFor = null;
      panel = null;
      if (today) today.refresh(); // closing the panel brings the why-column back
    },
    // The mark goes when the panel has left the screen, not while it is still sliding away.
    onGone: () => {
      square.removeAttribute("aria-selected");
      if (marked === square) marked = null;
    },
  });
  if (today) today.refresh(); // the panel takes the why-column's place
};

// A press on a Goal of the 9x9 travels to its 3x3 and opens no panel; every other square opens its panel, and so
// does a Goal that has no 3x3 to travel to on the grid shown.
const press = (ctx, square, byKeyboard) => {
  const node = ctx.grid.nodeOf(square.dataset.node);
  if (node && node.type === "goal" && ctx.views.hasBlock(square.dataset.node)) {
    sheet.close();
    return ctx.views.openBlock(square.dataset.node, square);
  }
  showPanel(ctx, square, byKeyboard);
};

// The one extension point of the page's rows: a feature registers `app.decorate(kind, fn)`; the code that renders a row of that kind
// (today `"reason"`, in views.js) calls each `fn(row element, the row's data)` as it builds the row.
const decorators = {};
const decorate = (kind, row, info) => {
  for (const fn of decorators[kind] || []) fn(row, info);
};

// One context per grid the page holds: the overview first, then a Goal's own 9x9 for each one opened from it. Only the last
// is in the document; the others wait, with their state, for the way back.
function makeContext(data, centre, title) {
  const grid = buildGrid(data, readTheme(), centre);
  const ctx = { centre, title, grid, board: grid.board, opener: null, el: null, views: null };
  ctx.views = createViews({
    decorate,
    board: grid.board,
    day: data,
    nodeOf: grid.nodeOf,
    theme: readTheme,
    perform: (action, body) => perform(ctx, action, body),
    openPanel: (square, own) => showPanel(ctx, square, false, !!own),
    closeSheet: () => sheet.close(),
    problem: (message) => notice.problem(message),
  });
  ctx.el = ctx.views.stage;
  grid.board.addEventListener("click", (e) => {
    const square = squareOf(e.target);
    if (square) press(ctx, square, false);
  });
  grid.board.addEventListener("keydown", (e) => {
    const opens = e.key === "Enter" || e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey);
    if (!opens && e.key !== " ") return;
    const square = squareOf(e.target);
    if (!square) return;
    e.preventDefault();
    if (e.key === " ") {
      // Space records only where that is safe: a Step, or a Habit (with time slots it records the current one). Anything else only opens the panel.
      const node = ctx.grid.nodeOf(square.dataset.node);
      const safe = node && (node.actions || []).includes("done") && (node.type === "step" || node.type === "habit");
      if (safe) {
        return perform(ctx, "done", writeFor("done", node));
      }
    }
    press(ctx, square, true);
  });
  return ctx;
}

// Ctrl or Cmd+Z reverses the last change when the notice offers it, and does nothing inside a text field.
document.addEventListener("keydown", (e) => {
  if (e.key.toLowerCase() !== "z" || !(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey) return;
  const t = e.target;
  if (t?.closest?.('input, textarea, select, [contenteditable=""], [contenteditable="true"]')) return;
  if (notice.undoLast()) e.preventDefault();
  else if (recording) {
    undoWhenRecorded = true;
    e.preventDefault();
  }
});

const main = makeContext(day, null, null);
const trail = [main];
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  applyDerived(readTheme());
  for (const c of trail) {
    c.grid.repaint(readTheme());
    c.views.repaint();
  }
});
const slot = document.getElementById("board-slot");
// Until a goal is kept the page asks its setup questions in place of the grid: never a blank wall of squares.
const setupDue = !(day.cells || []).some((c) => c.node_id); // the full setup screen only while the grid is empty; once a saved goal is on the grid, the grid shows with the compact setup card above it
// Every feature mounts from /app-features.js, in file-name order, before the grid takes its place (the marked-AI list sits above it).
const app = {
  day, shell, sheet, notice, main, trail, slot, setupDue, applyPatch, write,
  decorate: (kind, fn) => {
    decorators[kind] ??= [];
    decorators[kind].push(fn);
  },
  decorated: decorate, // runs the registered decorators of a kind: what the screens that a feature opens call as they are built
  // Opens a Goal's or Milestone's own 9x9 from the grid on show (the way `Open goal grid` does) and resolves once it is on show.
  openGrid: (nodeId) => openGoalGrid(trail[trail.length - 1], nodeId, null),
  // The page's one read of the day, shared with whoever asks while it is on its way (resolves the day, or null when it could not be read).
  readDay: () => (fresh ? fresh.readDay() : Promise.resolve(null)),
};
await mountAll(app);
if (!setupDue) {
  slot.replaceWith(main.el);
  // GR43 direction C: under the board the tray of today's keys, then the phone's why-line, then the legend; the board never moves.
  const why = mountWhy({
    side,
    main,
    isOverview: () => trail.length === 1,
    isPanelOpen: () => sheet.isOpen,
  });
  const tray = mountTray({
    main,
    perform,
    openPanel: (square) => showPanel(main, square, false),
    isOverview: () => trail.length === 1,
    onNext: why.show,
  });
  tray.el.append(why.line);
  main.el.after(tray.el);
  tray.el.after(createLegend()); // GR40 B3
  today = {
    refresh: () => {
      tray.refresh();
      why.refresh();
    },
  };
  tray.refresh();
}
// GR28: one line above the grid until the person's first tap on a square, remembered per viewer; a store that fails shows it.
let tapHint = null;
if (!setupDue) {
  const HINT_KEY = "intendora:square-tapped";
  let tapped = false;
  try {
    tapped = !!localStorage.getItem(HINT_KEY);
  } catch {
    tapped = false;
  }
  if (!tapped) {
    tapHint = make("p", "tap-hint", "Tap a square to see what it is and why it is there");
    tapHint.dataset.tapHint = "";
    const band = document.querySelector(".notices"); // the band above the grid is always there, so the line costs no height
    if (band) band.append(tapHint);
    else main.el.before(tapHint);
    document.addEventListener("click", (e) => {
      if (!tapHint || !e.target.closest?.(".sq")) return;
      tapHint.remove();
      tapHint = null;
      try {
        localStorage.setItem(HINT_KEY, "1");
      } catch {
        /* no storage: the line only stays until the page is left */
      }
    }, true);
  }
}
// GR29: on a phone where the app is not installed, one line in the notices band says how to install it, until it is installed or closed
// (the close is remembered per viewer; a store that fails shows the line again). Never inside the installed app, never on a desktop.
{
  const CLOSED_KEY = "intendora:install-closed";
  const standalone = window.matchMedia?.("(display-mode: standalone)").matches || navigator.standalone === true;
  const agent = navigator.userAgent || "";
  const iphone = /iPhone|iPod/.test(agent);
  const android = /Android/.test(agent);
  let closed = false;
  try {
    closed = !!localStorage.getItem(CLOSED_KEY);
  } catch {
    closed = false;
  }
  const band = document.querySelector(".notices");
  if (band && !standalone && !closed && (iphone || android)) {
    let line = null;
    const remove = () => {
      if (line) line.remove();
      line = null;
    };
    const close = make("button", "install-close", "\u00d7");
    close.type = "button";
    close.setAttribute("aria-label", "Close");
    close.addEventListener("click", () => {
      remove();
      try {
        localStorage.setItem(CLOSED_KEY, "1");
      } catch {
        /* no storage: the line only stays closed until the page is left */
      }
    });
    const show = (...parts) => {
      if (line) return;
      line = make("p", "install-line");
      line.dataset.installLine = "";
      line.append(...parts, close);
      band.append(line);
    };
    if (iphone) show(document.createTextNode("Add Intendora to your home screen: tap Share, then Add to Home Screen"));
    else {
      const offer = () => {
        if (!installPrompt || line) return;
        const install = make("button", "install-button", "Install");
        install.type = "button";
        install.dataset.installButton = "";
        install.addEventListener("click", async () => {
          const prompt = installPrompt;
          installPrompt = null;
          remove();
          if (prompt && prompt.prompt) await prompt.prompt();
        });
        show(document.createTextNode("Add Intendora to your home screen "), install);
      };
      onInstallPrompt = offer;
      offer();
    }
    window.addEventListener("appinstalled", remove);
  }
}
if (setupDue) import("./setup.js").then((m) => m.mountSetup({ host: slot }));
// While a setup is going on, Home shows its next question above the grid (GR28), so the question is in the first screen of a phone.
// The day's own header already carries that question (null once the setup is finished), so the card is drawn from it and the page asks for nothing else at load.
else if (day.header?.setup?.next) import("./setup.js").then((m) => m.mountSetup({ host: main.el, compact: true, initial: day.header.setup }));
// A finished setup opens the first day by itself, once: right after the save that finished it (the page reloads), or on the first load that finds it finished.
const finishedHere = day.header?.setup?.finished === true && !localStorage.getItem("intendora:first-day-seen");
if (sessionStorage.getItem("intendora:first-day") || finishedHere) {
  sessionStorage.removeItem("intendora:first-day");
  localStorage.setItem("intendora:first-day-seen", "1");
  document.dispatchEvent(new CustomEvent("intendora:first-day")); // the setup's last part, right after the save that finished it
}
// `Setup questions` in the menu, opens the same screen in place of what is on show.
const openSetup = (goal) => {
  document.getElementById("setup-home")?.remove(); // the full screen takes the place of the Home card
  return !document.getElementById("setup") && import("./setup.js").then((m) => m.mountSetup({ host: trail[trail.length - 1].el, back: true, goal }));
};
document.addEventListener("intendora:menu", (e) => e.detail.item === "setup" && openSetup());
document.addEventListener("intendora:break-down", (e) => openSetup(e.detail.node_id)); // the panel's `Break this goal down`: the setup asks about that goal
if (!setupDue && day.header && day.header.nothing_scheduled) {
  const note = make("p", "nothing", "Nothing scheduled");
  main.el.before(note);
}

// ---------------------------------------------------------------- a Goal's own 9x9
const crumbButton = (text, onClick) => {
  const b = make("button", "low crumb", text);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
};

function holderFor(ctx, titles) {
  const holder = make("div", "nested");
  const bar = make("div", "trail");
  const back = crumbButton("Back", () => leaveTo(trail.length - 2));
  back.classList.add("back");
  const crumb = make("nav", "crumb");
  crumb.dataset.breadcrumb = "";
  crumb.setAttribute("aria-label", "Where you are");
  const overview = crumbButton("Overview", () => leaveTo(0));
  crumb.append(overview);
  titles.forEach((t, i) => {
    crumb.append(make("span", "sep", "/"));
    if (i === titles.length - 1) {
      const here = make("span", "here", t);
      here.setAttribute("aria-current", "page");
      crumb.append(here);
    } else {
      const index = i + 1;
      crumb.append(crumbButton(t, () => leaveTo(index)));
    }
  });
  bar.append(back, crumb);
  holder.append(bar, ctx.views.stage);
  return holder;
}

let opening = false;
async function openGoalGrid(from, nodeId, opener) {
  if (opening || trail[trail.length - 1] !== from) return;
  opening = true;
  notice.clearProblem();
  // The grid being left goes out of the page at once, so that there is never a moment with two; a failed read puts it back.
  const waiting = make("div", "nested loading");
  waiting.setAttribute("aria-busy", "true");
  from.el.replaceWith(waiting);
  let body;
  try {
    const r = await fetch(`/api/day?centre=${encodeURIComponent(nodeId)}`, { credentials: "same-origin", headers: { Accept: "application/json" } });
    body = await r.json();
    if (body?.ok !== true || !Array.isArray(body.cells)) throw new Error("not ok");
  } catch (_) {
    opening = false;
    waiting.replaceWith(from.el);
    if (opener?.isConnected) opener.focus({ preventScroll: true });
    return notice.problem("That grid could not be read. Try again.");
  }
  opening = false;
  from.views.toOverview(); // opened from inside its block or not, Back returns to the overview
  if (fresh) fresh.seen(body);
  const node = from.grid.nodeOf(nodeId) || (body.nodes || []).find((n) => n.node_id === nodeId);
  const title = node ? node.title : nodeId;
  const ctx = makeContext(body, nodeId, title);
  ctx.opener = opener;
  ctx.el = holderFor(ctx, [...trail.slice(1).map((c) => c.title), title]);
  waiting.replaceWith(ctx.el);
  trail.push(ctx);
  if (today) today.refresh();
  menu.close();
  const centreSquare = ctx.board.querySelector('[data-cell="5-5"]');
  if (centreSquare) centreSquare.focus({ preventScroll: true });
}

// Back to the grid at `index` of the trail (0 is the overview); every grid opened after it is dropped.
function leaveTo(index) {
  if (index < 0 || index >= trail.length - 1) return;
  sheet.close();
  const target = trail[index];
  const first = trail[index + 1];
  trail[trail.length - 1].el.replaceWith(target.el);
  trail.length = index + 1;
  if (today) today.refresh();
  const back = first.opener?.isConnected ? first.opener : target.board.querySelector('[data-cell="5-5"]');
  if (back) back.focus({ preventScroll: true });
  if (fresh) fresh.arrive(target);
}

// ---------------------------------------------------------------- the menu
// A row is a screen that exists or will: the page announces the choice and the screen that owns it answers.
const top = document.querySelector(".top");
const menu = createMenu({
  host: top,
  header: day.header || {},
  setupDue,
  onOpen: () => sheet.close(),
  onChoose: (item) => document.dispatchEvent(new CustomEvent("intendora:menu", { detail: { item } })),
});
// The day's own error leaves the grid as it is and says so in one line, with the key that reads again (never the Offline view).
const refreshWords = ({ message, at }) => {
  const said = message ? `: ${/[.!?]$/.test(message) ? message : `${message}.`}` : ".";
  const from = clock(at);
  return `Could not refresh today${said}${from ? ` Showing the grid from ${from}.` : ""}`;
};
if (!setupDue) {
  fresh = createFreshness({
    day,
    trail,
    menu,
    onDay: paintLabel,
    onRefreshFailed: (why) => notice.refresh(refreshWords(why), () => fresh.retry()),
    onRefreshed: () => notice.clearRefresh(),
  });
}

// The worker that keeps the last grid for a phone with no signal. Registered after the first paint; a browser without one still works.
// A new version's worker takes over a page the old one controlled: the page reloads once, so a deploy shows on the first reload. Never on a first install
// (no controller before), and never twice (the reload itself ends the page).
if ("serviceWorker" in navigator && !offline) {
  let replaced = false;
  const hadController = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (!hadController || replaced) return;
    replaced = true;
    location.reload();
  });
  addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}
