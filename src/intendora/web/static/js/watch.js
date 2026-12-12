// The page shows the graph as it is: while visible, the store's stamp (`seq` on /api/health) is read every 1.5 s and when the page comes back; if it moved
// (or the page came back) every reader reads again and paints what differs. A reader answering false is asked again next time (words are being typed).
const readers = new Set();
let stamp = null;
let busy = false;
let again = false; // the page came back while a check was running: one more, forced

async function check(back = false) {
  if (document.visibilityState !== "visible") return;
  if (busy) {
    again ||= back;
    return;
  }
  busy = true;
  try {
    const seq = await fetch("/api/health", { cache: "no-store" }).then((r) => r.json()).then((b) => b.seq, () => undefined);
    if (back || (seq !== undefined && seq !== stamp)) {
      const done = await Promise.all([...readers].map((read) => read(back ? undefined : seq)));
      if (done.every(Boolean) && seq !== undefined) stamp = seq;
    }
  } finally {
    busy = false;
    if (again) {
      again = false;
      check(true);
    }
  }
}

document.addEventListener("visibilitychange", () => check(true));
window.addEventListener("focus", () => check(true));
setInterval(check, 1500);

export const followTheGraph = (read) => readers.add(read);
