// What his agent did, and what he does about it (Story 8.1): in a square's panel while its agent work waits, and in the list the menu's
// `Awaiting your acknowledgement` opens. Acknowledge or Reopen sends one `acknowledge` (the agent's done and the outcome); Review evidence only
// shows the evidence the agent gave. The agent's name, its evidence and whether its AI was disconnected come from the service's own lists.
// biome-ignore lint/correctness/noUnusedImports: existing finding, ratchet of 30 Nov
import { read, write } from "/static/js/api.js";

const WORDS = {
  waiting: "Awaiting your acknowledgement",
  acknowledge: "Acknowledge",
  reopen: "Reopen",
  review: "Review evidence",
  noEvidence: "No evidence was given.",
  none: "Nothing is waiting for you.",
  back: "Back",
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

export async function mount(app) {
  let work = new Map(); // event id -> {event_id, node_id, title, agent, evidence}
  let aIs = new Map(); // an agent's name (the slug) -> its connection {name, revoked_at}

  async function refresh() {
    const [listed, linked] = await Promise.all([read("/api/agent_work"), read("/api/connections")]);
    if (listed.ok) work = new Map((listed.answer.items || []).map((i) => [i.event_id, i]));
    if (linked.ok) aIs = new Map((linked.answer.connections || []).map((c) => [c.slug, c]));
  }
  // The page makes no data call at load: the lists are read now only when the day says work waits, so the panel can name the agent at once.
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (((app.day && app.day.header) || {}).agent_work_waiting > 0) await refresh();

  const last = () => app.trail[app.trail.length - 1];
  // Who did it: `Done by <agent>`, and for an AI's work `, from <AI name>, disconnected` once its connection was disconnected.
  const byWords = (item) => {
    const link = aIs.get(item.agent);
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const from = link && link.revoked_at ? `, from ${link.name}, disconnected` : "";
    return `Done by ${link ? link.name : item.agent}${from}`;
  };

  const act = async (item, outcome, after) => {
    app.notice.clearProblem();
    const out = await app.write("acknowledge", { event_id: item.event_id, outcome });
    if (!out.ok) return app.notice.problem(out.message);
    work.delete(item.event_id);
    app.applyPatch(last(), out.answer.patch);
    after();
  };

  const key = (action, label, onTap, primary) => {
    const b = el("button", primary ? "ack-key primary" : "ack-key", label);
    b.type = "button";
    b.dataset.action = action;
    b.addEventListener("click", onTap);
    return b;
  };

  // ---------------------------------------------------------------- the square's panel
  app.decorate("panel", (content, node) => {  // `content` is the panel, `node` the square's state
    if (!node.waiting_ack || !node.ack_event_id) return;
    content.dataset.snap = "full"; // the three keys are on screen at 390, not below the sheet's peek
    const item = work.get(node.ack_event_id) || { event_id: node.ack_event_id, node_id: node.node_id, title: node.title, agent: "an agent", evidence: null };
    const block = el("div", "ack-block");
    const said = el("p", "ack-said", `${byWords(item)}. ${WORDS.waiting}.`);
    const evidence = el("p", "ack-evidence", item.evidence || WORDS.noEvidence);
    evidence.dataset.evidence = "";
    evidence.hidden = true;
    const keys = el("div", "ack-keys");
    keys.append(
      key("acknowledge", WORDS.acknowledge, () => act(item, "accept", () => app.sheet.close()), true),
      key("review_evidence", WORDS.review, () => (evidence.hidden = !evidence.hidden)),
      key("reopen", WORDS.reopen, () => act(item, "reopen", () => app.sheet.close())),
    );
    block.append(said, keys, evidence);
    const who = content.querySelector(".who");
    who.after(block);
    if (!work.has(node.ack_event_id)) {
      // Work the page has not heard of yet: read the lists again and say it properly.
      refresh().then(() => {
        const found = work.get(node.ack_event_id);
        if (!found) return;
        said.textContent = `${byWords(found)}. ${WORDS.waiting}.`;
        evidence.textContent = found.evidence || WORDS.noEvidence;
        Object.assign(item, found);
      });
    }
  });

  // ---------------------------------------------------------------- the list from the menu
  let list = null;
  let away = null;

  function leave() {
    if (!list) return;
    list.replaceWith(away);
    list = null;
    away = null;
    const menu = document.getElementById("menu-button");
    if (menu) menu.focus({ preventScroll: true });
  }

  const empty = () => el("p", "ack-empty", WORDS.none);

  const rowOf = (item, body) => {
    const row = el("div", "ack-row");
    row.dataset.ackEvent = item.event_id;
    const text = el("div", "ack-text");
    text.append(el("strong", "", item.title), el("span", "", byWords(item)), el("span", "ack-evidence-text", item.evidence || WORDS.noEvidence));
    const done = () => {
      row.remove();
      if (!body.querySelector("[data-ack-event]")) body.append(empty());
    };
    const keys = el("div", "ack-keys");
    keys.append(key("acknowledge", WORDS.acknowledge, () => act(item, "accept", done), true), key("reopen", WORDS.reopen, () => act(item, "reopen", done)));
    row.append(text, keys);
    return row;
  };

  async function open() {
    if (list) return;
    await refresh();
    if (list) return;
    away = last().el;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (!away || !away.isConnected) return;
    list = el("section", "ack-list");
    list.dataset.list = "awaiting";
    list.setAttribute("role", "region");
    list.setAttribute("aria-labelledby", "ack-list-title");
    const title = el("h2", "ack-title", WORDS.waiting);
    title.id = "ack-list-title";
    title.tabIndex = -1;
    const body = el("div", "ack-rows");
    const items = [...work.values()];
    if (items.length) body.append(...items.map((i) => rowOf(i, body)));
    else body.append(empty());
    list.append(title, body, key("back", WORDS.back, leave));
    away.replaceWith(list);
    title.focus({ preventScroll: true });
  }

  document.addEventListener("intendora:menu", (e) => e.detail.item === "awaiting" && open());
}
