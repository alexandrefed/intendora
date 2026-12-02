import { NAMES } from "./sitting_b.js";

// The screen of question 4.10, the ring check (`Do the goals around [centre goal] still look right?`): three tiles, `Change one`, `Add one` and `Leave it`.
// The shared flow (setup.js) owns the question, the saving, the keys and the way on; this file only builds the middle of the screen and says whether it is complete.
// The answer is the script's object, never the bare word: {choice: "Add one", title, position: 1 to 8 or null}, {choice: "Leave it"},
// {choice: "Change one", item: the related goal's id, title | remove: true}. Text is always written through the DOM.
const WORDS = {
  change: "Change one",
  add: "Add one",
  leave: "Leave it",
  which: "Which goal",
  nameOf: "The goal's name",
  newName: "Its new name",
  where: "Where it goes (you can leave this open)",
  remove: "Take it off the grid",
};
const CHOICES = [WORDS.change, WORDS.add, WORDS.leave];

// Which of this file's screens a question uses, or null.
export function shapeOfRing(q) {
  return q && q.id === "4.10" ? "ring" : null;
}

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}
const blank = (v) => typeof v !== "string" || v.trim() === "";
const objectOf = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : {});

// `c`: the shared flow's context (as for sitting_c1.js), with `around()`: the goals around the centre, [{id, place, title}].
export function buildRing(_shape, c) {
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const held = objectOf(c.held && c.held.value);
  let choice = CHOICES.includes(held.choice) ? held.choice : null;
  let place = Number.isInteger(held.position) ? held.position : null;
  let item = typeof held.item === "string" ? held.item : null;
  let removing = held.remove === true;
  const around = c.around();
  const taken = new Set(around.map((g) => g.place));

  const node = el("div", null, { class: "scring" });
  const tiles = el("div", null, { class: "stiles", role: "group", "aria-label": c.filled(c.q.text) });
  const detail = el("div", null, { class: "scringdetail" });
  const field = el("input", null, { type: "text", autocomplete: "off", autocapitalize: "sentences", enterkeyhint: "done", class: "pit" });
  field.value = typeof held.title === "string" ? held.title : "";
  field.addEventListener("focus", () => field.scrollIntoView({ block: "center", behavior: "smooth" }));

  const complete = () => {
    if (choice === WORDS.leave) return true;
    if (choice === WORDS.add) return !blank(field.value);
    if (choice === WORDS.change) return item !== null && (removing || !blank(field.value));
    return false;
  };
  // the object of the script for what is on the screen, or null while it is not yet one
  const answer = () => {
    if (!complete()) return null;
    if (choice === WORDS.leave) return { choice: WORDS.leave };
    if (choice === WORDS.add) return { choice: WORDS.add, title: field.value.trim(), position: place };
    return removing ? { choice: WORDS.change, item, remove: true } : { choice: WORDS.change, item, title: field.value.trim() };
  };
  const save = (now) => {
    const value = answer();
    if (!value) return;
    c.queue(c.cur.qid, c.cur.item, { value });
    if (now) return c.flush();
  };
  const paint = () => {
    for (const t of tiles.children) t.setAttribute("aria-pressed", String(t.textContent === choice));
    detail.replaceChildren();
    if (choice === WORDS.add || choice === WORDS.change) {
      if (choice === WORDS.change) {
        const row = el("div", null, { class: "stiles", role: "group", "aria-label": WORDS.which });
        for (const g of around) {
          const t = el("button", g.title, { type: "button", class: "stile", "data-goal": g.id, "aria-pressed": String(g.id === item) });
          c.press(t);
          t.addEventListener("click", () => {
            item = g.id;
            if (!removing && blank(field.value)) field.value = g.title;
            paint();
            save(false);
            c.change();
          });
          row.append(t);
        }
        detail.append(row);
      }
      field.setAttribute("aria-label", choice === WORDS.add ? WORDS.nameOf : WORDS.newName);
      detail.append(field);
      if (choice === WORDS.add) {
        const row = el("div", null, { class: "stiles", role: "group", "aria-label": WORDS.where });
        for (const p of Object.keys(NAMES)) {
          const t = el("button", NAMES[p], { type: "button", class: "stile", "data-place": p, "aria-pressed": String(place === Number(p)) });
          if (taken.has(Number(p))) t.disabled = true;
          c.press(t);
          t.addEventListener("click", () => {
            place = place === Number(p) ? null : Number(p); // a place is optional: the same tap again takes it back
            for (const x of row.children) x.setAttribute("aria-pressed", String(place === Number(x.dataset.place)));
            save(false);
          });
          row.append(t);
        }
        detail.append(row);
      } else {
        const off = c.key(WORDS.remove, () => {
          removing = !removing;
          off.setAttribute("aria-pressed", String(removing));
          save(false);
          c.change();
        }, "tile", { "aria-pressed": String(removing) });
        detail.append(off);
      }
    }
  };
  for (const word of CHOICES) {
    const tile = el("button", word, { type: "button", class: "stile", "aria-pressed": "false" });
    c.press(tile);
    tile.addEventListener("click", async () => {
      choice = word;
      paint();
      c.change();
      if (word === WORDS.leave) {
        // `Leave it` is the whole answer, and it ends the question
        if (await save(true)) c.follow();
      } else {
        const next = detail.querySelector("input, button");
        if (next) next.focus({ preventScroll: true });
        save(false);
      }
    });
    tiles.append(tile);
  }
  field.addEventListener("input", () => {
    save(false);
    c.change();
  });
  node.append(tiles, detail);
  paint();
  return {
    node,
    complete,
    mayLeave: complete,
    canEnd: () => false,
    focus: () => (choice === WORDS.add || choice === WORDS.change ? field : tiles.querySelector("button")).focus(),
    first: () => tiles.querySelector("button"),
    // `Next` on a change or an added goal is also the end of the list (the service then asks 4.3 of each goal added); `Leave it` ended the question itself
    beforeNext: async () => {
      if (!complete()) return false;
      if (choice === WORDS.leave) return true;
      c.queue(c.cur.qid, "end", { that_is_all: true });
      return c.flush();
    },
  };
}
