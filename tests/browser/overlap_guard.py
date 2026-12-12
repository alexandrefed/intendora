"""Nothing is drawn on top of anything else: a guard that reads the live page. Not a test file (pytest does not collect it).

    overlaps(page)   every pair of visible things that carry content (text, keys, fields, pictures, icons, squares) whose boxes
                     cross by more than 2 px both ways, when neither holds the other in the DOM and the pair is not a designed
                     layering (ALLOWED below). A line is a dict: `a`, `b` (each tag, class, text, box) and `key` (a readable summary).
    clipped(page)    every box that cuts its own text off: a hidden or clipped overflow with more text than room and no ellipsis.

The owner's rule: two different things are never drawn in the same place at the same time. Every entry of ALLOWED says why a pair is meant.
"""

# A designed layering: (selector, other, kind, why). The pair is meant when one side is inside `selector` and the other is `other`:
#   over    the first side is really on top of the other one at the crossing (the other is outside it): a layer laid over the page.
#   inside  both sit in the same square or key: a badge or an icon on its own square's face.
#   travel  one side is in the 9x9 and the other in the 3x3 while an animation of either view runs or the pressed Goal is going down.
#   dim     one side is at 30% opacity or less: dimmed behind, or just starting to fade in.
#   stuck   the first side sticks or is fixed, and the page is scrolled: content moves under a bar by design.
#   pair    the two things themselves (not what they hold) are this pair: a key on the coloured band it belongs to.
ALLOWED = [
    (
        "[role=dialog], .sheet, .cardlayer, #confirm",
        "*",
        "over",
        "a card, sheet or dialog (with its bars) is laid over a page that a dim layer makes inert",
    ),
    ("#notice, #problem", "*", "over", "a notice is laid over the top of the page for a few seconds"),
    ("#main-menu, [role=menu]", "*", "over", "the menu is laid over the page like a sheet"),
    (".badge, .count, [data-count]", "*", "inside", "a count badge sits on its own square or key"),
    ("button.x, button.x svg", ".band", "pair", "a card's close key sits on the coloured band of the card's head"),
    (
        "9x9:3x3",
        "*",
        "travel",
        "the pillar is pressed like a key and the view travels to its block: the owner's design, confirmed 12 Dec 2026 (only a pair of one thing from the 9x9 and one from the 3x3, and only while that movement runs)",
    ),
    (
        "opacity:<=0.3",
        "*",
        "dim",
        "a thing at 30% or less is a dimmed backdrop (or a fade not yet seen): the page dims under a card or a block that opens over it",
    ),
    (
        "position:sticky|fixed",
        "*",
        "stuck",
        "a bar that sticks or is fixed passes over content scrolled beneath it (only once something is scrolled)",
    ),
    ("svg, img", "*", "inside", "an icon sits on the face of its own square or key"),
]
CONTAINER = "[data-cell], [data-node], .sq, button, [role=button], [role=menuitem]"  # the outermost match is the thing's own square or key

FIND = r"""([allowed, container]) => {
  const scrolled = scrollY > 0 || [...document.querySelectorAll('*')].some((e) => e.scrollTop > 0);
  const none = [...document.querySelectorAll('*')].filter((e) => getComputedStyle(e).pointerEvents === 'none');
  none.forEach((e) => e.style.setProperty('pointer-events', 'auto', 'important'));  // so elementFromPoint sees what is painted, not what takes taps
  const vw = innerWidth, vh = innerHeight, items = [];
  const label = (e) => ({tag: e.tagName.toLowerCase(), cls: String(e.getAttribute('class') || '').slice(0, 50),
                         text: (e.innerText || e.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 40)});
  const opacity = (e) => { let o = 1; for (let n = e; n && n.nodeType === 1; n = n.parentElement) o *= parseFloat(getComputedStyle(n).opacity); return o; };
  const shown = (e) => {  // painted: shown, not transparent along its chain, not the visually-hidden idiom (a 1 px clipped box)
    if (!e.checkVisibility({checkVisibilityCSS: true})) return false;
    const c = getComputedStyle(e);
    return opacity(e) > 0.05 && !/^rect\(0(px)?,? 0(px)?,? 0(px)?,? 0(px)?\)$/.test(c.clip) && !/^inset\((50|100)%/.test(c.clipPath);
  };
  const clip = (e, r, own) => {  // the part of a box that is inside the window and every clipping ancestor
    let [l, t, rr, b] = [Math.max(r.left, 0), Math.max(r.top, 0), Math.min(r.right, vw), Math.min(r.bottom, vh)];
    for (let n = own ? e : e.parentElement; n; n = n.parentElement) {
      const s = getComputedStyle(n); if (s.overflowX === 'visible' && s.overflowY === 'visible') continue;
      const c = n.getBoundingClientRect(); [l, t, rr, b] = [Math.max(l, c.left), Math.max(t, c.top), Math.min(rr, c.right), Math.min(b, c.bottom)];
    }
    return rr - l > 1 && b - t > 1 ? {l, t, r: rr, b} : null;
  };
  const paints = (e) => {  // a bare hit-target (no fill, no edge, no shadow) is not a thing: its words and icons are read on their own
    if (/^(INPUT|SELECT|TEXTAREA|IMG|svg)$/.test(e.tagName)) return true;
    const c = getComputedStyle(e), clear = (v) => /^rgba\(.*, 0\)$|^transparent$/.test(v);
    return !clear(c.backgroundColor) || c.backgroundImage !== 'none' || c.boxShadow !== 'none' || (parseFloat(c.borderTopWidth) > 0 && !clear(c.borderTopColor));
  };
  const add = (e, r, shrink, own) => {
    if (!shown(e) || r.width < 1 || r.height < 1) return;
    const k = clip(e, {left: r.left, top: r.top + shrink, right: r.right, bottom: r.bottom - shrink}, own);
    if (k) items.push({e, k, o: opacity(e)});
  };
  document.querySelectorAll('button, input, select, textarea, img, svg, [role=button], [role=gridcell], [data-cell], .sq')
    .forEach((e) => { if (!e.parentElement.closest('svg') && paints(e)) add(e, e.getBoundingClientRect(), 0); });
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t; (t = walk.nextNode());) {
    if (!t.nodeValue.trim() || t.parentElement.closest('script, style, svg')) continue;
    const range = document.createRange(); range.selectNodeContents(t);
    for (const r of range.getClientRects()) add(t.parentElement, r, r.height * 0.15, true);  // ink sits inside the line box
  }
  const sticks = (n) => { for (; n; n = n.parentElement) if (/^(sticky|fixed)$/.test(getComputedStyle(n).position)) return n; return null; };
  const ok = (P, Q, cx, cy) => allowed.some(([x, y, kind]) => {
    if (kind === 'dim') return Math.min(P.o, Q.o) <= 0.3;
    const [p, q] = [P.e, Q.e];
    return [[p, q], [q, p]].some(([a, b]) => {
    if (kind === 'travel') {
      const [x1, x2] = [document.querySelector('.board'), document.querySelector('.blockwrap')];
      return !!x1 && !!x2 && (x1.getAnimations().length > 0 || x2.getAnimations().length > 0 || !!document.querySelector('.moving')) && ((x1.contains(a) && x2.contains(b)) || (x2.contains(a) && x1.contains(b)));
    }
    if (kind === 'stuck') { const m = sticks(a); return scrolled && !!m && !m.contains(b); }
    if (!a.closest(x) || (y !== '*' && !b.closest(y))) return false;
    if (kind === 'pair') return a.matches(x) && b.matches(y);
    if (kind === 'inside') {  // the same outermost square or key
      const own = (n) => { let r = null; for (let m = n.closest(container); m; m = m.parentElement && m.parentElement.closest(container)) r = m; return r; };
      return own(a) && own(a) === own(b);
    }
    const top = document.elementFromPoint(cx, cy);  // really on top here, and the other thing is not part of it
    return !b.closest(x) && !!top && !!top.closest(x);
  }); });
  const solid = (n) => { const c = getComputedStyle(n), m = /^rgba?\(.*?,.*?,.*?(?:,\s*([\d.]+))?\)$/.exec(c.backgroundColor);
    return opacity(n) >= 0.95 && ((m && (m[1] === undefined || parseFloat(m[1]) >= 0.95)) || c.backgroundImage !== 'none'); };
  const hidden = (p, q, cx, cy) => {  // the lower of the two is covered here by a third, solid thing: only one of them is drawn at this point
    const stack = document.elementsFromPoint(cx, cy), at = (x) => stack.findIndex((n) => x.e.contains(n));
    const [i, j] = [at(p), at(q)];
    return i < 0 || j < 0 || stack.slice(0, Math.max(i, j)).some((n) => !p.e.contains(n) && !q.e.contains(n) && !n.contains(p.e) && !n.contains(q.e) && solid(n));
  };
  const out = [], seen = new Set();
  for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) {
    const [p, q] = [items[i], items[j]];
    if (p.e === q.e || p.e.contains(q.e) || q.e.contains(p.e)) continue;
    const w = Math.min(p.k.r, q.k.r) - Math.max(p.k.l, q.k.l), h = Math.min(p.k.b, q.k.b) - Math.max(p.k.t, q.k.t);
    if (w <= 2 || h <= 2) continue;
    const cx = Math.max(p.k.l, q.k.l) + w / 2, cy = Math.max(p.k.t, q.k.t) + h / 2;
    if (hidden(p, q, cx, cy) || ok(p, q, cx, cy)) continue;
    const box = (k) => [k.l, k.t, k.r, k.b].map(Math.round);
    const a = {...label(p.e), box: box(p.k)}, b = {...label(q.e), box: box(q.k)};
    const key = `${a.tag}.${a.cls} "${a.text}" over ${b.tag}.${b.cls} "${b.text}"`;
    if (!seen.has(key)) { seen.add(key); out.push({a, b, key, boxes: `${a.box} and ${b.box}`}); }
  }
  none.forEach((e) => e.style.removeProperty('pointer-events'));
  return out;
}"""

CUT = r"""() => [...document.querySelectorAll('body *')].filter((e) => {
  const s = getComputedStyle(e), hid = (v) => v === 'hidden' || v === 'clip';
  if (!e.checkVisibility({checkVisibilityCSS: true}) || e.clientWidth < 2 || !(e.innerText || '').trim() || /^rect\(0/.test(s.clip) || s.textOverflow === 'ellipsis' || s.getPropertyValue('-webkit-line-clamp') !== 'none') return false;
  return (hid(s.overflowX) && e.scrollWidth > e.clientWidth + 1) || (hid(s.overflowY) && e.scrollHeight > e.clientHeight + 1);
}).map((e) => `${e.tagName.toLowerCase()}.${String(e.getAttribute('class') || '').slice(0, 50)} "${e.innerText.trim().replace(/\s+/g, ' ').slice(0, 40)}" `
  + `${e.scrollWidth}x${e.scrollHeight} in ${e.clientWidth}x${e.clientHeight}`)"""


MARK = """() => { let n = 0; document.querySelectorAll('*').forEach((e) => { e.removeAttribute('data-og');
  if (e.scrollHeight > e.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(e).overflowY) && e.checkVisibility()) e.setAttribute('data-og', n++); }); return n; }"""
STEPS = """(i) => { const e = i < 0 ? document.scrollingElement : document.querySelector(`[data-og="${i}"]`);
  const max = e.scrollHeight - e.clientHeight, step = Math.max(e.clientHeight * 0.7, 100), out = [];
  for (let y = 0; y < max; y += step) out.push(Math.round(y)); out.push(Math.max(max, 0)); return out; }"""
SCROLL = '([i, y]) => (i < 0 ? document.scrollingElement : document.querySelector(`[data-og="${i}"]`)).scrollTo(0, y)'


def overlaps(page, allowed=ALLOWED):
    """Every offending pair, with the page and each scrolling box swept top to bottom so the whole screen is read, not its first view."""
    found, rules = {}, [[list(a[:3]) for a in allowed], CONTAINER]
    count = page.evaluate(MARK)
    try:
        for i in range(-1, count):
            for y in page.evaluate(STEPS, i):
                page.evaluate(SCROLL, [i, y])
                for o in page.evaluate(FIND, rules):
                    found.setdefault(o["key"], o)
            page.evaluate(SCROLL, [i, 0])
    finally:
        page.evaluate("document.querySelectorAll('[data-og]').forEach((e) => e.removeAttribute('data-og'))")
    return list(found.values())


def clipped(page):
    return page.evaluate(CUT)
