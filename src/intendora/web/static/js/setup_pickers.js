// The two goal pickers of the first sitting: 4.7 (which goal to start with) and 4.11 (break down another goal, or go to your grid).
// The tiles are the service's own list (`offered`, in its order, the person's own words): this file never works out which goals are kept, live or
// broken down. The shared flow (setup.js) owns the question, the keys and the way on; this file only builds the middle of a screen and says
// whether it is complete. Text is always written through the DOM.

const WORDS = {
  notYet: "Not yet known",
  reason: "Your reason, in one line",
  fewAtATime: "Few at a time works better; it is your choice.", // shown once, when the question carries `say_once`
  noChange: "No change",
  swapReason: "Why this swap, in one line",
  leaned: "Your past successes leaned on",
  groups: { "moved-most": "Moved you most", "make-live": "Make live", park: "Park" },
};
const ADVICE = { few_at_a_time: WORDS.fewAtATime };

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}
const isMarker = (v) => !!v && typeof v === "object" && !Array.isArray(v) && v.not_yet_known === true;
const objectOf = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : {});

// Which of this file's screens a question uses, or null: a pick from a list the service gives.
export function shapeOfPickers(q) {
  if (!q || !Array.isArray(q.offered)) return null;
  if (q.kind === "pick_and_swap") return q.id === "4.9" ? "month" : null;
  if (q.kind !== "pick_from_list") return null;
  return q.id === "4.7" ? "start" : q.id === "4.11" ? "another" : null;
}

// `line` (optional) gives the goal's own line, drawn under its title on the tile
function goalTiles(c, offered, group, choose, line, extra) {
  const row = el("div", null, { class: "stiles", role: "group", "aria-label": group, ...(extra || {}) });
  const tiles = new Map();
  for (const goal of offered) {
    const tile = el("button", goal.title, { type: "button", class: "stile", "data-goal": goal.id, "aria-pressed": "false" });
    const words = line ? line(goal) : null;
    if (words) tile.append(el("span", words, { class: "sline" }));
    c.press(tile);
    tile.addEventListener("click", () => choose(goal.id));
    tiles.set(goal.id, tile);
    row.append(tile);
  }
  return { row, tiles };
}

// ------------------------------------------------------------------ 4.7 which goal to start with: one goal (or `Not yet known`) and a reason in one line
function start(c) {
  const offered = c.q.offered.filter((g) => g && typeof g.id === "string");
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const held = objectOf(c.held && c.held.value);
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  let marked = isMarker(c.held && c.held.value);
  let picked = !marked && offered.some((g) => g.id === held.item) ? held.item : null;
  let because = typeof held.because === "string" ? held.because : "";

  const node = el("div", null, { class: "scpicker" });
  const { row, tiles } = goalTiles(c, offered, c.q.text, (id) => {
    picked = picked === id ? null : id;
    marked = false;
    paint();
    c.change();
  });
  const field = el("textarea", null, { rows: "2", class: "pit", enterkeyhint: "done", autocapitalize: "sentences", autocomplete: "off", "aria-label": WORDS.reason });
  field.value = because;
  const value = () => (picked ? { item: picked, because: because.trim() === "" ? { not_yet_known: true } : because } : null);
  field.addEventListener("input", () => {
    because = field.value;
    if (picked) c.queue(c.cur.qid, c.cur.item, { value: value() });
  });
  field.addEventListener("focus", () => field.scrollIntoView({ block: "center", behavior: "smooth" }));
  const toggle = c.key(WORDS.notYet, () => {
    marked = !marked;
    if (marked) picked = null;
    paint();
    c.change();
  }, "tile", { "aria-pressed": String(marked) });
  function paint() {
    for (const [id, tile] of tiles) tile.setAttribute("aria-pressed", String(picked === id));
    toggle.setAttribute("aria-pressed", String(marked));
  }
  node.append(row, toggle, field);
  paint();
  const complete = () => marked || picked !== null;
  return {
    node,
    complete,
    mayLeave: complete,
    canEnd: () => true,
    focus: () => (tiles.values().next().value || toggle).focus(),
    first: () => tiles.values().next().value || toggle,
    beforeNext: async () => {
      if (!complete()) return false;
      c.queue(c.cur.qid, c.cur.item, { value: marked ? { not_yet_known: true } : value() });
      return c.flush();
    },
  };
}

// ------------------------------------------------------------------ 4.11 break down another goal, or go to your grid
function another(c) {
  const offered = c.q.offered.filter((g) => g && typeof g.id === "string");
  const gridWords = (c.q.choices || [])[0];
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const held = objectOf(c.held && c.held.value);
  let picked = offered.some((g) => g.id === held.item) ? held.item : null;
  let grid = !!gridWords && held.choice === gridWords;

  const node = el("div", null, { class: "scpicker" });
  const { row, tiles } = goalTiles(c, offered, c.q.text, (id) => {
    picked = picked === id ? null : id;
    grid = false;
    paint();
    c.change();
  });
  const gridKey = gridWords
    ? c.key(gridWords, () => {
        grid = !grid;
        if (grid) picked = null;
        paint();
        c.change();
      }, "tile", { "aria-pressed": String(grid) })
    : null;
  function paint() {
    for (const [id, tile] of tiles) tile.setAttribute("aria-pressed", String(picked === id));
    if (gridKey) gridKey.setAttribute("aria-pressed", String(grid));
  }
  node.append(row);
  if (gridKey) node.append(gridKey);
  if (ADVICE[c.q.say_once]) node.append(el("p", ADVICE[c.q.say_once], { class: "swords" }));
  paint();
  const complete = () => grid || picked !== null;
  return {
    node,
    complete,
    mayLeave: complete,
    canEnd: () => true,
    focus: () => (tiles.values().next().value || gridKey).focus(),
    first: () => tiles.values().next().value || gridKey,
    goOn: () => c.follow(),
    beforeNext: async () => {
      if (!complete()) return false;
      c.queue(c.cur.qid, c.cur.item, { value: grid ? { choice: gridWords } : { item: picked } });
      return c.flush();
    },
  };
}

// ------------------------------------------------------------------ 4.9 the month's choice: which live goal moved you most, and one swap (a waiting goal goes live, a live goal waits), or no change
function month(c) {
  const offered = c.q.offered.filter((g) => g && typeof g.id === "string");
  const live = offered.filter((g) => g.live === true);
  const waiting = offered.filter((g) => g.live === false);
  const ids = (list) => new Set(list.map((g) => g.id));
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const held = objectOf(c.held && c.held.value);
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const heldAnswer = c.held && c.held.value && !isMarker(c.held.value) && typeof c.held.value === "object";
  const pick = { "moved-most": ids(live).has(held.moved_most) ? held.moved_most : null, "make-live": ids(waiting).has(held.make_live) ? held.make_live : null, park: ids(live).has(held.park) ? held.park : null };
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  let marked = isMarker(c.held && c.held.value);
  let none = !!heldAnswer && !pick["make-live"] && !pick.park;
  let because = typeof held.reason === "string" ? held.reason : "";

  const node = el("div", null, { class: "scpicker" });
  if (Array.isArray(c.q.foundations) && c.q.foundations.length) {
    node.append(el("p", `${WORDS.leaned}: ${c.q.foundations.join(", ")}.`, { class: "swords", "data-line": "foundations" }));
  }
  const rows = {};
  const tiles = {};
  const sources = { "moved-most": [live, (g) => g.leverage], "make-live": [waiting, (g) => g.say_no], park: [live, null] };
  for (const name of Object.keys(sources)) {
    const [list, line] = sources[name];
    const made = goalTiles(c, list, WORDS.groups[name], (id) => {
      pick[name] = pick[name] === id ? null : id;
      if (name !== "moved-most" && pick[name]) none = marked = false;
      paint();
      c.change();
    }, line, { "data-group": name });
    rows[name] = made.row;
    tiles[name] = made.tiles;
    node.append(el("p", WORDS.groups[name], { class: "swords" }), made.row);
  }
  const field = el("textarea", null, { rows: "2", class: "pit", enterkeyhint: "done", autocapitalize: "sentences", autocomplete: "off", "aria-label": WORDS.swapReason });
  field.value = because;
  const swapped = () => !!(pick["make-live"] && pick.park);
  const value = () => {
    if (marked) return { not_yet_known: true };
    const text = because.trim() === "" ? null : because;
    return swapped()
      ? { moved_most: pick["moved-most"], make_live: pick["make-live"], park: pick.park, reason: text }
      : { moved_most: pick["moved-most"], make_live: null, park: null, reason: null };
  };
  field.addEventListener("input", () => {
    because = field.value;
    if (swapped()) c.queue(c.cur.qid, c.cur.item, { value: value() });
  });
  field.addEventListener("focus", () => field.scrollIntoView({ block: "center", behavior: "smooth" }));
  const noChange = c.key(WORDS.noChange, () => {
    none = !none;
    if (none) {
      marked = false;
      pick["make-live"] = pick.park = null;
    }
    paint();
    c.change();
  }, "tile", { "aria-pressed": String(none) });
  const notYet = c.key(WORDS.notYet, () => {
    marked = !marked;
    if (marked) {
      none = false;
      pick["make-live"] = pick.park = null;
    }
    paint();
    c.change();
  }, "tile", { "aria-pressed": String(marked) });
  function paint() {
    for (const name of Object.keys(tiles)) for (const [id, tile] of tiles[name]) tile.setAttribute("aria-pressed", String(pick[name] === id));
    noChange.setAttribute("aria-pressed", String(none));
    notYet.setAttribute("aria-pressed", String(marked));
    field.hidden = !swapped();
  }
  node.append(noChange, notYet, field);
  paint();
  const complete = () => marked || none || swapped();
  const first = () => (tiles["moved-most"].values().next().value || noChange);
  return {
    node,
    complete,
    mayLeave: complete,
    canEnd: () => true,
    focus: () => first().focus(),
    first,
    beforeNext: async () => {
      if (!complete()) return false;
      c.queue(c.cur.qid, c.cur.item, { value: value() });
      return c.flush();
    },
  };
}

const BUILD = { start, another, month };

export function buildPickers(shape, c) {
  return BUILD[shape](c);
}
