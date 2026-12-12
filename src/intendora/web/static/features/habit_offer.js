// A Step the person said comes back is offered as a Habit in its sheet, once: `Yes, a Habit` swaps it for a weekly Habit in its square,
// `No, just this once` keeps the Step and the offer never shows again. The state says `habit_offer`; the answer is one write.
import { press } from "/static/js/panel.js";

const WORDS = {
  said: "This one comes back. A Habit: once a week, any day.",
  yes: "Yes, a Habit",
  no: "No, just this once",
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

export async function mount(app) {
  app.decorate("panel", (content, node) => {
    if (!node.habit_offer) return;
    let sending = false;
    const block = el("div", "offer-block");
    const said = el("p", "offer-said", WORDS.said);
    const problem = el("p", "offer-problem");
    problem.hidden = true;
    const keys = el("div", "offer-keys");

    const answer = async (what) => {
      if (sending) return;
      sending = true;
      problem.hidden = true;
      const ctx = app.trail[app.trail.length - 1];
      const out = await app.write("answer_habit_offer", { node_id: node.node_id, answer: what, version: node.seq }, ctx.centre);
      sending = false;
      if (!out.ok) {
        problem.textContent = out.message || "";
        problem.hidden = !out.message;
        return;
      }
      app.applyPatch(ctx, out.answer.patch);
      const cells = out.answer.patch.cells || [];
      if (cells.length) {  // the Habit takes the Step's cells: they are painted again in place, as a moved square is
        ctx.grid.apply({ nodes: [], cells }, true);
        ctx.views.applyCells(cells);
      }
      if (what === "yes") app.sheet.close();
      else block.remove();
    };

    for (const [action, label] of [["yes", WORDS.yes], ["no", WORDS.no]]) {
      const key = el("button", "offer-key", label);
      key.type = "button";
      key.dataset.action = `habit_offer_${action}`;
      press(key);
      key.addEventListener("click", () => answer(action));
      keys.append(key);
    }
    block.append(said, keys, problem);
    content.querySelector(".who")?.after(block);
  });
}
