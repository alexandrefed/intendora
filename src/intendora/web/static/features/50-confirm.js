// The confirmation sheet: "Is this true now?" asked against the test of done, with the evidence beside it.
// It lives on the page's one sheet (sheet.js) and takes the panel's place when `Confirm achieved` is chosen. Opening it, using
// the carried words, typing in the edit field and choosing `Reached another way` write nothing; only `Yes, achieved` and the
// archive-or-keep choice send `confirm_achieved`, and the squares are painted again only after its answer says ok.
import { read, write } from "/static/js/api.js";
import { paintSquare, readTheme } from "/static/js/square.js";
import { ICONS, VIEWBOX } from "/static/js/icons.js";

const TYPE_WORD = { habit: "Habit", step: "Step", quest: "Quest", milestone: "Milestone", goal: "Goal" };

function make(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "text") node.textContent = value;
    else if (key === "data") for (const [k, v] of Object.entries(value)) node.dataset[k] = v;
    else if (key === "class") node.className = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

const written = (text) => (typeof text === "string" && text.trim() ? text : null);

function dateWord(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
  if (!m) return "";
  return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function press(btn) {
  const on = () => btn.classList.add("down");
  const off = () => btn.classList.remove("down");
  btn.addEventListener("pointerdown", on);
  for (const type of ["pointerup", "pointercancel", "pointerleave", "blur"]) btn.addEventListener(type, off);
  return btn;
}

const section = (name, label) => {
  const box = make("section", { class: "cs", data: { section: name } });
  box.append(make("h4", { text: label }));
  return box;
};

function list(items) {
  const ul = make("ul", { class: "cs-list" });
  for (const item of items) ul.append(item);
  return ul;
}

const plainItem = (title) => make("li", {}, make("span", { text: title }));

function evidenceItem(e) {
  const li = make("li");
  const safe = typeof e.evidence === "string" && /^https?:\/\//i.test(e.evidence.trim());
  if (e.kind === "agent_work" && safe) {
    li.append(make("a", { href: e.evidence.trim(), target: "_blank", rel: "noopener noreferrer", text: e.title }));
    li.append(make("span", { class: "meta", text: "Agent work, acknowledged" }));
  } else if (e.kind === "agent_work") {
    li.append(make("span", { text: e.title }), make("span", { class: "meta", text: "Agent work, acknowledged" }));
  } else if (e.kind === "habit_record") {
    li.append(make("span", { text: e.title }), make("span", { class: "meta", text: e.date ? `Habit record, ${dateWord(e.date)}` : "Habit record" }));
  } else {
    li.append(make("span", { text: e.title }));
    if (e.date) li.append(make("span", { class: "meta", text: `Achieved ${dateWord(e.date)}` }));
  }
  return li;
}

// The achieved look of one square: the node's own face, brightened by the stylesheet, a check and the date.
function achievedSquare(node, achievedOn) {
  const sq = make("div", { class: "receipt-sq" });
  const shown = { ...node, state: "achieved", ready: false, suggested_next: false, waiting_ack: false };
  paintSquare(sq, shown, readTheme(), false);
  sq.classList.add("receipt-sq");
  sq.dataset.node = node.node_id;
  sq.dataset.state = "achieved";
  for (const old of sq.querySelectorAll(".mk")) old.remove();
  if (node.type === "milestone") {
    sq.style.setProperty("--h", "0px");
    sq.style.setProperty("--wall", "0 0 0 transparent");
  }
  const check = make("span", { class: "mk mk-check", data: { mark: "check" }, "aria-hidden": "true" });
  check.innerHTML = `<svg viewBox="${VIEWBOX}" aria-hidden="true">${ICONS.check}</svg>`;
  const when = make("span", { class: "when", text: dateWord(achievedOn) });
  sq.append(check, when);
  sq.setAttribute("aria-label", `${node.title}, ${TYPE_WORD[node.type] || node.type}, Achieved`);
  return sq;
}

const UNDO_WINDOW_MS = 10_000; // the same window as the plain notice's Undo

const PAUSE_WORDS = {
  minute: "Take a minute with it.",
  went_well: "What went well?",
  differently: "What would you do differently next time?",
  done: "Done",
};

function mountConfirm({ sheet, context, apply, notice }) {
  let ticket = 0; // a newer open (or a close) makes an older read's answer stale
  // The pause of the receipt on show: what is typed is kept by Done, Escape, a closing sheet or the History key, and never by Undo.
  // `centre`: the reached node is the centre goal, whose path page follows the pause. `settled` resolves once the one write is answered.
  let pause = null;

  // Sends the typed lines as one `save_pause` when there are any (nothing at all when both are empty), once; resolves when it is answered.
  function savePause() {
    const held = pause;
    if (!held || held.sent) return held ? held.settled : Promise.resolve();
    held.sent = true;
    const body = { node_id: held.nodeId };
    const wentWell = held.wentWell.value.trim();
    const differently = held.differently.value.trim();
    if (wentWell) body.went_well = wentWell;
    if (differently) body.differently = differently;
    if (!wentWell && !differently) {
      held.settled = Promise.resolve();
      return held.settled;
    }
    held.settled = write("save_pause", body, held.centreOfGrid).then((out) => {
      if (!out.ok) notice.problem(out.message);
    });
    return held.settled;
  }

  function closed() {
    ticket++;
    const held = pause;
    if (!held) return;
    const done = savePause();
    pause = null;
    // The centre goal's whole path follows the pause, unless the History key already opened it.
    // It waits until the sheet has left the screen, so the page shows one thing at a time.
    if (held.centre && !held.pathOpened) {
      afterSheet = () => done.then(() => document.dispatchEvent(pathEvent(held.nodeId, held.title)));
      leftScreen();
    }
  }

  let afterSheet = null; // what follows the closed sheet, once it is also off the screen
  let sheetGone = false;
  function leftScreen() {
    if (!sheetGone || !afterSheet) return;
    const run = afterSheet;
    afterSheet = null;
    run();
  }

  const pathEvent = (nodeId, title) =>
    new CustomEvent("open-history", { bubbles: true, detail: { node_id: nodeId, title, next_goal: true } });

  function build(node, answer, ctx) {
    const nodeOf = ctx.grid.nodeOf;
    const mine = ++ticket;
    const root = make("div", { class: "confirm" });
    const title = make("h3", { id: "confirm-title", tabindex: "-1", text: node.title });
    root.append(make("div", { class: "who", data: { section: "title" } }, make("div", {}, title, make("p", { text: TYPE_WORD[node.type.toLowerCase()] || node.type }))));

    const test = section("test-of-done", "Test of done");
    test.append(make("p", { text: node.test_of_done || "" }));
    root.append(test);
    if (written(node.floor)) {
      const s = section("floor", "Floor");
      s.append(make("p", { text: node.floor }));
      root.append(s);
    }
    if (written(node.stretch)) {
      const s = section("stretch", "Stretch");
      s.append(make("p", { text: node.stretch }));
      root.append(s);
    }
    const lists = [
      ["evidence", "Evidence", (answer.evidence || []).map(evidenceItem)],
      ["open-work", "Still open", (answer.open_work || []).map((w) => plainItem(w.title))],
      ["agent-work", "Waiting for your acknowledgement", (answer.awaiting_acknowledgement || []).map((w) => plainItem(w.title))],
      ["what-stays", "What stays", (answer.what_stays || []).map((w) => plainItem(w.title))],
    ];
    for (const [name, label, items] of lists) {
      if (!items.length) continue;
      const s = section(name, label);
      s.append(list(items));
      root.append(s);
    }

    // A successor whose reason is carried: shown with where it comes from, and the two ways to make the words the person's.
    const successor = answer.successor;
    let field = null;
    let chosen = false;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (successor && successor.carried_from && written(successor.reason)) {
      const s = section("successor", `Next in its place: ${successor.title}`);
      s.append(make("p", { class: "meta", text: `Carried from ${successor.carried_from.title}` }));
      field = make("textarea", {
        data: { field: "successor-reason" },
        rows: "3",
        "aria-label": `Reason for ${successor.title}`,
      });
      field.value = successor.reason;
      const use = press(make("button", { type: "button", class: "row", data: { key: "low" } }, make("span", { text: "Use these words" })));
      use.addEventListener("click", () => {
        chosen = true;
        use.setAttribute("aria-pressed", "true");
      });
      s.append(field, use);
      root.append(s);
    }
    const reasonToSend = () => {
      if (!field) return null;
      const words = field.value.trim();
      if (!words) return null;
      return chosen || words !== successor.reason.trim() ? words : null;
    };

    const question = make("p", { class: "ask", text: "Is this true now?" });
    const refusal = make("p", { class: "refusal", data: { part: "refusal" } });
    const yes = press(make("button", { type: "button", class: "done", data: { key: "primary" }, text: "Yes, achieved" }));
    const notYet = press(make("button", { type: "button", class: "row", data: { key: "low" } }, make("span", { text: "Not yet" })));
    const other = press(make("button", { type: "button", class: "row", data: { key: "low" } }, make("span", { text: "Reached another way" })));
    const lows = make("div", { class: "rows" }, notYet, other);
    const keys = make("div", { class: "keys", data: { part: "keys" } }, question, refusal, yes, lows);
    root.append(keys);

    let busy = false;
    const refuse = (message) => {
      refusal.setAttribute("role", "alert");
      refusal.textContent = message;
    };
    const send = async (body) => {
      if (busy) return;
      busy = true;
      refusal.removeAttribute("role");
      refusal.textContent = "";
      const out = await write("confirm_achieved", body, ctx.centre);
      busy = false;
      if (!out.ok) return refuse(out.message);
      const before = nodeOf(node.id) ? { ...nodeOf(node.id) } : null;
      apply(ctx, out.answer.patch || {}, true);
      if (mine !== ticket) return; // the sheet was closed meanwhile; the squares are right and nothing else is owed
      receipt(root, node, before, out.answer, successor, ctx, mine);
    };

    yes.addEventListener("click", () => {
      const body = { node_id: node.id, outcome: "yes" };
      const words = reasonToSend();
      if (words) body.reason = words;
      send(body);
    });
    notYet.addEventListener("click", () => sheet.close());
    other.addEventListener("click", () => {
      const open = answer.open_work || [];
      if (!open.length) {
        const body = { node_id: node.id, outcome: "another_way" };
        const words = reasonToSend();
        if (words) body.reason = words;
        send(body);
        return;
      }
      const ask = make("div", { class: "ask-way", data: { part: "another-way" } });
      ask.append(make("p", { class: "ask", text: "What happens to the work still open?" }));
      ask.append(list(open.map((w) => plainItem(w.title))));
      const choose = (open_children) => () => {
        const body = { node_id: node.id, outcome: "another_way", open_children };
        const words = reasonToSend();
        if (words) body.reason = words;
        send(body);
      };
      const archive = press(make("button", { type: "button", class: "row", data: { choice: "archive", key: "low" } }, make("span", { text: "Archive it" })));
      const keep = press(make("button", { type: "button", class: "row", data: { choice: "keep", key: "low" } }, make("span", { text: "Keep it" })));
      const back = press(make("button", { type: "button", class: "row", data: { key: "low" } }, make("span", { text: "Back" })));
      archive.addEventListener("click", choose("archive"));
      keep.addEventListener("click", choose("keep"));
      back.addEventListener("click", () => {
        ask.replaceWith(keys);
        yes.focus({ preventScroll: true });
      });
      ask.append(make("div", { class: "rows" }, archive, keep, back));
      keys.replaceWith(ask);
      archive.focus({ preventScroll: true });
    });
    return { root, title, mine };
  }

  function receipt(root, node, before, answer, successor, ctx, mine) {
    const achieved = (answer.events || []).find((e) => e.kind === "achieved");
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const on = (achieved && achieved.day) || answer.day || "";
    const painted = before || { node_id: node.id, title: node.title, type: node.type.toLowerCase() };
    const heading = make("h3", { id: "confirm-title", tabindex: "-1", text: "Achieved" });
    const box = make("div", { class: "receipt", data: { part: "receipt" } });
    box.append(
      achievedSquare(painted, on),
      make("div", { class: "receipt-words" }, heading, make("p", { class: "meta" }, make("span", { text: node.title }), make("time", { text: ` ${dateWord(on)}`, datetime: on }))),
    );
    if (successor) {
      box.append(make("p", { class: "successor", data: { part: "successor" }, text: `In its place: ${successor.title}` }));
    }
    const history = press(make("button", { type: "button", class: "row", data: { action: "history" } }, make("span", { text: "History" })));
    const centre = node.type.toLowerCase() === "goal" && node.centre === true;
    history.addEventListener("click", async () => {
      const held = pause;
      if (held) held.pathOpened = true;
      await savePause(); // the lines are kept before the list is read, so it shows them
      history.dispatchEvent(
        centre ? pathEvent(node.id, node.title) : new CustomEvent("open-history", { bubbles: true, detail: { node_id: node.id } }),
      );
    });
    const undo = press(make("button", { type: "button", class: "row", data: { action: "undo" } }, make("span", { text: "Undo" })));
    const word = make("p", { class: "meta", data: { part: "undo-state" } });
    let live = true;
    let sending = false;
    const timer = setTimeout(() => {
      if (!live) return;
      live = false;
      undo.disabled = true;
      undo.setAttribute("aria-disabled", "true");
      word.textContent = "This can no longer be undone here.";
    }, UNDO_WINDOW_MS);
    undo.addEventListener("click", async () => {
      if (!live || sending) return;
      sending = true;
      word.removeAttribute("role");
      word.textContent = "";
      const out = await write("reopen", { node_id: node.id }, ctx.centre);
      sending = false;
      if (!out.ok) {
        word.setAttribute("role", "alert");
        word.textContent = out.message;
        return;
      }
      live = false;
      clearTimeout(timer);
      pause = null; // the node is open again: a minute with it is not owed
      apply(ctx, out.answer.patch || {}, true);
      if (mine === ticket) sheet.close();
    });
    box.append(make("div", { class: "rows" }, history, undo), word);

    // The quiet pause: a minute, two optional lines and one key. Nothing is sent for lines nobody wrote.
    const lines = (name) => {
      const label = make("label", { for: `pause-${name}`, text: PAUSE_WORDS[name] });
      const field = make("textarea", { id: `pause-${name}`, rows: "3", data: { field: name } });
      return { label, field };
    };
    const well = lines("went_well");
    const other = lines("differently");
    const finish = press(make("button", { type: "button", class: "row", data: { action: "pause-done" } }, make("span", { text: PAUSE_WORDS.done })));
    finish.addEventListener("click", () => sheet.close());
    box.append(
      make(
        "section",
        { class: "pause", data: { part: "pause" } },
        make("p", { class: "pause-minute", text: PAUSE_WORDS.minute }),
        make("div", { class: "pause-line" }, well.label, well.field),
        make("div", { class: "pause-line" }, other.label, other.field),
        finish,
      ),
    );
    pause = {
      nodeId: node.id,
      title: node.title,
      centre,
      centreOfGrid: ctx.centre,
      wentWell: well.field,
      differently: other.field,
      sent: false,
      pathOpened: false,
      settled: null,
    };
    root.replaceChildren(box);
    heading.focus({ preventScroll: true });
  }

  async function open(nodeId) {
    if (pause) {
      savePause(); // another sheet takes this one's place: what was typed is kept
      pause = null;
    }
    const mine = ++ticket;
    const ctx = context(); // the grid the panel was opened from: writes and patches go through it
    const board = ctx.board;
    const shown = ctx.grid.nodeOf(nodeId);
    const current = board.querySelector('[role="gridcell"][tabindex="0"]');
    const opener =
      current && current.dataset.node === nodeId ? current : board.querySelector(`[role="gridcell"][data-node="${nodeId}"]`);
    const out = await read(`/api/node/${encodeURIComponent(nodeId)}`);
    if (mine !== ticket || !sheet.isOpen) return; // the panel was put away, or another was chosen, while the read ran
    if (!out.ok) return notice.problem(out.message);
    const node = { ...out.answer.node, node_id: nodeId };
    if (shown && !node.title) node.title = shown.title;
    const built = build(node, out.answer, ctx);
    sheet.open(built.root, {
      labelledby: "confirm-title",
      from: opener,
      keep: () => false,
      focusInside: false,
      modal: true,
      name: "confirm",
      snap: "full",
      onClose: closed,
      onGone: () => {
        sheetGone = true;
        leftScreen();
      },
    });
    sheetGone = false;
    ticket = built.mine; // `sheet.open` does not call onClose of the panel it replaces
    built.title.focus({ preventScroll: true });
  }

  document.addEventListener("confirm-achieved", (e) => open(e.detail.node_id));
}

export function mount(app) {
  mountConfirm({ sheet: app.sheet, context: () => app.trail[app.trail.length - 1], apply: app.applyPatch, notice: app.notice });
}
