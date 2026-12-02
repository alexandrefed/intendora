// The Keep screen of the setup in the app: every answer of the part word for word, each line editable, every other version with
// `Keep this one`, the app's own checks, and the one primary key `Keep these answers`. Every question text, label and part comes
// from the service (the served script and the dry run of the Keep); this file holds only the person's keys and the words of the
// screen itself. Text is always written through the DOM (an answer is the person's or an AI's words, never markup).
import { read, write } from "./api.js";
import { ideasSetAside, letGoRows } from "./later_ideas.js";
import { NAMES } from "./sitting_b.js";
import { isSetupDue } from "./setup_due.js";

const WORDS = {
  keep: "Keep these answers",
  use: "Use these words",
  keepOne: "Keep this one",
  edit: "Edit",
  kept: "Kept.",
  notQuite: "Not quite, let me rewrite it",
  changeDate: "Change my date",
  next: "Continue your setup",
  grid: "Open your grid",
};
const draftOnly = (missing) => `This stays a draft until it has ${missing}.`;
const EDITABLE = ["text", "sentence_with_blanks", "date"];
const ISO = /^\d{4}-\d{2}-\d{2}$/;

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}
function key(label, onTap, kind, attrs) {
  const b = el("button", label, { type: "button", class: `skey ${kind || "low"}`, ...(attrs || {}) });
  b.addEventListener("click", onTap);
  const on = () => b.classList.add("down");
  const off = () => b.classList.remove("down");
  b.addEventListener("pointerdown", on);
  for (const type of ["pointerup", "pointercancel", "pointerleave", "blur"]) b.addEventListener(type, off);
  return b;
}
function longDate(iso) {
  const d = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
}
const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const label = (k) => capital(String(k).replace(/_/g, " "));
const ordinal = (n) => (n === -1 ? "last" : ["", "first", "second", "third", "fourth"][n] || String(n));
const keyParts = (k) => {
  const parts = String(k).split("|");
  return { scope: parts[0], question: parts[1], item: parts.slice(2).join("|") };
};

// The line the script ends the part's screen with: `Next: ...`, written in the served session's notes.
export function nextLine(script) {
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const note = (script.session && script.session.screen_notes) || "";
  const m = /`(Next: [^`]+)`/.exec(note);
  return m ? m[1] : "";
}

// Opens the Keep screen in `root` (an element of the setup). `onKept` runs once the Keep has been answered.
export async function mountKeep({ root, script, part, scope, day, notice, draftBlock, onKept, onContinue }) {
  const section = el("section", null, { id: "keep", class: "scard keep" });
  root.append(section);

  const view = { entries: [], drafts: {}, fields: {}, choice: {}, dateOpen: {}, held: {}, heldLoose: [], ideas: null, reasons: [], placeholders: script.placeholders || {}, message: "" };
  let names = { byId: {}, bySlug: {} };
  let goalTitles = {};
  const dayIsEmpty = () => !(day.cells || []).some((c) => c.node_id);
  const titleOf = (text) => (typeof text === "string" && goalTitles[text] !== undefined ? goalTitles[text] : null);

  // `item` is the id an answer was asked about: a question asked once per goal fills [goal] with that goal's title, not the goal the person is on now.
  function filled(text, item) {
    if (typeof text !== "string") return "";
    return text.replace(/\[([^\]]+)\](\.?)(\??)/g, (whole, name, dot, mark) => {
      const own = name.toLowerCase() === "goal" ? titleOf(item) : null;
      const v = own !== null ? own : view.placeholders[name.toLowerCase()];
      if (v === undefined || v === null) return whole;
      let out = ISO.test(String(v)) ? longDate(String(v)) : String(v);
      if (mark && /[.!]$/.test(out)) out = out.slice(0, -1); // a title that ends in a stop does not stand before the question mark
      return (/[.!?]$/.test(out) ? out : out + dot) + mark;
    });
  }
  function plain(value) {
    if (typeof value !== "string") return String(value);
    const named = titleOf(value);
    if (named !== null) return named;
    return ISO.test(value) ? longDate(value) : value;
  }
  function timesOf(value) {
    const n = Number(value.daily_target);
    const times = n === 1 ? "Once a day" : `${n} times a day`;
    const slots = Array.isArray(value.time_slots) ? value.time_slots.filter((x) => typeof x === "string" && x) : [];
    return `${times}: ${slots.length ? slots.join(", ") : "any time"}`;
  }
  function daysOf(value) {
    if (value.kind === "daily") return "Every day";
    if (value.kind === "weekdays" && Array.isArray(value.weekdays)) return `Every ${value.weekdays.map(capital).join(", ")}`;
    if (value.kind === "monthly") return `The ${ordinal(value.nth)} ${capital(String(value.weekday || ""))} of every month`;
    return null;
  }
  function flat(value) {
    if (value === null || value === undefined) return [];
    if (typeof value !== "object") return [plain(value)];
    if (Array.isArray(value)) return value.map((v) => flat(v).join("; ")).filter((s) => s);
    if (value.not_yet_known) return ["Not yet known"];
    if (value.that_is_all) return ["That is all"];
    if (value.daily_target !== undefined && value.mode !== undefined) return [timesOf(value)];
    if (["daily", "weekdays", "monthly"].includes(value.kind)) {
      const days = daysOf(value);
      if (days) return [days];
    }
    if (typeof value.item === "string" && typeof value.due_date === "string") return [`${plain(value.item)}, by ${plain(value.due_date)}`];
    const out = [];
    const noSwap = "moved_most" in value && "make_live" in value && value.make_live === null && value.park === null; // the month choice `No change`
    for (const k of Object.keys(value)) {
      if (k === "position") {
        if (NAMES[value[k]]) out.push(NAMES[value[k]]); // the place in the words the placing screen uses
        continue;
      }
      const named = titleOf(k);
      if (named !== null && typeof value[k] === "number") {
        out.push(`${named} (place ${value[k]})`);
        continue;
      }
      const s = flat(value[k]).join(", ");
      if (!s) continue;
      if (k === "item") {
        if (titleOf(value[k]) !== null) out.push(s);
        continue;
      }
      if (k === "title" || k === "because" || k === "choice") out.push(s);
      else if (k === "test_of_done" && value.title === value[k]) continue;
      else out.push(`${label(k)}: ${s}`);
    }
    if (noSwap) out.push("No change");
    return out;
  }
  const throughName = (via) => (typeof via === "string" && via.startsWith("ai:") ? names.byId[via.slice(3)] || "an AI" : null);
  const suggesterName = (d) => names.bySlug[String(d.suggested_by || "").replace(/^agent:/, "")] || throughName(d.written_via) || "an AI";
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const chosenValue = (d) => (d && d.value && typeof d.value === "object" && !Array.isArray(d.value) && d.value.choice !== undefined ? d.value.choice : d ? d.value : null);
  const currentText = (k, d) => (view.fields[k] !== undefined ? view.fields[k] : d && typeof d.value === "string" ? d.value : "");

  function answerLines(box, value) {
    if (typeof value === "string") {
      box.append(el("p", plain(value), { class: "swords" }));
      return;
    }
    for (const s of flat(value)) box.append(el("p", s, { class: "swords" }));
  }
  function fieldFor(k, q) {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const kind = q && q.kind;
    const field = kind === "date" ? el("input", null, { type: "date" }) : el("textarea", null, { rows: "3", autocapitalize: "sentences" });
    field.className = "pit";
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    field.setAttribute("aria-label", filled(q && q.text) || k);
    field.value = view.fields[k];
    field.addEventListener("input", () => {
      view.fields[k] = field.value;
    });
    return field;
  }

  function buildAnswer(q, draft, k) {
    const box = el("div", null, { "data-key": k, class: "kans" });
    const habit = q.for_each === "habit" ? titleOf(keyParts(k).item) : null;
    if (habit) box.append(el("p", habit, { class: "sremind" }));
    const success = q.id === "3.2" ? successOf(keyParts(k).item) : null; // 3.2 is asked once per success of 3.1: each answer names its own
    if (success) box.append(el("p", success, { class: "sremind" }));
    const text = filled(q.text, keyParts(k).item);
    const idea = q.id === "L.1" && view.ideas ? view.ideas.get(keyParts(k).item) : null; // an idea set aside is named by its words
    if (text && !idea) box.append(el("p", text, { class: "sremind" }));
    const open = view.fields[k] !== undefined;
    if (open) box.append(fieldFor(k, q));
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    else if (idea && typeof (draft && draft.value) === "string") box.append(el("p", `${idea}: ${draft.value}`, { class: "swords" }));
    else if (draft && draft.value !== null && draft.value !== undefined) {
      const words = el("div", null, { class: "kwords" });
      answerLines(words, q.id === "3.2" && typeof draft.value === "string" ? capital(draft.value) : draft.value); // display only: the kept value stays the choice word
      box.append(words);
    }
    const via = throughName(draft.written_via);
    const adopted = draft.suggestion !== null && draft.suggestion !== undefined && draft.value_source === "suggested_adopted" && draft.value === draft.suggestion;
    if (via && !adopted) box.append(el("p", `through ${via}`, { class: "sremind" }));
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const using = view.choice[k] && view.choice[k].use;
    if (draft.suggestion !== null && draft.suggestion !== undefined) {
      const note = el("div", null, { class: "ksug" });
      note.append(el("p", `Suggested by ${suggesterName(draft)}`, { class: "sremind" }));
      if (!adopted) note.append(el("p", typeof draft.suggestion === "string" ? draft.suggestion : flat(draft.suggestion).join("; "), { class: "swords" }));
      note.append(
        key(WORDS.use, () => {
          delete view.fields[k];
          view.choice[k] = { use: !using };
          if (!view.choice[k].use) delete view.choice[k];
          repaint(k);
        }, "low", { "aria-pressed": String(Boolean(using)) })
      );
      box.append(note);
    }
    (draft.alts || []).forEach((alt, index) => {
      const one = el("div", null, { "data-version": String(index), class: "kver" });
      one.append(el("p", typeof alt.value === "string" ? alt.value : flat(alt.value).join("; "), { class: "swords" }));
      const altVia = throughName(alt.written_via);
      if (altVia) one.append(el("p", `through ${altVia}`, { class: "sremind" }));
      const picked = view.choice[k] && view.choice[k].version === index;
      one.append(
        key(WORDS.keepOne, () => {
          delete view.fields[k];
          if (picked) delete view.choice[k];
          else view.choice[k] = { version: index };
          repaint(k);
        }, "low", { "aria-pressed": String(Boolean(picked)) })
      );
      box.append(one);
    });
    if (view.held[k]) box.append(el("p", draftOnly(view.held[k]), { class: "sremind" }));
    if (!open && EDITABLE.includes(q.kind) && (typeof draft.value === "string" || draft.value === null || draft.value === undefined)) {
      box.append(
        key(WORDS.edit, () => {
          delete view.choice[k];
          view.fields[k] = currentText(k, draft);
          repaint(k);
        }, "low")
      );
    }
    return box;
  }

  async function pick(k, q, value) {
    setMessage("");
    const draft = view.drafts[k];
    const parts = keyParts(k);
    const out = await write("save_draft", { session: part, scope: parts.scope, question: q.id, item: parts.item, value, base_rev: draft ? draft.rev : 0 });
    if (out.ok) {
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      const saved = (out.answer.result && out.answer.result.draft) || out.answer.draft;
      if (saved) view.drafts[k] = saved;
    } else setMessage(out.message);
    repaint(k);
  }
  const draftOfQuestion = (id, item) => Object.values(view.drafts).find((d) => d.question === id && d.item === item) || null;
  const successOf = (item) => {
    const d = draftOfQuestion("3.1", item);
    return d && typeof d.value === "string" && d.value ? d.value : null;
  };

  function buildCheck(q, draft, k, message) {
    const box = el("div", null, { "data-key": k, class: "kans kcheck" });
    box.append(el("p", filled(q.text) || message || "", { class: "swords" }));
    const parts = keyParts(k);
    const choices = Array.isArray(q.choices) ? q.choices : [];
    if (choices.includes(WORDS.changeDate) && view.placeholders.date) box.append(el("p", `Your date: ${longDate(String(view.placeholders.date))}`, { class: "swords" }));
    const checked = draftOfQuestion(q.check_of, parts.item);
    if (checked) {
      const shown = view.fields[checked.key] !== undefined ? view.fields[checked.key] : checked.value;
      const words = el("div", null, { class: "kwords" });
      answerLines(words, shown);
      box.append(words);
    }
    const now = chosenValue(draft);
    const row = el("div", null, { class: "stiles", role: "group" });
    for (const choice of choices) {
      const tile = el("button", choice, { type: "button", class: "stile", "aria-pressed": String(now === choice) });
      tile.addEventListener("click", () => {
        if (choice === WORDS.changeDate) {
          view.dateOpen[k] = true;
          return repaint(k);
        }
        if (choice === WORDS.notQuite && checked && typeof checked.value === "string" && view.fields[checked.key] === undefined) {
          view.fields[checked.key] = checked.value;
          repaint(checked.key);
        }
        pick(k, q, choices.includes(WORDS.changeDate) ? { choice } : choice);
      });
      row.append(tile);
    }
    box.append(row);
    if (view.dateOpen[k] || now === WORDS.changeDate) {
      const field = el("input", null, { type: "date", class: "pit", "aria-label": WORDS.changeDate });
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      const saved = draft && draft.value && typeof draft.value === "object" ? draft.value.target_date : "";
      field.value = saved || String(view.placeholders.date || "");
      field.addEventListener("change", () => {
        if (field.value) pick(k, q, { choice: WORDS.changeDate, target_date: field.value });
      });
      box.append(field);
    }
    if (view.held[k]) box.append(el("p", draftOnly(view.held[k]), { class: "sremind" }));
    return box;
  }

  const entryFor = (k) => view.entries.find((e) => e.key === k) || null;
  const buildBlock = (entry) => {
    const draft = view.drafts[entry.key] || null;
    return entry.q.check_of ? buildCheck(entry.q, draft, entry.key, entry.message) : buildAnswer(entry.q, draft, entry.key);
  };
  function repaint(k) {
    const entry = entryFor(k);
    const old = section.querySelector(`[data-key="${CSS.escape(k)}"]`);
    if (entry && old) old.replaceWith(buildBlock(entry));
  }
  function setMessage(text) {
    view.message = text;
    const p = section.querySelector(".kmessage");
    if (p) p.textContent = text;
  }

  // the answers in script order, each question's drafts, and the app's checks that wait without one
  function listEntries(dry) {
    const asked = script.questions || [];
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const waitingChecks = ((dry && dry.waiting_in_app) || []).filter((w) => w.kind === "check");
    const entries = [];
    const seen = new Set();
    for (const q of asked) {
      let any = false;
      for (const d of script.drafts || []) {
        if (d.question !== q.id || d.status !== "open" || d.item === "end") continue;
        const hasWords = d.value !== null && d.value !== undefined;
        const hasSuggestion = d.suggestion !== null && d.suggestion !== undefined;
        if (!hasWords && !hasSuggestion) continue;
        entries.push({ q, key: d.key, message: null });
        seen.add(d.key);
        any = true;
      }
      if (!any) {
        for (const w of waitingChecks) {
          if (w.question === q.id && !seen.has(w.key)) {
            entries.push({ q, key: w.key, message: w.message });
            seen.add(w.key);
          }
        }
      }
    }
    return entries;
  }

  function strings(value, out) {
    if (typeof value === "string") out.add(value);
    // biome-ignore lint/suspicious/useIterableCallbackReturn: existing finding, ratchet of 30 Nov
    else if (Array.isArray(value)) value.forEach((v) => strings(v, out));
    else if (value && typeof value === "object")
      for (const k of Object.keys(value)) {
        out.add(k);
        strings(value[k], out);
      }
    return out;
  }
  async function learnTitles(drafts) {
    goalTitles = { ...(script.titles || {}) };
    const lists = [];
    for (const d of drafts) {
      if (typeof d.value === "string" && d.question === "4.1") goalTitles[`new:4.1.${d.item}`] = d.value;
      // biome-ignore lint/suspicious/noAssignInExpressions: existing finding, ratchet of 30 Nov
      // biome-ignore lint/suspicious/useIterableCallbackReturn: existing finding, ratchet of 30 Nov
            if (d.question === "4.2" && Array.isArray(d.value)) d.value.forEach((e, i) => e && typeof e === "object" && e.title && (goalTitles[`new:4.2.${i + 1}`] = e.title));
      if (d.value !== null && typeof d.value === "object") lists.push(d.value);
    }
    const wanted = new Set();
    for (const v of lists) strings(v, wanted);
    for (const text of wanted) {
      if (goalTitles[text] !== undefined || text.startsWith("new:") || !/^[A-Za-z]+-[A-Za-z0-9]+$/.test(text)) continue;
      const out = await read(`/api/node/${encodeURIComponent(text)}`);
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      const node = out.ok && (out.answer.node || (out.answer.result && out.answer.result.node));
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      if (node && node.title) goalTitles[text] = node.title;
    }
  }

  function linesOnScreen() {
    const out = [];
    for (const entry of view.entries) {
      const k = entry.key;
      const picked = view.choice[k];
      const draft = view.drafts[k];
      if (picked && picked.version !== undefined) out.push({ key: k, version: picked.version });
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      else if (picked && picked.use) out.push({ key: k, use_suggestion: true });
      else if (view.fields[k] !== undefined) {
        const was = draft && typeof draft.value === "string" ? draft.value : "";
        if (view.fields[k] !== was) out.push({ key: k, value: view.fields[k] });
      }
    }
    return out;
  }

  const body = () => ({ session: part, scope, ...(dayIsEmpty() ? { time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone } : {}) });

  function paint() {
    section.replaceChildren();
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (script.session && script.session.label) section.append(el("p", script.session.label, { class: "spart" }));
    const list = el("div", null, { class: "klist" });
    for (const entry of view.entries) list.append(buildBlock(entry));
    section.append(list);
    for (const h of view.heldLoose) section.append(el("p", draftOnly(h.missing), { class: "sremind" }));
    for (const r of view.reasons) section.append(el("p", r.text, { class: "swords" }));
    const line = nextLine(script);
    if (line) section.append(el("p", line, { class: "knext" }));
    section.append(el("p", view.message, { role: "alert", class: "kmessage sremind" }));
    const keys = el("div", null, { class: "skeys" });
    keys.append(key(WORDS.keep, doKeep, "primary"));
    section.append(keys);
  }

  async function doKeep() {
    const go = section.querySelector(".skey.primary");
    if (go) go.disabled = true;
    setMessage("");
    const ideas = view.ideas || (view.entries.some((e) => e.q.id === "L.1") ? await ideasSetAside() : null); // read before an idea let go is gone
    const out = await write("keep_session", { ...body(), lines: linesOnScreen() });
    if (!out.ok) {
      setMessage(out.message); // every field stays as typed
      if (go) go.disabled = false;
      return;
    }
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const held = (out.answer.result && out.answer.result.held_back) || [];
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (draftBlock && draftBlock.isConnected) draftBlock.remove();
    if (onKept) return onKept(); // a part reopened from another one: the person goes back to where they were
    section.replaceChildren(el("p", WORDS.kept, { class: "stext", role: "status" }));
    for (const h of held) section.append(el("p", draftOnly(h.missing), { class: "sremind" }));
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const letGo = letGoRows({ letGo: out.answer.result && out.answer.result.let_go, ideas, notice });
    if (letGo) section.append(letGo);
    const line = nextLine(script);
    if (line) section.append(el("p", line, { class: "knext" }));
    const after = await read("/api/day");
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const setup = after.ok ? (after.answer.header || {}).setup || {} : {};
    const keys = el("div", null, { class: "skeys" });
    // The page draws the setup's own entry again (reload) while the grid holds one goal or none (main.js's setupDue); with more goals on
    // it the entry is never drawn, so the key follows the served position instead and opens the next part where the person is.
    const goalsOnGrid = after.ok ? ((after.answer.cells || []).filter((c) => c.node_id).length) : 0;
    const entryIsDrawn = isSetupDue(setup, goalsOnGrid);
    keys.append(key(setup.complete ? WORDS.grid : WORDS.next, () => (onContinue && !setup.complete && !entryIsDrawn ? onContinue() : location.reload()), "primary"));
    section.append(keys);
  }

  // ---- the first paint: names, the dry run, the titles the answers name
  const conns = await read("/api/connections");
  if (conns.ok) {
    names = { byId: {}, bySlug: {} };
    for (const c of conns.answer.connections || []) {
      names.byId[c.id] = c.name;
      if (c.slug) names.bySlug[c.slug] = c.name;
    }
  }
  for (const d of script.drafts || []) view.drafts[d.key] = d;
  const dry = await write("keep_session", { ...body(), lines: [], dry_run: true });
  if (!dry.ok) {
    section.append(el("p", dry.message, { role: "alert", class: "sremind" }));
    return section;
  }
  const result = dry.answer.result || {};
  await learnTitles(script.drafts || []);
  view.entries = listEntries(result);
  for (const h of result.held_back || []) {
    if (view.entries.some((e) => e.key === h.key)) view.held[h.key] = h.missing;
    else view.heldLoose.push(h);
  }
  view.reasons = result.proposed_reasons || [];
  if (view.entries.some((e) => e.q.id === "L.1")) view.ideas = await ideasSetAside();
  for (const e of view.entries) {
    if (!e.q.check_of || chosenValue(view.drafts[e.key]) !== WORDS.notQuite) continue;
    const checked = Object.values(view.drafts).find((d) => d.question === e.q.check_of && typeof d.value === "string");
    if (checked) view.fields[checked.key] = checked.value;
  }
  paint();
  return section;
}
