// GR40 B3: the legend under the board. It says what the colours and the height of a square mean, in words by meaning (never a colour's
// name, since a palette can change). Its swatches are small relief squares whose faces come from colour.js for the page's current palette
// and theme: they are drawn again when the palette or the theme changes. No colour is typed here.
import { wall } from "./colour.js";
import { face, readTheme } from "./square.js";
import { ICONS, VIEWBOX } from "./icons.js";

const RAMP_STEPS = 5;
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
    el.style.transform = `translate(${(-steps * theme.across).toFixed(1)}px, ${-steps}px)`;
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

// GR48 B: the five kinds, each by the icon its square carries (the same names as square.js's TYPE_ICON), in words by meaning.
const KINDS = [
  ["repeat", "Repeats"],
  ["arrow-fat-line-right", "Once, a few minutes"],
  ["list-numbers", "Steps to one result"],
  ["flag-pennant", "A finish line with a date"],
  ["target", "Your main goal"],
];
const kindIcon = (name) => {
  const el = document.createElement("span");
  el.className = "lg-ic";
  el.dataset.icon = name;
  el.setAttribute("aria-hidden", "true");
  el.innerHTML = `<svg viewBox="${VIEWBOX}">${ICONS[name]}</svg>`;
  return el;
};

const draw = (root) => {
  const theme = readTheme();
  const kids = [];
  const ramp = document.createElement("span");
  ramp.className = "lg-ramp";
  ramp.setAttribute("aria-hidden", "true");
  for (let i = 0; i < RAMP_STEPS; i++) {
    const colour = face(theme, "u", i / (RAMP_STEPS - 1));
    ramp.append(swatch("ramp", colour, colour, WALL, theme));
  }
  kids.push(item(text("Not started"), ramp, text("done today")));
  for (const [key, words] of [["iu", "Important and urgent"], ["i", "Important"], ["u", "Urgent"], ["n", "Neither"]]) {
    const colour = face(theme, key, 0);
    kids.push(item(swatch(key, colour, colour, WALL, theme), text(words)));
  }
  kids.push(item(swatch("goal", theme.goal, theme.goal, GOAL_WALL, theme), text("A goal: press it to open its 3x3")));
  kids.push(item(swatch("empty", null, null, 0, theme), text("An empty place")));
  for (const [name, words] of KINDS) kids.push(item(kindIcon(name), text(words)));
  root.replaceChildren(...kids);
};

// Returns the section; the caller puts it in the page right after the board's stage.
export function createLegend() {
  const root = document.createElement("section");
  root.className = "legend";
  root.dataset.legend = "";
  root.setAttribute("aria-label", "What the colours mean");
  draw(root);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => draw(root));
  // The palette and the theme are attributes of the page: a change of either draws the swatches again.
  new MutationObserver(() => draw(root)).observe(document.documentElement, { attributes: true, attributeFilter: ["data-palette", "data-theme"] });
  return root;
}
