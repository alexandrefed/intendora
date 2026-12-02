// The draft block of the setup: while drafts that place goals around the centre wait, the centre's block is drawn with the drafted
// goals as flush squares on a dotted edge, each marked with the word Draft (never colour alone). It only reads the served script
// and the day; a draft is never a square of the grid. Text is written through the DOM (a title is the person's or an AI's words).
import { ICONS, VIEWBOX } from "./icons.js";

// Clockwise from the top left: 1 top left, 2 top, 3 top right, 4 right, 5 bottom right, 6 bottom, 7 bottom left, 8 left.
const SPOT = { 1: [1, 1], 2: [1, 2], 3: [1, 3], 4: [2, 3], 5: [3, 3], 6: [3, 2], 7: [3, 1], 8: [2, 1] };

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}
function icon(name) {
  const wrap = document.createElement("span");
  wrap.className = "dbicon";
  wrap.innerHTML = `<svg viewBox="${VIEWBOX}" aria-hidden="true">${ICONS[name]}</svg>`; // the icon set's own paths, never the person's words
  return wrap;
}

function titleOf(handle, drafts) {
  let m = /^new:4\.1\.(\d+)$/.exec(handle);
  if (m) {
    const d = drafts.find((x) => x.question === "4.1" && String(x.item) === m[1]);
    return d && typeof d.value === "string" ? d.value : null;
  }
  m = /^new:4\.2\.(\d+)$/.exec(handle);
  if (m) {
    const d = drafts.find((x) => x.question === "4.2");
    const one = d && Array.isArray(d.value) ? d.value[Number(m[1]) - 1] : null;
    return one && typeof one.title === "string" ? one.title : null;
  }
  return null;
}

// place -> title, for the places the person's 4.6 answer fills
export function placedGoals(script) {
  const drafts = script.drafts || [];
  const out = {};
  for (const d of drafts.filter((x) => x.question === "4.6")) {
    const map = d.value && typeof d.value === "object" ? d.value : {};
    for (const handle of Object.keys(map)) {
      const place = Number(map[handle]);
      const title = titleOf(handle, drafts);
      if (SPOT[place] && title) out[place] = title;
    }
  }
  return out;
}

// The block, or null when no drafted goal has a place.
export function buildDraftBlock(script, day) {
  const placed = placedGoals(script);
  if (Object.keys(placed).length === 0) return null;
  const section = el("section", null, { id: "draft-block", class: "dblock", "aria-label": "Draft block" });
  section.append(el("h2", "Your first draft", { class: "dbhead" }));
  const grid = el("div", null, { class: "dbgrid", role: "group", "aria-label": "The centre goal and the drafted goals around it" });
  const byId = new Map((day.nodes || []).map((n) => [n.node_id, n]));
  const at = (node, row, col) => {
    node.style.gridRow = String(row);
    node.style.gridColumn = String(col);
    grid.append(node);
  };
  for (const place of Object.keys(SPOT)) {
    const [row, col] = SPOT[place];
    if (placed[place]) {
      const sq = el("div", null, { "data-draft": "true", "data-place": place, class: "dbsq dbdraft" });
      sq.append(icon("target"), el("span", "Draft", { class: "dbword" }), el("span", placed[place], { class: "dbtitle" }));
      at(sq, row, col);
    } else {
      const sq = el("div", null, { "data-empty": "true", "data-place": place, class: "dbsq dbempty", "aria-label": "Empty place" });
      sq.append(icon("plus"));
      at(sq, row, col);
    }
  }
  const centre = (day.cells || []).find((c) => c.cell === "5-5" && c.node_id && byId.has(c.node_id));
  if (centre) {
    const sq = el("div", null, { "data-node": centre.node_id, class: "dbsq dbcentre" });
    sq.append(el("span", byId.get(centre.node_id).title || "", { class: "dbtitle" }));
    at(sq, 2, 2);
  }
  section.append(grid);
  return section;
}
