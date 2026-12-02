// The monthly revision on its screen (Story 10.3; A-5; AD-21): `Monthly revision` in the menu opens a short sequence above the board, one
// step at a time. The first step shows the centre goal, its test of done, its floor and the stretch, and the four answers about why, in the
// person's own words, to reread. When a question was left `Not yet known` at the first sitting (Settings `revisit_at_first_monthly`, served
// as the day header's `revisit`), a second step offers each once; the page says so with `note_shown(revisit_question)`, which empties that list
// for good, so a second opening offers nothing. `Not now` takes the question off the screen and writes nothing. Closing writes nothing else.
import { read } from "/static/js/api.js";
import { offerStep, waitingPart } from "/static/js/review_entry.js";
import { registerMenuRow } from "/static/js/menu.js";

const WORDS = {
  title: "Monthly revision",
  next: "Next",
  close: "Close",
  done: "Done",
  answer: "Answer",
  notNow: "Not now",
  floor: "Floor",
  stretch: "Stretch",
  testOfDone: "Test of done",
  whyTitle: "Why, in your words",
  forMe: "For me",
  forOthers: "For others",
  counted: "Counts",
  uncounted: "Does not count",
  left: "Still open from the first sitting",
  unreadable: "The monthly revision could not be read. Try again.",
};
const PURPOSES = [
  ["purpose_for_me_counted", "forMe", "counted"],
  ["purpose_for_me_uncounted", "forMe", "uncounted"],
  ["purpose_for_others_counted", "forOthers", "counted"],
  ["purpose_for_others_uncounted", "forOthers", "uncounted"],
];

const MONTH_PARTS = ["ring-check", "month-choice"];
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

export function mount(app) {
  registerMenuRow({
    id: "monthly-revision",
    label: WORDS.title,
    icon: "calendar-check",
    before: "glance",
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    when: (header) => ((header && header.review_due_today) || []).some((e) => e.role === "monthly_revision"), // only while a monthly review is due
  });
  let view = null;
  const lastCtx = () => app.trail[app.trail.length - 1];

  const whyStep = (centre) => {
    const step = el("div", "mr-step");
    step.dataset.step = "why";
    const heading = el("h3", "", centre.title || "");
    step.append(heading);
    for (const [field, label] of [["test_of_done", "testOfDone"], ["floor", "floor"], ["stretch", "stretch"]]) {
      if (!centre[field]) continue;
      const box = el("div", "mr-fact");
      box.append(el("p", "mr-label", WORDS[label]), el("p", "", centre[field]));
      step.append(box);
    }
    const why = el("div", "mr-why");
    why.append(el("h4", "", WORDS.whyTitle));
    for (const [field, who, kind] of PURPOSES) {
      if (!centre[field]) continue;
      const line = el("div", "mr-fact");
      line.append(el("p", "mr-label", `${WORDS[who]} (${WORDS[kind].toLowerCase()})`), el("p", "", centre[field]));
      why.append(line);
    }
    step.append(why);
    return step;
  };

  const leftStep = (questions, onAnswer, onNotNow) => {
    const step = el("div", "mr-step");
    step.dataset.step = "left";
    step.append(el("h3", "", WORDS.left));
    for (const item of questions) {
      const box = el("div", "mr-revisit");
      box.dataset.revisit = item.question;
      box.append(el("p", "", item.text || ""));
      const keys = el("div", "mr-keys");
      const answer = key("answer", WORDS.answer, "low go");
      answer.addEventListener("click", () => onAnswer(item));
      const notNow = key("not-now", WORDS.notNow);
      notNow.addEventListener("click", () => {
        box.remove();
        onNotNow(item);
      });
      keys.append(answer, notNow);
      box.append(keys);
      step.append(box);
    }
    return step;
  };

  async function open() {
    if (view) {
      view.hidden = false;
      return;
    }
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const centreNode = ((app.day || {}).nodes || []).find((n) => n.state === "centre");
    const [chain, day] = await Promise.all([
      centreNode ? read(`/api/chain?node=${encodeURIComponent(centreNode.node_id)}`) : Promise.resolve({ ok: false }),
      read("/api/day"), // the list left is read fresh: a first opening empties it, so a second sees nothing
    ]);
    if (view) return;
    if (!chain.ok || !chain.answer.centre) return app.notice.problem(WORDS.unreadable);
    const centre = chain.answer.centre;
    const header = day.ok ? day.answer.header || {} : {};
    let questions = header.revisit || [];
    // The month's setup parts come before the revision's own steps (4.10 the ring check, then 4.9 the month choice).
    let offer = waitingPart(header, (header.review_due_today || []).some((e) => e.role === "monthly_revision"), (p) => MONTH_PARTS.includes(p.id));

    const region = el("section", "mr");
    region.dataset.view = "monthly-revision";
    region.setAttribute("role", "region");
    region.setAttribute("aria-labelledby", "mr-title");
    const title = el("h2", "mr-title", WORDS.title);
    title.id = "mr-title";
    const body = el("div", "mr-body");
    const nav = el("div", "mr-nav");
    const next = key("next", WORDS.next, "low go");
    const finish = key("finish-review", WORDS.done, "low go");
    const close = key("close", WORDS.close);
    region.append(title, body, nav);
    view = region;

    // A refusal is said where the person is: on this screen, and in the notice band brought into view, and the screen stays open.
    const said = el("p", "mr-problem");
    said.setAttribute("role", "status");
    said.hidden = true;
    region.append(said);
    const refused = (message) => {
      said.textContent = message;
      said.hidden = false;
      app.notice.problem(message);
      const band = document.getElementById("problem");
      if (band) band.scrollIntoView({ block: "nearest" });
    };
    const closeView = () => {
      region.remove();
      view = null;
    };
    let at = 0;
    let noted = false;
    const offered = () =>
      offerStep({
        part: offer,
        stepClass: "mr-step",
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
    const steps = () => (questions.length ? ["why", "left"] : ["why"]);
    const paint = () => {
      if (offer) {
        body.replaceChildren(offered());
        nav.replaceChildren(close);
        return;
      }
      const list = steps();
      at = Math.min(at, list.length - 1);
      const which = list[at];
      body.replaceChildren(
        which === "why"
          ? whyStep(centre)
          : leftStep(
              questions,
              (item) => {
                closeView();
                document.dispatchEvent(new CustomEvent("intendora:open-part", { detail: { id: item.session, scope: item.scope, question: item.question } }));
              },
              (item) => {
                questions = questions.filter((q) => q.question !== item.question);
              },
            ),
      );
      const last = at === list.length - 1;
      nav.replaceChildren(last ? finish : next, close); // the key that moves on is not on the last step at all
      if (which === "left" && !noted && questions.length) {
        noted = true; // the offer is on the screen: say so once, and Settings forgets those questions
        app.write("note_shown", { what: "revisit_question", targets: questions.map((q) => q.question) });
      }
      const heading = body.querySelector("h3");
      if (heading) {
        heading.tabIndex = -1;
        heading.focus({ preventScroll: true });
      }
    };
    next.addEventListener("click", () => {
      at += 1;
      paint();
    });
    finish.addEventListener("click", async () => {
      const out = await app.write("finish_review", {});
      if (!out.ok) return refused(out.message);
      app.applyPatch(lastCtx(), out.answer.patch);
      closeView();
    });
    close.addEventListener("click", closeView);
    region.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeView();
    });
    app.main.el.before(region);
    paint();
  }

  document.addEventListener("intendora:menu", (e) => e.detail.item === "monthly-revision" && open());
}
