"""Guards for what a person sees on a screen: two helpers that read the live page. Not a test file (pytest does not collect it).

    find_internal(text)      pure: the internal words found in a piece of text, each with 40 characters around it
    internal_text(page)      the internal text visible on the page: `main` and every open sheet, dialog, menu and notice
    untappable_keys(page, check_size=True)    every key inside the viewport that is under 44 px tall (touch size only; overview squares exempt), or that something else is drawn over at its centre

Both return a list of readable lines, empty when the screen is clean. A caller decides what a line costs: see `test_page_guards.py`, which fails on them.

Rules read from the walks (29 Nov): a raw handle (`new:5.3.1`, `g-1a2b3c4d`), an unfilled slot (`[centre goal]`), `PLACEHOLDER`, a stray `.?`, `undefined`, `null`, `NaN` or
`[object Object]` is never meant for a person; a key is at least 44 px tall and nothing covers it. A key scrolled out of the viewport is skipped (a sticky bar scrolls it clear by design).
"""

import re

MIN_KEY = 44
AROUND = 40
INTERNAL = re.compile(
    r"\bnew:\d+(?:\.\d+)*"
    r"|\b[gmqsh]-[a-z0-9]{8}\b"
    r"|\[(?:centre goal|related goal|test of done|date)\]"
    r"|PLACEHOLDER"
    r"|\.\?"
    r"|\bundefined\b|\bnull\b|\bNaN\b"
    r"|\[object Object\]"
)

# What a person can read: the page's main area plus anything laid over it (a sheet, a dialog, the menu, the notices).
READ_ROOTS = "main, [role='dialog'], [role='menu'], #main-menu, #notice, #problem, #setup, #keep"

VISIBLE_TEXT = (
    """() => {
  const seen = new Set(), out = [];
  const shown = (e) => e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true});
  for (const root of document.querySelectorAll(%r)) {
    if (!shown(root) || seen.has(root)) continue;
    seen.add(root);
    out.push(root.innerText || '');
  }
  return out;
}"""  # noqa: UP031
    % READ_ROOTS
)

KEYS = """({min, size}) => {
  const sel = "button, a[href], [role='button']";
  const layers = [...document.querySelectorAll("[role='dialog'], [role='menu'], #main-menu")]
    .filter((e) => e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}));
  // With a sheet or menu open, what lies behind it is not reachable and is not judged: only the layer and the notices are.
  const roots = layers.length ? [...layers, ...document.querySelectorAll('.notices')] : [document.body];
  const vw = window.innerWidth, vh = window.innerHeight;
  const name = (e) => (e.getAttribute('aria-label') || e.innerText || e.dataset.action || e.id || e.className || e.tagName)
    .toString().replace(/\\s+/g, ' ').trim().slice(0, 40);
  const describe = (e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\\s+/).join('.') : '');
  const seen = new Set(), out = [];
  for (const root of roots) for (const k of root.querySelectorAll(sel)) {
    if (seen.has(k)) continue;
    seen.add(k);
    if (!k.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) continue;
    const r = k.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    if (cx < 0 || cy < 0 || cx > vw || cy > vh) continue; // scrolled out of view
    // a key scrolled out of view inside its own scroller (Today's row of keys slides sideways) is not on screen either: only along an axis its box really scrolls on.
    // A key cut by a box that merely hides its overflow cannot be reached, so it is still checked and reported.
    let clipped = false;
    for (let up = k.parentElement; up && up !== document.body; up = up.parentElement) {
      const o = getComputedStyle(up);
      const c = up.getBoundingClientRect();
      const scrollsX = (o.overflowX === 'scroll' || o.overflowX === 'auto') && up.scrollWidth > up.clientWidth;
      const scrollsY = (o.overflowY === 'scroll' || o.overflowY === 'auto') && up.scrollHeight > up.clientHeight;
      if ((scrollsX && (cx < c.left || cx > c.right)) || (scrollsY && (cy < c.top || cy > c.bottom))) { clipped = true; break; }
    }
    if (clipped) continue;
    const faults = [];
    // the squares of the overview are the design's reference tile (about 37.8 px on a phone), not keys under the size rule; a cover over one still counts
    const tile = k.closest('[data-view="overview"] [role="gridcell"]');
    if (size && !tile && r.height < min - 0.5) faults.push('only ' + Math.round(r.height) + ' px tall');
    const top = document.elementFromPoint(cx, cy);
    if (top && top !== k && !k.contains(top)) faults.push('covered by ' + describe(top));
    if (faults.length) out.push({name: name(k), w: Math.round(r.width), h: Math.round(r.height), faults});
  }
  return out;
}"""


def find_internal(text):
    """Every internal word in `text`, with 40 characters around it, once each, in reading order."""
    flat = " ".join(text.split())
    found = []
    for m in INTERNAL.finditer(flat):
        line = f"{m.group(0)!r} in ...{flat[max(0, m.start() - AROUND) : m.end() + AROUND]}..."
        if line not in found:
            found.append(line)
    return found


def internal_text(page):
    found = []
    for text in page.evaluate(VISIBLE_TEXT):
        for line in find_internal(text):
            if line not in found:
                found.append(line)
    return found


def untappable_keys(page, check_size=True):
    """Keys in the viewport that are covered, and (when `check_size`) under 44 px tall. The size rule is for touch (390x844): at desktop size a caller passes
    `check_size=False` and reports sizes separately. Overview squares (`[role=gridcell]`) are exempt from the size rule: they are the design's reference tile."""
    return [
        f"{k['name']!r} {k['w']}x{k['h']} px: " + "; ".join(k["faults"])
        for k in page.evaluate(KEYS, {"min": MIN_KEY, "size": check_size})
    ]
