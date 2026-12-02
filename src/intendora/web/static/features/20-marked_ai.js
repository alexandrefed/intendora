// "Marked through your AI": the Dones an AI reported since the person last closed the list, above the grid.
// One row each, with Undo; Close moves the seen mark to the newest listed event. Nothing is sent while it is only shown.
import { write } from "/static/js/api.js";

const EMPTY = "Nothing is marked through your AI.";
const clock = (iso) => {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
};

export function mount(app) {
  // What was marked through an AI since the list was last closed: above the grid, only when the grid shows.
  if (app.setupDue) return;
  mountMarkedAi({
    before: app.slot,
    day: app.day,
    nodeOf: app.main.grid.nodeOf,
    apply: (patch) => app.applyPatch(app.main, patch),
    notice: app.notice,
  });
}

function mountMarkedAi({ before, day, nodeOf, apply, notice }) {
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  let rows = ((day.header && day.header.marked_through_ai) || []).slice();
  if (!rows.length) return;
  const newest = Math.max(...rows.map((r) => r.seq));
  let busy = false;

  const region = document.createElement("section");
  region.className = "ai-list";
  region.dataset.list = "marked-through-ai";
  region.setAttribute("role", "region");
  region.setAttribute("aria-labelledby", "ai-list-title");
  const title = document.createElement("h2");
  title.id = "ai-list-title";
  title.textContent = "Marked through your AI";
  const body = document.createElement("div");
  body.className = "ai-rows";
  const close = document.createElement("button");
  close.type = "button";
  close.className = "ai-key";
  close.dataset.action = "close";
  close.textContent = "Close";
  region.append(title, body, close);

  // The row's own title (the service names the square, on the grid or not); today's node is the fallback.
  const titleOf = (r) => {
    if (typeof r.title === "string" && r.title.trim()) return r.title;
    const n = nodeOf(r.node_id);
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    return (n && n.title) || "";
  };

  const paint = () => {
    body.replaceChildren();
    if (!rows.length) {
      const p = document.createElement("p");
      p.className = "ai-empty";
      p.textContent = EMPTY;
      body.append(p);
      return;
    }
    for (const r of rows) {
      const row = document.createElement("div");
      row.className = "ai-row";
      row.dataset.aiEvent = r.event_id;
      const text = document.createElement("span");
      text.textContent = `Marked through ${r.connection_name}: ${titleOf(r)}, ${clock(r.at)}`;
      const undo = document.createElement("button");
      undo.type = "button";
      undo.className = "ai-key";
      undo.dataset.action = "undo-ai-event";
      undo.textContent = "Undo";
      undo.setAttribute("aria-label", `Undo: ${titleOf(r)}`);
      row.append(text, undo);
      body.append(row);
    }
  };

  body.addEventListener("click", async (e) => {
    const button = e.target.closest('button[data-action="undo-ai-event"]');
    if (!button || busy) return;
    const id = button.closest("[data-ai-event]").dataset.aiEvent;
    busy = true;
    notice.clearProblem();
    const out = await write("reverse_event", { event_id: id });
    busy = false;
    if (!out.ok) return notice.problem(out.message);
    const patch = out.answer.patch || {};
    apply(patch);
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const listed = patch.header && patch.header.marked_through_ai;
    rows = Array.isArray(listed) ? listed.slice() : rows.filter((r) => r.event_id !== id);
    paint();
  });

  close.addEventListener("click", async () => {
    if (busy) return;
    busy = true;
    const through = rows.length ? Math.max(...rows.map((r) => r.seq)) : newest;
    const out = await write("mark_ai_list_seen", { through_seq: through });
    busy = false;
    if (!out.ok) return notice.problem(out.message);
    region.remove();
  });

  paint();
  before.before(region);
}
