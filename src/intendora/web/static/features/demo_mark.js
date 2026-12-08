// `Demo data`: a service that runs the demo says so on the grid page, in the top bar (8b: the history is labelled synthetic).
// The service says it with one meta tag on the page; nothing is read or sent.
export function mount(app) {
  const meta = document.querySelector('meta[name="intendora-demo"]');
  if (meta?.getAttribute("content") !== "1") return;
  const top = app.shell.querySelector(".top");
  if (!top) return;
  const mark = document.createElement("p");
  mark.className = "demo-mark";
  const grid = document.querySelector('meta[name="intendora-demo-grid"]')?.getAttribute("content");
  // The events in a demo are always synthetic; Doug is an invented person.
  const words =
    grid === "doug"
      ? "Demo data · an invented person, synthetic events"
      : "Demo data · synthetic events";
  mark.textContent = `${words} · not kept · your own grid: run intendora`;
  top.append(mark);
}
