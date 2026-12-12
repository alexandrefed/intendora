// The Proposals queue: what an AI proposed and still waits for the person, one at a time, oldest first. Each is decided with the person's own reason:
// `Use these words` puts the AI's suggestion in the field, `Confirm` makes the node or the link, `Edit` changes the title, `Reject` turns it down.
// Nothing here is on the grid until it is confirmed. The menu row `Proposals` shows how many wait. The board is never replaced.
import { read, write } from "/static/js/api.js";
import { registerMenuRow } from "/static/js/menu.js";
import { press, sayOnce } from "/static/js/panel.js";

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
  added: "Added to your grid.",
  turnedDown: "Turned down.",
  close: "Close",
  yourWords: "Your reason, in your own words",
  about: "Things your AI suggested. None is on your grid until you keep it, with your reason.",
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
    icon: "lightbulb",
    before: "awaiting",
    count: (header) => header.proposals_waiting || 0,
  });
  let region = null;
  let queue = [];
  let shown = null; // per proposal on show: what the person has typed, the fields it asked for

  async function load() {
    const waiting = await read("/api/proposals?status=waiting");
    if (!waiting.ok) return false;
    const all = [...waiting.answer.proposals];
    const before = (x, y) => (x < y ? -1 : x > y ? 1 : 0); // plain code-point order: the stamps are ISO text
    all.sort((a, b) => before(String(a.created_at), String(b.created_at)) || before(a.id, b.id));
    queue = all;
    return true;
  }

  const titleFor = (p) => p.payload.title;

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
    const hasWords = typeof p.suggested_reason === "string" && p.suggested_reason.trim() !== ""; // a suggestion with no reason shows no empty line and no key that would fill nothing
    if (hasWords) card.append(el("p", "pq-suggested", `${WORDS.suggested} ${p.suggested_reason}`));
    const problem = el("p", "pq-problem");
    problem.setAttribute("role", "status");
    problem.hidden = true;
    const say = (message) => {
      problem.textContent = message;
      problem.hidden = !message;
    };
    const extras = el("div", "pq-extras");
    const label = el("label", "pq-field");
    label.append(el("span", "pq-cap", WORDS.yourWords));
    const reasonField = el("input", "pq-input");
    reasonField.type = "text";
    reasonField.dataset.field = "reason";
    label.append(reasonField);
    card.append(label, extras);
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
      if (body.decision !== "edit") {
        // the page's own notice says what happened, with its Undo when the service gives one
        const undo = out.answer.undo;
        const lead = body.decision === "confirm" ? WORDS.added : WORDS.turnedDown;
        const back = async () => {
          const reversed = await write(undo.operation, { event_id: undo.event_id });
          if (!reversed.ok) return app.notice.problem(reversed.message);
          app.applyPatch(app.main, reversed.answer.patch || {}, true);
          if (await load()) paint();
        };
        if (undo?.event_id) app.notice.recorded(back, "", lead);
      }
      if (await load()) paint();
    };

    const keys = el("div", "pq-keys");
    if (hasWords)
      keys.append(
        key(WORDS.use, "use-these-words", () => {
          reasonField.value = p.suggested_reason || "";
          shown.used = true;
        }),
      );
    keys.append(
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

  // The panel of a square a waiting proposal touches (one made for an empty square under it) offers a row to that proposal.
  app.decorate("panel", async (content, node) => {
    const out = await read("/api/proposals?status=waiting");
    if (!out.ok || !content.isConnected) return;
    const touching = out.answer.proposals.filter(
      (p) => p.payload.parent_id === node.node_id,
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
    const about = sayOnce("proposals", WORDS.about);
    region.append(el("h2", "pltitle", WORDS.title), ...(about ? [about] : []), el("div", "pq-body"));
    const close = key(WORDS.close, "close", () => {
      region.remove();
      region = null;
    });
    region.append(close);
    // before the element that is on the page: during the setup the grid's element is off the page and #setup stands in its place
        const onPage = [document.getElementById("setup"), app.main.el].find((n) => n?.isConnected);
    onPage.before(region);
    paint();
    region.scrollIntoView({ block: "start" });
  }

  document.addEventListener("intendora:menu", (e) => e.detail.item === "proposals" && open());
  document.addEventListener("intendora:menu-close", () => {
    if (region) region.remove();
    region = null;
  }); // one screen at a time
}
