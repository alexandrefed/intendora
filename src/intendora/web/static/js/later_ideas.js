// The ideas set aside with `Not now, later`, on the page: the words of each idea, the screen that asks what to do with one
// (L.1, three tiles), and the Undo of an idea let go once the answers are kept. The shared flow (setup.js) owns the question, the
// saving, the keys and the way on; the Keep screen (keep.js) calls `letGoRows`. Text is always written through the DOM (an idea
// is the person's own words, never markup). An idea is never put on the grid here and nothing counts the ideas.
import { read, write } from "./api.js";

const PLACE = "Place it now";
const WORDS = { gone: "Let go.", back: "Brought back, for later." };

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}

// The ideas now set aside, as a Map from the idea's item to its words; null when the service could not be read.
// They are saved from any door under the first part's own session, so that part's script is the read that holds them.
export async function ideasSetAside() {
  const out = await read("/api/setup/script?session=centre");
  if (!out.ok) return null;
  const ideas = new Map();
  for (const d of out.answer.drafts || []) {
    if (d.question === "L.0" && d.status === "parked" && /^\d+$/.test(String(d.item)) && typeof d.value === "string" && d.value.trim()) ideas.set(String(d.item), d.value);
  }
  return ideas;
}

// Sets one idea aside, in its words: the one call every `Not now, later` key sends (4.b1's names, 4.2's foundations). Resolves to the service's answer.
export function parkIdea(words) {
  return write("save_draft", { question: "L.0", scope: "centre", value: words });
}

// Which screen of this file a question uses, or null when another screen asks it.
export function shapeOf(q) {
  return q && q.id === "L.1" && Array.isArray(q.choices) ? "later" : null;
}

// SEAM (step 10b2): `Place it now` only records the choice here. The grid's Add here is what places the idea (create_node with
// `later_idea` set to the idea's key); it will take over from this function, which is called once for each tap on that tile.
function placeNow(key, words) {
  document.dispatchEvent(new CustomEvent("intendora:place-idea", { detail: { key, words } }));
}

// One idea per screen: the question line (written by setup.js), the idea's words, and the three tiles in the order of the script.
// `c`: { q, cur, held, textId, queue, flush, press, change }
export function buildLater(c) {
  const choices = c.q.choices;
  let chosen = c.held && typeof c.held.value === "string" && choices.includes(c.held.value) ? c.held.value : null;
  const node = el("div", null, { class: "lbox" });
  const words = el("p", null, { class: "lwords swords", "data-idea": c.cur.item });
  const row = el("div", null, { class: "stiles", role: "group", ...(c.textId ? { "aria-labelledby": c.textId } : {}) });
  const tiles = {};
  const paint = () => {
    for (const k of choices) tiles[k].setAttribute("aria-pressed", String(chosen === k));
  };
  for (const choice of choices) {
    const tile = el("button", choice, { type: "button", class: "stile", "aria-pressed": "false" });
    c.press(tile);
    tile.addEventListener("click", () => {
      chosen = choice;
      paint();
      c.queue(c.cur.qid, c.cur.item, { value: choice });
      c.flush();
      if (choice === PLACE) placeNow(`centre|L.0|${c.cur.item}`, words.textContent);
      c.change();
    });
    tiles[choice] = tile;
    row.append(tile);
  }
  paint();
  node.append(words, row);
  // The script read already holds the ideas (the part that asks L.1 serves them): the words are there when the screen is.
  const held = c.drafts().find((d) => d.question === "L.0" && String(d.item) === String(c.cur.item) && d.status === "parked" && typeof d.value === "string");
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  if (held && held.value.trim()) words.textContent = held.value;
  else
    ideasSetAside().then((ideas) => {
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      const text = ideas && ideas.get(String(c.cur.item));
      if (text) words.textContent = text;
    });
  const ok = () => chosen !== null;
  return { node, complete: ok, mayLeave: ok, canEnd: () => true, focus: () => row.firstChild.focus(), first: () => row.firstChild };
}

// After Keep: one `Undo` for each idea let go, each bringing back only its own idea. `letGo` is the Keep's `let_go`
// ([{key, undo: {operation, event_id}}]); `ideas` is what `ideasSetAside` read before the Keep. Returns null when none was let go.
export function letGoRows({ letGo, ideas, notice }) {
  if (!Array.isArray(letGo) || letGo.length === 0) return null;
  const box = el("div", null, { class: "llet" });
  for (const one of letGo) {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (!one || !one.undo || !one.undo.operation) continue;
    const item = String(one.key || "").split("|").pop();
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const text = (ideas && ideas.get(item)) || "";
    const line = el("div", null, { class: "lrow", "data-idea": item });
    line.append(el("p", text || WORDS.gone, { class: "swords" }));
    const undo = el("button", text ? `Undo letting go of ${text}` : "Undo", { type: "button", class: "skey low" });
    undo.addEventListener("click", async () => {
      undo.disabled = true; // one call for one tap
      const out = await write(one.undo.operation, { event_id: one.undo.event_id });
      if (!out.ok) {
        undo.disabled = false;
        return notice.problem(out.message);
      }
      line.replaceChildren(el("p", text ? `${WORDS.back} ${text}` : WORDS.back, { class: "swords", role: "status" }));
    });
    line.append(undo);
    box.append(line);
  }
  return box.children.length ? box : null;
}
