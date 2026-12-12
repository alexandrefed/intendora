// GR43, direction C: why the next square matters, from the square up to the goal, with every link's reason (the Why chain the app already
// reads: GET /api/chain). On a computer it is the column beside the board while nothing is selected (a selected square's panel takes its place);
// on a phone it is one line under the tray. The chain is read once for each next square and nothing is written.
import { paintSquare, readTheme, liftTo, plainIcon } from "./square.js";
import { panelHead } from "./panel.js";

const DESKTOP = "(min-width: 700px)";
const WORDS = {
  heading: "Why it matters",
  none: "This square has no way up to the main goal yet.",
  noReason: "No reason written yet.",
  main: "Your main goal",
  line: "Why it matters",
  allDone: "Everything counted today is done.",
  forPillar: (title, reason) => `For ${title}: ${reason}`,
};
const MARKER_HEIGHT = 2; // px of wall on a chain marker: a small square, the board's own material

const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

const sourceNote = (hop) => {
  const s = hop.reason_source || "person";
  if (s.startsWith("suggested:system")) return "Suggested by Intendora";
  if (s.startsWith("suggested:")) return "Suggested by your AI";
  if (s.startsWith("carried:")) return "Carried from an earlier position";
  return "";
};

// The reason a square gives: its own link's, else the nearest one above it, said as that square's ("For <pillar>: <reason>").
export const reasonWords = (_node, path) => {
  const own = path[0]?.reason;
  if (own) return own;
  for (let i = 1; i < path.length; i++) {
    if (path[i].reason) return WORDS.forPillar(path[i - 1].title || path[i - 1].to, path[i].reason);
  }
  return WORDS.noReason;
};

// `side`: the column's place; `main`: the overview's context; `isOverview()`, `isPanelOpen()` say when to stand aside.
// Returns `{ line, show(entry | null, entries), refresh }`: `line` is the phone's one line (the caller puts it under the tray).
export function mountWhy({ side, main, isOverview, isPanelOpen }) {
  const desktop = matchMedia(DESKTOP);
  const line = make("div", "why-line");
  line.dataset.whyLine = "";
  line.setAttribute("aria-live", "polite");
  let column = null;
  let current = null; // the next entry, or null
  let allDone = false;
  const embedded = (() => {
    try {
      return JSON.parse(document.querySelector(".shell")?.dataset.why || "{}");
    } catch {
      return {};
    }
  })();
  // `{centre: {id, title}, paths: [[hop, ...]]}` for a square, or null when the page holds no way up for it.
  const chainOf = (id) => (embedded[id] ? { centre: embedded[id].centre, paths: [embedded[id].path] } : null);
  let chain = null;

  const markerFor = (id, theme) => {
    const node = main.grid.nodeOf(id);
    if (!node) return null;
    const m = make("div");
    m.setAttribute("aria-hidden", "true");
    paintSquare(m, node, theme, node.state === "centre", true);
    plainIcon(m);
    m.classList.add("wc-sq");
    m.removeAttribute("data-type");
    m.removeAttribute("aria-label");
    liftTo(m, theme, MARKER_HEIGHT);
    return m;
  };

  // The chain from the next square up: the square, then for each hop the reason it gives and the square it supports, ending at the main goal.
  const chainList = (data, theme) => {
    const ol = make("ol", "why-chain");
    ol.dataset.whyChain = "";
    const path = data.paths[0];
    for (const [i, hop] of path.entries()) {
      const li = make("li", "wc-item");
      li.dataset.chainNode = hop.to;
      const reason = make("p", "wc-reason", i === 0 ? reasonWords(current.node, path) : hop.reason || WORDS.noReason);
      reason.dataset.reason = "";
      const note = sourceNote(hop);
      if (note) reason.append(make("span", "wc-source", note));
      const who = make("div", "wc-node");
      const marker = markerFor(hop.to, theme);
      if (marker) who.append(marker);
      const words = make("div", "wc-words");
      words.append(make("span", "wc-title", hop.title || hop.to));
      if (hop.to === data.centre?.id) words.append(make("span", "wc-kind", WORDS.main));
      who.append(words);
      li.append(reason, who);
      ol.append(li);
    }
    return ol;
  };

  const drawColumn = () => {
    const theme = readTheme();
    const el = make("section", "why-column");
    el.dataset.whyColumn = "";
    el.setAttribute("aria-label", "Why the next square matters");
    el.append(make("h2", "why-heading", WORDS.heading));
    if (!current) {
      el.append(make("p", "why-empty", WORDS.allDone)); // no square, no reason
      return el;
    }
    const { who } = panelHead(current.node);
    who.querySelector(".mini")?.removeAttribute("data-type"); // a picture, not one of the grid's squares
    el.append(who);
    if (!chain?.paths.length) el.append(make("p", "why-none", WORDS.none));
    else el.append(chainList(chain, theme));
    return el;
  };

  const drawLine = () => {
    line.replaceChildren();
    line.hidden = !isOverview() || (!current && !allDone);
    if (line.hidden) return;
    if (!current) {
      line.append(make("p", "wl-reason", WORDS.allDone));
      return;
    }
    if (!chain?.paths.length) return line.append(make("p", "wl-reason", WORDS.none));
    const path = chain.paths[0];
    const reason = make("p", "wl-reason");
    reason.dataset.reason = "";
    reason.append(make("span", "wl-label", `${WORDS.line}: `), document.createTextNode(reasonWords(current.node, path)));
    const trail = make("p", "wl-trail", path.map((h) => h.title || h.to).join(" › "));
    line.append(reason, trail);
  };

  const refresh = () => {
    drawLine();
    const show = desktop.matches && isOverview() && !isPanelOpen() && (current || allDone);
    if (!show) {
      column?.remove();
      column = null;
      return;
    }
    const next = drawColumn();
    if (column) column.replaceWith(next);
    else side.prepend(next);
    column = next;
  };

  // The tray says which square is the next one.
  const show = (entry, entries = []) => {
    current = entry;
    allDone = entries.length > 0 && !entry;
    chain = entry ? chainOf(entry.node.node_id) : null;
    refresh();
  };

  desktop.addEventListener("change", refresh);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", refresh);
  new MutationObserver(refresh).observe(document.documentElement, { attributes: true, attributeFilter: ["data-palette", "data-theme"] });
  // The reason a square gives, in the words the page holds for it ("" when it holds none): the first visit puts it on top of the sheet.
  const reasonFor = (id) => {
    const data = chainOf(id);
    return data?.paths[0]?.length ? reasonWords(main.grid.nodeOf(id), data.paths[0]) : "";
  };
  return { line, show, refresh, reasonFor };
}
