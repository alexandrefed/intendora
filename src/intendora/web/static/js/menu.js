// The main menu: one native `Menu` button in the top bar and the list it opens, following the WAI-ARIA menu button pattern.
// Only the rows whose screens exist are listed, in the product's order. On a phone the list opens under the top bar; on a
// desktop it sits in the right column that the page reserves for the panel, so opening it moves no square. It sends no request:
// the counts come from the day's header and from each write's patch.
import { ICONS, VIEWBOX } from "./icons.js";
import { press } from "./panel.js";

// Phosphor Icons, bold weight, from @phosphor-icons/core 2.1.1 (MIT; the licence is at the head of icons.js). The menu's own three.
const MENU_ICONS = {
  'list': '<path d="M228,128a12,12,0,0,1-12,12H40a12,12,0,0,1,0-24H216A12,12,0,0,1,228,128ZM40,76H216a12,12,0,0,0,0-24H40a12,12,0,0,0,0,24ZM216,180H40a12,12,0,0,0,0,24H216a12,12,0,0,0,0-24Z"/>',
  'gear-six': '<path d="M128,76a52,52,0,1,0,52,52A52.06,52.06,0,0,0,128,76Zm0,80a28,28,0,1,1,28-28A28,28,0,0,1,128,156Zm113.86-49.57A12,12,0,0,0,236,98.34L208.21,82.49l-.11-31.31a12,12,0,0,0-4.25-9.12,116,116,0,0,0-38-21.41,12,12,0,0,0-9.68.89L128,37.27,99.83,21.53a12,12,0,0,0-9.7-.9,116.06,116.06,0,0,0-38,21.47,12,12,0,0,0-4.24,9.1l-.14,31.34L20,98.35a12,12,0,0,0-5.85,8.11,110.7,110.7,0,0,0,0,43.11A12,12,0,0,0,20,157.66l27.82,15.85.11,31.31a12,12,0,0,0,4.25,9.12,116,116,0,0,0,38,21.41,12,12,0,0,0,9.68-.89L128,218.73l28.14,15.74a12,12,0,0,0,9.7.9,116.06,116.06,0,0,0,38-21.47,12,12,0,0,0,4.24-9.1l.14-31.34,27.81-15.81a12,12,0,0,0,5.85-8.11A110.7,110.7,0,0,0,241.86,106.43Zm-22.63,33.18-26.88,15.28a11.94,11.94,0,0,0-4.55,4.59c-.54,1-1.11,1.93-1.7,2.88a12,12,0,0,0-1.83,6.31L184.13,199a91.83,91.83,0,0,1-21.07,11.87l-27.15-15.19a12,12,0,0,0-5.86-1.53h-.29c-1.14,0-2.3,0-3.44,0a12.08,12.08,0,0,0-6.14,1.51L93,210.82A92.27,92.27,0,0,1,71.88,199l-.11-30.24a12,12,0,0,0-1.83-6.32c-.58-.94-1.16-1.91-1.7-2.88A11.92,11.92,0,0,0,63.7,155L36.8,139.63a86.53,86.53,0,0,1,0-23.24l26.88-15.28a12,12,0,0,0,4.55-4.58c.54-1,1.11-1.94,1.7-2.89a12,12,0,0,0,1.83-6.31L71.87,57A91.83,91.83,0,0,1,92.94,45.17l27.15,15.19a11.92,11.92,0,0,0,6.15,1.52c1.14,0,2.3,0,3.44,0a12.08,12.08,0,0,0,6.14-1.51L163,45.18A92.27,92.27,0,0,1,184.12,57l.11,30.24a12,12,0,0,0,1.83,6.32c.58.94,1.16,1.91,1.7,2.88A11.92,11.92,0,0,0,192.3,101l26.9,15.33A86.53,86.53,0,0,1,219.23,139.61Z"/>',
  'clock-counter-clockwise': '<path d="M140,80v41.21l34.17,20.5a12,12,0,1,1-12.34,20.58l-40-24A12,12,0,0,1,116,128V80a12,12,0,0,1,24,0ZM128,28A99.38,99.38,0,0,0,57.24,57.34c-4.69,4.74-9,9.37-13.24,14V64a12,12,0,0,0-24,0v40a12,12,0,0,0,12,12H72a12,12,0,0,0,0-24H57.77C63,86,68.37,80.22,74.26,74.26a76,76,0,1,1,1.58,109,12,12,0,0,0-16.48,17.46A100,100,0,1,0,128,28Z"/>',
  'magnifying-glass': '<path d="M232.49,215.51,185,168a92.12,92.12,0,1,0-17,17l47.53,47.54a12,12,0,0,0,17-17ZM44,112a68,68,0,1,1,68,68A68.07,68.07,0,0,1,44,112Z"/>',
  'tree-structure': '<path d="M160,116h48a20,20,0,0,0,20-20V48a20,20,0,0,0-20-20H160a20,20,0,0,0-20,20V60H128a28,28,0,0,0-28,28v28H76v-4A20,20,0,0,0,56,92H24A20,20,0,0,0,4,112v32a20,20,0,0,0,20,20H56a20,20,0,0,0,20-20v-4h24v28a28,28,0,0,0,28,28h12v12a20,20,0,0,0,20,20h48a20,20,0,0,0,20-20V160a20,20,0,0,0-20-20H160a20,20,0,0,0-20,20v12H128a4,4,0,0,1-4-4V88a4,4,0,0,1,4-4h12V96A20,20,0,0,0,160,116ZM52,140H28V116H52Zm112,24h40v40H164Zm0-112h40V92H164Z"/>',
  'lightbulb': '<path d="M180,232a12,12,0,0,1-12,12H88a12,12,0,0,1,0-24h80A12,12,0,0,1,180,232Zm40-128a91.51,91.51,0,0,1-35.17,72.35A12.26,12.26,0,0,0,180,186v2a20,20,0,0,1-20,20H96a20,20,0,0,1-20-20v-2a12,12,0,0,0-4.7-9.51A91.57,91.57,0,0,1,36,104.52C35.73,54.69,76,13.2,125.79,12A92,92,0,0,1,220,104Zm-24,0a68,68,0,0,0-69.65-68C89.56,36.88,59.8,67.55,60,104.38a67.71,67.71,0,0,0,26.1,53.19A35.87,35.87,0,0,1,100,184h56.1A36.13,36.13,0,0,1,170,157.49,67.68,67.68,0,0,0,196,104Zm-20.07-5.32a48.5,48.5,0,0,0-31.91-40,12,12,0,0,0-8,22.62,24.31,24.31,0,0,1,16.09,20,12,12,0,0,0,23.86-2.64Z"/>',
  'calendar-dots': '<path d="M208,28H188V24a12,12,0,0,0-24,0v4H92V24a12,12,0,0,0-24,0v4H48A20,20,0,0,0,28,48V208a20,20,0,0,0,20,20H208a20,20,0,0,0,20-20V48A20,20,0,0,0,208,28ZM68,52a12,12,0,0,0,24,0h72a12,12,0,0,0,24,0h16V76H52V52ZM52,204V100H204V204Zm92-76a16,16,0,1,1-16-16A16,16,0,0,1,144,128Zm48,0a16,16,0,1,1-16-16A16,16,0,0,1,192,128ZM96,176a16,16,0,1,1-16-16A16,16,0,0,1,96,176Zm48,0a16,16,0,1,1-16-16A16,16,0,0,1,144,176Zm48,0a16,16,0,1,1-16-16A16,16,0,0,1,192,176Z"/>',
  'list-checks': '<path d="M228,128a12,12,0,0,1-12,12H128a12,12,0,0,1,0-24h88A12,12,0,0,1,228,128ZM128,76h88a12,12,0,0,0,0-24H128a12,12,0,0,0,0,24Zm88,104H128a12,12,0,0,0,0,24h88a12,12,0,0,0,0-24ZM79.51,39.51,56,63l-7.51-7.52a12,12,0,0,0-17,17l16,16a12,12,0,0,0,17,0l32-32a12,12,0,0,0-17-17Zm0,64L56,127l-7.51-7.52a12,12,0,1,0-17,17l16,16a12,12,0,0,0,17,0l32-32a12,12,0,0,0-17-17Zm0,64L56,191l-7.51-7.52a12,12,0,1,0-17,17l16,16a12,12,0,0,0,17,0l32-32a12,12,0,0,0-17-17Z"/>',
};


const icon = (name) => {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", VIEWBOX);
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("fill", "currentColor");
  svg.innerHTML = MENU_ICONS[name] || ICONS[name] || "";
  return svg;
};

const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

// A feature that owns a screen adds its row when it mounts: `registerMenuRow({id, label, icon, before, when})`; `when(header)`, when given, lists the row only while it is true; `before` names the row it stands in front of (without it, or if that row is not listed, the row comes after the fixed ones). The page announces the choice as
// `intendora:menu`; the feature answers it. A row whose screen is not mounted is never listed.
const extra = [];
export function registerMenuRow(row) {
  if (!extra.some((r) => r.id === row.id)) extra.push(row);
}

// The rows, in order. A row appears when its screen exists; `Setup questions` is derived from the setup state.
const rows = (header) => {
  const out = [{ id: "awaiting", label: "Waiting for your harvest", icon: "hourglass-medium", count: header.agent_work_waiting || 0 }];
  out.push({ id: "weekly-review", label: "Weekly review", icon: "calendar-check" });
  out.push({ id: "setup", label: "Setup questions", icon: "list-checks" });
  out.push({ id: "low-capacity", label: "Low-capacity day", icon: "moon", count: (h) => (h.low_capacity?.active ? "On" : undefined) }); // the row says its state while the day is on
  for (const r of extra) {
    if (r.when && !r.when(header)) continue; // a row that stands only while something holds (`when(header)`), such as a review that is due
    const at = r.before ? out.findIndex((x) => x.id === r.before) : -1;
    if (at >= 0) out.splice(at, 0, r);
    else out.push(r);
  }
  return out;
};

export function createMenu({ host, header, onChoose, onOpen, setupDue = false }) {
  let state = { ...header };
  let open = false;

  const button = make("button", "low menubtn");
  button.type = "button";
  button.id = "menu-button";
  button.setAttribute("aria-haspopup", "menu");
  button.setAttribute("aria-expanded", "false");
  button.setAttribute("aria-controls", "main-menu");
  press(button);
  const list = make("div", "menu");
  list.id = "main-menu";
  list.setAttribute("role", "menu");
  list.setAttribute("aria-labelledby", "menu-button");
  list.hidden = true;
  host.append(button, list);

  const items = () => [...list.querySelectorAll('[role="menuitem"]')];
  const focusItem = (i) => {
    const all = items();
    if (!all.length) return;
    for (const [k, el] of all.entries()) el.tabIndex = k === i ? 0 : -1;
    all[i].focus({ preventScroll: true });
  };

  const paintButton = () => {
    const waiting = state.proposals_waiting || 0;
    button.replaceChildren(icon("list"), make("span", "word", "Menu"));
    if (waiting > 0) button.append(make("span", "badge", String(waiting)));
    button.setAttribute("aria-label", waiting > 0 ? `Menu, ${plural(waiting, "proposal", "proposals")} waiting` : "Menu");
  };

  const signature = () => JSON.stringify(rows(state, setupDue).map((r) => [r.id, typeof r.count === "function" ? r.count(state) : r.count]));

  const paintRows = () => {
    const had = open && items().indexOf(document.activeElement);
    list.replaceChildren();
    for (const r of rows(state, setupDue)) {
      const item = make("button", "row");
      item.type = "button";
      item.tabIndex = -1;
      item.setAttribute("role", "menuitem");
      item.dataset.item = r.id;
      item.append(icon(r.icon), make("span", "label", r.label));
      // a feature's row may give its count as a function of the day's header, so a write's patch changes it
      const count = typeof r.count === "function" ? r.count(state) : r.count;
      if (count !== undefined) {
        item.append(document.createTextNode(" "), make("span", "count", String(count)));
      }
      press(item);
      item.addEventListener("click", () => {
        close(true);
        onChoose(r.id);
      });
      list.append(item);
    }
    if (had > -1 && open) focusItem(Math.min(had, items().length - 1));
  };

  function show(at) {
    if (open) return;
    if (onOpen) onOpen();
    open = true;
    list.hidden = false;
    button.setAttribute("aria-expanded", "true");
    const all = items();
    focusItem(at === "last" ? all.length - 1 : 0);
  }

  function close(refocus) {
    if (!open) return;
    open = false;
    list.hidden = true;
    button.setAttribute("aria-expanded", "false");
    if (refocus) button.focus({ preventScroll: true });
  }

  button.addEventListener("click", () => (open ? close(true) : show("first")));
  button.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      show("first");
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      show("last");
    }
  });
  list.addEventListener("keydown", (e) => {
    const all = items();
    const at = all.indexOf(document.activeElement);
    if (e.key === "ArrowDown") focusItem((at + 1) % all.length);
    else if (e.key === "ArrowUp") focusItem((at - 1 + all.length) % all.length);
    else if (e.key === "Home") focusItem(0);
    else if (e.key === "End") focusItem(all.length - 1);
    else if (e.key === "Escape") close(true);
    else if (e.key === "Tab") return close(false);
    else return;
    e.preventDefault();
    e.stopPropagation();
  });
  // A touch or click anywhere else puts the list away; the focus stays where the person put it.
  document.addEventListener("pointerdown", (e) => {
    if (open && !list.contains(e.target) && !button.contains(e.target)) close(false);
  });

  paintButton();
  paintRows();

  return {
    // A write's patch carries the header values that changed.
    update(changed) {
      if (!changed || !Object.keys(changed).length) return;
      const before = signature();
      state = { ...state, ...changed };
      paintButton();
      if (signature() !== before) paintRows(); // the same rows are not redrawn under the person's finger
    },
    close: () => close(false),
    get isOpen() {
      return open;
    },
  };
}
