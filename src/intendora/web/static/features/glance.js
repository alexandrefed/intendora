// The glance view: the next square and the squares still due today, large, for a small screen. It reads the page's current
// state (the grid's own nodes, patched by every write), sends nothing while it is only shown, and records a Done through the
// same write and the same notice as the grid. Opened from the main menu row `Glance view`; `Overview` leaves it.
import { ICONS, VIEWBOX } from "/static/js/icons.js";
import { writeFor } from "/static/js/panel.js";
import { onAnswer } from "/static/js/api.js";

const TYPE_WORD = { habit: "Habit", step: "Step", quest: "Quest", milestone: "Milestone", goal: "Goal" };
const TYPE_ICON = { habit: "repeat", step: "arrow-fat-line-right", quest: "list-numbers", milestone: "flag-pennant", goal: "target" };
const COUNTED = new Set(["habit", "step", "quest"]);
const QUIET = new Set(["resting", "parked"]);

const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

// A server icon name for a type (quest-mark, routine-mark, list-numbers, repeat, route) is the type's own icon; only a Goal keeps its own.
const icon = (node) => {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", VIEWBOX);
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("fill", "currentColor");
  const own = node.type === "goal" ? ICONS[node.icon] : "";
  svg.innerHTML = own || ICONS[TYPE_ICON[node.type]] || ICONS[TYPE_ICON.goal];
  return svg;
};

const countOf = (n) => `${n.done_today} of ${n.target} today`;
const lineOf = (n) => `${TYPE_WORD[n.type] || n.type} · ${countOf(n)}`;
const due = (n) => COUNTED.has(n.type) && n.target > 0 && n.done_today < n.target && !QUIET.has(n.state);

export function mount(app) {
  const { shell, notice } = app;
  const grid = app.main.grid;
  let busy = false;

  const view = make("section", "glance");
  view.id = "glance";
  view.hidden = true;
  view.setAttribute("aria-labelledby", "glance-title");
  const bar = make("div", "gl-bar");
  const title = make("h2", "gl-title", "Glance view");
  title.id = "glance-title";
  title.tabIndex = -1;
  const back = make("button", "low gl-back", "Overview");
  back.type = "button";
  bar.append(title, back);
  const body = make("div", "gl-body");
  view.append(bar, body);
  app.slot.after(view);

  // The squares of the page's current state, once each, in the grid's reading order.
  const nodes = () => {
    const seen = new Set();
    const out = [];
    for (const c of grid.cells) {
      if (!c.node_id || seen.has(c.node_id)) continue;
      seen.add(c.node_id);
      const n = grid.nodeOf(c.node_id);
      if (n) out.push(n);
    }
    return out;
  };

  const openPanel = (id) => {
    const cell = grid.cells.find((c) => c.node_id === id);
    const square = cell && grid.squareAt(cell.cell);
    if (square) square.click();
  };

  const face = (n) => {
    const wrap = make("span", "gl-face");
    wrap.append(icon(n));
    const words = make("span", "gl-words");
    words.append(make("span", "gl-name", n.title), make("span", "gl-count", lineOf(n)));
    wrap.append(words);
    return wrap;
  };

  const paint = () => {
    const all = nodes();
    const next = all.find((n) => n.suggested_next);
    const rest = all.filter((n) => due(n) && n !== next);
    body.replaceChildren();
    if (!next && !rest.length) {
      body.append(make("p", "gl-empty-title", "Nothing scheduled"), make("p", "gl-empty", "Everything for today is done or resting."));
      return;
    }
    if (next) {
      const block = make("div", "gl-next");
      block.dataset.glance = "next";
      block.dataset.node = next.node_id;
      const open = make("button", "gl-open");
      open.type = "button";
      open.append(face(next));
      open.addEventListener("click", () => openPanel(next.node_id));
      block.append(open);
      if ((next.actions || []).includes("done") && (next.type === "step" || next.type === "habit")) {
        const done = make("button", "gl-done", "Done");
        done.type = "button";
        done.dataset.action = "done";
        done.addEventListener("click", () => record(next));
        block.append(done);
      }
      body.append(block);
    }
    const list = make("div", "gl-rest");
    list.dataset.glance = "rest";
    if (!rest.length) list.append(make("p", "gl-empty", "Nothing else today."));
    for (const n of rest) {
      const row = make("button", "gl-row");
      row.type = "button";
      row.dataset.node = n.node_id;
      row.append(face(n));
      row.addEventListener("click", () => openPanel(n.node_id));
      list.append(row);
    }
    body.append(list);
  };

  async function record(node) {
    if (busy) return;
    busy = true;
    notice.clearProblem();
    const payload = writeFor("done", node);
    const slot = (node.time_slots || []).find((t) => t.status === "pending");
    if (slot) payload.time_slot = slot.name;
    const out = await app.write("record_event", payload);
    busy = false;
    if (!out.ok) return notice.problem(out.message);
    app.applyPatch(app.main, out.answer.patch || {});
    paint();
    if (typeof navigator.vibrate === "function") {
      try {
        navigator.vibrate(10);
      } catch (_) {
        /* a browser that refuses is not a failure */
      }
    }
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const eventId = out.answer.undo && out.answer.undo.event_id;
    if (eventId) notice.recorded(() => reverse(eventId));
  }

  async function reverse(eventId) {
    if (busy) return;
    busy = true;
    const out = await app.write("reverse_event", { event_id: eventId });
    busy = false;
    if (!out.ok) return notice.problem(out.message);
    app.applyPatch(app.main, out.answer.patch || {});
    if (!view.hidden) paint();
  }

  const show = () => {
    app.sheet.close();
    paint();
    view.hidden = false;
    shell.dataset.glance = "on";
    title.focus({ preventScroll: true });
  };
  const leave = () => {
    view.hidden = true;
    delete shell.dataset.glance;
    const menu = document.getElementById("menu-button");
    if (menu) menu.focus({ preventScroll: true });
  };

  // Any write the page makes (a Done or Undo from a panel or the notice) changes the squares this view reads. The answer is heard
  // before the caller has applied its patch, so the repaint waits one turn: it then shows what the grid shows, with no read.
  let pending = false;
  onAnswer((answer) => {
    if (view.hidden || pending || !answer || !answer.patch) return;
    pending = true;
    setTimeout(() => {
      pending = false;
      if (!view.hidden) paint();
    }, 0);
  });

  back.addEventListener("click", leave);
  document.addEventListener("intendora:menu", (e) => e.detail.item === "glance" && show());
}
