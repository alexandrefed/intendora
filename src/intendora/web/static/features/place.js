// Placing, moving and retiring things on the grid (Story 9.2). An empty square of an opened block says `Add here` and its panel
// offers it; a placed square's panel offers `Move`, `Retire` and `Archive`; a full Goal offers `Add here` itself, a Goal with a free
// position offers the node that waits for it, and a parked related Goal offers `Make live`. Every key is one write through
// app.write; the answer's patch repaints only the squares it lists.
import { read } from "/static/js/api.js";
import { decoratePanel, press } from "/static/js/panel.js";

const WORDS = {
  add: "Add here",
  empty: "Empty position",
  move: "Move",
  retire: "Retire",
  archive: "Archive",
  makeLive: "Make live",
  keepIt: "Keep it",
  parkOne: "Park one",
  swap: "Swap",
  type: "Type",
  title: "Title",
  addKey: "Add",
  testOfDone: "Test of done",
  targetDate: "Target date (YYYY-MM-DD)",
  result: "Result",
  minimum: "What is the smallest version that still counts on a bad day?",
  needMinimum: "Say the smallest version that still counts before you add a habit.",
  which: "Which goal does this serve?",
  needReason: "Say how this helps before you add it.",
  needGoal: "Choose which goal this serves first.",
  used: "This position is already used under this Goal. Choose another position.",
  ninth: "Some of these belong under a new middle Goal.",
  group: "Group some under a new middle Goal",
  wait: "Keep it off the grid until a position frees",
  swapIt: "Swap it with one already placed",
  hint: "Tap an empty square to move it there.",
};
const TYPES = ["Step", "Habit", "Quest", "Milestone", "Goal"];
const FIELDS = {
  Goal: [["test_of_done", WORDS.testOfDone, true]],
  Milestone: [
    ["test_of_done", WORDS.testOfDone, true],
    ["target_date", WORDS.targetDate, false],
  ],
  Quest: [["result", WORDS.result, false]],
  Habit: [["minimum", WORDS.minimum, false, true]], // the fourth entry: the server refuses a Habit without it, so the form asks first
};
const FULL_RULE = "the_eight_positions_are_full";
// The eight positions run clockwise from the block's top left: (row, column) from that corner.
const CLOCKWISE = { 1: [0, 0], 2: [0, 1], 3: [0, 2], 4: [1, 2], 5: [2, 2], 6: [2, 1], 7: [2, 0], 8: [1, 0] };
const POSITION_AT = Object.fromEntries(Object.entries(CLOCKWISE).map(([p, [r, c]]) => [`${r},${c}`, Number(p)]));

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

const parse = (cell) => cell.split("-").map(Number);
const origin = (cell) => {
  const [r, c] = parse(cell);
  return [3 * Math.floor((r - 1) / 3) + 1, 3 * Math.floor((c - 1) / 3) + 1];
};
const centreCellOf = (cell) => {
  const [r0, c0] = origin(cell);
  return `${r0 + 1}-${c0 + 1}`;
};
const isCentre = (cell) => centreCellOf(cell) === cell;
const positionOf = (cell) => {
  const [r, c] = parse(cell);
  const [r0, c0] = origin(cell);
  return POSITION_AT[`${r - r0},${c - c0}`] || null;
};
const cellAt = (centre, position) => {
  const [r0, c0] = origin(centre);
  const [dr, dc] = CLOCKWISE[position];
  return `${r0 + dr}-${c0 + dc}`;
};

export async function mount(app) {
  const lastCtx = () => app.trail[app.trail.length - 1];
  let last = null; // the square the person touched last: where a panel's rows get their context
  let moving = null; // {node_id, parent_id, ctx, from, hint}
  let titleId = 0;

  const nodeAt = (ctx, cell) => {
    const found = ctx.grid.cells.find((c) => c.cell === cell);
    return found ? found.node_id : null;
  };
  // The block around the Goal (or other node) at `centre`: who holds each of the eight positions.
  const blockAround = (ctx, centre) => {
    const held = {};
    const free = [];
    for (let p = 1; p <= 8; p++) {
      const id = nodeAt(ctx, cellAt(centre, p));
      held[p] = id;
      if (!id) free.push(p);
    }
    return { goalId: nodeAt(ctx, centre), held, free };
  };
  const titleOf = (ctx, id) => {
    const n = ctx.grid.nodeOf(id);
    return n ? n.title : id;
  };

  // ---------------------------------------------------------------- one write, and what its answer paints
  const apply = (ctx, patch) => {
    app.applyPatch(ctx, patch);
    const cells = patch.cells || [];
    if (cells.length) {
      ctx.grid.apply({ nodes: [], cells }, true);
      ctx.views.applyCells(cells);
    }
  };
  const send = async (ctx, operation, body) => {
    const out = await app.write(operation, body, ctx.centre);
    if (out.ok) apply(ctx, out.answer.patch);
    return out;
  };
  const recorded = (ctx, out) => {
    const first = (out.answer.events || [])[0];
    if (!first) return;
    app.notice.recorded(async () => {
      const back = await app.write("reverse_event", { event_id: first.id }, ctx.centre);
      if (!back.ok) return app.notice.problem(back.message);
      apply(ctx, back.answer.patch);
    });
  };

  // ---------------------------------------------------------------- the pieces of a panel
  const heading = (title, sub) => {
    const who = el("div", "who");
    const words = el("div");
    const h = el("h3", "", title);
    h.id = `place-title-${++titleId}`;
    words.append(h);
    if (sub) words.append(el("p", "", sub));
    who.append(words);
    return { who, id: h.id };
  };
  const row = (text, onClick) => {
    const btn = el("button", "row");
    btn.type = "button";
    btn.append(el("span", "", text));
    press(btn);
    btn.addEventListener("click", onClick);
    return btn;
  };
  const alertLine = () => {
    const p = el("p", "place-alert");
    p.setAttribute("role", "alert");
    p.hidden = true;
    return {
      node: p,
      say(text) {
        p.textContent = text;
        p.hidden = !text;
      },
    };
  };
  const show = (content, labelledby, from, extra = {}) => {
    content.dataset.snap = "full";
    app.sheet.open(content, { labelledby, from, ...extra });
  };

  // ---------------------------------------------------------------- Add here: the form
  // `parent` is {id, title, position, ctx}; for an idea set aside it is null until the person names the Goal it serves.
  function openForm({ ctx, parent, from, idea }) {
    const root = el("div", "panel place-form");
    const head = heading(WORDS.add, parent ? parent.title : "");
    root.append(head.who);
    const state = { type: "Step", parent, values: {} };
    let sending = false;

    // Which goal does this serve? (only for an idea set aside)
    const goalBox = el("div", "place-row");
    const reasonBox = el("div", "place-row");
    const reasonLabel = el("label");
    const reason = el("textarea", "pit");
    reason.id = `place-reason-${titleId}`;
    reason.rows = 3;
    reasonLabel.htmlFor = reason.id;
    reasonBox.append(reasonLabel, reason);
    const setParent = (next) => {
      state.parent = next;
      reasonLabel.textContent = `How does this help ${next.title}?`;
      reasonBox.hidden = false;
    };
    if (idea) {
      goalBox.append(el("p", "place-ask", WORDS.which));
      const tiles = el("div", "stiles");
      tiles.setAttribute("role", "group");
      tiles.setAttribute("aria-label", WORDS.which);
      for (const goal of relatedGoals(ctx)) {
        const tile = el("button", "stile", goal.title);
        tile.type = "button";
        tile.setAttribute("aria-pressed", "false");
        press(tile);
        tile.addEventListener("click", () => {
          for (const t of tiles.children) t.setAttribute("aria-pressed", String(t === tile));
          setParent(goal);
        });
        tiles.append(tile);
      }
      goalBox.append(tiles);
      root.append(goalBox);
      reasonBox.hidden = true;
    } else {
      setParent(parent);
    }

    // The type
    const typeBox = el("div", "place-row");
    const tiles = el("div", "stiles");
    tiles.setAttribute("role", "group");
    tiles.setAttribute("aria-label", WORDS.type);
    const extras = el("div", "place-extra");
    const paintExtras = () => {
      extras.replaceChildren();
      for (const [name, label, long, needed] of FIELDS[state.type] || []) {
        const wrap = el("div", "place-row");
        const lab = el("label", "", label);
        const input = long ? el("textarea", "pit") : el("input", "pit");
        if (!long) {
          input.type = "text";
          input.setAttribute("enterkeyhint", "next");
        } else input.rows = 3;
        input.id = `place-${name}-${titleId}`;
        if (needed) input.required = true;
        lab.htmlFor = input.id;
        input.value = state.values[name] || "";
        input.addEventListener("input", () => {
          state.values[name] = input.value;
        });
        wrap.append(lab, input);
        extras.append(wrap);
      }
    };
    for (const word of TYPES) {
      const tile = el("button", "stile", word);
      tile.type = "button";
      tile.setAttribute("aria-pressed", String(word === state.type));
      press(tile);
      tile.addEventListener("click", () => {
        state.type = word;
        for (const t of tiles.children) t.setAttribute("aria-pressed", String(t === tile));
        paintExtras();
      });
      tiles.append(tile);
    }
    typeBox.append(tiles);
    root.append(typeBox);

    // The title
    const titleBox = el("div", "place-row");
    const titleLabel = el("label", "", WORDS.title);
    const title = el("input", "pit");
    title.type = "text";
    title.id = `place-name-${titleId}`;
    title.setAttribute("enterkeyhint", "next");
    title.value = idea ? idea.words : "";
    titleLabel.htmlFor = title.id;
    titleBox.append(titleLabel, title);
    root.append(titleBox, extras, reasonBox);
    paintExtras();

    const say = alertLine();
    const keys = el("div", "skeys");
    const choices = el("div", "place-choices");
    const add = el("button", "skey primary", WORDS.addKey);
    add.type = "button";
    press(add);
    keys.append(add);
    root.append(say.node, choices, keys);

    const body = (extra) => {
      const fields = {};
      for (const [name] of FIELDS[state.type] || []) {
        const text = (state.values[name] || "").trim();
        if (text) fields[name] = text;
      }
      const out = {
        type: state.type,
        title: title.value.trim(),
        parent_id: state.parent.id,
        reason: reason.value.trim(),
        ...extra,
      };
      if (Object.keys(fields).length) out.fields = fields;
      if (idea) out.later_idea = idea.key;
      return out;
    };
    const finish = (out) => {
      app.sheet.close();
      return out;
    };
    // The tapped position, or the first free one of the Goal's block; null when none is free (the server then says the eight are full).
    const position = () => {
      if (state.parent.position !== undefined && state.parent.position !== null) return state.parent.position;
      const centre = ctx.grid.cells.find((c) => c.node_id === state.parent.id && isCentre(c.cell));
      return (centre && blockAround(ctx, centre.cell).free[0]) || null;
    };

    const ninthChoices = (offered) => {
      choices.replaceChildren();
      const group = el("button", "skey low", WORDS.group);
      const wait = el("button", "skey low", WORDS.wait);
      const swap = el("button", "skey low", WORDS.swapIt);
      for (const [name, b] of [["group", group], ["wait", wait], ["swap", swap]]) {
        if (offered[name] === undefined) continue; // the refusal names the choices it offers
        b.type = "button";
        press(b);
        choices.append(b);
      }
      group.addEventListener("click", () => {
        document.dispatchEvent(new CustomEvent("intendora:group-middle", { detail: { parent_id: state.parent.id } }));
      });
      wait.addEventListener("click", async () => {
        if (sending) return;
        sending = true;
        const out = await send(ctx, "create_node", body({ waiting: true }));
        sending = false;
        if (!out.ok) return say.say(out.message);
        finish(out);
      });
      swap.addEventListener("click", () => swapChoices());
    };
    const swapChoices = () => {
      choices.replaceChildren();
      const centre = ctx.grid.cells.find((c) => c.node_id === state.parent.id && isCentre(c.cell));
      const around = centre ? blockAround(ctx, centre.cell) : { held: {} };
      for (const [p, id] of Object.entries(around.held)) {
        if (!id) continue;
        const b = el("button", "skey low", titleOf(ctx, id));
        b.type = "button";
        press(b);
        b.addEventListener("click", () => swapWith(Number(p)));
        choices.append(b);
      }
    };
    // The new node takes the position of one already placed, which waits: one create_node, one event.
    const swapWith = async (at) => {
      if (sending) return;
      sending = true;
      say.say("");
      const out = await send(ctx, "create_node", body({ position: at, swap: true }));
      sending = false;
      if (!out.ok) return say.say(out.message);
      finish(out);
    };

    add.addEventListener("click", async () => {
      if (sending) return;
      say.say("");
      if (!state.parent) return say.say(WORDS.needGoal);
      for (const [name, , , needed] of FIELDS[state.type] || []) {
        if (needed && !(state.values[name] || "").trim()) return say.say(WORDS.needMinimum);
      }
      if (!reason.value.trim()) return say.say(WORDS.needReason);
      sending = true;
      const where = position();
      const out = await send(ctx, "create_node", body(where !== null ? { position: where } : {}));
      sending = false;
      if (!out.ok) {
        say.say(out.message);
        if (out.rule === FULL_RULE) ninthChoices(out.detail || {});
        return;
      }
      finish(out);
    });

    show(root, head.id, from);
  }

  // The live related Goals: the Goals at the centre of the eight other blocks that are not parked.
  function relatedGoals(ctx) {
    const out = [];
    for (const c of ctx.grid.cells) {
      if (!c.node_id || c.cell === "5-5" || !isCentre(c.cell)) continue;
      const n = ctx.grid.nodeOf(c.node_id);
      if (n && n.type === "goal" && n.state !== "parked") out.push({ id: n.node_id, title: n.title });
    }
    return out;
  }

  // ---------------------------------------------------------------- the panel of an empty position
  function openEmpty(tile, byKeyboard) {
    const ctx = lastCtx();
    const cell = tile.dataset.cell;
    const around = blockAround(ctx, centreCellOf(cell));
    if (!around.goalId || isCentre(cell)) return;
    const parent = { id: around.goalId, title: titleOf(ctx, around.goalId), position: positionOf(cell) };
    const root = el("div", "panel");
    const head = heading(WORDS.empty, parent.title);
    const rows = el("div", "rows");
    rows.append(row(WORDS.add, () => openForm({ ctx, parent, from: tile })));
    root.append(head.who, rows);
    document.dispatchEvent(new CustomEvent("intendora:empty-square", { detail: { panel: root, rows, parent_id: parent.id, position: parent.position } }));
    show(root, head.id, tile, { focusInside: byKeyboard });
  }

  // ---------------------------------------------------------------- Move, Retire, Archive, Make live, Place
  const clearMoving = () => {
    if (!moving) return;
    if (moving.hint) moving.hint.remove();
    moving = null;
  };

  function startMove(ctx, node, parentId, tile) {
    app.sheet.close();
    const hint = el("p", "move-hint", WORDS.hint);
    hint.setAttribute("role", "status");
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const moves = tile.closest(".blockwrap") && tile.closest(".blockwrap").querySelector(".moves");
    if (moves) moves.after(hint);
    moving = { node_id: node.node_id, parent_id: parentId, ctx, from: tile.dataset.cell, hint };
  }

  async function retire(ctx, node, parentId, links, say) {
    const got = await links;
    if (!got.ok) return say.say(got.message);
    const live = got.answer.links.find((l) => l.type === "SUPPORTS" && l.from === node.node_id && l.to === parentId && !l.ended_at);
    if (!live) return say.say(WORDS.used);
    const out = await send(ctx, "retire_link", { link_id: live.id });
    if (!out.ok) return say.say(out.message);
    app.sheet.close();
    recorded(ctx, out);
  }

  async function archive(ctx, node, say) {
    const out = await send(ctx, "archive_node", { node_id: node.node_id });
    if (!out.ok) return say.say(out.message);
    app.sheet.close();
    recorded(ctx, out);
  }

  function parkPicker(ctx) {
    const root = el("div", "panel");
    const head = heading(WORDS.parkOne);
    const rows = el("div", "rows");
    for (const goal of relatedGoals(ctx)) {
      rows.append(
        row(goal.title, async () => {
          const out = await send(ctx, "set_live", { node_id: goal.id, live: false });
          if (!out.ok) return app.notice.problem(out.message);
          app.sheet.close();
          recorded(ctx, out);
        }),
      );
    }
    root.append(head.who, rows);
    show(root, head.id, null);
  }

  async function makeLive(ctx, node, say) {
    const out = await send(ctx, "set_live", { node_id: node.node_id, live: true });
    if (!out.ok) return say.say(out.message);
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const sentence = out.answer.result && out.answer.result.message;
    if (!sentence) {
      app.sheet.close();
      return recorded(ctx, out);
    }
    const root = el("div", "panel");
    const head = heading(node.title, sentence);
    const rows = el("div", "rows");
    rows.append(row(WORDS.keepIt, () => app.sheet.close()), row(WORDS.parkOne, () => parkPicker(ctx)));
    root.append(head.who, rows);
    show(root, head.id, null);
  }

  async function placeWaiting(ctx, waitingId, parentId, centre, say) {
    const free = blockAround(ctx, centre).free[0];
    if (!free) return say.say(WORDS.used);
    const out = await send(ctx, "place_waiting", { node_id: waitingId, parent_id: parentId, position: free });
    if (!out.ok) return say.say(out.message);
    app.sheet.close();
    recorded(ctx, out);
  }

  // The rows a feature adds to a square's panel, from where the person touched.
  decoratePanel((panel, node) => {
    const touched = last;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (!touched || !touched.el.isConnected || touched.el.dataset.node !== node.node_id) return;
    const ctx = lastCtx();
    const rows = panel.querySelector(".rows");
    if (!rows) return;
    const say = alertLine();
    const cell = touched.cell;
    if (touched.inBlock && !isCentre(cell)) {
      const parentId = nodeAt(ctx, centreCellOf(cell));
      if (!parentId) return;
      panel.append(say.node);
      panel.dataset.snap = "full"; // the rows below are tapped at once: the panel opens at its whole height
      // The link to retire is read as the panel is built, so the key sends its write the moment it is pressed.
      const links = read(`/api/node/${encodeURIComponent(node.node_id)}`);
      rows.append(
        row(WORDS.move, () => startMove(ctx, node, parentId, touched.el)),
        row(WORDS.retire, () => retire(ctx, node, parentId, links, say)),
        row(WORDS.archive, () => archive(ctx, node, say)),
      );
      return;
    }
    if (touched.inBlock) return;
    if (isCentre(cell)) {
      const around = blockAround(ctx, cell);
      if (around.goalId === node.node_id) {
        if (!around.free.length) {
          panel.dataset.snap = "full";
          rows.append(row(WORDS.add, () => openForm({ ctx, parent: { id: node.node_id, title: node.title, position: null }, from: touched.el })));
        } else {
          panel.dataset.snap = "full"; // a waiting node's Place row arrives after the panel is open and is tapped at once
          read(`/api/node/${encodeURIComponent(node.node_id)}`).then((got) => {
            if (!got.ok || !panel.isConnected) return;
            for (const id of got.answer.waiting || []) {
              // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
              const name = (got.answer.titles || {})[id] || id;
              rows.append(row(`Place ${name} here`, () => placeWaiting(ctx, id, node.node_id, cell, say)));
            }
            if (rows.querySelector(":scope > .row:last-child") && (got.answer.waiting || []).length) panel.append(say.node);
          });
        }
      }
    }
    // A parked related Goal (a position of the main Goal's block, or the centre of its own block) is made live here.
    const related = centreCellOf(cell) === "5-5" ? cell !== "5-5" : isCentre(cell) && cell !== "5-5";
    if (ctx.centre === null && related && node.type === "goal" && node.state === "parked") {
      panel.dataset.snap = "full";
      panel.append(say.node);
      rows.append(row(WORDS.makeLive, () => makeLive(ctx, node, say)));
    }
  });

  // ---------------------------------------------------------------- a tap while a node is being moved
  function onMoveClick(e, tile) {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const here = tile && tile.closest('[data-view="block"]') ? tile : null;
    if (!here || here.dataset.cell === moving.from || isCentre(here.dataset.cell)) {
      const wasSource = here && here.dataset.cell === moving.from;
      clearMoving();
      if (wasSource) {
        e.stopPropagation();
        e.preventDefault();
      }
      return;
    }
    e.stopPropagation();
    e.preventDefault();
    const { ctx, node_id: nodeId, parent_id: parentId } = moving;
    const cell = here.dataset.cell;
    const other = here.dataset.node;
    clearMoving();
    if (!other) {
      send(ctx, "move_position", { node_id: nodeId, parent_id: parentId, position: positionOf(cell) }).then((out) => {
        if (!out.ok) return app.notice.problem(out.message);
        recorded(ctx, out);
      });
      return;
    }
    const root = el("div", "panel");
    const head = heading(titleOf(ctx, nodeId), WORDS.used);
    const rows = el("div", "rows");
    const say = alertLine();
    rows.append(
      row(WORDS.swap, async () => {
        const out = await send(ctx, "swap_positions", { node_id: nodeId, other_id: other, parent_id: parentId });
        if (!out.ok) return say.say(out.message);
        app.sheet.close();
      }),
    );
    root.append(head.who, rows, say.node);
    show(root, head.id, here);
  }

  // ---------------------------------------------------------------- what the person touches
  document.addEventListener(
    "click",
    (e) => {
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      const tile = e.target.closest && e.target.closest('[role="gridcell"][data-cell]');
      if (tile) last = { el: tile, cell: tile.dataset.cell, inBlock: !!tile.closest('[data-view="block"]') };
      if (moving) return onMoveClick(e, tile);
      if (tile && last.inBlock && !tile.dataset.node && !e.target.closest("button")) openEmpty(tile, false);
    },
    true,
  );
  document.addEventListener(
    "keydown",
    (e) => {
      if (e.key === "Escape") return clearMoving();
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      const tile = e.target.closest && e.target.closest('[role="gridcell"][data-cell]');
      if (!tile || e.target !== tile) return;
      last = { el: tile, cell: tile.dataset.cell, inBlock: !!tile.closest('[data-view="block"]') };
      if ((e.key === "Enter" || e.key === " ") && last.inBlock && !tile.dataset.node && !moving) {
        e.preventDefault();
        openEmpty(tile, true);
      }
    },
    true,
  );

  // An idea set aside, placed now: the later-ideas page announces it; the same form opens with its words.
  document.addEventListener("intendora:place-idea", (e) => {
    const d = e.detail || {};
    openForm({ ctx: app.main, parent: null, from: null, idea: { key: d.key, words: d.words || "" } });
  });
}
