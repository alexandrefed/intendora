// `Demo data`: a service that runs the demo says so on the grid page, in the top bar (8b: the history is labelled synthetic).
// The service says it with one meta tag on the page; nothing is read or sent.
export function mount(app) {
  const meta = document.querySelector('meta[name="intendora-demo"]');
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  if (!meta || meta.getAttribute("content") !== "1") return;
  const top = app.shell.querySelector(".top");
  if (!top) return;
  const mark = document.createElement("p");
  mark.className = "demo-mark";
  const grid = document.querySelector('meta[name="intendora-demo-grid"]')?.getAttribute("content");
  // The events in a demo are always synthetic; Ohtani's chart is also a reconstruction, never his authentic history.
  mark.textContent =
    grid === "ohtani"
      ? "Demo data · illustrative reconstruction, synthetic events"
      : "Demo data · synthetic events";
  top.append(mark);
}
