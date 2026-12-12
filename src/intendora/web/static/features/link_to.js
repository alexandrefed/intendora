// A link from the person's AI opens a view of the page, once at load: `#open=<id>` a pillar's own 3x3, `#see=today|settings|weekly-review`
// a part of the page. The hash is cleaned afterwards, so a reload does not repeat it. Nothing here is required of the person, and an address that
// means nothing changes nothing and says nothing. Not on the demo, not offline, not while the setup screen stands in place of the grid.
const OPEN = /^[a-z][a-z0-9-]{1,63}$/;
const MENU = { settings: "settings", "weekly-review": "weekly-review" };

export function mount(app) {
  if (app.setupDue) return;
  if (document.querySelector('meta[name="intendora-demo"]')?.getAttribute("content") === "1") return;
  if (document.querySelector('meta[name="intendora-offline"]')) return;
  const hash = location.hash.replace(/^#/, "");
  if (!hash) return;
  const [name, value] = hash.split("=", 2);
  let tries = 0;
  history.replaceState(null, "", location.pathname + location.search); // the address is cleaned first, so Back never returns to an address that opens it again
  const go = () => {
    // The grid takes its place once every feature has mounted (the menu's screens listen by then); wait for that, for a few seconds at most.
    if (!app.main.el.isConnected && ++tries < 100) return setTimeout(go, 50);
    try {
      if (name === "open" && OPEN.test(value || "") && app.main.grid.nodeOf(value)) {
        app.main.views.openBlock(value, null);
      } else if (name === "see" && (value === "today" || value === "glance")) { // an older link to the glance view opens the board with the Today tray, as `#see=today` does
        const tray = document.querySelector("section.tray");
        tray?.scrollIntoView({ block: "start" });
        tray?.querySelector(".tk")?.focus({ preventScroll: true });
      } else if (name === "see" && MENU[value]) {
        document.dispatchEvent(new CustomEvent("intendora:menu", { detail: { item: MENU[value] } }));
      }
    } catch {
      /* a link never shows an error */
    }
  };
  setTimeout(go, 0);
}
