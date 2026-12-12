// The setup: one small screen. What it shows is `GET /api/setup/state` (the next question, what is saved); what it sends is `save`.
// It decides no order and matches no words: the service says what is next and what is still missing. Text is always written through the DOM.
import { read, write } from "./api.js";
import { followTheGraph } from "./watch.js";

const WORDS = {
  next: "Next",
  notYet: "Not yet known",
  pickDay: "Pick a day instead",
  copy: "Copy the prompt",
  pasteHere: "Paste the AI's answer here",
  use: "Use these",
  mainGoal: "Make this the main goal",
  loose: "Not under a pillar yet",
  said: "What you said",
  moveUnder: "Move under another pillar",
  back: "Back",
  fold: "Your setup goes on with your AI, whenever you next talk. If your AI drifts, say: refocus.",
  unfold: "See the next question",
  done: "Your setup is done.",
  intro: "Intendora puts one main goal in the centre of a 9x9 grid and breaks it down until each day shows what to do next, with your reason on every link.",
};
const PLACES = { 1: [1, 1], 2: [1, 2], 3: [1, 3], 4: [2, 3], 5: [3, 3], 6: [3, 2], 7: [3, 1], 8: [2, 1] }; // a square of a block: [row, column]
const SAID_LABELS = { told_as: "In your words", reason: "How it helps", test_of_done: "Test of done", target_date: "By", due_date: "By", minimum: "Smallest version", schedule: "Days", when_where: "Cue" }; // the plain label of each field the person said

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}

// A key answers on press: it goes down on pointerdown and commits on release.
function key(label, onTap, kind = "low", attrs) {
  const b = el("button", label, { type: "button", class: kind === "stile" ? "stile" : `skey ${kind}`, ...(attrs || {}) });
  b.addEventListener("click", onTap);
  b.addEventListener("pointerdown", () => b.classList.add("down"));
  for (const type of ["pointerup", "pointercancel", "pointerleave", "blur"]) b.addEventListener(type, () => b.classList.remove("down"));
  return b;
}

// The input for the kind of the field asked. Returns { node, value() }, the value being what the person gave, or null when nothing is given yet.
function inputFor(next) {
  const options = (next.kind !== "text" && next.choices) || []; // the choices are the server's
  if (options.length) {
    const many = next.kind === "weekdays" || next.kind === "list";
    const picked = new Set();
    const row = el("div", null, { class: "stiles", role: "group", "aria-label": next.say });
    for (const o of options) {
      row.append(key(o.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase()), () => {
        if (many && picked.has(o)) picked.delete(o);
        else {
          if (!many) picked.clear();
          picked.add(o);
        }
        for (const t of row.children) t.setAttribute("aria-pressed", String(picked.has(t.dataset.value)));
      }, "stile", { "aria-pressed": "false", "data-value": o }));
    }
    return { node: row, value: () => (!picked.size ? null : many ? [...picked] : [...picked][0]) };
  }
  const date = next.kind === "date";
  const field = date ? el("input", null, { type: "month", class: "pit" }) : el("textarea", null, { rows: "2", class: "pit", enterkeyhint: "done", autocapitalize: "sentences", autocomplete: "off" });
  field.setAttribute("aria-label", next.say);
  if (next.kind === "number") field.setAttribute("inputmode", "numeric");
  // A date is a month until the person asks for a day: a month control cannot hold a day, and a day control cannot hold a month.
  const wrap = el("div", null, { class: "sq-box" });
  wrap.append(field);
  if (date) {
    wrap.append(key(WORDS.pickDay, () => {
      field.type = field.type === "month" ? "date" : "month";
      field.value = "";
    }));
  }
  const given = () => field.value.trim();
  return { node: wrap, value: () => (given() === "" ? null : next.kind === "number" ? Number(given()) : given()) };
}

// 4.5 and 4.9: each goal around the centre is set to pillar or later (one save of its role, by id); `Next` then records today on the centre.
function goalRoles(state, saveNode) {
  const list = el("div", null, { class: "slist",  "data-goals": "" });
  for (const goal of state.nodes.filter((n) => n.type === "Goal" && n.role !== "centre")) {
    const row = el("div", null, { class: "sq-box",  "data-goal": goal.id });
    const tiles = el("div", null, { class: "stiles",  role: "group", "aria-label": goal.title });
    for (const role of ["pillar", "later"]) {
      tiles.append(key(role[0].toUpperCase() + role.slice(1), () => saveNode({ id: goal.id, fields: { role } }), "stile", { "aria-pressed": String(goal.role === role), "data-role": role }));
    }
    row.append(el("span", goal.title, { class: "swords" }), tiles);
    list.append(row);
  }
  const today = new Date();
  const day = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  return { node: list, value: () => day };
}

// The entries of a typed list: one per line (a bullet or a number in front is dropped), else one per semicolon, else one per comma when there are three or more.
export function listEntries(words) {
  const text = String(words || "").trim();
  const lines = text.split(/\r?\n/).map((l) => l.replace(/^\s*(?:[-*•]|\d+[.)])\s*/, "").trim()).filter(Boolean);
  if (lines.length > 1) return lines;
  const one = lines[0] || "";
  const bySemicolon = one.split(";").map((x) => x.trim()).filter(Boolean);
  if (bySemicolon.length > 1) return bySemicolon;
  const byComma = one.split(/\s*,\s*(?:and\s+)?|\s+and\s+/).map((x) => x.trim()).filter(Boolean);
  return one.split(",").length >= 3 ? byComma : [one].filter(Boolean);
}

// What a typed answer to a pillar question saves, one body for each pillar named (the batch the save takes), or null when the question is not one that names pillars.
function pillarsNamed(next, value) {
  const save = next.save || {};
  if (typeof value !== "string" || value === WORDS.notYet || save.field) return null;
  const naming = save.type === "Goal" && save.fields?.role === "pillar"; // the main parts of the goal
  const others = next.names_pillars === true; // the other goals or areas that belong around it (4.o1): they become pillars, not a note
  if (!naming && !others) return null;
  const entries = listEntries(value).slice(0, 12);
  if (!entries.length || (naming && entries.length < 2)) return null; // one entry takes the ordinary way
  const base = naming ? save : { type: "Goal", fields: { role: "pillar" } };
  const { answers, ...own } = base;
  return entries.map((title) => ({ ...own, fields: { ...(own.fields || {}), title } }));
}

// What is asked, with its input and its keys. `send(fields)` saves; `stop` is the refusal's place.
function question(next, send, state, saveNode) {
  const card = el("div", null, { class: "sq-box" });
  // The words are drawn as the service gives them in paragraphs: the part's title, each method text on its own, the why, and the question last.
  let text;
  if (next.shown) {
    text = el("div", null, { class: "stext", "data-say": "" });
    text.append(el("p", next.shown.title, { class: "stext-lead" }));
    for (const line of [...next.shown.methods, next.shown.why]) if (line) text.append(el("p", line, { class: "stext-rest stext-method" }));
    if (next.shown.ask) text.append(el("p", next.shown.ask, { class: "stext-rest stext-ask" }));
  } else {
    text = el("p", next.say, { class: "stext", "data-say": "" });
    // A long question is a title on its first sentence and plain text for the rest (the words, and their order, are the same).
    const cut = next.say.search(/[.?!]\s/);
    if (next.say.length > 120 && cut > 0) {
      text.textContent = "";
      text.append(el("span", next.say.slice(0, cut + 1), { class: "stext-lead" }), " ", el("span", next.say.slice(cut + 2), { class: "stext-rest" }));
    }
  }
  const choosing = next.save.field === "goals_chosen_on"; // 4.5 and 4.9: each goal is ring or later, then the day is recorded on the centre
  const pathLines = next.save.field === "path" || next.save.field === "path_kept_on" || next.save.field === "grid_chosen_on" || next.save.field === "reviews_offered"; // GR32, GR37: the path is the setup's pick; the page shows a key to keep it and each other path's line with a key to take it, never an empty box
  const input = choosing ? goalRoles(state, saveNode) : pathLines ? { node: document.createDocumentFragment(), value: () => null } : inputFor(next);
  const message = el("p", null, { class: "sstatus", role: "status" });
  const keys = el("div", null, { class: pathLines ? "skeys in-flow" : "skeys" }); // the path screen's only key follows the last path in the layout: sticking to the bottom, it printed over the paths
  if (pathLines) for (const other of next.alternatives || []) input.node.append(...(other.line ? [el("p", other.line, { class: "sremind", "data-path-line": "" })] : []), key(other.say, () => saveNode(other.save), "low", { "data-alternative": "" }));
  else keys.append(key(WORDS.next, () => {
    const value = input.value();
    if (value !== null) return send(value, message);
    // GR28: Next with nothing chosen says what to do, in plain words
    const noAnswer = next.kind === "date" ? "Pick a month, or pick a day instead" : next.choices?.length && next.kind !== "text" ? "Pick one" : "Write an answer"; // a date control holds only a date: words typed into it never reach the page
    message.textContent = next.not_yet_known && !choosing ? `${noAnswer}, or answer "${WORDS.notYet}".` : `${noAnswer} first.`;
  }, "primary"));
  // a question may carry other answers, each with its own save (set a goal aside, start with another goal): one key each, its save sent as it is
  for (const other of pathLines ? [] : next.alternatives || []) keys.append(key(other.say, () => saveNode(other.save), "low", { "data-alternative": "" }));
  if (next.not_yet_known && !choosing) keys.append(key(WORDS.notYet, () => send(WORDS.notYet, message)));
  card.append(text);
  card.append(input.node, message, keys);
  return card;
}

// A goal's block of nine: the goal in the middle, each saved node on its own square as its plain title, an empty square as an empty outline.
function block(centre, nodes) {
  const grid = el("div", null, { class: "dbgrid dblock", role: "grid" });
  const cell = (cls, title, [row, col], attrs) => {
    const sq = el("div", null, { class: `dbsq ${cls}`, role: "gridcell", ...attrs });
    sq.style.gridArea = `${row} / ${col}`;
    if (title) sq.append(el("span", title, { class: "dbtitle" }));
    grid.append(sq);
  };
  cell(centre.role === "centre" ? "dbcentre dbmain" : "dbcentre", centre.title, [2, 2]);
  for (const place of Object.keys(PLACES)) {
    const n = nodes.find((x) => String(x.square) === place);
    cell(n ? "dbsaved" : "dbempty", n?.title, PLACES[place], n ? { "data-node": n.id } : {});
  }
  return grid;
}

// Each thing the person said about a node, in their exact words, under a short plain label.
function saidLines(n, state) {
  const under = state.nodes.find((x) => x.id === n.under?.id);
  return Object.entries(n.fields || {}).flatMap(([field, words]) => {
    const label = field === "reason" && under ? `How it helps ${under.title}` : SAID_LABELS[field];
    if (!label) return []; // a stored field the person never said (a flag, a day recorded) is not shown
    // a day is written as everywhere else in the page ("By Dec 30, 2026"), never as the stored 2026-12-30
    const day = (field === "target_date" || field === "due_date") && /^(\d{4})-(\d{2})-(\d{2})/.exec(String(words));
    const month = (field === "target_date" || field === "due_date") && /^(\d{4})-(\d{2})$/.exec(String(words)); // a date given as a month: "By April 2027", as the page says it elsewhere
    const lang = document.documentElement.lang || undefined;
    const said = day
      ? `By ${new Intl.DateTimeFormat(lang, { day: "numeric", month: "short", year: "numeric" }).format(new Date(+day[1], +day[2] - 1, +day[3]))}`
      : month
        ? `By ${new Intl.DateTimeFormat(lang, { month: "long", year: "numeric" }).format(new Date(+month[1], +month[2] - 1, 1))}`
        : `${label}: ${[].concat(words).join(", ")}`;
    return [el("p", said, { class: "sremind", "data-said-field": field })];
  });
}

// What is saved, goal by goal, in the person's own words: the keys are theirs (make a Goal the main goal, move a Habit under another goal).
function savedList(state, send) {
  const wrap = el("div", null, { class: "slist" });
  const goals = state.nodes.filter((n) => n.type === "Goal").sort((a, b) => (b.role === "centre") - (a.role === "centre"));
  // A node's row: its title (a goal's is the heading above, so none), what the person said, then its keys.
  const row = (n, extra) => {
    const line = el("div", null, { class: "sq-box", "data-node": n.id });
    const message = el("p", null, { class: "sstatus", role: "status" });
    if (n.type !== "Goal") line.append(el("span", `${n.type}: ${n.title}`, { class: "swords" }));
    line.append(...saidLines(n, state), ...extra(message), message);
    return line;
  };
  const moveKeys = (n, message) => {
    const targets = el("div", null, { class: "stiles" });
    targets.hidden = true;
    for (const goal of goals.filter((x) => x.id !== n.under?.id)) targets.append(key(goal.title, () => send({ id: n.id, under: goal.id }, message), "stile"));
    return [key(WORDS.moveUnder, () => (targets.hidden = !targets.hidden), "low"), targets];
  };
  const section = (title, rows, attrs) => {
    const box = el("section", null, { class: "sq-box", ...attrs });
    box.append(el("h2", title, { class: "dbhead" }), ...rows);
    wrap.append(box);
  };
  const placed = new Set(goals.map((g) => g.id));
  for (const g of goals) {
    const rows = [];
    const own = row(g, (m) => (g.role === "centre" ? [] : [key(WORDS.mainGoal, () => send({ id: g.id, fields: { role: "centre" } }, m), "low")]));
    if (own.children.length > 1) rows.push(own); // more than its message line: the goal's own words or its key
    const inside = state.nodes.filter((x) => x.under?.id === g.id); // what sits in this goal's block of nine, goals included
    const children = inside.filter((x) => x.type !== "Goal");
    for (const n of children) {
      placed.add(n.id);
      rows.push(row(n, (m) => (n.type === "Habit" ? moveKeys(n, m) : [])));
    }
    if (inside.some((n) => n.square)) rows.unshift(block(g, inside));
    section(`${g.title}${g.role === "later" ? " (for later)" : ""}`, rows, { "data-goal-card": g.id });
  }
  const loose = state.nodes.filter((n) => !placed.has(n.id));
  if (loose.length) section(WORDS.loose, loose.map((n) => row(n, (m) => (n.type === "Habit" ? moveKeys(n, m) : []))), { "data-loose": "" });
  return wrap;
}

// What the person said that answers no question yet: their words, read only (the server lists every note not let go of).
function said(notes) {
  const box = el("section", null, { class: "sq-box", "data-said": "" });
  box.append(el("h2", WORDS.said, { class: "dbhead" }));
  for (const n of notes) box.append(el("p", n.words, { class: "swords", "data-note": n.id }));
  return box;
}

// Copy and paste, for a person with no connector: the server writes the prompt and reads the pasted block; the page parses nothing.
// `Use these` sends the block; the server saves it, like the AI route, and answers with what it stored in words.
function paste(refresh) {
  const box = el("div", null, { class: "sq-box",  "data-paste": "" });
  const area = el("textarea", null, { rows: "4", class: "pit", "data-paste-area": "", "aria-label": WORDS.pasteHere, autocomplete: "off" });
  const shown = el("div", null, { class: "sq-box" });
  const alert = (words) => shown.replaceChildren(el("p", words, { class: "swords", role: "alert" }));
  const keys = el("div", null, { class: "skeyrow" }); // in the flow of the box, never the sticky bar: it must not cover the text box
  keys.append(
    key(WORDS.copy, async () => {
      const out = await write("read_paste_prompt", {});
      if (!out.ok) return alert(out.message);
      await navigator.clipboard.writeText(out.answer.result.prompt);
    }, "low", { "data-action": "copy-prompt" }),
    key(WORDS.use, async () => {
      const out = await write("paste_answer", { text: area.value });
      if (!out.ok) return alert(out.message);
      refresh(out.answer.result.saved || []);
    }, "low", { "data-action": "accept-paste" }),
  );
  box.append(area, keys, shown);
  return box;
}

// `back`: the screen was opened from the menu in place of what is on show, and its key puts that back.
export function mountSetup({ host, back = false, goal = null, compact = false, initial = null, folded = false }) {
  const root = el("section", null, { id: compact ? "setup-home" : "setup", class: "setup" });
  if (compact) host.before(root); // Home (GR28): while a setup is going on, the card sits above the grid, so the next question is in the first screen
  else host.replaceWith(root);
  const card = el("div", null, { class: "scard" });
  if (!compact && !back && !goal) root.append(el("p", WORDS.intro, { class: "stext sintro", "data-intro": "" })); // the empty first screen says what Intendora is (GR28)
  root.append(card);
  root.hidden = true; // shown with its first answer: never an empty card
  let fold = compact && folded; // an AI asks the questions: the card is one quiet line until the person asks to see the next one

  // Sends a body (or nothing), then reads the state again and draws it. A refusal is shown in `message`, where the person acted.
  async function send(body, message) {
    if (body) {
      const out = await write("save", body);
      if (!out.ok) {
        if (message) message.textContent = out.message;
        return;
      }
    }
    await draw();
  }

  const stateRead = () => read(goal ? `/api/setup/state?goal=${encodeURIComponent(goal)}` : "/api/setup/state");
  let shown = ""; // the state last drawn: a stamp that moved for the page's own save redraws nothing
  let typed = null; // the words the person just typed here: if the next question asks for their own words, these are those words
  let finished = null; // whether the setup was finished the last time it was drawn
  let seed = compact && initial?.next?.save?.field !== "goals_chosen_on" ? initial : null; // the Home card's first drawing needs only the question the day already carries
  async function draw(saved = []) {
    const out = seed ? { ok: true, answer: seed } : await stateRead();
    seed = null;
    shown = out.ok ? JSON.stringify(out.answer) : "";
    const words = typed;
    typed = null;
    const again = out.ok && words && out.answer.next?.save?.field === "told_as" ? out.answer.next.save : null;
    if (again && (await write("save", { id: again.id, fields: { told_as: words } })).ok) return draw(); // never asked twice for what was just typed
    card.replaceChildren();
    root.hidden = false;
    if (!out.ok) {
      card.append(el("p", out.message, { class: "swords", role: "alert" }));
    } else {
      const state = out.answer;
      if (state.finished) document.dispatchEvent(new CustomEvent("intendora:setup-finished")); // the page's "Not set up yet" line leaves
      if (state.finished && finished === false && !compact && !localStorage.getItem("intendora:first-day-seen")) {
        // the last save finished the setup: its last part is the first day, which opens on a fresh grid
        sessionStorage.setItem("intendora:first-day", "1");
        localStorage.setItem("intendora:first-day-seen", "1"); // once: a later save afterwards does not open it again
        return location.reload();
      }
      if (state.finished && finished === false && !state.next && !compact) {
        // finished by the save just made: the grid, not a card that says it is done
        if (back) return root.replaceWith(host);
        return location.reload();
      }
      finished = state.finished;
      if (compact && !state.next) return root.remove();
      const ask = (value, message) => {
        const { field, ...target } = state.next.save; // a new node: next.save is the body, role and predecessor_id already in `fields`
        const named = pillarsNamed(state.next, value); // the pillars: each entry of a typed list is a pillar of its own
        if (named) return send({ items: named }, message);
        typed = typeof value === "string" && value !== WORDS.notYet ? value : null;
        // a square and the reason of a link are named at the top of the body; every other answer is a field of the node
        const top = state.next.kind === "square" ? "square" : field === "reason" ? "reason" : null;
        return send(top ? { ...target, fields: target.fields || {}, [top]: value } : { ...target, fields: { ...target.fields, [field || "title"]: value } }, message);
      };
      if (state.next) card.append(question(state.next, ask, state, (body) => send(body)));
      else if (state.finished) card.append(el("p", WORDS.done, { class: "stext" }));
      if (compact) return;
      card.append(savedList(state, (body, message) => send(body, message)));
      if (state.notes?.length) card.append(said(state.notes));
      card.append(paste(draw));
      if (saved.length) {
        const list = el("ul", null, { class: "slist" });
        list.append(...saved.map((w) => el("li", w, { "data-saved": "" })));
        card.append(list);
      }
    }
    if (back) {
      const keys = el("div", null, { class: "skeys" });
      keys.append(key(WORDS.back, () => root.replaceWith(host)));
      // another menu screen chosen: this one is put away (one screen at a time)
      const putAway = () => {
        document.removeEventListener("intendora:menu-close", putAway);
        if (root.isConnected) root.replaceWith(host);
      };
      document.addEventListener("intendora:menu-close", putAway);
      card.append(keys);
    }
  }
  if (fold) {
    card.append(
      el("p", WORDS.fold, { class: "stext", "data-fold": "" }),
      key(WORDS.unfold, () => {
        fold = false;
        draw();
      }, "low", { "data-unfold": "" }),
    );
    root.hidden = false;
  } else draw();
  // An AI may save while the page is open: the question is the graph's (watch.js). Words being typed are never replaced: the next check asks again.
  followTheGraph(async () => {
    if (!root.isConnected || fold) return true;
    if ([...card.querySelectorAll("input, textarea")].some((i) => i.value && i.type !== "hidden")) return false;
    const out = await stateRead();
    if (out.ok && JSON.stringify(out.answer) !== shown) {
      seed = out.answer;
      await draw();
    }
    return true;
  });
  return root;
}
