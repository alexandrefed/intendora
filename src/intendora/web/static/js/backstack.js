// The browser's own Back button (a phone's Back, a swipe from the edge) closes what is open, one thing at a time, instead of leaving the app: a card, then a 3x3 back to the 9x9, then a menu page.
// Each open thing is a layer: it gives the page one history entry while it is open and says how to close itself. Closing it by its own key takes the entry away again,
// so no stale entry is left behind; going forward never opens anything. With nothing open the browser behaves as it always does.
const stack = []; // the layers, oldest first; a layer closed out of turn stays here marked done until the entries above it are gone
let ignore = 0; // popstate events caused by this file's own steps back
let pendingBack = 0;

function flush() {
  const n = pendingBack;
  pendingBack = 0;
  if (!n) return;
  ignore += 1;
  history.go(-n);
}

// `close` closes the layer when the person presses Back. The result is the function to call when the layer is closed some other way.
export function layer(name, close) {
  const entry = { name, close, done: false };
  stack.push(entry);
  try {
    history.pushState({ intendoraLayer: stack.length }, "", location.href);
  } catch {
    stack.pop();
    return () => {};
  }
  return () => {
    if (entry.done) return;
    entry.done = true;
    if (stack[stack.length - 1] !== entry) return; // under another layer: its entry goes when the ones above it do
    while (stack.length && stack[stack.length - 1].done) {
      stack.pop();
      pendingBack += 1;
    }
    queueMicrotask(flush);
  };
}

window.addEventListener("popstate", (e) => {
  if (ignore > 0) {
    ignore -= 1;
    return;
  }
  const depth = e.state?.intendoraLayer || 0;
  if (depth > stack.length) {
    // forward to an entry whose layer is gone: nothing reopens
    pendingBack += depth - stack.length;
    return queueMicrotask(flush);
  }
  while (stack.length > depth) {
    const top = stack.pop();
    if (top.done) continue;
    top.done = true;
    top.close();
  }
});

const BACK_WORDS = /^(Back|Close|Overview)$/;
const visible = (b) => b.getClientRects().length > 0;

// Menu pages (Settings, History, Traceability and the rest) come and go as an element beside the grid, and each leaves by its own Back, Close or Overview key.
// A page that appears gets a layer; Back presses its leaving key; the page going away by itself releases the layer.
export function watchPages(root) {
  const pages = new Map(); // page element -> release
  const leaveKey = (el) => [...el.querySelectorAll("button")].find((b) => BACK_WORDS.test(b.textContent.trim()) && visible(b));
  const isPage = (el) =>
    el.nodeType === 1 &&
    !el.closest(".cardlayer, .nested, .menu, .notices, header.top") &&
    !el.matches(".nested, .loading") &&
    !el.querySelector(".board, [data-view]") &&
    !el.querySelector(".cardlayer") &&
    ![...pages.keys()].some((p) => p.contains(el)) &&
    [...el.querySelectorAll("button")].some((b) => BACK_WORDS.test(b.textContent.trim()));
  const sweep = () => {
    for (const [el, release] of pages) {
      if (!el.isConnected) {
        pages.delete(el);
        release();
      }
    }
  };
  new MutationObserver((records) => {
    sweep();
    for (const r of records) {
      for (const n of r.addedNodes) {
        if (isPage(n) && n.isConnected) {
          const release = layer("page", () => {
            pages.delete(n);
            leaveKey(n)?.click();
          });
          pages.set(n, release);
        }
      }
    }
  }).observe(root, { childList: true, subtree: true });
}
