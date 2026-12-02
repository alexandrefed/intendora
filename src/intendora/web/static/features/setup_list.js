// `Setup questions` in the main menu: the parts of the setup the person can do now, each with `Do this now`, and the ones already kept.
// The parts come from the day's header (`setup.parts`, worked out by the service from each part's needs); this file decides nothing about them.
// The list stands in place of what is on show; `Back` puts that back and the focus on `Menu`. Opening it makes no write.
import { read, write } from "/static/js/api.js";

const WORDS = { title: "Setup questions", back: "Back", now: "Do this now", kept: "Kept", notNow: "Not now" };
const FIRST_DAY = "first-day"; // this part is the overview itself: it opens above the grid, not as a screen of questions

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

export function createSetupList({ day, notice, menuButton, shown, decorate }) {
  let header = day.header || {};
  let list = null; // the list on show
  let away = null; // what it stands in place of

  const key = (label, onTap) => {
    const b = el("button", "skey low", label);
    b.type = "button";
    b.addEventListener("click", onTap);
    return b;
  };

  function leave(refocus) {
    if (!list) return;
    list.replaceWith(away);
    list = null;
    away = null;
    const menu = menuButton();
    if (refocus && menu) menu.focus({ preventScroll: true });
  }

  async function doNow(part) {
    const body = { session: part.id };
    if (part.scope) body.scope = part.scope;
    const out = await write("open_session", body);
    if (!out.ok) return notice.problem(out.message);
    if (part.id === FIRST_DAY) {
      leave(false); // the grid comes back, and the first day shows above it
      document.dispatchEvent(new CustomEvent("intendora:first-day"));
      return;
    }
    const host = el("div");
    const board = away; // what the questions stand in place of: the setup puts it back when its last answer sends the person to the grid
    list.replaceWith(host);
    list = null;
    away = null;
    const { mountSetup } = await import("/static/js/setup.js");
    mountSetup({ host, day: { ...day, header }, notice, named: { part: part.id, scope: part.scope }, board, decorate });
  }

  // Another screen sends the person to one part (a question left to revisit): the same open and the same setup screen, in place of what is on show.
  async function openPart(part) {
    const out = await write("open_session", part.scope ? { session: part.id, scope: part.scope } : { session: part.id });
    if (!out.ok) {
      notice.problem(out.message);
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      return part.onFail && part.onFail();
    }
    const board = shown();
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (!board || !board.isConnected) return part.onFail && part.onFail();
    const host = el("div");
    board.replaceWith(host);
    const { mountSetup } = await import("/static/js/setup.js");
    mountSetup({ host, day: { ...day, header }, notice, named: { part: part.id, scope: part.scope, question: part.question, onKept: part.onKept }, board, decorate });
  }

  async function passNow(part, row) {
    const out = await write("skip_session", { session: part.id });
    if (!out.ok) return notice.problem(out.message);
    row.remove();
  }

  const rowOf = (part) => {
    const row = el("div", "plrow");
    row.dataset.part = part.id;
    if (part.scope) row.dataset.scope = part.scope;
    if (part.kept) row.dataset.kept = "true";
    row.append(el("span", "pllabel", part.label));
    if (part.kept) row.append(el("span", "plkept", WORDS.kept));
    else if (part.optional) { // a part the person may pass; passing one records nothing but the pass
      const keys = el("span", "plkeys");
      keys.append(key(WORDS.now, () => doNow(part)), key(WORDS.notNow, () => passNow(part, row)));
      row.append(keys);
    } else row.append(key(WORDS.now, () => doNow(part)));
    return row;
  };

  async function open() {
    if (list) return;
    const fresh = await read("/api/day"); // what a Keep changed since the page was drawn
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (fresh.ok && fresh.answer && fresh.answer.header) header = fresh.answer.header;
    if (list) return;
    away = shown();
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (!away || !away.isConnected) return;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const parts = ((header.setup && header.setup.parts) || []).filter((p) => p.offered || p.kept);
    list = el("section", "scard setuplist");
    list.id = "setup-list";
    const title = el("h2", "pltitle", WORDS.title);
    title.tabIndex = -1;
    const rows = el("div", "plrows");
    rows.append(...parts.map(rowOf));
    const keys = el("div", "skeys");
    keys.append(key(WORDS.back, () => leave(true)));
    list.append(title, rows, keys);
    away.replaceWith(list);
    title.focus({ preventScroll: true });
  }

  return { open, openPart };
}

// Mounted by /app-features.js: `Setup questions` in the menu opens the list of the setup's parts in place of what is on show.
export function mount(app) {
  const setupList = createSetupList({
    day: app.day,
    notice: app.notice,
    menuButton: () => document.getElementById("menu-button"),
    shown: () => document.getElementById("setup") || app.trail[app.trail.length - 1].el,
    decorate: app.decorated,
  });
  document.addEventListener("intendora:menu", (e) => e.detail.item === "setup" && setupList.open());
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  document.addEventListener("intendora:open-part", (e) => e.detail && e.detail.id && setupList.openPart(e.detail)); // {id, scope}
}
