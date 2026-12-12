// What the page says after a write, in two quiet lines in a band of their own between the top bar and the grid: never over the
// title, never over a square, and the grid does not move when one appears (the band is always there).
// #notice (a status) holds "Recorded. Undo" for 10 seconds; a second change replaces it. #problem (also polite, never assertive) holds the
// words of a refusal or a lost connection; nothing is called saved while it shows.
const SECONDS = 10;
const PROBLEM_SECONDS = 8;

export function createNotice(host) {
  const notice = document.createElement("div");
  notice.id = "notice";
  notice.className = "notice";
  notice.setAttribute("role", "status");
  notice.setAttribute("aria-live", "polite");
  const problem = document.createElement("div");
  problem.id = "problem";
  problem.className = "notice problem";
  problem.setAttribute("role", "status");
  problem.setAttribute("aria-live", "polite");
  // The day could not be refreshed: stays until a read succeeds, with the key that reads again.
  const refresh = document.createElement("div");
  refresh.id = "refresh";
  refresh.className = "notice refresh";
  refresh.setAttribute("role", "status");
  refresh.setAttribute("aria-live", "polite");
  const band = document.createElement("div");
  band.className = "notices";
  band.append(notice, problem, refresh);
  const top = host.querySelector(".top");
  if (top) top.after(band);
  else host.prepend(band);
  let noticeTimer = 0;
  let problemTimer = 0;
  let pendingUndo = null;

  const clearNotice = () => {
    clearTimeout(noticeTimer);
    pendingUndo = null;
    notice.replaceChildren();
  };
  const clearProblem = () => {
    clearTimeout(problemTimer);
    problem.replaceChildren();
  };

  return {
    // The change was recorded: show it, with an Undo that lasts 10 seconds. `lead` is the first sentence ("Moved off today." for Another day).
    recorded(onUndo, words = "", lead = "Recorded.") {
      clearProblem();
      clearNotice();
      const undo = document.createElement("button");
      undo.type = "button";
      undo.dataset.action = "undo";
      undo.textContent = "Undo";
      const run = () => {
        clearNotice();
        onUndo();
      };
      undo.addEventListener("click", run);
      pendingUndo = run;
      notice.append(document.createTextNode(words ? `${lead} ${words} ` : `${lead} `), undo);
      noticeTimer = setTimeout(clearNotice, SECONDS * 1000);
    },
    problem(message) {
      clearProblem();
      problem.textContent = message;
      problemTimer = setTimeout(clearProblem, PROBLEM_SECONDS * 1000);
    },
    // One line, replaced (never doubled) by the next failure; `onRetry` returns when its read is over.
    refresh(words, onRetry) {
      const retry = document.createElement("button");
      retry.type = "button";
      retry.textContent = "Retry";
      retry.addEventListener("click", async () => {
        retry.setAttribute("aria-busy", "true");
        try {
          await onRetry();
        } finally {
          retry.removeAttribute("aria-busy");
        }
      });
      refresh.replaceChildren(document.createTextNode(words), retry);
    },
    clearRefresh: () => refresh.replaceChildren(),
    // Ctrl or Cmd+Z: reverses the last change while the notice still offers it; false when it does not.
    undoLast() {
      if (!pendingUndo) return false;
      pendingUndo();
      return true;
    },
    clearNotice,
    clearProblem,
  };
}
