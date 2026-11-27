// The setup line and the Keep screen on the plain page: "Continue your setup", every answer of the next session word for word,
// the app's own checks, and "Keep these answers". Every question text, label and part comes from the service (the served script,
// the day header, the dry run of the Keep); this file holds only the person's buttons and the words of the screen itself.
// Text is always written through the DOM (an answer is the person's or an AI's words, never trusted as markup).
const modules = document.getElementById('modules');

const sheet = document.createElement('link');
sheet.rel = 'stylesheet';
sheet.href = '/static/modules/keep_12c.css';
document.head.appendChild(sheet);

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}
function button(label, onTap, attrs) {
  const b = el('button', label, Object.assign({type: 'button'}, attrs));
  b.addEventListener('click', onTap);
  return b;
}

const line = el('div', null, {id: 'setup-line', hidden: ''});
const section = el('section', null, {id: 'keep', hidden: ''});
modules.appendChild(line);
modules.appendChild(section);

// ---- the words of this screen (nothing here is a question of the script)
const WORDS = {
  rehearsal: 'Rehearsal store: nothing here is kept for you.',
  continue: 'Continue your setup',
  keep: 'Keep these answers',
  use: 'Use these words',
  keepOne: 'Keep this one',
  edit: 'Edit',
  kept: 'Kept.',
  tap: 'Tap a square to open it, then tap what you want to do.',
  notQuite: 'Not quite, let me rewrite it',
  changeDate: 'Change my date',
  keepDate: 'Keep my date',
};
const draftOnly = missing => 'This stays a draft until it has ' + missing + '.';
const EDITABLE = ['text', 'sentence_with_blanks', 'date'];

// ---- reads and writes
async function readJson(path) {
  const res = await fetch(path);
  const out = await res.json();
  if (!res.ok || out.ok === false) throw new Error((out.error && out.error.message) || String(res.status));
  return out;
}
function newKey() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
}
async function write(operation, body) {
  const init = {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(Object.assign({}, body, {idempotency_key: newKey()})),
  };
  let res;
  try { res = await fetch('/api/ops/' + operation, init); }
  catch (e) { res = await fetch('/api/ops/' + operation, init); } // the same key: a retry cannot count twice
  const out = await res.json();
  if (!res.ok || !out.ok) throw new Error((out.error && out.error.message) || String(res.status));
  return out;
}

// ---- state of the page part
let rehearsal = false;
let day = null;
const nothingToKeep = {}; // part id -> true when the served script says it has no Keep screen
const opened = {};
let view = null; // the Keep screen that is open (or the one just kept)
let names = {byId: {}, bySlug: {}};

function setupOf() { return (day && day.header && day.header.setup) || {}; }
function waitingFor(setup) {
  const next = setup.next_session;
  if (next === null || next === undefined) return null;
  return (setup.drafts_waiting || []).find(w => String(w.session) === String(next)) || null;
}
function dayIsEmpty() { return !((day && day.cells) || []).some(c => c.node_id); }
function somethingAround() { return ((day && day.cells) || []).some(c => c.cell !== '5-5' && c.node_id); }

// ---- the line
function paintLine() {
  line.replaceChildren();
  let shown = false;
  if (rehearsal) {
    line.appendChild(el('p', WORDS.rehearsal, {class: 'keep-rehearsal'}));
    shown = true;
  }
  const setup = setupOf();
  if (day && !setup.complete) {
    const next = setup.next_session;
    const waiting = waitingFor(setup);
    if (waiting) {
      const head = el('p', WORDS.continue, {class: 'keep-continue'});
      if (setup.label) head.appendChild(document.createTextNode(' \u00b7 ' + setup.label));
      line.appendChild(head);
      line.appendChild(button(WORDS.keep, () => openKeep(waiting), {class: 'keep-open'}));
      shown = true;
    } else if (nothingToKeep[String(next)] === true) {
      line.appendChild(el('p', WORDS.tap, {class: 'keep-tap'}));
      shown = true;
    } else if (nothingToKeep[String(next)] === false && setup.label && !dayIsEmpty()) {
      line.appendChild(el('p', 'Next: ' + setup.label + '. Continue it with your AI.', {class: 'keep-next'}));
      shown = true;
    } else if (next === null || next === undefined) {
      line.appendChild(el('p', WORDS.tap, {class: 'keep-tap'})); // every session has been passed, the setup waits for its last step
      shown = true;
    }
  }
  line.hidden = !shown;
}
function paintGrid() {
  const grid = document.getElementById('grid');
  if (!grid || !day) return;
  const setup = setupOf();
  const takesPlace = !setup.complete && waitingFor(setup) !== null && !somethingAround();
  grid.classList.toggle('keep-takes-the-grids-place', takesPlace);
}

async function refresh() {
  try { day = await readJson('/api/day'); }
  catch (e) { return; }
  paintLine();
  paintGrid();
  const setup = setupOf();
  const next = setup.next_session;
  if (setup.complete || next === null || next === undefined || waitingFor(setup) !== null || dayIsEmpty()) return;
  const id = String(next);
  if (nothingToKeep[id] === undefined) {
    try {
      const named = (await readJson('/api/setup/script')).session || {}; // the part the service names as the next one
      nothingToKeep[id] = String(named.id) === id && named.keep === 'none';
    } catch (e) { return; }
    paintLine();
  }
  if (nothingToKeep[id] && !opened[id]) {
    opened[id] = true; // once per visit
    try { await write('open_session', {session: next}); } catch (e) { /* the line still says what to do */ }
    try { day = await readJson('/api/day'); } catch (e) { /* the earlier read stands */ }
    paintLine();
    paintGrid();
  }
}

// ---- words from the service: placeholders and dates
function longDate(iso) {
  const d = new Date(iso + 'T00:00:00Z');
  if (isNaN(d)) return iso;
  return d.toLocaleDateString('en-GB', {day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'});
}
function filled(text) {
  if (typeof text !== 'string') return '';
  const holders = (view && view.placeholders) || {};
  return text.replace(/\[([^\]]+)\](\.?)/g, (whole, name, dot) => {
    const v = holders[name.toLowerCase()];
    if (v === undefined || v === null) return whole;
    const out = /^\d{4}-\d{2}-\d{2}$/.test(String(v)) ? longDate(String(v)) : String(v);
    return /[.!?]$/.test(out) ? out : out + dot; // a value that ends a sentence already: the text's own full stop is dropped
  });
}
let goalTitles = {}; // handle (`new:4.1.1`), draft reference (`draft:<key>`) or goal id -> its words, for the answers of the screen being shown
function titleOf(text) { return typeof text === 'string' && goalTitles[text] !== undefined ? goalTitles[text] : null; }
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;
function plain(value) { // one scalar in the person's words: a handle by its title, an ISO date written out
  if (typeof value !== 'string') return String(value);
  const named = titleOf(value);
  if (named !== null) return named;
  return ISO_DATE.test(value) ? longDate(value) : value;
}
function capital(text) { return text.charAt(0).toUpperCase() + text.slice(1); }
function label(key) { return capital(String(key).replace(/_/g, ' ')); }
function ordinal(n) {
  if (n === -1) return 'last';
  return ['', 'first', 'second', 'third', 'fourth'][n] || String(n);
}
function timesOf(value) { // 6.5a: {daily_target, mode, time_slots}
  const n = Number(value.daily_target);
  const times = n === 1 ? 'Once a day' : n + ' times a day';
  const slots = Array.isArray(value.time_slots) ? value.time_slots.filter(x => typeof x === 'string' && x) : [];
  return times + ': ' + (slots.length ? slots.join(', ') : 'any time');
}
function daysOf(value) { // 6.5b: {kind: daily | weekdays | monthly, ...}
  if (value.kind === 'daily') return 'Every day';
  if (value.kind === 'weekdays' && Array.isArray(value.weekdays)) return 'Every ' + value.weekdays.map(capital).join(', ');
  if (value.kind === 'monthly') return 'The ' + ordinal(value.nth) + ' ' + capital(String(value.weekday || '')) + ' of every month';
  return null;
}
function flat(value) {
  if (value === null || value === undefined) return [];
  if (typeof value !== 'object') return [plain(value)];
  if (Array.isArray(value)) return value.map(v => flat(v).join('; ')).filter(s => s);
  if (value.not_yet_known) return ['Not yet known'];
  if (value.that_is_all) return ['That is all'];
  if (value.daily_target !== undefined && value.mode !== undefined) return [timesOf(value)];
  if (['daily', 'weekdays', 'monthly'].includes(value.kind)) {
    const days = daysOf(value);
    if (days) return [days];
  }
  if (typeof value.item === 'string' && typeof value.due_date === 'string') { // 5.9: a Step with its date
    return [plain(value.item) + ', by ' + plain(value.due_date)];
  }
  const out = [];
  for (const k of Object.keys(value)) {
    const named = titleOf(k);
    if (named !== null && typeof value[k] === 'number') { out.push(named + ' (place ' + value[k] + ')'); continue; }
    const s = flat(value[k]).join(', ');
    if (!s) continue;
    if (k === 'item') { if (titleOf(value[k]) !== null) out.push(s); continue; } // an internal handle is not words
    if (k === 'title' || k === 'because' || k === 'choice') out.push(s);
    else if (k === 'test_of_done' && value.title === value[k]) continue; // the same words again
    else out.push(label(k) + ': ' + s);
  }
  return out;
}
function throughName(via) {
  if (typeof via !== 'string' || !via.startsWith('ai:')) return null;
  return names.byId[via.slice(3)] || 'an AI';
}
function suggesterName(draft) {
  const by = String(draft.suggested_by || '');
  return names.bySlug[by.replace(/^agent:/, '')] || throughName(draft.written_via) || 'an AI';
}

// ---- the Keep screen
function keyParts(key) {
  const parts = String(key).split('|');
  return {scope: parts[0], question: parts[1], item: parts.slice(2).join('|')};
}
function chosenValue(draft) {
  if (!draft) return null;
  const v = draft.value;
  return v && typeof v === 'object' && !Array.isArray(v) && v.choice !== undefined ? v.choice : v;
}
function currentText(key, draft) {
  if (view.fields[key] !== undefined) return view.fields[key];
  return draft && typeof draft.value === 'string' ? draft.value : '';
}
function fieldFor(key, q) {
  const kind = q && q.kind;
  let field;
  if (kind === 'date') field = el('input', null, {type: 'date', 'aria-label': filled(q.text) || key});
  else field = el('textarea', null, {rows: '3', 'aria-label': filled(q && q.text) || key});
  field.value = view.fields[key];
  field.addEventListener('input', () => { view.fields[key] = field.value; });
  return field;
}
function answerLines(box, value, kind) {
  if (typeof value === 'string') {
    const words = plain(value);
    box.appendChild(el('p', words, {class: 'keep-words'}));
    return;
  }
  for (const s of flat(value)) box.appendChild(el('p', s, {class: 'keep-words'}));
}

function buildAnswer(q, draft, key) {
  const box = el('div', null, {'data-key': key, class: 'keep-answer'});
  const text = filled(q.text);
  const habit = q.for_each === 'habit' ? titleOf(keyParts(key).item) : null; // the Habit this answer is about, in its own words
  if (habit) box.appendChild(el('p', habit, {class: 'keep-for'}));
  if (text) box.appendChild(el('p', text, {class: 'keep-question'}));
  const open = view.fields[key] !== undefined;
  if (open) box.appendChild(fieldFor(key, q));
  else if (draft && draft.value !== null && draft.value !== undefined) {
    const words = el('div', null, {class: 'keep-answer-words'});
    answerLines(words, draft.value, q.kind);
    box.appendChild(words);
  }
  const via = throughName(draft.written_via);
  const adopted = draft.suggestion !== null && draft.suggestion !== undefined &&
    draft.value_source === 'suggested_adopted' && draft.value === draft.suggestion;
  if (via && !adopted) box.appendChild(el('p', 'through ' + via, {class: 'keep-via'}));
  const using = view.choice[key] && view.choice[key].use;
  if (draft.suggestion !== null && draft.suggestion !== undefined) {
    const note = el('div', null, {class: 'keep-suggestion'});
    note.appendChild(el('p', 'Suggested by ' + suggesterName(draft), {class: 'keep-by'}));
    if (!adopted) note.appendChild(el('p', typeof draft.suggestion === 'string' ? draft.suggestion : flat(draft.suggestion).join('; '), {class: 'keep-words'}));
    note.appendChild(button(WORDS.use, () => {
      delete view.fields[key];
      view.choice[key] = {use: !using};
      if (!view.choice[key].use) delete view.choice[key];
      repaintBlock(key);
    }, {'aria-pressed': String(Boolean(using)), class: 'keep-use'}));
    box.appendChild(note);
  }
  (draft.alts || []).forEach((alt, index) => {
    const one = el('div', null, {'data-version': String(index), class: 'keep-version'});
    one.appendChild(el('p', typeof alt.value === 'string' ? alt.value : flat(alt.value).join('; '), {class: 'keep-words'}));
    const altVia = throughName(alt.written_via);
    if (altVia) one.appendChild(el('p', 'through ' + altVia, {class: 'keep-via'}));
    const picked = view.choice[key] && view.choice[key].version === index;
    one.appendChild(button(WORDS.keepOne, () => {
      delete view.fields[key];
      if (picked) delete view.choice[key]; else view.choice[key] = {version: index};
      repaintBlock(key);
    }, {'aria-pressed': String(Boolean(picked)), class: 'keep-pick'}));
    box.appendChild(one);
  });
  const held = view.held[key];
  if (held) box.appendChild(el('p', draftOnly(held), {class: 'keep-held'}));
  if (!open && EDITABLE.includes(q.kind) && (typeof draft.value === 'string' || draft.value === null || draft.value === undefined)) {
    box.appendChild(button(WORDS.edit, () => {
      delete view.choice[key];
      view.fields[key] = currentText(key, draft);
      repaintBlock(key);
    }, {class: 'keep-edit'}));
  }
  return box;
}

async function saveDraft(key, q, value, draft) {
  const parts = keyParts(key);
  const out = await write('save_draft', {
    session: view.session,
    scope: parts.scope,
    question: q.id,
    item: parts.item,
    value,
    base_rev: draft ? draft.rev : 0,
  });
  if (out.result && out.result.draft) view.drafts[key] = out.result.draft;
  return out;
}
async function pick(key, q, value) {
  view.message = '';
  setMessage('');
  try { await saveDraft(key, q, value, view.drafts[key]); }
  catch (e) { setMessage(e.message); }
  repaintBlock(key);
}
function draftOfQuestion(id, item) {
  return Object.values(view.drafts).find(d => d.question === id && d.item === item) || null;
}

function buildCheck(q, draft, key, message) {
  const box = el('div', null, {'data-key': key, class: 'keep-answer keep-check'});
  const text = filled(q.text);
  box.appendChild(el('p', text || message || '', {class: 'keep-question'}));
  const parts = keyParts(key);
  const choices = Array.isArray(q.choices) ? q.choices : [];
  if (choices.includes(WORDS.changeDate) && view.placeholders.date) {
    box.appendChild(el('p', 'Your date: ' + longDate(String(view.placeholders.date)), {class: 'keep-words'}));
  }
  const checked = draftOfQuestion(q.check_of, parts.item);
  if (checked) {
    const shown = view.fields[checked.key] !== undefined ? view.fields[checked.key] : checked.value;
    const words = el('div', null, {class: 'keep-checked'});
    answerLines(words, shown, q.kind);
    box.appendChild(words);
  }
  const now = chosenValue(draft);
  const row = el('div', null, {class: 'keep-buttons'});
  for (const choice of choices) {
    row.appendChild(button(choice, () => {
      if (choice === WORDS.changeDate) {
        view.dateOpen[key] = true;
        repaintBlock(key);
        return;
      }
      if (choice === WORDS.notQuite && checked && typeof checked.value === 'string' && view.fields[checked.key] === undefined) {
        view.fields[checked.key] = checked.value;
        repaintBlock(checked.key);
      }
      pick(key, q, choices.includes(WORDS.changeDate) ? {choice} : choice);
    }, {'aria-pressed': String(now === choice), class: 'keep-choice'}));
  }
  box.appendChild(row);
  const dateWanted = view.dateOpen[key] || now === WORDS.changeDate;
  if (dateWanted) {
    const field = el('input', null, {type: 'date', 'aria-label': WORDS.changeDate});
    const saved = draft && draft.value && typeof draft.value === 'object' ? draft.value.target_date : '';
    field.value = saved || String(view.placeholders.date || '');
    field.addEventListener('change', () => {
      if (field.value) pick(key, q, {choice: WORDS.changeDate, target_date: field.value});
    });
    box.appendChild(field);
  }
  const held = view.held[key];
  if (held) box.appendChild(el('p', draftOnly(held), {class: 'keep-held'}));
  return box;
}

function entryFor(key) { return ((view && view.entries) || []).find(e => e.key === key) || null; }
function buildBlock(entry) {
  const draft = view.drafts[entry.key] || null;
  if (entry.q.check_of) return buildCheck(entry.q, draft, entry.key, entry.message);
  return buildAnswer(entry.q, draft, entry.key);
}
function repaintBlock(key) {
  const entry = entryFor(key);
  const old = section.querySelector('[data-key="' + CSS.escape(key) + '"]');
  if (!entry || !old) return;
  old.replaceWith(buildBlock(entry));
}
function setMessage(text) {
  if (!view) return;
  view.message = text;
  const p = section.querySelector('.keep-message');
  if (p) p.textContent = text;
}

// the answers in script order, each question's drafts, and the app's checks that wait without one
function listEntries(script, dry) {
  const asked = script.questions || [];
  const byId = {};
  asked.forEach(q => { byId[q.id] = q; });
  const waitingChecks = ((dry && dry.waiting_in_app) || []).filter(w => w.kind === 'check');
  const entries = [];
  const seen = new Set();
  for (const q of asked) {
    let any = false;
    for (const d of script.drafts || []) {
      if (d.question !== q.id || d.status !== 'open' || d.item === 'end') continue; // `That is all` is not an answer to show
      const hasWords = d.value !== null && d.value !== undefined;
      const hasSuggestion = d.suggestion !== null && d.suggestion !== undefined;
      if (!hasWords && !hasSuggestion) continue;
      entries.push({q, key: d.key, message: null});
      seen.add(d.key);
      any = true;
    }
    if (!any) {
      for (const w of waitingChecks) {
        if (w.question === q.id && !seen.has(w.key)) { entries.push({q, key: w.key, message: w.message}); seen.add(w.key); }
      }
    }
  }
  return entries;
}

function paintKeep() {
  section.replaceChildren();
  section.hidden = view === null || view.loading === true; // opened once the script and the dry run are read
  if (view === null) return;
  if (view.kept) {
    section.appendChild(el('p', WORDS.kept, {class: 'keep-kept', role: 'status'}));
    for (const h of view.keptHeld || []) section.appendChild(el('p', draftOnly(h.missing), {class: 'keep-held'}));
    return;
  }
  const setup = setupOf();
  if (setup.label) section.appendChild(el('h2', setup.label));
  if (view.loading) return;
  if (view.error) {
    section.appendChild(el('p', view.error, {role: 'alert', class: 'keep-message'}));
    return;
  }
  const list = el('div', null, {class: 'keep-list'});
  for (const entry of view.entries) list.appendChild(buildBlock(entry));
  section.appendChild(list);
  const general = el('div', null, {class: 'keep-more'});
  for (const h of view.heldLoose) general.appendChild(el('p', draftOnly(h.missing), {class: 'keep-held'}));
  for (const r of view.reasons) {
    const one = el('div', null, {class: 'keep-reason'});
    one.appendChild(el('p', r.text, {class: 'keep-words'}));
    general.appendChild(one);
  }
  section.appendChild(general);
  section.appendChild(el('p', view.message || '', {role: 'alert', class: 'keep-message'}));
  const go = button(WORDS.keep, doKeep, {class: 'keep-go'});
  section.appendChild(go);
}

function linesOnScreen() {
  const out = [];
  for (const entry of view.entries) {
    const key = entry.key;
    const picked = view.choice[key];
    const draft = view.drafts[key];
    if (picked && picked.version !== undefined) out.push({key, version: picked.version});
    else if (picked && picked.use) out.push({key, use_suggestion: true});
    else if (view.fields[key] !== undefined) {
      const was = draft && typeof draft.value === 'string' ? draft.value : '';
      if (view.fields[key] !== was) out.push({key, value: view.fields[key]});
    }
  }
  return out;
}

// the titles the answers name: a handle by the draft that named it, a goal id by the goal itself
function strings(value, out) {
  if (typeof value === 'string') out.add(value);
  else if (Array.isArray(value)) value.forEach(v => strings(v, out));
  else if (value && typeof value === 'object') for (const k of Object.keys(value)) { out.add(k); strings(value[k], out); }
  return out;
}
async function learnTitles(drafts, served) {
  goalTitles = Object.assign({}, served || {}); // what the service knows by handle, reference and id
  const lists = [];
  for (const d of drafts) {
    if (typeof d.value === 'string' && d.question === '4.1') goalTitles['new:4.1.' + d.item] = d.value;
    if (d.question === '4.2' && Array.isArray(d.value)) {
      d.value.forEach((e, i) => { if (e && typeof e === 'object' && e.title) goalTitles['new:4.2.' + (i + 1)] = e.title; });
    }
    if (d.value !== null && typeof d.value === 'object') lists.push(d.value);
  }
  const wanted = new Set();
  for (const v of lists) strings(v, wanted);
  for (const text of wanted) {
    if (goalTitles[text] !== undefined || text.startsWith('new:') || !/^[A-Za-z]+-[A-Za-z0-9]+$/.test(text)) continue;
    try {
      const out = await readJson('/api/node/' + encodeURIComponent(text));
      const node = out.node || (out.result && out.result.node);
      if (node && node.title) goalTitles[text] = node.title;
    } catch (e) { /* an id that names nothing is not shown as words */ }
  }
}
async function openKeep(waiting) {
  view = {
    session: String(waiting.session), scope: waiting.scope, loading: true, error: '', message: '', kept: false,
    entries: [], drafts: {}, fields: {}, choice: {}, dateOpen: {}, held: {}, heldLoose: [], reasons: [], placeholders: {},
  };
  paintKeep();
  section.scrollIntoView();
  try {
    try {
      const list = (await readJson('/api/connections')).connections || [];
      names = {byId: {}, bySlug: {}};
      for (const c of list) { names.byId[c.id] = c.name; if (c.slug) names.bySlug[c.slug] = c.name; }
    } catch (e) { /* names stay as they were */ }
    const q = '?session=' + encodeURIComponent(view.session) + '&scope=' + encodeURIComponent(view.scope);
    const script = await readJson('/api/setup/script' + q);
    const attempt = {session: view.session, scope: view.scope, lines: [], dry_run: true};
    if (dayIsEmpty()) attempt.time_zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    const dry = (await write('keep_session', attempt)).result || {};
    view.placeholders = script.placeholders || {};
    for (const d of script.drafts || []) view.drafts[d.key] = d;
    await learnTitles(script.drafts || [], script.titles);
    view.entries = listEntries(script, dry);
    for (const h of dry.held_back || []) {
      if (view.entries.some(e => e.key === h.key)) view.held[h.key] = h.missing; else view.heldLoose.push(h);
    }
    view.reasons = dry.proposed_reasons || [];
    // a check already answered "Not quite" has its answer's field open
    for (const e of view.entries) {
      if (!e.q.check_of || chosenValue(view.drafts[e.key]) !== WORDS.notQuite) continue;
      const checked = Object.values(view.drafts).find(d => d.question === e.q.check_of && typeof d.value === 'string');
      if (checked) view.fields[checked.key] = checked.value;
    }
    view.loading = false;
  } catch (e) {
    view.loading = false;
    view.error = e.message;
  }
  paintKeep();
}

async function doKeep() {
  if (!view || view.kept) return;
  const go = section.querySelector('.keep-go');
  if (go) go.disabled = true;
  setMessage('');
  const attempt = {session: view.session, scope: view.scope, lines: linesOnScreen()};
  if (dayIsEmpty()) attempt.time_zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  try {
    const out = await write('keep_session', attempt);
    const held = (out.result && out.result.held_back) || [];
    await refresh();
    view = {kept: true, keptHeld: held};
    paintKeep();
    window.dispatchEvent(new CustomEvent('intendora:refetch', {detail: {from: 'keep_12c'}}));
  } catch (e) {
    setMessage(e.message); // every field stays as typed
    if (go) go.disabled = false;
  }
}

window.addEventListener('intendora:refetch', ev => {
  if (ev.detail && ev.detail.from === 'keep_12c') return;
  refresh();
});

async function start() {
  try { rehearsal = (await readJson('/api/health')).rehearsal === true; } catch (e) { rehearsal = false; }
  await refresh();
}
start();
