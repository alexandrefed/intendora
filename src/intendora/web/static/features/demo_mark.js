// `Demo data`: a service that runs the demo says so on the grid page, in the top bar (8b: the history is labelled synthetic).
// The service says it with one meta tag on the page; nothing is read or sent. On Doug's grid the line also says who he is and carries two keys: the replay of how
// his AI built the grid, and a sheet with the one command that starts a grid of your own.
const make = (tag, cls, text) => Object.assign(document.createElement(tag), { className: cls || "", textContent: text || "" });
const key = (text) => Object.assign(make("button", "low", text), { type: "button" });

function ownSheet(opener) {
  const scrim = make("div", "own-scrim");
  const sheet = make("div", "own-sheet");
  sheet.setAttribute("role", "dialog");
  sheet.setAttribute("aria-modal", "true");
  sheet.setAttribute("aria-label", "Start your own");
  const x = key("Close");
  x.classList.add("own-close");
  const grab = make("div", "own-grab");
  const h = make("h2", "", "Start your own");
  const one = make("p", "", "Intendora runs on your computer and connects the AI app you already use.");
  const two = make("p", "", "Your own AI asks you the questions, one at a time, and your words become your grid.");
  const pit = make("div", "own-pit");
  pit.append(make("code", "", "uvx intendora"));
  const copy = key("Copy");
  const said = make("span", "own-said");
  said.setAttribute("aria-live", "polite");
  pit.append(copy);
  sheet.append(grab, x, h, one, two, pit, said);
  const behind = [...document.body.children];
  let closed = false;
  const shut = () => {
    if (closed) return;
    closed = true;
    document.removeEventListener("keydown", onKey, true);
    for (const e of behind) e.inert = false;
    scrim.remove();
    sheet.remove();
    opener.focus();
  };
  const onKey = (e) => {
    if (e.key === "Escape") { e.preventDefault(); shut(); }
    else if (e.key === "Tab") {
      const keys = [x, copy];
      const at = keys.indexOf(document.activeElement);
      e.preventDefault();
      keys[e.shiftKey ? (at <= 0 ? 1 : 0) : at === 1 ? 0 : 1].focus();
    }
  };
  scrim.onclick = x.onclick = shut;
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText("uvx intendora");
      said.textContent = "Copied";
    } catch {
      said.textContent = "Select the command and copy it";
    }
  };
  document.addEventListener("keydown", onKey, true);
  for (const e of behind) e.inert = true;
  document.body.append(scrim, sheet);
  copy.focus();
}

export function mount(app) {
  const meta = document.querySelector('meta[name="intendora-demo"]');
  if (meta?.getAttribute("content") !== "1") return;
  const top = app.shell.querySelector(".top");
  if (!top) return;
  const mark = make("p", "demo-mark");
  const grid = document.querySelector('meta[name="intendora-demo-grid"]')?.getAttribute("content");
  if (grid !== "doug") {
    mark.textContent = "Demo data · synthetic events · not kept · your own grid: run intendora";
    top.append(mark);
    return;
  }
  // The events in a demo are always synthetic; Doug is an invented person.
  const how = key("See how his AI built it");
  const own = key("Start your own");
  const keys = make("span", "demo-keys");
  keys.append(how, own);
  mark.append(make("span", "demo-who", "Demo data · Doug is an invented claims adjuster shipping his first paid app. Synthetic events, not kept."), keys);
  top.append(mark);
  how.onclick = async () => (await import("/static/js/demo_replay.js")).openReplay(how);
  own.onclick = () => ownSheet(own);
}
