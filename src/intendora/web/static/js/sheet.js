// The sheet: a slab that rises from the bottom of a phone and sits in a reserved right column on a desktop.
// On a phone it follows the finger 1:1 (Pointer Events with pointer capture), keeps the speed of a flick, rests on one of
// two snap points (OPEN and PEEK) and settles as a spring. Past its limits it resists softly instead of stopping.
const PEEK_SHOWING = 232;
const PEEK_SHARE = 0.6; // a panel at rest never covers more than this share of the screen
const DESKTOP = "(min-width: 700px)";
const FLICK_REACH = (0.998 / (1 - 0.998)) * 0.35 / 1000; // seconds of coasting a release speed is worth

const token = (name, fallback) => {
  // biome-ignore lint/style/useTemplate: existing finding, ratchet of 30 Nov
  const v = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--" + name));
  return Number.isFinite(v) ? v : fallback;
};

export function createSheet(host) {
  const desktop = matchMedia(DESKTOP);
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  let el = null;
  let grab = null;
  let inner = null;
  let onClose = null;
  let onGone = null;
  let leaving = null; // what to call once a closing sheet has left the screen
  let byKeyboard = false;
  let opener = null;
  let keepOpen = () => false;
  let H = 0;
  let OPEN = 0;
  let PEEK = 0;
  let y = 0;
  let v = 0;
  let target = 0;
  let raf = 0;
  let last = 0;
  let drag = null;
  let hist = [];
  let damping = 1;
  let atRest = null;
  let isOpen = false;
  let trapped = false;

  const set = () => {
    if (el && !desktop.matches) el.style.transform = `translateY(${y}px)`;
  };
  const band = (o) => (o * H * 0.55) / (H + 0.55 * Math.abs(o));
  const stop = () => {
    cancelAnimationFrame(raf);
    raf = 0;
  };

  function step(now) {
    const dt = Math.min(0.032, Math.max(0.001, (now - last) / 1000));
    last = now;
    const response = token("motion-sheet-response-s", 0.32);
    const k = (2 * Math.PI / response) ** 2;
    const c = 2 * damping * Math.sqrt(k);
    for (let i = 0; i < 2; i++) {
      v += (-k * (y - target) - c * v) * (dt / 2);
      y += v * (dt / 2);
    }
    if (Math.abs(v) < 4 && Math.abs(y - target) < 0.4) {
      y = target;
      v = 0;
      set();
      raf = 0;
      const done = atRest;
      atRest = null;
      if (done) done();
      return;
    }
    set();
    if (leaving && y >= H) {
      const g = leaving;
      leaving = null;
      g();
    }
    raf = requestAnimationFrame(step);
  }

  function go(to, velocity, dampingRatio, then) {
    target = to;
    v = velocity || 0;
    damping = dampingRatio;
    atRest = then || null;
    if (reduce.matches || desktop.matches) {
      stop();
      y = to;
      v = 0;
      set();
      const done = atRest;
      atRest = null;
      if (done) done();
      return;
    }
    if (!raf) {
      last = performance.now();
      raf = requestAnimationFrame(step);
    }
  }

  const flickDamping = () => token("motion-sheet-damping-flick", 0.86);
  const tapDamping = () => token("motion-sheet-damping-tap", 1);
  const toggleSnap = () => go(Math.abs(target - PEEK) < 1 ? OPEN : PEEK, 0, tapDamping());

  function wireGrab() {
    grab.addEventListener("pointerdown", (e) => {
      if (desktop.matches) return;
      grab.setPointerCapture(e.pointerId);
      stop();
      drag = { start: e.clientY, y0: y };
      hist = [[e.clientY, e.timeStamp]];
    });
    grab.addEventListener("pointermove", (e) => {
      if (!drag) return;
      let ny = drag.y0 + (e.clientY - drag.start);
      if (ny < OPEN) ny = OPEN - band(OPEN - ny);
      else if (ny > PEEK) ny = PEEK + band(ny - PEEK);
      y = ny;
      set();
      hist.push([e.clientY, e.timeStamp]);
      if (hist.length > 5) hist.shift();
    });
    const end = (e) => {
      if (!drag) return;
      drag = null;
      // only the moves of the last 100 ms before the release say how fast the finger was going: a finger that rested
      // before it lifted (no move events come while it is still) is not a flick
      const recent = hist.filter((h) => e.timeStamp - h[1] <= 100);
      const a = recent[0];
      const b = recent[recent.length - 1];
      const dt = recent.length > 1 ? (b[1] - a[1]) / 1000 : 0;
      const vel = dt > 0 ? (b[0] - a[0]) / dt : 0;
      const proj = y + vel * FLICK_REACH;
      const to = [OPEN, PEEK].reduce((p, s) => (Math.abs(s - proj) < Math.abs(p - proj) ? s : p));
      go(to, vel, flickDamping());
    };
    grab.addEventListener("pointerup", end);
    grab.addEventListener("pointercancel", end);
    grab.addEventListener("click", () => {
      if (Math.abs(y - target) < 2 && hist.length < 3) toggleSnap();
    });
    grab.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        toggleSnap();
      }
    });
  }

  function build() {
    el = document.createElement("div");
    el.className = "sheet";
    el.setAttribute("role", "dialog");
    el.tabIndex = -1;
    grab = document.createElement("div");
    grab.className = "grab";
    grab.setAttribute("role", "button");
    grab.setAttribute("aria-label", "Drag the panel");
    grab.tabIndex = 0;
    inner = document.createElement("div");
    inner.className = "in";
    el.append(grab, inner);
    wireGrab();
  }

  const lock = (on) => document.documentElement.classList.toggle("sheet-open", on && !desktop.matches);

  // How much of itself the sheet shows when it rests low. A short panel (its keys all fit in 60% of the screen) shows all of
  // itself; a longer one shows as many whole keys as fit in that 60%, so the bottom edge never cuts a key. A panel with no
  // key that fits keeps the old 232 px.
  function peekShowing() {
    const cap = Math.min(H, Math.floor(innerHeight * PEEK_SHARE));
    const content = inner.firstElementChild;
    const top = el.getBoundingClientRect().top;
    const pad = parseFloat(getComputedStyle(inner).paddingBottom) || 0;
    const keys = [...inner.querySelectorAll("button")].filter((b) => b.getClientRects().length > 0);
    if (!content || !keys.length) return PEEK_SHOWING;
    const whole = content.getBoundingClientRect().bottom - top + pad;
    if (whole <= cap) return Math.ceil(whole);
    const fit = keys.map((b) => Math.ceil(b.getBoundingClientRect().bottom - top)).filter((b) => b <= cap);
    return fit.length ? Math.max(...fit) : PEEK_SHOWING;
  }

  function measure() {
    H = el.offsetHeight;
    OPEN = 0;
    PEEK = Math.max(OPEN, H - peekShowing());
  }

  // A panel that grows or shrinks once it is open (its links arrive late) moves its low rest point with it, so no key is cut.
  let watcher = null;
  function watchContent() {
    if (typeof ResizeObserver !== "function") return;
    if (!watcher) {
      watcher = new ResizeObserver(() => {
        if (!isOpen || drag || desktop.matches || Math.abs(target - PEEK) > 1) return;
        const was = PEEK;
        measure();
        if (Math.abs(PEEK - was) > 1) go(PEEK, 0, tapDamping());
      });
    }
    watcher.disconnect();
    if (inner.firstElementChild) watcher.observe(inner.firstElementChild);
  }

  // `modal` marks the sheet `aria-modal` (named by `name` in `data-sheet`) and keeps Tab and Shift+Tab inside it while it is open;
  // `snap: "full"` brings it fully up on a phone. Without them the sheet is the plain panel it always was.
  function open(content, { labelledby, from, onClose: closed, onGone: gone, keep, focusInside, modal, name, snap } = {}) {
    keepOpen = keep || (() => false);
    onClose = closed || null;
    onGone = gone || null;
    byKeyboard = !!focusInside;
    opener = from || null;
    if (!el) build();
    const fresh = !el.isConnected;
    inner.replaceChildren(content);
    if (labelledby) el.setAttribute("aria-labelledby", labelledby);
    el.inert = false;
    el.style.pointerEvents = "";
    isOpen = true;
    if (leaving) leaving = null; // it came back before it had left: the old panel's mark is replaced by the new one
    if (content.dataset && content.dataset.snap === "full") snap = "full"; // a panel that needs its whole height says so itself
    trapped = !!modal;
    if (modal) {
      el.setAttribute("aria-modal", "true");
      if (name) el.dataset.sheet = name;
    } else {
      el.removeAttribute("aria-modal");
      delete el.dataset.sheet;
    }
    if (fresh) {
      el.style.transform = "";
      host.append(el);
      measure();
      const rest = snap === "full" ? OPEN : PEEK; // after `measure`, which is what sets the two snap points
      y = desktop.matches || reduce.matches ? rest : H;
      target = rest;
      set();
      lock(true);
      go(rest, 0, tapDamping());
    } else {
      measure();
      lock(true);
      if (snap === "full") go(OPEN, v, tapDamping());
      else if (!desktop.matches && target > PEEK + 1) go(PEEK, v, tapDamping()); // it was leaving: catch it
    }
    inner.scrollTop = 0;
    watchContent();
    if (focusInside) (inner.querySelector("button") || el).focus({ preventScroll: true });
  }

  function close() {
    if (!isOpen) return;
    isOpen = false;
    trapped = false;
    el.removeAttribute("aria-modal");
    delete el.dataset.sheet;
    lock(false);
    el.inert = true;
    el.style.pointerEvents = "none";
    const gone = onGone;
    onGone = null;
    const finish = () => {
      if (!isOpen && el.isConnected) el.remove();
      if (leaving) {
        const g = leaving;
        leaving = null;
        g();
      }
    };
    leaving = gone;
    if (desktop.matches || reduce.matches) {
      stop();
      el.remove();
      finish();
    } else {
      go(H + 24, 0, tapDamping(), finish);
    }
    const back = opener;
    const cb = onClose;
    opener = null;
    onClose = null;
    // Focus goes back to what opened the panel. A panel opened by a finger or a mouse gives it back without a focus ring.
    const focusOpts = byKeyboard ? { preventScroll: true } : { preventScroll: true, focusVisible: false };
    const refocus = (target) => {
      // A key pressed while a square holds focus would turn its ring on; a panel opened by a finger puts the focus back quietly.
      if (!byKeyboard && document.activeElement === target) target.blur();
      target.focus(focusOpts);
    };
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (back && back.isConnected) {
      refocus(back);
      // A press outside also moves focus to the page when it ends; put it back once that press is over.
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
      close();
    }
  });
  const FOCUSABLE =
    'a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';
  document.addEventListener(
    "keydown",
    (e) => {
      if (e.key !== "Tab" || !isOpen || !trapped) return;
      const items = [...el.querySelectorAll(FOCUSABLE)].filter((x) => x.getClientRects().length > 0);
      if (!items.length) return e.preventDefault();
      const active = document.activeElement;
      const inside = el.contains(active);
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
  document.addEventListener("pointerdown", (e) => {
    if (!isOpen || el.contains(e.target) || keepOpen(e.target)) return;
    close();
  }, true);

  return {
    open,
    close,
    get isOpen() {
      return isOpen;
    },
  };
}
