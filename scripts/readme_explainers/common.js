// Shared by the three explainers. A page exposes window.DURATION (seconds) and window.render(t); nothing plays in real time, the driver (scripts/build_readme_explainers.py)
// asks for each frame. Squares are the app's own: paintSquare from /app/js/square.js on the app's stylesheet; this file only places them and times them.
import { height } from "/app/js/colour.js";
import { readTheme, applyDerived, paintSquare, setPlaceColours, liftTo } from "/app/js/square.js";

export const theme = (() => {
  const t = readTheme();
  applyDerived(t);
  return t;
})();

export { height }; // the app's own height of a square at a level (colour.js), never a number typed here
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const prog = (t, a, b) => clamp((t - a) / (b - a));
export const lerp = (a, b, p) => a + (b - a) * p;

// The skill's spring, as an easing: the step response of a damped spring, normalised to end at exactly 1. Damping 1 settles with no overshoot (the default for things
// that were not thrown); 0.8 gives the small overshoot of something that arrives with momentum.
export function spring(p, damping = 1, k = 7.5) {
  p = clamp(p);
  const resp = (s) => {
    if (damping >= 1) return 1 - (1 + k * s) * Math.exp(-k * s);
    const wd = k * Math.sqrt(1 - damping * damping);
    return 1 - Math.exp(-damping * k * s) * (Math.cos(wd * s) + ((damping * k) / wd) * Math.sin(wd * s));
  };
  return resp(p) / resp(1);
}
export const ease = (p) => spring(p, 1, 6.5);
export const settle = (p) => (p <= 0 ? 0 : p >= 1 ? 1 : p * p * (3 - 2 * p)); // for fades: a plain smooth step

export const stage = document.getElementById("stage");

// A panel with the app's board wash behind a block.
export function panel(x, y, w, h) {
  const el = document.createElement("div");
  el.className = "board panel-board";
  Object.assign(el.style, { left: `${x}px`, top: `${y}px`, width: `${w}px`, height: `${h}px` });
  stage.append(el);
  return el;
}

// One square in a slot. `place(x, y, size, scale, opacity)` puts its centre; `rise(h)` lifts it with its wall, as the app does.
export function square(node, { isCentre = false, plain = false, size = 150, parent = stage } = {}) {
  const slot = document.createElement("div");
  slot.className = "slot";
  slot.style.width = slot.style.height = `${size}px`;
  const el = document.createElement("div");
  el.setAttribute("role", "gridcell");
  paintSquare(el, node, theme, isCentre, plain);
  slot.append(el);
  parent.append(slot);
  const api = {
    slot, el, size, node,
    place(x, y, scale = 1, opacity = 1) {
      slot.style.transform = `translate(${x - size / 2}px, ${y - size / 2}px) scale(${scale})`;
      slot.style.opacity = String(opacity);
      slot.style.visibility = opacity <= 0.001 ? "hidden" : "visible";
    },
    rise(h) {
      liftTo(el, theme, h);
    },
    repaint(next, centre = isCentre) {
      api.node = next;
      paintSquare(el, next, theme, centre, plain);
    },
  };
  api.place(0, 0, 0, 0);
  return api;
}

export function setPillarColours(ids) {
  // the app's own rule: a pillar takes the night-to-sea colour of its place around the main goal, clockwise from the top left
  const ring = ["4-4", "4-5", "4-6", "5-6", "6-6", "6-5", "6-4", "5-4"];
  setPlaceColours(ids.map((id, i) => ({ cell: ring[i], node_id: id })), theme);
}

export function word(text, y, cls = "") {
  const el = document.createElement("div");
  el.className = `word ${cls}`;
  el.textContent = text;
  el.style.top = `${y}px`;
  el.style.opacity = "0";
  stage.append(el);
  return el;
}
export const fade = (el, o) => {
  el.style.opacity = String(o);
};

// The example person's squares (the same invented person as the README's other pictures).
export const MAIN = { node_id: "main", type: "goal", goal_kind: "main", state: "centre", title: "10,000 paying users", owner: "person" };
export const PILLARS = [
  ["solid-product", "Solid product", "terminal-window"],
  ["clear-pricing", "Clear pricing", "notebook"],
  ["talk-to-users", "Talk to users", "phone-call"],
  ["word-of-mouth", "Word of mouth", "users-three"],
  ["smooth-payments", "Smooth payments", "credit-card"],
  ["steady-health", "Steady health", "bed"],
  ["keep-them-paying", "Keep them paying", "list-checks"],
  ["finish-first", "Finish first", "kanban"],
].map(([id, title, icon]) => ({ node_id: id, type: "goal", goal_kind: "lasting", state: "active", title, icon, owner: "person" }));
export const action = (id, type, title, over = {}) => ({
  node_id: id, type, title, state: "active", owner: "person", priority: "i", level: 0, done_today: 0, target: 1, label: "0/1", badge: "0/1", ...over,
});
export const done = (n) => ({ ...n, done_today: n.target, level: 1, label: `${n.target}/${n.target}`, badge: `${n.target}/${n.target}` });

window.DURATION = 10;
window.render = () => {};
window.__ready = document.fonts.ready.then(() => true);
