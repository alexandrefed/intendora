// A grid whose setup is not finished says so, in the notice band every screen shares (the day grid, a 3x3 block): the person is
// not in the right spot yet, and what to do. Never on the demo. It goes away once the setup is finished (the page's next load).
// It is painted from the day already on the page, with no request of its own, and laid over the band's top half (see the css) so the grid never moves.
const SAY = "Not set up yet.";
const WITH_AI = ' Open your connected AI app and say "Set up my Intendora".';
const NO_AI = ' Connecting an AI now? Finish its steps in the terminal. Otherwise run "intendora connect".';

export function mount(app) {
  if (document.querySelector('meta[name="intendora-demo"]')?.getAttribute("content") === "1") return;
  if (document.querySelector('meta[name="intendora-offline"]')) return;
  const setup = app.day?.header?.setup;
  if (setup?.complete !== false) return;
  if (setup.ai_connected && !app.setupDue) return; // a goal is on the grid and an AI is connected: the setup goes on with it, and the page does not say to start
  const band = app.shell.querySelector(".notices");
  if (!band) return;
  const line = document.createElement("p");
  line.className = "not-set-up";
  line.textContent = SAY + (setup.ai_connected ? WITH_AI : NO_AI);
  band.prepend(line);
  document.addEventListener("intendora:setup-finished", () => line.remove(), { once: true });
}
