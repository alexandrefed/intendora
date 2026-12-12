// A Goal's colour and icon, chosen from its panel. The panel's `Colour and icon` key swaps the panel's rows for one picker: the eight goal
// colours, a `default` key that clears the Goal's own colour, and the goal icons (never the nine type icons), one of them marked as
// suggested from the title. One press is ONE `edit_node` (`colour`, or `icon`); Cancel and Escape write nothing. The answer's patch repaints
// every square of the Goal, in the 3x3 and in the overview.
import { ICONS } from "/static/js/icons.js";
import { drawingIcon } from "/static/js/square.js";
import { press } from "/static/js/panel.js";
import { sendPhoto } from "/static/js/photo_upload.js";
import { suggestIcon } from "/static/js/suggest_icon.js";

const WORDS = {
  key: "Colour and icon",
  cancel: "Cancel",
  colours: "Colour",
  icons: "Icon",
  default: "Goal default colour",
  suggested: "suggested",
  photo: "Use a photo",
  photoHead: "Photo",
};
const SWATCHES = ["#7A1E64", "#1E4F75", "#0E7C6B", "#B5442C", "#6B4FA3", "#2F6E3A", "#A8326E", "#33506B"];
const TYPE_ICONS = new Set(["repeat", "arrow-fat-line-right", "list-numbers", "flag-pennant", "target", "moon", "plus", "hourglass-medium", "check"]);
const GOAL_ICONS = Object.keys(ICONS).filter((name) => !TYPE_ICONS.has(name));

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};
const nameOf = (icon) => icon.replace(/-/g, " ");

export async function mount(app) {
  const versionOf = (nodeId) => {
    for (let i = app.trail.length - 1; i >= 0; i--) {
      const n = app.trail[i].grid.nodeOf(nodeId);
      if (n) return n.seq;
    }
    return undefined;
  };

  app.decorate("panel", (content, node) => {
    if (node.type !== "goal") return;
    const rows = content.querySelector(".rows");
    if (!rows) return;
    const key = el("button", "row");
    key.type = "button";
    key.dataset.action = "colour_icon";
    key.append(el("span", "", WORDS.key));
    press(key);
    rows.insertBefore(key, rows.querySelector('[data-action="why"]')); // Why and History stay the last two keys
    key.addEventListener("click", () => openPicker(content, node));
  });

  function openPicker(content, node) {
    // The picker is a sub-sheet: it takes the panel's place, with the Goal's own head, and `Back` (or Cancel, or Esc) puts the panel back.
    const root = el("div", "panel");
    const head = content.querySelector(".who")?.cloneNode(true);
    const heading = head?.querySelector("h3");
    if (heading) heading.id = "cip-title";
    const problem = el("p", "panel-problem");
    problem.dataset.panelProblem = "";
    problem.setAttribute("role", "status");
    problem.hidden = true;
    root.append(...(head ? [head] : []), problem);
    const own = /^#[0-9a-fA-F]{6}$/.test(node.goal_colour || "") ? node.goal_colour.toUpperCase() : null;
    const suggested = suggestIcon(node.title);
    let sending = false;

    const picker = el("div", "cip");
    picker.dataset.picker = "colour-icon";

    const choose = (button, selected) => {
      button.setAttribute("aria-pressed", selected ? "true" : "false");
      return button;
    };

    const colourBox = el("div", "cip-colours");
    const colours = [...SWATCHES, "default"];
    for (const colour of colours) {
      const b = el("button", "cip-key cip-swatch");
      b.type = "button";
      b.dataset.colour = colour;
      if (colour === "default") {
        b.classList.add("cip-default");
        b.textContent = "Default";
        b.setAttribute("aria-label", WORDS.default);
        choose(b, own === null);
      } else {
        b.style.setProperty("--swatch", colour);
        b.setAttribute("aria-label", `Colour ${colour}`);
        choose(b, own === colour);
      }
      b.addEventListener("click", () => send({ colour: colour === "default" ? null : colour }));
      colourBox.append(b);
    }

    const iconBox = el("div", "cip-icons");
    const current = ICONS[node.icon] && !TYPE_ICONS.has(node.icon) ? node.icon : null;
    for (const name of GOAL_ICONS) {
      const b = el("button", "cip-key cip-icon");
      b.type = "button";
      b.dataset.icon = name;
      const isSuggested = name === suggested;
      if (isSuggested) b.dataset.suggested = "true";
      b.setAttribute("aria-label", isSuggested ? `${nameOf(name)}, ${WORDS.suggested}` : nameOf(name));
      b.innerHTML = drawingIcon(name); // the style in use: bold, or the duotone weight of the same icon
      choose(b, current === name);
      b.addEventListener("click", () => send({ icon: name }));
      iconBox.append(b);
    }

    const cancel = el("button", "low cip-cancel", WORDS.cancel);
    cancel.type = "button";
    cancel.dataset.action = "cancel_colour_icon";
    cancel.addEventListener("click", close);

    const photoKey = el("button", "cip-key cip-photo", WORDS.photo);
    photoKey.type = "button";
    photoKey.dataset.action = "use_photo";
    const photoInput = el("input", "cip-photo-input");
    photoInput.type = "file";
    photoInput.accept = "image/jpeg,image/png";
    photoInput.tabIndex = -1;
    photoInput.setAttribute("aria-hidden", "true");
    photoKey.addEventListener("click", () => photoInput.click());
    photoInput.addEventListener("change", async () => {
      const file = photoInput.files?.[0];
      photoInput.value = "";
      if (file) await sendOne(file);
    });

    const label = (text) => el("h4", "cip-head", text);
    picker.append(label(WORDS.colours), colourBox, label(WORDS.icons), iconBox, label(WORDS.photoHead), photoKey, photoInput, cancel);
    root.append(picker);
    app.sheet.sub(root, { labelledby: heading ? "cip-title" : undefined, snap: "full" });

    function close() {
      app.sheet.back();
    }

    async function send(fields) {
      if (sending) return;
      sending = true;
      const ctx = app.trail[app.trail.length - 1];
      const out = await app.write("edit_node", { node_id: node.node_id, version: versionOf(node.node_id) ?? node.seq, fields }, ctx.centre);
      sending = false;
      finish(ctx, out);
    }

    async function sendOne(file) {
      if (sending) return;
      sending = true;
      const ctx = app.trail[app.trail.length - 1];
      const out = await sendPhoto(node.node_id, file);
      sending = false;
      finish(ctx, out);
    }

    function finish(ctx, out) {
      if (!out.ok) {
        if (problem) {
          problem.textContent = out.message || "";
          problem.hidden = !out.message;
        }
        return;
      }
      app.sheet.close();
      app.applyPatch(ctx, out.answer.patch);
    }
  }
}
