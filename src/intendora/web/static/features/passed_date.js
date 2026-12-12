// The calm question for a passed date, and a research Step's yes or no. On the
// details of a Goal, Milestone or Step whose date has passed, once: the question in the story's own words, its choices, and `Recorded. Undo`
// after an answer. The service decides what an answer does (`answer_date_question`, `answer_research`); the page asks once because it notes the
// question when it paints it (`note_shown`), and the square keeps its look: no mark, no red.

import { read } from "/static/js/api.js";
import { decoratePanel } from "/static/js/panel.js";

const WORDS = {
  answerIt: "Answer it",
  milestone: "The target date has passed. Change the plan, re-date with a reason, shrink it, or drop it?",
  centre: "The target date has passed. Change the plan, re-date with a reason, shrink it, or rethink the goal?",
  research: "Time is up: what is the yes or no?",
  needsReason: "Write a reason before saving the new date.",
  needsDate: "Choose the new date before saving.",
  save: "Save the new date",
  dateLabel: "New date",
  reasonLabel: "Why does the date move?",
};
const CHOICES = {
  change_plan: "Change the plan",
  redate: "Re-date",
  shrink: "Shrink",
  drop: "Drop",
  rethink: "Rethink the goal",
  yes: "Yes",
  no: "No",
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};
// A month ("2026-12") is passed only after its last day; a full date is that day. Both forms of a stored month read the same.
const day = (value) => {
  if (!value) return null;
  const text = String(value);
  if (!/^\d{4}-\d{2}$/.test(text)) return text.slice(0, 10);
  const last = new Date(Date.UTC(Number(text.slice(0, 4)), Number(text.slice(5, 7)), 0)).getUTCDate();
  return `${text}-${String(last).padStart(2, "0")}`;
};

export async function mount(app) {
  const lastCtx = () => app.trail[app.trail.length - 1];

  // What the node says about itself decides whether it is asked: a date that has passed, not asked for that date yet.
  function kindOf(node) {
    const today = app.day.day;
    if (node.archived_at || node.status === "achieved") return null;
    if ((node.type === "Goal" || node.type === "Milestone") && node.target_date) {
      if (day(node.target_date) >= today || day(node.date_question_for) === day(node.target_date)) return null;
      return "date";
    }
    if (node.type === "Step" && node.decision && node.due_date) {
      if (day(node.due_date) >= today || node.decision_answer || day(node.date_question_for) === day(node.due_date)) return null;
      return "research";
    }
    return null;
  }

  async function answer(node, operation, body, after) {
    app.notice.clearProblem();
    const out = await app.write(operation, { node_id: node.id, ...body }, lastCtx().centre);
    if (!out.ok) return app.notice.problem(out.message);
    app.applyPatch(lastCtx(), out.answer.patch);
    const event = (out.answer.events || [])[0];
    const refresh = () => {
      const open = document.querySelector(`[data-view="square"][data-node="${node.id}"]`);
      if (open) lastCtx().views.openDetails(node.id);
    };
    if (event) {
      app.notice.recorded(async () => {
        const back = await app.write("reverse_event", { event_id: event.id }, lastCtx().centre);
        if (!back.ok) return app.notice.problem(back.message);
        app.applyPatch(lastCtx(), back.answer.patch);
        refresh();
      });
    }
    if (after) return after();
    refresh();
  }

  function redateForm(node, block) {
    const form = el("div", "pd-redate");
    const date = el("input", "pit");
    date.type = "date";
    date.id = `pd-date-${node.id}`;
    const dateLabel = el("label", "", WORDS.dateLabel);
    dateLabel.htmlFor = date.id;
    const reason = el("textarea", "pit");
    reason.id = `pd-reason-${node.id}`;
    reason.rows = 3;
    reason.setAttribute("enterkeyhint", "done");
    const reasonLabel = el("label", "", WORDS.reasonLabel);
    reasonLabel.htmlFor = reason.id;
    const save = el("button", "low go", WORDS.save);
    save.type = "button";
    save.dataset.action = "save-redate";
    let alert = null;
    const say = (text) => {
      if (alert) alert.remove();
      alert = el("p", "pd-alert", text);
      alert.setAttribute("role", "alert");
      form.prepend(alert);
    };
    save.addEventListener("click", () => {
      if (alert) alert.remove();
      alert = null;
      if (!reason.value.trim()) return say(WORDS.needsReason);
      if (!date.value) return say(WORDS.needsDate);
      answer(node, "answer_date_question", { answer: "redate", reason: reason.value.trim(), date: date.value });
    });
    form.append(dateLabel, date, reasonLabel, reason, save);
    block.append(form);
    date.focus({ preventScroll: true });
  }

  // Opening a Milestone or Goal whose date has passed asks the same calm question where the person opens it, in the card: the sentence, and one key that goes to its four choices. Nothing is marked on the square, and the question is noted as asked only when its choices are painted.
  decoratePanel((panel, node) => {
    if (!["milestone", "goal"].includes(node.type)) return;
    read(`/api/node/${encodeURIComponent(node.node_id)}`).then((got) => {
      const full = got?.ok ? got.answer?.node : null;
      const words = panel.querySelector("[data-card-words]");
      if (!full || !words || !panel.isConnected || kindOf(full) !== "date") return;
      const block = el("section", "pd-card-question");
      block.dataset.cardQuestion = "date";
      block.append(el("p", "pd-ask", full.role === "centre" ? WORDS.centre : WORDS.milestone));
      const go = el("button", "row quiet", WORDS.answerIt);
      go.type = "button";
      go.dataset.action = "answer-date-question";
      go.addEventListener("click", () => {
        app.sheet.close();
        lastCtx().views.openDetails(node.node_id);
      });
      block.append(go);
      words.before(block);
    });
  });

  app.decorate("details", async (view, data) => {
    const node = data.node;
    const kind = kindOf(node);
    if (!kind) return;
    const centre = node.role === "centre";
    const block = el("section", "pd-question");
    block.dataset.question = kind;
    const asks = kind === "research" ? WORDS.research : centre ? WORDS.centre : WORDS.milestone;
    block.append(el("p", "pd-ask", asks));
    if (kind === "research") block.append(el("p", "pd-decision", node.decision));
    const order = kind === "research" ? ["yes", "no"] : ["change_plan", "redate", "shrink", centre ? "rethink" : "drop"];
    const keys = el("div", "pd-keys");
    for (const choice of order) {
      const b = el("button", "low", CHOICES[choice]);
      b.type = "button";
      b.dataset.answer = choice;
      b.addEventListener("click", () => {
        if (choice === "redate") {
          if (!block.querySelector(".pd-redate")) redateForm(node, block);
          return;
        }
        if (kind === "research") return answer(node, "answer_research", { answer: choice });
        if (choice === "change_plan") {
          return answer(node, "answer_date_question", { answer: choice }, async () => {
            await app.openGrid(node.id);
            const ctx = lastCtx();
            if (ctx.centre === node.id) ctx.views.openBlock(node.id, null);
          });
        }
        return answer(node, "answer_date_question", { answer: choice });
      });
      keys.append(b);
    }
    block.append(keys);
    const details = view.querySelector(".details");
    (details || view).append(block);
    // Painting the question notes it, so that it is asked once: the answer needs nothing painted.
    app.write("note_shown", { what: kind === "research" ? "research_question" : "date_question", targets: [node.id] });
  });
}
