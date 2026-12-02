// `Why` on a square's panel (Story 11.1; EXPERIENCE.md `Why`): the single square opens with the chain from the centre Goal down to the square, one
// list for each way up, each link with its reason and whose words it is, and the centre Goal's why at the top, in the person's own words.
// Choosing `Why` writes nothing. The chain is read by `loadChain`, titles and all: each hop names the node it goes up to.
import { read } from "/static/js/api.js";

const WORDS = {
  why: "Why",
  own: "Why, in my own words",
  supports: (title) => `Why it supports ${title}`,
  loading: "Looking for the chain.",
  none: "This square has no way up to the centre goal yet.",
  failed: "The chain could not be read. Try again.",
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

// ---------------------------------------------------------------- where the chain comes from
// The service's `goal_chain` result: `{node_id, centre: {id, title, ...its fields}, paths: [[{from, to, type, reason, reason_source}, ...], ...]}`,
// each path from the asked square up to the centre Goal, read from `GET /api/chain?node=<id>` and from nowhere else.
async function loadChain(nodeId) {
  const got = await read(`/api/chain?node=${encodeURIComponent(nodeId)}`);
  return got.ok && got.answer && Array.isArray(got.answer.paths) ? got.answer : null;
}

// The panel slides away over a moment; the chain is put on show after it, never under it.
async function panelGone() {
  for (let i = 0; i < 40 && document.querySelector('[role="dialog"]'); i++) await new Promise((r) => setTimeout(r, 50));
}

export async function mount(app) {
  let wanted = null; // the square whose `Why` was chosen: its details open with the chain
  const lastCtx = () => app.trail[app.trail.length - 1];

  const sourceNote = (hop) => {
    const s = hop.reason_source || "person";
    if (s === "suggested:system") return "Suggested by Intendora";
    if (s.startsWith("suggested:agent:")) return `Suggested by ${s.slice(16)}`;
    if (s.startsWith("suggested:")) return `Suggested by ${s.slice(10)}`;
    if (s.startsWith("carried:")) return "Carried from an earlier position";
    return "";
  };

  function open(nodeId) {
    // Leaving the grid for the node's own square view; `Why` writes nothing.
    wanted = nodeId;
    app.sheet.close();
    lastCtx().views.openDetails(nodeId);
  }

  // The grid at the node's position: the block that holds the node's own square. A related Goal is a square in the centre block and
  // the centre of its own block; the chain takes the person to where it stands among the others, so a node that is only ever the centre
  // of a block (the centre Goal) opens that one.
  function goTo(id) {
    const ctx = lastCtx();
    const at = (cell) => cell.split("-").map(Number);
    const blockOf = (cell) => {
      const [r, c] = at(cell);
      return 3 * Math.floor((r - 1) / 3) + Math.floor((c - 1) / 3) + 1;
    };
    const centreCell = (b) => `${3 * Math.floor((b - 1) / 3) + 2}-${3 * ((b - 1) % 3) + 2}`;
    const cells = (ctx.grid.cells || []).filter((c) => c.node_id === id);
    const member = cells.find((c) => c.cell !== centreCell(blockOf(c.cell))) || cells[0];
    app.sheet.close();
    if (!member) return ctx.views.openBlock(id, null);
    const b = blockOf(member.cell);
    const centre = (ctx.grid.cells || []).find((c) => c.cell === centreCell(b));
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    ctx.views.openBlock(centre && centre.node_id ? centre.node_id : id, null);
  }

  async function paint(host, nodeId, ownTitle) {
    const chain = await loadChain(nodeId);
    await panelGone(); // the chain shows once the panel has gone down
    host.querySelector(".why-loading")?.remove();
    if (!chain) return host.append(el("p", "why-none", WORDS.failed));
    // Each hop names the node it goes up to (`hop.title`); the square asked about is known from its own details, the centre from the chain.
    const titles = new Map([[nodeId, ownTitle]]);
    for (const path of chain.paths) for (const h of path) titles.set(h.to, h.title);
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (chain.centre && chain.centre.id) titles.set(chain.centre.id, chain.centre.title);
    if (!chain.paths.length) return host.append(el("p", "why-none", WORDS.none));
    for (const path of chain.paths) {
      const list = el("ol", "why-path");
      list.dataset.chainPath = "";
      const item = (id, build) => {
        const li = el("li", "why-item");
        li.dataset.chainNode = id;
        const key = el("button", "why-key");
        key.type = "button";
        key.addEventListener("click", () => goTo(id));
        key.append(el("span", "why-title", titles.get(id) || id));
        build(key);
        li.append(key);
        list.append(li);
      };
      const centre = chain.centre;
      item(centre.id, (key) => {
        key.append(el("span", "why-label", WORDS.own));
        for (const [name, value] of Object.entries(centre)) {
          if (name.startsWith("purpose_") && typeof value === "string" && value.trim()) key.append(el("span", "why-purpose", value));
        }
      });
      for (let i = path.length - 1; i >= 0; i--) {
        const hop = path[i];
        item(hop.from, (key) => {
          key.append(el("span", "why-label", WORDS.supports(titles.get(hop.to) || hop.to)));
          const reason = el("span", "why-reason", hop.reason || "");
          reason.dataset.reason = "";
          key.append(reason);
          const note = sourceNote(hop);
          if (note) key.append(el("span", "why-source", note));
        });
      }
      host.append(list);
    }
  }

  app.decorate("panel", (content, node) => {
    const key = content.querySelector('button[data-action="why"]');
    if (key) key.addEventListener("click", () => open(node.node_id));
  });

  app.decorate("details", (view, data) => {
    if (wanted !== data.node.id) return;
    wanted = null;
    const section = el("section", "why");
    section.dataset.why = "";
    section.append(el("h3", "", WORDS.why), el("p", "why-loading", WORDS.loading));
    (view.querySelector(".details") || view).prepend(section);
    paint(section, data.node.id, data.node.title);
  });
}
