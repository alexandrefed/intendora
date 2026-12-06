// Research on a goal's details: the references the person's AI attached when asked for research, newest first.
// Each shows its title, its short summary, its sources and the line where the full document is saved. It reads what the details already
// fetched (`data.research`); it writes nothing and has no key, because the document itself lives in the person's data folder.
const WORDS = {
  heading: "Research",
  sources: "Sources",
  savedAt: (path) => `Saved in your data folder: ${path}`,
  addedBy: (who) => (who === "person" ? "Added by you" : `Added by ${String(who).replace(/^agent:/, "")}`),
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
};

export function mount(app) {
  app.decorate("details", (view, data) => {
    const refs = data.research;
    if (!Array.isArray(refs) || !refs.length) return;
    const body = view.querySelector(".details") || view;
    if (body.querySelector(":scope > section.research")) return;
    const section = el("section", "research");
    section.dataset.research = "";
    section.append(el("h3", "", WORDS.heading));
    const list = el("ul", "research-list");
    for (const ref of refs) {
      const item = el("li", "research-item");
      item.append(el("strong", "research-title", ref.title), el("p", "research-summary", ref.summary));
      const sources = el("ul", "research-sources");
      sources.setAttribute("aria-label", WORDS.sources);
      for (const s of ref.sources || []) sources.append(el("li", "", s));
      item.append(sources, el("p", "research-line", WORDS.savedAt(ref.path)), el("p", "research-line", WORDS.addedBy(ref.added_by)));
      list.append(item);
    }
    section.append(list);
    body.append(section);
  });
}
