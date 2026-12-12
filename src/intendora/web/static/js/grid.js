// The 9 x 9 board: nine rows of nine squares (gridcells), one tab stop that moves with the arrow keys.
import { setPlaceColours, paintSquare, ICON_LINE_PX, DRAWING_LINE_PX } from "./square.js";
import { isPillar } from "./kind.js";

// A cell is "<row>-<col>": row 1 at the top, column 1 at the left (the server's view.cell_of).
const where = (cell) => {
  const [r, c] = cell.split("-").map((x) => Number(x) - 1);
  return { row: r, col: c };
};
const cellAt = (row, col) => `${row + 1}-${col + 1}`;

// `centreId` is set for the 9x9 of one Goal opened from the overview: its squares are its own, and its centre is a Goal like
// the others, not the main goal.
export function buildGrid(day, theme, centreId = null) {
  const cells = day.cells.map((c) => ({ ...c }));
  const nodes = new Map(day.nodes.map((n) => [n.node_id, n]));
  if (!centreId) setPlaceColours(cells);
  // A node shown in two cells carries the marker once, on its first cell.
  const mark = (el, node, first) => {
    if (node?.suggested_next && first) el.dataset.suggested = "true";
    else delete el.dataset.suggested;
  };
  const board = document.createElement("div");
  board.className = "board";
  board.setAttribute("role", "grid");
  board.setAttribute("aria-label", centreId ? `Grid of ${nodes.get(centreId)?.title || (isPillar(nodes.get(centreId)) ? "this pillar" : "this goal")}` : "Today's grid");
  board.dataset.view = "overview";
  if (centreId) board.dataset.centre = centreId;
  const squares = new Map();
  const shown = new Set();
  const centre = centreId ? null : cells.find((c) => c.cell === "5-5");
  let row = null;
  for (const c of cells) {
    if (c.cell.endsWith("-1")) {
      row = document.createElement("div");
      row.className = "board-row";
      row.setAttribute("role", "row");
      board.append(row);
    }
    const el = document.createElement("div");
    el.setAttribute("role", "gridcell");
    el.id = `sq-${c.cell}`;
    el.dataset.cell = c.cell;
    if (c.node_id) el.dataset.node = c.node_id;
    el.tabIndex = -1;
    paintSquare(el, c.node_id ? nodes.get(c.node_id) : null, theme, c.cell === "5-5" && !!centre);
    mark(el, c.node_id ? nodes.get(c.node_id) : null, !shown.has(c.node_id));
    if (c.node_id) shown.add(c.node_id);
    squares.set(c.cell, el);
    row.append(el);
  }
  const stop = squares.get("5-5") || squares.values().next().value;
  let current = stop;
  current.tabIndex = 0;
  const focusOn = (el) => {
    current.tabIndex = -1;
    current = el;
    current.tabIndex = 0;
    return el;
  };
  board.addEventListener("focusin", (e) => {
    const el = e.target.closest('[role="gridcell"]');
    if (el && el !== current) focusOn(el);
  });
  board.addEventListener("pointerdown", (e) => {
    const el = e.target.closest('[role="gridcell"]');
    if (el) focusOn(el);
  });
  board.addEventListener("keydown", (e) => {
    const el = e.target.closest('[role="gridcell"]');
    if (!el) return;
    const { row: r, col: c } = where(el.dataset.cell);
    const moves = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
    let next = null;
    if (moves[e.key]) next = [r + moves[e.key][0], c + moves[e.key][1]];
    else if (e.key === "Home") next = [r, 0];
    else if (e.key === "End") next = [r, 8];
    if (!next || next[0] < 0 || next[0] > 8 || next[1] < 0 || next[1] > 8) return;
    e.preventDefault();
    focusOn(squares.get(cellAt(next[0], next[1]))).focus();
  });
  let theme_ = theme;
  // A write's answer lists the squares that changed; only those are painted again, in place. For a Goal's own grid the answer's
  // `cells` (a square that now holds another node, or none) are applied too.
  const apply = (patch, withCells = false) => {
    for (const n of patch.nodes || []) {
      nodes.set(n.node_id, n);
      let first = true;
      for (const c of cells) {
        if (c.node_id !== n.node_id) continue;
        const el = squares.get(c.cell);
        paintSquare(el, n, theme_, c.cell === "5-5" && !!centre);
        mark(el, n, first);
        first = false;
      }
    }
    if (!withCells) return;
    for (const change of patch.cells || []) {
      const slot = cells.find((c) => c.cell === change.cell);
      const el = squares.get(change.cell);
      if (!slot || !el) continue;
      slot.node_id = change.node_id;
      const node = change.node_id ? nodes.get(change.node_id) : null;
      paintSquare(el, node, theme_, false);
      if (change.node_id) el.dataset.node = change.node_id;
      else delete el.dataset.node;
      mark(el, node, true);
    }
  };
  const repaint = (newTheme) => {
    theme_ = newTheme;
    for (const c of cells) {
      paintSquare(squares.get(c.cell), c.node_id ? nodes.get(c.node_id) : null, newTheme, c.cell === "5-5" && !!centre);
    }
  };
  // A board whose squares are under the icon line (ICON_LINE_PX, square.js) wide says so (data-small): its squares then show their face, contour and one icon, and nothing else (app.css). Measured, so the line falls exactly at the icon line at every width.
  if (typeof ResizeObserver === "function") {
    new ResizeObserver(() => {
      const side = board.querySelector(".sq")?.getBoundingClientRect().width || 0;
      if (side > 0) {
        board.toggleAttribute("data-small", side < ICON_LINE_PX);
        board.toggleAttribute("data-tight", side < DRAWING_LINE_PX);
      }
    }).observe(board);
  }
  return { board, repaint, apply, nodeOf: (id) => nodes.get(id), squareAt: (cell) => squares.get(cell), cells };
}
