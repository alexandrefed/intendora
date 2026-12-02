// The screens of the later parts of the setup that are not one plain field: a habit with what replaces it, an obstacle as
// `When ___, I will ___`, the date check, the names of more than eight goals, and the placing of each goal on the block.
// The shared flow (setup.js) owns the question, the saving, the keys and the way on; this file only builds the middle of a screen
// and says whether it is complete. Text is always written through the DOM (an answer is the person's or an AI's words, never markup).
import { ICONS, VIEWBOX } from "./icons.js";
// biome-ignore lint/correctness/noUnusedImports: existing finding, ratchet of 30 Nov
import { write } from "./api.js";
import { ideasSetAside, parkIdea } from "./later_ideas.js";

const WORDS = {
  habit: "The habit",
  instead: "What you will do instead",
  when: "When",
  iWill: "I will",
  yourDate: "Your date",
  theirTime: "How long it took them",
  keep: "Keep my date",
  change: "Change my date",
  newDate: "Your new date",
  keepOrChange: "Keep or change your date",
  later: "Not now, later",
  inside: "Inside another one",
  insideWhich: "Inside which one?",
  undo: "Undo",
  toPlace: "Goals to place",
  group: "Position around the centre Goal",
  blockHead: "Your first draft",
  blockLabel: "Draft block",
  blockGrid: "The centre goal and the drafted goals around it",
  draft: "Draft",
};
const SPOT = { 1: [1, 1], 2: [1, 2], 3: [1, 3], 4: [2, 3], 5: [3, 3], 6: [3, 2], 7: [3, 1], 8: [2, 1] };
export const NAMES = { 1: "Top left", 2: "Top", 3: "Top right", 4: "Right", 5: "Bottom right", 6: "Bottom", 7: "Bottom left", 8: "Left" };
const ISO = /^\d{4}-\d{2}-\d{2}$/;
const OWN = { "3.5": "habit", "3.7": "obstacle", "3.8b": "dates", "4.6": "place", "4.b1": "inside" };

// Which of this file's screens a question uses, or null when the shared screen asks it.
export function shapeOf(q) {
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

// A field with its visible label; the label names it for a screen reader.
function labelled(text, value, onInput) {
  const wrap = el("label", null, { class: "sblabel" });
  const field = el("textarea", null, { rows: "2", autocomplete: "off", autocapitalize: "sentences", enterkeyhint: "enter", class: "pit" });
  if (typeof value === "string") field.value = value;
  field.addEventListener("input", onInput);
  field.addEventListener("focus", () => field.scrollIntoView({ block: "center", behavior: "smooth" }));
  wrap.append(el("span", text, { class: "sbcap" }), field);
  return { wrap, field };
}

// ------------------------------------------------------------------ a habit and what replaces it (3.5)
function habit(c) {
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const held = objectOf(c.held && c.held.value);
  const a = labelled(WORDS.habit, held.habit, () => sync());
  const b = labelled(WORDS.instead, held.replaced_by, () => sync());
  const node = el("div", null, { class: "sbfields" });
  node.append(a.wrap, b.wrap);
  const both = () => !blank(a.field.value) && !blank(b.field.value);
  function sync() {
    if (both()) c.queue(c.cur.qid, c.cur.item, { value: { habit: a.field.value, replaced_by: b.field.value } }); // half a pair is not a draft
    c.change();
  }
  return {
    node,
    complete: both,
    mayLeave: both,
    canEnd: () => true,
    focus: () => (blank(a.field.value) ? a : b).field.focus(),
    first: () => a.field,
  };
}

// ------------------------------------------------------------------ an obstacle as `When ___, I will ___` (3.7)
function obstacle(c) {
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const held = objectOf(c.held && c.held.value);
  const a = labelled(WORDS.when, held.when, () => sync());
  const b = labelled(WORDS.iWill, held.i_will, () => sync());
  const node = el("div", null, { class: "sbfields" });
  node.append(a.wrap, b.wrap);
  const both = () => !blank(a.field.value) && !blank(b.field.value);
  const saved = () =>
    c.drafts().filter((d) => d.question === c.q.id && /^\d+$/.test(d.item) && d.item !== c.cur.item && d.value && typeof d.value === "object").length;
  function sync() {
    if (both()) c.queue(c.cur.qid, c.cur.item, { value: { when: a.field.value, i_will: b.field.value } });
    c.change();
  }
  return {
    node,
    complete: both,
    mayLeave: both,
    canEnd: () => both() || saved() > 0, // at least one obstacle before the person can say that is all
    focus: () => (blank(a.field.value) ? a : b).field.focus(),
    first: () => a.field,
  };
}

// ------------------------------------------------------------------ the date check (3.8b): the two times side by side, no advice
function dates(c) {
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const held = objectOf(c.held && c.held.value);
  // biome-ignore lint/complexity/useLiteralKeys: existing finding, ratchet of 30 Nov
  const mine = c.holders["date"] || c.holders["target date"];
  const earlier = c.drafts().find((d) => d.question === "3.8" && d.item === "0");
  const theirs = earlier && typeof earlier.value === "string" ? earlier.value : "";
  const node = el("div", null, { class: "sbdates" });
  const times = el("div", null, { class: "sbtimes" });
  const one = (role, cap, text) => {
    const box = el("div", null, { "data-role": role, class: "sbtime" });
    box.append(el("p", cap, { class: "sbcap" }), el("p", text, { class: "sbval" }));
    return box;
  };
  times.append(one("my-time", WORDS.yourDate, ISO.test(String(mine)) ? c.longDate(String(mine)) : String(mine || "")), one("their-time", WORDS.theirTime, theirs));
  let choice = held.choice === WORDS.keep || held.choice === WORDS.change ? held.choice : null;
  const row = el("div", null, { class: "stiles", role: "group", "aria-label": WORDS.keepOrChange });
  const date = el("input", null, { type: "date", class: "pit sbdate", "aria-label": WORDS.newDate, autocomplete: "off", enterkeyhint: "done" });
  if (typeof held.target_date === "string" && ISO.test(held.target_date)) date.value = held.target_date;
  const tiles = {};
  const paint = () => {
    for (const k of Object.keys(tiles)) tiles[k].setAttribute("aria-pressed", String(choice === k));
    date.hidden = choice !== WORDS.change;
  };
  const pick = (name) => {
    choice = name;
    paint();
    if (name === WORDS.keep) {
      c.queue(c.cur.qid, c.cur.item, { value: { choice: name } });
      c.flush();
    } else if (ISO.test(date.value)) {
      saveDate();
    } else {
      date.focus();
    }
    c.change();
  };
  const saveDate = () => {
    if (choice !== WORDS.change || !ISO.test(date.value)) return;
    c.queue(c.cur.qid, c.cur.item, { value: { choice: WORDS.change, target_date: date.value } });
    c.flush();
    c.change();
  };
  for (const name of [WORDS.keep, WORDS.change]) {
    const tile = el("button", name, { type: "button", class: "stile", "aria-pressed": "false" });
    c.press(tile);
    tile.addEventListener("click", () => pick(name));
    tiles[name] = tile;
    row.append(tile);
  }
  date.addEventListener("input", saveDate);
  date.addEventListener("change", saveDate);
  paint();
  node.append(times, row, date);
  const ok = () => choice === WORDS.keep || (choice === WORDS.change && ISO.test(date.value));
  return { node, complete: ok, mayLeave: ok, canEnd: () => true, focus: () => (choice === WORDS.change ? date : tiles[WORDS.keep]).focus(), first: () => tiles[WORDS.keep] };
}

// ------------------------------------------------------------------ the goals named so far, in the order the person ranked them
// (4.2's list first, then 4.1's order), each with the handle the answers use: `new:4.1.<n>` or `new:4.2.<place>`.
export function goalsOf(drafts) {
  const named = [];
  const byHandle = new Map();
  const add = (handle, title) => {
    if (byHandle.has(handle)) return;
    byHandle.set(handle, title);
    named.push({ handle, title });
  };
  const from41 = drafts
    .filter((d) => d.question === "4.1" && /^\d+$/.test(d.item) && typeof d.value === "string" && d.value.trim())
    .sort((x, y) => Number(x.item) - Number(y.item));
  const ranked = drafts.find((d) => d.question === "4.2");
  const list = ranked && Array.isArray(ranked.value) ? ranked.value : [];
  const titles = new Map(from41.map((d) => [`new:4.1.${d.item}`, d.value]));
  list.forEach((entry, i) => {
    if (!entry || typeof entry !== "object") return;
    if (typeof entry.title === "string" && entry.title.trim()) add(`new:4.2.${i + 1}`, entry.title);
    else if (titles.has(entry.item)) add(entry.item, titles.get(entry.item));
  });
  for (const [handle, title] of titles) add(handle, title);
  return named;
}

// ------------------------------------------------------------------ more than eight goals (4.b1)
function inside(c) {
  const names = goalsOf(c.drafts());
  const held = c.held && Array.isArray(c.held.value) ? c.held.value : [];
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const folded = new Map(held.filter((e) => e && e.item && e.inside).map((e) => [e.item, e.inside]));
  const later = new Set(); // set aside with `Not now, later`: gone from this screen, parked as ideas by the service
  const sending = new Set(); // names whose key was tapped and not answered yet
  let picking = null; // the name being put inside another one
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const titleOf = (h) => (names.find((n) => n.handle === h) || {}).title || h;
  const node = el("div", null, { class: "sbnames" });
  const list = el("ul", null, { class: "sblist-names" });
  const chooser = el("div", null, { class: "sbpick" });
  const remaining = () => names.filter((n) => !folded.has(n.handle) && !later.has(n.handle)).length;
  const save = () => {
    c.queue(c.cur.qid, c.cur.item, { value: [...folded].map(([item, inside_]) => ({ item, inside: inside_ })) });
    c.flush();
  };
  const paint = () => {
    // the question's own line (`Eight fit around the centre...`) goes once eight remain
    const head = remaining() <= 8 && node.parentElement ? node.parentElement.querySelector(":scope > .stext") : null;
    if (head) head.remove();
    list.replaceChildren();
    for (const n of names) {
      if (later.has(n.handle)) continue;
      const li = el("li", null, { class: "sbrow", role: "group", "aria-label": n.title });
      li.append(el("span", n.title, { class: "swords" }));
      if (folded.has(n.handle)) {
        li.append(el("span", `inside ${titleOf(folded.get(n.handle))}`, { class: "sremind" }));
        const undo = el("button", WORDS.undo, { type: "button", class: "skey low" });
        c.press(undo);
        undo.addEventListener("click", () => {
          folded.delete(n.handle);
          save();
          paint();
        });
        li.append(undo);
      } else {
        const inner = el("button", WORDS.inside, { type: "button", class: "skey low", "aria-pressed": String(picking === n.handle) });
        c.press(inner);
        inner.addEventListener("click", () => {
          picking = picking === n.handle ? null : n.handle;
          paint();
        });
        const park = el("button", WORDS.later, { type: "button", class: "skey low" });
        c.press(park);
        park.addEventListener("click", async () => {
          if (sending.has(n.handle)) return; // one call for one tap
          sending.add(n.handle);
          if (picking === n.handle) picking = null;
          later.add(n.handle); // the name leaves at once; it comes back only if the service did not take it
          paint();
          c.change();
          const out = await parkIdea(n.title);
          sending.delete(n.handle);
          if (out.ok) return;
          later.delete(n.handle);
          paint();
          c.change();
          c.problem(out.message);
        });
        li.append(inner, park);
      }
      list.append(li);
    }
    chooser.replaceChildren();
    if (picking) {
      chooser.append(el("p", `${WORDS.insideWhich}`, { class: "sbcap" }));
      const row = el("div", null, { class: "stiles", role: "group", "aria-label": WORDS.insideWhich });
      for (const n of names) {
        if (n.handle === picking || folded.has(n.handle) || later.has(n.handle)) continue;
        const tile = el("button", n.title, { type: "button", class: "stile" });
        c.press(tile);
        tile.addEventListener("click", () => {
          folded.set(picking, n.handle);
          picking = null;
          save();
          paint();
          c.change();
        });
        row.append(tile);
      }
      chooser.append(row);
    }
  };
  paint();
  node.append(list, chooser);
  // a name set aside before (the screen was left and opened again) is already parked: it does not come back
  ideasSetAside().then((ideas) => {
    if (!ideas) return;
    const parked = [...ideas.values()];
    let changed = false;
    for (const n of names) {
      const at = parked.indexOf(n.title);
      if (at < 0 || folded.has(n.handle)) continue;
      parked.splice(at, 1);
      if (!later.has(n.handle)) changed = true;
      later.add(n.handle);
    }
    if (!changed) return; // nothing new: the screen is left as it is
    paint();
    c.change();
  });
  const ok = () => remaining() <= 8; // the person goes on once eight or fewer stay around the centre
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  return { node, complete: ok, mayLeave: ok, canEnd: () => true, focus: () => node.querySelector("button") && node.querySelector("button").focus(), first: () => node.querySelector("button") };
}

// ------------------------------------------------------------------ placing each goal on the block (4.6)
function place(c) {
  const goals = goalsOf(c.drafts());
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const held = objectOf(c.held && c.held.value);
  const map = {}; // handle -> position 1 to 8
  for (const g of goals) if (Number.isInteger(held[g.handle]) && SPOT[held[g.handle]]) map[g.handle] = held[g.handle];
  let selected = null;
  const node = el("div", null, { class: "sbplace-box" });
  const chips = el("div", null, { class: "stiles sbchips", role: "group", "aria-label": WORDS.toPlace });
  const block = el("section", null, { id: "draft-block", class: "dblock", "aria-label": WORDS.blockLabel });
  const grid = el("div", null, { class: "dbgrid", role: "group", "aria-label": WORDS.blockGrid });
  const tiles = el("div", null, { class: "stiles sblist", role: "group", "aria-label": WORDS.group });
  block.append(el("h2", WORDS.blockHead, { class: "dbhead" }), grid);
  node.append(chips, block, tiles);
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const titleOf = (h) => (goals.find((g) => g.handle === h) || {}).title || "";
  const taken = () => new Map(Object.entries(map).map(([h, p]) => [p, h]));
  function put(n) {
    if (!selected || taken().has(n)) return; // one goal to a position
    map[selected] = n;
    selected = null;
    c.queue(c.cur.qid, c.cur.item, { value: { ...map } });
    c.flush();
    paint();
    c.change();
  }
  function paint() {
    const used = taken();
    chips.replaceChildren();
    for (const g of goals) {
      if (map[g.handle]) continue;
      const chip = el("button", g.title, { type: "button", class: "stile", "data-goal": g.handle, "aria-pressed": String(selected === g.handle) });
      c.press(chip);
      chip.addEventListener("click", () => {
        selected = selected === g.handle ? null : g.handle;
        paint();
      });
      chips.append(chip);
    }
    grid.replaceChildren();
    const at = (n, row, col) => {
      n.style.gridRow = String(row);
      n.style.gridColumn = String(col);
      grid.append(n);
    };
    for (const p of Object.keys(SPOT)) {
      const [row, col] = SPOT[p];
      if (used.has(Number(p))) {
        const sq = el("div", null, { "data-draft": "true", "data-place": p, class: "dbsq dbdraft" });
        sq.append(icon("target"), el("span", WORDS.draft, { class: "dbword" }), el("span", titleOf(used.get(Number(p))), { class: "dbtitle" }));
        at(sq, row, col);
      } else {
        const sq = el("button", null, { type: "button", "data-empty": "true", "data-place": p, class: "dbsq dbempty sbspot", "aria-label": `${NAMES[p]}, empty` });
        sq.append(icon("plus"));
        sq.addEventListener("click", () => put(Number(p)));
        at(sq, row, col);
      }
    }
    if (c.centreTitle) {
      const sq = el("div", null, { class: "dbsq dbcentre" });
      sq.append(el("span", c.centreTitle, { class: "dbtitle" }));
      at(sq, 2, 2);
    }
    tiles.replaceChildren();
    for (const p of Object.keys(SPOT)) {
      const tile = el("button", NAMES[p], { type: "button", class: "stile" });
      if (used.has(Number(p))) tile.disabled = true;
      c.press(tile);
      tile.addEventListener("click", () => put(Number(p)));
      tiles.append(tile);
    }
  }
  paint();
  // fewer than eight goes on: the ones left out take the lowest free places when the answers are kept
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    return { node, complete: () => true, mayLeave: () => true, canEnd: () => true, focus: () => chips.querySelector("button") && chips.querySelector("button").focus(), first: () => chips.querySelector("button") };
}

const BUILD = { habit, obstacle, dates, inside, place };

// `c`: { q, cur, held, drafts(), holders, longDate, centreTitle, queue, flush, press, change }
export function buildSittingB(shape, c) {
  return BUILD[shape](c);
}
