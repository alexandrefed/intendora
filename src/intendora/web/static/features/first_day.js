// The first day (Session 8) in the app: above the grid, two sentences, then, once the first Done is recorded, the chain from the thing done up to the
// centre Goal and its why (shown once), and the last question with `Remind me then`. Opened by the setup list's `Do this now` on the part `first-day`
// (the document event `intendora:first-day`); it sits above the grid and never over it.
// The grid itself is the overview main.js paints; this file draws nothing in it. Text is always written through the DOM.
import { read, write, onAnswer } from "/static/js/api.js";

const WORDS = {
  tap: "Tap a square to open it, then tap what you want to do.",
  thumb: "Put Intendora where your thumb goes first: on the first screen, in place of the app you open without thinking.",
  nothing: "Nothing scheduled today",
  chainTitle: "What this is for",
  why: "Your why",
  saved: "Saved.",
  offline: "Offline · this answer is not saved yet",
  retry: "Retry",
  remind: "Remind me then",
  calendar: "Add to my calendar",
  later: "The other questions come at their moment. To answer any of them now: Setup questions, in the menu.",
};
const PAUSE = 600; // a pause in typing, in milliseconds, saves the answer
const WHY_KEYS = ["for_me_counted", "for_me_uncounted", "for_others_counted", "for_others_uncounted", "sentence_by_date", "sentence_for_others", "why_more"];

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
};
const key = (label, onTap, kind) => {
  const b = el("button", `skey ${kind || "low"}`, label);
  b.type = "button";
  b.addEventListener("click", onTap);
  return b;
};

// ---------------------------------------------------------------- the chain, as the server gives it
// `/api/chain?node=<id>` answers the connector's own `goal_chain`: the paths up to the centre Goal (the first is shown), each hop with its reason,
// and the centre with its purposes; each hop carries the title of the node it reaches.
async function chainOf(app, startId) {
  const out = await read(`/api/chain?node=${encodeURIComponent(startId)}`);
  if (!out.ok) return null;
  const { centre, paths } = out.answer;
  const path = (paths || [])[0];
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  if (!centre || !path || !path.length) return null;
  // the thing just done is a square on the grid; every hop carries the title of the node it reaches
  const started = app.main.grid.nodeOf(startId);
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const steps = [{ title: (started && started.title) || "", reason: "" }];
  for (const hop of path) steps.push({ title: hop.to === centre.id ? centre.title || hop.title || "" : hop.title || "", reason: hop.reason || "" });
  const why = [];
  for (const k of WHY_KEYS) {
    const v = centre[k] ?? centre[`purpose_${k}`];
    if (typeof v === "string" && v.trim()) why.push(v.trim());
  }
  return { steps, why };
}

function paintChain(chain) {
  const box = el("section", "fd-chain");
  box.id = "chain";
  box.append(el("h2", "fd-title", WORDS.chainTitle));
  const list = el("ol", "fd-steps");
  // from the thing done up to the centre Goal: each line is the thing, then the reason it serves the next
  chain.steps.forEach((s, i) => {
    const item = el("li", "fd-step");
    item.append(el("span", "fd-name", s.title));
    const reason = i < chain.steps.length - 1 ? chain.steps[i + 1].reason : "";
    if (reason) item.append(el("span", "fd-reason", reason));
    list.append(item);
  });
  box.append(list);
  if (chain.why.length) {
    const why = el("div", "fd-why");
    why.dataset.role = "why";
    why.append(el("p", "fd-label", WORDS.why), ...chain.why.map((w) => el("p", "fd-line", w)));
    box.append(why);
  }
  return box;
}

// ---------------------------------------------------------------- the calendar file, built in the page
const icsText = (s) => String(s).replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");
const fold = (line) => {
  // Each physical line holds at most 75 UTF-8 octets; a continuation starts with one space that counts toward its 75; a cut never falls inside a character.
  const enc = new TextEncoder();
  const out = [];
  let cur = "";
  let used = 0;
  for (const ch of line) {
    const n = enc.encode(ch).length;
    if (used + n > 75) {
      out.push(cur);
      cur = " ";
      used = 1;
    }
    cur += ch;
    used += n;
  }
  out.push(cur);
  return out.join("\r\n");
};
function calendarFile(words, iso) {
  const [y, m, d] = (iso || "").split("-").map(Number);
  const base = y ? new Date(Date.UTC(y, m - 1, d)) : new Date();
  base.setUTCDate(base.getUTCDate() + 1);
  const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+/, "");
  const day = base.toISOString().slice(0, 10).replace(/-/g, "");
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Intendora//Your grid//EN",
    "BEGIN:VEVENT",
    `UID:your-grid-${day}@intendora`,
    `DTSTAMP:${stamp}`,
    `DTSTART;VALUE=DATE:${day}`,
    "SUMMARY:Your grid",
    `DESCRIPTION:${icsText(words)}`,
    `LOCATION:${icsText(words)}`,
    "END:VEVENT",
    "END:VCALENDAR",
  ];
  return new Blob([`${lines.map(fold).join("\r\n")}\r\n`], { type: "text/calendar" });
}

// ---------------------------------------------------------------- the last question
async function lastQuestion(app) {
  const out = await read("/api/setup/script?session=first-day");
  const script = out.ok ? out.answer : null;
  const q = script && (script.questions || []).find((x) => x.id === "8.5");
  if (!q) return null;
  const heldDraft = (script.drafts || []).find((d) => d.question === "8.5" && d.item === "0");
  let draft = heldDraft || null;
  const box = el("div", "fd-last");
  box.dataset.question = "8.5";
  const textId = "fd-q-85";
  box.append(el("p", "stext", q.text));
  box.firstChild.id = textId;
  const field = el("textarea", "pit");
  field.rows = 3;
  field.setAttribute("aria-labelledby", textId);
  field.setAttribute("autocomplete", "off");
  field.setAttribute("autocapitalize", "sentences");
  if (draft && typeof draft.value === "string") field.value = draft.value;
  const status = el("p", "sstatus");
  status.setAttribute("role", "status");
  const offline = el("div", "soffline");
  offline.setAttribute("role", "alert");
  const under = el("div", "fd-under");
  const after = el("p", "sremind");
  box.append(field, status, offline, under, after);

  let timer = 0;
  let sending = false;
  let waiting = null; // the newest words not yet saved
  const paint = (state) => {
    status.textContent = state === "saved" ? WORDS.saved : "";
    offline.replaceChildren();
    if (state === "offline") offline.append(el("span", "", WORDS.offline), key(WORDS.retry, flush));
    after.textContent = state === "saved" ? WORDS.later : "";
  };
  async function flush() {
    clearTimeout(timer);
    if (sending) return;
    sending = true;
    while (waiting !== null) {
      const value = waiting;
      waiting = null;
      const body = { session: "first-day", scope: "centre", question: "8.5", item: "0", value };
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      if (draft && draft.rev) body.base_rev = draft.rev;
      const res = await write("save_draft", body);
      if (res.ok) {
        // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        const d = (res.answer.result || {}).draft || res.answer.draft;
        if (d) draft = d;
        if (waiting === null) paint("saved");
      } else if (res.offline) {
        waiting = value;
        paint("offline");
        break;
      } else {
        app.notice.problem(res.message);
        break;
      }
    }
    sending = false;
  }

  // `Remind me then`: offered once there is an answer; nothing is set until it is tapped, and the file is built here, with no request.
  let remind = null;
  let link = null;
  let url = null;
  const refreshLink = () => {
    if (!link) return;
    if (url) URL.revokeObjectURL(url);
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    url = URL.createObjectURL(calendarFile(field.value.trim(), (app.day && app.day.day) || ""));
    link.href = url;
  };
  const offer = () => {
    const has = field.value.trim() !== "";
    if (has && !remind) {
      remind = key(WORDS.remind, () => {
        if (link) {
          link.remove();
          link = null;
          remind.setAttribute("aria-pressed", "false");
          return;
        }
        link = el("a", "skey low fd-link", WORDS.calendar);
        link.download = "your-grid.ics";
        refreshLink();
        remind.setAttribute("aria-pressed", "true");
        under.append(link);
      });
      remind.setAttribute("aria-pressed", "false");
      under.prepend(remind);
    } else if (!has && remind) {
      remind.remove();
      remind = null;
      if (link) link.remove();
      link = null;
    } else refreshLink();
  };
  field.addEventListener("input", () => {
    offer();
    if (field.value.trim() === "") return; // an empty field saves nothing
    waiting = field.value;
    paint("none");
    clearTimeout(timer);
    timer = setTimeout(flush, PAUSE);
  });
  offer();
  return box;
}

// ---------------------------------------------------------------- the screen
export function mount(app) {
  let area = null;

  // A recorded Done or `Plan for today` is heard through api.js's answers, only while this screen waits for the first one.
  let chained = false;
  let asked = false;
  let remove = null;
  const listen = () => {
    if (remove) return;
    remove = onAnswer((answer) => {
      const event = (answer.events || [])[0];
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      const node = answer.result && answer.result.node_id;
      if (event && node) recorded({ kind: event.kind, node_id: node });
    });
  };
  const stop = () => {
    if (!remove) return;
    remove();
    remove = null;
  };

  async function recorded(sent) {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (!area || !area.isConnected) return;
    if (sent.kind !== "done" && sent.kind !== "planned_today") return;
    let chain = null;
    if (sent.kind === "done" && !chained) {
      chained = true;
      chain = await chainOf(app, sent.node_id);
    }
    if (chain) area.querySelector(".fd-top").after(paintChain(chain));
    if (!asked) {
      asked = true;
      const last = await lastQuestion(app);
      if (last && area.isConnected) area.append(last);
    }
    if (chained) stop();
  }

  async function open() {
    const found = document.getElementById("first-day");
    if (found) return found.scrollIntoView({ block: "start" });
    const holder = app.main.el.isConnected ? app.main.el : app.trail[app.trail.length - 1].el;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (!holder || !holder.isConnected) return;
    const fresh = await read("/api/day");
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const header = (fresh.ok && fresh.answer.header) || (app.day && app.day.header) || {};
    area = el("section", "fd");
    area.id = "first-day";
    const top = el("div", "fd-top");
    top.append(el("p", "fd-line", WORDS.tap), el("p", "fd-line", WORDS.thumb));
    if (header.nothing_scheduled) top.append(el("p", "fd-line", WORDS.nothing));
    area.append(top);
    holder.before(area);
    chained = false;
    asked = false;
    listen();
  }
  document.addEventListener("intendora:first-day", open);
}
