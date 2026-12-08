// One square: its face, its wall, its height and its icon. The face comes from colour.js; no colour is typed here.
// To redraw the square, change paintSquare below and nothing else: every grid, panel and sheet paints a square only by calling
// paintSquare(el, node, theme, isCentre, plain) (grid.js, views.js, panel.js, features/50-confirm.js). It paints ONE element from ONE node
// state (node = null paints an empty square). The grid owns the element, its id and its position; paintSquare never moves or renames it.
import { mix, wall, height, contrast, withAlpha } from "./colour.js";
import { ICONS, VIEWBOX } from "./icons.js";

const TYPE_ICON = {
  habit: "repeat",
  step: "arrow-fat-line-right",
  quest: "list-numbers",
  milestone: "flag-pennant",
  goal: "target",
};
const FLAT_STATES = new Set(["parked", "resting"]);
const COUNTED = new Set(["habit", "step", "quest", "milestone"]);
// A Milestone's own neutral face: the neutral start colour a little toward the panel surface (proposition C of the mock-ups).
const MILESTONE_TOWARD_PANEL = 0.35;
const GOAL_LIT = 0.09; // the top of a goal's face is its colour a little toward white

export function readTheme() {
  const css = getComputedStyle(document.documentElement);
  const tok = (name) => css.getPropertyValue(`--${name}`).trim();
  const dark = matchMedia("(prefers-color-scheme: dark)").matches || document.documentElement.dataset.theme === "dark";
  return {
    dark,
    start: { iu: tok("start-iu"), i: tok("start-i"), u: tok("start-u"), n: tok("start-n") },
    end: tok("start-end"),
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

export function face(theme, priority, level) {
  return mix(theme.start[priority] || theme.start.n, theme.end, level);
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

const flagged = (node) => ({
  important: node.priority === "iu" || node.priority === "i",
  urgent: node.priority === "iu" || node.priority === "u",
});

const mark = (name, text, inner) =>
  `<span class="mk mk-${name}" data-mark="${name}" aria-hidden="true">${inner ?? text ?? ""}</span>`;

// The marks of one square, in the order they are drawn. A mark exists only when its state is true.
function marksOf(node) {
  const out = [];
  const { important, urgent } = flagged(node);
  if (important) out.push(mark("notch"));
  if (urgent) out.push(mark("ticks", "", "<i></i><i></i><i></i>"));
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

const TYPE_NAME = { habit: "Habit", step: "Step", quest: "Quest", milestone: "Milestone", goal: "Goal" };

// The accessible name: the title, the type, the count when there is one, then each state that is true.
function nameOf(node) {
  const { important, urgent } = flagged(node);
  const head = COUNTED.has(node.type) && node.target > 0 && node.label ? node.label : `${node.title}, ${TYPE_NAME[node.type] || node.type}`;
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

export function paintSquare(el, node, theme, isCentre, plain = false) {
  el.className = "sq";
  el.style.removeProperty("color"); // a parked face sets its own text colour below
  if (!node) {
    el.classList.add("empty");
    el.style.removeProperty("--goal-lit");
    el.style.setProperty("--h", "0px");
    el.style.removeProperty("background-color");
    el.style.setProperty("--wall", "0 0 0 transparent");
    // In the 9x9 every empty square says where it is, so a screen reader can tell them apart; a 3x3's tiles keep the short name.
    const at = /^sq-(\d)-(\d)$/.exec(el.id || "");
    el.setAttribute("aria-label", at ? `Empty square, row ${at[1]}, column ${at[2]}` : "Empty square");
    el.innerHTML = icon("plus");
    return;
  }
  const level = Number(node.level) || 0;
  let colour = face(theme, node.priority, level); // the face: the square's background-color
  let h;
  let wallOf = colour;
  if (node.type === "goal") {
    el.classList.add("goal");
    if (isCentre) el.classList.add("main");
    const own = /^#[0-9a-fA-F]{6}$/.test(node.goal_colour || "") ? node.goal_colour : theme.goal;
    el.style.setProperty("--goal", own);
    el.style.setProperty("--goal-lit", mix(own, WHITE, GOAL_LIT));
    const text = contrast(own, theme.goalText) >= contrast(own, theme.ink) ? theme.goalText : theme.ink;
    if (own === theme.goal) el.style.removeProperty("--goal-text");
    else el.style.setProperty("--goal-text", text);
    wallOf = own;
    h = node.state === "parked" ? 0 : theme.goalHeight;
    if (node.state === "parked") el.classList.add("flat");
  } else if (node.type === "milestone") {
    el.classList.add("milestone");
    h = theme.milestone;
    colour = mix(theme.start.n, theme.panel, MILESTONE_TOWARD_PANEL);
    wallOf = colour;
  } else if (FLAT_STATES.has(node.state)) {
    el.classList.add("flat");
    h = 0;
  } else {
    h = height(level);
  }
  el.__wall = wallOf;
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
  const own = node.state === "resting" ? "moon" : node.type === "goal" && isCentre ? "target" : node.type === "goal" && ICONS[node.icon] ? node.icon : TYPE_ICON[node.type] || TYPE_ICON.goal;
  // A Goal is a not-pressed button to a screen reader; `aria-pressed` is not allowed on a gridcell, so the button sits inside it.
  // Its events bubble to the gridcell's own handlers. It is never a tab stop: the gridcell keeps the one.
  const goalButton = node.type === "goal" && !plain ? `<button type="button" class="goal-btn" tabindex="-1" aria-pressed="false" aria-label="${nameOf(node).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;")}"></button>` : "";
  el.innerHTML = icon(own) + marksOf(node) + goalButton;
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
