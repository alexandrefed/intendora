// Edit a node's fields from its details. The single square gets an `Edit` key; it turns the details into a form
// of the node's own values, `Save` sends ONE `edit_node` holding only what changed, and the answer's patch repaints the squares it
// lists. A refusal or a conflict is shown in the person's own words beside the form, and every typed value stays where it is.
import { read } from "/static/js/api.js";

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

const WORDS = {
  edit: "Edit",
  save: "Save",
  cancel: "Cancel",
  title: "Title",
  test_of_done: "Test of done",
  minimum: "Minimum",
  daily_target: "Daily target",
  when_where: "When and where",
  important: "Important",
  urgent: "Urgent",
  now: "On the server now",
  yours: "What you typed",
};

// The fields each kind of node offers, in the order they show.
const TEXT_FIELDS = {
  Goal: ["title", "test_of_done"],
  Milestone: ["title", "test_of_done"],
  Quest: ["title"],
  Step: ["title"],
  Habit: ["title", "minimum", "daily_target", "when_where"],
};
const LONG = new Set(["test_of_done", "when_where"]);
const HINT = { title: "next", test_of_done: "enter", minimum: "next", daily_target: "next", when_where: "enter" };

export async function mount(app) {
  const lastCtx = () => app.trail[app.trail.length - 1];
  let sending = false;

  const versionOf = (nodeId) => {
    for (let i = app.trail.length - 1; i >= 0; i--) {
      const n = app.trail[i].grid.nodeOf(nodeId);
      if (n) return n.seq;
    }
    return (app.day.nodes || []).find((n) => n.node_id === nodeId)?.seq;
  };

  function decorate(view) {
    if (view.querySelector('[data-action="edit_details"]')) return;
    const nodeId = view.dataset.node;
    const key = el("button", "low edit-key", WORDS.edit);
    key.type = "button";
    key.dataset.action = "edit_details";
    const head = view.querySelector(".who");
    (head || view).after(key);
    key.addEventListener("click", () => openForm(view, key, nodeId));
  }

  async function openForm(view, key, nodeId) {
    if (view.querySelector("[data-edit-form]")) return;
    const got = await read(`/api/node/${encodeURIComponent(nodeId)}`);
    if (!got.ok) return app.notice.problem(got.message);
    const node = got.answer.node;
    const details = view.querySelector(".details");
    const form = el("form", "edit-form");
    form.dataset.editForm = "";
    form.noValidate = true;
    // The alert is in the page only while it has words to say.
    let alert = null;
    const clearAlert = () => {
      if (alert) alert.remove();
      alert = null;
    };
    const showAlert = (text) => {
      clearAlert();
      alert = el("p", "edit-alert", text);
      alert.setAttribute("role", "alert");
      form.prepend(alert);
    };

    const inputs = {};
    const initial = {};
    for (const name of (TEXT_FIELDS[node.type] || ["title"]).filter((n) => n !== "test_of_done" || node.type !== "Goal" || node.role === "centre" || node.lasting === false)) {
      const id = `edit-${nodeId}-${name}`;
      const wrap = el("div", "edit-row");
      const label = el("label", "", WORDS[name]);
      label.htmlFor = id;
      const input = LONG.has(name) ? el("textarea", "pit") : el("input", "pit");
      if (!LONG.has(name)) input.type = "text";
      else input.rows = 3;
      input.id = id;
      input.dataset.field = name;
      input.setAttribute("enterkeyhint", HINT[name] || "next");
      if (name === "daily_target") {
        input.inputMode = "numeric";
        input.setAttribute("pattern", "[0-9]*");
      }
      const value = node[name] === undefined || node[name] === null ? "" : String(node[name]);
      input.value = value;
      initial[name] = value;
      inputs[name] = input;
      wrap.append(label, input);
      form.append(wrap);
    }
    const flags = el("div", "edit-flags");
    for (const name of ["important", "urgent"]) {
      const label = el("label", "edit-flag");
      const box = el("input");
      box.type = "checkbox";
      box.dataset.field = name;
      box.checked = node[name] === true;
      initial[name] = box.checked;
      inputs[name] = box;
      label.append(box, document.createTextNode(` ${WORDS[name]}`));
      flags.append(label);
    }
    form.append(flags);

    const keys = el("div", "edit-keys");
    const save = el("button", "low save-key", WORDS.save);
    save.type = "submit";
    save.dataset.action = "save_details";
    const cancel = el("button", "low", WORDS.cancel);
    cancel.type = "button";
    cancel.dataset.action = "cancel_details";
    keys.append(save, cancel);
    form.append(keys);

    const typed = (name) => {
      const input = inputs[name];
      if (input.type === "checkbox") return input.checked;
      return input.value;
    };
    const changes = () => {
      const out = {};
      for (const name of Object.keys(inputs)) {
        const now = typed(name);
        if (now === initial[name]) continue;
        if (name === "daily_target") {
          const text = String(now).trim();
          out[name] = /^[0-9]+$/.test(text) ? Number(text) : text;
        } else {
          out[name] = now;
        }
      }
      return out;
    };
    const refresh = () => {
      save.disabled = Object.keys(changes()).length === 0 || sending;
    };
    form.addEventListener("input", refresh);
    form.addEventListener("change", refresh);

    let version = versionOf(nodeId);
    const close = () => {
      if (details) form.replaceWith(details);
      else form.remove();
      if (details) details.hidden = false;
      key.hidden = false;
      key.focus({ preventScroll: true });
    };
    cancel.addEventListener("click", close);

    async function conflictWords(fields, message) {
      const ctx = lastCtx();
      const fresh = await read(`/api/node/${encodeURIComponent(nodeId)}`);
      const day = await read(`/api/day${ctx.centre ? `?centre=${encodeURIComponent(ctx.centre)}` : ""}`);
      if (day.ok) {
        const state = (day.answer.nodes || []).find((n) => n.node_id === nodeId);
        if (state) version = state.seq; // a next Save is the person's choice, made knowing what is there
      }
      const lines = [message];
      if (fresh.ok) {
        for (const name of Object.keys(fields)) {
          const was = fresh.answer.node[name];
          lines.push(`${WORDS[name] || name}. ${WORDS.now}: ${was === undefined || was === null ? "" : was}. ${WORDS.yours}: ${fields[name]}.`);
        }
      }
      return lines.join("\n");
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fields = changes();
      if (!Object.keys(fields).length || sending) return;
      sending = true;
      refresh();
      clearAlert();
      const ctx = lastCtx();
      const out = await app.write("edit_node", { node_id: nodeId, version, fields }, ctx.centre);
      sending = false;
      refresh();
      if (!out.ok) {
        return showAlert(out.code === "conflict" ? await conflictWords(fields, out.message) : out.message);
      }
      app.applyPatch(ctx, out.answer.patch);
      const heading = view.querySelector("#square-title");
      if (heading && typeof fields.title === "string") heading.textContent = fields.title; // at once; the read below fills in the rest
      form.remove();
      await ctx.views.openDetails(nodeId);
    });

    key.hidden = true;
    // The details (with the single square's facts, which carry the same `data-field` names as the form) leave the page while the form is open.
    if (details) details.replaceWith(form);
    else view.before(form);
    refresh();
    inputs.title.focus({ preventScroll: true });
  }

  const seen = (node) => {
    if (node.nodeType !== 1) return;
    const views = node.matches('.square-view[data-view="square"]') ? [node] : [...node.querySelectorAll('.square-view[data-view="square"]')];
    for (const view of views) decorate(view);
  };
  new MutationObserver((list) => {
    for (const m of list) for (const n of m.addedNodes) seen(n);
  }).observe(app.shell, { childList: true, subtree: true });
  seen(app.shell);
}
