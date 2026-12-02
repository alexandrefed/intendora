// What comes next after a Milestone or a Goal (follow-up milestones, page half). The panel gets a `What comes next` key; its form adds ONE
// waiting node at the end of the chain (`add_successor`); the details list the whole chain, each one opening on its own details, and a
// waiting one can be changed (`change_successor`, only what changed) or removed (`change_successor` with `remove`, asked first). Every
// write is reversible: the notice's Undo sends one `reverse_event`. The page decides no server rule: the keys follow `offers_*`.
import { read } from "/static/js/api.js";
import { press } from "/static/js/panel.js";

const WORDS = {
  next: "What comes next",
  addKey: "Add what comes next",
  add: "Add",
  title: "Title",
  testOfDone: "Test of done",
  targetDate: "Target date",
  type: "Type",
  needReason: "Say how this helps before you add it.",
  open: "Open",
  nothing: "Nothing yet.",
  comesNext: "Comes next",
  comesAfter: "Comes after",
  change: "Change",
  remove: "Remove",
  save: "Save",
  cancel: "Cancel",
  keepIt: "Keep it",
};
const KINDS = ["Milestone", "Goal"];

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};
const button = (cls, text, action) => {
  const b = el("button", cls, text);
  b.type = "button";
  if (action) b.dataset.action = action;
  press(b);
  return b;
};
// A date written out, from the parts of YYYY-MM-DD (never an ISO string on screen).
const dateWords = (value) => {
  const [y, m, d] = String(value).slice(0, 10).split("-").map(Number);
  if (!y || !m || !d) return String(value);
  return new Date(y, m - 1, d).toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" });
};
const sourceNote = (source) => {
  const s = source || "person";
  if (s === "suggested:system") return "Suggested by Intendora";
  if (s.startsWith("suggested:agent:")) return `Suggested by ${s.slice(16)}`;
  return "";
};

export async function mount(app) {
  const lastCtx = () => app.trail[app.trail.length - 1];
  let uid = 0;

  const alertLine = () => {
    const p = el("p", "followups-alert");
    p.setAttribute("role", "alert");
    p.hidden = true;
    return {
      node: p,
      say(text) {
        p.textContent = text || "";
        p.hidden = !text;
      },
    };
  };
  const field = (label, input, id) => {
    const wrap = el("div", "followups-row");
    const lab = el("label", "", label);
    input.id = id;
    lab.htmlFor = id;
    wrap.append(lab, input);
    return { wrap, lab };
  };
  const textarea = () => {
    const t = el("textarea", "pit");
    t.rows = 3;
    return t;
  };
  const textInput = () => {
    const i = el("input", "pit");
    i.type = "text";
    i.setAttribute("enterkeyhint", "next");
    return i;
  };
  const dateInput = () => {
    const i = el("input", "pit");
    i.type = "date";
    return i;
  };
  // When the details of this node are still on show, read them again (a change was made or undone).
  const reopenIfShown = (ctx, nodeId) => {
    const shown = document.querySelector('[data-view="square"]');
    if (shown && shown.dataset.node === nodeId) ctx.views.openDetails(nodeId);
  };
  const recorded = (ctx, out, again) => {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const first = ((out.answer || {}).events || [])[0];
    if (!first) return;
    app.notice.recorded(async () => {
      const back = await app.write("reverse_event", { event_id: first.id }, ctx.centre);
      if (!back.ok) return app.notice.problem(back.message);
      if (back.answer.patch) app.applyPatch(ctx, back.answer.patch);
      reopenIfShown(ctx, again);
    });
  };

  // ---------------------------------------------------------------- the add form (a full-height sheet)
  function openAdd(node, from, firstTitle = "") {
    const ctx = lastCtx();
    const nodeId = node.node_id;
    const id = ++uid;
    const root = el("div", "panel followups-form");
    root.dataset.snap = "full";
    const who = el("div", "who");
    const words = el("div");
    const h = el("h3", "", WORDS.next);
    h.id = `followups-title-${id}`;
    const after = el("p", "", `After ${node.title}`);
    words.append(h, after);
    who.append(words);
    root.append(who);

    const state = { type: null, parent: null, sending: false };
    const typeBox = el("div", "followups-row");
    const tiles = el("div", "stiles");
    tiles.setAttribute("role", "group");
    tiles.setAttribute("aria-label", WORDS.type);
    typeBox.append(tiles);

    const title = textInput();
    title.value = firstTitle;
    const titleRow = field(WORDS.title, title, `followups-name-${id}`);
    const done = textarea();
    const doneRow = field(WORDS.testOfDone, done, `followups-done-${id}`);
    const date = dateInput();
    const dateRow = field(WORDS.targetDate, date, `followups-date-${id}`);
    const reason = textarea();
    const reasonRow = field("Why does this come next?", reason, `followups-reason-${id}`);
    const say = alertLine();
    const keys = el("div", "skeys");
    const save = button("skey primary", WORDS.add, "add_successor_save");
    keys.append(save);

    const own = node.type === "goal" ? "Goal" : "Milestone"; // the node's own type, by default
    const setType = (type) => {
      state.type = type;
      for (const t of tiles.children) t.setAttribute("aria-pressed", String(t.textContent === type));
      dateRow.wrap.remove(); // a Goal has no date: the field is not in the form at all
      if (type === "Milestone") reasonRow.wrap.before(dateRow.wrap);
    };
    for (const kind of KINDS) {
      const tile = button("stile", kind);
      tile.setAttribute("aria-pressed", "false");
      tile.addEventListener("click", () => setType(kind));
      tiles.append(tile);
    }
    root.append(typeBox, titleRow.wrap, doneRow.wrap, reasonRow.wrap, say.node, keys);
    setType(own);

    // The node's own read says where the chain ends and who the reason is for; the form is usable at once and the labels fill in.
    const answered = read(`/api/node/${encodeURIComponent(nodeId)}`).then((got) => {
      if (!got.ok) return say.say(got.message);
      const data = got.answer;
      const chain = data.chain || [];
      if (chain.length) after.textContent = `After ${chain[chain.length - 1].title}`;
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      if (data.chain_parent && data.chain_parent.title) {
        reasonRow.lab.textContent = `How does this help ${data.chain_parent.title}?`;
      }
      state.parent = data.chain_parent || null;
    });

    save.addEventListener("click", async () => {
      if (state.sending) return;
      say.say("");
      if (!reason.value.trim()) return say.say(WORDS.needReason);
      state.sending = true;
      await answered;
      const fields = {};
      if (done.value.trim()) fields.test_of_done = done.value.trim();
      if (state.type === "Milestone" && date.value) fields.target_date = date.value;
      const body = { node_id: nodeId, title: title.value.trim(), reason: reason.value.trim() };
      if (Object.keys(fields).length) body.fields = fields;
      if (state.type !== own) body.type = state.type;
      const out = await app.write("add_successor", body, ctx.centre);
      state.sending = false;
      if (!out.ok) return say.say(out.message);
      if (out.answer.patch) app.applyPatch(ctx, out.answer.patch);
      app.sheet.close();
      recorded(ctx, out, nodeId);
      ctx.views.openDetails(nodeId);
    });

    app.sheet.open(root, { labelledby: h.id, from, snap: "full" });
  }

  // ---------------------------------------------------------------- the panel's key
  // The key itself comes from the server's list of actions (the panel draws `What comes next` where the day offers `add_successor`); this
  // only says what pressing it does.
  app.decorate("panel", (content, node) => {
    const key = content.querySelector('.rows button[data-action="add_successor"]');
    if (key) key.addEventListener("click", () => openAdd(node, key));
  });

  // The Proposals queue asks for this form once a confirmed pasted node carried a successor: the node just made, the words as the title.
  document.addEventListener("intendora:add-successor", (event) => {
    const { node_id, title, type, words } = event.detail;
    openAdd({ node_id, title, type: String(type).toLowerCase() }, document.activeElement, words);
  });

  // ---------------------------------------------------------------- the details
  const chainItem = (item) => {
    const li = el("li", "followups-item");
    li.append(el("strong", "", item.title));
    if (item.target_date) li.append(el("p", "followups-by", `By ${dateWords(item.target_date)}`));
    if (item.placement_reason) {
      const box = el("div", "reason");
      box.dataset.reason = "";
      box.append(el("p", "", item.placement_reason));
      const note = sourceNote(item.placement_reason_source);
      if (note) box.append(el("p", "source", note));
      app.decorated("reason", box, {
        link_id: null,
        node_id: item.id,
        reason: item.placement_reason,
        source: item.placement_reason_source || "person",
      });
      li.append(box);
    }
    li.append(openKey(item.id, item.title));
    return li;
  };
  const openKey = (id, title) => {
    const b = button("low followups-open", WORDS.open, "open_chain_item");
    b.dataset.node = id;
    b.setAttribute("aria-label", `Open ${title}`);
    b.addEventListener("click", () => lastCtx().views.openDetails(id));
    return b;
  };
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const sectionOf = (body, heading) => [...body.querySelectorAll(":scope > section")].find((s) => (s.querySelector("h3") || {}).textContent === heading);

  app.decorate("details", (view, data) => {
    const n = data.node || {};
    if ((n.type !== "Goal" && n.type !== "Milestone") || !Array.isArray(data.chain)) return;
    const body = view.querySelector(".details");
    if (!body) return;
    const nodeId = n.id;
    const titles = data.titles || {};
    const makeSection = (heading) => {
      const s = el("section");
      s.append(el("h3", "", heading));
      return s;
    };

    // Comes after (a waiting one only)
    if (data.offers_change_successor && n.predecessor_id) {
      const s = makeSection(WORDS.comesAfter);
      const li = el("li", "followups-item");
      li.append(el("strong", "", titles[n.predecessor_id] || n.predecessor_id), openKey(n.predecessor_id, titles[n.predecessor_id] || n.predecessor_id));
      const ul = el("ul");
      ul.append(li);
      s.append(ul);
      body.prepend(s);
    }

    // Comes next: the whole chain
    const old = sectionOf(body, WORDS.comesNext);
    if (data.chain.length || data.offers_add_successor || old) {
      const s = makeSection(WORDS.comesNext);
      if (data.chain.length) {
        const ul = el("ul");
        for (const item of data.chain) ul.append(chainItem(item));
        s.append(ul);
      } else {
        s.append(el("p", "", WORDS.nothing));
      }
      if (data.offers_add_successor) {
        const add = button("low followups-add", WORDS.addKey, "add_successor");
        add.addEventListener("click", () => openAdd({ node_id: nodeId, title: n.title, type: n.type.toLowerCase() }, add));
        s.append(add);
      }
      if (old) old.replaceWith(s);
      else {
        const waiting = sectionOf(body, "Waiting for a position");
        if (waiting) waiting.before(s);
        else body.append(s);
      }
    }

    if (data.offers_change_successor) appendWaitingKeys(view, body, data);
  });

  // ---------------------------------------------------------------- Change and Remove, for a waiting one
  function appendWaitingKeys(view, body, data) {
    const n = data.node;
    const nodeId = n.id;
    const keys = el("div", "followups-keys");
    const change = button("low", WORDS.change, "change_successor");
    const remove = button("low", WORDS.remove, "remove_successor");
    keys.append(change, remove);
    body.append(keys);

    // Remove: the question first
    remove.addEventListener("click", () => {
      const ask = el("div", "followups-ask");
      ask.append(el("p", "", `Remove ${n.title}? What comes after it moves up.`));
      const say = alertLine();
      const yes = button("low", WORDS.remove, "remove_successor_yes");
      const no = button("low", WORDS.keepIt, "remove_successor_no");
      const row = el("div", "followups-keys");
      row.append(yes, no);
      ask.append(say.node, row);
      keys.hidden = true;
      keys.after(ask);
      no.addEventListener("click", () => {
        ask.remove();
        keys.hidden = false;
      });
      let sending = false;
      yes.addEventListener("click", async () => {
        if (sending) return;
        sending = true;
        say.say("");
        const ctx = lastCtx();
        const out = await app.write("change_successor", { node_id: nodeId, remove: true }, ctx.centre);
        sending = false;
        if (!out.ok) return say.say(out.message);
        if (out.answer.patch) app.applyPatch(ctx, out.answer.patch);
        recorded(ctx, out, n.predecessor_id);
        ctx.views.openDetails(n.predecessor_id);
      });
    });

    // Change: a form in place of the details, one write with only what changed
    change.addEventListener("click", () => {
      if (view.querySelector("[data-followups-form]")) return;
      const id = ++uid;
      const form = el("form", "followups-form-inline");
      form.dataset.followupsForm = "";
      form.noValidate = true;
      const inputs = {};
      const initial = {};
      const add = (name, label, input, value) => {
        const row = field(label, input, `followups-${id}-${name}`);
        input.value = value;
        initial[name] = value;
        inputs[name] = input;
        form.append(row.wrap);
        return row;
      };
      add("title", WORDS.title, textInput(), n.title || "");
      add("test_of_done", WORDS.testOfDone, textarea(), n.test_of_done || "");
      if (n.type === "Milestone") add("target_date", WORDS.targetDate, dateInput(), n.target_date ? String(n.target_date).slice(0, 10) : "");
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      const parent = data.chain_parent && data.chain_parent.title;
      add("reason", parent ? `How does this help ${parent}?` : "Why does this come next?", textarea(), n.placement_reason || "");
      const say = alertLine();
      const row = el("div", "followups-keys");
      const save = button("low", WORDS.save, "save_successor");
      save.type = "submit";
      const cancel = button("low", WORDS.cancel, "cancel_successor");
      row.append(save, cancel);
      form.append(say.node, row);

      const changes = () => {
        const fields = {};
        let reason;
        for (const [name, input] of Object.entries(inputs)) {
          if (input.value === initial[name]) continue;
          if (name === "reason") reason = input.value.trim();
          else fields[name] = input.value;
        }
        return { fields, reason };
      };
      const refresh = () => {
        const c = changes();
        save.disabled = !Object.keys(c.fields).length && c.reason === undefined;
      };
      form.addEventListener("input", refresh);
      form.addEventListener("change", refresh);
      const details = body;
      cancel.addEventListener("click", () => {
        form.replaceWith(details);
      });
      let sending = false;
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        const c = changes();
        if (sending || (!Object.keys(c.fields).length && c.reason === undefined)) return;
        sending = true;
        say.say("");
        const ctx = lastCtx();
        const sent = { node_id: nodeId };
        if (Object.keys(c.fields).length) sent.fields = c.fields;
        if (c.reason !== undefined) sent.reason = c.reason;
        const out = await app.write("change_successor", sent, ctx.centre);
        sending = false;
        if (!out.ok) return say.say(out.message);
        if (out.answer.patch) app.applyPatch(ctx, out.answer.patch);
        recorded(ctx, out, nodeId);
        ctx.views.openDetails(nodeId);
      });
      details.replaceWith(form);
      refresh();
      inputs.title.focus({ preventScroll: true });
    });
  }
}
