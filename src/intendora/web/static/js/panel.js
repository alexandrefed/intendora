// What the panel says for one square: its face, its title and type, and the actions its state lists, in that order.
// The wording is the product's own. An action this slice does not show is left out, never shown disabled; pressing a key
// asks the page to write it (the page sends it, the panel only says what was pressed). Row icons wait for the icon set
// to carry them.
import { paintSquare, readTheme, plainIcon } from "./square.js";
import { write } from "./api.js";
import { isPillar } from "./kind.js";

const TYPE_WORD = { habit: "Habit", step: "Step", quest: "Quest", milestone: "Milestone", goal: "Goal" };
// Every key the panel can show. An action the server lists that is not here has no key: `mark_delivered` (9d)
// and `acknowledge` (9a) join when their screens exist
// (a key that does nothing is never shown). `undo` and `do_it_anyway` write.
const ROW_WORDS = {
  undo: "Undo",
  do_it_anyway: "Do it anyway",
  skip: "Skip",
  skip_time_slot: "Skip time slot",
  plan_for_today: "Plan for today",
  open_block: "Open its 3x3",
  confirm_achieved: "Reached?",
  done_yesterday: "Done yesterday",
  why: "Why",
  history: "History",
  open_goal_grid: "Open this pillar's grid",
  details: "Details",
  break_down: "Break this pillar down",
  add_successor: "What comes next",
};

// GR48 B: what a kind of square is, said once, in the panel of the first square of that kind the person opens, then never again
// (remembered per viewer, as the "Tap a square" line is; a store that fails shows the line again). A Goal's kind comes from the app
// (`node.goal_kind`); any other Goal is a goal inside a pillar; the centre square is the main goal.
const KIND_LINES = {
  main: "Main goal · the one goal in the centre until it is reached. Everything on your grid leads to it.",
  lasting: "Pillar, lasting · an area around your main goal that you keep up for good.",
  finishing: "Pillar, finishing · an area around your main goal with a finish line. When it is reached, the next pillar takes its square.",
  goal: "Goal · a goal inside one of your pillars, with a finish line. Press its square to open its 3x3.",
  milestone: "Milestone · a finish line someone could check, with a date. Its square shows the next step toward it.",
  quest: "Quest · a few steps that end in one result. Its square shows the next one.",
  step: "Step · one small thing, a few minutes, done once.",
  habit: "Habit · something you repeat. Its square shows what is left today.",
};
const TOLD_PREFIX = "intendora:kind-told:";
// What the person has met is kept in the store (the day's header carries it); `met` is the page's copy, set at load and from each patch.
const met = new Set();
export const setMet = (list) => {
  for (const key of list || []) met.add(key);
};
export const isMet = (key) => met.has(key);
// The first time a key is met, the store hears of it once; `failed` runs when it could not be told.
export function noteMet(key, failed) {
  if (!key || met.has(key)) return false;
  met.add(key);
  write("note_shown", { what: "met", targets: [key] }).then((out) => out.ok || failed?.());
  return true;
}
export function kindOf(node, isMain = false) {
  if (node.type !== "goal") return KIND_LINES[node.type] ? node.type : null;
  if (isMain || node.goal_kind === "main") return "main"; // W10: the main goal opened from its own 3x3 is still the main goal
  if (node.goal_kind === "lasting" || node.goal_kind === "finishing") return node.goal_kind;
  return "goal";
}
// One line, said the first time and then never again: a paragraph the first time `key` is asked for, null after that.
// A kind's line is kept in the store, so no other device repeats it; this browser's storage only stands in when the store could not be told.
export function sayOnce(key, words) {
  const told = () => {
    try {
      localStorage.setItem(TOLD_PREFIX + key, "1");
    } catch {
      /* no storage: the line shows each time */
    }
  };
  try {
    if (localStorage.getItem(TOLD_PREFIX + key)) return null;
  } catch {
    /* no storage */
  }
  if (!(key in KIND_LINES)) told();
  else if (!noteMet(`kind:${key}`, told)) return null;
  const p = document.createElement("p");
  p.className = "kind-line";
  p.dataset.kindLine = key;
  p.textContent = words;
  return p;
}
export function kindLine(node, isMain = false) {
  const kind = kindOf(node, isMain);
  return kind ? sayOnce(kind, KIND_LINES[kind]) : null;
}

// A step's size as the page says it: 5 min, 15 min, 30 min, 1 h; "" when the day sends none. Never added up across squares.
export const sizeWords = (node) => {
  const m = node.minutes;
  if (!Number.isInteger(m) || m < 1) return "";
  return m % 60 === 0 ? `${m / 60} h` : `${m} min`;
};
// A weekly Habit's count, in place of the day's: "1 of 3 this week"; "" for any other square.
export const weekWords = (node) => (node.week ? `${node.week.done} of ${node.week.count} this week` : "");

// A Milestone's finish line as the page says it, in its own language: "By Dec 12, 2027" (the page language's own order), or "By June 2027" for a date given as a month; "" without one.
export const byWords = (node) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(node.target_date || ""));
  if (!m || node.type !== "milestone") return "";
  const lang = document.documentElement.lang || undefined;
  const at = new Date(+m[1], +m[2] - 1, +m[3]);
  const monthEnd = node.date_precision === "month" && +m[3] === new Date(+m[1], +m[2], 0).getDate();
  const format = monthEnd ? { month: "long", year: "numeric" } : { day: "numeric", month: "short", year: "numeric" };
  return `By ${new Intl.DateTimeFormat(lang, format).format(at)}`;
};

// The same finish line as a tile of a 3x3 says it, short enough for its own line: "By 14 Dec", with the year only when it is not this year, and "By June 2027" for a month. A bare "en" reads day first, as the tile has the room for one line.
export const byShort = (node) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(node.target_date || ""));
  if (!m || node.type !== "milestone") return "";
  const lang = document.documentElement.lang || undefined;
  const at = new Date(+m[1], +m[2] - 1, +m[3]);
  const monthEnd = node.date_precision === "month" && +m[3] === new Date(+m[1], +m[2], 0).getDate();
  const locale = lang === "en" ? "en-GB" : lang;
  const format = monthEnd ? { month: "long", year: "numeric" } : at.getFullYear() === new Date().getFullYear() ? { day: "numeric", month: "short" } : { day: "numeric", month: "short", year: "numeric" };
  return `By ${new Intl.DateTimeFormat(locale, format).format(at)}`;
};

const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : s);

// The time slot a Done is for: the first one still pending (what `Done, <slot>` says).
export const pendingSlot = (node) => (node.type === "habit" ? (node.time_slots || []).find((s) => s.status === "pending") || null : null);

export function doneWord(node) {
  if (node.type === "quest" || node.type === "milestone") return "Done next step";
  const slots = node.time_slots || [];
  if (node.type === "habit" && slots.length) {
    const slot = pendingSlot(node) || slots[0];
    return `Done, ${cap(slot.name)}`;
  }
  return "Done";
}

// The panel's status line: where the square stands today, in the page's own words ("Morning skipped. Evening available.
// 0 of 1 today."), and through which AI a Done came.
export function statusOf(node) {
  const parts = [];
  const counted = ["habit", "step", "quest"].includes(node.type);
  const slots = node.time_slots || [];
  if (node.state === "parked") parts.push("Parked.");
  else if (counted && node.target === 0 && node.week) parts.push(`${weekWords(node)}.`);
  else if (counted && node.target === 0) parts.push(node.rest_days ? `Resting today. Comes back on ${node.rest_days}.` : "Resting today.");
  else if (counted) {
    const skipped = slots.filter((s) => s.status === "skipped");
    if (skipped.length) {
      for (const s of skipped) parts.push(`${cap(s.name)} skipped.`);
      for (const s of slots.filter((x) => x.status === "pending")) parts.push(`${cap(s.name)} available.`);
    }
    // a count never passes its number for the day: once it is reached the line says so, and any more Dones recorded are in History
    parts.push(`${weekWords(node) || (node.target > 0 && node.done_today >= node.target ? "Done for today" : `${node.done_today} of ${node.target} today`)}.`);
  } else if (node.state === "achieved") parts.push("Reached.");
  else if (node.ready) parts.push("Can be marked reached.");
  else parts.push("In progress.");
  if (node.waiting_ack) parts.push("Waiting for your harvest.");
  if (node.through_ai) parts.push(`Marked through ${node.ai_name || "your AI"}.`);
  return parts.join(" ");
}
// The rows in the order a person needs them: what is done most first (`Reached?` leading), then what is known about the square (what comes next,
// its details, why, history), then, after a gap, the quieter ones that change where it stands (Move, Retire, Archive). Called once every
// feature has added its rows; a key that arrives later (a proposal, a waiting square to place) keeps the place it was added at.
const ABOUT = ["add_successor", "break_down", "details", "colour_icon", "why", "history"];
const QUIET = ["move", "retire", "archive"];
export function orderRows(root) {
  const rows = root.querySelector(".rows");
  if (!rows) return;
  const rank = (key) => {
    const action = key.dataset.action;
    if (QUIET.includes(action)) return 3;
    if (ABOUT.includes(action)) return 2 + ABOUT.indexOf(action) / 10;
    return action === "confirm_achieved" ? 0 : 1;
  };
  const sorted = [...rows.children].map((key, i) => [key, i]).sort((a, b) => rank(a[0]) - rank(b[0]) || a[1] - b[1]).map(([key]) => key);
  rows.append(...sorted);
  sorted.filter((key) => QUIET.includes(key.dataset.action)).forEach((key, i) => {
    key.classList.add("quiet");
    key.classList.toggle("quiet-first", i === 0);
  });
}

// A feature adds rows to a panel as it is built: `fn(panel, node)` is called once the panel is ready, before it is shown.
const decorators = [];
export const decoratePanel = (fn) => {
  decorators.push(fn);
};

export function press(btn) {
  const on = () => btn.classList.add("down");
  const off = () => btn.classList.remove("down");
  btn.addEventListener("pointerdown", on);
  for (const type of ["pointerup", "pointercancel", "pointerleave", "blur"]) btn.addEventListener(type, off);
}

// What each key writes: the kind of event and, for a time slot, which one.
export function writeFor(action, node) {
  if (action === "done") {
    const slot = pendingSlot(node);
    return { kind: "done", node_id: node.node_id, ...(slot ? { time_slot: slot.name } : {}) };
  }
  if (action === "do_it_anyway") return { kind: "extra", node_id: node.node_id };
  if (action === "skip") return { kind: "skipped", node_id: node.node_id };
  if (action === "done_yesterday") return { kind: "done", node_id: node.node_id, done_yesterday: true };
  if (action === "plan_for_today") return { kind: "planned_today", node_id: node.node_id };
  if (action === "skip_time_slot") {
    const slot = (node.time_slots || []).find((s) => s.status === "pending");
    return { kind: "skipped", node_id: node.node_id, ...(slot ? { time_slot: slot.name } : {}) };
  }
  return null;
}

// The head of a panel: the square's own small picture, its title, its type and where it stands today. `titleId` names the title for the
// sheet's `aria-labelledby`; the desktop's "Suggested next" card builds the same head and passes none.
// `titleOf(id)` names another square of the day, for "After: <title>" on a square that waits for it.
export function panelHead(node, titleId = null, titleOf = null) {
  const who = document.createElement("div");
  who.className = "who";
  const mini = document.createElement("div");
  mini.setAttribute("aria-hidden", "true");
  paintSquare(mini, node, readTheme(), node.state === "centre", true);
  plainIcon(mini); // the panel's own small square is a picture, not a button
  mini.classList.add("mini");
  mini.removeAttribute("aria-label");
  const words = document.createElement("div");
  const h = document.createElement("h3");
  if (titleId) h.id = titleId;
  h.textContent = node.title;
  const p = document.createElement("p");
  p.textContent = isPillar(node) ? "Pillar" : TYPE_WORD[node.type] || cap(node.type);
  const by = byWords(node);
  const size = sizeWords(node);
  if (by) {
    const when = document.createElement("span");
    when.className = "by";
    when.dataset.by = "";
    when.textContent = by;
    p.append(when);
  }
  if (size) {
    const small = document.createElement("span");
    small.className = "size";
    small.dataset.size = "";
    small.textContent = size;
    p.append(small);
  }
  const follows = node.waits_behind && titleOf ? titleOf(node.waits_behind) : "";
  const status = document.createElement("p");
  status.dataset.status = "";
  status.className = "status";
  status.textContent = statusOf(node);
  words.append(h, p);
  if (follows) {
    const after = document.createElement("p");
    after.className = "after";
    after.dataset.after = "";
    after.textContent = `After: ${follows}`;
    words.append(after);
  }
  words.append(status);
  who.append(mini, words);
  return { who, title: h };
}

// The panel's primary key for a square: the green `Done` (or `Done next step`, `Done, Evening`) that asks the page to write one event.
export function doneKey(node, onAction) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.dataset.action = "done";
  btn.className = "done";
  btn.textContent = doneWord(node);
  press(btn);
  const body = writeFor("done", node);
  if (body && onAction) btn.addEventListener("click", () => onAction("done", body));
  return btn;
}

const SIZES = [[5, "5 min"], [15, "15 min"], [30, "30 min"], [60, "1 h"]];

// A Step's four sizes as one row of tiles, the saved one pressed. A press asks `edit` (the page's edit_node, true when it was saved) and
// the row, and the size said under the title, follow at once.
function sizeKeys(root, node, edit) {
  const row = document.createElement("div");
  row.className = "stiles";
  row.dataset.sizes = "";
  const tiles = SIZES.map(([minutes, words]) => {
    const tile = document.createElement("button");
    tile.type = "button";
    tile.className = "stile";
    tile.dataset.size = String(minutes);
    tile.setAttribute("aria-pressed", String(node.minutes === minutes));
    tile.textContent = words;
    press(tile);
    tile.addEventListener("click", async () => {
      if (node.minutes === minutes || !(await edit({ node_id: node.node_id, version: node.seq, fields: { minutes } }))) return;
      node.minutes = minutes;
      for (const t of tiles) t.setAttribute("aria-pressed", String(t === tile));
      const said = root.querySelector(".who .size") || root.querySelector(".who p").appendChild(Object.assign(document.createElement("span"), { className: "size" }));
      said.textContent = sizeWords(node);
    });
    return tile;
  });
  row.append(...tiles);
  return row;
}

// `opts.hide` leaves keys out (a Goal's panel opened from inside its own 3x3 has no `Open its 3x3`).
export function buildPanel(node, onAction, opts = {}) {
  const hide = new Set(opts.hide || []);
  const root = document.createElement("div");
  root.className = "panel";

  const { who, title: h } = panelHead(node, "sheet-title", opts.titleOf);
  root.append(who);
  const told = opts.kindLine === false ? null : kindLine(node, !!opts.isMain);
  if (told) root.append(told);
  // A refusal of a key's write shows here, near the finger, and never at the top of the page.
  const problem = document.createElement("p");
  problem.dataset.panelProblem = "";
  problem.className = "panel-problem";
  problem.setAttribute("role", "status");
  problem.hidden = true;
  root.append(problem);

  const rows = document.createElement("div");
  rows.className = "rows";
  const keys = [];
  // A square with no `Done` has `Reached?` as its one primary key; with a `Done`, `Done` is, and `Reached?` is the first row.
  const reachIsPrimary = (node.actions || []).includes("confirm_achieved") && !(node.actions || []).includes("done");
  for (const action of node.actions || []) {
    if (hide.has(action)) continue;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.dataset.action = action;
    if (action === "done") {
      btn.className = "done";
      btn.textContent = doneWord(node);
      keys.unshift(btn);
    } else if (ROW_WORDS[action]) {
      btn.className = action === "confirm_achieved" && reachIsPrimary ? "row primary" : "row";
      const label = document.createElement("span");
      label.textContent = ROW_WORDS[action];
      btn.append(label);
      keys.push(btn);
    } else {
      continue;
    }
    press(btn);
    if (action === "confirm_achieved") {
      // The confirmation sheet is not the panel's to build: say which node the person chose and let the page open it.
      btn.addEventListener("click", () =>
        btn.dispatchEvent(new CustomEvent("confirm-achieved", { bubbles: true, detail: { node_id: node.node_id } })),
      );
    }
    const body = writeFor(action, node);
    if (action === "undo" && onAction) btn.addEventListener("click", () => onAction(action, { event_id: node.undo_event_id }));
    else if (body && onAction) btn.addEventListener("click", () => onAction(action, body));
    else if ((action === "open_block" || action === "open_goal_grid" || action === "details") && onAction) btn.addEventListener("click", () => onAction(action, null));
    else if (action === "break_down") btn.addEventListener("click", () => document.dispatchEvent(new CustomEvent("intendora:break-down", { detail: { node_id: node.node_id } }))); // the page's own feature answers the event
  }
  const primary = keys.find((k) => k.classList.contains("done") || k.classList.contains("primary"));
  if (primary) root.append(primary);
  for (const k of keys) if (k !== primary) rows.append(k);
  root.append(rows);
  if (node.type === "step" && opts.edit) root.append(sizeKeys(root, node, opts.edit)); // below the action keys: Done and Undo stay first
  for (const decorate of decorators) decorate(root, node);
  return {
    content: root,
    labelledby: h.id,
    problem(message) {
      problem.textContent = message || "";
      problem.hidden = !message;
    },
  };
}
