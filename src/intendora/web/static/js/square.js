// One square: its face, its wall, its height and its icon. The face comes from colour.js; no colour is typed here.
// To redraw the square, change paintSquare below and nothing else: every grid, panel and sheet paints a square only by calling
// paintSquare(el, node, theme, isCentre, plain) (grid.js, views.js, panel.js, features/50-confirm.js). It paints ONE element from ONE node
// state (node = null paints an empty square). The grid owns the element, its id and its position; paintSquare never moves or renames it.
import { mix, wall, height, contrast, withAlpha, rampIndex } from "./colour.js";
import { ICONS, VIEWBOX } from "./icons.js";
import { kindGlyph, progressDrawing, MAX_MARKS } from "./glyphs.js";
import { isPillar } from "./kind.js";

// Only the main goal carries the target. A pillar takes its own icon; one with none (or the target, which is the main goal's) shows a neutral one that no kind and no state uses.
const PILLAR_FALLBACK_ICON = "compass";
const goalIcon = (node) => (node.state === "centre" ? "target" : ICONS[node.icon] && node.icon !== "target" ? node.icon : PILLAR_FALLBACK_ICON); // a 3x3 paints the main goal as a tile that is not "the centre", so its state says what it is
const TYPE_ICON = {
  habit: "repeat",
  step: "arrow-fat-line-right",
  quest: "list-numbers",
  milestone: "flag-pennant",
  goal: "target",
};
const FLAT_STATES = new Set(["parked", "resting"]);
const COUNTED = new Set(["habit", "step", "quest", "milestone"]);
// A Milestone with no count today keeps a neutral face: the neutral colour a little toward the panel surface.
const MILESTONE_TOWARD_PANEL = 0.35;
const GOAL_LIT = 0.09; // the top of a goal's face is its colour a little toward white
// A kind's contour is the square's face a good deal darker, so it reads against the face whatever the face is.
const EDGE_DARKEN_LIGHT = 0.45;
const EDGE_DARKEN_DARK = 0.6;
const EDGE_MIN_CONTRAST = 3; // a face the named amount leaves short of this is darkened further, in steps, until it reads
const EDGE_STEP = 0.05;

export function readTheme() {
  const css = getComputedStyle(document.documentElement);
  const tok = (name) => css.getPropertyValue(`--${name}`).trim();
  const dark = matchMedia("(prefers-color-scheme: dark)").matches || document.documentElement.dataset.theme === "dark";
  return {
    dark,
    ramp: [0, 1, 2, 3, 4].map((i) => tok(`ramp-${i}`)),
    pillars: [1, 2, 3, 4, 5, 6, 7, 8].map((i) => tok(`pillar-${i}`)),
    neutral: tok("square-neutral"),
    goalMain: tok("goal-main"),
    goalMainText: tok("goal-main-text"),
    end: tok("ramp-4"),
    washStart: tok("board-wash-start"),
    washEnd: tok("board-wash-end"),
    goal: tok("goal-default"),
    darkening: parseFloat(tok(dark ? "relief-side-darkening-dark" : "relief-side-darkening-light")),
    across: parseFloat(tok("relief-side-across-per-down")),
    milestone: parseFloat(tok("relief-milestone")),
    goalHeight: parseFloat(tok("relief-goal-off")),
    goalOn: parseFloat(tok("relief-goal-on")),
    press: parseFloat(tok("motion-goal-press")) || 90,
    settle: parseFloat(tok("motion-goal-settle")) || 240,
    travel: parseFloat(tok("motion-goal-travel")) || 340,
    panel: tok("surface-panel"),
    ink: tok("square-text"),
    goalText: tok("goal-default-text"),
    emptyLine: tok("square-empty-line"),
  };
}

// The colours the panel and its keys derive from the board's: computed by colour.js, set on the page, drawn by app.css.
const WHITE = "#FFFFFF";
const BLACK = "#000000";
const SHEET = {
  light: { a: 0.38, b: 0.3, side: 0.16 },
  dark: { a: 0.08, b: 0.06, side: 0.55 },
};
const KEY_SIDE = 0.22;
const KEY_LOW_OPACITY = 0.75;
const EMPTY_LINE_OPACITY = 0.35;

export function applyDerived(theme, root = document.documentElement) {
  const set = SHEET[theme.dark ? "dark" : "light"];
  const put = (name, value) => root.style.setProperty(name, value);
  put("--sheet-a", mix(theme.washStart, WHITE, set.a));
  put("--sheet-b", mix(theme.washEnd, WHITE, set.b));
  put("--sheet-side", mix(theme.washEnd, BLACK, set.side));
  put("--key-green", theme.end);
  put("--key-green-side", mix(theme.end, BLACK, KEY_SIDE));
  put("--key-low", withAlpha(theme.panel, KEY_LOW_OPACITY));
  if (/^#[0-9a-fA-F]{6}$/.test(theme.emptyLine || "")) put("--square-empty-line-soft", withAlpha(theme.emptyLine, EMPTY_LINE_OPACITY)); // an empty square's contour is faint (GR40)
}

// The contour of a kind: the face darkened by the named amount, and further while it reads under 3:1 against the face.
function edgeOf(faceHex, dark) {
  let amount = dark ? EDGE_DARKEN_DARK : EDGE_DARKEN_LIGHT;
  let edge = mix(faceHex, BLACK, amount);
  while (amount < 0.95 && contrast(edge, faceHex) < EDGE_MIN_CONTRAST) {
    amount += EDGE_STEP;
    edge = mix(faceHex, BLACK, amount);
  }
  // a face already too dark to out-darken (black reads under 3:1 on it) takes a lighter contour instead
  for (amount = EDGE_STEP; contrast(edge, faceHex) < EDGE_MIN_CONTRAST && amount < 0.95; amount += EDGE_STEP) edge = mix(faceHex, WHITE, amount);
  return edge;
}

// The face of an action square: its stop on the five-colour ramp when it has a count today, else the neutral face.
export function face(theme, node) {
  const stop = rampIndex(node.priority, node.done_today, node.target);
  return stop === null ? mix(theme.neutral, theme.panel, MILESTONE_TOWARD_PANEL) : theme.ramp[stop];
}

function wallShadow(faceHex, theme, h) {
  const colour = wall(faceHex, theme.darkening);
  const steps = [];
  const at = (i) => steps.push(`${(i * theme.across).toFixed(1)}px ${i}px 0 ${colour}`);
  for (let i = 1; i <= Math.floor(h); i++) at(i);
  // A fractional height draws its last step at the fraction (1.5 px of wall, not 2).
  if (h > Math.floor(h)) at(Math.round(h * 100) / 100);
  return steps.length ? steps.join(",") : "0 0 0 transparent";
}

function icon(name) {
  const body = ICONS[name] || ICONS[TYPE_ICON.goal];
  return `<svg viewBox="${VIEWBOX}" aria-hidden="true">${body}</svg>`;
}

// The person's choice of drawing (Settings, "Drawings in the squares"): fill, dots, ring, bars or illustrated; an old "plain" reads as fill.
// The duotone icons load only for the last.
export const DRAWING_STYLES = ["fill", "dots", "ring", "bars", "illustrated"];
export function drawingStyle() {
  const v = document.documentElement.dataset.drawings;
  return DRAWING_STYLES.includes(v) ? v : "fill";
}
const illustrated = () => drawingStyle() === "illustrated";
let duotone = null;
const iconIn = (name) => `<svg viewBox="${VIEWBOX}" aria-hidden="true">${(illustrated() && duotone?.[name]) || ICONS[name] || ICONS[TYPE_ICON.goal]}</svg>`;
// An icon in the style in use: the same names in both styles, the duotone weight only in the illustrated one.
export const drawingIcon = iconIn;
export function loadDrawings() {
  if (duotone || !illustrated()) return Promise.resolve();
  return import("./icons-duotone.js").then(
    (m) => {
      duotone = m.ICONS;
      redrawInsides();
    },
    () => {},
  );
}

const flagged = (node) => ({
  important: node.priority === "iu" || node.priority === "i",
  urgent: node.priority === "iu" || node.priority === "u",
});

const mark = (name, text, inner) =>
  `<span class="mk mk-${name}" data-mark="${name}" aria-hidden="true">${inner ?? text ?? ""}</span>`;

// The marks of one square, in the order they are drawn. A mark exists only when its state is true.
function marksOf(node) {
  const out = [];
  if (node.type === "milestone") out.push(mark("fold")); // the folded corner: a Milestone's own shape
  const quiet = FLAT_STATES.has(node.state);
  if (!quiet && node.waiting_ack) {
    out.push(mark("hourglass", "", icon("hourglass-medium")));
  } else if (!quiet && COUNTED.has(node.type) && node.target > 0) {
    if (node.done_today > node.target) out.push(mark("over", node.badge));
    else if (node.done_today === node.target) out.push(mark("check", "", icon("check")));
    else out.push(mark("count", node.badge));
  }
  if (!quiet && node.ready) out.push(mark("diamond"));
  if (node.suggested_next) out.push(mark("underline"));
  return out.join("");
}

// What is drawn inside, by the style in use. Plain (the default): a Habit, Step, Quest or Milestone shows the icon of its kind at every count, nothing nearer the person's eye changing but the colour, the height and the count. Dots, Ring and Bars draw the progress in the icon's place (Dots and Bars hold up to five counts and
// fall back to the plain icon past that). Illustrated: a glyph of its kind that shows the progress. A Goal, the main goal and a resting square keep the duotone icon.
function insideOf(el, node, own) {
  delete el.__pf;
  const style = el.__style || drawingStyle();
  if (node.state !== "resting" && COUNTED.has(node.type)) {
    if (style === "illustrated") return kindGlyph(node.type, node.state === "parked" ? 0 : node.done_today, node.target);
    const counted = !FLAT_STATES.has(node.state) && node.target > 0;
    // Dots, Ring and Bars show the empty drawing at nothing done and the whole one at done.
    if (counted && style !== "fill" && !(style !== "ring" && node.target > MAX_MARKS)) return progressDrawing(style, node.done_today, node.target);
  }
  return iconIn(own);
}

function putInside(el, d) {
  el.insertAdjacentHTML("afterbegin", insideOf(el, d.node, d.own, d.colour));
  const pf = el.__pf && el.querySelector(":scope > .pf");
  if (pf) {
    pf.style.setProperty("--p", el.__pf.p);
    pf.style.setProperty("--fill", el.__pf.fill);
  }
}

// The person changed the style (or the duotone icons arrived): every painted square draws its inside again, its face and marks untouched.
// `roots` also names the grids that are off the page while another screen is open.
// A 3x3 tile never carries the darker lower half (it would take the text under 4.5:1): where the style would draw it, the tile draws the kind's own glyph (a Habit's loop that closes) behind and beside the text instead.
export function tileBackdrop(el, node, theme = readTheme()) {
  const fill = el.querySelector(":scope > .pf");
  if (fill) fill.remove();
  if (!node || !COUNTED.has(node.type) || node.state === "resting" || FLAT_STATES.has(node.state) || !(node.target > 0)) return;
  // At tile size the Habit's pencil-in-a-loop reads as an "edit" sign: a Habit's tile draws the plain ring that closes by stages instead.
  if (node.type === "habit") {
    el.querySelector(":scope > svg.kg")?.remove();
    if (!el.querySelector(":scope > .pd")) el.insertAdjacentHTML("afterbegin", progressDrawing("ring", node.done_today, node.target));
  } else if (!el.querySelector(":scope > .pd, :scope > svg.kg")) el.insertAdjacentHTML("afterbegin", kindGlyph(node.type, node.done_today, node.target));
  // The drawing is drawn in the colour opposite to the text (white behind dark text, black behind light text), so it only ever lifts the text's contrast with what is under it.
  const text = /^#[0-9a-fA-F]{6}$/.test(el.style.color) ? el.style.color : theme.ink; // a parked face sets its own text colour, read back as rgb(): then the page's ink is the near enough guide
  const back = contrast(text, "#FFFFFF") >= contrast(text, "#000000") ? "#FFFFFF" : "#000000";
  for (const d of el.querySelectorAll(":scope > .pd, :scope > svg.kg")) d.style.color = back;
}

// A square drawn small (the head of "Why it matters", the chain's markers) is a picture of the kind: its icon, never a blank face where a drawing would be too small to read.
export function plainIcon(el) {
  for (const d of el.querySelectorAll(":scope > .pd, :scope > .pf, :scope > svg.kg")) d.remove();
  const d = el.__draw;
  if (d && d.node.state !== "resting" && !el.querySelector(":scope > svg")) el.insertAdjacentHTML("afterbegin", iconIn(d.own));
}

// A Today key's square: the kind's icon, and a Habit's plain closing ring where the pencil loop would read as "edit".
export function keyDrawing(el) {
  const d = el.__draw;
  if (d?.node.type !== "habit" || !(d.node.target > 0) || d.node.done_today >= d.node.target || d.node.state === "resting" || FLAT_STATES.has(d.node.state)) return;
  for (const g of el.querySelectorAll(":scope > svg.kg, :scope > .pd")) g.remove();
  el.querySelector(":scope > svg")?.remove();
  el.insertAdjacentHTML("afterbegin", progressDrawing("ring", d.node.done_today, d.node.target));
}

export function redrawInsides(roots = [document]) {
  for (const el of roots.flatMap((r) => [...r.querySelectorAll(".sq")])) {
    const d = el.__draw;
    if (!d || el.querySelector(":scope > .sq-photo")) continue;
    el.querySelector(":scope > .pf")?.remove();
    el.querySelector(":scope > .pd")?.remove();
    el.querySelector(":scope > svg")?.remove();
    putInside(el, d);
    // A 3x3 tile keeps its kind icon in its own bottom row: only a drawing goes in beside the text, never a second icon.
    if (el.classList.contains("tile")) {
      for (const v of el.querySelectorAll(":scope > svg:not(.kg)")) v.remove();
      tileBackdrop(el, d.node);
    }
  }
}

// A small live sample of one style, for the Settings choice: a Habit at two of three, painted in that style whatever the page uses.
export function sampleSquare(style, theme = readTheme()) {
  const holder = document.createElement("span");
  holder.className = "drawing-sample";
  holder.setAttribute("aria-hidden", "true");
  const sq = document.createElement("span");
  sq.__style = style;
  const node = { node_id: "sample", type: "habit", state: "active", priority: "i", level: 1, done_today: 2, target: 3, label: "2/3", badge: "2/3", title: "", owner: "person" };
  paintSquare(sq, node, theme, false, true);
  sq.removeAttribute("aria-label");
  for (const m of sq.querySelectorAll(".mk")) m.remove(); // a sample shows the drawing alone, not the marks
  holder.append(sq);
  return holder;
}

// The icon line: a board square narrower than this shows its face, its contour and ONE icon and nothing else. The one place the number lives: grid.js and the tests read it from here (app.css only reacts to `data-small`).
export const ICON_LINE_PX = 56;
// A board square narrower than this (and wider than the icon line) has a title and its count but no room for a drawing beside them: the drawing is left out and the count carries the progress.
export const DRAWING_LINE_PX = 72;

const TYPE_NAME = { habit: "Habit", step: "Step", quest: "Quest", milestone: "Milestone", goal: "Goal" };

// The accessible name: the title, the type, the count when there is one, then each state that is true.
function nameOf(node) {
  const { important, urgent } = flagged(node);
  const head = COUNTED.has(node.type) && node.target > 0 && node.label ? node.label : `${node.title}, ${isPillar(node) ? "Pillar" : node.goal_kind === "main" ? "Main goal" : TYPE_NAME[node.type] || node.type}`;
  const facts = [];
  if (important) facts.push("Important");
  if (urgent) facts.push("Urgent");
  if (node.state === "resting") facts.push("Resting");
  if (node.state === "parked") facts.push("Parked");
  if (node.not_broken_down) facts.push("Not broken down yet");
  if (node.waiting_ack) facts.push("Waiting for your harvest");
  if (node.ready) facts.push("Ready to confirm");
  if (node.suggested_next) facts.push("Suggested next");
  // The owner is the last fact (type, title, state, count, priority, owner): the person reads "You", an agent its own name.
  facts.push(`Owner: ${!node.owner || node.owner === "person" ? "You" : String(node.owner).replace(/^agent:/, "")}`);
  return [head, ...facts].join(", ");
}

// A pillar that has no colour of its own takes the "night to sea" colour of its place around the main goal, clockwise from the top left,
// so the same pillar reads as one thing in the middle block and at the centre of its own block. Nothing is stored.
const RING = ["4-4", "4-5", "4-6", "5-6", "6-6", "6-5", "6-4", "5-4"];
const placeColour = new Map(); // node id -> the colour of its place, for the main grid's pillars
export function setPlaceColours(cells, theme = readTheme()) {
  placeColour.clear();
  for (const c of cells) {
    const at = RING.indexOf(c.cell);
    if (c.node_id && at >= 0) placeColour.set(c.node_id, theme.pillars[at]);
  }
}

export function paintSquare(el, node, theme, isCentre, plain = false) {
  el.className = "sq";
  el.style.removeProperty("color"); // a parked face sets its own text colour below
  if (!node) {
    el.style.removeProperty("--edge");
    el.style.removeProperty("--fold-flap");
    el.classList.add("empty");
    el.style.removeProperty("--goal-lit");
    el.style.setProperty("--h", "0px");
    el.style.removeProperty("background-color");
    el.style.setProperty("--wall", "0 0 0 transparent");
    // In the 9x9 every empty square says where it is, so a screen reader can tell them apart; a 3x3's tiles keep the short name.
    const at = /^sq-(\d)-(\d)$/.exec(el.id || "");
    el.setAttribute("aria-label", at ? `Empty square, row ${at[1]}, column ${at[2]}` : "Empty square");
    el.innerHTML = icon("plus");
    delete el.__draw;
    return;
  }
  const level = Number(node.level) || 0;
  let colour = face(theme, node); // the face: the square's background-color
  let h;
  let wallOf = colour;
  if (node.type === "goal") {
    el.classList.add("goal");
    if (isCentre) el.classList.add("main");
    const mainGoal = isCentre;
    const fallback = mainGoal ? theme.goalMain : (!isCentre && placeColour.get(node.node_id)) || theme.goal;
    const own = !mainGoal && /^#[0-9a-fA-F]{6}$/.test(node.goal_colour || "") ? node.goal_colour : fallback; // the main goal is always gold
    el.style.setProperty("--goal", own);
    el.style.setProperty("--goal-lit", mix(own, WHITE, GOAL_LIT));
    const text = own === theme.goalMain ? theme.goalMainText : contrast(own, theme.goalText) >= contrast(own, theme.ink) ? theme.goalText : theme.ink;
    if (own === theme.goal) el.style.removeProperty("--goal-text");
    else el.style.setProperty("--goal-text", text);
    wallOf = own;
    h = node.state === "parked" ? 0 : theme.goalHeight;
    if (node.state === "parked") el.classList.add("flat");
  } else if (node.type === "milestone") {
    el.classList.add("milestone");
    h = theme.milestone;
    colour = face(theme, node);
    wallOf = colour;
  } else if (FLAT_STATES.has(node.state)) {
    el.classList.add("flat");
    h = 0;
  } else {
    h = height(level);
  }
  el.__wall = wallOf;
  // Set in place, not removed first: a repaint keeps each property where the first paint put it, so the style reads the same after an Undo.
  if (COUNTED.has(node.type)) el.style.setProperty("--edge", edgeOf(colour, theme.dark));
  else el.style.removeProperty("--edge");
  if (COUNTED.has(node.type) && node.type === "milestone") el.style.setProperty("--fold-flap", wall(wallOf, theme.darkening));
  else el.style.removeProperty("--fold-flap");
  if (FLAT_STATES.has(node.state)) el.classList.add(node.state);
  if (node.state === "resting") {
    el.style.removeProperty("background-color"); // a resting square carries no palette face: the stylesheet draws it
  } else {
    el.style.backgroundColor = colour;
  }
  el.style.setProperty("--h", `${h}px`);
  el.style.setProperty("--wall", h ? wallShadow(wallOf, theme, h) : "0 0 0 transparent");
  el.dataset.type = node.type;
  el.setAttribute("aria-label", nameOf(node));
  const own = node.state === "resting" ? "moon" : node.type === "goal" && isCentre ? "target" : node.type === "goal" ? goalIcon(node) : TYPE_ICON[node.type] || TYPE_ICON.goal;
  // A Goal is a not-pressed button to a screen reader; `aria-pressed` is not allowed on a gridcell, so the button sits inside it.
  // Its events bubble to the gridcell's own handlers. It is never a tab stop: the gridcell keeps the one.
  el.innerHTML = marksOf(node);
  if (node.type === "goal" && !plain) {
    const goalButton = document.createElement("button");
    goalButton.type = "button";
    goalButton.className = "goal-btn";
    goalButton.tabIndex = -1;
    goalButton.setAttribute("aria-pressed", "false");
    goalButton.setAttribute("aria-label", nameOf(node));
    el.append(goalButton);
  }
  el.__draw = { node, own, colour };
  putInside(el, el.__draw);
  if (node.state === "parked") {
    // GR28: the title on a parked face is read at 4.5:1 or better, whichever of the page's dark and light texts does best on that face
    const options = [theme.ink, theme.goalText, "#101418", "#FFFFFF"].filter((c) => /^#[0-9a-fA-F]{6}$/.test(c || ""));
    el.style.color = options.reduce((best, c) => (contrast(c, colour) > contrast(best, colour) ? c : best));
  }
  if (/^sq-\d-\d$/.test(el.id || "") && node.title) {
    // the 9x9's own squares carry their title where it fits (desktop width, app.css); the phone keeps the icons
    const name = document.createElement("span");
    name.className = "sq-name";
    name.setAttribute("aria-hidden", "true");
    name.textContent = node.title;
    el.append(name);
  }
  if (node.type === "goal" && typeof node.image === "string" && node.image) putPhoto(el, node.image);
}

// A Goal's photo covers its icon once the file has loaded; a file that does not load (404) leaves the icon and no broken image.
function putPhoto(el, name) {
  const img = document.createElement("img");
  img.className = "sq-photo";
  img.alt = "";
  img.draggable = false;
  img.setAttribute("aria-hidden", "true");
  img.addEventListener("load", () => {
    if (img.isConnected) [...el.querySelectorAll("svg")].find((s) => !s.closest(".mk"))?.remove();
  });
  img.addEventListener("error", () => img.remove());
  img.src = `/api/image/${encodeURIComponent(name)}`;
  el.append(img);
}

// Sets a square's relief height and the wall that goes with it.
export function liftTo(el, theme, h) {
  el.style.setProperty("--h", `${h}px`);
  el.style.setProperty("--wall", h > 0 && el.__wall ? wallShadow(el.__wall, theme, h) : "0 0 0 transparent");
}

export const heightOf = (el) => parseFloat(el.style.getPropertyValue("--h")) || 0;

// Moves a square's height to `to` over `ms` (transform-free: only the height and its wall change, once per frame).
export function animateHeight(el, theme, to, ms) {
  const from = heightOf(el);
  if (!ms || from === to) {
    liftTo(el, theme, to);
    return Promise.resolve();
  }
  el.classList.add("moving");
  return new Promise((resolve) => {
    const t0 = performance.now();
    const tick = (now) => {
      const p = Math.min(1, (now - t0) / ms);
      liftTo(el, theme, from + (to - from) * (1 - (1 - p) * (1 - p)));
      if (p < 1) return requestAnimationFrame(tick);
      el.classList.remove("moving");
      resolve();
    };
    requestAnimationFrame(tick);
  });
}
