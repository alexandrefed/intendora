// Traceability: one screen that lists by name what is in the way. What blocks a Milestone, the links that have no reason (a reason answered `Not yet known`
// included), the reasons carried from an earlier place or suggested for the person, and what was done today that traces to no goal. Today only;
// it grades nothing and shows no figure. Each item is one low key that opens that node in the grid at its position. It reads; it writes nothing.
import { read } from "/static/js/api.js";
import { registerMenuRow } from "/static/js/menu.js";
import { press } from "/static/js/panel.js";
import { paintSquare, readTheme, plainIcon } from "/static/js/square.js";

const WORDS = {
  title: "Traceability",
  today: "Today only. Nothing here is compared with another day.",
  blocks: "What blocks a Milestone",
  noReason: "Links with no reason",
  carried: "Reasons carried from an earlier place",
  suggested: "Reasons suggested by an agent or by Intendora",
  doneNoGoal: "Done today that trace to no pillar",
  nothing: "Nothing here.",
  waitingOn: "Waiting on",
  unknown: "Reason: Not yet known",
  unwritten: "No reason written",
  noParent: "Nothing above it in the grid",
  unreadable: "Traceability could not be read. Try again.",
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
};

export function mount(app) {
  registerMenuRow({ id: "traceability", label: WORDS.title, icon: "tree-structure", before: "proposals" }); // the menu order: Deep dive, Traceability, Proposals, Awaiting
  let screen = null; // the screen on show
  let away = null; // what it stands in place of
  let opening = false;

  const leave = () => {
    if (!screen) return;
    screen.replaceWith(away);
    screen = null;
    away = null;
    const menu = document.getElementById("menu-button");
    if (menu) menu.focus({ preventScroll: true });
  };

  const openInGrid = (id) => {
    leave();
    app.main.views.openHolding(id, null);
  };

  async function open() {
    if (screen || opening) return;
    const shown = document.getElementById("setup") || app.trail[app.trail.length - 1].el;
    if (!shown?.isConnected) return;
    opening = true;
    const out = await read("/api/traceability");
    opening = false;
    if (!out.ok || !out.answer?.lists) return app.notice.problem(WORDS.unreadable);
    if (screen || !shown.isConnected) return;
    away = shown;
    const lists = out.answer.lists;
    const titles = out.answer.titles || {};
    const name = (id) => titles[id] || id;

    const root = el("section", "scard trace");
    root.dataset.view = "traceability";
    root.setAttribute("aria-labelledby", "trace-title");
    const heading = el("h2", "pltitle", WORDS.title);
    heading.id = "trace-title";
    heading.tabIndex = -1;
    root.append(heading, el("p", "trace-cap", WORDS.today));

    // an item is one key: the name, and what it is about, opening the node in the grid
    const item = (id, ...lines) => {
      const key = el("button", "skey low trace-item");
      key.type = "button";
      key.dataset.open = id;
      // a small relief square of the item's kind and colour stands at its left, so a Milestone is told from a Habit at a glance
      const node = app.main.grid?.nodeOf?.(id);
      if (node) {
        const box = el("span", "trace-sqbox");
        const sq = el("span", "sq");
        paintSquare(sq, node, readTheme(), node.state === "centre", true);
        plainIcon(sq);
        box.append(sq);
        key.append(box);
      }
      const words = el("span", "trace-words");
      words.append(el("span", "trace-name", name(id)));
      for (const line of lines) words.append(el("span", "trace-line", line));
      key.append(words);
      key.addEventListener("click", () => openInGrid(id));
      press(key);
      return key;
    };
    const section = (list, heading_, items) => {
      const box = el("section", "trace-list");
      box.dataset.list = list;
      box.append(el("h3", "trace-sub", heading_));
      if (items.length) box.append(...items);
      else box.append(el("p", "trace-cap", WORDS.nothing));
      root.append(box);
    };

    section(
      "blocks-milestone",
      WORDS.blocks,
      (lists.blocking_milestones || []).map((b) => item(b.milestone, `${WORDS.waitingOn} ${(b.blocked_by || []).map(name).join(", ")}`)),
    );
    section("no-reason", WORDS.noReason, [
      ...(lists.links_with_no_reason || []).map((l) => item(l.from, `to ${name(l.to)}`, WORDS.unwritten)),
      ...(lists.links_not_yet_known || []).map((l) => item(l.from, `to ${name(l.to)}`, WORDS.unknown)),
    ]);
    section("carried", WORDS.carried, (lists.links_with_carried_reason || []).map((l) => item(l.from, `to ${name(l.to)}`)));
    section("suggested", WORDS.suggested, (lists.links_with_suggested_reason || []).map((l) => item(l.from, `to ${name(l.to)}`)));
    section("done-no-goal", WORDS.doneNoGoal, (lists.done_today_tracing_to_no_goal || []).map((d) => item(d.node_id, WORDS.noParent)));

    const keys = el("div", "skeys");
    const back = el("button", "skey low", "Back");
    back.type = "button";
    back.dataset.action = "back";
    back.addEventListener("click", leave);
    press(back);
    keys.append(back);
    root.append(keys);
    away.replaceWith(root);
    screen = root;
    heading.focus({ preventScroll: true });
  }

  document.addEventListener("intendora:menu", (e) => e.detail.item === "traceability" && open());
  document.addEventListener("intendora:menu-close", leave); // one screen at a time
}
