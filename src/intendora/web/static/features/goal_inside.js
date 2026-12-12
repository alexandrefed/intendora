// A Goal placed inside another has no 3x3 of its own on the grid shown: its panel offers `Open this pillar's grid` so it can be opened and filled.
// Which Goals may be opened is the server's rule; the page only decides where the row shows.
import { press } from "/static/js/panel.js";

export async function mount(app) {
  app.decorate("panel", (content, node) => {
    const ctx = app.trail[app.trail.length - 1];
    if (!ctx || node.type !== "goal" || node.node_id === ctx.centre) return;
    if (ctx.views.hasBlock(node.node_id)) return;
    if ((node.actions || []).includes("open_goal_grid")) return;
    const rows = content.querySelector(".rows");
    if (!rows) return;
    const key = document.createElement("button");
    key.type = "button";
    key.className = "row";
    key.dataset.action = "open_goal_grid";
    const words = document.createElement("span");
    words.textContent = "Open this pillar's grid";
    key.append(words);
    press(key);
    key.addEventListener("click", () => {
      app.sheet.close();
      app.openGrid(node.node_id);
    });
    rows.insertBefore(key, rows.firstChild);
  });
}
