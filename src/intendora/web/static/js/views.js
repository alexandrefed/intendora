// The three views of the board and how a person moves between them: the 9 x 9 overview, one 3 x 3 block opened, and one
// single square with its details. Exactly one `[data-view]` is shown at rest. The block is built when it is entered and
// removed when it is left, so the overview stays the only grid of 81 squares on a page that has not opened a block.
import { paintSquare, liftTo, animateHeight, heightOf, tileBackdrop } from "./square.js";
import { byShort, doneWord, press, writeFor } from "./panel.js";
import { layer as backLayer } from "./backstack.js";
import { goalWord, goalWordLower, isPillar as isPillarNode } from "./kind.js";

const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const EASE = "cubic-bezier(0.4, 0, 0.2, 1)";
const START_SCALE = 0.34; // a block is a third of the board across
const SWIPE_AT = 56; // px of travel that counts as a swipe
const EDGE = 24; // a touch that starts this close to the screen edge belongs to the browser
const STEPS = { up: [-1, 0], down: [1, 0], left: [0, -1], right: [0, 1] };
const ARROWS = {
  up: '<path d="M208.49,120.49a12,12,0,0,1-17,0L140,69V216a12,12,0,0,1-24,0V69L64.49,120.49a12,12,0,0,1-17-17l72-72a12,12,0,0,1,17,0l72,72A12,12,0,0,1,208.49,120.49Z"/>',
  down: '<path d="M208.49,152.49l-72,72a12,12,0,0,1-17,0l-72-72a12,12,0,0,1,17-17L116,187V40a12,12,0,0,1,24,0V187l51.51-51.52a12,12,0,0,1,17,17Z"/>',
  left: '<path d="M228,128a12,12,0,0,1-12,12H69l51.52,51.51a12,12,0,0,1-17,17l-72-72a12,12,0,0,1,0-17l72-72a12,12,0,0,1,17,17L69,116H216A12,12,0,0,1,228,128Z"/>',
  right: '<path d="M224.49,136.49l-72,72a12,12,0,0,1-17-17L187,140H40a12,12,0,0,1,0-24H187L135.51,64.48a12,12,0,0,1,17-17l72,72A12,12,0,0,1,224.49,136.49Z"/>',
}; // Phosphor Icons, bold weight, @phosphor-icons/core 2.1.1 (MIT; the licence is at the head of icons.js): the 3x3's moves

const TYPE_WORD = { habit: "Habit", step: "Step", quest: "Quest", milestone: "Milestone", goal: "Goal" };
const DAYS = { monday: "Monday", tuesday: "Tuesday", wednesday: "Wednesday", thursday: "Thursday", friday: "Friday", saturday: "Saturday", sunday: "Sunday" };

// A date given as a month is stored as the month's last day with date_precision "month": read it back as "June 2027".
// A later edit to another day leaves the precision behind, so it counts only while the date is still that last day.
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const targetDateWords = (n) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(n.target_date));
  if (!m || n.date_precision !== "month") return n.target_date;
  const last = new Date(Date.UTC(+m[1], +m[2], 0)).getUTCDate();
  return +m[3] === last ? `${MONTHS[+m[2] - 1]} ${m[1]}` : n.target_date;
};
const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const button = (cls, text, label) => {
  const b = make("button", cls, text);
  b.type = "button";
  if (label) b.setAttribute("aria-label", label);
  press(b);
  return b;
};

const blockOfCell = (cell) => {
  const [r, c] = cell.split("-").map(Number);
  return 3 * Math.floor((r - 1) / 3) + Math.floor((c - 1) / 3) + 1;
};
const cellsOf = (b) => {
  const r0 = 3 * Math.floor((b - 1) / 3);
  const c0 = 3 * ((b - 1) % 3);
  return Array.from({ length: 9 }, (_, i) => `${r0 + Math.floor(i / 3) + 1}-${c0 + (i % 3) + 1}`);
};
const centreOf = (b) => cellsOf(b)[4];
const neighbour = (b, dir) => {
  const r = Math.floor((b - 1) / 3) + STEPS[dir][0];
  const c = ((b - 1) % 3) + STEPS[dir][1];
  return r < 0 || r > 2 || c < 0 || c > 2 ? null : 3 * r + c + 1;
};

const waitFor = (animation) => new Promise((resolve) => (animation.onfinish = animation.oncancel = resolve));

export function createViews({ board, day, nodeOf, theme, perform, openPanel, closeSheet, problem, decorate = () => {} }) {
  const cellNode = new Map(day.cells.map((c) => [c.cell, c.node_id]));
  const stage = make("div", "stage");
  const tools = make("div", "tools");
  const stack = make("div", "views");
  stage.append(tools, stack);
  stack.append(board);

  // ---------------------------------------------------------------- the tools: zoom, 3x3 view, minimap
  const zoomOut = button("low zoom", "−", "Zoom out");
  zoomOut.dataset.zoom = "out";
  const zoomIn = button("low zoom", "+", "Zoom in");
  zoomIn.dataset.zoom = "in";
  const three = button("low", "3×3 view");
  const minimap = make("div", "minimap");
  minimap.dataset.minimap = "";
  minimap.hidden = true;
  minimap.setAttribute("role", "img");
  for (let b = 1; b <= 9; b++) {
    const d = make("div");
    d.dataset.block = String(b);
    minimap.append(d);
  }
  const zoomBox = make("div", "zoombox");
  zoomBox.append(zoomOut, three, zoomIn);
  const mapLabel = make("span", "minimap-label"); // the nine small squares are explained in words: which of the nine blocks is open
  const mapBox = make("div", "mapbox");
  mapBox.append(mapLabel, minimap);
  tools.append(zoomBox, mapBox);

  // ---------------------------------------------------------------- state
  let view = "overview";
  let block = 5;
  let selected = null; // the last square the person touched or focused: "<row>-<col>"
  let origin = null; // where the single square was opened from
  let wrap = null;
  let grid = null;
  let moves = null;
  let squareEl = null;
  let goalKey = null;
  let busy = 0;
  let releaseBack = null; // the browser Back button leaves the 3x3 (and a square's page) one step at a time; its history entry is given back when the view returns to the overview
  const setView = (next) => {
    view = next;
    if (next === "overview") {
      const release = releaseBack;
      releaseBack = null;
      release?.();
    } else if (!releaseBack && !grid?.hasAttribute("data-start")) {
      releaseBack = backLayer("view", () => {
        releaseBack = null;
        if (view === "block") leaveBlock();
        else if (view === "square") closeSquare(true);
      });
    }
  };

  const sync = () => {
    minimap.hidden = view === "overview" || !!grid?.hasAttribute("data-start");
    mapLabel.hidden = minimap.hidden;
    if (view !== "overview") {
      for (const d of minimap.children) {
        if (Number(d.dataset.block) === block) d.setAttribute("aria-current", "true");
        else d.removeAttribute("aria-current");
      }
      minimap.setAttribute("aria-label", `Block ${block} of 9`);
      mapLabel.textContent = `Block ${block}`;
    }
    zoomOut.disabled = view === "overview";
    zoomIn.disabled = view === "square";
    if (moves) {
      for (const dir of Object.keys(STEPS)) moves.querySelector(`[data-move="${dir}"]`).disabled = neighbour(block, dir) === null;
      const own = grid?.querySelector(`[data-cell="${centreOf(block)}"]`);
      const goal = own?.dataset.node && nodeOf(own.dataset.node);
      goalKey.hidden = !(goal && goal.type === "goal");
      if (goal && goal.type === "goal") {
        goalKey.textContent = goalWord(goal); // a pillar's block says Pillar, a middle goal's block says Goal
        goalKey.setAttribute("aria-label", `Open this ${goalWordLower(goal)}'s panel`);
      }
    }
  };

  const remember = (e) => {
    const cell = e.target.closest?.('[role="gridcell"][data-cell]');
    if (cell) selected = cell.dataset.cell;
  };
  stage.addEventListener("pointerdown", remember, true);

  // A phone browser moves a tap that lands near a small key onto that key, so a tap on a tile's title could press its Done. The pointer events keep the place the finger really touched:
  // a key takes a press only when the finger went down inside its own bounds, and any other press on the tile opens its sheet.
  let touchedAt = null;
  stage.addEventListener("pointerdown", (e) => (touchedAt = { x: e.clientX, y: e.clientY }), true);
  const strayed = (e, key) => {
    if (!touchedAt || e.detail === 0) return false; // a keyboard or scripted press has no place of its own
    const r = key.getBoundingClientRect();
    return touchedAt.x < r.left || touchedAt.x > r.right || touchedAt.y < r.top || touchedAt.y > r.bottom;
  };
  stage.addEventListener("focusin", remember);

  const blockOfGoal = (nodeId) => {
    for (let b = 1; b <= 9; b++) if (cellNode.get(centreOf(b)) === nodeId) return b;
    const cell = day.cells.find((c) => c.node_id === nodeId);
    return cell ? blockOfCell(cell.cell) : 5;
  };

  // ---------------------------------------------------------------- a tile of the opened block
  // What is inside a tile, from what the page already holds: a Milestone or Quest its next open step and today's count in words, a Habit its smallest version and today's count, a Step its count.
  function insideOf(node) {
    const inside = make("div", "inside");
    if (node.not_broken_down) {
      inside.append(make("span", "unbroken", "Not broken down yet"));
      return inside;
    }
    if (node.next_step) {
      const next = make("span", "next");
      next.append(make("span", "label", "Next:"), document.createTextNode(` ${node.next_step.title}`));
      inside.append(next);
    } else if (node.type === "habit" && typeof node.even_just === "string" && node.even_just.trim()) {
      const least = make("span", "next");
      least.append(make("span", "label", "Smallest:"), document.createTextNode(` ${node.even_just.trim()}`));
      inside.append(least);
    }
    if (node.target > 0 && ["milestone", "quest", "habit", "step"].includes(node.type)) {
      inside.append(make("span", "words", `${Math.min(node.done_today, node.target)} of ${node.target} today`));
    }
    return inside;
  }

  function paintTile(el, cell) {
    const nodeId = cellNode.get(cell) || null;
    const node = nodeId ? nodeOf(nodeId) : null;
    paintSquare(el, node, theme(), node?.state === "centre"); // the main goal is gold in its own 3x3 as it is on the board
    el.classList.add("tile");
    el.dataset.cell = cell;
    if (nodeId) el.dataset.node = nodeId;
    else delete el.dataset.node;
    // The progress drawing (the fill, the dots, ring or bars, or a kind's glyph) stays in the tile as a backdrop beside and behind the text, never over it; the kind icon is the one svg that is not a glyph.
    tileBackdrop(el, node, theme());
    const drawn = [...el.querySelectorAll(":scope > .pd, :scope > svg.kg")];
    const icon = [...el.querySelectorAll(":scope > svg")].find((v) => !v.classList.contains("kg")) || null;
    const photo = el.querySelector(":scope > .sq-photo"); // a Goal's photo takes the icon's place in the tile, once it has loaded
    const goalBtn = el.querySelector(".goal-btn"); // a Goal's not-pressed button survives the repaint, last in the tile
    el.textContent = "";
    if (!node) {
      if (icon) el.append(icon);
      el.append(make("span", "add", "Add here"));
      return;
    }
    // The tile reads top to bottom: the title, its date on a line of its own, what is inside, then one row with the count on the left and the Done key on the right.
    const name = make("span", "name", node.title);
    name.dataset.len = node.title.length <= 12 ? "short" : node.title.length <= 20 ? "middle" : node.title.length <= 28 ? "long" : "longest"; // a longer title takes a smaller step down the size, so it still fits whole on its lines
    el.append(name);
    const by = byShort(node);
    if (by) el.append(make("span", "by", by));
    el.append(insideOf(node));
    const top = make("div", "top");
    // Where the count is shown the kind's icon is not repeated beside it (a Habit's dashed contour, a Quest's double line and a Milestone's folded corner already say the kind), and a Milestone's flag is never drawn in its tile.
    const counts = node.target > 0 && !!node.badge && ["milestone", "quest", "habit", "step"].includes(node.type);
    if (icon && !counts && node.type !== "milestone") top.append(icon);
    if (photo) top.prepend(photo);
    if (counts) top.append(make("span", "count", node.badge));
    el.append(top);
    for (const d of drawn) el.prepend(d);
    if ((node.actions || []).includes("done") && node.type !== "goal") {
      const full = doneWord(node);
      const [head, ...rest] = full.split(", ");
      const done = button("done", head === "Done next step" ? "Done" : head);
      if (rest.length) done.append(make("span", "slot", `, ${rest.join(", ")}`));
      done.setAttribute("aria-label", full);
      done.addEventListener("click", (e) => {
        if (strayed(e, done)) return; // the finger was beside the key: the click goes on to the tile and opens its sheet
        e.stopPropagation();
        perform("done", writeFor("done", node));
      });
      el.append(done);
    }
    if (node.type === "milestone" && node.ready && !node.next_step && (node.actions || []).includes("confirm_achieved")) {
      // GR37: nothing is left to do on a Milestone's square, so it offers Confirm reached (the confirmation sheet is the page's own)
      const reached = button("done", "Confirm");
      reached.setAttribute("aria-label", "Confirm reached");
      reached.addEventListener("click", (e) => {
        if (strayed(e, reached)) return;
        e.stopPropagation();
        reached.dispatchEvent(new CustomEvent("confirm-achieved", { bubbles: true, detail: { node_id: node.node_id, direct: true } }));
      });
      el.append(reached);
    }
    if (goalBtn) el.append(goalBtn);
  }

  function fill(b, { rest } = {}) {
    block = b;
    grid.dataset.block = String(b);
    grid.setAttribute("aria-label", `Block ${b} of 9`);
    for (const old of grid.querySelectorAll(".block-row")) old.remove(); // the arrows row stays
    let row = null;
    cellsOf(b).forEach((cell, i) => {
      if (i % 3 === 0) {
        row = make("div", "block-row");
        row.setAttribute("role", "row");
        grid.insertBefore(row, moves);
      }
      const el = make("div");
      el.setAttribute("role", "gridcell");
      el.id = `tile-${cell}`;
      el.tabIndex = i === 4 ? 0 : -1;
      paintTile(el, cell);
      if (i === 4 && el.dataset.node && nodeOf(el.dataset.node).type === "goal") {
        liftTo(el, theme(), rest === undefined ? theme().goalOn : rest);
      }
      row.append(el);
    });
    sync();
    fitTiles();
    wrap.querySelector("[data-pillar-ready]")?.remove();
    const ready = (day.pillars_ready || []).find((p) => p.node_id === cellNode.get(centreOf(b)));
    if (ready && ready.days > 0) {
      const line = make("p", "pillar-ready", ready.days === 1 ? "1 day of steps ready" : `${ready.days} days of steps ready`);
      line.dataset.pillarReady = "";
      wrap.insertBefore(line, grid);
    }
  }

  // One shared tile height for all nine squares: the most the screen leaves under the block's top (so the arrows row stays on
  // screen), never above the roomy 140 px and never below what a Done key needs (92 px).
  const TILE_MAX = 140;
  const TILE_RICH = 168; // a block with a next step to name has the room for the title, the date, two lines of the step and the key row
  const TILE_MIN_WIDE = 106; // a wide tile puts its Done key beside its words, so it can be short
  const TILE_MIN_NARROW = 140; // a narrow tile stacks the title, the date, the next step and the key row; below this the key row and the three lines above it would not all fit
  const TILE_ROOMY = 124; // below this a stacked name no longer fits above a Done key
  function fitTiles() {
    if (!(grid?.isConnected)) return;
    const rows = [...grid.querySelectorAll(".block-row")];
    const roomFor = () => {
      grid.style.removeProperty("--tile-h");
      const top = grid.getBoundingClientRect().top + window.scrollY;
      const chrome = grid.offsetHeight - rows.reduce((sum, r) => sum + r.offsetHeight, 0);
      return Math.floor((window.innerHeight - top - chrome) / 3);
    };
    grid.toggleAttribute("data-tight", false);
    let room = roomFor();
    if (room < TILE_ROOMY) {
      grid.toggleAttribute("data-tight", true); // the tight layout also trims the gaps, which gives a few pixels back
      room = roomFor();
    }
    const narrow = (grid.querySelector(".tile")?.offsetWidth ?? 0) < 205;
    const rich = narrow && !!grid.querySelector(".tile .inside .next");
    const least = narrow ? TILE_MIN_NARROW : TILE_MIN_WIDE;
    grid.style.setProperty("--tile-h", `${Math.max(least, Math.min(rich ? TILE_RICH : TILE_MAX, room))}px`);
    fitAllText();
  }
  window.addEventListener("resize", fitTiles);

  // No tile shows "..." while it has room. The title is set at the size its tile's width gives it and takes every line it needs (up to five); where the tile is full its size steps down toward 15 px, then the
  // next step takes the lines that remain, and only when the tile is truly full is the last line cut, at a word boundary, by the browser's own "...".
  const FLOOR = 15;
  // A compound word ("Laptop-free", "not-until-10") is kept on one line while it fits the box: a hyphen is a place to break only for a word wider than the box.
  function holdCompounds(name) {
    if (!name.querySelector(".nb")) {
      const text = name.textContent;
      if (!/[\p{L}\p{N}]-[\p{L}\p{N}]/u.test(text)) return;
      name.textContent = "";
      for (const part of text.split(/(\s+)/)) {
        if (/[\p{L}\p{N}]-[\p{L}\p{N}]/u.test(part)) {
          const span = document.createElement("span");
          span.className = "nb";
          span.textContent = part;
          name.append(span);
        } else name.append(part);
      }
    }
  }
  function releaseWide(name) {
    for (const span of name.querySelectorAll(".nb")) {
      span.classList.remove("brk");
      if (span.getBoundingClientRect().width > name.clientWidth - 0.5) span.classList.add("brk");
    }
  }
  // A single word wider than the title's box ("Screenshot" in a 78 px box) gets a soft hyphen where its first part and a hyphen still fit the line: some words have no break point in the browser's own hyphenation, and then the word would be cut with no hyphen at all.
  function hyphenateWide(name) {
    const probe = document.createElement("span");
    probe.style.cssText = "position:absolute;visibility:hidden;white-space:nowrap;hyphens:manual";
    name.append(probe);
    const room = name.clientWidth - 1;
    for (const node of [...name.childNodes]) {
      if (node.nodeType !== Node.TEXT_NODE) continue;
      node.textContent = node.textContent.replace(/\u00ad/g, "").split(/(\s+)/).map((word) => {
        if (word.length < 6 || /\s/.test(word) || word.includes("-")) return word;
        probe.textContent = word;
        if (probe.getBoundingClientRect().width <= room) return word;
        for (let k = word.length - 2; k >= 3; k--) {
          probe.textContent = `${word.slice(0, k)}-`;
          if (probe.getBoundingClientRect().width <= room) return `${word.slice(0, k)}\u00ad${word.slice(k)}`;
        }
        return word;
      }).join("");
    }
    probe.remove();
  }
  function fitText(tile) {
    const name = tile.querySelector(":scope > .name");
    if (!name || !tile.isConnected || !tile.clientHeight) return;
    const next = tile.querySelector(":scope .inside > .next");
    const fits = () => tile.scrollHeight <= tile.clientHeight + 0.5;
    holdCompounds(name);
    for (const v of ["--tf", "--nl", "--nx"]) name.style.removeProperty(v);
    next?.style.removeProperty("--nx");
    name.style.setProperty("--nl", "5");
    next?.style.setProperty("--nx", "1");
    const start = parseFloat(getComputedStyle(name).fontSize);
    let size = start;
    releaseWide(name);
    while (!fits() && size > FLOOR) {
      size = Math.max(FLOOR, size - 1);
      name.style.setProperty("--tf", `${size}px`);
      releaseWide(name);
    }
    if (!fits()) for (let n = 4; n >= 1 && !fits(); n--) name.style.setProperty("--nl", String(n)); // still full at 15 px: the title ends in a "..." at a word boundary
    if (next) {
      const linesThatFit = () => {
        let lines = 1;
        for (let n = 2; n <= 5; n++) {
          next.style.setProperty("--nx", String(n));
          if (fits()) lines = n;
          else break;
        }
        next.style.setProperty("--nx", String(lines));
        return lines;
      };
      const startLines = linesThatFit();
      const startSize = size;
      let lines = startLines;
      // the next step is cut at a word only when the tile is full: while the title can still give a point, it gives it, so the step is read whole
      while (next.scrollHeight > next.clientHeight + 1 && size > FLOOR) {
        size = Math.max(FLOOR, size - 1);
        name.style.setProperty("--tf", `${size}px`);
        releaseWide(name);
        lines = linesThatFit();
      }
      // a smaller title that bought the step no extra line gave its size for nothing: the title keeps the size it had
      if (size !== startSize && lines <= startLines) {
        size = startSize;
        name.style.setProperty("--tf", `${size}px`);
        releaseWide(name);
        linesThatFit();
      }
    }
    hyphenateWide(name);
    placeArt(tile);
  }
  // The drawing sits in the free area between the words and the bottom row, sized to it; under 40 px of free area it is left out (the count and the contour carry the progress).
  function placeArt(tile) {
    const art = tile.querySelector(":scope > .pd, :scope > svg.kg");
    if (!art) return;
    art.style.display = "none";
    const base = tile.getBoundingClientRect();
    const bottoms = [...tile.querySelectorAll(":scope > .name, :scope > .by, :scope > .inside")].filter((e) => e.offsetParent).map((e) => e.getBoundingClientRect().bottom - base.top);
    const keys = [...tile.querySelectorAll(":scope > .top, :scope > .done")].map((e) => e.getBoundingClientRect().top - base.top);
    const from = Math.max(0, ...bottoms) + 3;
    const free = Math.min(...keys) - 3 - from;
    const side = Math.min(free, 60, base.width * 0.6);
    if (!(side >= 40) || tile.clientWidth <= 100) return; // a tile of about 90 px shows no drawing at all
    art.style.display = art.matches(".pd") ? "grid" : "block";
    art.style.width = `${side}px`;
    art.style.height = `${side}px`;
    art.style.top = `${from + (free - side) / 2}px`;
  }
  const fitAllText = () => {
    if (grid?.isConnected) for (const t of grid.querySelectorAll(".tile.sq:not(.empty)")) fitText(t);
  };

  const tileOf = (cell) => grid?.querySelector(`[data-cell="${cell}"]`);

  // ---------------------------------------------------------------- build and remove the block
  function build() {
    wrap = make("div", "blockwrap");
    grid = make("div", "block");
    grid.setAttribute("role", "grid");
    grid.dataset.view = "block";
    moves = make("div", "moves");
    for (const dir of Object.keys(STEPS)) {
      const m = button("low move", "", `Block ${dir === "up" || dir === "down" ? dir : `to the ${dir}`}`);
      m.innerHTML = `<svg viewBox="0 0 256 256" aria-hidden="true" fill="currentColor">${ARROWS[dir]}</svg>`;
      m.dataset.move = dir;
      m.addEventListener("click", () => go(dir));
      moves.append(m);
    }
    const overview = button("low", "Overview");
    overview.dataset.action = "overview";
    overview.addEventListener("click", () => leaveBlock(null));
    moves.append(overview);
    // The block's own Goal returns to the overview when it is pressed, so its panel opens from this key.
    // It lives inside the block (so it is the block's own) and is drawn at the left end of the arrows' row.
    goalKey = button("low", "Goal", "Open this goal's panel");
    goalKey.dataset.action = "goal_panel";
    goalKey.hidden = true;
    goalKey.addEventListener("click", () => {
      const centre = grid && tileOf(centreOf(block));
      if (centre?.dataset.node) openPanel(centre, true);
    });
    moves.prepend(goalKey); // the key stands in the arrows' row, never over a square
    moves.setAttribute("role", "none");
    grid.append(moves); // inside the block, so the Goal key and the arrows are its own and travel with it
    wrap.append(grid);
    stack.append(wrap);
    wireGrid();
  }

  function unbuild() {
    if (wrap) wrap.remove();
    wrap = grid = moves = goalKey = null;
  }

  function focusTile(cell) {
    const el = tileOf(cell) || tileOf(centreOf(block));
    if (!el) return;
    for (const t of grid.querySelectorAll('[role="gridcell"]')) t.tabIndex = t === el ? 0 : -1;
    el.focus({ preventScroll: true });
  }

  // ---------------------------------------------------------------- into a block
  // `pressed` is the overview square of a Goal whose block opens: it goes down, the block grows out of its place and the
  // Goal rises in the block to its latched height. Reduced motion: no height or travel, a 140 ms cross-fade.
  async function enterBlock(b, pressed) {
    closeSheet();
    grid?.removeAttribute("data-start"); // a person's own way into a block ends the starting view
    const token = ++busy;
    const t = theme();
    const rest = pressed ? heightOf(pressed) : 0;
    const was = view;
    if (!reduced() && pressed) await animateHeight(pressed, t, 0, t.press);
    if (token !== busy) return;
    if (was === "square") unbuildSquare();
    if (!wrap) build();
    setView("block");
    // On a phone Today is folded to its first key while a 3x3 is open: the page returns to its top so that key and the opened block are on one screen.
    if (was === "overview" && matchMedia("(max-width: 699.98px)").matches) window.scrollTo(0, 0);
    const down = !reduced() && pressed;
    fill(b, { rest: down ? 0 : undefined });
    board.style.pointerEvents = "none";
    sync();
    const centreTile = tileOf(centreOf(b));
    if (reduced()) {
      const fade = wrap.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 140, easing: "linear" });
      focusTile(selected && blockOfCell(selected) === b ? selected : centreOf(b));
      await waitFor(fade);
    } else {
      const col = (b - 1) % 3;
      const row = Math.floor((b - 1) / 3);
      grid.style.transformOrigin = `${col * 50}% ${row * 50}%`;
      const travel = grid.animate([{ transform: `scale(${START_SCALE})` }, { transform: "none" }], { duration: t.travel, easing: EASE });
      const wrapFade = wrap.animate([{ opacity: 0 }, { opacity: 1 }], { duration: t.travel, easing: "ease-out" });
      const dim = board.animate([{ opacity: 1 }, { opacity: 0.25 }], { duration: t.travel, easing: EASE, fill: "forwards" });
      if (down && centreTile) animateHeight(centreTile, t, t.goalOn, t.settle);
      focusTile(selected && blockOfCell(selected) === b ? selected : centreOf(b));
      await Promise.all([waitFor(travel), waitFor(wrapFade)]);
      dim.cancel();
      grid.style.transformOrigin = "";
    }
    if (token !== busy) return;
    board.hidden = true;
    board.style.pointerEvents = "";
    if (pressed) liftTo(pressed, t, rest);
    sync();
  }

  // ---------------------------------------------------------------- out of a block, to the overview
  async function leaveBlock() {
    const token = ++busy;
    const t = theme();
    const goal = grid && tileOf(centreOf(block));
    const isGoal = goal?.dataset.node && nodeOf(goal.dataset.node).type === "goal";
    const b = block;
    board.hidden = false;
    board.style.pointerEvents = "none";
    if (reduced()) {
      const fade = wrap.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 140, easing: "linear", fill: "forwards" });
      await waitFor(fade);
    } else {
      if (isGoal) await animateHeight(goal, t, 0, t.press);
      if (token !== busy) return;
      const col = (b - 1) % 3;
      const row = Math.floor((b - 1) / 3);
      grid.style.transformOrigin = `${col * 50}% ${row * 50}%`;
      const travel = grid.animate([{ transform: "none" }, { transform: `scale(${START_SCALE})` }], { duration: t.travel, easing: EASE, fill: "forwards" });
      const wrapFade = wrap.animate([{ opacity: 1 }, { opacity: 0 }], { duration: t.travel, easing: "ease-in", fill: "forwards" });
      const lift = board.animate([{ opacity: 0.25 }, { opacity: 1 }], { duration: t.travel, easing: EASE });
      await Promise.all([waitFor(travel), waitFor(wrapFade), waitFor(lift)]);
    }
    if (token !== busy) return;
    setView("overview");
    unbuild();
    board.style.pointerEvents = "";
    sync();
    const back = board.querySelector(`[data-cell="${selected || "5-5"}"]`) || board.querySelector('[data-cell="5-5"]');
    if (back) back.focus({ preventScroll: true });
  }

  // ---------------------------------------------------------------- between blocks
  function go(dir, fromOffset) {
    const next = neighbour(block, dir);
    if (next === null || view !== "block") return;
    selected = null;
    grid.removeAttribute("data-start");
    fill(next);
    focusTile(centreOf(next));
    grid.style.transition = "";
    grid.style.transform = "";
    if (!reduced()) {
      const [dr, dc] = STEPS[dir];
      const w = grid.getBoundingClientRect().width;
      const from = fromOffset || { x: dc * w * 0.35, y: dr * w * 0.35 };
      grid.animate([{ transform: `translate(${from.x}px, ${from.y}px)`, opacity: 0.2 }, { transform: "none", opacity: 1 }], { duration: 220, easing: EASE });
    }
  }

  // ---------------------------------------------------------------- the block's own input: tap, keys, swipe
  function wireGrid() {
    const press_ = (el) => {
      if (!el.dataset.node) return;
      if (el === tileOf(centreOf(block)) && nodeOf(el.dataset.node).type === "goal") {
        // The block's own Goal is its way out: it returns to the 9x9 and opens nothing (its panel has its own key).
        return leaveBlock();
      }
      openPanel(el);
    };
    let quiet = 0;
    grid.addEventListener(
      "click",
      (e) => {
        if (performance.now() < quiet) {
          e.stopPropagation();
          e.preventDefault();
        }
      },
      true,
    );
    grid.addEventListener("click", (e) => {
      const key = e.target.closest("button:not(.goal-btn)");
      if (key && !strayed(e, key)) return;
      const el = e.target.closest('[role="gridcell"]');
      if (el) press_(el);
    });
    grid.addEventListener("keydown", (e) => {
      const el = e.target.closest('[role="gridcell"]');
      if (!el || e.target !== el) return;
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        return press_(el);
      }
      const dirs = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
      if (!dirs[e.key]) return;
      const i = cellsOf(block).indexOf(el.dataset.cell);
      const r = Math.floor(i / 3) + dirs[e.key][0];
      const c = (i % 3) + dirs[e.key][1];
      if (r < 0 || r > 2 || c < 0 || c > 2) return;
      e.preventDefault();
      focusTile(cellsOf(block)[r * 3 + c]);
    });
    let drag = null;
    grid.addEventListener("pointerdown", (e) => {
      if ((e.pointerType === "mouse" && e.button !== 0) || e.clientX < EDGE || e.target.closest("button:not(.goal-btn)")) return;
      drag = { id: e.pointerId, x: e.clientX, y: e.clientY, axis: null, moved: false };
    });
    grid.addEventListener("pointermove", (e) => {
      if (!drag || e.pointerId !== drag.id) return;
      const dx = e.clientX - drag.x;
      const dy = e.clientY - drag.y;
      if (Math.hypot(dx, dy) > 4) drag.moved = true;
      if (!drag.axis && Math.hypot(dx, dy) > 8) {
        drag.axis = Math.abs(dx) >= Math.abs(dy) ? "x" : "y";
        try {
          grid.setPointerCapture(e.pointerId);
        } catch (_) {
          /* a pointer that is gone needs no capture */
        }
      }
      if (!drag.axis) return;
      const d = drag.axis === "x" ? dx : dy;
      const dir = drag.axis === "x" ? (d < 0 ? "right" : "left") : d < 0 ? "down" : "up";
      const shown = neighbour(block, dir) === null ? d * 0.25 : d; // no block that way: it resists
      grid.style.transition = "none";
      grid.style.transform = drag.axis === "x" ? `translate(${shown}px, 0)` : `translate(0, ${shown}px)`;
    });
    const finish = (e, cancelled) => {
      if (!drag || e.pointerId !== drag.id) return;
      const d0 = drag;
      drag = null;
      if (d0.moved) quiet = performance.now() + 350;
      if (!d0.axis) return;
      const dx = e.clientX - d0.x;
      const dy = e.clientY - d0.y;
      const d = d0.axis === "x" ? dx : dy;
      const dir = d0.axis === "x" ? (d < 0 ? "right" : "left") : d < 0 ? "down" : "up";
      if (!cancelled && Math.abs(d) >= SWIPE_AT && neighbour(block, dir) !== null) {
        const here = d0.axis === "x" ? { x: d, y: 0 } : { x: 0, y: d };
        grid.style.transition = "";
        grid.style.transform = "";
        return go(dir, { x: -here.x * 0.3 + (d0.axis === "x" ? -Math.sign(d) * 40 : 0), y: -here.y * 0.3 + (d0.axis === "y" ? -Math.sign(d) * 40 : 0) });
      }
      grid.style.transition = reduced() ? "none" : "transform 200ms cubic-bezier(0.4, 0, 0.2, 1)";
      grid.style.transform = "";
    };
    grid.addEventListener("pointerup", (e) => finish(e, false));
    grid.addEventListener("pointercancel", (e) => finish(e, true));
  }

  // ---------------------------------------------------------------- the single square and its details
  function unbuildSquare() {
    if (squareEl) squareEl.remove();
    squareEl = null;
  }

  const sourceNote = (link, data) => {
    const s = link.reason_source || "person";
    if (s === "suggested:system") return "Suggested by Intendora";
    if (s.startsWith("suggested:agent:")) return "Suggested by your AI";
    if (s.startsWith("carried:")) {
      const from = data.carried_from?.[link.id];
      return from ? `Carried from ${from}` : "Carried from an earlier position";
    }
    return "";
  };
  const reasonBox = (link, data) => {
    const box = make("div", "reason");
    box.dataset.reason = "";
    box.append(make("p", "", link.reason || ""));
    const note = sourceNote(link, data);
    if (note) box.append(make("p", "source", note));
    decorate("reason", box, { link_id: link.id || null, node_id: link.node_id || null, reason: link.reason || "", source: link.reason_source || "person" });
    return box;
  };

  function details(data) {
    const n = data.node;
    const t = data.titles || {};
    const titleOf = (id) => t[id] || id;
    const body = make("div", "details");
    const section = (heading, ...rest) => {
      const s = make("section");
      s.append(make("h3", "", heading), ...rest);
      body.append(s);
      return s;
    };
    // The facts of the type (EXPERIENCE, single square): owner, importance and urgency for all; the count for a Step, a Habit and a
    // Quest; the pace and the delivered state for a Quest; the evidence where there is some.
    const facts = make("div", "facts");
    const fact = (name, text) => {
      const p = make("p", "", text);
      p.dataset.field = name;
      facts.append(p);
    };
    const owner = n.owner === "person" || !n.owner ? "You" : String(n.owner).replace(/^agent:/, "");
    fact("owner", `Owner: ${owner}`);
    fact("important", n.important ? "Important" : "Not important");
    fact("urgent", n.urgent ? "Urgent" : "Not urgent");
    const state = nodeOf(n.id);
    if (state && ["step", "habit", "quest", "milestone"].includes(state.type) && state.target > 0) fact("count", `${Math.min(state.done_today, state.target)} of ${state.target} today`);
    if (n.type === "Quest") {
      if (n.daily_target) fact("pace", `Pace: ${n.daily_target} a day`);
      fact("delivered", n.delivered_at ? "Delivered" : "Not delivered yet");
    }
    if (n.evidence) fact("evidence", `Evidence: ${n.evidence}`);
    body.append(facts);
    const list = (items) => {
      const ul = make("ul");
      for (const i of items) ul.append(typeof i === "string" ? make("li", "", i) : i);
      return ul;
    };
    if (n.test_of_done && (n.type === "Goal" || n.type === "Milestone")) section("Test of done", make("p", "", n.test_of_done));
    if (n.target_date) section("Target date", make("p", "", targetDateWords(n)));
    if (n.type === "Quest" && n.result) section("Result", make("p", "", n.result));
    const steps = data.links.filter((l) => l.type === "STEP_OF").sort((a, b) => a.pos - b.pos);
    if (steps.length) section("Steps", list(steps.map((l) => titleOf(l.from))));
    if (n.type === "Habit") {
      if ((n.time_slots || []).length) section("Time slots", make("p", "", n.time_slots.join(", ")));
      if (n.minimum) section("Minimum", make("p", "", n.minimum));
      if (n.schedule_kind === "weekdays" && (n.schedule_weekdays || []).length) {
        section("Days", make("p", "", n.schedule_weekdays.map((d) => DAYS[d] || d).join(", ")));
      }
      if (n.month_result) section("Result this month", make("p", "", n.month_result));
    }
    if (n.type === "Step" && n.due_date) section("Due", make("p", "", n.due_date));
    const own = data.links.filter((l) => l.type === "SUPPORTS" && l.from === n.id);
    if (own.length) section("Why it is here", ...own.map((l) => reasonBox(l, data)));
    const kids = data.links.filter((l) => l.type === "SUPPORTS" && l.to === n.id);
    if (kids.length) {
      section(
        "Built from",
        list(kids.map((l) => {
          const li = make("li");
          li.append(make("strong", "", titleOf(l.from)), reasonBox(l, data));
          return li;
        })),
      );
    }
    for (const [type, heading, other] of [["REQUIRES", "Needs", "to"], ["BLOCKS", "Blocked by", "from"]]) {
      const rows = data.links.filter((l) => l.type === type && (type === "REQUIRES" ? l.from === n.id : l.to === n.id));
      if (rows.length) {
        section(
          heading,
          list(rows.map((l) => {
            const li = make("li");
            li.append(make("strong", "", titleOf(l[other])), reasonBox(l, data));
            return li;
          })),
        );
      }
    }
    if ((data.successors || []).length) {
      section(
        "Comes next",
        list(data.successors.map((s) => {
          const li = make("li");
          li.append(make("strong", "", s.title));
          if (s.placement_reason) {
            const r = reasonBox({ reason: s.placement_reason, reason_source: s.placement_reason_source, node_id: s.id }, data);
            li.append(r);
          }
          return li;
        })),
      );
    }
    if ((data.waiting || []).length) section("Waiting for a position", list(data.waiting.map(titleOf)));
    return body;
  }

  async function openDetails(nodeId, from) {
    closeSheet();
    const token = ++busy;
    let data;
    try {
      const r = await fetch(`/api/node/${encodeURIComponent(nodeId)}`, { credentials: "same-origin", headers: { Accept: "application/json" } });
      data = await r.json();
      if (data?.ok !== true) throw new Error("not ok");
    } catch (_) {
      return problem("The details could not be read. Try again.");
    }
    if (token !== busy) return;
    const node = nodeOf(nodeId);
    const cell = (from?.dataset?.cell) || day.cells.find((c) => c.node_id === nodeId)?.cell || "5-5";
    selected = cell;
    origin = view === "block" ? { view: "block", block } : { view: "overview" };
    unbuildSquare();
    squareEl = make("section", "square-view");
    squareEl.dataset.view = "square";
    squareEl.dataset.node = nodeId;
    squareEl.setAttribute("aria-labelledby", "square-title");
    const back = button("low back", "Back");
    back.addEventListener("click", () => closeSquare());
    const head = make("div", "who");
    const h = make("h2", "", node ? node.title : data.node.title);
    h.id = "square-title";
    const kind = make("p", "", node && isPillarNode(node) ? "Pillar" : TYPE_WORD[(node?.type) || data.node.type.toLowerCase()] || data.node.type);
    const words = make("div");
    words.append(h, kind);
    head.append(words);
    squareEl.append(back, head, details(data));
    decorate("details", squareEl, data); // a feature may add to the details of one square (the same registry as the rows and the panel)
    stack.append(squareEl);
    const was = view;
    block = blockOfCell(cell);
    setView("square");
    if (was === "block") {
      wrap.hidden = true;
    } else if (was === "overview") {
      board.hidden = true;
    }
    sync();
    if (!reduced()) squareEl.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160, easing: "ease-out" });
    back.focus({ preventScroll: true });
  }

  function closeSquare(toBlock) {
    if (view !== "square") return;
    ++busy;
    const where = toBlock ? { view: "block", block: blockOfCell(selected || "5-5") } : origin || { view: "overview" };
    unbuildSquare();
    if (where.view === "block" && wrap) {
      setView("block");
      wrap.hidden = false;
      block = where.block;
      sync();
      focusTile(selected && blockOfCell(selected) === block ? selected : centreOf(block));
    } else if (where.view === "block") {
      setView("overview");
      board.hidden = false;
      enterBlock(where.block, null);
    } else {
      setView("overview");
      board.hidden = false;
      if (wrap) unbuild();
      sync();
      const back = board.querySelector(`[data-cell="${selected || "5-5"}"]`);
      if (back) back.focus({ preventScroll: true });
    }
  }

  // ---------------------------------------------------------------- the controls
  const selectedBlock = () => (selected ? blockOfCell(selected) : 5);
  const zoomInNow = () => {
    if (view === "overview") return enterBlock(selectedBlock(), null);
    if (view === "block") {
      const cell = selected && blockOfCell(selected) === block && cellNode.get(selected) ? selected : centreOf(block);
      const nodeId = cellNode.get(cell) || cellNode.get(centreOf(block));
      if (nodeId) openDetails(nodeId, tileOf(cell));
    }
  };
  const zoomOutNow = () => {
    if (view === "block") return leaveBlock();
    if (view === "square") closeSquare(true);
  };
  zoomIn.addEventListener("click", zoomInNow);
  zoomOut.addEventListener("click", zoomOutNow);
  three.addEventListener("click", () => {
    if (view === "square") return closeSquare(true);
    if (view === "overview") enterBlock(selectedBlock(), null);
  });
  stage.addEventListener("keydown", (e) => {
    if (e.target.closest("input, textarea, select") || e.ctrlKey || e.metaKey || e.altKey) return;
    if (!e.target.closest('[role="grid"]')) return;
    if (e.key === "+" || e.key === "=") {
      e.preventDefault();
      zoomInNow();
    } else if (e.key === "-" || e.key === "−") {
      e.preventDefault();
      zoomOutNow();
    }
  });

  sync();
  return {
    stage,
    // Back to the overview at once, without a journey: what the grid shows when it is left for a Goal's own 9x9 and come back to.
    toOverview() {
      ++busy;
      unbuildSquare();
      unbuild();
      setView("overview");
      board.hidden = false;
      board.style.pointerEvents = "";
      sync();
    },
    // The starting view while the goal has one side: that pillar's 3x3 (the main goal's own with none), with no journey, marked `data-start`.
    // It is a default only: the Overview key and zoom-out are there, and any move of the person's own ends the mark.
    startIn(nodeId) {
      ++busy;
      if (!wrap) build();
      grid.dataset.start = "true";
      setView("block");
      fill(nodeId ? blockOfGoal(nodeId) : 5);
      board.hidden = true;
      sync();
    },
    isStart: () => !!grid?.hasAttribute("data-start"),
    inOverview: () => view === "overview",
    // Does this Goal have a 3x3 of its own on the grid shown (it is the centre of one of the nine blocks)?
    hasBlock: (nodeId) => [1, 2, 3, 4, 5, 6, 7, 8, 9].some((b) => cellNode.get(centreOf(b)) === nodeId),
    openBlock: (nodeId, pressed) => enterBlock(blockOfGoal(nodeId), pressed),
    // The block of the node's square as the grid draws it last (a goal is drawn in its own block and again where it sits under its parent).
    openHolding: (nodeId, pressed) => {
      const shown = day.cells.filter((c) => c.node_id === nodeId);
      return enterBlock(shown.length ? blockOfCell(shown[shown.length - 1].cell) : blockOfGoal(nodeId), pressed);
    },
    openDetails,
    refresh(patch) {
      if (!grid) return;
      const focused = document.activeElement?.closest?.('[role="gridcell"]');
      for (const n of patch.nodes || []) {
        for (const [cell, id] of cellNode) {
          const el = id === n.node_id && tileOf(cell);
          if (!el) continue;
          const wasCentre = cell === centreOf(block);
          paintTile(el, cell);
          if (wasCentre && n.type === "goal") liftTo(el, theme(), theme().goalOn);
          if (focused === el) el.focus({ preventScroll: true });
        }
      }
    },
    repaint() {
      if (grid) fill(block);
    },
    // A write's answer says which squares now hold another node (or none): only those are painted again.
    applyCells(changes) {
      for (const c of changes) {
        if (c.node_id) cellNode.set(c.cell, c.node_id);
        else cellNode.delete(c.cell);
        const el = tileOf(c.cell);
        if (el) paintTile(el, c.cell);
      }
    },
  };
}
