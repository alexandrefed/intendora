// The screens of Sitting C part 1 (script 2.0, Session 5: one goal broken down) that are not one plain field: the three-minute list,
// the crossing out, once or repeated, the Milestones worked back from the test of done, the one that depends only on the person,
// the first Step on the block, and the reason of each new node. The shared flow (setup.js) owns the question, the saving, the keys
// and the way on; this file only builds the middle of a screen and says whether it is complete. Text is always written through
// the DOM (an answer is the person's or an AI's words, never markup).
import { ICONS, VIEWBOX } from "./icons.js";
import { write } from "./api.js";
import { NAMES } from "./sitting_b.js";

const WORDS = {
  notYet: "Not yet known",
  testOfDone: "Test of done",
  targetDate: "Target date",
  stays: "This stays a draft until it has",
  needNearest: "The nearest Milestone needs a test of done and a date.",
  make: "Make it the nearest",
  order: "Keep the order",
  group: "Position around the centre Goal",
  stepLabel: "The first Step",
  reasonLabel: "Your reason",
  listLabel: "Your list, one item on each line",
  keepLink: "Keep this link",
  linkLabel: "The second reason, for the nearest Milestone",
  linkKept: "Link kept.",
  blockHead: "Your first draft",
  blockLabel: "Draft block",
  blockGrid: "The related Goal and the places around it",
  draft: "Draft",
  nearest: "Nearest Milestone",
};
const SPOT = { 1: [1, 1], 2: [1, 2], 3: [1, 3], 4: [2, 3], 5: [3, 3], 6: [3, 2], 7: [3, 1], 8: [2, 1] };
const ISO = /^\d{4}-\d{2}-\d{2}$/;
const OWN = { "5.1": "list", "5.1b": "cross", "5.2": "kind", "5.3": "milestone", "5.4": "depends", "5.6": "step", "5.r": "reason" };
const PAUSE = 600; // a pause in typing, in milliseconds, saves the draft (the shared flow's own pause)

// Which of this file's screens a question uses, or null when the shared screen asks it.
export function shapeOfC1(q) {
  return (q && OWN[q.id]) || null;
}

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}
function icon(name) {
  const wrap = document.createElement("span");
  wrap.className = "dbicon";
  wrap.innerHTML = `<svg viewBox="${VIEWBOX}" aria-hidden="true">${ICONS[name]}</svg>`; // the icon set's own paths, never the person's words
  return wrap;
}
const blank = (v) => typeof v !== "string" || v.trim() === "";
const objectOf = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : {});
const isMarker = (v) => v && typeof v === "object" && !Array.isArray(v) && v.not_yet_known === true;
const numeric = (d) => /^\d+$/.test(String(d.item));
const byItem = (a, b) => Number(a.item) - Number(b.item);

// A save that waits its turn: the shared flow holds one pending write, so each one is sent before the next is queued.
async function put(c, qid, item, body) {
  await c.settle();
  c.queue(qid, item, body);
  return c.settle();
}

// The words of one 5.1 item (`new:5.1.<n>`), the page's own handle for it.
export function itemsOfList(c) {
  return c
    .drafts()
    .filter((d) => d.question === "5.1" && numeric(d) && typeof d.value === "string" && d.value.trim() && d.status !== "skipped")
    .sort(byItem)
    .map((d) => ({ handle: `new:5.1.${d.item}`, n: String(d.item), words: d.value }));
}
// The Milestones named so far, in the order named: the last is the nearest.
function milestonesOf(c) {
  return c
    .drafts()
    .filter((d) => d.question === "5.3" && numeric(d) && d.value && typeof d.value === "object" && !Array.isArray(d.value) && !isMarker(d.value) && d.status !== "skipped")
    .sort(byItem)
    .map((d) => {
      const v = d.value;
      const test = typeof v.test_of_done === "string" && v.test_of_done.trim() ? v.test_of_done : "";
      const title = typeof v.title === "string" && v.title.trim() ? v.title : `Milestone ${d.item}`;
      return { handle: `new:5.3.${d.item}`, n: String(d.item), title, test, shown: test || title };
    });
}
export const draftValue = (c, qid, item) => {
  const d = c.drafts().find((x) => x.question === qid && String(x.item) === String(item));
  return d ? d.value : undefined;
};
// The words of any new node of the session, by its handle.
function titleOfNode(c, handle) {
  let m = /^new:5\.1\.(\d+)$/.exec(handle);
  if (m) {
    const one = itemsOfList(c).find((i) => i.n === m[1]);
    return one ? one.words : "";
  }
  m = /^new:5\.3\.(\d+)$/.exec(handle);
  if (m) {
    const one = milestonesOf(c).find((i) => i.n === m[1]);
    return one ? one.shown : "";
  }
  if (handle === "new:5.7.0") {
    const v = objectOf(draftValue(c, "5.7", "0"));
    return typeof v.title === "string" ? v.title : "";
  }
  if (handle === "new:5.8a.0") {
    const v = draftValue(c, "5.8a", "0");
    return typeof v === "string" ? v : "";
  }
  if (handle === "new:5.6.0") {
    const v = objectOf(draftValue(c, "5.6", "0"));
    return typeof v.title === "string" ? v.title : "";
  }
  return "";
}

// ------------------------------------------------------------------ the draft block of the related Goal
// Its eight places: the first Step where the person put it, the nearest Milestone in the lowest free place, no later Milestone.
function drawBlock(c, step) {
  const section = el("section", null, { id: "draft-block", class: "dblock", "aria-label": WORDS.blockLabel });
  const grid = el("div", null, { class: "dbgrid", role: "group", "aria-label": WORDS.blockGrid });
  section.append(el("h2", WORDS.blockHead, { class: "dbhead" }), grid);
  const held = objectOf(draftValue(c, "5.6", "0"));
  const mine = step || { title: typeof held.title === "string" ? held.title : "", position: Number.isInteger(held.position) ? held.position : null };
  const placed = {};
  if (SPOT[mine.position] && !blank(mine.title)) placed[mine.position] = { title: mine.title, word: WORDS.draft };
  const all = milestonesOf(c);
  const nearest = all[all.length - 1];
  if (nearest) {
    const free = Object.keys(SPOT).map(Number).find((p) => !placed[p]);
    if (free) placed[free] = { title: nearest.shown, word: WORDS.nearest };
  }
  const at = (node, row, col) => {
    node.style.gridRow = String(row);
    node.style.gridColumn = String(col);
    grid.append(node);
  };
  for (const p of Object.keys(SPOT)) {
    const [row, col] = SPOT[p];
    if (placed[p]) {
      const sq = el("div", null, { "data-draft": "true", "data-place": p, class: "dbsq dbdraft" });
      sq.append(icon("target"), el("span", placed[p].word, { class: "dbword" }), el("span", placed[p].title, { class: "dbtitle" }));
      at(sq, row, col);
    } else {
      const sq = el("div", null, { "data-empty": "true", "data-place": p, class: "dbsq dbempty", "aria-label": `${NAMES[p]}, empty` });
      sq.append(icon("plus"));
      at(sq, row, col);
    }
  }
  const centre = c.holders["related goal"];
  if (centre) {
    const sq = el("div", null, { class: "dbsq dbcentre" });
    sq.append(el("span", String(centre), { class: "dbtitle" }));
    at(sq, 2, 2);
  }
  return section;
}

// ------------------------------------------------------------------ 5.1 the three-minute list: one box, one item on each line
function list(c) {
  const lines = (text) => text.split("\n").map((l) => l.trim()).filter(Boolean);
  const field = el("textarea", null, { rows: "8", autocomplete: "off", autocapitalize: "sentences", enterkeyhint: "enter", class: "pit sclist", "aria-label": WORDS.listLabel });
  if (c.textId) field.setAttribute("aria-labelledby", c.textId);
  field.value = itemsOfList(c).map((i) => i.words).join("\n");
  field.addEventListener("focus", () => field.scrollIntoView({ block: "center", behavior: "smooth" }));
  const node = el("div", null, { class: "scbox" });
  node.append(field);
  let timer = 0;
  let chain = Promise.resolve(true);
  // Each line is a draft; a line already saved with the same words is not sent again.
  const saveLines = () => {
    clearTimeout(timer);
    const now = lines(field.value);
    chain = chain.then(async () => {
      for (let i = 0; i < now.length; i += 1) {
        if (draftValue(c, "5.1", String(i + 1)) === now[i]) continue;
        if (!(await put(c, "5.1", String(i + 1), { value: now[i] }))) return false;
      }
      // a line taken out of the list: its draft is withdrawn (the lines above have shifted up)
      const extra = c.drafts().filter((d) => d.question === "5.1" && numeric(d) && d.status !== "withdrawn" && Number(d.item) > now.length);
      for (const d of extra) {
        await c.settle();
        const out = await write("save_draft", { session: c.part, scope: c.scope(), question: "5.1", item: String(d.item), withdraw: true });
        if (out.ok || /no_such_draft_item_to_withdraw/.test(String(out.message || ""))) c.forget("5.1", String(d.item));
        else {
          c.problem(out.message);
          return false;
        }
      }
      return true;
    });
    return chain;
  };
  field.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(saveLines, PAUSE);
    c.change();
  });
  const some = () => lines(field.value).length > 0;
  return {
    node,
    complete: some,
    mayLeave: some,
    canEnd: () => true,
    focus: () => field.focus(),
    first: () => field,
    // `Next` ends the list: the lines first, then the mark that the list is whole
    beforeNext: async () => {
      if (!some()) return false;
      if (!(await saveLines())) return false;
      return put(c, "5.1", "end", { that_is_all: true });
    },
  };
}

// ------------------------------------------------------------------ 5.1b crossing out what would change nothing
function cross(c) {
  const items = itemsOfList(c);
  const held = c.held && Array.isArray(c.held.value) ? c.held.value.filter((h) => typeof h === "string") : [];
  const crossed = new Set(held);
  let saved = !!c.held;
  const node = el("div", null, { class: "stiles sclisttiles", role: "group", "aria-label": WORDS.listLabel });
  const tiles = new Map();
  const send = () => {
    saved = true;
    c.queue(c.cur.qid, c.cur.item, { value: items.filter((i) => crossed.has(i.handle)).map((i) => i.handle) });
    c.flush();
  };
  for (const item of items) {
    const tile = el("button", item.words, { type: "button", class: "stile scitem", "data-item": item.handle, "aria-pressed": String(crossed.has(item.handle)) });
    c.press(tile);
    tile.addEventListener("click", () => {
      if (crossed.has(item.handle)) crossed.delete(item.handle);
      else crossed.add(item.handle);
      tile.setAttribute("aria-pressed", String(crossed.has(item.handle)));
      send();
    });
    tiles.set(item.handle, tile);
    node.append(tile);
  }
  return {
    node,
    complete: () => true,
    mayLeave: () => true,
    canEnd: () => true,
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    focus: () => node.querySelector("button") && node.querySelector("button").focus(),
    first: () => node.querySelector("button"),
    // an empty list answers it too: nothing crossed out
    beforeNext: async () => (saved ? true : put(c, c.cur.qid, c.cur.item, { value: [] })),
  };
}

// ------------------------------------------------------------------ 5.2 once or repeated, one item to a screen
function kind(c) {
  const items = itemsOfList(c);
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const handle = /^new:/.test(c.cur.item) ? c.cur.item : (items[0] || {}).handle || c.cur.item;
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const words = (items.find((i) => i.handle === handle) || {}).words || "";
  const held = c.held && typeof c.held.value === "string" ? c.held.value : null;
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  let chosen = c.q.choices && c.q.choices.includes(held) ? held : null;
  const node = el("div", null, { class: "scitemscreen" });
  if (words) node.append(el("p", words, { class: "swords scwords" }));
  const row = el("div", null, { class: "stiles", role: "group", "aria-label": c.q.text ? c.filled(c.q.text) : "" });
  const tiles = {};
  for (const name of c.q.choices || []) {
    const tile = el("button", name, { type: "button", class: "stile", "aria-pressed": String(chosen === name) });
    c.press(tile);
    tile.addEventListener("click", () => {
      chosen = name;
      for (const k of Object.keys(tiles)) tiles[k].setAttribute("aria-pressed", String(k === name));
      c.queue(c.cur.qid, handle, { value: name });
      c.flush();
      c.change();
    });
    tiles[name] = tile;
    row.append(tile);
  }
  node.append(row);
  const ok = () => chosen !== null;
  return { node, complete: ok, mayLeave: ok, canEnd: () => true, focus: () => row.querySelector("button").focus(), first: () => row.querySelector("button") };
}

// ------------------------------------------------------------------ 5.3 one Milestone: a test of done and a date, each may stay unknown
function milestone(c) {
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const v = objectOf(c.held && c.held.value);
  const n = String(c.cur.item);
  const state = {
    test_of_done: isMarker(v.test_of_done) ? { marked: true, text: "" } : { marked: false, text: typeof v.test_of_done === "string" ? v.test_of_done : "" },
    target_date: isMarker(v.target_date) ? { marked: true, text: "" } : { marked: false, text: typeof v.target_date === "string" ? v.target_date : "" },
  };
  const node = el("div", null, { class: "sbfields scmilestone" });
  const says = el("p", null, { class: "sremind scstays", role: "status" });
  const refused = el("p", null, { class: "sstatus screfused", role: "alert" });
  const inputs = {};
  const toggles = {};
  const settled = (k) => state[k].marked || (k === "target_date" ? ISO.test(state[k].text) : !blank(state[k].text));
  const known = (k) => !state[k].marked && (k === "target_date" ? ISO.test(state[k].text) : !blank(state[k].text));
  const both = () => settled("test_of_done") && settled("target_date");
  const empty = () => !state.test_of_done.marked && !state.target_date.marked && blank(state.test_of_done.text) && blank(state.target_date.text);
  const paint = () => {
    for (const k of Object.keys(toggles)) toggles[k].setAttribute("aria-pressed", String(state[k].marked));
    const missing = [];
    if (state.target_date.marked) missing.push("a date");
    if (state.test_of_done.marked) missing.push("a test of done");
    says.textContent = missing.length ? `${WORDS.stays} ${missing.join(" and ")}.` : "";
  };
  const value = () => {
    const text = state.test_of_done.text.trim();
    return {
      title: state.test_of_done.marked || !text ? `Milestone ${n}` : text,
      test_of_done: state.test_of_done.marked ? { not_yet_known: true } : text,
      target_date: state.target_date.marked ? { not_yet_known: true } : state.target_date.text,
    };
  };
  const sync = (now) => {
    refused.textContent = "";
    paint();
    if (both()) {
      c.queue(c.cur.qid, c.cur.item, { value: value() }); // half a Milestone is not a draft
      if (now) c.flush();
    }
    c.change();
  };
  const make = (k, caption, input) => {
    const wrap = el("div", null, { "data-field": k, class: "sblabel scfield" });
    input.setAttribute("aria-label", caption);
    const toggle = c.key(WORDS.notYet, () => {
      state[k].marked = !state[k].marked;
      if (state[k].marked) {
        state[k].text = "";
        input.value = "";
      }
      sync(true);
    }, "tile", { "aria-pressed": String(state[k].marked) });
    input.addEventListener("input", () => {
      state[k].text = input.value;
      if (state[k].marked) state[k].marked = false;
      sync(false);
    });
    input.addEventListener("focus", () => input.scrollIntoView({ block: "center", behavior: "smooth" }));
    inputs[k] = input;
    toggles[k] = toggle;
    wrap.append(el("span", caption, { class: "sbcap" }), input, toggle);
    return wrap;
  };
  const test = el("textarea", null, { rows: "2", autocomplete: "off", autocapitalize: "sentences", enterkeyhint: "enter", class: "pit" });
  test.value = state.test_of_done.text;
  const date = el("input", null, { type: "date", autocomplete: "off", enterkeyhint: "done", class: "pit sbdate" });
  date.value = ISO.test(state.target_date.text) ? state.target_date.text : "";
  node.append(make("test_of_done", WORDS.testOfDone, test), make("target_date", WORDS.targetDate, date), says, refused);
  paint();
  return {
    node,
    complete: both,
    mayLeave: both,
    canEnd: () => true,
    focus: () => (settled("test_of_done") ? date : test).focus(),
    first: () => test,
    // `That is all` on the nearest Milestone: it needs a test of done and a date, neither left unknown (an empty screen after a whole one ends the list)
    beforeEnd: async () => {
      if (empty() && Number(n) > 1) return true;
      if (known("test_of_done") && known("target_date")) return true;
      refused.textContent = WORDS.needNearest;
      (settled("test_of_done") ? date : test).focus();
      return false;
    },
  };
}

// ------------------------------------------------------------------ 5.4 which Milestone depends only on the person
function depends(c) {
  let all = milestonesOf(c);
  const held = c.held && typeof c.held.value === "string" ? c.held.value : null;
  let picked = all.some((m) => m.handle === held) ? held : null;
  let decided = false; // `Keep the order` was tapped for this pick
  const node = el("div", null, { class: "scdepends" });
  const row = el("div", null, { class: "stiles", role: "group", "aria-label": "Milestones" });
  const offer = el("div", null, { class: "skeyrow scoffer" });
  node.append(row, offer);
  const save = async () => put(c, c.cur.qid, c.cur.item, { value: picked });
  // the pick becomes the nearest: the Milestones are written again in that order, the pick last
  async function makeNearest() {
    const rest = all.filter((m) => m.handle !== picked);
    const moved = all.find((m) => m.handle === picked);
    const order = [...rest, moved];
    for (let i = 0; i < order.length; i += 1) {
      const source = draftValue(c, "5.3", order[i].n);
      if (order[i].n === String(i + 1)) continue;
      await put(c, "5.3", String(i + 1), { value: source });
    }
    all = milestonesOf(c);
    picked = all[all.length - 1].handle;
    decided = false;
    await save();
    paint();
    c.change();
  }
  function paint() {
    row.replaceChildren();
    for (const m of all) {
      const tile = el("button", m.shown, { type: "button", class: "stile scitem", "data-milestone": m.handle, "aria-pressed": String(picked === m.handle) });
      c.press(tile);
      tile.addEventListener("click", () => {
        picked = m.handle;
        decided = false;
        paint();
        save();
        c.change();
      });
      row.append(tile);
    }
    offer.replaceChildren();
    const nearest = all[all.length - 1];
    if (picked && nearest && picked !== nearest.handle && !decided) {
      offer.append(
        c.key(WORDS.make, makeNearest, "low"),
        c.key(WORDS.order, () => {
          decided = true;
          paint();
        }, "low")
      );
    }
  }
  paint();
  const ok = () => picked !== null;
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  return { node, complete: ok, mayLeave: ok, canEnd: () => true, focus: () => row.querySelector("button") && row.querySelector("button").focus(), first: () => row.querySelector("button") };
}

// ------------------------------------------------------------------ 5.6 the first Step and where it sits around the related Goal
function step(c) {
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const held = objectOf(c.held && c.held.value);
  const taken = c.placed ? c.placed() : {}; // the places on the block that already hold a node: never the Step's
  let position = Number.isInteger(held.position) && SPOT[held.position] && !taken[held.position] ? held.position : null;
  const field = el("textarea", null, { rows: "3", autocomplete: "off", autocapitalize: "sentences", enterkeyhint: "enter", class: "pit", "aria-label": WORDS.stepLabel });
  if (c.textId) field.setAttribute("aria-labelledby", c.textId);
  if (typeof held.title === "string") field.value = held.title;
  const group = el("div", null, { class: "stiles sblist", role: "group", "aria-label": WORDS.group });
  const tiles = {};
  const node = el("div", null, { class: "sbplace-box" });
  const slot = el("div", null, { class: "scblock" });
  const both = () => !blank(field.value) && position !== null;
  const paintBlock = () => slot.replaceChildren(drawBlock(c, { title: field.value, position }));
  const sync = (now) => {
    if (both()) {
      c.queue(c.cur.qid, c.cur.item, { value: { title: field.value, position } }); // a Step with no position is not a draft
      if (now) c.flush();
    }
    paintBlock();
    c.change();
  };
  field.addEventListener("input", () => sync(false));
  field.addEventListener("focus", () => field.scrollIntoView({ block: "center", behavior: "smooth" }));
  for (const p of Object.keys(SPOT)) {
    const tile = el("button", NAMES[p], { type: "button", class: "stile", "aria-pressed": String(position === Number(p)) });
    if (taken[p]) tile.dataset.taken = "true"; // a tap on it does nothing (never aria-disabled: the key stays reachable)
    c.press(tile);
    tile.addEventListener("click", () => {
      if (taken[p]) return;
      position = Number(p);
      for (const k of Object.keys(tiles)) tiles[k].setAttribute("aria-pressed", String(Number(k) === position));
      sync(true);
    });
    tiles[p] = tile;
    group.append(tile);
  }
  node.append(field, group, slot);
  paintBlock();
  return { node, complete: both, mayLeave: both, canEnd: () => true, focus: () => (blank(field.value) ? field : group.querySelector("button")).focus(), first: () => field };
}

// ------------------------------------------------------------------ 5.r how a new node helps the related Goal
function reason(c) {
  const handle = c.cur.item;
  const words = titleOfNode(c, handle);
  const held = c.held ? c.held.value : null;
  let marked = isMarker(held);
  const node = el("div", null, { class: "screason" });
  if (words) node.append(el("p", words, { class: "swords scwords", "data-node": handle }));
  const field = el("textarea", null, { rows: "3", autocomplete: "off", autocapitalize: "sentences", enterkeyhint: "enter", class: "pit", "aria-label": WORDS.reasonLabel });
  if (c.textId) field.setAttribute("aria-labelledby", c.textId);
  if (typeof held === "string") field.value = held;
  field.addEventListener("focus", () => field.scrollIntoView({ block: "center", behavior: "smooth" }));
  const toggle = c.key(WORDS.notYet, () => {
    marked = !marked;
    toggle.setAttribute("aria-pressed", String(marked));
    if (marked) {
      field.value = "";
      clearTimeout(timer);
      put(c, c.cur.qid, handle, { value: { not_yet_known: true } });
    } else if (!blank(field.value)) put(c, c.cur.qid, handle, { value: field.value });
    c.change();
  }, "tile", { "aria-pressed": String(marked) });
  const linkSlot = el("div", null, { class: "sclink" });
  const blockSlot = el("div", null, { class: "scblock" });
  node.append(field, toggle, linkSlot, blockSlot);
  blockSlot.append(drawBlock(c));

  // a thing that serves the nearest Milestone (the first Step) also carries a second reason, offered once the first is saved
  const nearest = milestonesOf(c).slice(-1)[0];
  const serves = handle === "new:5.6.0" && nearest;
  let offered = null;
  function offer(text) {
    if (!serves || blank(text)) return;
    const wording = `It moves ${nearest.title} forward: ${text.trim()}`;
    if (offered) {
      if (!offered.edited) offered.field.value = wording;
      return;
    }
    const box = el("div", null, { "data-second-link": "true", class: "sclinkbox" });
    const said = el("p", null, { role: "status", class: "sstatus" });
    const two = el("textarea", null, { rows: "3", autocomplete: "off", autocapitalize: "sentences", enterkeyhint: "done", class: "pit", "aria-label": WORDS.linkLabel });
    two.value = wording;
    offered = { field: two, edited: false };
    two.addEventListener("input", () => {
      offered.edited = true;
      said.textContent = "";
    });
    const keep = c.key(WORDS.keepLink, async () => {
      if (blank(two.value)) return two.focus();
      const out = await write("save_draft", { session: c.part, scope: c.scope(), question: c.cur.qid, item: `${handle}>${nearest.handle}`, value: two.value });
      said.textContent = out.ok ? WORDS.linkKept : "";
      if (!out.ok) c.problem(out.message);
    }, "low");
    box.append(el("p", `${WORDS.linkLabel}`, { class: "sbcap" }), two, keep, said);
    linkSlot.append(box);
  }
  if (typeof held === "string") offer(held);

  let timer = 0;
  const saveReason = async () => {
    clearTimeout(timer);
    if (blank(field.value)) return true;
    const ok = await put(c, c.cur.qid, handle, { value: field.value });
    if (ok) offer(field.value);
    return ok;
  };
  field.addEventListener("input", () => {
    if (marked) {
      marked = false;
      toggle.setAttribute("aria-pressed", "false");
    }
    clearTimeout(timer);
    timer = setTimeout(saveReason, PAUSE);
    c.change();
  });
  const ok = () => marked || !blank(field.value);
  return {
    node,
    complete: ok,
    mayLeave: ok,
    canEnd: () => true,
    focus: () => field.focus(),
    first: () => field,
    beforeNext: async () => (marked ? true : saveReason()),
  };
}

const BUILD = { list, cross, kind, milestone, depends, step, reason };

// `c`: { q, cur, held, drafts(), holders, filled, textId, part, scope(), queue, flush, settle, press, key, problem, change }
export function buildSittingC1(shape, c) {
  return BUILD[shape](c);
}
