// The monthly revision on its screen: `Monthly revision` in the menu opens a short sequence above the board, one
// step at a time. The first step shows the centre goal, its test of done, its floor and the stretch, and the four answers about why, in the
// person's own words, to reread. Closing writes nothing.
import { read } from "/static/js/api.js";
import { registerMenuRow } from "/static/js/menu.js";

const WORDS = {
  title: "Monthly revision",
  close: "Close",
  done: "Done",
  floor: "Floor",
  stretch: "Stretch",
  testOfDone: "Test of done",
  whyTitle: "Why, in your words",
  forMe: "For me",
  forOthers: "For others",
  counted: "Counts",
  uncounted: "Does not count",
  unreadable: "The monthly revision could not be read. Try again.",
};
const PURPOSES = [
  ["purpose_for_me_counted", "forMe", "counted"],
  ["purpose_for_me_uncounted", "forMe", "uncounted"],
  ["purpose_for_others_counted", "forOthers", "counted"],
  ["purpose_for_others_uncounted", "forOthers", "uncounted"],
];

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
    icon: "calendar-dots",
    before: "setup",
    when: (header) => ((header?.review_due_today) || []).some((e) => e.role === "monthly_revision"), // only while a monthly review is due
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

  async function open() {
    if (view) {
      view.hidden = false;
      return;
    }
    const centreNode = (app.day?.nodes || []).find((n) => n.state === "centre");
    const chain = centreNode ? await read(`/api/chain?node=${encodeURIComponent(centreNode.node_id)}`) : { ok: false };
    if (view) return;
    if (!chain.ok || !chain.answer.centre) return app.notice.problem(WORDS.unreadable);
    const centre = chain.answer.centre;

    const region = el("section", "mr");
    region.dataset.view = "monthly-revision";
    region.setAttribute("role", "region");
    region.setAttribute("aria-labelledby", "mr-title");
    const title = el("h2", "mr-title", WORDS.title);
    title.id = "mr-title";
    const body = el("div", "mr-body");
    const nav = el("div", "mr-nav");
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
    const paint = () => {
      body.replaceChildren(whyStep(centre));
      nav.replaceChildren(finish, close);
      const heading = body.querySelector("h3");
      if (heading) {
        heading.tabIndex = -1;
        heading.focus({ preventScroll: true });
      }
    };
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
  document.addEventListener("intendora:menu-close", () => {
    if (view) view.remove();
    view = null;
  }); // one screen at a time
}
