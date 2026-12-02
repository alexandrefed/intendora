// Group some of a full Goal's squares under a new middle Goal: tick two or more, name the Goal, say why it supports the one above, Group.
// Opened by the page event `intendora:group-middle` ({detail: {parent_id}}, sent on `document`), which the full-block choice and the full goal's panel notice send.
// Nothing is written until Group; the write is `group_under`, one step the service can undo.
import { read, write } from "/static/js/api.js";

const WORDS = {
  title: "Group under a new middle Goal",
  intro: "Tick the ones that belong together, then name the new Goal and say why it supports",
  name: "Name of the new Goal",
  why: "Why does it support",
  group: "Group",
  cancel: "Cancel",
  few: "Tick two or more.",
  unreadable: "The goals could not be read. Try again.",
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

// The squares around the parent: its live links that hold a position, in position order, each with the child's title.
export function childrenOf(data, parentId) {
  const titles = data.titles || {};
  return (data.links || [])
    .filter((l) => l.type === "SUPPORTS" && l.to === parentId && !l.ended_at && l.position != null)
    .sort((a, b) => a.position - b.position)
    .map((l) => ({ id: l.from, title: titles[l.from] || l.from, position: l.position }));
}

export function mount(app) {
  document.addEventListener("intendora:group-middle", (event) => {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const parentId = event && event.detail && event.detail.parent_id;
    if (parentId) openScreen(app, parentId);
  });
}

async function openScreen(app, parentId) {
  const out = await read(`/api/node/${encodeURIComponent(parentId)}`);
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  if (!out.ok || !out.answer || !out.answer.links) return app.notice.problem(WORDS.unreadable);
  const data = out.answer;
  const kids = childrenOf(data, parentId);
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const parentTitle = (data.titles && data.titles[parentId]) || (data.node && data.node.title) || "";

  const form = el("section", "gm");
  form.dataset.screen = "group-middle";
  form.dataset.parent = parentId;
  const heading = el("h2", "gm-title", WORDS.title);
  heading.id = "gm-title";
  const intro = el("p", "gm-cap", `${WORDS.intro} ${parentTitle}.`);

  const list = el("div", "gm-list");
  list.setAttribute("role", "group");
  list.setAttribute("aria-label", WORDS.title);
  const boxes = [];
  for (const kid of kids) {
    const row = el("label", "gm-row");
    const box = el("input");
    box.type = "checkbox";
    box.value = kid.id;
    box.dataset.child = kid.id;
    boxes.push(box);
    row.append(box, el("span", "gm-name", kid.title));
    list.append(row);
  }

  const nameLabel = el("label", "gm-field");
  nameLabel.append(el("span", "gm-cap", WORDS.name));
  const name = el("input", "gm-input");
  name.type = "text";
  name.dataset.field = "title";
  nameLabel.append(name);

  const whyLabel = el("label", "gm-field");
  whyLabel.append(el("span", "gm-cap", `${WORDS.why} ${parentTitle}?`));
  const why = el("textarea", "gm-input");
  why.rows = 3;
  why.dataset.field = "reason";
  whyLabel.append(why);

  const hint = el("p", "gm-cap gm-hint", WORDS.few);
  const keys = el("div", "skeys");
  const go = el("button", "skey", WORDS.group);
  go.type = "button";
  go.dataset.action = "group";
  const cancel = el("button", "skey low", WORDS.cancel);
  cancel.type = "button";
  cancel.dataset.action = "cancel";
  keys.append(go, cancel);
  form.append(heading, intro, list, nameLabel, whyLabel, hint, keys);

  const ticked = () => boxes.filter((b) => b.checked).map((b) => b.value);
  const ready = () => ticked().length >= 2 && name.value.trim() !== "" && why.value.trim() !== "";
  const refresh = () => {
    go.disabled = !ready();
    hint.hidden = ticked().length >= 2;
  };
  form.addEventListener("input", refresh);
  form.addEventListener("change", refresh);
  refresh();

  let busy = false;
  go.addEventListener("click", async () => {
    if (busy || !ready()) return;
    busy = true;
    app.notice.clearProblem();
    const sent = await write("group_under", {
      parent_id: parentId,
      child_ids: ticked(),
      title: name.value.trim(),
      reason: why.value.trim(),
    });
    busy = false;
    if (!sent.ok) return app.notice.problem(sent.message); // the screen stays, with what was typed
    app.applyPatch(app.main, sent.answer.patch || {}, true); // the grid a write was made for takes the changed cells too
    app.sheet.close();
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const eventId = sent.answer.undo && sent.answer.undo.event_id;
    if (eventId) {
      app.notice.recorded(async () => {
        const back = await write("reverse_event", { event_id: eventId });
        if (!back.ok) return app.notice.problem(back.message);
        app.applyPatch(app.main, back.answer.patch || {}, true);
      });
    }
  });
  cancel.addEventListener("click", () => app.sheet.close());

  app.sheet.open(form, { labelledby: "gm-title", focusInside: true, snap: "full" });
}
