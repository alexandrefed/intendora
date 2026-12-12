// The card: what opens when a square is pressed. A card in the middle of the screen with the board dimmed behind it; the squares around the one
// shown (what comes before, what comes next, what it leads toward, what is inside) are smaller cards the caller hands in with `around`.
// The card grows out of the square it came from and shrinks back into it. A sub-sheet (a form, a list, a question) takes the card's place with a
// `Back` key at its top left; Esc goes back one level and closes only from the first. The module keeps the old sheet's name and calls.
const DESKTOP = "(min-width: 700px)";
const SPRING = "linear(0, 0.34 8%, 0.74 20%, 0.95 33%, 1.03 45%, 1.015 58%, 0.998 75%, 1)";

import { layer as backLayer } from "./backstack.js";

export function createSheet() {
  let releaseBack = null; // the browser Back button closes the card: its history entry, given back when the card closes some other way
  const desktop = matchMedia(DESKTOP);
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  let layer = null;
  let scrim = null;
  let walk = null;
  let el = null; // the card
  let inner = null;
  let around = [];
  let isOpen = false;
  let trapped = false;
  let onClose = null;
  let onGone = null;
  let byKeyboard = false;
  let opener = null;
  let modalName = null;
  let labelled = null;
  let ended = false;
  let lastKey = null;
  let closing = null;
  let pendingFinish = null;
  const stack = [];

  function build() {
    layer = document.createElement("div");
    layer.className = "cardlayer";
    scrim = document.createElement("div");
    scrim.className = "scrim";
    walk = document.createElement("div");
    walk.className = "walk";
    el = document.createElement("div");
    el.className = "sheet";
    el.setAttribute("role", "dialog");
    el.tabIndex = -1;
    inner = document.createElement("div");
    inner.className = "in";
    el.append(inner);
    // The card's band stays put while the words and keys scroll under it: a key brought into view (by a tap, a Tab or a scroll-to) must stop below it, never under it.
    const keepBelowBand = () => {
      const band = inner.querySelector(":scope > .card-body > .band");
      inner.style.scrollPaddingTop = band ? `${band.offsetHeight}px` : "";
    };
    // the words fade above the pinned keys only while more of them lie below the edge: the fade is never laid over a line that is not scrolling
    const fadeBelow = () => el.classList.toggle("more-below", inner.scrollHeight - inner.scrollTop - inner.clientHeight > 4);
    inner.addEventListener("scroll", fadeBelow, { passive: true });
    new MutationObserver(fadeBelow).observe(inner, { childList: true, subtree: true });
    new ResizeObserver(fadeBelow).observe(inner);
    new MutationObserver(keepBelowBand).observe(inner, { childList: true });
    new ResizeObserver(keepBelowBand).observe(inner);
    const x = document.createElement("button");
    x.type = "button";
    x.className = "x";
    x.setAttribute("aria-label", "Close");
    x.innerHTML = '<svg viewBox="0 0 256 256" aria-hidden="true"><path d="M205.66,194.34a8,8,0,0,1-11.32,11.32L128,139.31,61.66,205.66a8,8,0,0,1-11.32-11.32L116.69,128,50.34,61.66A8,8,0,0,1,61.66,50.34L128,116.69l66.34-66.35a8,8,0,0,1,11.32,11.32L139.31,128Z"/></svg>';
    x.addEventListener("pointerdown", () => x.classList.add("down"));
    for (const type of ["pointerup", "pointercancel", "pointerleave", "blur"]) x.addEventListener(type, () => x.classList.remove("down"));
    x.addEventListener("click", () => close());
    el.append(x);
    walk.append(el);
    layer.append(scrim, walk);
    // The key last pressed inside the card (before its own handler runs): where a sub-sheet came from, whether or not the browser moved focus to it.
    el.addEventListener("click", (e) => {
      const key = e.target.closest?.("button");
      if (key && !key.classList.contains("back-key")) lastKey = key;
    }, true);
    // A press on the dimmed board, or on the empty space around the cards, closes the card.
    layer.addEventListener("pointerdown", (e) => {
      if (e.target === layer || e.target === scrim || e.target === walk || e.target.classList.contains("below") || e.target.classList.contains("inside")) closeSoon(e);
    });
  }
  function closeSoon(e) {
    e.preventDefault();
    close();
  }

  // The squares around the card, handed in by whoever opens it; replaced each time a card is shown.
  function setAround(items) {
    for (const node of around) node.remove();
    around = [];
    const list = (items || []).filter(Boolean);
    if (!list.length) return;
    const below = document.createElement("div");
    below.className = "below";
    for (const node of list) {
      if (node.dataset.area === "toward") walk.insertBefore(node, el);
      else below.append(node);
      around.push(node);
    }
    if (below.children.length) {
      walk.append(below);
      around.push(below);
    }
    cue();
  }
  // A phone's row of small cards scrolls sideways: it says so while there is more to the side.
  function cue() {
    for (const row of around) {
      if (!row.classList?.contains("below")) continue;
      const more = () => row.toggleAttribute("data-scrolls", row.scrollWidth - row.clientWidth > 6 && row.scrollLeft + row.clientWidth < row.scrollWidth - 6);
      row.addEventListener("scroll", more, { passive: true });
      requestAnimationFrame(more);
    }
  }

  // The notice (with its Undo) stands above the dimmed board; the cards start below it, never under it.
  const noticeEl = () => document.getElementById("notice");
  function fitTop() {
    if (!walk) return;
    const n = noticeEl();
    const r = n?.textContent.trim() ? n.getBoundingClientRect() : null;
    const line = document.querySelector(".notices > .not-set-up"); // the setup line is laid over the same band and is as tall as a notice's top half
    const lr = line && getComputedStyle(line).visibility !== "hidden" ? line.getBoundingClientRect() : null;
    const bottom = Math.max(r ? r.bottom : 0, lr ? lr.bottom : 0);
    const base = Math.max(desktop.matches ? 88 : 12, bottom ? Math.ceil(bottom) + 10 : 0);
    walk.style.paddingTop = `${base}px`;
  }
  let noticeWatch = null;
  const refit = () => {
    // the notice is sticky: where it stands settles a moment after the page is locked, so the cards are fitted again for a while
    const until = performance.now() + 700;
    const tick = () => {
      if (!isOpen) return;
      fitTop();
      if (performance.now() < until) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  };

  const mark = () => {
    trapped = modalName !== null; // only a question that must be answered (the confirmation) holds the focus; a plain card does not
    if (trapped) el.setAttribute("aria-modal", "true");
    else el.removeAttribute("aria-modal");
    if (modalName) el.dataset.sheet = modalName;
    else delete el.dataset.sheet;
  };

  const rectOf = (node) => node.getBoundingClientRect();
  function grow(from) {
    if (reduce.matches || !from?.isConnected) {
      el.animate?.([{ opacity: 0 }, { opacity: 1 }], { duration: reduce.matches ? 0 : 140 });
      return;
    }
    const a = rectOf(from);
    const c = rectOf(el);
    if (!c.width) return;
    const s = a.width / c.width;
    const dx = a.left + a.width / 2 - (c.left + c.width / 2);
    const dy = a.top + a.height / 2 - (c.top + c.height / 2);
    el.animate([{ transform: `translate(${dx}px,${dy}px) scale(${s})`, opacity: 0.2 }, { transform: "none", opacity: 1 }], { duration: 420, easing: SPRING });
    scrim.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 220 });
    for (const [i, node] of around.entries()) node.animate?.([{ opacity: 0, transform: "scale(.9)" }, { opacity: 1, transform: "none" }], { duration: 260, delay: 150 + i * 30, easing: "ease-out", fill: "backwards" });
  }

  function open(content, { labelledby, from, onClose: closed, onGone: gone, focusInside, modal, name, around: near } = {}) {
    onClose = closed || null;
    onGone = gone || null;
    byKeyboard = !!focusInside;
    opener = from || null;
    stack.length = 0;
    ended = false;
    lastKey = null;
    if (!layer) build();
    const fresh = !isOpen; // a card opened while another is still leaving starts afresh: the leaving one is finished first
    if (closing) {
      const done = pendingFinish;
      closing.cancel();
      closing = null;
      pendingFinish = null;
      done?.(true);
    }
    inner.replaceChildren(content);
    if (labelledby) el.setAttribute("aria-labelledby", labelledby);
    labelled = labelledby || null;
    modalName = modal ? name || "" : null;
    setAround(near);
    layer.classList.remove("sub");
    layer.inert = false;
    isOpen = true;
    mark();
    if (fresh) {
      if (!layer.isConnected) document.body.append(layer);
      document.documentElement.classList.add("sheet-open");
      for (const node of around) node.style.opacity = "";
      grow(opener);
      releaseBack?.();
      releaseBack = backLayer("card", () => close());
    }
    inner.scrollTop = 0;
    fitTop();
    refit();
    if (!noticeWatch && noticeEl()) {
      noticeWatch = new MutationObserver(() => isOpen && refit());
      noticeWatch.observe(noticeEl(), { childList: true, subtree: true, characterData: true });
    }
    if (focusInside) (inner.querySelector("button") || el).focus({ preventScroll: true });
    else el.focus({ preventScroll: true, focusVisible: false });
  }

  // The same card, drawn again (a Done changed it): nothing grows, the scroll stays.
  function redraw(content, { around: near, labelledby } = {}) {
    if (!isOpen || stack.length) return false;
    const at = inner.scrollTop;
    const had = el.contains(document.activeElement) ? document.activeElement?.dataset?.action : null;
    inner.replaceChildren(content);
    if (labelledby) el.setAttribute("aria-labelledby", labelledby);
    setAround(near);
    inner.scrollTop = at;
    if (had) inner.querySelector(`[data-action="${had}"]`)?.focus({ preventScroll: true, focusVisible: false });
    return true;
  }

  const ARROW =
    '<svg viewBox="0 0 256 256" fill="currentColor" aria-hidden="true"><path d="M228,128a12,12,0,0,1-12,12H69l51.52,51.51a12,12,0,0,1-17,17l-72-72a12,12,0,0,1,0-17l72-72a12,12,0,0,1,17,17L69,116H216A12,12,0,0,1,228,128Z"/></svg>';
  function backKey() {
    const key = document.createElement("button");
    key.type = "button";
    key.className = "row back-key";
    key.dataset.action = "back";
    key.innerHTML = ARROW;
    const word = document.createElement("span");
    word.textContent = "Back";
    key.append(word);
    const on = () => key.classList.add("down");
    const off = () => key.classList.remove("down");
    key.addEventListener("pointerdown", on);
    for (const type of ["pointerup", "pointercancel", "pointerleave", "blur"]) key.addEventListener(type, off);
    key.addEventListener("click", () => back(false));
    return key;
  }

  // A sub-sheet takes the card's place; the neighbours step aside while it is there.
  function push(content, { labelledby, onClose: closed, onGone: gone, modal, name } = {}) {
    ended = false;
    stack.push({
      content: inner.firstElementChild,
      scroll: inner.scrollTop,
      came: lastKey && el.contains(lastKey) ? lastKey : null,
      was: { onClose, onGone, labelled, modalName },
    });
    onClose = closed || null;
    onGone = gone || null;
    labelled = labelledby || null;
    modalName = modal ? name || "" : null;
    content.prepend(backKey());
    inner.replaceChildren(content);
    if (labelledby) el.setAttribute("aria-labelledby", labelledby);
    layer.classList.add("sub");
    mark();
    inner.scrollTop = 0;
    const heading = content.querySelector("h3, h4");
    if (heading) {
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });
    }
  }

  function back(byKey) {
    if (!stack.length || ended) return false;
    const level = stack.pop();
    const left = { onClose, onGone };
    ({ onClose, onGone, labelled, modalName } = level.was);
    inner.replaceChildren(level.content);
    if (labelled) el.setAttribute("aria-labelledby", labelled);
    mark();
    if (!stack.length) layer.classList.remove("sub");
    inner.scrollTop = level.scroll;
    const key = level.came;
    if (key?.isConnected) key.focus(byKey ? { preventScroll: true } : { preventScroll: true, focusVisible: false });
    left.onClose?.();
    left.onGone?.();
    return true;
  }

  function sub(content, options = {}) {
    if (isOpen && inner.firstElementChild) return push(content, options);
    return open(content, options);
  }

  function close() {
    if (!isOpen) return;
    if (stack.length) {
      const closers = [onClose, ...stack.map((l) => l.was.onClose).reverse()];
      const goners = [onGone, ...stack.map((l) => l.was.onGone).reverse()];
      onClose = () => {
        for (const f of closers) f?.();
      };
      onGone = () => {
        for (const f of goners) f?.();
      };
      stack.length = 0;
    }
    isOpen = false;
    releaseBack?.();
    releaseBack = null;
    trapped = false;
    el.removeAttribute("aria-modal");
    delete el.dataset.sheet;
    document.documentElement.classList.remove("sheet-open");
    layer.inert = true;
    const gone = onGone;
    onGone = null;
    const finish = (keep = false) => {
      for (const a of [...(el?.getAnimations?.() || []), ...(scrim?.getAnimations?.() || [])]) if (a.fill === "forwards" || a.effect?.getTiming?.().fill === "forwards") a.cancel(); // the closing look must not stay on the card for the next opening
      closing = null;
      pendingFinish = null;
      if (!keep && !isOpen && layer.isConnected) layer.remove();
      gone?.();
    };
    if (reduce.matches || !opener?.isConnected) {
      finish();
    } else {
      const a = rectOf(opener);
      const c = rectOf(el);
      const s = a.width / (c.width || 1);
      const dx = a.left + a.width / 2 - (c.left + c.width / 2);
      const dy = a.top + a.height / 2 - (c.top + c.height / 2);
      for (const node of around) node.style.opacity = "0";
      closing = el.animate([{ transform: "none", opacity: 1 }, { transform: `translate(${dx}px,${dy}px) scale(${s})`, opacity: 0.15 }], { duration: 240, easing: "cubic-bezier(.4,0,.2,1)", fill: "forwards" });
      scrim.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 240, fill: "forwards" });
      pendingFinish = finish;
      closing.onfinish = () => finish();
    }
    const back = opener;
    const cb = onClose;
    opener = null;
    onClose = null;
    // Focus goes back to the square that opened the card. A card opened by a finger or a mouse gives it back without a focus ring.
    const focusOpts = byKeyboard ? { preventScroll: true } : { preventScroll: true, focusVisible: false };
    if (back?.isConnected) {
      if (!byKeyboard && document.activeElement === back) back.blur();
      back.focus(focusOpts);
      const again = () => {
        clearTimeout(timer);
        document.removeEventListener("click", again, true);
        if (!isOpen && back.isConnected && document.activeElement !== back) back.focus(focusOpts);
      };
      const timer = setTimeout(again, 600);
      document.addEventListener("click", again, true);
    }
    if (cb) cb();
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && isOpen) {
      e.preventDefault();
      if (!back(true)) close();
    }
  });
  const FOCUSABLE =
    'a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';
  document.addEventListener(
    "keydown",
    (e) => {
      if (e.key !== "Tab" || !isOpen || !trapped) return;
      const items = [...layer.querySelectorAll(FOCUSABLE)].filter((x) => x.getClientRects().length > 0 && getComputedStyle(x).visibility !== "hidden");
      if (!items.length) return e.preventDefault();
      const active = document.activeElement;
      const inside = layer.contains(active);
      if (e.shiftKey && (!inside || active === items[0])) {
        e.preventDefault();
        items[items.length - 1].focus();
      } else if (!e.shiftKey && (!inside || active === items[items.length - 1])) {
        e.preventDefault();
        items[0].focus();
      }
    },
    true,
  );

  return {
    open,
    sub,
    arrange: setAround,
    redraw,
    back: () => back(false),
    end() {
      ended = true; // what the level on show says is final: its `Back` is gone and Esc closes the card
    },
    get depth() {
      return stack.length;
    },
    close,
    get isOpen() {
      return isOpen;
    },
    get element() {
      return el;
    },
  };
}
