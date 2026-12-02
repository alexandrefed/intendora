// The deep dive: every node of the graph, page by page, each after its parent, with where it sits, its links and their reasons and its history,
// the audits by name, and a way to open a node in the grid at its position. It reads; it writes nothing. There is no search: it is read.
// The menu row `Deep dive` opens it in place of what is on show; `Back` puts that back.
import { read } from "/static/js/api.js";
import { registerMenuRow } from "/static/js/menu.js";
import { press } from "/static/js/panel.js";

const WORDS = {
  title: "Deep dive",
  intro: "Every square of your graph, each after the one it sits under, with what links it and what happened to it.",
  audits: "Audits",
  nothing: "found nothing",
  back: "Back",
  next: "Next page",
  prev: "Previous page",
  open: "Open in the grid",
  unreadable: "The deep dive could not be read. Try again.",
};
const KIND = { SUPPORTS: "supports", REQUIRES: "requires", BLOCKS: "blocks", STEP_OF: "step of" };
const HISTORY_AT_ONCE = 6;

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
};

const key = (label, action, onTap) => {
  const b = el("button", "skey low", label);
  b.type = "button";
  b.dataset.action = action;
  b.addEventListener("click", onTap);
  press(b);
  return b;
};

export function mount(app) {
  registerMenuRow({ id: "deep-dive", label: WORDS.title, icon: "list", before: "awaiting" });
  let screen = null; // the screen on show
  let away = null; // what it stands in place of
  let opening = false;
  const titles = new Map(); // every title read so far, by id
  const onGrid = () => new Set((app.day.cells || []).map((c) => c.node_id).filter(Boolean));

  const leave = () => {
    if (!screen) return;
    screen.replaceWith(away);
    screen = null;
    away = null;
    const menu = document.getElementById("menu-button");
    if (menu) menu.focus({ preventScroll: true });
  };

  const openInGrid = (id) => {
    leave();
    app.main.views.openBlock(id, null);
  };

  const rowOf = (node, here) => {
    titles.set(node.id, node.title || node.id);
    const row = el("article", "deep-node");
    row.dataset.deepNode = node.id;
    row.dataset.parent = node.parent_id || "";
    const head = el("div", "deep-head");
    head.append(el("h3", "deep-title", node.title || node.id), el("span", "deep-type", node.type || ""));
    row.append(head);
    if (node.position != null) row.append(el("p", "deep-cap", `Position ${node.position}`));
    for (const link of node.links || []) {
      const line = el("p", "deep-link");
      line.dataset.linkTo = link.to;
      line.append(el("span", "deep-kind", `${KIND[link.type] || link.type} `), el("span", "deep-to", titles.get(link.to) || link.to));
      if (link.reason) line.append(el("span", "deep-reason", `: ${link.reason}`));
      row.append(line);
    }
    const history = el("ul", "deep-history");
    history.dataset.history = "";
    row.append(history);
    if (here.has(node.id)) {
      const go = key(WORDS.open, "open-in-grid", () => openInGrid(node.id));
      row.append(go);
    }
    return row;
  };

  async function fillHistory(rows) {
    const queue = rows.slice();
    const worker = async () => {
      while (queue.length) {
        const row = queue.shift();
        if (!row.isConnected) continue;
        const out = await read(`/api/history?node_id=${encodeURIComponent(row.dataset.deepNode)}&page=1`);
        if (!out.ok || !row.isConnected) continue;
        const list = row.querySelector("[data-history]");
        for (const event of (out.answer.events || []).slice(0, 5)) list.append(el("li", "deep-event", event.wording));
      }
    };
    await Promise.all(Array.from({ length: HISTORY_AT_ONCE }, worker));
  }

  async function open() {
    if (screen || opening) return;
    const shown = document.getElementById("setup") || app.trail[app.trail.length - 1].el;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (!shown || !shown.isConnected) return;
    opening = true;
    const [graph, audits] = await Promise.all([read("/api/graph?page=1"), read("/api/audits")]);
    opening = false;
    if (!graph.ok || !audits.ok) return app.notice.problem(WORDS.unreadable);
    if (screen || !shown.isConnected) return;
    away = shown;

    const root = el("section", "scard deep");
    root.dataset.view = "deep-dive";
    root.setAttribute("aria-labelledby", "deep-title");
    const heading = el("h2", "pltitle", WORDS.title);
    heading.id = "deep-title";
    heading.tabIndex = -1;

    const auditBox = el("section", "deep-audits");
    auditBox.dataset.audits = "";
    auditBox.append(el("h3", "deep-sub", WORDS.audits));
    for (const audit of audits.answer.audits || []) {
      const found = audit.findings || [];
      const line = el("p", "deep-audit");
      line.dataset.audit = audit.rule || audit.name;
      line.append(el("strong", "", audit.name), document.createTextNode(`: ${found.length ? `${found.length} found (${[...new Set(found.map((f) => f.node_id).filter(Boolean))].join(", ") || "see the history"})` : WORDS.nothing}`));
      auditBox.append(line);
    }

    const list = el("div", "deep-list");
    const keys = el("div", "skeys deep-keys");
    // biome-ignore lint/correctness/noUnusedVariables: existing finding, ratchet of 30 Nov
    let page = 1;

    const paint = (data) => {
      const here = onGrid();
      list.replaceChildren(...data.nodes.map((n) => rowOf(n, here)));
      keys.replaceChildren();
      if (data.page > 1) keys.append(key(WORDS.prev, "prev-page", () => go(data.page - 1)));
      if (data.page * data.page_size < data.total) keys.append(key(WORDS.next, "next-page", () => go(data.page + 1)));
      keys.append(key(WORDS.back, "back", leave));
    };
    const settle = () => fillHistory([...list.querySelectorAll("[data-deep-node]")]); // the rows must be in the page to be read for

    async function go(n) {
      const out = await read(`/api/graph?page=${n}`);
      if (!out.ok) return app.notice.problem(WORDS.unreadable);
      page = n;
      paint(out.answer);
      root.scrollIntoView({ block: "start" });
      settle();
    }

    root.append(heading, el("p", "deep-cap", WORDS.intro), auditBox, list, keys);
    paint(graph.answer);
    away.replaceWith(root);
    screen = root;
    heading.focus({ preventScroll: true });
    settle();
  }

  document.addEventListener("intendora:menu", (e) => e.detail.item === "deep-dive" && open());
}
