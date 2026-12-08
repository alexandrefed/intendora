// What the panel says for one square: its face, its title and type, and the actions its state lists, in that order.
// The wording is the product's own. An action this slice does not show is left out, never shown disabled; pressing a key
// asks the page to write it (the page sends it, the panel only says what was pressed). Row icons wait for the icon set
// to carry them.
import { paintSquare, readTheme } from "./square.js";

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
  confirm_achieved: "Confirm achieved",
  done_yesterday: "Done yesterday",
  why: "Why",
  history: "History",
  open_goal_grid: "Open goal grid",
  details: "Details",
  break_down: "Break this goal down",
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
export function kindOf(node, isMain = false) {
  if (node.type !== "goal") return KIND_LINES[node.type] ? node.type : null;
  if (isMain || node.goal_kind === "main") return "main"; // W10: the main goal opened from its own 3x3 is still the main goal
  if (node.goal_kind === "lasting" || node.goal_kind === "finishing") return node.goal_kind;
  return "goal";
}
// One line, said the first time and then never again: a paragraph the first time `key` is asked for, null after that.
export function sayOnce(key, words) {
  try {
    if (localStorage.getItem(TOLD_PREFIX + key)) return null;
    localStorage.setItem(TOLD_PREFIX + key, "1");
  } catch {
    /* no storage: the line shows each time */
  }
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
  else if (counted && node.target === 0) parts.push("Resting today.");
  else if (counted) {
    const skipped = slots.filter((s) => s.status === "skipped");
    if (skipped.length) {
      for (const s of skipped) parts.push(`${cap(s.name)} skipped.`);
      for (const s of slots.filter((x) => x.status === "pending")) parts.push(`${cap(s.name)} available.`);
    }
    parts.push(`${node.done_today} of ${node.target} today.`);
  } else if (node.state === "achieved") parts.push("Achieved.");
  else if (node.ready) parts.push("Ready to confirm.");
  else parts.push("In progress.");
  if (node.waiting_ack) parts.push("Waiting for your harvest.");
  if (node.through_ai) parts.push(`Marked through ${node.ai_name || "your AI"}.`);
  return parts.join(" ");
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
export function panelHead(node, titleId = null) {
  const who = document.createElement("div");
  who.className = "who";
  const mini = document.createElement("div");
  mini.setAttribute("aria-hidden", "true");
  paintSquare(mini, node, readTheme(), false, true); // the panel's own small square is a picture, not a button
  mini.classList.add("mini");
  mini.removeAttribute("aria-label");
  const words = document.createElement("div");
  const h = document.createElement("h3");
  if (titleId) h.id = titleId;
  h.textContent = node.title;
  const p = document.createElement("p");
  p.textContent = TYPE_WORD[node.type] || cap(node.type);
  const status = document.createElement("p");
  status.dataset.status = "";
  status.className = "status";
  status.textContent = statusOf(node);
  words.append(h, p, status);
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

// `opts.hide` leaves keys out (a Goal's panel opened from inside its own 3x3 has no `Open its 3x3`).
export function buildPanel(node, onAction, opts = {}) {
  const hide = new Set(opts.hide || []);
  const root = document.createElement("div");
  root.className = "panel";

  const { who, title: h } = panelHead(node, "sheet-title");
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
      btn.className = "row";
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
  const primary = keys.find((k) => k.classList.contains("done"));
  if (primary) root.append(primary);
  for (const k of keys) if (k !== primary) rows.append(k);
  root.append(rows);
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
