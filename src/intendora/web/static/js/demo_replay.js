// The demo's replay: the turns of Doug's sittings with his AI, stepped by the reader (Previous / Next, the arrow keys). The chat is on one side; on the other the 3x3 the turn
// is building, with its squares as the app's opened block draws them (their titles in them), and the square a turn saved rises in. The last step is Doug's whole grid as the
// demo holds it. The turns come from /demo/replay.json (demo/doug-replay.json: sittings, each with steps), so a longer exchange needs no change here.
import { readTheme, applyDerived, paintSquare, setPlaceColours, liftTo, heightOf, animateHeight } from "./square.js";

const RING = [0, 1, 2, 5, 8, 7, 6, 3]; // a position 1..8 runs clockwise from the top left of a 3x3
const PLACES = ["4-4", "4-5", "4-6", "5-6", "6-6", "6-5", "6-4", "5-4"];
const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};
const into = (group, id) => {
  group[id] = group[id] || {};
  return group[id];
};
const savedOf = (s) => (Array.isArray(s.saved) ? s.saved : s.saved ? [s.saved] : []);

const node = (s, done) => {
  const base = { node_id: s.id, title: s.title, owner: "person" };
  if (s.kind === "goal") return { ...base, type: "goal", goal_kind: "main", state: "centre" };
  if (s.kind === "pillar") return { ...base, type: "goal", goal_kind: "lasting", state: "active", icon: s.icon };
  const type = { milestone: "milestone", step: "step", habit: "habit" }[s.kind];
  const open = { ...base, type, state: "active", priority: "i", level: 0, done_today: 0, target: 1, label: "0/1", badge: "0/1" };
  return done ? { ...open, level: 1, done_today: 1, label: "1/1", badge: "1/1" } : open;
};

// What each 3x3 holds after step k: its nine places by index, from what the steps saved (and what was already there, minus what was removed).
function stateAt(steps, k) {
  const st = { goal: {}, pillar: {}, milestone: {}, doneIds: new Set(), known: {}, titles: {}, leaving: new Set(steps[k].removed || []) };
  const gone = new Set();
  const put = (s) => {
    if (s.kind === "done") { st.doneIds.add(s.id); return; }
    st.known[s.id] = s;
    if (s.kind === "goal") st.goal["4"] = s;
    else if (s.kind === "pillar") { st.goal[RING[s.pos - 1]] = s; into(st.pillar, s.id)["4"] = s; }
    else if (s.kind === "milestone" || s.kind === "habit") {
      into(st.pillar, s.parent)[RING[s.pos - 1]] = s;
      if (s.kind === "milestone") into(st.milestone, s.id)["4"] = s;
    } else if (s.kind === "step") into(st.known[s.parent]?.kind === "pillar" ? st.pillar : st.milestone, s.parent)[RING[s.pos - 1]] = s;
  };
  for (const s of steps.slice(0, k + 1)) {
    Object.assign(st.titles, s.titles || {});
    if (s !== steps[k]) for (const id of s.removed || []) gone.add(id); // a square taken off in this very step is still drawn, faded
    for (const it of [...(s.already || []), ...savedOf(s)]) put(it);
  }
  for (const group of [st.goal, ...Object.values(st.pillar), ...Object.values(st.milestone)]) {
    for (const [at, it] of Object.entries(group)) if (gone.has(it.id)) delete group[at];
  }
  return st;
}

export async function openReplay(opener) {
  const [data, day] = await Promise.all([
    fetch("/demo/replay.json", { cache: "no-cache" }).then((r) => r.json()),
    fetch("/api/day", { cache: "no-cache" }).then((r) => r.json()),
  ]);
  const sittings = data.sittings;
  const steps = sittings.flatMap((t, i) =>
    t.steps.map((s) => ({ ...s, sitting: i, talk: s.talk || [s.ai && { who: "ai", words: s.ai }, s.me && { who: "me", words: s.me }].filter(Boolean) })),
  );
  const starts = sittings.map((_, i) => steps.findIndex((s) => s.sitting === i));
  const N = steps.length;
  const theme = readTheme();
  applyDerived(theme);
  const all = steps.flatMap((s) => [...(s.already || []), ...savedOf(s)]);
  const titles = Object.fromEntries(all.filter((s) => s?.title).map((s) => [s.id, s.title]));
  const pillars = all.filter((s) => s.kind === "pillar");
  const dayNodes = Object.fromEntries(day.nodes.map((n) => [n.node_id, n]));

  const root = el("div", "replay");
  root.id = "replay";
  root.setAttribute("role", "dialog");
  root.setAttribute("aria-modal", "true");
  root.setAttribute("aria-label", "How Doug's AI built his grid");
  const head = el("header", "replay-head");
  const heading = el("h2", "", "How Doug's AI built his grid");
  const sub = el("span", "replay-sub");
  const pos = el("span", "replay-pos");
  pos.setAttribute("aria-live", "polite");
  const close = el("button", "low replay-close", "Close");
  close.type = "button";
  const title = el("div", "replay-title");
  title.append(heading, sub);
  head.append(title, pos, close);
  const sit = el("nav", "replay-sittings");
  sit.setAttribute("aria-label", "Sittings");
  const jumps = sittings.map((t, i) => {
    const b = el("button", "low", t.key || t.title);
    b.type = "button";
    b.onclick = () => { cur = starts[i]; render(false); };
    sit.append(b);
    return b;
  });
  sit.hidden = sittings.length < 2;
  const chat = el("div", "replay-chat");
  const saved = el("div", "replay-saved");
  const side = el("section", "replay-grid");
  const body = el("div", "replay-body");
  const where = el("div", "replay-where");
  const crumbs = el("p", "replay-crumbs");
  const map = el("div", "minimap");
  map.setAttribute("role", "img");
  for (let i = 0; i < 9; i++) map.append(el("div"));
  where.append(crumbs, map);
  const board = el("div", "replay-board");
  board.setAttribute("role", "img");
  const label = el("p", "replay-label");
  side.append(where, board, label);
  const foot = el("footer", "replay-foot");
  const prev = el("button", "low", "Previous");
  const next = el("button", "replay-next");
  prev.type = next.type = "button";
  foot.append(prev, next);
  body.append(chat, saved, side);
  root.append(head, sit, body, foot);

  let cur = 0;

  const tile = (item, st, isCentre) => {
    const e = el("div");
    e.setAttribute("role", "gridcell");
    if (!item) {
      paintSquare(e, null, theme, false);
      e.classList.add("tile");
      return e;
    }
    const n = node({ ...item, title: st.titles[item.id] || item.title }, st.doneIds.has(item.id));
    paintSquare(e, n, theme, isCentre);
    e.classList.add("tile");
    const icon = [...e.querySelectorAll(":scope > svg")].find((v) => !v.classList.contains("kg")) || null;
    e.textContent = "";
    const name = el("span", "name", n.title);
    name.dataset.len = n.title.length <= 12 ? "short" : n.title.length <= 20 ? "middle" : n.title.length <= 28 ? "long" : "longest";
    e.append(name);
    const top = el("div", "top");
    const counts = ["milestone", "habit", "step"].includes(n.type);
    if (icon && !counts) top.append(icon);
    if (counts) top.append(el("span", "count", n.badge));
    e.append(top);
    if (st.leaving.has(item.id)) e.classList.add("leaving");
    return e;
  };

  function drawBoard(k, animate) {
    const s = steps[k];
    const st = stateAt(steps, k);
    const [kind, id] = s.view.split(":");
    const fresh = new Set(savedOf(s).length > 3 ? [] : savedOf(s).map((x) => x.id)); // a step that saved a whole grid marks none of them
    const upTo = steps.slice(0, k + 1).flatMap((x) => [...(x.already || []), ...savedOf(x)]);
    const seen = pillars.filter((p) => upTo.includes(p));
    const nameOf = (i) => st.titles[i] || titles[i];
    setPlaceColours(seen.map((p) => ({ cell: PLACES[p.pos - 1], node_id: p.id })), theme);
    board.replaceChildren();
    board.className = `replay-board ${kind === "grid" ? "nine" : "one"}`;
    const rises = [];
    if (kind === "grid") {
      setPlaceColours(day.cells.filter((c) => c.node_id), theme);
      const byCell = Object.fromEntries(day.cells.map((c) => [c.cell, c.node_id]));
      for (let b = 0; b < 9; b++) {
        const block = el("div", "rblock");
        for (let c = 0; c < 9; c++) {
          const r = Math.floor(b / 3) * 3 + Math.floor(c / 3) + 1;
          const col = (b % 3) * 3 + (c % 3) + 1;
          const n = dayNodes[byCell[`${r}-${col}`]];
          const cell = el("div", "rcell");
          const e = el("div");
          e.setAttribute("role", "gridcell");
          paintSquare(e, n || null, theme, n?.state === "centre");
          cell.append(e);
          block.append(cell);
        }
        board.append(block);
      }
    } else {
      const set = (kind === "goal" ? st.goal : kind === "pillar" ? st.pillar[id] : st.milestone[id]) || {};
      const block = el("div", "block");
      for (let r = 0; r < 3; r++) {
        const row = el("div", "block-row");
        for (let c = 0; c < 3; c++) {
          const item = set[r * 3 + c];
          const t = tile(item, st, kind === "goal" && r * 3 + c === 4);
          if (item && fresh.has(item.id)) {
            t.classList.add("newest");
            if (animate && !reduced()) rises.push(t);
          }
          row.append(t);
        }
        block.append(row);
      }
      board.append(block);
    }
    for (const t of rises) {
      const to = heightOf(t);
      liftTo(t, theme, 0);
      t.classList.add("arriving");
      requestAnimationFrame(() => {
        t.classList.add("arrived");
        animateHeight(t, theme, to, 420);
      });
    }
    const names = ["Main goal"];
    if (kind === "pillar") names.push(nameOf(id));
    if (kind === "milestone") names.push(nameOf(st.known[id].parent), nameOf(id));
    crumbs.replaceChildren(...names.flatMap((n, i) => [...(i ? [document.createTextNode(" › ")] : []), i === names.length - 1 ? el("b", "", n) : document.createTextNode(n)]));
    if (kind === "grid") crumbs.replaceChildren(el("b", "", "Doug's grid in the demo"));
    const blockAt = kind === "goal" ? 4 : kind === "pillar" ? RING[st.known[id].pos - 1] : -1;
    map.hidden = blockAt < 0;
    for (const [i, d] of [...map.children].entries()) {
      if (i === blockAt) d.setAttribute("aria-current", "true");
      else d.removeAttribute("aria-current");
    }
    map.setAttribute("aria-label", blockAt >= 0 ? `This block is block ${blockAt + 1} of 9` : "");
    board.setAttribute("aria-label", `${names.join(", then ")}, after step ${k + 1}`);
  }

  function drawChat() {
    chat.replaceChildren();
    const s = steps[cur];
    if (s.intro) chat.append(el("p", "replay-intro", s.intro));
    steps.slice(0, cur + 1).forEach((x, i) => {
      if (x.sitting !== s.sitting) return; // the chat is this sitting's: an earlier sitting was another evening
      const now = i === cur;
      const turn = el("div", `turn${now ? " now" : ""}`);
      let named = false;
      for (const t of x.talk) {
        const side = el("div", `spk ${t.who}`);
        if (t.who === "ai" && now && !named) {
          side.append(el("span", "spk-name", "Doug's AI"));
          named = true;
        }
        side.append(el("p", "bubble", t.words));
        turn.append(side);
      }
      if (turn.childNodes.length) chat.append(turn);
    });
    const now = (id) => steps[cur].titles?.[id] || titles[id];
    saved.replaceChildren();
    if (s.reason) saved.append(el("p", "saved", `Saved on the link from "${now(s.reason.id)}" up to ${s.reason.to || "the main goal"}, as the reason: ${s.reason.text}`));
    else if (savedOf(s).length || s.removed) saved.append(el("p", "saved", s.note));
    else chat.append(el("p", "replay-note", s.note));
    saved.hidden = !saved.childNodes.length;
    const showTop = () => { chat.scrollTop = Math.max(0, (chat.querySelector(".turn.now")?.offsetTop ?? chat.scrollHeight) - chat.offsetTop - 8); };
    showTop();
    requestAnimationFrame(showTop);
  }

  function render(animate) {
    const s = steps[cur];
    pos.textContent = `${cur + 1} / ${N}`;
    sub.textContent = sittings[s.sitting].title;
    for (const [i, b] of jumps.entries()) b.setAttribute("aria-pressed", String(i === s.sitting));
    prev.disabled = cur === 0;
    next.textContent = cur === N - 1 ? "Open his grid" : "Next";
    drawChat();
    drawBoard(cur, animate);
    body.scrollTop = 0;
    jumps[s.sitting].scrollIntoView({ inline: "center", block: "nearest" });
    const first = savedOf(s)[0];
    const as = { goal: "the main goal", pillar: "a pillar", milestone: "a milestone", step: "a step", habit: "a habit" };
    const more = savedOf(s).length > 1 ? ` and ${savedOf(s).length - 1} more` : "";
    if (s.removed) label.textContent = `Taken off his days: ${s.removed.map((id) => titles[id]).join(", ")}`;
    else label.textContent = !first ? "" : first.kind === "done" ? `Done: ${titles[first.id]}` : `Saved as ${as[first.kind]}: ${first.title}${more}`;
  }

  let closed = false;
  const behind = [...document.body.children]; // the page behind is out of reach (keys, reading) while the replay is open
  function finish(fromPop) {
    if (closed) return;
    closed = true;
    document.removeEventListener("keydown", onKey, true);
    root.remove();
    for (const e of behind) e.inert = false;
    document.body.classList.remove("replay-open");
    if (!fromPop && history.state?.replay) history.back();
    opener?.focus();
  }
  const go = (d) => {
    if (d > 0 && cur === N - 1) return finish(false);
    const n = Math.min(N - 1, Math.max(0, cur + d));
    if (n === cur) return;
    cur = n;
    render(true);
  };
  function onKey(e) {
    if (e.key === "Escape") { e.preventDefault(); finish(false); }
    else if (e.key === "ArrowRight") { e.preventDefault(); go(1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); go(-1); }
    else if (e.key === "Tab") {
      const keys = [...root.querySelectorAll("button:not([disabled])")].filter((b) => b.offsetParent);
      if (!keys.length) return;
      const at = keys.indexOf(document.activeElement);
      const to = e.shiftKey ? (at <= 0 ? keys.length - 1 : at - 1) : at === keys.length - 1 ? 0 : at + 1;
      e.preventDefault();
      keys[to].focus();
    }
  }
  close.onclick = () => finish(false);
  prev.onclick = () => go(-1);
  next.onclick = () => go(1);
  document.addEventListener("keydown", onKey, true);
  addEventListener("popstate", () => finish(true), { once: true });
  history.pushState({ replay: true }, "");
  document.body.classList.add("replay-open");
  for (const e of behind) e.inert = true;
  document.body.append(root);
  render(false);
  next.focus();
}
