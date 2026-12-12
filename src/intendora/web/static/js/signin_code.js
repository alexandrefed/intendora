// GR30: while an AI's sign-in waits, the notices band shows its one-time code, so a person with no terminal can read it.
// The page asks once when it opens and again each time the person comes back to it (the tab becomes visible, or the window takes
// focus), not on a timer of its own (the page's one light check of the store's stamp, watch.js, is the only thing an idle visible page sends). The line clears itself when the code's ten minutes are up.
// The server answers only the page on this computer's own port; on any other way it answers 404, and the page stops asking.
// Nothing is kept: the code is on the page only while the server still says it works.
export function mountSigninCode(band, { read } = {}) {
  const line = document.createElement("div");
  line.id = "signin-code";
  line.className = "notice signin-code";
  line.setAttribute("role", "status");
  line.setAttribute("aria-live", "polite");
  band.append(line);
  let expiry = 0;
  let stopped = false;
  let flight = false;
  const paint = (codes) => {
    clearTimeout(expiry);
    line.replaceChildren(
      ...codes.map((c) => {
        const row = document.createElement("span");
        row.textContent = `Sign-in code for ${c.label}: ${c.code}, works once, for 10 minutes`;
        return row;
      }),
    );
    const left = Math.min(...codes.map((c) => Number(c.seconds) || 0));
    if (codes.length) expiry = setTimeout(() => line.replaceChildren(), Math.max(0, left) * 1000);
  };
  const ask = async () => {
    if (stopped || flight) return;
    flight = true;
    try {
      const out = await read("/api/signin-code");
      if (out.ok) return paint(out.answer.codes || []);
      line.replaceChildren();
      if (!out.offline) stopped = true; // not the local page (or no service): never ask again
    } finally {
      flight = false;
    }
  };
  document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && ask());
  addEventListener("focus", ask);
  ask();
}
