// The morning strip: a quiet section above the grid on the first opening of the day. The first thing to do is not here: it is the
// Today Tray's raised key with its Done, and its "Even just" line (GR43). The strip folds the lines about yesterday behind one key,
// asks the low-day question, saves what is typed as it is typed, and closes with one tap. It paints
// from the day already on the page; the only requests it makes are the ones a key or a typed line asks for, and one read of
// the day when the page is brought back to the front.
import { onAnswer, write } from "/static/js/api.js";

const ASK_YESTERDAY = "Anything from yesterday to mark?";
const FIELDS = [
  ["sleep", "How did you sleep? One line, or skip."],
  ["went_well", "Yesterday, what went well, and why?"],
  ["differently", "If you could live yesterday again, what would you do differently?"],
];
const PAUSE_MS = 700;

function el(tag, props, ...kids) {
  const node = Object.assign(document.createElement(tag), props || {});
  node.append(...kids);
  return node;
}
function keyButton(action, text, extra) {
  const b = el("button", { type: "button", className: "strip-key", textContent: text });
  b.dataset.action = action;
  for (const [k, v] of Object.entries(extra || {})) b.dataset[k] = v;
  return b;
}

// host: the page's shell (the strip goes right before the grid); apply: paints the squares a patch lists; notice: the page's notice.
function mountStrip({ day, host, apply, notice, readDay }) {
  let current = null; // { root, drop(nodeId) }

  function paint(source) {
    const header = source.header || {};
    const data = header.morning_strip;
    if (!data || current) return;

    const root = el("section", { id: "strip", className: "strip" });
    root.setAttribute("aria-label", "This morning");
    let busy = false;

    const act = async (body) => {
      if (busy) return;
      busy = true;
      notice.clearProblem();
      const out = await write("record_event", body);
      busy = false;
      if (!out.ok) return notice.problem(out.message);
      apply(out.answer.patch);
      const eventId = out.answer.undo?.event_id;
      if (eventId) {
        notice.recorded(async () => {
          const undone = await write("reverse_event", { event_id: eventId });
          if (!undone.ok) return notice.problem(undone.message);
          apply(undone.answer.patch);
        });
      }
    };

    // One quiet link to the low day, only while the worst-day list holds something, and neither the low day nor the banner that offers it is already there. It asks the menu row's own
    // handler (features/low_capacity.js) to open the day; nothing is sent when the strip paints.
    const lowDay = header.low_capacity || {};
    if (lowDay.list_empty === false && !lowDay.active && !header.low_capacity_suggested) {
      const link = keyButton("strip-low-day", "Low on energy today? Show only your worst-day list.");
      link.classList.add("strip-low-day");
      link.addEventListener("click", () => {
        document.dispatchEvent(new CustomEvent("intendora:menu", { detail: { item: "low-capacity" } }));
      });
      root.append(link);
    }

    // The weekly review, or the monthly revision, on its day: one quiet link that opens it (the experience spec has it opened from the morning strip on its day as well as from the menu).
    for (const [role, item, text] of [
      ["weekly_review", "weekly-review", "Your weekly review is today."],
      ["monthly_revision", "monthly-revision", "Your monthly revision is today."],
    ]) {
      if (!(header.review_due_today || []).some((e) => e.role === role)) continue;
      const link = keyButton(`strip-${item}`, text);
      link.classList.add("strip-review");
      link.addEventListener("click", () => document.dispatchEvent(new CustomEvent("intendora:menu", { detail: { item } })));
      root.append(link);
    }

    const lines = el("div", { id: "strip-lines", className: "strip-lines", hidden: true });
    const toggle = keyButton("strip_lines", "Last night and yesterday");
    toggle.classList.add("strip-toggle");
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", "strip-lines");
    toggle.addEventListener("click", () => {
      const open = lines.hidden;
      lines.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
    });

    // An evening Habit is asked first and in the open, the way it was meant: "Last night: <title>", with one Done key that records it for yesterday
    // from here, without opening the square. After the press the row leaves. The other open Habits of yesterday stay folded behind the toggle.
    let list = null;
    let night = null;
    const opened = data.yesterday_open || [];
    const evenings = opened.filter((item) => item.evening === true);
    const open = opened.filter((item) => item.evening !== true);
    if (evenings.length) {
      night = el("ul", { id: "strip-last-night", className: "strip-yesterday strip-last-night" });
      for (const item of evenings) {
        const done = keyButton("done_yesterday", "Done", { node: item.node_id });
        done.addEventListener("click", () => act({ kind: "done", node_id: item.node_id, done_yesterday: true }));
        const words = el("span", { textContent: `Last night: ${item.title}` });
        words.dataset.stripAsk = "";
        night.append(el("li", {}, words, done));
      }
      root.prepend(night);
    }
    if (open.length) {
      list = el("ul", { id: "strip-yesterday", className: "strip-yesterday" });
      for (const item of open) {
        const done = keyButton("done_yesterday", "Done yesterday", { node: item.node_id });
        done.addEventListener("click", () => act({ kind: "done", node_id: item.node_id, done_yesterday: true }));
        list.append(el("li", {}, el("span", { textContent: item.title }), done));
      }
      lines.append(el("h2", { id: "strip-yesterday-heading", className: "strip-ask", textContent: ASK_YESTERDAY }), list);
    }

    const inputs = {};
    for (const [name, words] of FIELDS) {
      const input = el("input", { type: "text", id: `strip-${name}`, autocomplete: "off", enterKeyHint: "done" });
      input.dataset.field = name;
      inputs[name] = input;
      lines.append(el("label", { className: "strip-field" }, el("span", { textContent: words }), input));
    }
    if (data.morning_sentence) lines.append(el("p", { className: "strip-plain", textContent: data.morning_sentence }));
    if (data.grid_time_and_place) lines.append(el("p", { className: "strip-plain", textContent: data.grid_time_and_place }));

    const skip = keyButton("skip_strip", "Skip");
    skip.classList.add("strip-skip");
    root.append(toggle, lines, skip);

    // The lines save as typed: after a short pause, or on leaving a field. One at a time, the latest words last.
    let timer = 0;
    let sent = "{}";
    let chain = Promise.resolve();
    const typed = () => {
      const out = {};
      for (const [name] of FIELDS) {
        const value = inputs[name].value.trim();
        if (value) out[name] = value;
      }
      return out;
    };
    const save = () => {
      clearTimeout(timer);
      timer = 0;
      const lines_ = typed();
      const text = JSON.stringify(lines_);
      if (text === sent) return chain;
      sent = text;
      chain = chain.then(async () => {
        const out = await write("save_reflection", lines_);
        if (!out.ok) {
          sent = "";
          notice.problem(out.message);
        }
      });
      return chain;
    };
    for (const [name] of FIELDS) {
      inputs[name].addEventListener("input", () => {
        skip.textContent = Object.keys(typed()).length ? "Close" : "Skip";
        clearTimeout(timer);
        timer = setTimeout(save, PAUSE_MS);
      });
      inputs[name].addEventListener("blur", save);
    }

    const close = () => {
      if (timer) save(); // a line typed a moment ago is saved as it was typed; closing writes nothing of its own
      root.remove();
      if (current && current.root === root) current = null;
    };
    skip.addEventListener("click", close);

    current = {
      root,
      drop(nodeId) {
        for (const li of [...(night?.children || [])]) if (li.querySelector(`[data-node="${nodeId}"]`)) li.remove();
        if (night && !night.children.length) {
          night.remove();
          night = null;
        }
        if (!list) return;
        for (const li of [...list.children]) if (li.querySelector(`[data-node="${nodeId}"]`)) li.remove();
        if (!list.children.length) {
          document.getElementById("strip-yesterday-heading")?.remove();
          list.remove();
          list = null;
        }
      },
    };
    let anchor = host.querySelector(".stage, .board, #board-slot");
    while (anchor && anchor.parentNode !== host) anchor = anchor.parentNode;
    host.insertBefore(root, anchor);
    // Shown: say so once, so no other device asks again today.
    write("note_shown", { what: "morning_strip" });
  }

  // A write's answer lists the squares that changed: one that no longer offers Done yesterday leaves the list.
  function patched(patch) {
    if (!current) return;
    for (const n of (patch?.nodes) || []) {
      if (!(n.actions || []).includes("done_yesterday")) current.drop(n.node_id);
    }
  }

  // Brought back to the front, possibly across the day start: the server says whether this day still wants a strip.
  // Only when the page becomes visible (never while hidden), and through the page's own read of the day: one request shared with the page.
  document.addEventListener("visibilitychange", async () => {
    if (document.visibilityState !== "visible" || current) return;
    const body = await readDay();
    if (body) paint(body);
  });

  paint(day);
  return { patched };
}

export function mount(app) {
  if (app.setupDue) return;
  const strip = mountStrip({ day: app.day, host: app.shell, apply: (patch) => app.applyPatch(app.main, patch), notice: app.notice, readDay: app.readDay });
  // A Done yesterday written from a square's panel (or the strip) also takes that square off the strip's list.
    onAnswer((answer) => strip.patched(answer?.patch));
}
