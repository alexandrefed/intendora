// The screens of Sitting C part 1 that come after the first Step (script 2.0, Session 5 and its next-step-unclear part): what to start this week
// with a date for each pick (5.9), this week's Quest (5.7), and the first Step of a block whose eight places are all taken (5.6, the full block).
// The shared flow (setup.js) owns the question, the saving, the keys and the way on; this file only builds the middle of a screen and says
// whether it is complete. The first Step of a block that still has a free place stays in sitting_c1.js. Text is always written through the DOM.
import { itemsOfList, draftValue } from "./sitting_c1.js";

const WORDS = {
  notYet: "Not yet known",
  pickLabel: "What you will start this week",
  dateOf: "Date for",
  pickedHead: "Your picks, in the order you chose them",
  questTitle: "The Quest",
  questResult: "The result, in one line",
  questSteps: "Its Steps, one on each line",
  stepLabel: "The first Step",
  full: "Some of these belong under a new middle Goal.",
  group: "Group some under a new middle Goal",
  wait: "Keep it off the grid until a position frees",
  swap: "Swap it with one already placed",
  swapLabel: "The nodes already placed around the related Goal",
};
const ISO = /^\d{4}-\d{2}-\d{2}$/;
const OWN = { "5.9": "picks", "5.7": "quest" };

// Which of this file's screens a question uses, or null. `blockIsFull()` says whether every one of the eight places of the related Goal's block is taken.
export function shapeOfC3(q, blockIsFull) {
  if (!q) return null;
  if (q.id === "5.6" && blockIsFull && blockIsFull()) return "fullstep";
  return OWN[q.id] || null;
}

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}
const blank = (v) => typeof v !== "string" || v.trim() === "";
const objectOf = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : {});
const isMarker = (v) => v && typeof v === "object" && !Array.isArray(v) && v.not_yet_known === true;

// ------------------------------------------------------------------ 5.9 what I start this week: the once items, picked in order, each with a date
function picks(c) {
  const crossedDraft = draftValue(c, "5.1b", "0");
  const crossed = new Set(Array.isArray(crossedDraft) ? crossedDraft : []);
  const items = itemsOfList(c).filter((i) => draftValue(c, "5.2", i.handle) === "once" && !crossed.has(i.handle));
  const wordsOf = new Map(items.map((i) => [i.handle, i.words]));
  const heldList = c.held && Array.isArray(c.held.value) ? c.held.value : [];
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  let marked = isMarker(c.held && c.held.value);
  // the order tapped is the order kept: `picked` is that order, each with the date typed so far
  let picked = heldList.filter((p) => p && wordsOf.has(p.item)).map((p) => ({ item: p.item, due: ISO.test(p.due_date) ? p.due_date : "" }));

  const node = el("div", null, { class: "scpicks" });
  const tilesRow = el("div", null, { class: "stiles sclisttiles", role: "group", "aria-label": WORDS.pickLabel });
  const rows = el("div", null, { class: "scpicked" });
  const tiles = new Map();
  const dated = () => picked.length > 0 && picked.every((p) => ISO.test(p.due));
  const complete = () => marked || dated();
  const save = (now) => {
    if (!dated()) return; // a pick with no date is not a draft: the service refuses it
    c.queue(c.cur.qid, c.cur.item, { value: picked.map((p) => ({ item: p.item, due_date: p.due })) });
    if (now) c.flush();
  };
  const paintRows = () => {
    rows.replaceChildren();
    for (const p of picked) {
      const row = el("div", null, { "data-picked": p.item, class: "scpick" });
      const date = el("input", null, { type: "date", autocomplete: "off", enterkeyhint: "done", class: "pit sbdate", "aria-label": `${WORDS.dateOf} ${wordsOf.get(p.item)}` });
      date.value = p.due;
      date.addEventListener("input", () => {
        p.due = date.value;
        if (marked) {
          marked = false;
          toggle.setAttribute("aria-pressed", "false");
        }
        save(false);
        c.change();
      });
      row.append(el("p", wordsOf.get(p.item), { class: "swords scwords" }), date);
      rows.append(row);
    }
    for (const [handle, tile] of tiles) tile.setAttribute("aria-pressed", String(picked.some((p) => p.item === handle)));
  };
  for (const item of items) {
    const tile = el("button", item.words, { type: "button", class: "stile scitem", "data-pick": item.handle, "aria-pressed": "false" });
    c.press(tile);
    tile.addEventListener("click", () => {
      const at = picked.findIndex((p) => p.item === item.handle);
      if (at >= 0) picked.splice(at, 1);
      else picked.push({ item: item.handle, due: "" });
      if (marked) {
        marked = false;
        toggle.setAttribute("aria-pressed", "false");
      }
      paintRows();
      save(true); // the pick taken back is also gone from the draft
      c.change();
    });
    tiles.set(item.handle, tile);
    tilesRow.append(tile);
  }
  const toggle = c.key(WORDS.notYet, () => {
    marked = !marked;
    toggle.setAttribute("aria-pressed", String(marked));
    if (marked) {
      picked = [];
      paintRows();
      c.queue(c.cur.qid, c.cur.item, { value: { not_yet_known: true } });
      c.flush();
    }
    c.change();
  }, "tile", { "aria-pressed": String(marked) });
  node.append(tilesRow, rows, toggle);
  paintRows();
  return {
    node,
    complete,
    mayLeave: complete,
    canEnd: () => true,
    focus: () => {
      const undated = rows.querySelector("input:not([value])") || [...rows.querySelectorAll("input")].find((i) => !i.value);
      (undated || tilesRow.querySelector("button") || toggle).focus();
    },
    first: () => tilesRow.querySelector("button") || toggle,
    beforeNext: async () => complete(),
  };
}

// ------------------------------------------------------------------ 5.7 this week's Quest: a title, its result in one line, its Steps one on each line
function quest(c) {
  const held = c.held ? c.held.value : null;
  const v = objectOf(held);
  let marked = isMarker(held);
  const node = el("div", null, { class: "sbfields scquest" });
  const inputs = {};
  const make = (name, caption, input) => {
    const wrap = el("div", null, { "data-field": name, class: "sblabel scfield" });
    input.setAttribute("aria-label", caption);
    input.addEventListener("focus", () => input.scrollIntoView({ block: "center", behavior: "smooth" }));
    input.addEventListener("input", () => {
      if (marked) {
        marked = false;
        toggle.setAttribute("aria-pressed", "false");
      }
      sync();
    });
    inputs[name] = input;
    wrap.append(el("span", caption, { class: "sbcap" }), input);
    return wrap;
  };
  const title = el("input", null, { type: "text", autocomplete: "off", autocapitalize: "sentences", enterkeyhint: "next", class: "pit" });
  const result = el("input", null, { type: "text", autocomplete: "off", autocapitalize: "sentences", enterkeyhint: "next", class: "pit" });
  const steps = el("textarea", null, { rows: "5", autocomplete: "off", autocapitalize: "sentences", enterkeyhint: "enter", class: "pit" });
  if (typeof v.title === "string") title.value = v.title;
  if (typeof v.result === "string") result.value = v.result;
  if (Array.isArray(v.steps)) steps.value = v.steps.filter((s) => typeof s === "string").join("\n");
  const lines = () => steps.value.split("\n").map((l) => l.trim()).filter(Boolean);
  const whole = () => !blank(title.value) && !blank(result.value) && lines().length > 0;
  const complete = () => marked || whole();
  function sync() {
    if (whole()) c.queue(c.cur.qid, c.cur.item, { value: { title: title.value.trim(), result: result.value.trim(), steps: lines() } }); // less is not a draft
    c.change();
  }
  const toggle = c.key(WORDS.notYet, () => {
    marked = !marked;
    toggle.setAttribute("aria-pressed", String(marked));
    if (marked) {
      title.value = "";
      result.value = "";
      steps.value = "";
      c.queue(c.cur.qid, c.cur.item, { value: { not_yet_known: true } });
      c.flush();
    }
    c.change();
  }, "tile", { "aria-pressed": String(marked) });
  node.append(make("title", WORDS.questTitle, title), make("result", WORDS.questResult, result), make("steps", WORDS.questSteps, steps), toggle);
  return {
    node,
    complete,
    mayLeave: complete,
    canEnd: () => true,
    focus: () => (blank(title.value) ? title : blank(result.value) ? result : steps).focus(),
    first: () => title,
    beforeNext: async () => complete(),
  };
}

// ------------------------------------------------------------------ 5.6 the first Step of a block whose eight places are all taken
// What the tap of `Group some under a new middle Goal` does: it announces the choice for the Goal whose block is full; another feature owns the screen and the write.
// The Step is not complete until another way is chosen.
const groupUnderMiddleGoal = (parentId) => document.dispatchEvent(new CustomEvent("intendora:group-middle", { detail: { parent_id: parentId } }));
// What `Keep it off the grid until a position frees` sends: the Step with no position, `{title, waiting: true}`.
const waitingDraft = (title) => ({ title, waiting: true });
// What a tap on a placed node sends: the Step at that node's position, `{title, position, swap: true}`.
const swapDraft = (title, position) => ({ title, position, swap: true });

function fullstep(c) {
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const held = objectOf(c.held && c.held.value);
  const placed = c.placed();
  let mode = held.waiting === true ? "wait" : held.swap === true ? "swap" : null;
  let position = held.swap === true && Number.isInteger(held.position) ? held.position : null;
  const field = el("textarea", null, { rows: "3", autocomplete: "off", autocapitalize: "sentences", enterkeyhint: "enter", class: "pit", "aria-label": WORDS.stepLabel });
  if (c.textId) field.setAttribute("aria-labelledby", c.textId);
  if (typeof held.title === "string") field.value = held.title;
  field.addEventListener("focus", () => field.scrollIntoView({ block: "center", behavior: "smooth" }));
  const node = el("div", null, { class: "sbplace-box scfull" });
  const keys = {};
  const swapRow = el("div", null, { class: "stiles sclisttiles", role: "group", "aria-label": WORDS.swapLabel });
  const swapTiles = {};
  const complete = () => !blank(field.value) && (mode === "wait" || (mode === "swap" && position !== null));
  const save = (now) => {
    if (!complete()) return;
    c.queue(c.cur.qid, c.cur.item, { value: mode === "wait" ? waitingDraft(field.value) : swapDraft(field.value, position) });
    if (now) c.flush();
  };
  const paint = () => {
    for (const name of Object.keys(keys)) keys[name].setAttribute("aria-pressed", String(mode === name));
    swapRow.hidden = mode !== "swap";
    for (const p of Object.keys(swapTiles)) swapTiles[p].setAttribute("aria-pressed", String(mode === "swap" && Number(p) === position));
    c.change();
  };
  const choose = (name) => {
    mode = mode === name ? null : name;
    if (mode === "group") groupUnderMiddleGoal(c.scope());
    if (mode !== "swap") position = null;
    paint();
    save(true);
  };
  keys.group = c.key(WORDS.group, () => choose("group"), "tile", { "aria-pressed": "false" });
  keys.wait = c.key(WORDS.wait, () => choose("wait"), "tile", { "aria-pressed": "false" });
  keys.swap = c.key(WORDS.swap, () => choose("swap"), "tile", { "aria-pressed": "false" });
  const choices = el("div", null, { class: "sctiles" });
  choices.append(keys.group, keys.wait, keys.swap);
  for (let p = 1; p <= 8; p += 1) {
    const tile = el("button", placed[p] || "", { type: "button", class: "stile scitem", "data-swap": String(p), "aria-pressed": "false" });
    c.press(tile);
    tile.addEventListener("click", () => {
      position = p;
      paint();
      save(true);
    });
    swapTiles[p] = tile;
    swapRow.append(tile);
  }
  field.addEventListener("input", () => {
    save(false);
    c.change();
  });
  node.append(field, el("p", WORDS.full, { class: "sremind scfulltext" }), choices, swapRow);
  paint();
  return {
    node,
    complete,
    mayLeave: complete,
    canEnd: () => true,
    focus: () => field.focus(),
    first: () => field,
    beforeNext: async () => complete(),
  };
}

const BUILD = { picks, quest, fullstep };

// `c`: the shared flow's context, as for sitting_c1.js, with `placed()`: the title of the node in each taken place (1 to 8) of the related Goal's block.
export function buildSittingC3(shape, c) {
  return BUILD[shape](c);
}
