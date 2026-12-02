// The morning strip: a quiet section above the grid on the first opening of the day. It opens on the first thing to do,
// folds the lines about yesterday behind one key, saves what is typed as it is typed, and closes with one tap. It paints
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
const ended = (text) => (/[.!?]$/.test(text) ? text : `${text}.`);

const themeKey = (session) => `intendora.strip-theme-passed.${session}`;
const today = () => new Date().toLocaleDateString("en-CA");
function themePassed(session) {
  try {
    return localStorage.getItem(themeKey(session)) === today();
  } catch {
    return false;
  }
}
function passTheme(session) {
  try {
    localStorage.setItem(themeKey(session), today());
  } catch {
    /* the theme then comes back on the next opening: nothing is lost */
  }
}

// host: the page's shell (the strip goes right before the grid); apply: paints the squares a patch lists; notice: the page's notice.
function mountStrip({ day, host, apply, notice, readDay }) {
  let current = null; // { root, drop(nodeId) }

  function paint(source) {
    const header = source.header || {};
    const data = header.morning_strip;
    if (!data || current) return;
    let first = data.first_today;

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
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      const eventId = out.answer.undo && out.answer.undo.event_id;
      if (eventId) {
        notice.recorded(async () => {
          const undone = await write("reverse_event", { event_id: eventId });
          if (!undone.ok) return notice.problem(undone.message);
          apply(undone.answer.patch);
        });
      }
    };

    // The first thing today, with its Done. `shown` is the square it offers; the strip moves on to the next suggested one (or says the
    // first thing is done) when a write's answer says that square no longer is the suggestion.
    const firstBox = el("div", { id: "strip-first", className: "strip-first" });
    const paintFirst = () => {
      firstBox.replaceChildren();
      if (!first) {
        firstBox.append(el("p", { textContent: "The first thing today is done." }));
        return;
      }
      const target = first.node_id;
      const minimum = typeof (first.minimum || first.even_just) === "string" ? (first.minimum || first.even_just).trim() : "";
      const done = keyButton("strip_done", "Done");
      done.classList.add("strip-done");
      done.addEventListener("click", () => act({ kind: "done", node_id: target }));
      const words = `First today: ${first.title}.${minimum ? ` Even just: ${ended(minimum)} That counts.` : ""}`;
      firstBox.append(el("p", { textContent: words }), done);
    };
    if (first) {
      paintFirst();
      root.append(firstBox);
    }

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

    // The morning's setup theme, after the first line and outside the folded lines. `Do this now` opens the part the way Setup questions does
    // (the page's own open-part event); `Not now` takes it off for the day, in this browser, and sends nothing.
    const theme = data.setup_theme;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (theme && theme.title && !themePassed(theme.session)) {
      const box = el("div", { id: "strip-theme", className: "strip-first strip-theme" });
      const now = keyButton("strip_theme_now", "Do this now");
      const later = keyButton("strip_theme_later", "Not now");
      now.addEventListener("click", () => {
        box.remove();
        document.dispatchEvent(new CustomEvent("intendora:open-part", { detail: { id: theme.session } }));
      });
      later.addEventListener("click", () => {
        passTheme(theme.session);
        box.remove();
      });
      box.append(el("p", { textContent: theme.title }), now, later);
      root.append(box);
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

    let list = null;
    const open = data.yesterday_open || [];
    if (open.length) {
      list = el("ul", { id: "strip-yesterday", className: "strip-yesterday" });
      for (const item of open) {
        const done = keyButton("done_yesterday", "Done yesterday", { node: item.node_id });
        done.addEventListener("click", () =>
          act({ kind: "done", node_id: item.node_id, done_yesterday: true })
        );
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
      // A patch that says the offered square is no longer the day's suggestion moves the strip on to the new one.
      moveOn(patch) {
        if (!first) return;
        // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        const nodes = (patch && patch.nodes) || [];
        const mine = nodes.find((n) => n.node_id === first.node_id);
        if (!mine || mine.suggested_next) return;
        const next = nodes.find((n) => n.suggested_next && n.node_id !== first.node_id);
        first = next ? { node_id: next.node_id, title: next.title, minimum: next.even_just } : null;
        paintFirst();
      },
      drop(nodeId) {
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
    current.moveOn(patch);
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    for (const n of (patch && patch.nodes) || []) {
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
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    onAnswer((answer) => strip.patched(answer && answer.patch));
}
