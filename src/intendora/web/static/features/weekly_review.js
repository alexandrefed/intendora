// The weekly review on its screen (Story 10.2; experience/04-daily-use.md "The weekly review"): `Weekly review` in the menu opens a short
// sequence above the board, one step at a time: the week's morning lines and the obstacle plans, then each live branch (what was done on
// which date, the agents' work with its evidence, `Keep, change or park?`, `What is the next Step?`), then once what needs a look: dates
// that have passed and agent work awaiting acknowledgement. `Done` on the last step records the review; closing earlier writes nothing.
// What it reads: the node of each square (a walk down from the centre), the day for each of the last seven days, the morning lines
// and the agent work. What it writes: `set_live` (Park), `note_shown(review_listing)` (once, when the end shows) and `finish_review`.
import { read } from "/static/js/api.js";
import { offerStep, waitingPart } from "/static/js/review_entry.js";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WORDS = {
  title: "Weekly review",
  next: "Next",
  close: "Close",
  keep: "Keep",
  change: "Change",
  park: "Park",
  done: "Done",
  decide: "Keep, change or park?",
  nextStep: "What is the next Step?",
  notYetKnown: "Not yet known",
  add: "Add",
  needStep: "Type the next Step first.",
  needReason: "Say how this helps before you add it.", // the words of `Add here`
  lines: "Last week, in your words",
  nothing: "Nothing to show here.",
  passed: "The date has passed",
  awaiting: "Awaiting your acknowledgement",
  endTitle: "To look at once",
  quiet: "Nothing else needs a look.",
  finished: "This week's review is done.",
};

const REVIEW_PART = /weekly review/i; // the labels of the setup's weekly-review parts ("First weekly review · 1 of 6"): the header's parts carry no moment
const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};
const key = (action, label, cls = "low") => {
  const b = el("button", cls, label);
  b.type = "button";
  b.dataset.action = action;
  return b;
};
const day = (iso) => {
  const [, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}`;
};
const isoOf = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
const sentence = (text) => String(text || "").replace(/[.\s]+$/, "");

export async function mount(app) {
  let view = null;
  const lastCtx = () => app.trail[app.trail.length - 1];

  // ---------------------------------------------------------------- what the review reads
  async function nodesBelow(centreId) {
    // The nodes of the plan, found by walking down from the centre one level at a time: a node, its children, their children.
    const info = new Map();
    let level = [centreId];
    while (level.length) {
      const got = await Promise.all(level.map((id) => read(`/api/node/${encodeURIComponent(id)}`)));
      const next = [];
      got.forEach((r, i) => {
        if (!r.ok) return;
        const id = level[i];
        const node = r.answer.node;
        const children = r.answer.links
          .filter((l) => (l.type === "SUPPORTS" || l.type === "STEP_OF") && l.to === id && !l.ended_at)
          .map((l) => ({ id: l.from, rank: l.rank, position: l.position }));
        info.set(id, { node, children });
        for (const c of children) if (!info.has(c.id) && !next.includes(c.id)) next.push(c.id);
      });
      level = next;
    }
    return info;
  }

  function branchesOf(info, centreId) {
    const centre = info.get(centreId);
    if (!centre) return [];
    const byOrder = (a, b) => (a.rank ?? 1e9) - (b.rank ?? 1e9) || (a.position ?? 1e9) - (b.position ?? 1e9);
    return [...centre.children]
      .sort(byOrder)
      .map((c) => info.get(c.id))
      .filter((x) => x && x.node.type === "Goal" && x.node.live !== false && !x.node.archived_at)
      .map((x) => x.node.id);
  }

  function subtree(info, rootId) {
    const seen = new Set();
    const walk = (id) => {
      if (seen.has(id) || !info.has(id)) return;
      seen.add(id);
      for (const c of info.get(id).children) walk(c.id);
    };
    walk(rootId);
    return seen;
  }

  async function gather() {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const centreId = ((app.day.cells || []).find((c) => c.cell === "5-5") || {}).node_id;
    const today = app.day.day;
    const [y, m, d] = today.split("-").map(Number);
    const days = [];
    for (let i = 6; i >= 0; i--) days.push(isoOf(new Date(y, m - 1, d - i)));
    const [info, reflections, work, week] = await Promise.all([
      nodesBelow(centreId),
      read(`/api/reflections?from=${days[0]}&to=${days[days.length - 1]}`),
      read("/api/agent_work"),
      Promise.all(days.map((iso) => read(`/api/day?date=${iso}`).then((r) => ({ iso, nodes: r.ok ? r.answer.nodes || [] : [] })))),
    ]);
    const branches = branchesOf(info, centreId);
    const titleOf = (id) => (info.has(id) ? info.get(id).node.title : id);
    const events = week.flatMap((w) => w.nodes.filter((n) => n.done_today > 0).map((n) => ({ iso: w.iso, id: n.node_id, title: n.title })));
    const passed = [];
    for (const { node } of info.values()) {
      if (node.archived_at || node.status === "achieved") continue;
      const date = node.type === "Step" ? node.due_date : node.type === "Milestone" || node.type === "Goal" ? node.target_date : null;
      if (!date || String(date).slice(0, 10) >= today) continue;
      if (node.date_review_listed_for && String(node.date_review_listed_for).slice(0, 10) === String(date).slice(0, 10)) continue; // listed once
      if (node.type === "Step" && !node.decision) continue; // a plain Step is the agent's or the Quest's to carry; the time limit of a research Step is listed here
      passed.push({ id: node.id, title: node.title, date: String(date).slice(0, 10) });
    }
    return {
      today,
      info,
      branches,
      lines: reflections.ok ? reflections.answer.reflections || [] : [],
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      plans: ((app.day.header || {}).obstacle_plans || []),
      work: work.ok ? work.answer.items || [] : [],
      events,
      passed,
      subtree: (id) => subtree(info, id),
      titleOf,
    };
  }

  // ---------------------------------------------------------------- the steps
  function startStep(data) {
    const step = el("div", "wr-step");
    step.dataset.step = "start";
    step.append(el("h3", "", WORDS.lines));
    const lines = data.lines.filter((r) => ["sleep", "went_well", "differently"].some((k) => r[k]));
    if (!lines.length) step.append(el("p", "wr-none", WORDS.nothing));
    for (const r of lines) {
      const box = el("div", "wr-line");
      box.append(el("p", "wr-when", day(r.about_day)));
      for (const k of ["sleep", "went_well", "differently"]) if (r[k]) box.append(el("p", "", r[k]));
      step.append(box);
    }
    for (const p of data.plans) step.append(el("p", "wr-plan", `You planned: When ${sentence(p.when)}, I will ${sentence(p.i_will)}.`));
    return step;
  }

  function branchStep(data, goalId, onKeep, onChange, onPark, onAdd) {
    const step = el("div", "wr-step");
    step.dataset.step = "branch";
    step.dataset.branch = goalId;
    step.append(el("h3", "", data.titleOf(goalId)));
    const members = data.subtree(goalId);
    const done = data.events.filter((e) => members.has(e.id) && e.id !== goalId);
    if (done.length) {
      const list = el("ul", "wr-events");
      for (const e of done) list.append(el("li", "", `${day(e.iso)} ${e.title}`));
      step.append(list);
    }
    const work = data.work.filter((w) => members.has(w.node_id));
    for (const w of work) {
      const box = el("div", "wr-work");
      box.append(el("p", "", `${w.title} - ${w.agent}`));
      if (w.evidence) box.append(el("p", "wr-evidence", w.evidence));
      step.append(box);
    }
    step.append(el("p", "wr-ask", WORDS.decide));
    const field = (label, cls) => {
      const row = el("div", "wr-field");
      const input = el("input", "pit");
      input.type = "text";
      input.id = `wr-${cls}-${goalId}`;
      const l = el("label", "wr-ask", label);
      l.htmlFor = input.id;
      row.append(l, input);
      step.append(row);
      return input;
    };
    const typed = field(WORDS.nextStep, "step");
    const why = field(`How does this help ${data.titleOf(goalId)}?`, "reason");
    const say = el("p", "wr-say");
    say.setAttribute("role", "status");
    step.append(say);
    const keys = el("div", "wr-keys");
    const keep = key("keep", WORDS.keep);
    keep.addEventListener("click", onKeep);
    const change = key("change", WORDS.change);
    change.addEventListener("click", onChange);
    const park = key("park", WORDS.park);
    park.addEventListener("click", () => onPark(goalId));
    const unknown = key("not-yet-known", WORDS.notYetKnown);
    unknown.addEventListener("click", () =>
      document.dispatchEvent(new CustomEvent("intendora:open-part", { detail: { id: "next-step-unclear", scope: goalId } })),
    );
    const add = key("add", WORDS.add);
    let sending = false;
    add.addEventListener("click", async () => {
      if (sending) return;
      say.textContent = "";
      if (!typed.value.trim()) {
        say.textContent = WORDS.needStep;
        return;
      }
      if (!why.value.trim()) {
        say.textContent = WORDS.needReason;
        return;
      }
      sending = true;
      const out = await onAdd(goalId, typed.value.trim(), why.value.trim());
      sending = false;
      if (out) say.textContent = out;
    });
    keys.append(keep, change, park, unknown, add);
    step.append(keys);
    return step;
  }

  function endStep(data, onDone) {
    const step = el("div", "wr-step");
    step.dataset.step = "end";
    step.append(el("h3", "", WORDS.endTitle));
    if (!data.passed.length && !data.work.length) step.append(el("p", "wr-none", WORDS.quiet));
    if (data.passed.length) {
      const list = el("ul", "wr-passed");
      for (const p of data.passed) list.append(el("li", "", `${p.title} (${WORDS.passed}: ${day(p.date)})`));
      step.append(list);
    }
    if (data.work.length) {
      const list = el("ul", "wr-awaiting");
      for (const w of data.work) list.append(el("li", "", `${w.title} - ${WORDS.awaiting}`));
      step.append(list);
    }
    const keys = el("div", "wr-keys");
    const done = key("finish-review", WORDS.done, "low go");
    done.addEventListener("click", onDone);
    keys.append(done);
    step.append(keys);
    return step;
  }

  // ---------------------------------------------------------------- a finished review says so
  function showDone() {
    const region = el("section", "wr");
    region.dataset.view = "weekly-review";
    region.dataset.done = "true";
    region.setAttribute("role", "region");
    region.setAttribute("aria-labelledby", "wr-title");
    const title = el("h2", "wr-title", WORDS.title);
    title.id = "wr-title";
    const line = el("p", "wr-none", WORDS.finished);
    const keys = el("div", "wr-nav");
    const close = key("close", WORDS.close);
    close.addEventListener("click", () => region.remove());
    keys.append(close);
    region.append(title, line, keys);
    region.addEventListener("keydown", (e) => {
      if (e.key === "Escape") region.remove();
    });
    app.main.el.before(region);
    title.tabIndex = -1;
    title.focus({ preventScroll: true });
  }

  // ---------------------------------------------------------------- the view
  async function open() {
    if (view) {
      view.hidden = false;
      return;
    }
    const fresh = await read("/api/day"); // what is true now: a review finished in this page or before it is read from the header, not remembered
    const header = fresh.ok ? fresh.answer.header || {} : {};
    const stillDue = (header.review_due_today || []).some((e) => e.role === "weekly_review");
    if (!stillDue && (header.reviews_done_today || []).includes("weekly_review")) return showDone();
    const data = await gather();
    // biome-ignore lint/correctness/noUnusedVariables: existing finding, ratchet of 30 Nov
    const setup = header.setup || {};
    // The setup's part that waits for the review comes first (the server names it on the review's day); `Not now` goes on to the review's own steps.
    let offer = waitingPart(header, stillDue, (p) => REVIEW_PART.test(p.label)); // only a part of the weekly review itself, not any part still waiting
    let at = 0;
    const region = el("section", "wr");
    region.dataset.view = "weekly-review";
    region.setAttribute("role", "region");
    region.setAttribute("aria-labelledby", "wr-title");
    const title = el("h2", "wr-title", WORDS.title);
    title.id = "wr-title";
    const body = el("div", "wr-body");
    const keys = el("div", "wr-nav");
    const next = key("next", WORDS.next, "low go");
    const close = key("close", WORDS.close);
    keys.append(next, close);
    region.append(title, body, keys);
    view = region;

    const live = [...data.branches];
    const closeView = () => {
      region.remove();
      view = null;
    };
    const go = () => {
      at += 1;
      paint();
    };
    let noted = false;
    const finish = async () => {
      const out = await app.write("finish_review", {});
      if (!out.ok) return app.notice.problem(out.message);
      app.applyPatch(lastCtx(), out.answer.patch);
      closeView();
    };
    const park = async (goalId) => {
      const out = await app.write("set_live", { node_id: goalId, live: false });
      if (!out.ok) return app.notice.problem(out.message);
      app.applyPatch(lastCtx(), out.answer.patch);
      go();
    };
    // One create_node, as `Add here` sends it: the first free position of the goal's block (read from the links the review already holds).
    const addStep = async (goalId, title, reason) => {
      const kids = data.info.get(goalId).children;
      const used = new Set(kids.map((c) => c.position));
      let position = null;
      for (let p = 1; p <= 8 && position === null; p++) if (!used.has(p)) position = p;
      const out = await app.write("create_node", { type: "Step", title, parent_id: goalId, reason, ...(position !== null ? { position } : {}) });
      if (!out.ok) return out.message;
      app.applyPatch(lastCtx(), out.answer.patch);
      kids.push({ id: `new-${title}`, position });
      go();
      return "";
    };
    const change = () => {
      region.hidden = true;
      document.dispatchEvent(new CustomEvent("intendora:menu", { detail: { item: "setup" } }));
    };
    const offered = () =>
      offerStep({
        part: offer,
        stepClass: "wr-step",
        region,
        onKept: () => {
          offer = null;
          paint();
        },
        onFail: paint,
        onNotNow: () => {
          offer = null;
          paint();
        },
      });
    const build = (i) => {
      if (offer) return offered();
      if (i === 0) return startStep(data);
      if (i <= live.length) return branchStep(data, live[i - 1], go, change, park, addStep);
      return endStep(data, finish);
    };
    const last = live.length + 1;
    function paint() {
      body.replaceChildren(build(at));
      next.hidden = !!offer || at >= last;
      if (at === last && !noted) {
        noted = true;
        if (data.passed.length) app.write("note_shown", { what: "review_listing", targets: data.passed.map((p) => p.id) });
      }
      const heading = body.querySelector("h3");
      if (heading) {
        heading.tabIndex = -1;
        heading.focus({ preventScroll: true });
      }
    }
    next.addEventListener("click", go);
    close.addEventListener("click", closeView);
    region.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeView();
    });
    // What the person chose comes first: above the morning strip and the low-capacity banner, never pushed below the fold by them.
    (document.querySelector("#strip, .lc-banner") || app.main.el).before(region);
    paint();
  }

  document.addEventListener("intendora:menu", (e) => e.detail.item === "weekly-review" && open());
}
