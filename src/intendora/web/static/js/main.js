import "./phonedoor_17p.js";
// Reads the day the server embedded in the page and paints the board. A write goes through api.js; the one read the page
// makes is a Goal's own 9x9, when the person opens it.
import { buildGrid } from "./grid.js";
import { readTheme, applyDerived, loadDrawings } from "./square.js";
import { createSheet } from "./sheet.js";
import { layer as backLayer, watchPages } from "./backstack.js";
import { composeCard, neighboursOf, restate, aroundCards, insideList } from "./card.js";
import { buildPanel, writeFor, setMet, isMet, noteMet, orderRows } from "./panel.js";
import { milestoneWords, prefetchLinks } from "./milestone.js";
import { write, read, offlineShell, OFFLINE } from "./api.js";
import { createNotice } from "./notice.js";
import { mountSigninCode } from "./signin_code.js";
import { createViews } from "./views.js";
import { mountAll } from "/app-features.js";
import { createMenu } from "./menu.js";
import { createFreshness } from "./freshness.js";
import { createLegend } from "./legend.js";
import { mountTray, loneStep } from "./tray.js";
import { mountWhy } from "./why_column.js";

// The drawing style is a look of this device, set before the first square is drawn; the duotone icons load only for the illustrated one.
try { const d = localStorage.getItem("intendora-drawings"); document.documentElement.dataset.drawings = ["dots", "ring", "bars", "illustrated"].includes(d) ? d : "fill"; } catch (_) { document.documentElement.dataset.drawings = "fill"; }
loadDrawings();

// GR29: Android offers its install prompt once, early; keep it for the Install button the notices band may show.
let installPrompt = null;
let onInstallPrompt = null;
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  installPrompt = e;
  if (onInstallPrompt) onInstallPrompt();
});

const day = JSON.parse(document.getElementById("day").textContent);
setMet(day.header?.met); // what the person has met, as the store holds it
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
let legend = null;
let today = null; // GR43 direction C: the tray of today's keys and the why-column (a phone's why-line), mounted once the grid is on show
let busy = false;
let started = false; // the starting view is chosen once, at load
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
  setMet(patch.header?.met);
  if (patch.header && "kept_for_later" in patch.header && day.header) day.header.kept_for_later = patch.header.kept_for_later;
  if (fresh && writer.centre !== null) fresh.leftBehind(writer);
  if (today) today.refresh(); // a patch that moves a count or `suggested_next` repaints the tray and the why-column in place
  refreshCard();
  settleView();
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
  applyPatch(ctx, out.answer.patch); // the card on show says the change at once (refreshCard); it is not closed
  noteMet(reversing ? "undo" : action === "done" ? "done" : "");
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
  const lead = action === "not_today" ? "Not today." : undefined;
  busy = false;
  recording = false;
  if (eventId) {
    notice.recorded(() => undoLast(ctx, eventId), words, lead);
    if (undoWhenRecorded) notice.undoLast();
  }
  undoWhenRecorded = false;
}

// "Another day" under a Step that has stayed open: an edit that clears its date, answered with a patch like any write. The Step leaves Today for the day and the
// notice says so, with an Undo that puts its date back.
async function editNode(body, lead = "Moved off today.") {
  if (offline || busy) return false;
  busy = true;
  notice.clearProblem();
  const out = await write("edit_node", body, null);
  busy = false;
  if (!out.ok) {
    refuse(out);
    return false;
  }
  applyPatch(main, out.answer.patch);
  const eventId = out.answer.undo?.event_id;
  if (eventId) notice.recorded(() => undoLast(main, eventId), "", lead); // said like a Done is, with the same Undo
  return true;
}

const squareOf = (el) => el.closest('[role="gridcell"][data-node]');
let marked = null; // the square that carries the selection mark
const select = (square) => {
  if (marked && marked !== square) marked.removeAttribute("aria-selected");
  square.setAttribute("aria-selected", "true");
  marked = square;
};
// The first visit: when the grid holds exactly one open Step, its square wears a ring and its key on Today says "Tap to see why" until the
// first press on it (remembered per viewer; a store that fails shows the line again). Its sheet then opens with the reason on top.
let reasonFor = () => ""; // the why-column's words for a square, once Today is mounted
const FIRST_STEP_KEY = "intendora:first-step-seen";
const firstSeen = () => {
  if (isMet("why")) return true;
  try {
    return !!localStorage.getItem(FIRST_STEP_KEY);
  } catch {
    return false;
  }
};
const markFirstVisit = () => {
  const lone = firstSeen() || trail.length !== 1 ? null : loneStep(main.grid);
  for (const sq of main.el.querySelectorAll('[data-first-visit="true"]')) if (!lone || sq.dataset.node !== lone.node_id) sq.removeAttribute("data-first-visit");
  const own = lone && main.el.querySelector(`[role="gridcell"][data-node="${lone.node_id}"]`);
  if (own && own.dataset.firstVisit !== "true") own.setAttribute("data-first-visit", "true"); // only when it changes: the board's observers see no needless write
};
// The card: a square's panel put into the card's shape (card.js), with the squares around it as smaller cards. `own` is a Goal's panel opened from
// inside its own 3x3: there is no `Open block` to offer. A smaller card pressed makes that square the one in the middle (`walkTo`).
let card = null; // the card on show: { ctx, id, square, own, body }
let around = null; // what was read about the squares around it: { id, ...card.js neighboursOf }
let cardTicket = 0;
const squareFor = (ctx, id) => ctx.el?.querySelector(`[role="gridcell"][data-node="${CSS.escape(id)}"]`) || ctx.board?.querySelector(`[role="gridcell"][data-node="${CSS.escape(id)}"]`) || null;
const freshAround = (out, ctx) => {
  for (const item of [out.toward, out.before, out.next, ...out.all]) {
    const known = item && ctx.grid.nodeOf(item.id);
    if (known) item.node = known;
  }
  return restate(out, ctx.grid.nodeOf(out.id) || { type: "" });
};
function showCards(ctx, node, isMain) {
  const ticket = ++cardTicket;
  const handlers = { onGo: (item) => walkTo(ctx, item), onMore: (items) => sheet.sub(...subInside(ctx, items)) };
  const cached = around && around.id === node.node_id ? freshAround(around, ctx) : null;
  const fillWords = (out) => card?.body?.block.fill(out.data, out.chain);
  if (cached) {
    fillWords(cached); // a card drawn again after a change reads nothing more: the page already holds who stands around it
    return aroundCards(cached, handlers);
  }
  neighboursOf(node, { nodeOf: ctx.grid.nodeOf, isMain }).then((out) => {
    if (ticket !== cardTicket || !sheet.isOpen || !card) return;
    around = out;
    freshAround(out, ctx);
    fillWords(out);
    if (!sheet.depth) sheet.arrange(aroundCards(out, handlers));
  });
  return [];
}
const subInside = (ctx, items) => {
  const { root, labelledby } = insideList(items, (item) => walkTo(ctx, item));
  return [root, { labelledby }];
};
function walkTo(ctx, item) {
  const known = ctx.grid.nodeOf(item.id);
  const node = known || item.node;
  if (!node) return;
  const square = known ? squareFor(ctx, item.id) : null;
  drawCard(ctx, node, square, { walk: true, own: false });
}
function drawCard(ctx, node, square, { byKeyboard = false, own = false, walk = false, redraw = false } = {}) {
  let extras = card?.extras || [];
  const isMain = !!square?.classList.contains("main");
  menu.close();
  if ((node.actions || []).includes("done")) prefetchLinks(node.node_id);
  if (square) {
    if (walk && marked && marked !== square) marked.removeAttribute("aria-selected");
    select(square);
  } else if (marked) {
    marked.removeAttribute("aria-selected");
    marked = null;
  }
  openFor = square;
  const built = buildPanel(node, (action, body) => perform(ctx, action, body), {
    hide: own ? ["open_block"] : [],
    titleOf: (id) => ctx.grid.nodeOf(id)?.title || "",
    isMain,
    edit: (body) => editNode(body, "Size saved."),
  });
  panel = built;
  const first = !firstSeen() && loneStep(ctx.grid)?.node_id === node.node_id ? reasonFor(node.node_id) : "";
  card?.watch?.disconnect();
  const again = redraw && card?.id === node.node_id;
  const watch = new MutationObserver((records) => note(records)); // what a feature adds, even later (its read answers after the card is on show)
  const note = (records) => {
    for (const r of records) {
      if (r.target !== built.content && !r.target.classList?.contains("rows")) continue;
      for (const el of r.addedNodes) if (el.nodeType === 1) extras.push({ el, inRows: r.target.classList.contains("rows") });
    }
  };
  if (again) {
    // a change redraws the card: the rows a feature added are carried over, not asked for again (no read of its own)
    for (const x of extras) (x.inRows ? built.content.querySelector(".rows") || built.content : built.content).append(x.el);
  } else {
    extras = [];
    watch.observe(built.content, { childList: true, subtree: true });
    decorate("panel", built.content, node); // a feature may add to the panel (the same registry as the rows)
    note(watch.takeRecords());
  }
  orderRows(built.content);
  const body = composeCard(built, node, { isMain, reasonFor: (id) => reasonFor(id) });
  watch.takeRecords(); // the card's own arranging is not a feature's addition
  if (first) {
    // the card already says why it matters under the person's words: the first visit needs no second line, only to be remembered
    noteMet("why"); // the store hears of it for the person's other devices; this browser remembers at once, as before
    try {
      localStorage.setItem(FIRST_STEP_KEY, "1");
    } catch {
      /* no storage: the line shows again */
    }
  }
  if (offline) lockPanel(built.content);
  card = { ctx, id: node.node_id, square, own, body, content: built.content, extras, watch };
  if (!redraw || !sheet.redraw(built.content, { labelledby: built.labelledby, around: showCards(ctx, node, isMain) })) {
    const near = showCards(ctx, node, isMain);
    sheet.open(built.content, {
      labelledby: built.labelledby,
      from: square,
      focusInside: byKeyboard,
      around: near,
      onClose: () => {
        openFor = null;
        panel = null;
        card = null;
        cardTicket++;
        if (today) today.refresh(); // closing the panel brings the why-column back
        settleView(); // what waited for the sheet to close
      },
      // The mark goes when the panel has left the screen, not while it is still sliding away.
      onGone: () => {
        if (!square) return;
        square.removeAttribute("aria-selected");
        if (marked === square) marked = null;
      },
    });
  }
  if (today) today.refresh(); // the panel takes the why-column's place
}
const showPanel = (ctx, square, byKeyboard, own = false) => {
  const node = ctx.grid.nodeOf(square.dataset.node);
  if (!node) return;
  if (sheet.isOpen && openFor === square) return;
  around = null;
  drawCard(ctx, node, square, { byKeyboard, own });
};
// A change was made: the card on show says it at once (the band, the count, the key), and so do the cards around it.
const refreshCard = () => {
  if (!card || !sheet.isOpen || sheet.depth || !sheet.element?.contains(card.content)) return;
  const node = card.ctx.grid.nodeOf(card.id);
  if (node) drawCard(card.ctx, node, card.square, { own: card.own, redraw: true });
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
  // Opens a Goal's or Milestone's own 9x9 from the grid on show (the way `Open this pillar's grid` does) and resolves once it is on show.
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
    pillarsReady: () => day.pillars_ready || [],
    kept: () => day.header?.kept_for_later || [],
    firstSeen,
    guided: () => day.header?.guided || null,
    handover: () => !!day.header?.morning_ai,
    today: () => new Date(...String(day.day).split("-").map((n, i) => (i === 1 ? Number(n) - 1 : Number(n)))), // the page's day, not the clock's
    openPanel: (square) => showPanel(main, square, false),
    isOverview: () => trail.length === 1,
    onNext: why.show,
  });
  reasonFor = why.reasonFor;
  tray.el.append(why.line);
  // The tray stands under the board; the legend and the sentence about the goal make the left column of a computer's page and, on a phone, the legend follows the keys.
  main.el.after(tray.el);
  legend = createLegend(() => [...new Set(main.grid.cells.map((c) => c.node_id).filter(Boolean))].map((id) => main.grid.nodeOf(id)).filter(Boolean)); // GR40 B3, only the kinds on the grid
  const left = make("section", "c-left");
  left.dataset.cLeft = "";
  left.append(tray.intro, legend);
  tray.el.after(left);
  // On a computer the view keys (zoom, 3x3 view) stand at the foot of the left column, after the legend, in the page's flow: they never lie on the legend's last lines, whatever its height. On a phone they stay above the board.
  const tools = main.el.querySelector(":scope > .tools");
  const wide = matchMedia("(min-width: 700px)");
  const seatTools = () => {
    if (!tools) return;
    if (wide.matches) left.append(tools);
    else main.el.prepend(tools);
  };
  seatTools();
  wide.addEventListener("change", seatTools);
  today = {
    refresh: () => {
      tray.refresh();
      markFirstVisit();
      why.refresh();
      legend.update();
    },
  };
  tray.refresh();
  markFirstVisit();
  settleView();
}
// One 3x3 until the goal has two sides: with fewer than two pillars the page starts in that pillar's 3x3 (the main goal's own with none), with Today kept in
// place. It is only a default: the Overview key is always there. When a second pillar arrives the whole board shows and says so once. Nothing moves while a sheet is open.
function settleView() {
  if (setupDue || !today || trail.length !== 1 || sheet.isOpen) return;
  const around = (cell) => /^[456]-[456]$/.test(cell) && cell !== "5-5"; // the eight squares around the main goal hold its pillars
  const pillars = [...new Set(main.grid.cells.filter((c) => c.node_id && around(c.cell) && main.grid.nodeOf(c.node_id)?.type === "goal").map((c) => c.node_id))];
  const views = main.views;
  if (pillars.length < 2) {
    if (!started) {
      started = true;
      views.startIn(pillars[0] || null);
    }
    return;
  }
  started = true;
  if (views.isStart()) views.toOverview();
  if (!views.inOverview() || isMet("whole_board") || !isMet("pillar")) return; // an install from before the list was kept (no pillar met) is not told what it already knows
  const line = make("p", "whole-board-line", "Your main goal has more than one side. Here is the whole grid.");
  line.dataset.wholeBoard = "";
  main.el.before(line);
  noteMet("whole_board");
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
          if (prompt?.prompt) await prompt.prompt();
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
else if (day.header?.setup?.next && !(day.header.setup.complete === true && day.header.setup.ai_connected === true))
  import("./setup.js").then((m) => m.mountSetup({ host: main.el, compact: true, initial: day.header.setup, folded: day.header.setup.ai_connected === true }));
// A finished setup opens the first day by itself, once: right after the save that finished it (the page reloads), or on the first load that finds it finished.
const inTheDemo = day.header?.setup?.demo === true; // a demo store is not a setup just finished: no first day opens by itself
const finishedHere = day.header?.setup?.finished === true && !localStorage.getItem("intendora:first-day-seen") && !inTheDemo;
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
// A menu row that opens a screen first puts away the screen that is open: one screen at a time. (The capture phase runs before the screens' own listeners.)
const SCREEN_ROWS = ["history", "deep-dive", "traceability", "proposals", "awaiting", "weekly-review", "monthly-revision", "setup", "settings"];
document.addEventListener("intendora:menu", (e) => SCREEN_ROWS.includes(e.detail.item) && document.dispatchEvent(new CustomEvent("intendora:menu-close", { detail: { item: e.detail.item } })), true);
document.addEventListener("intendora:menu", (e) => e.detail.item === "setup" && openSetup());
document.addEventListener("intendora:break-down", (e) => {
  sheet.close(); // the card is put away: the setup screen it opens is not shown under it
  openSetup(e.detail.node_id);
}); // the panel's `Break this pillar down`: the setup asks about that goal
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

const trailBack = []; // one browser history entry for each grid opened on the trail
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
  trailBack.push(backLayer("grid", () => leaveTo(trail.length - 2))); // the browser Back button leaves a goal's own grid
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
  while (trailBack.length > trail.length - 1) trailBack.pop()();
  if (today) today.refresh();
  const back = first.opener?.isConnected ? first.opener : target.board.querySelector('[data-cell="5-5"]');
  if (back) back.focus({ preventScroll: true });
  if (fresh) fresh.arrive(target);
}

// ---------------------------------------------------------------- the menu
// A row is a screen that exists or will: the page announces the choice and the screen that owns it answers.
const top = document.querySelector(".top");
watchPages(document.querySelector("main.shell")); // a menu page is a layer too: the browser Back button leaves it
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
    onRefreshed: () => {
      notice.clearRefresh();
      setTimeout(() => {
        if (today) today.refresh(); // the tray and the why-column read the grid the read just painted (a new day's counts)
        settleView();
      }, 0); // after the read's cells are painted
    },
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
