// The setup in the app: one question of the served script per screen, answers saved as drafts while they are typed.
// Every question text, label, placeholder and position comes from the service; this file holds only the person's keys and the
// words of the screen itself. Text is always written through the DOM (an answer is the person's or an AI's words, never markup).
// It reads on opening and after a save that moves on, and never on a timer.
import { read, write } from "./api.js";
import { mountKeep } from "./keep.js";
import { buildDraftBlock } from "./draftblock.js";
import { shapeOf, buildSittingB } from "./sitting_b.js";
import { shapeOf as laterShape, buildLater } from "./later_ideas.js";
import { shapeOfC1, buildSittingC1 } from "./sitting_c1.js";
import { shapeOfC3, buildSittingC3 } from "./sitting_c3.js";
import { shapeOfPickers, buildPickers } from "./setup_pickers.js";
import { shapeOfRing, buildRing } from "./ring_check.js";
import { shapeOf as shapeOfC2, buildSittingC2, chosenHabits, habitCards, habitsOfDay } from "./sitting_c2.js";

const WORDS = {
  start: "Start with your main Goal",
  continue: "Continue your setup",
  next: "Next",
  back: "Back",
  skip: "Skip",
  notYet: "Not yet known",
  another: "Add another",
  all: "That is all",
  earlier: "Earlier answers",
  retry: "Retry",
  saved: "Saved as a draft.",
  offline: "Offline · this answer is not saved yet",
  elsewhere: "This question is not answered on this screen yet.",
  reopen: "Reopen the first part",
  goOn: "Go on as it is",
  proposed: "Proposed",
  useWords: "Use these words",
  confirm: "Confirm",
  reject: "Reject",
  reasonLabel: "Your reason",
  suggestion: "Suggested reason",
  needReason: "Say why, in your own words, or use the suggested ones.",
};
const ASKED = ["text", "sentence_with_blanks", "date", "choice", "tick_list", "place_on_block", "rank_list"]; // the kinds this screen asks (and `pick_from_list`: in the detour, and the two goal pickers, drawn by setup_pickers.js)
const MARKER = { not_yet_known: true };
const PLACES = { 1: [1, 1], 2: [1, 2], 3: [1, 3], 4: [2, 3], 5: [3, 3], 6: [3, 2], 7: [3, 1], 8: [2, 1] }; // a place around a Goal: [row, column] in its block
const PAUSE = 600; // a pause in typing, in milliseconds, saves the draft
const ISO = /^\d{4}-\d{2}-\d{2}$/;

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}

// A key answers on press: it goes down on pointerdown and commits on release.
function press(btn) {
  const on = () => btn.classList.add("down");
  const off = () => btn.classList.remove("down");
  btn.addEventListener("pointerdown", on);
  for (const type of ["pointerup", "pointercancel", "pointerleave", "blur"]) btn.addEventListener(type, off);
}
function key(label, onTap, kind, attrs) {
  const b = el("button", label, { type: "button", class: `skey ${kind || "low"}`, ...(attrs || {}) });
  b.addEventListener("click", onTap);
  press(b);
  return b;
}

function longDate(iso) {
  const d = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}
const isMarker = (v) => v && typeof v === "object" && !Array.isArray(v) && v.not_yet_known === true;

// One answer in the person's words.
function plain(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return ISO.test(value) ? longDate(value) : value;
  if (typeof value === "number") return String(value);
  if (isMarker(value)) return WORDS.notYet;
  if (Array.isArray(value)) return value.map(plain).filter(Boolean).join("; ");
  if (typeof value === "object") {
    if (value.that_is_all) return WORDS.all;
    for (const k of ["title", "choice", "item", "because"]) if (typeof value[k] === "string") return plain(value[k]);
    return Object.values(value).map(plain).filter(Boolean).join("; ");
  }
  return String(value);
}

// `named` opens that part (and its goal) at its first unanswered question, as the list of parts asks; `named.question` opens at that question instead.
export function mountSetup({ host, day, notice, named, board = null, decorate = () => {} }) {
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const setup = (day.header && day.header.setup) || {};
  let part = named ? String(named.part) : String(setup.next_session);
  const goalsKept = (day.cells || []).filter((c) => c.node_id).length;
  const waiting = (setup.drafts_waiting || []).some((w) => String(w.session) === part);
  let answered = waiting || goalsKept > 0;
  let returnTo = null; // where the person was when the first part was reopened: { part, qid }

  const root = el("section", null, { id: "setup", class: "setup" });
  host.replaceWith(root);

  let script = null; // the last read of the part
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  let scope = named && named.scope ? String(named.scope) : null;
  let names = null; // AI id -> name, read once when an answer came through an AI
  const drafts = new Map(); // `scope|question|item` -> the draft as the service holds it
  let screen = null; // what is open: { qid, item } and the live bits of its screen

  // ------------------------------------------------------------------ reads
  async function load() {
    const path = `/api/setup/script?session=${encodeURIComponent(part)}${scope ? `&scope=${encodeURIComponent(scope)}` : ""}`;
    const out = await read(path);
    if (!out.ok) {
      notice.problem(out.message);
      return false;
    }
    script = out.answer;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    scope = (script.position && script.position.scope) || scope || "centre";
    drafts.clear();
    for (const d of script.drafts || []) if (String(d.key).startsWith(`${scope}|`)) drafts.set(d.key, d); // another goal's drafts are not this one's
    if ([...drafts.values()].some((d) => String(d.written_via || "").startsWith("ai:"))) await aiNames(); // so a screen never waits for a name
    return true;
  }
  const keyOf = (qid, item) => `${scope}|${qid}|${item}`;
  const questionOf = (qid) => (script.questions || []).find((q) => q.id === qid);
  const draftOf = (qid, item) => drafts.get(keyOf(qid, item)) || null;
  const hasDraft = (qid) => [...drafts.values()].some((d) => d.question === qid);
  const holders = () => script.placeholders || {};

  function filled(text) {
    if (typeof text !== "string") return "";
    const known = holders().date;
    const base = known === undefined || known === null ? text.replace(/\bBy \[date\],\s*/i, "") : text; // a date left unknown drops `By [date],`
    return base.replace(/\[([^\]]+)\](\.?)(\??)/g, (whole, name, dot, mark) => {
      const v = holders()[name.toLowerCase()];
      if (v === undefined || v === null) return whole;
      let out = ISO.test(String(v)) ? longDate(String(v)) : String(v);
      if (mark && /[.!]$/.test(out)) out = out.slice(0, -1); // a title that ends in a stop does not stand before the question mark
      return (/[.!?]$/.test(out) ? out : out + dot) + mark;
    });
  }
  // The questions of a branch of the script (the detour for no goal yet), and the words that offer it.
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const branches = () => (script.session && script.session.branches) || [];
  const branchOf = (qid) => branches().find((b) => (b.questions || []).some((x) => x.id === qid)) || null;
  const offerOf = (qid) => {
    for (const b of branches()) {
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      if (!b.questions || !b.questions.length || (b.replaces_questions || [])[0] !== qid) continue;
      const m = /offers `([^`]+)`/.exec(b.description || "");
      if (m) return { branch: b, label: m[1] };
    }
    return null;
  };
  const isCheck = (x) => Boolean(x.check_of) && Array.isArray(x.choices) && x.choices.includes("Yes");
  const regex = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  // What the part's screen notes say the app shows when `choice` is answered to `qid`, and whether it offers to reopen the first part.
  function sayingFor(qid, choice) {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const note = (script.session && script.session.screen_notes) || "";
    const m = new RegExp(`If ${regex(qid)} is \`${regex(choice)}\`, the app says \`([^\`]+)\``).exec(note);
    if (!m) return null;
    const back = /return point is (\d+\.\d+[a-z]?)/.exec(note);
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const first = ((script.session.needs || {}).kept || [])[0];
    return { text: m[1], reopen: /offers to reopen the first part/.test(note) && first ? { part: first, back: back ? back[1] : qid } : null };
  }
  async function aiNames() {
    if (names) return names;
    names = {};
    const out = await read("/api/connections");
    if (out.ok) for (const c of out.answer.connections || []) names[c.id] = c.name;
    return names;
  }
  const through = (d) => {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const via = d && d.written_via;
    if (typeof via !== "string" || !via.startsWith("ai:")) return null;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    return (names && names[via.slice(3)]) || "an AI";
  };

  // ------------------------------------------------------------------ saving as it is typed
  let timer = 0;
  let pending = null; // { qid, item, body } the newest thing not yet sent
  let sending = false;
  let failed = null; // what the last send could not deliver
  let statusBox = null;
  let offlineBox = null;

  function paintStatus(state) {
    if (!statusBox) return;
    statusBox.textContent = state === "saved" ? WORDS.saved : "";
    if (offlineBox) {
      offlineBox.replaceChildren();
      if (state === "offline") {
        offlineBox.append(el("span", WORDS.offline), key(WORDS.retry, retry, "low"));
      }
    }
  }
  function queue(qid, item, body) {
    pending = { qid, item, body };
    failed = null;
    paintStatus("none");
    clearTimeout(timer);
    timer = setTimeout(flush, PAUSE);
  }
  async function send(p) {
    const held = draftOf(p.qid, p.item);
    const body = { session: part, scope, question: p.qid, item: p.item, ...p.body };
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (held && held.rev) body.base_rev = held.rev;
    // an answer an AI wrote is not replaced by the person's edit: it goes to the service as a version beside it (a stale revision, the service's write rule 8.3)
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        if (held && held.rev && through(held) && p.body && p.body.value !== undefined && JSON.stringify(p.body.value) !== JSON.stringify(held.value)) body.base_rev = 0;
    const out = await write("save_draft", body);
    if (out.ok) {
      const result = out.answer.result || {};
      const d = result.draft || out.answer.draft;
      if (d) drafts.set(d.key || keyOf(p.qid, p.item), d);
      return true;
    }
    if (out.offline) {
      failed = p;
      paintStatus("offline");
    } else {
      notice.problem(out.message);
    }
    return false;
  }
  // Sends everything typed so far, one write at a time, and says whether all of it was saved.
  async function flush() {
    clearTimeout(timer);
    if (sending) return false;
    sending = true;
    let ok = true;
    while (ok && (pending || failed)) {
      const p = pending || failed;
      pending = null;
      failed = null;
      ok = await send(p);
      if (ok && !pending) paintStatus("saved");
    }
    sending = false;
    return ok && !pending && !failed;
  }
  async function retry() {
    if (!failed) return;
    await flush();
  }
  // Waits for a write already on its way, then sends the rest.
  async function settle() {
    clearTimeout(timer);
    while (sending) await new Promise((r) => setTimeout(r, 25));
    return flush();
  }


  // ------------------------------------------------------------------ the proposals an AI made for the question on screen
  // The waiting ones of this question show one at a time. They are read when the question opens and after a decision, never on a timer.
  async function waitingProposals(qid) {
    const out = await read(`/api/proposals?status=waiting&session=${encodeURIComponent(part)}&question=${encodeURIComponent(qid)}`);
    if (!out.ok) return [];
    const asked = questionOf(qid);
    // what the person lists first is hers: no proposal shows on such a question until one of her own lines is saved
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        if (asked && asked.brainstorm_first && ![...drafts.values()].some((d) => d.question === qid && /^\d+$/.test(d.item) && d.value !== null && d.value !== undefined)) return [];
    return (out.answer.proposals || []).filter(
      (p) => p.status === "waiting" && String(p.session) === part && p.scope === scope && p.question === qid
    );
  }
  const proposalTitle = (p) => {
    const body = p.payload || {};
    if (typeof body.title === "string" && body.title) return body.title;
    return plain(body) || "A suggestion";
  };
  function paintProposal(slot, list, cur) {
    slot.replaceChildren();
    const p = list[0];
    if (!p) return;
    const box = el("div", null, { "data-proposal": p.id, class: "sprop" });
    box.append(el("p", WORDS.proposed, { class: "smark" }), el("p", proposalTitle(p), { class: "stext" }));
    const suggested = typeof p.suggested_reason === "string" ? p.suggested_reason : "";
    if (suggested) box.append(el("p", suggested, { class: "sremind", "aria-label": WORDS.suggestion }));
    const field = el("textarea", null, { rows: "2", class: "pit", "aria-label": WORDS.reasonLabel, autocomplete: "off", autocapitalize: "sentences" });
    const said = el("p", null, { role: "status", class: "sstatus" });
    let usingSuggested = false;
    field.addEventListener("input", () => {
      usingSuggested = false;
      said.textContent = "";
    });
    let busy = false;
    const decide = async (body) => {
      if (busy) return;
      busy = true;
      box.hidden = true; // gone at once; it comes back only if the decision did not go through
      const out = await write("decide_proposal", { proposal_id: p.id, ...body });
      busy = false;
      if (!out.ok) {
        box.hidden = false;
        return notice.problem(out.message);
      }
      if (screen !== cur) return;
      paintProposal(slot, list.slice(1), cur);
    };
    const row = el("div", null, { class: "skeyrow" });
    if (suggested) {
      row.append(key(WORDS.useWords, () => {
        field.value = suggested;
        usingSuggested = true;
        said.textContent = "";
      }, "low"));
    }
    row.append(
      key(WORDS.confirm, () => {
        const words = field.value.trim();
        if (!words) {
          said.textContent = WORDS.needReason;
          return field.focus();
        }
        if (usingSuggested && words === suggested.trim()) return decide({ decision: "confirm", use_suggested_reason: true });
        return decide({ decision: "confirm", reason: words });
      }, "low"),
      key(WORDS.reject, () => decide({ decision: "reject" }), "low")
    );
    box.append(field, said, row);
    slot.append(box);
  }
  async function showProposals(slot, cur) {
    const list = await waitingProposals(cur.qid);
    if (screen !== cur) return;
    paintProposal(slot, list, cur);
  }

  // ------------------------------------------------------------------ moving between questions
  const order = () => script.questions || [];
  function itemsOf(qid) {
    return [...drafts.values()]
      .filter((d) => d.question === qid && /^\d+$/.test(d.item))
      .map((d) => Number(d.item))
      .sort((a, b) => a - b);
  }
  // The item a question opens on when it is reached by going on or back: a repeated question its first (or last) number, one that is asked
  // once item "0", and one asked per node (5.r) the node it was answered for first (or last).
  function itemOf(q, last) {
    const items = itemsOf(q.id);
    if (q.repeat && items.length) return String(last ? items[items.length - 1] : items[0]);
    if (draftOf(q.id, "0")) return "0";
    const named = [...drafts.values()].filter((d) => d.question === q.id && d.item !== "end" && d.item !== "0").map((d) => d.item).sort();
    return named.length ? named[last ? named.length - 1 : 0] : "0";
  }
  function previous(cur) {
    const br = branchOf(cur.qid);
    if (br) {
      const at = br.questions.findIndex((x) => x.id === cur.qid);
      if (at > 0) return { qid: br.questions[at - 1].id, item: "0" };
      return { qid: (br.replaces_questions || [])[0] || cur.qid, item: "0" };
    }
    if (cur.item !== "0" && /^\d+$/.test(cur.item) && Number(cur.item) > 1) return { qid: cur.qid, item: String(Number(cur.item) - 1) };
    const list = order();
    for (let i = list.findIndex((q) => q.id === cur.qid) - 1; i >= 0; i -= 1) {
      if (!hasDraft(list[i].id)) continue;
      return { qid: list[i].id, item: itemOf(list[i], true) };
    }
    return null;
  }
  async function advance(cur) {
    const br = branchOf(cur.qid);
    if (br) {
      // the detour runs its own questions in order, then the sitting rests: the lists wait for the person's return
      const at = br.questions.findIndex((x) => x.id === cur.qid);
      if (at + 1 < br.questions.length) return open({ qid: br.questions[at + 1].id, item: "0" });
      answered = true;
      return entry();
    }
    // The screen being left goes at once, so a tap can never land on a question already answered while the next one is read; a failed read puts it back.
    const away = [...root.childNodes];
    screen = null;
    root.replaceChildren(el("div", null, { class: "scard", "aria-busy": "true", "data-question": cur.qid })); // still names the question being left, so nothing reads the gap as another question
    if (!(await load())) {
      root.replaceChildren(...away);
      return;
    }
    const pos = script.position || {};
    const list = order();
    for (let i = list.findIndex((q) => q.id === cur.qid) + 1; i < list.length; i += 1) {
      const q = list[i];
      if (branchOf(q.id)) continue; // the detour is entered by its own key, never walked into
      if (isCheck(q) && q.check_of === cur.qid) return open({ qid: q.id, item: "0" }); // a check on these words is asked again after they change
      if (q.id === pos.question_id) return open({ qid: q.id, item: String(pos.item || "0") });
      if (hasDraft(q.id) && !/^related_goal/.test(String(q.for_each || ""))) { // a question asked once for the goal (4.4) is the service's to name, never walked into
        return open({ qid: q.id, item: itemOf(q, false) });
      }
    }
    if (pos.question_id) return open({ qid: pos.question_id, item: String(pos.item || "0") });
    return finished();
  }

  // An answer that moves the sitting on to another part (a goal picked at 4.11, or `Go to my grid`): the service says which part is next, and the page follows it.
  async function followSitting(cur) {
    const out = await read("/api/setup/script");
    const next = out.ok && out.answer.position ? out.answer.position : null;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (!next || !next.session) return cur ? advance(cur) : location.reload();
    if (next.session === part && (cur || (next.scope || null) === (scope || null))) return cur ? advance(cur) : location.reload();
    const opened = await write("open_session", next.scope ? { session: next.session, scope: next.scope } : { session: next.session });
    if (!opened.ok) return notice.problem(opened.message);
    if (next.session === "first-day") {
      screen = null;
      if (!board) return location.reload(); // the grid was never taken off the page by a list: the page draws it again
      root.replaceWith(board); // the grid comes back, and the first day opens above it
      return document.dispatchEvent(new CustomEvent("intendora:first-day"));
    }
    part = next.session;
    scope = next.scope || null;
    if (!(await load())) return;
    return begin();
  }

  // The title of the node in each place (1 to 8) around the related Goal, on the block the page was drawn with; a free place is absent.
  function placedAround() {
    const cells = day.cells || [];
    const centre = cells.find((cell) => cell.node_id === scope && /^[258]-[258]$/.test(cell.cell));
    if (!centre) return {};
    const [row, col] = centre.cell.split("-").map(Number);
    const held = new Map(cells.map((cell) => [cell.cell, cell.node_id]));
    const titles = new Map((day.nodes || []).map((n) => [n.node_id, n.title]));
    const out = {};
    for (const p of Object.keys(PLACES)) {
      const id = held.get(`${row + PLACES[p][0] - 2}-${col + PLACES[p][1] - 2}`);
      if (id) out[p] = titles.get(id) || id;
    }
    return out;
  }
  // The goals around the centre, [{id, place, title}], on the block the page was drawn with.
  function aroundGoals() {
    const cells = day.cells || [];
    const centre = cells.find((cell) => cell.node_id === scope && /^[258]-[258]$/.test(cell.cell));
    if (!centre) return [];
    const [row, col] = centre.cell.split("-").map(Number);
    const held = new Map(cells.map((cell) => [cell.cell, cell.node_id]));
    const titles = new Map((day.nodes || []).map((n) => [n.node_id, n.title]));
    const out = [];
    for (const p of Object.keys(PLACES)) {
      const id = held.get(`${row + PLACES[p][0] - 2}-${col + PLACES[p][1] - 2}`);
      if (id) out.push({ id, place: Number(p), title: titles.get(id) || id });
    }
    return out;
  }
  const blockIsFull = () => Object.keys(placedAround()).length === 8;

  // ------------------------------------------------------------------ the screens
  function entry() {
    screen = null;
    root.replaceChildren();
    const card = el("div", null, { class: "scard entry" });
    if (answered) {
      if (setup.label) card.append(el("p", setup.label, { class: "spart" }));
      card.append(el("div", null, { class: "skeys" }));
      card.lastChild.append(key(WORDS.continue, begin, "primary"));
    } else {
      card.append(el("div", null, { class: "skeys" }));
      card.lastChild.append(key(WORDS.start, begin, "primary"));
    }
    root.append(card);
  }
  async function begin() {
    if (!(await load())) return;
    const pos = script.position || {};
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (named && named.question && questionOf(named.question)) return open({ qid: named.question, item: "0" }); // sent here for one question (a question left to revisit)
    if (!pos.question_id) return finished();
    // The worst-day list is asked in passing, not required to finish the routine: a routine answered past it before it was there (a later question has
    // its answer), or one whose goal comes after another goal's kept routine, goes on to Keep when all that is left of it is this question. The person who
    // is simply on their way to it (nothing after it answered, no routine kept yet) still gets it. A question with a `when` may not be asked at all: it is not waited for.
    if (pos.question_id === "6.8" && !hasDraft("6.8") && hasAnyAnswer()) {
      const later = order()
        .slice(order().findIndex((x) => x.id === "6.8") + 1)
        .filter((x) => !branchOf(x.id) && ASKED.includes(x.kind));
      const keptBefore = ((setup.parts || []).some((x) => x.id === "routine" && x.kept && String(x.scope || "") !== String(scope || "")));
      if (later.every((x) => x.when || hasDraft(x.id)) && (later.some((x) => hasDraft(x.id)) || keptBefore)) return finished();
    }
    open({ qid: pos.question_id, item: String(pos.item || "0") });
  }
  // Every question of the part is answered: the answers wait on the Keep screen, with the draft block when goals are placed.
  async function keepScreen() {
    const block = buildDraftBlock(script, day);
    // built apart and put on show whole, so the screen before it stays until the Keep screen is ready
    const stage = el("div");
    if (block) stage.append(block);
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    await mountKeep({ root: stage, script, part, scope, day, notice, draftBlock: block, onKept: returnTo ? comeBack : named && named.onKept ? keptHere : null, onContinue: () => followSitting(null) });
    root.replaceChildren(...stage.childNodes);
  }
  // The first part is open again with its answers kept; after it is kept the person is back where they were.
  // biome-ignore lint/correctness/noUnusedFunctionParameters: existing finding, ratchet of 30 Nov
    async function reopen(first, cur) {
    if (!(await settle())) return;
    // The service takes the kept part back as drafts holding its kept answers; a refusal is shown in its own plain words.
    const out = await write("reopen_session", { session: first.part });
    if (!out.ok) return notice.problem(out.message);
    const back = { part, qid: first.back, scope };
    part = first.part;
    scope = null;
    if (!(await load())) {
      part = back.part;
      scope = back.scope;
      return;
    }
    returnTo = back;
    const pos = script.position || {};
    const firstAsked = order().find((x) => !branchOf(x.id) && hasDraft(x.id));
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const at = pos.question_id || (firstAsked && firstAsked.id);
    if (!at) return finished();
    open({ qid: at, item: String(pos.question_id ? pos.item || "0" : "0") });
  }
  // A part another screen opened (the weekly review's waiting part): once kept, the grid comes back and that screen goes on.
  function keptHere() {
    if (board) root.replaceWith(board);
    named.onKept();
  }
  async function comeBack() {
    const back = returnTo;
    returnTo = null;
    part = back.part;
    scope = back.scope;
    if (!(await load())) return;
    open({ qid: back.qid, item: "0" });
  }
  const hasAnyAnswer = () => [...drafts.values()].some((d) => d.status === "open" && d.item !== "end" && d.value !== null && d.value !== undefined);
  function finished() {
    screen = null;
    if (hasAnyAnswer()) {
      keepScreen();
      return;
    }
    root.replaceChildren();
    const card = el("div", null, { class: "scard entry" });
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const label = (script.position && script.position.label) || (script.session && script.session.label);
    if (label) card.append(el("p", label, { class: "spart" }));
    root.append(card);
  }

  // What stands above a question. A question asked of one thing (an item, a new node) names that thing in the person's own words;
  // any other shows the answer just before it, unless that answer was a list's item or one asked of a thing, which is not what this question is about.
  function nameOf(handle) {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const t = (script.titles || {})[handle];
    if (typeof t === "string" && t.trim()) return t;
    const m = /^new:(\d+\.\d+[a-z]?)\.(\d+)$/.exec(handle);
    const d = m ? draftOf(m[1], m[2]) : null;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const v = d && d.value;
    return v && typeof v === "object" && typeof v.title === "string" ? v.title : typeof v === "string" ? v : "";
  }
  // A line above a question is the person's words: an id in it is named from the script's titles, or the line is dropped.
  const RAW_ID = /\b(g-[a-z0-9]{6,}|new:\d+\.\d+[a-z]?(\.\d+)?)\b/g;
  function inWords(text) {
    if (typeof text !== "string" || !text) return "";
    const titles = script.titles || {};
    let lost = false;
    const out = text.replace(RAW_ID, (id) => {
      const t = titles[id];
      if (typeof t === "string" && t.trim()) return t;
      lost = true;
      return id;
    });
    return lost ? "" : out;
  }
  function reminderFor(cur) {
    return inWords(reminderRaw(cur));
  }
  function reminderRaw(cur) {
    if (/^new:/.test(cur.item)) return nameOf(cur.item);
    const list = order();
    const at = list.findIndex((q) => q.id === cur.qid);
    const own = (x) => x.repeat || x.for_each; // a list's items, or a question asked of one thing
    const pos = script.position || {};
    if (pos.question_id === cur.qid && String(pos.item || "0") === cur.item) return at <= 0 || own(list[at - 1]) ? "" : plain(pos.reminder);
    for (let i = at - 1; i >= 0; i -= 1) {
      const items = [...drafts.values()].filter((d) => d.question === list[i].id && d.status !== "skipped" && d.item !== "end");
      const real = items.filter((d) => d.value !== null && d.value !== undefined && !isMarker(d.value));
      if (real.length) return own(list[i]) ? "" : plain(real[real.length - 1].value);
    }
    return "";
  }

  function open(cur) {
    const q = questionOf(cur.qid);
    if (!q) return finished();
    cur = { ...cur, q };
    // a question this screen cannot ask never stands in the way of keeping what is answered: when nothing after it can be asked
    // here either (the app's own checks wait on the Keep screen), the answers are kept from there
    const asks = (x) => (ASKED.includes(x.kind) || ((x.kind === "pick_from_list" || x.kind === "pick_and_swap") && (branchOf(x.id) || shapeOfPickers(x)))) && (!x.check_of || isCheck(x));
    const later = order().slice(order().findIndex((x) => x.id === q.id) + 1);
    if (!asks(q) && hasAnyAnswer() && later.every((x) => branchOf(x.id) || !asks(x) || hasDraft(x.id))) return finished();
    clearTimeout(timer);
    root.replaceChildren();
    const held = draftOf(cur.qid, cur.item);
    let marked = !!(held && isMarker(held.value));

    const card = el("div", null, { class: "scard" });
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const label = (script.session && script.session.label) || (script.position && script.position.label);
    if (label) card.append(el("p", label, { class: "spart" }));
    const check = isCheck(q);
    const remind = check ? "" : reminderFor(cur);
    if (remind) card.append(el("p", remind, { class: "sremind" }));
    const habits = habitCards({ q, cur, scope, drafts: [...drafts.values()], titles: script.titles });
    if (habits) card.append(habits);

    const box = el("div", null, { "data-question": q.id, class: "sq-box" });
    const textId = `q-${q.id.replace(/[^\w-]/g, "_")}`;
    box.append(el("p", filled(q.text), { id: textId, class: "stext" }));
    if (check) {
      // the test of done, word for word, under the check on it
      const checked = draftOf(q.check_of, "0");
      const words = checked && typeof checked.value === "string" ? checked.value : holders()["test of done"];
      if (words) box.append(el("p", words, { class: "swords" }));
    }

    let field = null;
    let custom = null; // a screen of sitting_b.js, sitting_c1.js or sitting_c2.js, for the questions that are not one plain field
    let paintPrimary = () => {};
    let notYet = null;
    const single = q.kind === "choice" || q.kind === "pick_from_list";
    // the tiles hold the choices' words only: an answer of another shape (a list of things with dates) is not a tile
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        const chosen = new Set((Array.isArray(held && held.value) ? held.value : typeof (held && held.value) === "string" && single ? [held.value] : []).filter((v) => typeof v === "string"));
    const value = () => (field ? field.value : "");
    const have = () => marked || (custom ? custom.complete() : value().trim() !== "" || (!field && chosen.size > 0));
    const unmark = () => {
      if (!marked) return;
      marked = false;
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      notYet && notYet.setAttribute("aria-pressed", "false");
    };

    const kind = q.kind;
    const ownR = shapeOfRing(q);
    const ownP = ownR ? null : shapeOfPickers(q);
    const ownB = ownP ? null : shapeOf(q);
    const ownL = ownP || ownB ? null : laterShape(q);
    const ownC3 = ownP || ownB || ownL ? null : shapeOfC3(q, blockIsFull);
    const ownC1 = ownP || ownB || ownL || ownC3 ? null : shapeOfC1(q);
    const own = ownR || ownP || ownB || ownL || ownC3 || ownC1 || shapeOfC2(q);
    const typed = !own && (kind === "text" || kind === "sentence_with_blanks");
    if (own) {
      const centre = (day.nodes || []).find((n) => (day.cells || []).some((cell) => cell.cell === "5-5" && cell.node_id === n.node_id));
      const build = ownR ? buildRing : ownP ? buildPickers : ownB ? buildSittingB : ownL ? (_shape, c) => buildLater(c) : ownC3 ? buildSittingC3 : ownC1 ? buildSittingC1 : buildSittingC2;
      custom = build(own, {
        unmark,
        // 6.8 in the routine ticks the Habits this goal chose at 6.1 (they do not exist yet); the quiet-day re-offer ticks the Habits of the day
        habits: q.id === "6.8" && part === "routine" ? chosenHabits([...drafts.values()], scope, script.titles) : habitsOfDay(day),
        q,
        cur,
        held,
        drafts: () => [...drafts.values()],
        holders: holders(),
        placed: placedAround,
        around: aroundGoals,
        longDate,
        centreTitle: centre ? centre.title || "" : "",
        queue,
        flush,
        press,
        key,
        filled,
        textId,
        part,
        scope: () => scope,
        settle,
        follow: () => followSitting(cur),
        forget: (qid, item) => drafts.delete(keyOf(qid, item)),
        problem: (m) => notice.problem(m),
        change: () => paintPrimary(),
      });
      box.append(custom.node);
    } else if (typed || kind === "date") {
      field = typed ? el("textarea", null, { rows: "3", enterkeyhint: "enter", autocapitalize: "sentences" }) : el("input", null, { type: "date", enterkeyhint: "done" });
      field.className = "pit";
      field.setAttribute("aria-labelledby", textId);
      field.setAttribute("autocomplete", "off");
      if (typed) field.setAttribute("inputmode", "text");
      if (held && typeof held.value === "string") field.value = held.value;
      field.addEventListener("input", () => {
        if (marked) {
          marked = false;
          // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
          notYet && notYet.setAttribute("aria-pressed", "false");
        }
        if (field.value.trim() === "") return; // an empty field is not a draft
        queue(cur.qid, cur.item, { value: field.value });
      });
      field.addEventListener("focus", () => field.scrollIntoView({ block: "center", behavior: "smooth" }));
      box.append(field);
    } else if (single || kind === "tick_list") {
      const row = el("div", null, { class: "stiles", role: "group", "aria-labelledby": textId });
      let options = q.choices || [];
      if (kind === "pick_from_list") {
        // the tiles are the lines of the answer before this one in the detour
        const br = branchOf(q.id);
        const at = br ? br.questions.findIndex((x) => x.id === q.id) : -1;
        const source = at > 0 ? draftOf(br.questions[at - 1].id, "0") : null;
        options = source && typeof source.value === "string" ? source.value.split("\n").filter((l) => l.trim() !== "") : [];
      }
      for (const choice of options) {
        const tile = el("button", choice, { type: "button", class: "stile", "aria-pressed": String(chosen.has(choice)) });
        press(tile);
        tile.addEventListener("click", () => {
          if (single) chosen.clear();
          if (chosen.has(choice) && kind === "tick_list") chosen.delete(choice);
          else chosen.add(choice);
          if (marked) {
            marked = false;
            // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
            notYet && notYet.setAttribute("aria-pressed", "false");
          }
          for (const t of row.children) t.setAttribute("aria-pressed", String(chosen.has(t.textContent)));
          if (check && choice !== "Yes") {
            // `Not quite`: back to the words to rewrite them; nothing is saved on the check
            return open({ qid: q.check_of, item: "0" });
          }
          queue(cur.qid, cur.item, { value: single ? choice : [...chosen] });
          const saved = flush();
          if (check) saved.then((ok) => ok && advance(cur)); // the check's `Yes` goes on by itself
          else say(choice);
        });
        row.append(tile);
      }
      box.append(row);
    } else {
      box.append(el("p", WORDS.elsewhere, { class: "sremind" }));
    }

    const sayBox = el("div", null, { class: "ssay" });
    let nextKey = null;
    function say(choice) {
      sayBox.replaceChildren();
      const said = sayingFor(q.id, choice);
      if (nextKey) nextKey.hidden = Boolean(said);
      if (!said) return;
      sayBox.append(el("p", said.text, { class: "swords" }));
      const keysBox = el("div", null, { class: "skeys" });
      if (said.reopen) keysBox.append(key(WORDS.reopen, () => reopen(said.reopen, cur), "low"));
      keysBox.append(key(WORDS.goOn, async () => { if (await settle()) advance(cur); }, "primary"));
      sayBox.append(keysBox);
    }
    if (single && chosen.size) say([...chosen][0]);
    const offer = offerOf(q.id);
    if (offer) {
      // `I do not have a goal yet`: the detour replaces the goal's questions
      box.append(key(offer.label, async () => { if (await settle()) open({ qid: offer.branch.questions[0].id, item: "0" }); }, "tile"));
    }
    if (q.accepts_not_yet_known && !(custom && !custom.strict)) {
      notYet = key(
        WORDS.notYet,
        () => {
          marked = !marked;
          notYet.setAttribute("aria-pressed", String(marked));
          if (marked) {
            if (field) field.value = "";
            if (custom) custom.clear();
            chosen.clear();
            for (const t of box.querySelectorAll(".stile")) t.setAttribute("aria-pressed", "false");
            queue(cur.qid, cur.item, { value: MARKER });
            flush();
          } else if (field && field.value.trim() !== "") {
            queue(cur.qid, cur.item, { value: field.value });
          }
        },
        "tile",
        { "aria-pressed": String(marked) }
      );
      box.append(notYet);
    }
    card.append(box, sayBox);
    decorate("session", card, { session: part, scope, question: q.id }); // a feature may add to the screen of a part (the same registry as the rows and the panel)

    statusBox = el("p", null, { role: "status", class: "sstatus" });
    offlineBox = el("div", null, { role: "alert", class: "soffline" });
    card.append(statusBox, offlineBox);
    if (held && !pending && !failed) paintStatus("none");

    // The answers before this one, one tap away.
    const others = [...drafts.values()].filter((d) => d.question !== cur.qid && d.item !== "end" && d.status !== "skipped" && d.value !== null && d.value !== undefined);
    let list = null;
    if (others.length) {
      const toggle = key(WORDS.earlier, () => {
        const open = toggle.getAttribute("aria-expanded") !== "true";
        toggle.setAttribute("aria-expanded", String(open));
        if (!open) return list.replaceChildren();
        list.replaceChildren();
        const rank = (id) => order().findIndex((x) => x.id === id);
        for (const d of others.sort((a, b) => rank(a.question) - rank(b.question) || a.item.localeCompare(b.item))) {
          const one = el("div", null, { class: "searlier" });
          const asked = questionOf(d.question);
          if (asked) one.append(el("p", filled(asked.text), { class: "sremind" }));
          one.append(el("p", plain(d.value), { class: "swords" }));
          const via = through(d);
          if (via) one.append(el("p", `through ${via}`, { class: "sremind" }));
          list.append(one);
        }
      }, "low", { "aria-expanded": "false" });
      list = el("div", null, { class: "slist" });
      card.append(toggle, list);
    }

    // The keys: the ones that move about, then the one primary key at the bottom.
    const keys = el("div", null, { class: "skeys" });
    const back = previous(cur);
    const row = el("div", null, { class: "skeyrow" });
    // biome-ignore lint/complexity/noCommaOperator: existing finding, ratchet of 30 Nov
    if (back) row.append(key(WORDS.back, async () => (await settle(), open2(back)), "low"));
    if (q.optional) {
      row.append(
        key(WORDS.skip, async () => {
          clearTimeout(timer);
          pending = null;
          queue(cur.qid, cur.item, { skip: true });
          if (await flush()) advance(cur);
        }, "low")
      );
    }
    if (q.repeat && !(q.repeat_max && Number(cur.item) >= q.repeat_max)) {
      row.append(
        key(WORDS.another, async () => {
          // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
          if (!have()) return custom ? custom.focus() : field && field.focus();
          if (await settle()) open2({ qid: cur.qid, item: String(Number(cur.item) + 1) });
        }, "low")
      );
    }
    if (row.children.length) keys.append(row);
    const primary = el("div", null, { class: "sprimary" });
    const makeNext = () =>
      key(WORDS.next, async () => {
        // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        if (!have() && !(held && held.value !== null && held.value !== undefined && !(custom && custom.strict)) && !(custom && custom.mayLeave())) return custom ? custom.focus() : field && field.focus();
        if (!(await settle())) return;
        // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        if (custom && custom.beforeNext && !(await custom.beforeNext())) return; // a screen's own last save (the list's end), or its refusal
        // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        if (custom && custom.goOn) return custom.goOn(); // a screen whose answer sends the person to another part of the sitting
        advance(cur);
      }, "primary");
    const allKey = () =>
      key(WORDS.all, async () => {
        if (have() && !(await settle())) return;
        // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        if (custom && custom.beforeEnd && !(await custom.beforeEnd())) return; // the screen's own rule says the list cannot end here
        pending = { qid: cur.qid, item: "end", body: { that_is_all: true } };
        delete pending.body.value;
        if (await flush()) advance(cur);
      }, "primary");
    // `That is all` waits until the screen's own rule lets it (an obstacle needs one first); until then the one primary key is `Next`.
    paintPrimary = () => {
      const asked = (typed || kind === "date" || single || kind === "tick_list" || custom) && (!check || (held && held.value !== null && held.value !== undefined));
      const want = q.repeat ? (custom && !custom.canEnd() ? makeNext : allKey) : asked ? makeNext : null;
      const label = want === allKey ? WORDS.all : want ? WORDS.next : "";
      if (primary.firstChild && primary.firstChild.textContent === label) return;
      nextKey = null;
      primary.replaceChildren();
      if (want) {
        const made = want();
        if (want === makeNext) {
          nextKey = made;
          nextKey.hidden = sayBox.childElementCount > 0; // while the screen offers its own way on, that is the one primary key
        }
        primary.append(made);
      }
    };
    paintPrimary();
    keys.append(primary);
    const proposalSlot = el("div", null, { class: "sprops" });
    box.append(proposalSlot); // the waiting proposals of this question stand inside its own box
    card.append(keys);
    root.append(card);
    screen = cur;
    showProposals(proposalSlot, cur);
    if (typed && !held) field.focus({ preventScroll: true });
    else if (custom && !held && custom.first()) custom.first().focus({ preventScroll: true });
  }
  // `open` after a pause that saved: the drafts are the service's own, so the screen is cut from them.
  function open2(target) {
    open(target);
  }

  if (named) begin();
  else entry();
}
