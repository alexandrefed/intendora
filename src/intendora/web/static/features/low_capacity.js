// The low-capacity day (Story 10.5; experience/04-daily-use.md "After two quiet days"): after two quiet days a quiet banner above the board asks
// `Would a low-capacity day suit today?` once, with the obstacle plans under it; accepting records the day, declining changes nothing; while the
// day is on, a banner says so with `Restore full day`. `Low-capacity day` in the menu sets it on any day. Which squares rest is the service's:
// this file only sends `set_low_capacity` and `reverse_event` and shows the words.
const WORDS = {
  title: "Low-capacity day",
  question: "Two quiet days. Would a low-capacity day suit today?",
  accept: "Yes, a low-capacity day",
  decline: "Not today",
  restore: "Restore full day",
  empty: "Your worst-day list is empty. Add Habits to it in Settings.",
  on: "A low-capacity day: only your worst-day list is on today.",
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};
const key = (action, label, cls = "low") => {
  const b = el("button", cls, label);
  b.type = "button";
  b.dataset.action = action;
  return b;
};
const sentence = (text) => String(text || "").replace(/[.\s]+$/, "");

export async function mount(app) {
  const header = app.day.header || {};
  const lastCtx = () => app.trail[app.trail.length - 1];
  let banner = null;
  let eventId = null; // the `low_capacity` event, once this page has recorded it
  let busy = false;

  const region = (kind) => {
    const b = el("section", "lc-banner");
    b.dataset.banner = kind;
    b.setAttribute("role", "region");
    b.setAttribute("aria-label", WORDS.title);
    return b;
  };
  const board = () => app.main.el;
  const put = (next) => {
    if (banner) banner.remove();
    banner = next;
    if (!banner) return;
    (app.slot.isConnected ? app.slot : board()).before(banner);
  };

  const noteText = (low) => {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (low && low.list_empty) return WORDS.empty;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    return (low && low.worst_day_note) || WORDS.on;
  };

  function activeBanner(low) {
    const b = region("low-capacity-day");
    b.append(el("p", "lc-note", noteText(low)));
    const restore = key("restore-full-day", WORDS.restore);
    restore.addEventListener("click", () => undo(restore));
    const keys = el("div", "lc-keys");
    keys.append(restore);
    b.append(keys);
    return b;
  }

  function suggestionBanner() {
    const b = region("low-capacity-suggestion");
    b.append(el("p", "lc-ask", WORDS.question));
    for (const p of header.obstacle_plans || []) b.append(el("p", "lc-plan", `You planned: When ${sentence(p.when)}, I will ${sentence(p.i_will)}.`));
    const keys = el("div", "lc-keys");
    const accept = key("accept-low-capacity", WORDS.accept, "low go");
    accept.addEventListener("click", () => turnOn());
    const decline = key("decline-low-capacity", WORDS.decline);
    decline.addEventListener("click", () => put(null));
    keys.append(accept, decline);
    b.append(keys);
    return b;
  }

  async function turnOn() {
    if (busy) return;
    busy = true;
    const out = await app.write("set_low_capacity", { on: true });
    busy = false;
    if (!out.ok) return app.notice.problem(out.message);
    app.applyPatch(lastCtx(), out.answer.patch);
    const made = (out.answer.events || []).find((e) => e.kind === "low_capacity");
    if (made) eventId = made.id;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const low = { ...(header.low_capacity || {}), ...((out.answer.patch.header || {}).low_capacity || {}) };
    put(activeBanner(low));
  }

  async function undo() {
    if (busy) return;
    busy = true;
    const out = eventId ? await app.write("reverse_event", { event_id: eventId }) : await app.write("set_low_capacity", { on: false });
    busy = false;
    if (!out.ok) return app.notice.problem(out.message);
    app.applyPatch(lastCtx(), out.answer.patch);
    eventId = null;
    put(null);
  }

  const low = header.low_capacity || {};
  if (low.active) {
    put(activeBanner(low));
  } else if (header.low_capacity_suggested) {
    put(suggestionBanner());
    // Offered once that day: the page says so as soon as the banner is on show (the answer needs nothing painted).
    setTimeout(() => app.write("note_shown", { what: "low_capacity_suggestion" }), 0);
  }
  document.addEventListener("intendora:menu", (e) => {
    if (e.detail.item === "low-capacity" && !banner?.matches('[data-banner="low-capacity-day"]')) turnOn();
  });
}
