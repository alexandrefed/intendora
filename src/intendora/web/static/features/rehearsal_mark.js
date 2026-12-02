// `Rehearsal store: nothing here is kept for you.`: a service that serves the rehearsal store says so at the top of the shell.
// The service says it with one meta tag on the page; nothing is read or sent.
export function mount(app) {
  const meta = document.querySelector('meta[name="intendora-rehearsal"]');
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  if (!meta || meta.getAttribute("content") !== "1") return;
  const top = app.shell.querySelector(".top");
  if (!top) return;
  const mark = document.createElement("p");
  mark.className = "rehearsal-mark";
  mark.textContent = "Rehearsal store: nothing here is kept for you.";
  top.append(mark);
}
