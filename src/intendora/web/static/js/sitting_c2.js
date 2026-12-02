// Sitting C, part 2: the Habits ranked as tiles (6.1), each Habit as a card that fills while its questions are answered
// (6.3 to 6.5b), and the worst-day list as tiles to tick (6.8). setup.js asks this file for the screen of a question it
// cannot draw as one plain field; everything it saves goes through the `queue` and `flush` of the screen that called it.
import { ideasSetAside, parkIdea } from "./later_ideas.js";

const WORDS = {
  ownHabit: "Another Habit, in your words",
  none: "None",
  oneLine: "One line, if you like",
  days: "Every day",
  times: "Times a day",
  anyTime: "Any time",
  setTimes: "At set times",
  addTime: "Add a time",
  timeLabel: "A time of day, in your words",
  certain: "Certain days",
  monthly: "One day a month",
  nth: { 1: "First", 2: "Second", 3: "Third", 4: "Fourth", "-1": "Last" },
};
const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
const NTH = { 1: "first", 2: "second", 3: "third", 4: "fourth", "-1": "last" };
const CARDED = ["6.3", "6.4", "6.5a", "6.5b", "6.9"]; // the questions asked beside the cards

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}
const isMarker = (v) => v && typeof v === "object" && !Array.isArray(v) && v.not_yet_known === true;
const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

// Which questions are drawn here: 6.1 as tiles to rank, 6.8 as tiles to tick.
export function shapeOf(q) {
  if (q.kind === "rank_list") return "rank";
  if (q.kind === "tick_list" && q.id === "6.8") return "worst";
  if (q.id === "6.5a") return "target";
  if (q.id === "6.5b") return "schedule";
  return null;
}

// ------------------------------------------------------------------ 6.1 and 6.8
export function buildSittingC2(shape, ctx) {
  const built = shape === "target" ? targetScreen(ctx) : shape === "schedule" ? scheduleScreen(ctx) : shape === "rank" ? rankScreen(ctx) : worstScreen(ctx);
  // the rules the screen of setup.js asks of every custom screen: these never end a list, never let an old draft stand for a new answer
  return { ...built, strict: true, mayLeave: () => false, canEnd: () => true, first: () => null };
}

function tile(label, pressed, onTap, press) {
  const b = el("button", label, { type: "button", class: "stile", "aria-pressed": String(pressed) });
  press(b);
  b.addEventListener("click", onTap);
  return b;
}

function rankScreen(ctx) {
  const { q, cur, held, queue, flush, press, unmark } = ctx;
  // 6.1 offers the Session 5 items and a field for one more; a rank_list with served `choices` alone (4.2's foundations) is tiles only, answered as {"title": choice}
  const foundations = !(q.offered_items || []).length && Array.isArray(q.choices) && q.choices.length > 0;
  const offered = foundations ? q.choices.map((c) => ({ number: c, title: c })) : q.offered_items || [];
  const order = []; // the numbers of the Session 5 items (or the served choices) in the order tapped: the place is the rank
  let own = "";
  const value = held && !isMarker(held.value) && Array.isArray(held.value) ? held.value : [];
  for (const e of value) {
    if (!e || typeof e !== "object") continue;
    if (foundations) {
      if (typeof e.title === "string" && offered.some((o) => o.number === e.title) && !order.includes(e.title)) order.push(e.title);
    } else if (e.item !== undefined && e.item !== null) {
      const hit = offered.find((o) => String(o.number) === String(e.item) || o.title === e.item);
      if (hit) order.push(hit.number);
    } else if (typeof e.title === "string") own = e.title;
  }
  const node = el("div", null, { class: "sblist" });
  const row = el("div", null, { class: "stiles", role: "group", "aria-labelledby": `q-${q.id.replace(/[^\w-]/g, "_")}` });
  const tiles = new Map();
  const field = el("input", null, {
    type: "text",
    class: "pit",
    "aria-label": WORDS.ownHabit,
    placeholder: WORDS.ownHabit,
    autocomplete: "off",
    autocapitalize: "sentences",
    enterkeyhint: "done",
  });
  field.value = own;
  const body = () =>
    foundations
      ? order.map((n) => ({ title: n }))
      : [...order.map((n) => ({ item: n })), ...(field.value.trim() ? [{ title: field.value.trim() }] : [])];
  const paint = () => {
    for (const [number, t] of tiles) {
      const place = order.indexOf(number);
      t.setAttribute("aria-pressed", String(place >= 0));
      const rank = t.querySelector(".srank");
      rank.textContent = place >= 0 ? String(place + 1) : "";
    }
  };
  const wraps = new Map();
  const parked = (number) => {
    const at = order.indexOf(number);
    if (at >= 0) order.splice(at, 1);
    const wrap = wraps.get(number);
    if (wrap) wrap.remove();
    wraps.delete(number);
    tiles.delete(number);
    unmark();
    paint();
    if (at >= 0 && order.length) {
      queue(cur.qid, cur.item, { value: body() });
      flush();
    }
  };
  for (const o of offered) {
    const t = tile(o.title, order.includes(o.number), () => {
      const at = order.indexOf(o.number);
      if (at >= 0) order.splice(at, 1);
      else order.push(o.number);
      unmark();
      paint();
      const list = body();
      if (!list.length) return;
      queue(cur.qid, cur.item, { value: list });
      flush();
    }, press);
    t.append(el("span", null, { class: "srank", "aria-hidden": "true" }));
    tiles.set(o.number, t);
    if (!foundations) {
      row.append(t);
      continue;
    }
    // a foundation can be set aside for later: the same park call as 4.b1's names; it leaves the screen and the picks
    const park = el("button", "Not now, later", { type: "button", class: "skey low" });
    press(park);
    let sending = false;
    park.addEventListener("click", async () => {
      if (sending) return; // one call for one tap
      sending = true;
      const out = await parkIdea(o.title);
      sending = false;
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      if (!out.ok) return ctx.problem && ctx.problem(out.message);
      parked(o.number);
    });
    const wrap = el("div", null, { class: "sfound" });
    wrap.append(t, park);
    wraps.set(o.number, wrap);
    row.append(wrap);
  }
  field.addEventListener("input", () => {
    unmark();
    const list = body();
    if (list.length) queue(cur.qid, cur.item, { value: list });
  });
  field.addEventListener("focus", () => field.scrollIntoView({ block: "center", behavior: "smooth" }));
  if (foundations) {
    // a foundation set aside before (the screen was left and opened again) is already parked: it does not come back
    ideasSetAside().then((ideas) => {
      if (!ideas) return;
      const words = [...ideas.values()];
      for (const o of offered) {
        const at = words.indexOf(o.title);
        if (at >= 0 && wraps.has(o.number)) {
          words.splice(at, 1);
          parked(o.number);
        }
      }
    });
  }
  if (offered.length) node.append(row);
  if (!foundations) node.append(field);
  paint();
  return {
    node,
    complete: () => order.length > 0 || (!foundations && field.value.trim() !== ""),
    clear: () => {
      order.length = 0;
      field.value = "";
      paint();
    },
    focus: () => (offered.length ? tiles.values().next().value : field).focus(),
  };
}

function worstScreen(ctx) {
  const { cur, held, queue, flush, press, unmark, habits } = ctx;
  const ticked = new Set();
  let none = false;
  let note = "";
  const value = held && !isMarker(held.value) && held.value && typeof held.value === "object" ? held.value : null;
  if (value) {
    for (const h of Array.isArray(value.ticked) ? value.ticked : []) ticked.add(h);
    note = typeof value.note === "string" ? value.note : "";
    none = ticked.size === 0 && note === "";
  }
  const node = el("div", null, { class: "sblist" });
  const row = el("div", null, { class: "stiles", role: "group" });
  const tiles = new Map();
  const noneKey = tile(WORDS.none, none, () => {
    ticked.clear();
    none = true;
    unmark();
    paint();
    save();
  }, press);
  const field = el("input", null, {
    type: "text",
    class: "pit",
    "aria-label": WORDS.oneLine,
    placeholder: WORDS.oneLine,
    autocomplete: "off",
    autocapitalize: "sentences",
    enterkeyhint: "done",
  });
  field.value = note;
  const paint = () => {
    for (const [id, t] of tiles) t.setAttribute("aria-pressed", String(ticked.has(id)));
    noneKey.setAttribute("aria-pressed", String(none));
  };
  const save = () => {
    queue(cur.qid, cur.item, { value: { ticked: [...ticked], note: field.value.trim() || null } });
    flush();
  };
  for (const h of habits) {
    const t = tile(h.title, ticked.has(h.id), () => {
      if (ticked.has(h.id)) ticked.delete(h.id);
      else ticked.add(h.id);
      none = false;
      unmark();
      paint();
      save();
    }, press);
    tiles.set(h.id, t);
    row.append(t);
  }
  row.append(noneKey);
  field.addEventListener("input", () => {
    unmark();
    queue(cur.qid, cur.item, { value: { ticked: [...ticked], note: field.value.trim() || null } });
  });
  field.addEventListener("focus", () => field.scrollIntoView({ block: "center", behavior: "smooth" }));
  node.append(row, field);
  return {
    node,
    complete: () => ticked.size > 0 || none || field.value.trim() !== "",
    clear: () => {
      ticked.clear();
      none = false;
      field.value = "";
      paint();
    },
    focus: () => noneKey.focus(),
  };
}

// A small relief key (not a tile): the keys that add something.
function lowKey(label, onTap, press) {
  const b = el("button", label, { type: "button", class: "skey low" });
  press(b);
  b.addEventListener("click", onTap);
  return b;
}
const pick = (tiles, chosen) => {
  for (const [id, t] of tiles) t.setAttribute("aria-pressed", String(id === chosen));
};
const plainField = (label, attrs) =>
  el("input", null, { class: "pit", "aria-label": label, autocomplete: "off", enterkeyhint: "done", ...(attrs || {}) });

// 6.5a: how many times a day, as a count or at set times of the person's own naming.
function targetScreen(ctx) {
  const { cur, held, queue, flush, press, unmark } = ctx;
  let mode = null; // "count" | "time_slots"
  const slots = [];
  let count = "";
  const v = held && !isMarker(held.value) && held.value && typeof held.value === "object" ? held.value : null;
  if (v && (v.mode === "count" || v.mode === "time_slots")) {
    mode = v.mode;
    if (mode === "count") count = String(v.daily_target ?? "");
    else for (const t of Array.isArray(v.time_slots) ? v.time_slots : []) slots.push(String(t));
  }
  const node = el("div", null, { class: "sblist" });
  const tiles = new Map();
  const row = el("div", null, { class: "stiles", role: "group" });
  const number = plainField(WORDS.times, { type: "number", inputmode: "numeric", min: "1", step: "1" });
  number.value = count;
  const slotBox = el("div", null, { class: "sblist" });
  const slotInputs = [];
  const named = () => slotInputs.map((i) => i.value.trim()).filter(Boolean);
  const body = () => {
    if (mode === "count") {
      const n = Number(number.value);
      return Number.isInteger(n) && n >= 1 ? { daily_target: n, mode: "count", time_slots: [] } : null;
    }
    const list = named();
    return mode === "time_slots" && list.length ? { daily_target: list.length, mode: "time_slots", time_slots: list } : null;
  };
  const save = (now) => {
    const b = body();
    if (!b) return;
    queue(cur.qid, cur.item, { value: b });
    if (now) flush();
  };
  const addSlot = (text) => {
    const input = plainField(`${WORDS.timeLabel}`, { type: "text", "data-slot": "", autocapitalize: "sentences" });
    input.value = text || "";
    input.addEventListener("input", () => {
      unmark();
      save(false);
    });
    slotInputs.push(input);
    slotBox.insertBefore(input, addKey);
    return input;
  };
  const addKey = lowKey(WORDS.addTime, () => addSlot("").focus(), press);
  slotBox.append(addKey);
  const paint = () => {
    pick(tiles, mode);
    number.hidden = mode === "time_slots";
    slotBox.hidden = mode !== "time_slots";
  };
  for (const [id, label] of [["count", WORDS.anyTime], ["time_slots", WORDS.setTimes]]) {
    const t = tile(label, mode === id, () => {
      mode = id;
      unmark();
      if (id === "time_slots" && !slotInputs.length) addSlot("");
      paint();
      save(true);
    }, press);
    tiles.set(id, t);
    row.append(t);
  }
  for (const t of slots) addSlot(t);
  number.addEventListener("input", () => {
    unmark();
    save(false);
  });
  node.append(row, number, slotBox);
  paint();
  return {
    node,
    complete: () => body() !== null,
    clear: () => {
      mode = null;
      number.value = "";
      for (const i of slotInputs) i.value = "";
      paint();
    },
    focus: () => (mode === "time_slots" && slotInputs.length ? slotInputs[0] : mode === "count" ? number : tiles.values().next().value).focus(),
  };
}

// 6.5b: every day, certain weekdays, or one weekday of the month.
function scheduleScreen(ctx) {
  const { cur, held, queue, flush, press, unmark } = ctx;
  let mode = null; // "daily" | "weekdays" | "monthly"
  const days = new Set();
  let nth = null;
  let day = null;
  const v = held && !isMarker(held.value) && held.value && typeof held.value === "object" ? held.value : null;
  if (v && v.kind === "daily") mode = "daily";
  else if (v && v.kind === "weekdays") {
    mode = "weekdays";
    for (const d of Array.isArray(v.weekdays) ? v.weekdays : []) days.add(d);
  } else if (v && v.kind === "monthly") {
    mode = "monthly";
    nth = v.nth;
    day = v.weekday;
  }
  const node = el("div", null, { class: "sblist" });
  const kinds = new Map();
  const kindRow = el("div", null, { class: "stiles", role: "group" });
  const dayRow = el("div", null, { class: "stiles", role: "group" });
  const nthRow = el("div", null, { class: "stiles", role: "group" });
  const dayTiles = new Map();
  const nthTiles = new Map();
  const body = () => {
    if (mode === "daily") return { kind: "daily" };
    if (mode === "weekdays" && days.size) return { kind: "weekdays", weekdays: WEEKDAYS.filter((d) => days.has(d)) };
    if (mode === "monthly" && nth !== null && day) return { kind: "monthly", nth, weekday: day };
    return null;
  };
  const paint = () => {
    pick(kinds, mode);
    dayRow.hidden = mode !== "weekdays" && mode !== "monthly";
    nthRow.hidden = mode !== "monthly";
    for (const [d, t] of dayTiles) t.setAttribute("aria-pressed", String(mode === "monthly" ? d === day : days.has(d)));
    for (const [n, t] of nthTiles) t.setAttribute("aria-pressed", String(n === String(nth)));
  };
  const save = () => {
    unmark();
    paint();
    const b = body();
    if (!b) return;
    queue(cur.qid, cur.item, { value: b });
    flush();
  };
  for (const [id, label] of [["daily", WORDS.days], ["weekdays", WORDS.certain], ["monthly", WORDS.monthly]]) {
    const t = tile(label, mode === id, () => {
      mode = id;
      save();
    }, press);
    kinds.set(id, t);
    kindRow.append(t);
  }
  for (const [n, label] of Object.entries(WORDS.nth)) {
    const t = tile(label, false, () => {
      nth = Number(n);
      save();
    }, press);
    nthTiles.set(n, t);
    nthRow.append(t);
  }
  for (const d of WEEKDAYS) {
    const t = tile(cap(d), false, () => {
      if (mode === "monthly") day = d;
      else if (days.has(d)) days.delete(d);
      else days.add(d);
      save();
    }, press);
    dayTiles.set(d, t);
    dayRow.append(t);
  }
  node.append(kindRow, nthRow, dayRow);
  paint();
  return {
    node,
    complete: () => body() !== null,
    clear: () => {
      mode = null;
      days.clear();
      nth = null;
      day = null;
      paint();
    },
    focus: () => kinds.values().next().value.focus(),
  };
}

// The Habits just created, to tick at 6.8: the Habit squares of the day.
export function habitsOfDay(day) {
  return (day.nodes || []).filter((n) => n.type === "habit").map((n) => ({ id: n.node_id, title: n.title || "" }));
}

// ------------------------------------------------------------------ the cards
function slotsIn(value) {
  if (!value || typeof value !== "object") return "";
  const slots = Array.isArray(value.time_slots) ? value.time_slots.filter((s) => typeof s === "string" && s) : [];
  if (slots.length) return slots.join(", ");
  if (typeof value.daily_target === "number") return value.daily_target === 1 ? "Once a day" : `${value.daily_target} times a day`;
  return "";
}
function daysIn(value) {
  if (!value || typeof value !== "object") return "";
  if (value.kind === "daily") return WORDS.days;
  if (value.kind === "weekdays" && Array.isArray(value.weekdays)) {
    return WEEKDAYS.filter((d) => value.weekdays.includes(d)).map(cap).join(", ");
  }
  if (value.kind === "monthly" && value.weekday) return `${cap(NTH[String(value.nth)] || "")} ${cap(value.weekday)}`.trim();
  return "";
}
const texts = (value) => (typeof value === "string" ? value.trim() : "");

// The Habits this goal chose at 6.1, in 6.1's order: a numbered item has the handle 6.3 uses, a typed title the handle of its place.
export function chosenHabits(drafts, scope, titles) {
  const chosen = drafts.find((d) => d.question === "6.1" && Array.isArray(d.value));
  const list = [];
  if (!chosen) return list;
  chosen.value.forEach((e, i) => {
    if (!e || typeof e !== "object") return;
    if (e.item !== undefined && /^\d+$/.test(String(e.item))) {
      const handle = `draft:${scope}|5.1|${e.item}`;
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      list.push({ handle, id: handle, title: e.title || (titles || {})[handle] || String(e.item) });
    } else if (typeof e.title === "string") list.push({ handle: `new:6.1.${i + 1}`, id: `new:6.1.${i + 1}`, title: e.title });
  });
  return list;
}

// One card per Habit chosen at 6.1, in its order: the ones asked about beside the question that is on screen.
// `ctx`: { q, cur, scope, drafts (array), titles }. Returns null when the question is not asked beside cards or nothing was chosen.
export function habitCards(ctx) {
  const { q, cur, scope, drafts, titles } = ctx;
  if (!CARDED.includes(q.id)) return null;
  const list = chosenHabits(drafts, scope, titles);
  if (!list.length) return null;
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const answer = (qid, handle) => (drafts.find((d) => d.question === qid && d.item === handle && d.status !== "skipped") || {}).value;
  const wrap = el("div", null, { class: "shabits" });
  for (const h of list) {
    const box = el("div", null, { "data-habit-card": h.handle, class: "shabit" });
    if (cur.item === h.handle) box.setAttribute("aria-current", "true");
    box.append(el("p", h.title, { class: "shtitle" }));
    const fields = [
      ["minimum", "6.3", texts(answer("6.3", h.handle)), "Smallest version"],
      ["when_where", "6.4", texts(answer("6.4", h.handle)), "When and where"],
      ["target", "6.5a", slotsIn(answer("6.5a", h.handle)), "How often a day"],
      ["days", "6.5b", daysIn(answer("6.5b", h.handle)), "Days"],
    ];
    for (const [name, , shown, label] of fields) {
      if (!shown) continue;
      const line = el("div", null, { class: "shline" });
      line.append(el("span", label, { class: "shcap" }), el("span", shown, { "data-field": name, class: "shval" }));
      box.append(line);
    }
    wrap.append(box);
  }
  return wrap;
}
