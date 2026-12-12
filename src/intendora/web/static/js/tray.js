// GR43, direction C "Today Tray": today's squares (the ones with a count today: Habits, Steps, Quests, Milestones with a next step) as large
// keys in a tray under the board. The next one is raised (a ring, a larger key) and carries the green Done key; pressing any other key opens its
// panel. A key is a square: `paintSquare` draws it, so its face, its wall and its height (rising with the day's count) are the board's own,
// ONE element with the wall in its box-shadow, never two stacked layers. The tray is a view of the day already on the page: it asks the
// server for nothing.
import { paintSquare, readTheme, keyDrawing } from "./square.js";
import { byWords, doneKey, press, sizeWords, weekWords } from "./panel.js";
import { ICONS, VIEWBOX } from "./icons.js";

const RING = ["4-4", "4-5", "4-6", "5-6", "6-6", "6-5", "6-4", "5-4"]; // the eight places around the main goal, where its pillars stand
const COUNTED = new Set(["habit", "step", "quest", "milestone"]);
const QUIET = new Set(["parked", "resting"]);
const EMPTY_LINE = "Nothing scheduled today";
const NOTHING_MORE = "Nothing more for today";
const COMING_UP = "Coming up";
const WAITING = "Waiting, no day yet";
const KEPT = "Kept for later";
const FIRST_HINT = "Tap to see why";
const NOT_TODAY = "Not today";
const COPIED = "Copied";
const COPY_MESSAGE = "Copy the message";
const COPY_FOR_AI = "Copy a message for your AI";
export const morningMessage = "Good morning. Open Intendora, tell me where we are and what is next.";
// "Nothing ready under <pillar>. Your AI can find the next step with you." when the graph holds no open Step at all; "Nothing more for today" when a
// Step is still open somewhere (the plain sentence is only for a graph with no Step and no pillar line to say); else the plain line.
export const quietLine = (pillars, waiting = 0) => {
  const list = Array.isArray(pillars) ? pillars : [];
  const empty = list.find((p) => p?.title && p.steps === 0);
  if (list.length && list.every((p) => p.steps === 0) && empty) return `Nothing ready under ${empty.title}. Your AI can find the next step with you.`;
  return waiting > 0 || list.some((p) => p && p.steps > 0) ? NOTHING_MORE : EMPTY_LINE;
};

// The pillar Today asks to prepare more steps for: the live one with the fewest days of steps ready, when that is under two (or null).
export const prepareFor = (pillars) => {
  const known = (Array.isArray(pillars) ? pillars : []).filter((p) => p?.title && typeof p.steps === "number" && typeof p.days === "number");
  const fewest = known.reduce((a, p) => (!a || p.days < a.days ? p : a), null);
  return fewest?.days < 2 ? fewest : null;
};
export const prepareWords = (pillar) => `Prepare the next steps for ${pillar.title}: about 5 minutes with your AI.`;
export const prepareMessage = (pillar) => `Prepare my next steps for ${pillar.title} in Intendora.`;

// The line of the two mornings after the setup: what was done yesterday (only when something was) and the one thing for today.
export const guidedWords = (g) => {
  if (!g) return "";
  const bare = (t) => String(t).replace(/[.!?]+$/, "");
  const done = Array.isArray(g.yesterday_done) ? g.yesterday_done.map(bare).filter(Boolean) : [];
  const first = g.first ? `Today, one thing: ${bare(g.first)}.` : "";
  return [done.length ? `Yesterday: ${done.join(", ")}.` : "", first].filter(Boolean).join(" ");
};

// A day as the page says it, in its own language: the weekday for the next six days ("Saturday"), else the short form ("Wed 16").
export const dayWords = (iso, today = new Date()) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso));
  if (!m) return "";
  const at = new Date(+m[1], +m[2] - 1, +m[3]);
  const from = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  const away = Math.round((at - from) / 86400000);
  const lang = document.documentElement.lang || undefined;
  if (away > 0 && away < 7) return new Intl.DateTimeFormat(lang, { weekday: "long" }).format(at);
  return `${new Intl.DateTimeFormat(lang, { weekday: "short" }).format(at)} ${at.getDate()}`; // "Wed 16", the weekday in the page's language
};

const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

const complete = (node) => node.done_today >= node.target;

// The squares of the day that carry a count today, each once, in the order of the grid.
export function todaysSquares(grid) {
  const seen = new Set();
  const out = [];
  for (const c of grid.cells) {
    if (!c.node_id || seen.has(c.node_id)) continue;
    seen.add(c.node_id);
    const node = grid.nodeOf(c.node_id);
    if (node && COUNTED.has(node.type) && node.target > 0 && !QUIET.has(node.state) && !node.later && !node.held) out.push({ node, cell: c.cell });
  }
  return out;
}

// The Steps dated after today, soonest first: they wait under "Coming up" and carry no Done.
export function laterSquares(grid) {
  const seen = new Set();
  const out = [];
  for (const c of grid.cells) {
    if (!c.node_id || seen.has(c.node_id)) continue;
    seen.add(c.node_id);
    const node = grid.nodeOf(c.node_id);
    if (node && node.type === "step" && node.later && node.target > 0 && !QUIET.has(node.state)) out.push(node);
  }
  return out.sort((a, b) => String(a.due_date).localeCompare(String(b.due_date)));
}

// The open Steps Today leaves out (held: passed or undated, none suggested): they wait under "Waiting, no day yet", each naming its pillar, with no Done.
export function waitingSquares(grid) {
  const seen = new Set();
  const out = [];
  for (const c of grid.cells) {
    if (!c.node_id || seen.has(c.node_id)) continue;
    seen.add(c.node_id);
    const node = grid.nodeOf(c.node_id);
    if (node && node.type === "step" && node.held && node.target > 0 && !QUIET.has(node.state) && node.done_today < node.target) out.push({ node, cell: c.cell });
  }
  return out.sort((a, b) => (a.node.day_order ?? 1e9) - (b.node.day_order ?? 1e9));
}

// The one open Step of the whole grid when there is exactly one (the first visit), else null.
export function loneStep(grid) {
  const seen = new Set();
  const open = [];
  for (const c of grid.cells) {
    if (!c.node_id || seen.has(c.node_id)) continue;
    seen.add(c.node_id);
    const node = grid.nodeOf(c.node_id);
    if (node && node.type === "step" && node.target > 0 && !QUIET.has(node.state) && node.done_today < node.target) open.push(node);
  }
  return open.length === 1 ? open[0] : null;
}

// The tray's order: the day's own order (`day_order`, lowest first), a square without one after those, an evening Habit after them all; the
// finished ones last. When the person's minutes are known, the open squares that fit come first and the others (`fits: false`) follow under
// "Also possible today". The next one is the first still to do that does not wait for another square. Each entry says whether it is the
// next one and whether it is one of the "also possible".
const rank = (n) => (n.evening ? 2 : typeof n.day_order === "number" ? 0 : 1);
const byDay = (a, b) => rank(a.node) - rank(b.node) || (rank(a.node) === 0 ? a.node.day_order - b.node.day_order : 0);
export function ordered(list) {
  const open = list.filter((e) => !complete(e.node)).sort(byDay);
  const fitting = open.filter((e) => e.node.fits !== false);
  const also = open.filter((e) => e.node.fits === false);
  const next = open.find((e) => !e.node.waits_behind && !e.node.not_today) || null;
  const done = list.filter((e) => complete(e.node));
  const mark = (e, isAlso) => ({ ...e, next: e === next, also: isAlso });
  return [...fitting.map((e) => mark(e, false)), ...also.map((e) => mark(e, true)), ...done.map((e) => mark(e, false))];
}

// "Even just: <its smallest version>. That counts." for a square that carries one (the Suggested next), else "".
export const evenJust = (node) => {
  const m = typeof node.even_just === "string" ? node.even_just.trim() : "";
  return m ? `Even just: ${/[.!?]$/.test(m) ? m : `${m}.`} That counts.` : "";
};

// The quiet line under a key's title: the time of day when the square has one (the colour says the priority, so no word does); a Milestone adds its finish line; a done key says the day it was done.
const KIND_WORDS = { habit: "Habit", step: "Step", quest: "Quest", milestone: "Milestone" };
const cap = (t) => (t ? t[0].toUpperCase() + t.slice(1) : t);
export const doneDay = (day) => {
  const lang = document.documentElement.lang || undefined;
  return new Intl.DateTimeFormat(lang, { day: "numeric", month: "short" }).format(day);
};
export const subWords = (node, day = new Date()) => {
  if (complete(node)) return `Done, ${doneDay(day)}`;
  const slots = (node.time_slots || []).filter((s) => s.status !== "skipped").map((s) => cap(s.name));
  const parts = [slots.join(", "), byWords(node)].filter(Boolean);
  return parts.length ? parts.join(" · ") : KIND_WORDS[node.type] || "";
};
// The sentence at the left of the board: the main goal, its date when it has one, and how many pillars hold it up.
const NUMBER_WORDS = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight"];
export const introWords = (goal, pillars) => {
  if (!goal) return "";
  const when = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(goal.target_date || ""));
  const lang = document.documentElement.lang || undefined;
  const monthEnd = when && goal.date_precision === "month" && +when[3] === new Date(+when[1], +when[2], 0).getDate();
  const by = when ? ` by ${new Intl.DateTimeFormat(lang, monthEnd ? { month: "long", year: "numeric" } : { day: "numeric", month: "long", year: "numeric" }).format(new Date(+when[1], +when[2] - 1, +when[3]))}` : "";
  const title = String(goal.title).replace(/[.!?,;:\s]+$/, "") || String(goal.title); // its own closing mark would double ours
  // a goal said in the first person ("I want to ...") cannot follow "is": it follows a colon
  const first = /^I\s/.test(title) ? `Your main goal: ${title}${by ? `, ${by.trim()}` : ""}.` : `Your main goal is ${title}${by}.`;
  if (!pillars) return first;
  const count = NUMBER_WORDS[pillars] || String(pillars);
  return `${first} ${count} ${pillars === 1 ? "pillar holds" : "pillars hold"} it up, each with its own block of small squares.`;
};

// A count is said when it tells something: a week count, or a day's target above one. A key with one press to do says no count (the check says when it is done).
const counts = (node) => !!node.week || node.target > 1;
export const countWords = (node) => {
  if (node.evening && !complete(node)) return "This evening";
  if (!counts(node)) return "";
  return weekWords(node) || `${Math.min(node.done_today, node.target)} of ${node.target} today`;
};
// What to do: a Milestone's or a Quest's key names its next step, and says under it what the step is toward.
export const doWords = (node) => node.next_step?.title || node.title;
export const towardWords = (node) => (node.next_step?.title ? `Toward: ${node.title}` : "");

// `main`: the overview's context (grid); `perform(ctx, action, body)` writes; `openPanel(square)` opens that square's panel; `guided()` is the header's line for the
// two mornings after the setup; `handover()` is true when that morning also sends the person to their AI (the header's `morning_ai`);
// `isOverview()` is false inside a Goal's own 9x9, where the tray stands aside; `onNext(entry | null)` hears which square is the next one.
export function mountTray({ main, perform, openPanel, isOverview, onNext, pillarsReady = () => [], today = () => new Date(), kept = () => [], firstSeen = () => true, guided = () => null, handover = () => false }) {
  const root = make("section", "tray");
  root.dataset.tray = "";
  root.setAttribute("aria-label", "Today");
  const heading = make("h2", "tray-heading", "Today");
  // The count block: "1 of 4" over "done today" and one small square for each thing of the day, a check on the done ones. A computer keeps it at the left of
  // the keys; a phone keeps it in the top bar beside the name.
  const tally = make("div", "tray-tally");
  tally.dataset.trayTally = "";
  const tallyN = make("strong", "tally-n");
  tallyN.dataset.tallyN = "";
  const tallyLabel = make("span", "tally-label", "done today");
  tallyLabel.dataset.tallyLabel = "";
  const tallyDots = make("span", "tally-dots");
  tallyDots.setAttribute("aria-hidden", "true");
  tally.append(tallyN, tallyLabel, tallyDots);
  const phone = matchMedia("(max-width: 699.98px)");
  const placeTally = () => {
    const bar = document.querySelector("header.top");
    if (phone.matches && bar) bar.append(tally);
    else root.insertBefore(tally, heading.nextSibling);
  };
  // The sentence at the left of the board (a computer's): the goal, its date, and the pillars that hold it up.
  const intro = make("p", "c-intro");
  intro.dataset.intro = "";
  const list = make("ul", "tray-keys");
  const empty = make("p", "tray-empty", EMPTY_LINE);
  empty.hidden = true;
  const more = make("p", "tray-more");
  more.dataset.trayMore = "";
  more.hidden = true;
  const coming = make("section", "tray-coming");
  coming.dataset.trayComing = "";
  coming.hidden = true;
  const comingKey = make("button", "tk-also tray-coming-key", COMING_UP);
  comingKey.type = "button";
  comingKey.setAttribute("aria-expanded", "false");
  const comingList = make("ul", "tray-coming-list");
  comingList.hidden = true;
  coming.append(comingKey, comingList);
  const waiting = make("section", "tray-coming tray-waiting");
  waiting.dataset.trayWaiting = "";
  waiting.hidden = true;
  const waitingKey = make("button", "tk-also tray-coming-key", WAITING);
  waitingKey.type = "button";
  waitingKey.setAttribute("aria-expanded", "false");
  const waitingList = make("ul", "tray-coming-list");
  waitingList.hidden = true;
  waiting.append(waitingKey, waitingList);
  waitingKey.addEventListener("click", () => {
    const open = waitingList.hidden;
    waitingList.hidden = !open;
    waitingKey.setAttribute("aria-expanded", String(open));
  });
  comingKey.addEventListener("click", () => {
    const open = comingList.hidden;
    comingList.hidden = !open;
    comingKey.setAttribute("aria-expanded", String(open));
  });
  // "Kept for later": the words the AI set aside as Notes, one closed quiet line that unfolds to them; read-only.
  const keptBox = make("section", "tray-coming tray-kept");
  keptBox.dataset.trayKept = "";
  keptBox.hidden = true;
  const keptKey = make("button", "tk-also tray-coming-key", KEPT);
  keptKey.type = "button";
  keptKey.setAttribute("aria-expanded", "false");
  const keptList = make("ul", "tray-coming-list");
  keptList.hidden = true;
  keptBox.append(keptKey, keptList);
  keptKey.addEventListener("click", () => {
    const open = keptList.hidden;
    keptList.hidden = !open;
    keptKey.setAttribute("aria-expanded", String(open));
  });
  const guidedLine = make("p", "tray-guided");
  guidedLine.dataset.trayGuided = "";
  guidedLine.hidden = true;
  let guidedSaid = false; // said once per page load, as the page first drew it
  // "Prepare the next steps for <pillar>": a quiet row at the end of Today, no Done and no count; its key puts the message to send to the AI on the clipboard.
  const prepare = make("section", "tray-prepare");
  prepare.dataset.trayPrepare = "";
  prepare.hidden = true;
  const prepareLine = make("p", "tray-prepare-line");
  const prepareKey = make("button", "tk-another", COPY_MESSAGE);
  prepareKey.type = "button";
  prepareKey.dataset.action = "copy_prepare_message";
  let asked = null;
  prepareKey.addEventListener("click", async () => {
    if (!asked) return;
    try {
      await navigator.clipboard.writeText(prepareMessage(asked));
    } catch {
      return; // a browser that refuses leaves the key as it was
    }
    prepareKey.textContent = COPIED;
    setTimeout(() => {
      prepareKey.textContent = COPY_MESSAGE;
    }, 2000);
  });
  prepare.append(prepareLine, prepareKey);
  // After the guided line, on the mornings that send the person to their AI: one key that puts a message to say to it on the clipboard. It stands in for the prepare row, which stays away.
  const handoverRow = make("section", "tray-prepare tray-handover");
  handoverRow.dataset.trayHandover = "";
  handoverRow.hidden = true;
  const handoverKey = make("button", "tk-another", COPY_FOR_AI);
  handoverKey.type = "button";
  handoverKey.dataset.action = "copy_morning_message";
  handoverKey.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(morningMessage);
    } catch {
      return; // a browser that refuses leaves the key as it was
    }
    handoverKey.textContent = COPIED;
    setTimeout(() => {
      handoverKey.textContent = COPY_FOR_AI;
    }, 2000);
  });
  handoverRow.append(handoverKey);
  root.append(heading, guidedLine, handoverRow, list, more, empty, prepare, coming, waiting, keptBox);
  placeTally();
  phone.addEventListener("change", placeTally);

  // The quiet line between the keys that fit and the others: on a phone the others stay folded behind it until it is tapped (app.css).
  const alsoItem = make("li", "tk-also-cell");
  const alsoLine = make("button", "tk-also", "Also possible today");
  alsoLine.type = "button";
  alsoLine.dataset.trayAlso = "";
  alsoLine.setAttribute("aria-expanded", "false");
  alsoItem.append(alsoLine);
  alsoLine.addEventListener("click", () => {
    const open = list.dataset.also !== "open";
    list.dataset.also = open ? "open" : "folded";
    alsoLine.setAttribute("aria-expanded", String(open));
  });
  list.dataset.also = "folded";
  list.setAttribute("role", "list"); // a phone lays the keys out as parts of the tray itself (`display: contents`), which keeps the list a list for a screen reader

  const cells = new Map(); // node id -> its list item, kept between refreshes so a key is painted in place
  let played = false;

  const build = (id) => {
    const li = make("li", "tk-cell");
    li.dataset.trayNode = id;
    const key = make("button", "tk");
    key.type = "button";
    const label = make("span", "tk-label");
    const head = make("span", "tk-head");
    const title = make("span", "tk-title");
    title.dataset.trayTitle = "";
    const size = make("span", "tk-size");
    size.dataset.traySize = "";
    head.append(title, size);
    const sub = make("span", "tk-sub");
    sub.dataset.traySub = "";
    const after = make("span", "tk-after");
    after.dataset.trayAfter = "";
    const count = make("span", "tk-count");
    count.dataset.trayCount = "";
    const toward = make("span", "tk-toward");
    toward.dataset.trayToward = "";
    const even = make("span", "tk-even");
    even.dataset.trayEven = "";
    const hint = make("span", "tk-hint", FIRST_HINT);
    hint.dataset.trayHint = "";
    hint.hidden = true;
    label.append(head, sub, after, toward, count, even, hint);
    li.append(key, label);
    key.addEventListener("click", () => {
      const entry = li.__entry;
      const square = entry && main.grid.squareAt(entry.cell);
      if (square) openPanel(square);
    });
    cells.set(id, li);
    return li;
  };

  // "Not today": one quiet key under every open key but the raised first one. The square leaves today's list for the day, goes under "Also possible today"
  // and is back tomorrow; nothing counts it.
  const offKey = (node) => {
    const row = make("div", "tk-aged");
    row.dataset.trayOff = "";
    const off = make("button", "tk-another", NOT_TODAY);
    off.type = "button";
    off.dataset.action = "not_today";
    off.addEventListener("click", async () => {
      off.disabled = true;
      await perform(main, "not_today", { kind: "not_today", node_id: node.node_id });
      off.disabled = false;
    });
    row.append(off);
    return row;
  };

  const paintComing = () => {
    const later = laterSquares(main.grid);
    coming.hidden = later.length === 0 || !isOverview();
    comingList.replaceChildren(
      ...later.map((node) => {
        const li = make("li", "tc-item");
        li.dataset.comingNode = node.node_id;
        li.append(make("span", "tc-title", node.title), make("span", "tc-day", dayWords(node.due_date, today())));
        return li;
      }),
    );
  };

  // "Waiting, no day yet": one closed quiet line; a row names its Step and its pillar and opens that square's sheet, where Done or a pick is.
  const paintWaiting = () => {
    const rows = waitingSquares(main.grid);
    waiting.hidden = rows.length === 0 || !isOverview();
    waitingList.replaceChildren(
      ...rows.map(({ node, cell }) => {
        const li = make("li", "tc-item");
        li.dataset.waitingNode = node.node_id;
        const open = make("button", "tc-open");
        open.type = "button";
        open.append(make("span", "tc-title", node.title));
        if (node.pillar) open.append(make("span", "tc-day", node.pillar));
        open.addEventListener("click", () => {
          const square = main.grid.squareAt(cell);
          if (square) openPanel(square);
        });
        li.append(open);
        return li;
      }),
    );
  };

  const reachedKey = (node) => {
    const btn = make("button", "done", "Reached?");
    btn.type = "button";
    btn.dataset.action = "confirm_achieved";
    press(btn);
    btn.addEventListener("click", () => btn.dispatchEvent(new CustomEvent("confirm-achieved", { bubbles: true, detail: { node_id: node.node_id, direct: true } })));
    return btn;
  };

  const paint = (entry, theme) => {
    const { node } = entry;
    const li = cells.get(node.node_id) || build(node.node_id);
    li.__entry = entry;
    const key = li.querySelector(".tk");
    paintSquare(key, counts(node) ? node : { ...node, label: "" }, theme, false, true); // the board's own painting: face, wall, height, icon, marks; a count of one has no label with a count
    keyDrawing(key);
    if (!counts(node)) key.querySelector(".mk-count")?.remove();
    key.classList.add("tk");
    key.removeAttribute("data-type"); // a key is a picture of the day's square, not one of the grid's squares: nothing that reads the page's squares counts it
    key.dataset.trayKey = "";
    key.dataset.contour = node.type; // the kind's contour, drawn as the board's square draws it (app.css)
    li.dataset.next = entry.next ? "true" : "false";
    li.classList.toggle("is-next", entry.next);
    li.classList.toggle("is-done", complete(node));
    li.querySelector("[data-tray-title]").textContent = doWords(node);
    const size = li.querySelector("[data-tray-size]");
    size.textContent = sizeWords(node);
    size.hidden = !size.textContent;
    const sub = li.querySelector("[data-tray-sub]");
    sub.textContent = subWords(node, today());
    sub.hidden = !sub.textContent;
    const follows = node.waits_behind ? main.grid.nodeOf(node.waits_behind) : null;
    const after = li.querySelector("[data-tray-after]");
    after.textContent = follows ? `After: ${follows.title}` : "";
    after.hidden = !after.textContent;
    li.toggleAttribute("data-also", !!entry.also);
    const toward = li.querySelector("[data-tray-toward]");
    toward.textContent = towardWords(node);
    toward.hidden = !toward.textContent;
    const count = li.querySelector("[data-tray-count]");
    count.textContent = countWords(node);
    count.hidden = !count.textContent;
    const even = li.querySelector("[data-tray-even]"); // the raised key's smallest version, the day's own words (a phone says it in the why-line)
    even.textContent = entry.next ? evenJust(node) : "";
    even.hidden = !even.textContent;
    const lone = loneStep(main.grid);
    li.querySelector("[data-tray-hint]").hidden = !(entry.next && lone && lone.node_id === node.node_id && !firstSeen());
    li.querySelector(".done")?.remove();
    li.querySelector("[data-tray-off]")?.remove();
    li.querySelector(".tk-acts")?.remove();
    const canDone = !complete(node) && !node.waits_behind && (node.actions || []).includes("done");
    // A Milestone with no Step left has no Done: its key is the card's `Reached?`, which opens the page's confirmation sheet.
    const canReach = !canDone && !complete(node) && !node.waits_behind && node.type === "milestone" && !node.next_step && (node.actions || []).includes("confirm_achieved");
    const primary = () => (canDone ? doneKey(node, (action, body) => perform(main, action, body)) : reachedKey(node));
    if (entry.next) {
      if (canDone || canReach) li.append(primary()); // the raised key: the wide green Done (or Reached?)
    } else if (!complete(node)) {
      // Every other open key has its own small Done at the right, and the quieter Not today beside it (under the title on a phone).
      const acts = make("div", "tk-acts");
      if (!node.not_today) acts.append(offKey(node));
      if (canDone || canReach) acts.append(primary());
      li.append(acts);
    }
    return li;
  };

  // Today's squares on the board wear a small badge with their key's number. The badges are not parts of the squares: they stand in a layer of their own over the board
  // (the board is never touched, so a Done changes only the squares its patch lists) and each is placed from its square's box.
  const layer = make("div", "badge-layer");
  layer.dataset.badgeLayer = "";
  layer.setAttribute("aria-hidden", "true");
  main.grid.board.after(layer);
  let badged = []; // the cells whose keys are numbered, in the keys' order
  const placeBadges = () => {
    const at = layer.getBoundingClientRect();
    badged.forEach((cell, i) => {
      const square = main.grid.squareAt(cell);
      const b = layer.children[i];
      if (!square || !b) return;
      const r = square.getBoundingClientRect();
      const lift = /matrix\(([^)]+)\)/.exec(getComputedStyle(square, "::before").transform || ""); // a raised square's face stands up and to the left of its cell: the badge sits on the face's corner
      const [lx, ly] = lift ? lift[1].split(",").slice(4).map(parseFloat) : [0, 0];
      b.style.left = `${Math.round(r.left - at.left + lx - (b.offsetWidth - 7))}px`;
      b.style.top = `${Math.round(r.top - at.top + ly - (b.offsetHeight - 7))}px`;
    });
  };
  new ResizeObserver(placeBadges).observe(main.grid.board);
  const badge = (entries) => {
    badged = entries.map((e) => e.cell);
    while (layer.children.length > entries.length) layer.lastChild.remove();
    entries.forEach((e, i) => {
      const b = layer.children[i] || layer.appendChild(make("span", "tk-badge"));
      if (b.dataset.badge !== String(i + 1)) b.dataset.badge = String(i + 1);
      if (b.dataset.node !== e.node.node_id) b.dataset.node = e.node.node_id;
    });
    placeBadges();
  };
  const paintTally = (all) => {
    const entries = all.filter((e) => !e.node.released); // the day's total is fixed at the day's start: a Step a Done released into today is a key, not part of the total
    const done = entries.filter((e) => complete(e.node)).length;
    tally.hidden = !all.length;
    tallyN.textContent = `${done} of ${entries.length}`;
    tallyDots.replaceChildren(
      ...entries.map((e) => {
        const dot = make("i", "tally-dot");
        dot.dataset.tallyDot = "";
        dot.dataset.done = String(complete(e.node));
        const face = cells.get(e.node.node_id)?.querySelector(".tk")?.style.backgroundColor;
        if (face) dot.style.backgroundColor = face;
        if (complete(e.node)) dot.innerHTML = `<svg viewBox="${VIEWBOX}" fill="currentColor">${ICONS.check}</svg>`;
        return dot;
      }),
    );
  };
  const paintIntro = () => {
    const nodes = main.grid.cells.map((c) => main.grid.nodeOf(c.node_id)).filter(Boolean);
    const goal = nodes.find((n) => n.type === "goal" && n.goal_kind === "main");
    const around = new Set(main.grid.cells.filter((c) => RING.includes(c.cell) && c.node_id).map((c) => c.node_id));
    intro.textContent = introWords(goal, around.size);
    intro.hidden = !intro.textContent;
  };

  // The board is sized so the raised key and its Done stay on the first screen: the page's CSS gives a first size from the screen's height and what is known to
  // stand above the board, and this measures the raised key and corrects it to the pixel (the strip and the key's own words differ from day to day). It makes
  // the board smaller when the key would be below the fold and, when the page opens or the screen changes size, larger when there is room; it never
  // moves the board for anything else.
  const shell = document.querySelector(".shell");
  let bandBase = null;
  const fit = (mayGrow) => {
    const why = root.querySelector("[data-why-line]"); // on a phone the one line of why stands under the raised key and is part of the first screen
    const next = phone.matches && why && !why.hidden && why.getBoundingClientRect().height > 0 ? why : root.querySelector(".is-next");
    const board = main.grid.board;
    if (!shell || root.hidden || !next || !board.isConnected || !main.views?.inOverview?.()) return; // only the 9x9 on show is sized
    const band = shell.querySelector(".notices"); // a notice taller than its band pushes the page down for a few seconds: that is not a reason to move the board
    bandBase ??= band ? band.offsetHeight : 0;
    const pushed = band ? Math.max(0, band.offsetHeight - bandBase) : 0;
    const narrow = phone.matches;
    const lowest = narrow ? 220 : 320;
    const highest = narrow ? innerWidth - 20 : Math.min(760, innerWidth - 740);
    for (let i = 0; i < 3; i++) {
      const width = board.getBoundingClientRect().width;
      const over = next.getBoundingClientRect().bottom - pushed - (innerHeight - 14);
      if (over <= 0 && !mayGrow) return;
      const want = Math.max(lowest, Math.min(Math.max(lowest, highest), Math.floor(width - over)));
      if (Math.abs(want - width) < 1) return;
      shell.style.setProperty("--board-fit", `${want}px`);
    }
  };
  addEventListener("resize", () => fit(true));
  // A block that arrives above the board, or grows there (the morning strip, a banner), shrinks the board if the raised key would fall below the fold; nothing
  // makes it larger. What the tray itself does (a Done raising the next key) is not watched: a Done never moves the board.
  let queued = 0;
  const later = () => {
    cancelAnimationFrame(queued);
    queued = requestAnimationFrame(() => fit(false));
  };
  if (shell) {
    const watch = new ResizeObserver(later);
    const track = (el) => {
      if (el.nodeType === 1 && el !== root && el !== main.el && !el.matches(".c-left, .side, .notices, .top")) watch.observe(el);
    };
    for (const el of shell.children) track(el);
    new MutationObserver((changes) => {
      for (const change of changes) for (const el of change.addedNodes) track(el);
      later();
    }).observe(shell, { childList: true });
  }
  let sized = false;

  const refresh = () => {
    const visible = isOverview();
    const wasShown = !root.hidden;
    root.hidden = !visible;
    tally.hidden = !visible || tally.hidden;
    if (!visible) {
      intro.hidden = true;
      return;
    }
    const theme = readTheme();
    if (!guidedSaid) {
      guidedSaid = true;
      guidedLine.textContent = guidedWords(guided());
      guidedLine.hidden = !guidedLine.textContent;
      handoverRow.hidden = guidedLine.hidden || !handover();
    }
    const entries = ordered(todaysSquares(main.grid));
    const focusDone = !!document.activeElement?.closest?.(".tray .done");
    const before = new Map([...cells].map(([id, li]) => [id, wasShown && li.isConnected ? li.getBoundingClientRect() : null])); // a tray that was away has no old places
    const items = entries.map((e) => paint(e, theme));
    for (const [id, li] of cells) {
      if (!entries.some((e) => e.node.node_id === id)) {
        li.remove();
        cells.delete(id);
      }
    }
    const firstAlso = entries.findIndex((e) => e.also);
    if (firstAlso >= 0) items.splice(firstAlso, 0, alsoItem);
    list.replaceChildren(...items);
    empty.textContent = quietLine(pillarsReady(), waitingSquares(main.grid).length);
    empty.hidden = entries.length > 0;
    asked = prepareFor(pillarsReady());
    prepare.hidden = !asked || !handoverRow.hidden; // the handover key, when it shows, stands in for this row
    if (asked) prepareLine.textContent = prepareWords(asked);
    paintComing();
    paintWaiting();
    const notes = kept();
    keptBox.hidden = notes.length === 0 || !isOverview();
    keptList.replaceChildren(...notes.map((words) => make("li", "tc-item", words)));
    list.hidden = entries.length === 0;
    badge(entries);
    paintTally(entries);
    paintIntro();
    more.textContent = `and ${entries.length - 1} more`; // shown only while a phone keeps Today folded to its first key (app.css)
    more.hidden = entries.length < 2;
    // The focus stays on the raised key's Done; when that key no longer has a Done (a Milestone whose Steps are all done now waits to be confirmed), it stays on the raised key itself.
    if (focusDone) (list.querySelector(".is-next .done") || list.querySelector(".is-next .tk"))?.focus({ preventScroll: true });
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    // Only what moved moves: a key whose place changed glides from its old place; the first drawing drops the keys in, one after another.
    items.forEach((li, i) => {
      if (calm || typeof li.animate !== "function") return;
      const was = before.get(li.dataset.trayNode);
      if (!played) {
        li.animate([{ transform: "translateY(-14px)", opacity: 0 }, { transform: "none", opacity: 1 }], { duration: 320, delay: 60 * i, easing: "cubic-bezier(.2,.8,.2,1)", fill: "backwards" });
      } else if (was) {
        const now = li.getBoundingClientRect();
        const dx = was.left - now.left;
        if (Math.abs(dx) > 1) li.animate([{ transform: `translateX(${dx}px)` }, { transform: "none" }], { duration: 280, easing: "cubic-bezier(.2,.8,.2,1)" });
      }
    });
    played = true;
    onNext?.(entries.find((e) => e.next) || null, entries);
    if (!sized) fit(true); // once, when the day first draws (with its line of why); after that only a resize or a block arriving above the board moves it, never a Done
    sized = true;
  };

  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", refresh);
  new MutationObserver(refresh).observe(document.documentElement, { attributes: true, attributeFilter: ["data-palette", "data-theme"] });
  return { el: root, intro, refresh };
}
