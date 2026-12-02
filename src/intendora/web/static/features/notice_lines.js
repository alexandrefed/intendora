// What a Done that matters adds to `Recorded. Undo` (decision 0010, points 3 and 4): the Milestone it moves forward, once a day; a
// friendly line, now and then; and the day's closing sentence, once a day. The words come from the service in the answer's
// `result.reward`; this file only puts them into the notice, word for word, and decides nothing about when they show. The square that
// is next carries `even_just` (its minimum) in its state; its panel says `Even just: [the minimum]. That counts.` above `Done`.
import { onAnswer } from "/static/js/api.js";

export async function mount(app) {
  let pending = null;
  // Every write's answer is heard; only a Done that matters carries a reward, and each answer replaces the last.
  onAnswer((answer) => {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    pending = (answer.result && answer.result.reward) || null;
  });

  app.decorate("panel", (content, node) => {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (!node || !node.even_just) return;
    const line = document.createElement("p");
    line.className = "even-just";
    line.dataset.evenJust = ""; // the panel tests find the line by this mark
    line.textContent = `Even just: ${/[.!?]$/.test(node.even_just) ? node.even_just : `${node.even_just}.`} That counts.`;
    const who = content.querySelector(".who");
    if (who) who.after(line);
    else content.prepend(line);
  });

  const original = app.notice.recorded;
  app.notice.recorded = (onUndo, words = "") => {
    const reward = pending;
    pending = null;
    original(onUndo, words); // the page's own words (the Milestone it moves forward, from the page) pass through
    if (!reward) return;
    const host = document.getElementById("notice");
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const undo = host && host.querySelector('button[data-action="undo"]');
    if (!undo) return;
    const said = [];
    if (reward.milestone && !words.includes(reward.milestone)) said.push(`Moves ${reward.milestone} forward.`);
    if (reward.line) said.push(reward.line);
    if (said.length) undo.before(document.createTextNode(`${said.join(" ")} `));
    if (reward.day_line) {
      const line = document.createElement("span");
      line.className = "notice-day-line";
      line.textContent = reward.day_line;
      host.append(document.createTextNode(" "), line);
    }
  };
}
