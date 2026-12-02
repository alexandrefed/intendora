// The Proposals queue: what an AI proposed and still waits for the person, one at a time, oldest first. Each is decided with the person's own reason:
// `Use these words` puts the AI's suggestion in the field, `Confirm` makes the node or the link, `Edit` changes the title, `Reject` turns it down.
// Nothing here is on the grid until it is confirmed. The menu row `Proposals` shows how many wait. The board is never replaced.
import { read, write } from "/static/js/api.js";
import { registerMenuRow } from "/static/js/menu.js";
import { press } from "/static/js/panel.js";

const WORDS = {
  title: "Proposals",
  mark: "Proposed",
  empty: "No proposals are waiting.",
  noReason: "Say why, in your own words, or use the suggested ones.",
  suggested: "Suggested:",
  use: "Use these words",
  confirm: "Confirm",
  edit: "Edit",
  save: "Save",
  reject: "Reject",
  close: "Close",
  yourWords: "Your reason, in your own words",
  depends: "Depends on a rejected proposal",
  waitsFor: "This waits for the related Goals. Choose the Goal it belongs under.",
  chooseGoal: "Choose a Goal",
  unreadable: "The proposals could not be read. Try again.",
};
const MISSING = {
  "a date": { field: "target_date", type: "date", label: "Date" },
  "a test of done": { field: "test_of_done", type: "text", label: "Test of done" },
  "a result": { field: "result", type: "text", label: "Result" },
};
const DRAFT_WORDS = /^This stays a draft until it has (.+)\.$/;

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
  registerMenuRow({
    id: "proposals",
    label: WORDS.title,
    icon: "list-checks",
    before: "awaiting",
    count: (header) => header.proposals_waiting || 0,
  });
  let region = null;
  let queue = [];
  let shown = null; // per proposal on show: what the person has typed, the fields it asked for
  const titleOf = new Map();

  const relatedGoals = () => {
    const cells = (app.day.cells || []).filter((c) => c.node_id && ["4-4", "4-5", "4-6", "5-4", "5-6", "6-4", "6-5", "6-6"].includes(c.cell));
    const byId = new Map((app.day.nodes || []).map((n) => [n.node_id, n]));
    return cells.map((c) => byId.get(c.node_id)).filter((n) => n && n.type === "goal");
  };

  async function load() {
    const [waiting, blocked] = await Promise.all([
      read("/api/proposals?status=waiting"),
      read("/api/proposals?status=depends_on_rejected"),
    ]);
    if (!waiting.ok || !blocked.ok) return false;
    const all = [...waiting.answer.proposals, ...blocked.answer.proposals];
    const before = (x, y) => (x < y ? -1 : x > y ? 1 : 0); // plain code-point order: the stamps are ISO text
    all.sort((a, b) => before(String(a.created_at), String(b.created_at)) || before(a.id, b.id));
    queue = all;
    for (const p of all) if (p.kind === "node") titleOf.set(`proposal:${p.id}`, p.payload.title);
    return true;
  }

  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const nameOf = (ref) => titleOf.get(ref) || (app.main.grid.nodeOf(ref) || {}).title || ref;
  const titleFor = (p) => {
    if (p.kind === "node") return p.payload.title;
    const word = { SUPPORTS: "supports", REQUIRES: "requires", BLOCKS: "blocks" }[p.payload.type] || "joins";
    return `${nameOf(p.payload.from)} ${word} ${nameOf(p.payload.to)}`;
  };

  function paint() {
    if (!region) return;
    const body = region.querySelector(".pq-body");
    body.replaceChildren();
    const p = queue[0];
    if (!p) {
      body.append(el("p", "pq-cap", WORDS.empty));
      return;
    }
    shown = { fields: {}, used: false };
    const card = el("article", "pq-card");
    card.dataset.proposal = p.id;
    card.append(el("p", "pq-mark", WORDS.mark));
    const head = el("div", "pq-head");
    const title = el("h3", "pq-title", titleFor(p));
    head.append(title);
    card.append(head);
    const blocked = p.status === "depends_on_rejected";
    if (blocked) card.append(el("p", "pq-cap", WORDS.depends));
    if (p.suggested_reason) card.append(el("p", "pq-suggested", `${WORDS.suggested} ${p.suggested_reason}`));
    const problem = el("p", "pq-problem");
    problem.setAttribute("role", "status");
    problem.hidden = true;
    const say = (message) => {
      problem.textContent = message;
      problem.hidden = !message;
    };
    const extras = el("div", "pq-extras");
    let chooser = null;
    if (p.waits_for) {
      card.append(el("p", "pq-cap", WORDS.waitsFor));
      chooser = el("select", "pq-input");
      chooser.dataset.field = "parent";
      chooser.setAttribute("aria-label", WORDS.chooseGoal);
      chooser.append(new Option(WORDS.chooseGoal, ""));
      for (const goal of relatedGoals()) chooser.append(new Option(goal.title, goal.node_id));
      card.append(chooser);
    }
    let reasonField = null;
    if (!blocked) {
      const label = el("label", "pq-field");
      label.append(el("span", "pq-cap", WORDS.yourWords));
      reasonField = el("input", "pq-input");
      reasonField.type = "text";
      reasonField.dataset.field = "reason";
      label.append(reasonField);
      card.append(label, extras);
    }
    card.append(problem);

    const decide = async (body, onRefused) => {
      if (busy) return;
      busy = true;
      const out = await write("decide_proposal", { proposal_id: p.id, ...body });
      busy = false;
      if (!out.ok) return onRefused ? onRefused(out.message) : say(out.message);
      app.applyPatch(app.main, out.answer.patch || {}, true);
      // the next one shows at once; what the service now says (a proposal that waited on this one, a changed title) is read after
      if (body.decision === "edit") p.payload = { ...p.payload, ...body.fields };
      else queue = queue.filter((x) => x.id !== p.id);
      paint();
      if (await load()) paint();
      // a pasted node that said what comes after it: the What-comes-next form opens for the node just made, with those words
      const made = out.answer.result?.result_id;
      const words = body.decision === "confirm" && p.kind === "node" && p.payload.successor;
      if (made && words) {
        const detail = { node_id: made, title: p.payload.title, type: p.payload.type, words: String(words) };
        document.dispatchEvent(new CustomEvent("intendora:add-successor", { detail }));
      }
    };

    const keys = el("div", "pq-keys");
    if (!blocked) {
      keys.append(
        key(WORDS.use, "use-these-words", () => {
          reasonField.value = p.suggested_reason || "";
          shown.used = true;
        }),
        key(WORDS.confirm, "confirm", () => {
          const typed = reasonField.value.trim();
          const useSuggested = shown.used && typed === (p.suggested_reason || "").trim();
          if (!typed) return say(WORDS.noReason);
          const body = { decision: "confirm" };
          if (useSuggested) body.use_suggested_reason = true;
          else body.reason = typed;
          const fields = {};
          for (const input of extras.querySelectorAll("[data-field]")) if (input.value.trim()) fields[input.dataset.field] = input.value.trim();
          if (Object.keys(fields).length) body.fields = fields;
          // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
          if (chooser && chooser.value) body.parent_id = chooser.value;
          decide(body, (message) => {
            say(message);
            const asked = DRAFT_WORDS.exec(message);
            const need = asked && MISSING[asked[1]];
            if (need && !extras.querySelector(`[data-field="${need.field}"]`)) {
              const label = el("label", "pq-field");
              label.append(el("span", "pq-cap", need.label));
              const input = el("input", "pq-input");
              input.type = need.type;
              input.dataset.field = need.field;
              label.append(input);
              extras.append(label);
              input.focus({ preventScroll: true });
            }
          });
        }),
      );
      if (p.kind === "node") keys.append(key(WORDS.edit, "edit", () => edit(p, title, keys, say, decide)));
    }
    keys.append(key(WORDS.reject, "reject", () => decide({ decision: "reject" })));
    card.append(keys);
    body.append(card);
  }

  let busy = false;
  function edit(p, title, keys, say, decide) {
    const input = el("input", "pq-input");
    input.type = "text";
    input.value = p.payload.title;
    input.dataset.field = "title";
    input.setAttribute("aria-label", "Title");
    title.replaceWith(input);
    const done = key(WORDS.save, "save", () => {
      const value = input.value.trim();
      if (!value) return say("A title cannot be empty.");
      decide({ decision: "edit", fields: { title: value } });
    });
    keys.replaceChildren(done);
    input.focus({ preventScroll: true });
  }

  // The panel of a square a waiting proposal touches (a link that joins it) offers a row to that proposal.
  app.decorate("panel", async (content, node) => {
    const out = await read("/api/proposals?status=waiting");
    if (!out.ok || !content.isConnected) return;
    const touching = out.answer.proposals.filter(
      (p) => p.kind === "link" && (p.payload.from === node.node_id || p.payload.to === node.node_id),
    );
    if (!touching.length) return;
    const rows = content.querySelector(".rows") || content;
    for (const p of touching) {
      const row = el("button", "row");
      row.type = "button";
      row.dataset.action = "open_proposal";
      row.append(el("span", "", `A proposal is waiting for this square`));
      row.addEventListener("click", () => {
        app.sheet.close();
        open(p.id);
      });
      press(row);
      rows.prepend(row); // first, so it shows in the peek of the sheet on a phone
    }
  });

  async function open(first) {
    if (region) region.remove();
    region = null;
    if (!(await load())) return app.notice.problem(WORDS.unreadable);
    if (first) queue = [...queue.filter((p) => p.id === first), ...queue.filter((p) => p.id !== first)];
    if (region) return;
    region = el("section", "scard pq");
    region.dataset.list = "proposals";
    region.setAttribute("role", "region");
    region.setAttribute("aria-label", WORDS.title);
    region.append(el("h2", "pltitle", WORDS.title), el("div", "pq-body"));
    const close = key(WORDS.close, "close", () => {
      region.remove();
      region = null;
    });
    region.append(close);
    // before the element that is on the page: during the setup the grid's element is off the page and #setup stands in its place
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        const onPage = [document.getElementById("setup"), app.main.el].find((n) => n && n.isConnected);
    onPage.before(region);
    paint();
    region.scrollIntoView({ block: "start" });
  }

  document.addEventListener("intendora:menu", (e) => e.detail.item === "proposals" && open());
}
