// GR40 B3: the legend under the board. It says what the colours and the height of a square mean, in words by meaning (never a colour's
// name). Its swatches are small relief squares whose faces come from the page's tokens: they are drawn again when the theme changes.
// No colour is typed here.
import { wall } from "./colour.js";
import { readTheme } from "./square.js";
import { ICONS, VIEWBOX } from "./icons.js";

const WALL = 2; // px of wall on a small relief square
const GOAL_WALL = 4; // a goal stands higher

const swatch = (kind, bg, wallOf, steps, theme) => {
  const el = document.createElement("span");
  el.className = "lg-sw";
  el.dataset.swatch = kind;
  el.setAttribute("aria-hidden", "true");
  if (bg) {
    el.style.backgroundColor = bg;
    const colour = wall(wallOf || bg, theme.darkening);
    const shadows = [];
    for (let i = 1; i <= steps; i++) shadows.push(`${(i * theme.across).toFixed(1)}px ${i}px 0 ${colour}`);
    el.style.boxShadow = shadows.join(",");
    el.style.transform = `translate(${((-steps * theme.across) / 2).toFixed(1)}px, ${(-steps / 2).toFixed(1)}px)`; // the face and its wall together are centred on the words beside them
  }
  return el;
};

const text = (words) => {
  const span = document.createElement("span");
  span.className = "lg-text";
  span.textContent = words;
  return span;
};

const item = (...parts) => {
  const el = document.createElement("span");
  el.className = "lg-item";
  el.append(...parts);
  return el;
};

// One contour per kind, drawn as a 16 px swatch on the neutral face (the page draws a square's own the same way), then its words.
const KINDS = [
  ["dashed", "Repeats", "habit"],
  ["solid", "Once, a few minutes", "step"],
  ["double", "Steps to one result", "quest"],
  ["fold", "A finish line with a date", "milestone"],
];
const kindSwatch = (contour) => {
  const el = document.createElement("span");
  el.className = "lg-kind";
  el.dataset.contour = contour;
  el.setAttribute("aria-hidden", "true");
  return el;
};
// A mark is drawn on a 16 px swatch with the board's own mark element, so the legend shows the mark as it is on a square.
const markSwatch = (mark, inner = "") => {
  const el = document.createElement("span");
  el.className = "lg-mark";
  el.setAttribute("aria-hidden", "true");
  const m = document.createElement("span");
  m.className = `mk mk-${mark}`;
  m.innerHTML = inner;
  el.append(m);
  return el;
};
const iconSwatch = (name) => {
  const el = document.createElement("span");
  el.className = "lg-ic";
  el.dataset.icon = name;
  el.setAttribute("aria-hidden", "true");
  el.innerHTML = `<svg viewBox="${VIEWBOX}">${ICONS[name]}</svg>`;
  return el;
};

// What is on the person's grid today: the legend lists these kinds only; the others appear as they first arrive.
const on = (root) => {
  const nodes = root.__nodes ? root.__nodes() : null;
  if (!nodes) return null;
  const any = (test) => nodes.some(test);
  return {
    types: new Set(nodes.map((n) => n.type)),
    resting: any((n) => n.state === "resting"),
    parked: any((n) => n.state === "parked"),
    next: any((n) => n.suggested_next),
    done: any((n) => n.target > 0 && n.done_today >= n.target),
  };
};

const draw = (root) => {
  const theme = readTheme();
  const here = on(root);
  const has = (type) => !here || here.types.has(type);
  const counted = !here || ["habit", "step", "quest", "milestone"].some((t) => here.types.has(t));
  const kids = [];
  const ramp = document.createElement("span");
  ramp.className = "lg-ramp";
  ramp.setAttribute("aria-hidden", "true");
  for (const colour of theme.ramp) ramp.append(swatch("ramp", colour, colour, WALL, theme));
  if (counted) {
    kids.push(item(text("Not started"), ramp, text("done today")));
    kids.push(item(swatch("start-iu", theme.ramp[0], theme.ramp[0], WALL, theme), text("Important and urgent start here")));
    kids.push(item(swatch("start-rest", theme.ramp[1], theme.ramp[1], WALL, theme), text("The rest start here")));
  }
  kids.push(item(swatch("goal-main", theme.goalMain, theme.goalMain, GOAL_WALL, theme), text("Your main goal")));
  kids.push(item(swatch("goal", theme.pillars[0], theme.pillars[0], GOAL_WALL, theme), swatch("goal", theme.pillars[theme.pillars.length - 1], theme.pillars[theme.pillars.length - 1], GOAL_WALL, theme), text("A pillar, its colour set by its place around the main goal: press it to open its 3x3")));
  kids.push(item(swatch("empty", null, null, 0, theme), text("An empty place")));
  for (const [contour, words, type] of KINDS) if (has(type)) kids.push(item(kindSwatch(contour), text(words)));
  if (!here || here.resting) kids.push(item(iconSwatch("moon"), text("Rests today")));
  if (here?.parked) kids.push(item(swatch("parked", null, null, 0, theme), text("Set aside for later")));
  if (here?.next) kids.push(item(markSwatch("underline"), text("Suggested next")));
  if (here?.done) kids.push(item(markSwatch("check", ICONS.check ? `<svg viewBox="${VIEWBOX}">${ICONS.check}</svg>` : ""), text("Done for today")));
  root.replaceChildren(...kids);
};

// Returns the section; the caller puts it in the page right after the board's stage. `nodes()` lists the squares of the grid on show; `root.update()` draws it again.
export function createLegend(nodes) {
  const root = document.createElement("section");
  root.__nodes = nodes;
  root.update = () => draw(root);
  root.className = "legend";
  root.dataset.legend = "";
  root.setAttribute("aria-label", "What the colours mean");
  draw(root);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => draw(root));
  // The theme is an attribute of the page: a change of it draws the swatches again.
  new MutationObserver(() => draw(root)).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return root;
}
