// GR43, direction C "Today Tray": today's squares (the ones with a count today: Habits, Steps, Quests, Milestones with a next step) as large
// keys in a tray under the board. The next one is raised (a ring, a larger key) and carries the green Done key; pressing any other key opens its
// panel. A key is a square: `paintSquare` draws it, so its face, its wall and its height (rising with the day's count) are the board's own,
// ONE element with the wall in its box-shadow, never two stacked layers. The tray is a view of the day already on the page: it asks the
// server for nothing.
import { paintSquare, readTheme } from "./square.js";
import { doneKey } from "./panel.js";

const COUNTED = new Set(["habit", "step", "quest", "milestone"]);
const QUIET = new Set(["parked", "resting"]);
const EMPTY_LINE = "Nothing scheduled today";

const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

const complete = (node) => node.done_today >= node.target;

// The squares of the day that carry a count today, each once, in the order of the grid.
export function todaysSquares(grid) {
  const seen = new Set();
  const out = [];
  for (const c of grid.cells) {
    if (!c.node_id || seen.has(c.node_id)) continue;
    seen.add(c.node_id);
    const node = grid.nodeOf(c.node_id);
    if (node && COUNTED.has(node.type) && node.target > 0 && !QUIET.has(node.state)) out.push({ node, cell: c.cell });
  }
  return out;
}

// The tray's order: the next one first (the day's Suggested next while it is still to do, else the first still to do), the others still to
// do after it in grid order, the finished ones last. Each entry says whether it is the next one.
export function ordered(list) {
  const open = list.filter((e) => !complete(e.node));
  const next = open.find((e) => e.node.suggested_next) || open[0] || null;
  const rest = open.filter((e) => e !== next);
  const done = list.filter((e) => complete(e.node));
  return [...(next ? [{ ...next, next: true }] : []), ...rest.map((e) => ({ ...e, next: false })), ...done.map((e) => ({ ...e, next: false }))];
}

// "Even just: <its smallest version>. That counts." for a square that carries one (the Suggested next), else "".
export const evenJust = (node) => {
  const m = typeof node.even_just === "string" ? node.even_just.trim() : "";
  return m ? `Even just: ${/[.!?]$/.test(m) ? m : `${m}.`} That counts.` : "";
};

export const countWords = (node) => `${node.done_today} of ${node.target} today`;

// `main`: the overview's context (grid); `perform(ctx, action, body)` writes; `openPanel(square)` opens that square's panel;
// `isOverview()` is false inside a Goal's own 9x9, where the tray stands aside; `onNext(entry | null)` hears which square is the next one.
export function mountTray({ main, perform, openPanel, isOverview, onNext }) {
  const root = make("section", "tray");
  root.dataset.tray = "";
  root.setAttribute("aria-label", "Today");
  const heading = make("h2", "tray-heading", "Today");
  const list = make("ul", "tray-keys");
  const empty = make("p", "tray-empty", EMPTY_LINE);
  empty.hidden = true;
  root.append(heading, list, empty);

  const cells = new Map(); // node id -> its list item, kept between refreshes so a key is painted in place
  let played = false;

  const build = (id) => {
    const li = make("li", "tk-cell");
    li.dataset.trayNode = id;
    const key = make("button", "tk");
    key.type = "button";
    const label = make("span", "tk-label");
    const title = make("span", "tk-title");
    title.dataset.trayTitle = "";
    const count = make("span", "tk-count");
    count.dataset.trayCount = "";
    const even = make("span", "tk-even");
    even.dataset.trayEven = "";
    label.append(title, count, even);
    li.append(key, label);
    key.addEventListener("click", () => {
      const entry = li.__entry;
      const square = entry && main.grid.squareAt(entry.cell);
      if (square) openPanel(square);
    });
    cells.set(id, li);
    return li;
  };

  const paint = (entry, theme) => {
    const { node } = entry;
    const li = cells.get(node.node_id) || build(node.node_id);
    li.__entry = entry;
    const key = li.querySelector(".tk");
    paintSquare(key, node, theme, false, true); // the board's own painting: face, wall, height, icon, marks
    key.classList.add("tk");
    key.removeAttribute("data-type"); // a key is a picture of the day's square, not one of the grid's squares: nothing that reads the page's squares counts it
    key.dataset.trayKey = "";
    li.dataset.next = entry.next ? "true" : "false";
    li.classList.toggle("is-next", entry.next);
    li.classList.toggle("is-done", complete(node));
    li.querySelector("[data-tray-title]").textContent = node.title;
    li.querySelector("[data-tray-count]").textContent = countWords(node);
    const even = li.querySelector("[data-tray-even]"); // the raised key's smallest version, the day's own words (a phone says it in the why-line)
    even.textContent = entry.next ? evenJust(node) : "";
    even.hidden = !even.textContent;
    li.querySelector(".done")?.remove();
    if (entry.next && (node.actions || []).includes("done")) li.append(doneKey(node, (action, body) => perform(main, action, body)));
    return li;
  };

  const refresh = () => {
    const visible = isOverview();
    const wasShown = !root.hidden;
    root.hidden = !visible;
    if (!visible) return;
    const theme = readTheme();
    const entries = ordered(todaysSquares(main.grid));
    const focusDone = !!document.activeElement?.closest?.(".tray .done");
    const before = new Map([...cells].map(([id, li]) => [id, wasShown && li.isConnected ? li.getBoundingClientRect() : null])); // a tray that was away has no old places
    const items = entries.map((e) => paint(e, theme));
    for (const [id, li] of cells) {
      if (!entries.some((e) => e.node.node_id === id)) {
        li.remove();
        cells.delete(id);
      }
    }
    list.replaceChildren(...items);
    empty.hidden = entries.length > 0;
    list.hidden = entries.length === 0;
    if (focusDone) list.querySelector(".is-next .done")?.focus({ preventScroll: true });
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    // Only what moved moves: a key whose place changed glides from its old place; the first drawing drops the keys in, one after another.
    items.forEach((li, i) => {
      if (calm || typeof li.animate !== "function") return;
      const was = before.get(li.dataset.trayNode);
      if (!played) {
        li.animate([{ transform: "translateY(-14px)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 320, delay: 60 * i, easing: "cubic-bezier(.2,.8,.2,1)", fill: "backwards" });
      } else if (was) {
        const now = li.getBoundingClientRect();
        const dx = was.left - now.left;
        if (Math.abs(dx) > 1) li.animate([{ transform: `translateX(${dx}px)` }, { transform: "none" }], { duration: 280, easing: "cubic-bezier(.2,.8,.2,1)" });
      }
    });
    played = true;
    onNext?.(entries.find((e) => e.next) || null, entries);
  };

  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", refresh);
  new MutationObserver(refresh).observe(document.documentElement, { attributes: true, attributeFilter: ["data-palette", "data-theme"] });
  return { el: root, refresh };
}
