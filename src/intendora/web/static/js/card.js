// The card: what a square opens as. The square made big (its face, its contour, its drawing), what the person wrote for it, its date, why it matters,
// one key to press and a quiet "More"; around it, smaller cards for what comes before it, what comes next, what it leads toward and what is inside it.
// Everything is read from what the page already has: the day's state of a square (`nodeOf`), its own read (`/api/node/<id>`: its fields, its links, the
// titles of its neighbours, the follow-up that waits behind it) and the chain up to the main goal (`/api/chain?node=<id>`). Nothing is invented.
import { paintSquare, readTheme, drawingIcon, plainIcon } from "./square.js";
import { read } from "./api.js";
import { press } from "./panel.js";
import { goalWord } from "./kind.js";

export const TYPE_WORD = { habit: "Habit", step: "Step", quest: "Quest", milestone: "Milestone", goal: "Pillar" };
const SHOWN_INSIDE = 3; // the cards below show at most three of what is inside, then a fourth that says how many more

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

const counted = (n) => ["habit", "step", "quest"].includes(n.type);
export const kindWord = (node, isMain) =>
  isMain || node.goal_kind === "main" ? "Main goal" : node.type === "goal" ? goalWord(node) : TYPE_WORD[node.type] || node.type;
export const isDone = (n) => (counted(n) || n.type === "milestone") && n.target > 0 && n.done_today >= n.target;

// The words the page has for a square that is not on the grid shown: its read alone.
export const likeOf = (id, title, type, extra = {}) => ({ node_id: id, type, title: title || id, state: "active", done_today: 0, target: 0, level: 0, priority: "n", owner: "person", actions: ["why", "history"], seq: 0, ...extra });
const lower = (t) => String(t || "step").toLowerCase();
const get = async (path) => {
  const out = await read(path);
  return out.ok ? out.answer : null;
};

// ---------------------------------------------------------------- the band
// The square made big: its own face, contour and drawing (a check once it is done), its title, its kind and where it stands.
// `words` is the title block the panel already builds (the title, the kind line, its date and size, what it follows, its status); the card keeps it whole.
export function bandFor(node, { isMain = false, words = null, small = false } = {}) {
  const band = document.createElement(small ? "span" : "div");
  paintSquare(band, node, readTheme(), isMain, true);
  const own = band.__draw?.own || "target";
  band.removeAttribute("aria-label");
  band.classList.add("band");
  if (!small) band.classList.add("who");
  band.innerHTML = "";
  const ic = el("span", "ic");
  ic.innerHTML = drawingIcon(isDone(node) && counted(node) ? "check" : own);
  ic.setAttribute("aria-hidden", "true");
  const text = words || el("span", "bw");
  if (!words) text.append(el("span", "bt", node.title), el("span", "bk", kindWord(node, isMain)));
  band.append(ic, text);
  return band;
}

// ---------------------------------------------------------------- who stands around a square
// Which squares come before this one, after it, toward the main goal and inside it. Every one is a node the page can open as a card.
export async function neighboursOf(node, { nodeOf, isMain }) {
  const id = node.node_id;
  const [data, chain] = await Promise.all([get(`/api/node/${encodeURIComponent(id)}`), get(`/api/chain?node=${encodeURIComponent(id)}`)]);
  const out = { id, data, chain, toward: null, mainTitle: "", before: null, next: null, all: [] };
  if (!data) return out;
  const titles = data.titles || {};
  const links = (data.links || []).filter((l) => !l.ended_at);
  const item = (cid, title, type, extra) => {
    const known = nodeOf(cid);
    return { id: cid, title: known?.title || title || titles[cid] || cid, node: known || likeOf(cid, title || titles[cid], type, extra) };
  };
  // toward: the way up, one step, with the main goal named when it is further up
  const hop = chain?.paths?.[0]?.[0];
  const upLink = links.find((l) => l.type === "SUPPORTS" && l.from === id);
  const up = hop ? { id: hop.to, title: hop.title || titles[hop.to] } : upLink ? { id: upLink.to, title: titles[upLink.to] } : null;
  if (up && !isMain) {
    out.toward = item(up.id, up.title, "goal");
    out.toward.isMain = up.id === chain?.centre?.id || out.toward.node.goal_kind === "main"; // the main goal's own card is gold with dark text, as it is everywhere
    out.mainTitle = chain?.centre?.title || "";
    if (out.mainTitle === out.toward.title) out.mainTitle = "";
  }
  // before / next: a follow-up chain, or the Steps of a Quest or a Milestone in their order
  let siblings = [];
  let sibTitles = titles;
  const questLink = links.find((l) => l.type === "STEP_OF" && l.from === id);
  if (questLink) {
    const kin = await get(`/api/node/${encodeURIComponent(questLink.to)}`);
    siblings = (kin?.links || []).filter((l) => l.type === "STEP_OF" && l.to === questLink.to).sort((a, b) => a.pos - b.pos).map((l) => l.from);
    sibTitles = kin?.titles || titles;
  } else if (node.type === "step" && up) {
    const parent = await get(`/api/node/${encodeURIComponent(up.id)}`);
    if (parent?.node?.type === "Milestone") {
      siblings = (parent.links || []).filter((l) => l.type === "SUPPORTS" && l.to === up.id && !l.waiting && !l.ended_at).sort((a, b) => (a.position ?? 99) - (b.position ?? 99)).map((l) => l.from);
      sibTitles = parent.titles || titles;
    }
  }
  const at = siblings.indexOf(id);
  const pred = data.node?.predecessor_id;
  const kind = lower(data.node?.type);
  if (pred) out.before = item(pred, titles[pred], kind);
  else if (at > 0) out.before = item(siblings[at - 1], sibTitles[siblings[at - 1]], "step", { done_today: 1, target: 1, level: 4 });
  const follow = (data.successors || [])[0];
  if (follow) out.next = item(follow.id, follow.title, kind);
  else if (at >= 0 && at < siblings.length - 1) out.next = item(siblings[at + 1], sibTitles[siblings[at + 1]], "step");
  // inside
  if (node.type === "quest") {
    const order = links.filter((l) => l.type === "STEP_OF" && l.to === id).sort((a, b) => a.pos - b.pos).map((l) => l.from);
    out.all = order.map((cid) => item(cid, titles[cid], "step", { target: 1 }));
  } else if (node.type === "milestone") {
    const block = await get(`/api/day?centre=${encodeURIComponent(id)}`);
    const shown = new Map((block?.nodes || []).map((n) => [n.node_id, n]));
    for (const l of links.filter((x) => x.type === "SUPPORTS" && x.to === id && !x.waiting).sort((a, b) => (a.position ?? 99) - (b.position ?? 99))) {
      const n = shown.get(l.from);
      if (n && n.type !== "step") continue;
      out.all.push({ id: l.from, title: n?.title || titles[l.from] || l.from, node: nodeOf(l.from) || n || likeOf(l.from, titles[l.from], "step", { target: 1 }) });
    }
  } else if (node.type === "goal") {
    for (const l of links.filter((x) => x.type === "SUPPORTS" && x.to === id && x.position != null && !x.waiting).sort((a, b) => a.position - b.position)) {
      out.all.push(item(l.from, titles[l.from], "step"));
    }
  }
  return out;
}

// The Steps inside a Quest or a Milestone follow the order they are done in: those before the next one are done, the next one and the rest are not.
export function restate(out, node) {
  if (!out || !["quest", "milestone"].includes(node.type)) return out;
  const nextId = node.next_step?.node_id || null;
  const at = out.all.findIndex((i) => i.id === nextId);
  out.all.forEach((i, k) => {
    const done = nextId ? at >= 0 && k < at : true;
    i.node = { ...i.node, type: "step", done_today: done ? 1 : 0, target: 1, level: done ? 4 : 0, state: "active" };
  });
  return out;
}

// ---------------------------------------------------------------- the smaller cards
const miniWords = (item) => {
  const words = el("span", "bw");
  words.append(el("span", "bt", item.title), el("span", "bk", kindWord(item.node, false)));
  return words;
};

// The way up is one low key, as every list row is: the square above in its own colour as a small relief square on the left, "Toward" and the title, a chevron at the edge.
const CHEVRON = '<svg viewBox="0 0 256 256" aria-hidden="true"><path d="M184.49,136.49l-80,80a12,12,0,0,1-17-17L159,128,87.51,56.49a12,12,0,1,1,17-17l80,80A12,12,0,0,1,184.49,136.49Z"/></svg>';
function towardRow(item, label, onGo) {
  const b = el("button", "nbr toward-row");
  b.type = "button";
  b.dataset.area = "toward";
  b.dataset.go = item.id;
  b.setAttribute("aria-label", `${label}: ${item.title}`);
  const mini = el("span", "");
  mini.setAttribute("aria-hidden", "true");
  paintSquare(mini, item.node, readTheme(), !!item.isMain, true);
  plainIcon(mini);
  mini.classList.add("mini");
  mini.removeAttribute("aria-label");
  const chev = el("span", "tw-chev");
  chev.setAttribute("aria-hidden", "true");
  chev.innerHTML = CHEVRON;
  b.append(mini, el("span", "tw-word", "Toward"), el("span", "tw-title", item.title), chev, el("span", "rl", label));
  press(b);
  b.addEventListener("click", () => onGo?.(item));
  return b;
}

export function miniFor(item, area, label, onGo) {
  if (area === "toward") return towardRow(item, label, onGo);
  const b = el("button", "nbr");
  b.type = "button";
  b.dataset.area = area;
  b.dataset.go = item.id;
  b.setAttribute("aria-label", `${label}: ${item.title}`);
  b.append(bandFor(item.node, { small: true, isMain: !!item.isMain, words: miniWords(item) }), el("span", "rl", isDone(item.node) ? `${label} · Done` : label));
  b.addEventListener("click", () => onGo?.(item));
  return b;
}

export function moreCard(count, onOpen) {
  const b = el("button", "nbr more");
  b.type = "button";
  b.dataset.area = "inside-item";
  b.dataset.more = "";
  b.setAttribute("aria-label", `Inside: and ${count} more`);
  b.append(el("span", "mt", `and ${count} more`), el("span", "rl", "Inside"));
  b.addEventListener("click", onOpen);
  return b;
}

// The cards around the one in the middle, in the order the screen lays them out.
export function aroundCards(out, { onGo, onMore }) {
  const cards = [];
  if (!out) return cards;
  if (out.toward) cards.push(miniFor(out.toward, "toward", out.mainTitle ? `Toward · up to ${out.mainTitle}` : "Toward", onGo));
  if (out.before) cards.push(miniFor(out.before, "before", "Before", onGo));
  if (out.next) cards.push(miniFor(out.next, "next", "Next", onGo));
  if (out.all.length) {
    const row = el("div", "inside");
    row.dataset.area = "inside";
    for (const i of out.all.slice(0, SHOWN_INSIDE)) row.append(miniFor(i, "inside-item", "Inside", onGo));
    if (out.all.length > SHOWN_INSIDE) row.append(moreCard(out.all.length - SHOWN_INSIDE, () => onMore?.(out.all)));
    cards.push(row);
  }
  return cards;
}

// What "and N more" opens: the whole list, each one a key that opens that square's card.
export function insideList(items, onGo) {
  const root = el("div", "panel inside-list");
  const h = el("h3", "il-title", "Inside");
  h.id = "inside-title";
  root.append(h);
  const rows = el("div", "rows");
  for (const i of items) {
    const b = el("button", "row");
    b.type = "button";
    b.dataset.go = i.id;
    b.append(el("span", "", i.title));
    b.addEventListener("click", () => onGo?.(i));
    rows.append(b);
  }
  root.append(rows);
  return { root, labelledby: h.id };
}

// ---------------------------------------------------------------- what the person wrote
const dayWords = (iso) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  if (!m) return "";
  return new Intl.DateTimeFormat(document.documentElement.lang || undefined, { day: "numeric", month: "short", year: "numeric" }).format(new Date(+m[1], +m[2] - 1, +m[3]));
};
const wordsLabel = (node) => (node.type === "quest" ? "Result, in your words" : node.type === "habit" ? "Minimum, in your words" : "Your words");
const wordsOf = (node, n) => (node.type === "quest" ? n.result : node.type === "habit" ? n.minimum : node.type === "step" ? n.description : n.test_of_done);
const dateOf = (node, n) => (node.type === "habit" ? ["When", n.when_where || ""] : ["Date", dayWords(n.target_date || n.due_date)]);

function lineOf(name, label, text) {
  const sec = el("div", "sec");
  sec.dataset.line = name;
  sec.append(el("span", "lab", label), el("p", name === "when" ? "when" : name === "why" ? "why" : "words", text));
  sec.hidden = !text;
  return sec;
}

// The block between the band and the keys: empty at first and filled when the square's read and its chain answer.
export function wordsBlock(node, { reasonFor }) {
  const root = el("div", "card-words");
  root.dataset.cardWords = "";
  const own = lineOf("words", wordsLabel(node), "");
  const when = lineOf("when", dateOf(node, {})[0], "");
  const why = lineOf("why", "Why it matters", reasonFor?.(node.node_id) || "");
  root.append(own, when, why);
  const fill = (data, chain) => {
    const n = data?.node || {};
    const words = wordsOf(node, n) || "";
    own.querySelector("p").textContent = words;
    own.hidden = !words;
    const [label, text] = dateOf(node, n);
    when.querySelector(".lab").textContent = label;
    when.querySelector("p").textContent = text;
    when.hidden = !text;
    const reason = n.why || chain?.paths?.[0]?.[0]?.reason || reasonFor?.(node.node_id) || "";
    why.querySelector("p").textContent = reason;
    why.hidden = !reason;
  };
  return { root, fill };
}

// ---------------------------------------------------------------- the card
const MORE_WORDS = {
  add_successor: ["Add what comes after this", "Adds the follow-up that waits behind this square."],
  break_down: ["Break this pillar down", "Asks your AI for the smaller pieces; you confirm each one."],
  details: ["Change the words or the date", "Opens its page to edit the title, the test of done or the date."],
  why: ["Why it matters", "The chain from here up to the main goal, with each reason."],
  history: ["What was done", "Every Done, skip and change, with its day."],
  move: ["Move to another place", "Tap another position in the block to put it there."],
  retire: ["Take it out of its place", "Ends its link to the square above and frees the position; it and its history stay."],
  archive: ["Put it away", "Takes it off the grid and ends its links; it stays in History."],
  confirm_achieved: ["Reached?", "Asks whether the test of done is true now."],
  open_block: ["Open its 3x3", "Opens the block of squares under it."],
};
const PRIMARY = ["done", "confirm_achieved", "open_block", "open_goal_grid", "undo"];

// "1 of 2 today. Next: <title>" while there is more to do today; "Done for today. Next: <title>." once the day's number is reached.
function nextLine(node) {
  if (!["quest", "milestone"].includes(node.type) || !(node.target > 0)) return null;
  const next = node.next_step?.title || "";
  const p = el("p", "card-next");
  p.dataset.cardNext = "";
  if (node.done_today >= node.target) {
    p.textContent = next ? `Done for today. Next: ${next}.` : "Done for today.";
    p.dataset.state = "done";
    return p;
  }
  const count = node.target > 1 ? `${node.done_today} of ${node.target} today.` : "";
  if (!next && !count) return null;
  p.textContent = [count, next ? `Next: ${next}` : ""].filter(Boolean).join(" ");
  return p;
}

// Puts a built panel into the card's shape: band, words, the one key, "More" and the rest of the keys behind it.
// `built.content` is the panel as the page builds it (its keys keep their own handlers and `data-action`); it is rearranged, never rebuilt.
export function composeCard(built, node, { isMain = false, reasonFor } = {}) {
  const root = built.content;
  root.classList.add("card-body");
  const who = root.querySelector(":scope > .who");
  const band = bandFor(node, { isMain, words: who?.lastElementChild || null });
  if (who) who.replaceWith(band);
  else root.prepend(band);
  const block = wordsBlock(node, { reasonFor });
  (root.querySelector(":scope > .panel-problem") || band).after(block.root);
  const rows = root.querySelector(":scope > .rows") || el("div", "rows");
  const done = root.querySelector(":scope > .done");
  const all = [...rows.children];
  const dayDone = ["quest", "milestone", "habit"].includes(node.type) && node.target > 0 && node.done_today >= node.target;
  const primary = dayDone ? root.querySelector(":scope > .row.primary") : done || root.querySelector(":scope > .row.primary") || PRIMARY.slice(1).map((a) => all.find((k) => k.dataset.action === a)).find(Boolean) || null;
  const keys = el("div", "keys");
  const pr = el("div", "pr");
  const line = nextLine(node);
  if (line) keys.append(line);
  if (primary) {
    primary.dataset.primary = "";
    if (primary.dataset.action === "undo") {
      // a square done for today: green is the key for going forward, never for taking back, so Undo is a quiet low key
      primary.classList.remove("done", "primary", "go");
      primary.classList.add("row", "quiet");
    } else {
      primary.classList.add("go");
      if (primary !== done) primary.classList.add("primary");
    }
    pr.append(primary);
  }
  if (dayDone && done) {
    // the day's number is reached: no green key says otherwise; one more is still there, quietly, behind More
    done.classList.remove("done");
    done.classList.add("row");
    done.querySelector("span")?.remove();
    done.textContent = "";
    const t = document.createElement("span");
    t.textContent = "Do one more";
    done.append(t);
    done.dataset.hint = node.type === "habit" ? "Records it once more today." : "Records one more step toward it today.";
    rows.prepend(done);
    all.unshift(done);
  }
  for (const k of all) {
    if (k === primary) continue;
    const said = MORE_WORDS[k.dataset.action];
    const label = k.querySelector("span");
    if (said && label) {
      label.textContent = said[0];
      k.dataset.hint = said[1];
    }
  }
  rows.classList.add("more");
  rows.setAttribute("role", "group");
  rows.setAttribute("aria-label", "More");
  const stiles = root.querySelector(":scope > .stiles");
  if (stiles) rows.append(stiles); // the Step's sizes come after the keys, as they did below the action keys
  const more = el("button", "row quiet more-key", "More");
  more.type = "button";
  more.dataset.more = "";
  press(more);
  more.setAttribute("aria-expanded", "false");
  more.addEventListener("click", () => {
    const open = rows.toggleAttribute("data-open");
    more.setAttribute("aria-expanded", String(open));
    more.textContent = open ? "Fewer" : "More";
    if (open) rows.scrollIntoView?.({ block: "nearest" });
  });
  const hasMore = rows.children.length > 0;
  if (hasMore) pr.append(more);
  keys.append(pr);
  if (hasMore) keys.append(rows);
  root.append(keys);
  return { block, more, list: rows };
}
