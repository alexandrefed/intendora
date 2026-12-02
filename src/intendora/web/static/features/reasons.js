// A reason that is not yet the person's: beside it `Use these words` (a suggested or carried reason only) and `Edit`.
// `Use these words` keeps the words as they stand (keep_reason); `Edit` shows the words in a field and `Save` writes them as the person's own
// (edit_link). A refusal shows the server's own words beside the reason and changes nothing. The keys are added to every `[data-reason]` the
// single square builds, through the page's one extension point `app.decorate("reason", fn)`, which hands over the row and its data.
import { write } from "/static/js/api.js";

const WORDS = { use: "Use these words", edit: "Edit", save: "Save", label: "Your reason" };

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

const keepable = (source) => source.startsWith("suggested:") || source.startsWith("carried:");

function offer(box, info) {
  const source = info.source || "person";
  if (source === "person") return;
  const words = box.querySelector("p:not(.source)");
  const keys = el("div", "reason-keys");
  // The refusal line is a status, not an alert: the single square's own `[role="alert"]` is the edit form's, and a second one would be ambiguous.
  const alert = el("p", "reason-alert");
  alert.setAttribute("role", "status");
  alert.hidden = true;
  let busy = false;

  const key = (action, label, onTap) => {
    const b = el("button", "reason-key low", label);
    b.type = "button";
    b.dataset.action = action;
    b.addEventListener("click", async () => {
      if (busy) return;
      busy = true;
      alert.hidden = true;
      try {
        await onTap();
      } finally {
        busy = false;
      }
    });
    return b;
  };
  const refuse = (message) => {
    alert.textContent = message;
    alert.hidden = false;
  };
  const settle = (text) => {
    // The words are the person's now: no source note, no keys.
    if (text !== undefined) words.textContent = text;
    const note = box.querySelector(".source");
    if (note) note.remove();
    keys.remove();
    const field = box.querySelector('[data-field="reason"]');
    if (field) field.remove();
    words.hidden = false;
  };

  if (keepable(source)) {
    keys.append(
      key("keep_reason", WORDS.use, async () => {
        const body = info.link_id ? { link_id: info.link_id } : { node_id: info.node_id };
        const result = await write("keep_reason", body);
        if (!result.ok) return refuse(result.message);
        settle();
      }),
    );
  }
  if (info.link_id) {
    let field = null;
    let save = null;
    const edit = key("edit_reason", WORDS.edit, async () => {
      if (field) return field.focus();
      field = el("textarea", "reason-field");
      field.dataset.field = "reason";
      field.rows = 3;
      field.value = words.textContent;
      field.setAttribute("aria-label", WORDS.label);
      field.autocomplete = "off";
      words.hidden = true;
      words.after(field);
      save = key("save_reason", WORDS.save, async () => {
        const result = await write("edit_link", { link_id: info.link_id, reason: field.value });
        if (!result.ok) return refuse(result.message);
        settle(field.value);
      });
      keys.append(save);
      field.focus();
    });
    keys.append(edit);
  }
  box.append(keys, alert);
}

export function mount(app) {
  app.decorate("reason", offer);
}
