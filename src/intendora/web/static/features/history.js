// History for a day, and reversing a row (Story 9.5): `History` in the menu opens a day of events newest first, each one low-key line with the
// time, who did it (`through <AI name>` for an AI's door) and the server's own wording; a square's panel opens the same list for that square only.
// Each row's key comes from what the server says it can do: `Reverse` (one `reverse_event`), `Reopen` for a confirmation (it shows what happens to the
// successor first, then one `reopen`), or the server's own sentence when it cannot be reversed (`cannot_reverse`). Reading writes nothing.
import { read } from "/static/js/api.js";
import { registerMenuRow } from "/static/js/menu.js";

const WORDS = {
  title: "History",
  day: "Day",
  close: "Close",
  nextGoal: "Start the next goal when you are ready",
  reverse: "Reverse",
  reopen: "Reopen",
  confirm: "Reopen it",
  reversed: "Reversed",
  nothing: "Nothing happened on this day.",
  nothingHere: "Nothing is recorded for this square.",
  unreadable: "History could not be read. Try again.",
  effect: (title) => `Reopening puts ${title} back to waiting, with its reason, and the position back with this one.`,
  effectNone: "Reopening puts this back as it was before it was confirmed.",
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
};
const key = (action, label, cls = "low") => {
  const b = el("button", cls, label);
  b.type = "button";
  b.dataset.action = action;
  return b;
};
const clock = (iso) => (typeof iso === "string" && iso.length >= 16 ? iso.slice(11, 16) : "");

export function mount(app) {
  registerMenuRow({ id: "history", label: WORDS.title, icon: "list", before: "deep-dive" });
  let view = null;
  const lastCtx = () => app.trail[app.trail.length - 1];

  async function open({ nodeId = null, title = null, nextGoal = false } = {}) {
    if (view) view.remove();
    const [names] = await Promise.all([doors()]);
    const region = el("section", "hist");
    region.dataset.view = "history";
    region.setAttribute("role", "region");
    region.setAttribute("aria-labelledby", "hist-title");
    const heading = el("h2", "hist-title", nodeId && title ? `${WORDS.title}: ${title}` : WORDS.title);
    heading.id = "hist-title";
    const dayBox = el("label", "hist-day");
    const dayField = el("input");
    dayField.type = "date";
    dayField.dataset.field = "day";
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    dayField.value = (app.day || {}).day || "";
    dayField.setAttribute("aria-label", WORDS.day);
    dayBox.append(dayField);
    if (nodeId) dayBox.hidden = true; // a square's own history is every day of it
    const list = el("div", "hist-list");
    const close = key("close", WORDS.close);
    region.append(heading, dayBox, list);
    // The reached centre goal's path page: the whole path, and the one key that starts the next goal's setup (Close opens nothing).
    if (nextGoal) {
      const next = key("next-goal", WORDS.nextGoal, "low go");
      next.addEventListener("click", () => startNext(next));
      region.append(next);
    }
    region.append(close);
    view = region;

    const closeView = () => {
      region.remove();
      view = null;
    };
    close.addEventListener("click", closeView);
    region.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeView();
    });

    const rowOf = (event) => {
      const row = el("div", "hist-row");
      row.dataset.historyEvent = event.id;
      const door = String(event.via || "").startsWith("ai:") ? names.get(String(event.via).slice(3)) : null;
      const when = clock(event.at);
      row.append(el("p", "hist-line", [when, event.wording, door ? `through ${door}` : ""].filter(Boolean).join(" ")));
      if (event.reversed_by) {
        row.dataset.reversed = "true";
        row.append(el("p", "hist-reversed", WORDS.reversed));
      }
      if (event.cannot_reverse) {
        row.append(el("p", "hist-cannot", event.cannot_reverse));
        return row;
      }
      const confirmation = event.kind === "achieved" && event.op === "confirm_achieved";
      const act = key(confirmation ? "reopen" : "reverse", confirmation ? WORDS.reopen : WORDS.reverse);
      act.addEventListener("click", () => (confirmation ? reopening(row, event, act) : reversing(row, event, act)));
      row.append(act);
      return row;
    };

    const paint = (events) => {
      list.replaceChildren(...events.map(rowOf));
      if (!events.length) list.append(el("p", "hist-none", nodeId ? WORDS.nothingHere : WORDS.nothing));
    };

    async function load() {
      const query = nodeId ? `node_id=${encodeURIComponent(nodeId)}` : `day=${encodeURIComponent(dayField.value)}`;
      const out = await read(`/api/history?${query}`);
      if (view !== region) return;
      if (!out.ok) return app.notice.problem(WORDS.unreadable);
      paint(out.answer.events || []);
    }

    // biome-ignore lint/correctness/noUnusedFunctionParameters: existing finding, ratchet of 30 Nov
    async function reversing(row, event, act) {
      act.disabled = true;
      const out = await app.write("reverse_event", { event_id: event.id });
      act.disabled = false;
      if (!out.ok) return app.notice.problem(out.message);
      if (out.answer.patch) app.applyPatch(lastCtx(), out.answer.patch);
      load();
    }

    async function reopening(row, event, act) {
      act.hidden = true;
      const box = el("div", "hist-effect");
      const got = event.node_id ? await read(`/api/node/${encodeURIComponent(event.node_id)}`) : { ok: false };
      const next = got.ok ? (got.answer.successors || [])[0] : null;
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      box.append(el("p", "", next && next.title ? WORDS.effect(next.title) : WORDS.effectNone));
      const go = key("confirm-reopen", WORDS.confirm, "low go");
      go.addEventListener("click", async () => {
        go.disabled = true;
        const out = await app.write("reopen", { node_id: event.node_id });
        go.disabled = false;
        if (!out.ok) return app.notice.problem(out.message);
        if (out.answer.patch) app.applyPatch(lastCtx(), out.answer.patch);
        load();
      });
      box.append(go);
      row.append(box);
    }

    dayField.addEventListener("change", load);
    // The path page appears with the whole path already on it (the key to start the next goal never stands above an empty list).
    if (nextGoal) await load();
    if (view !== region) return;
    app.main.el.before(region);
    if (!nextGoal) await load();
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
  }

  // Session 1 (the setup part `centre`) opens only from the path page's own key, in place of the grid, even when the grid holds many goals.
  let starting = false;
  async function startNext(next) {
    if (starting) return;
    starting = true;
    next.disabled = true;
    const out = await app.write("open_session", { session: "centre" });
    starting = false;
    next.disabled = false;
    if (!out.ok) return app.notice.problem(out.message);
    const shown = document.getElementById("setup") || lastCtx().el || lastCtx().board;
    if (view) view.remove();
    view = null;
    const host = document.createElement("div");
    const board = shown?.isConnected ? shown : null;
    if (board) board.replaceWith(host);
    else app.main.el.before(host);
    const { mountSetup } = await import("/static/js/setup.js");
    mountSetup({ host, day: app.day, notice: app.notice, named: { part: "centre" }, board });
  }

  // The AI doors, by id, so a row can say `through <name>`; read when the screen opens, never at mount.
  async function doors() {
    const out = await read("/api/connections");
    const names = new Map();
    if (out.ok) for (const c of out.answer.connections || []) names.set(c.id, c.name);
    return names;
  }

  app.decorate("panel", (content, node) => {
    const keyOfPanel = content.querySelector('button[data-action="history"]');
    if (!keyOfPanel) return;
    keyOfPanel.addEventListener("click", () => {
      app.sheet.close();
      open({ nodeId: node.node_id, title: node.title });
    });
  });

  document.addEventListener("intendora:menu", (e) => e.detail.item === "history" && open());
  // The confirmation's receipt has a History key too: it says which node, and the same view opens for it as from the node's own panel.
  document.addEventListener("open-history", (e) => {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const id = e.detail && e.detail.node_id;
    if (!id) return;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const square = ((app.day || {}).nodes || []).find((n) => n.node_id === id);
    app.sheet.close();
    open({ nodeId: id, title: e.detail?.title || (square ? square.title : null), nextGoal: !!e.detail?.next_goal });
  });
}
