// The person's whole words, in the sheet of a square whose title is a short form of them: "In your words: ..." under the status line.
// The server keeps them only when they differ from the short title (the AI's save), so the page compares nothing.
import { read } from "/static/js/api.js";
import { decoratePanel } from "/static/js/panel.js";

// One read per square and title: a card drawn again after a Done asks the server for nothing more.
const said = new Map();
const wordsOf = (node) => {
  const key = `${node.node_id}|${node.title}`;
  if (!said.has(key)) said.set(key, read(`/api/node/${encodeURIComponent(node.node_id)}`).then((got) => (got?.ok ? got.answer?.node?.title_original : null)));
  return said.get(key);
};

export function mount() {
  decoratePanel((panel, node) => {
    wordsOf(node).then((said) => {
      const status = panel.querySelector("[data-status]");
      if (typeof said !== "string" || !said.trim() || !status || !panel.isConnected) return;
      const line = document.createElement("p");
      line.className = "in-your-words";
      line.dataset.inYourWords = "";
      line.textContent = `In your words: ${said}`;
      status.after(line);
    });
  });
}
