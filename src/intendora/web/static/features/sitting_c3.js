// `Break this goal down` on the panel of a live Goal that has no Milestone and no Step: it opens Session 5 for that Goal in place of what is on show,
// as `Do this now` does in the setup list. The panel only announces the choice (an `intendora:break-down` event); this feature answers it.
import { write } from "/static/js/api.js";

export function mount(app) {
  let busy = false;
  document.addEventListener("intendora:break-down", async (e) => {
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const id = e.detail && e.detail.node_id;
    if (!id || busy) return;
    busy = true;
    app.sheet.close();
    const shown = document.getElementById("setup") || app.trail[app.trail.length - 1].el;
    const out = await write("open_session", { session: "block", scope: id });
    if (!out.ok) {
      busy = false;
      return app.notice.problem(out.message);
    }
    const host = document.createElement("div");
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (shown && shown.isConnected) shown.replaceWith(host);
    const { mountSetup } = await import("/static/js/setup.js");
    mountSetup({ host, day: app.day, notice: app.notice, named: { part: "block", scope: id } });
    busy = false;
  });
}
