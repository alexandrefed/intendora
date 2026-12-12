"""The visual walk: one analyser that reads a live page and a walker that puts every surface on show. Not a test file (pytest does not collect it).

BROWSER TEST MACHINE ONLY: the test that uses it is marked `browser` and skipped unless INTENDORA_BROWSER=1.

`ANALYSE` (JavaScript, run in the page) measures what a person would see and returns the faults as plain dicts:
  overlap    two elements that both hold text or an icon, neither inside the other, whose painted boxes intersect by more than 1 px each way
  clipped    an element with its own text whose content is larger than its box (hidden, clipped or spilling)
  tiny       text under 11 px
  covered    a sticky or fixed element whose painted parts lie over a key or a line of text (the topmost thing at the meeting point is the sticky one)
  bare       a visible button, select, input or textarea that wears the browser's own look (same border and background, or same font family and border, as a fresh one)
  contrast   text under 4.5:1 (3:1 for text of 18.66 px bold, 24 px, and for icons) against the pixels really behind it
Every fault carries `owner`: "" for the faults this test holds to account, and a letter ("a", "b", "c", "d") for a fault found only inside a part another builder owns.
The owner is a region, never a rule: a fault belongs to a letter only when every element it names lies inside that region.

`INTENDED_OVERLAYS` is the written list of overlaps that are the design, each with its reason.
`walk(...)` returns every fault of every surface of one combination (grid, size, colour scheme); `states(...)` names the surfaces.
"""

import base64
import contextlib
import datetime
import socket
import tempfile
import threading
from zoneinfo import ZoneInfo

import pytest
from support_page_steps import DESKTOP, PHONE, Page
from support_polling import poll_until

from conftest import mod

# What a person sees on purpose, so it is never a fault. Each entry is a selector: an overlap in which either element sits inside it is skipped.
# (Also by design, in the contrast rule: the icon of a parked, resting or empty square is quiet, at low contrast, as the look's decision says.)
INTENDED_OVERLAYS = [
    (".badge", "the count badge sits on its key's corner by design"),
    (".pd", "the progress drawing (the ring that closes) is drawn around the key's icon by design"),
    (".mk-fold", "the folded corner of a Milestone lies over the square's top right corner by design"),
    ("[aria-hidden='true'].shadow", "a pressed key's shadow is drawn behind the key, not text"),
]

# The regions other builders own. A fault is left to an owner only when all of its elements are inside the region.
OWNER_REGIONS = [
    (
        "b",
        ".tray, .legend, .c-left, .tools, .why-column, .why-line",
    ),  # the Today tray under the board: its layout, keys, legend, why column and the board's tools
    (
        "c",
        "[data-drawings-row], .drawings-pick, [data-pick='drawings']",
    ),  # the progress drawings and the Settings row for them
    ("d", "[role='dialog'] .panel"),  # (the side sheet is gone: the card replaced it)
    (
        "a",
        ".board .sq, .board [role='gridcell'], .tile, .wc-sq, .mini.sq, .stage .sq, .why-column .sq, .setup-pic .sq, .sheet .sq, .tk .sq",
    ),
]

ANALYSE = r"""
({intended, regions, pos}) => {
  const out = [];
  const shown = (e) => e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true});
  const layers = [...document.querySelectorAll("[role='dialog'], [role='menu'], #main-menu")].filter(shown);
  const roots = layers.length ? [...layers, ...document.querySelectorAll('.notices')] : [document.body];
  const inRoots = (e) => roots.some((r) => r.contains(e));
  const num = (v) => parseFloat(v) || 0;
  const describe = (e) => {
    const cls = typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).slice(0, 3).join('.') : '';
    const txt = (e.getAttribute && (e.getAttribute('aria-label') || '')) || (e.innerText || e.textContent || '');
    return e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + cls + ' "' + txt.replace(/\s+/g, ' ').trim().slice(0, 28) + '"';
  };
  const box = (r) => [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)];
  const ownerOf = (e) => {
    const row = e.closest('.skey.low');
    if (row && /^\s*Drawings in the squares/.test(row.textContent)) return 'c'; // the Settings row for the progress drawings
    for (const [letter, sel] of regions) if (e.closest(sel)) return letter;
    return '';
  };
  const ownerOfAll = (...els) => {
    const letters = els.map(ownerOf);
    if (letters.some((l) => l === '')) return ''; // a part nobody owns is in it: the fault is this test's to hold
    for (const l of ['b', 'd', 'c', 'a']) if (letters.includes(l)) return l; // all inside parts others rebuild: the first of them owns it
  };
  // the part of the viewport a box can really be seen in: cut by every ancestor that hides, clips or scrolls its overflow
  const visibleRect = (e, r) => {
    let l = Math.max(0, r.left), t = Math.max(0, r.top), rt = Math.min(innerWidth, r.right), b = Math.min(innerHeight, r.bottom);
    for (let up = e.parentElement; up && up !== document.documentElement; up = up.parentElement) {
      const cs = getComputedStyle(up);
      const c = up.getBoundingClientRect();
      if (cs.overflowX !== 'visible') { l = Math.max(l, c.left); rt = Math.min(rt, c.right); }
      if (cs.overflowY !== 'visible') { t = Math.max(t, c.top); b = Math.min(b, c.bottom); }
    }
    return rt - l > 0 && b - t > 0 ? {left: l, top: t, right: rt, bottom: b, width: rt - l, height: b - t} : null;
  };

  // A bar that holds its own opaque ground (alpha 0.9 or more) and is stuck to one edge lets the page scroll under it: that is how a bar works, so what lies beneath it
  // is a fault only at the scroll end where it can never move out (the first rows under a top bar at the top, the last rows over a bottom bar at the bottom).
  const grounded = (cs) => alphaOf(cs.backgroundColor) >= 0.9 || /gradient/.test(cs.backgroundImage); // a ground of one colour, or a gradient (the slab and its fade)
  const alphaOf = (c) => { const m = c.match(/[\d.]+/g) || []; return c === 'transparent' ? 0 : m.length > 3 ? parseFloat(m[3]) : 1; };
  const stuck = (e) => { // the opaque holder of `e` that is inside a sticky or fixed part, when the page is scrolled so that `e` is under it by design
    let holder = null, sticky = null;
    for (let up = e; up && up !== document.body; up = up.parentElement) {
      const cs = getComputedStyle(up);
      if (!holder && grounded(cs)) holder = up;
      if (cs.position === 'sticky' || cs.position === 'fixed') { sticky = up; break; }
    }
    if (!holder || !sticky) return false;
    const cs = getComputedStyle(sticky);
    const top = cs.top !== 'auto', bottom = cs.bottom !== 'auto';
    if (top && !bottom) return pos > 0;
    if (bottom && !top) return pos < 1;
    return false;
  };
  const items = []; // every element that holds text or is an icon
  const all = [];
  for (const root of roots) for (const e of root.querySelectorAll('*')) all.push(e);
  for (const e of new Set(all)) {
    if (['SCRIPT', 'STYLE', 'TEMPLATE', 'NOSCRIPT', 'OPTION', 'HEAD'].includes(e.tagName)) continue;
    if (e.closest('svg') && e.tagName.toLowerCase() !== 'svg') continue;
    if (!shown(e)) continue;
    const own = e.getBoundingClientRect();
    if ((own.width < 2 || own.height < 2) && getComputedStyle(e).overflow !== 'visible') continue; // text kept for screen readers only (a 1 px box that clips itself) is not on show
    const isSvg = e.tagName.toLowerCase() === 'svg';
    let rects = [];
    if (isSvg) {
      const r = e.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) rects = [r];
    } else {
      for (const n of e.childNodes) {
        if (n.nodeType !== 3 || !n.textContent.trim()) continue;
        const rg = document.createRange();
        rg.selectNodeContents(n);
        for (const r of rg.getClientRects()) if (r.width > 0 && r.height > 0) rects.push(r);
      }
    }
    if (!rects.length) continue;
    const vis = rects.map((r) => visibleRect(e, r)).filter((r) => r && r.width >= 2 && r.height >= 2);
    if (!vis.length) continue;
    const area = (list) => list.reduce((n, r) => n + r.width * r.height, 0);
    items.push({e, rects: vis, svg: isSvg, part: area(vis) / area(rects)});
  }
  const intendedHit = (e) => intended.find(([sel]) => e.closest(sel));

  // ---- overlap
  for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) {
    const A = items[i], B = items[j];
    if (A.e.contains(B.e) || B.e.contains(A.e)) continue;
    if (intendedHit(A.e) || intendedHit(B.e)) continue;
    if (stuck(A.e) || stuck(B.e)) continue;
    if (layers.some((l) => l.contains(A.e)) !== layers.some((l) => l.contains(B.e)) && !A.e.closest('.notice') && !B.e.closest('.notice')) continue; // what lies behind an open sheet or menu is not seen
    for (const ra of A.rects) {
      const rb = B.rects.find((r) => Math.min(ra.right, r.right) - Math.max(ra.left, r.left) > 1 && Math.min(ra.bottom, r.bottom) - Math.max(ra.top, r.top) > 1);
      if (rb) {
        out.push({rule: 'overlap', a: describe(A.e), abox: box(ra), b: describe(B.e), bbox: box(rb), owner: ownerOfAll(A.e, B.e)});
        break;
      }
    }
  }

  // ---- text larger than its box, and tiny text
  for (const {e, svg} of items) {
    if (svg) continue;
    const cs = getComputedStyle(e);
    const own = [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (!own) continue;
    const fs = num(cs.fontSize);
    if (fs < 11) out.push({rule: 'tiny', a: describe(e), abox: box(e.getBoundingClientRect()), detail: fs + ' px', owner: ownerOfAll(e)});
    if (cs.display === 'inline' || ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.tagName)) continue;
    const eb = e.getBoundingClientRect();
    if (eb.width <= 2 && eb.height <= 2) continue; // a heading kept for a screen reader only
    if (cs.overflowX === 'auto' || cs.overflowX === 'scroll' || cs.overflowY === 'auto' || cs.overflowY === 'scroll') continue;
    if (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1) {
      out.push({rule: 'clipped', a: describe(e), abox: box(e.getBoundingClientRect()), detail: 'content ' + e.scrollWidth + 'x' + e.scrollHeight + ' in box ' + e.clientWidth + 'x' + e.clientHeight, owner: ownerOfAll(e)});
    }
  }

  // ---- a sticky or fixed element over a key or a line of text
  const sticky = [...document.querySelectorAll('body *')].filter((e) => {
    if (!shown(e) || layers.some((l) => l === e || l.contains(e))) return false;
    const p = getComputedStyle(e).position;
    return p === 'sticky' || p === 'fixed';
  });
  const stuckParts = [...document.querySelectorAll('body *')].filter((e) => shown(e) && ['sticky', 'fixed'].includes(getComputedStyle(e).position)); // every sticky part, the card's band too
  const targets = [...document.querySelectorAll("button, a[href], [role='button'], input, select, textarea")].filter((e) => shown(e) && inRoots(e)).map((e) => ({e, r: e.getBoundingClientRect()}));
  for (const it of items) if (!it.svg) targets.push({e: it.e, r: it.rects[0]});
  for (const S of sticky) {
    if (layers.some((l) => S.contains(l))) continue; // the dimming layer of a card or picker covers the page behind it on purpose
    const paint = [];
    const cs = getComputedStyle(S);
    const sTop = cs.top !== 'auto', sBottom = cs.bottom !== 'auto';
    if (alphaOf(cs.backgroundColor) > 0.5 || cs.boxShadow !== 'none') paint.push(S.getBoundingClientRect());
    for (const d of S.querySelectorAll('*')) {
      if (!shown(d)) continue;
      const it = items.find((x) => x.e === d);
      const dcs = getComputedStyle(d);
      if (it) { if (!stuck(d)) paint.push(...it.rects); }
      else if (dcs.backgroundColor !== 'rgba(0, 0, 0, 0)' || dcs.boxShadow !== 'none') {
        if (grounded(dcs) && ((sTop && !sBottom && pos > 0) || (sBottom && !sTop && pos < 1))) continue;
        paint.push(d.getBoundingClientRect());
      }
    }
    if (grounded(cs) && ((sTop && !sBottom && pos > 0) || (sBottom && !sTop && pos < 1))) paint.length = 0;
    const done = new Set();
    for (const T of targets) {
      if (S.contains(T.e) || T.e.contains(S)) continue;
      for (const P of paint) {
        const l = Math.max(P.left, T.r.left), r = Math.min(P.right, T.r.right), t = Math.max(P.top, T.r.top), b = Math.min(P.bottom, T.r.bottom);
        if (r - l <= 1 || b - t <= 1) continue;
        const x = (l + r) / 2, y = (t + b) / 2;
        if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) continue;
        const top = document.elementFromPoint(x, y);
        if (top && S.contains(top) && !T.e.contains(top)) {
          const key = S === T.e ? '' : describe(T.e);
          if (done.has(key)) break;
          done.add(key);
          out.push({rule: 'covered', a: describe(S), abox: box(S.getBoundingClientRect()), b: describe(T.e), bbox: box(T.r), owner: S.matches('.side') ? ownerOf(T.e) : ownerOfAll(S, T.e)});
          break;
        }
      }
    }
  }

  // ---- a control in the browser's own look
  const frame = document.createElement('iframe');
  frame.style.cssText = 'position:fixed;left:-9999px;width:10px;height:10px';
  document.body.appendChild(frame);
  const fd = frame.contentDocument;
  const defaults = {};
  const defaultOf = (e) => {
    const key = e.tagName + ':' + (e.type || '');
    if (!defaults[key]) {
      const d = fd.createElement(e.tagName.toLowerCase());
      if (e.tagName === 'INPUT') d.type = e.type;
      fd.body.appendChild(d);
      const s = frame.contentWindow.getComputedStyle(d);
      defaults[key] = {font: s.fontFamily, border: [s.borderTopStyle, s.borderTopWidth, s.borderTopColor].join(' '), bg: s.backgroundColor};
    }
    return defaults[key];
  };
  for (const e of document.querySelectorAll('button, select, input, textarea')) {
    if (!shown(e) || !inRoots(e)) continue;
    if (e.tagName === 'INPUT' && ['hidden', 'file'].includes(e.type)) continue;
    const r = e.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) continue;
    const s = getComputedStyle(e);
    if (e.tagName === 'INPUT' && ['checkbox', 'radio'].includes(e.type)) {
      if (s.appearance !== 'none' && s.webkitAppearance !== 'none') out.push({rule: 'bare', a: describe(e), abox: box(r), detail: 'the browser checkbox or radio', owner: ownerOfAll(e)});
      continue;
    }
    const d = defaultOf(e);
    const border = [s.borderTopStyle, s.borderTopWidth, s.borderTopColor].join(' ');
    const sameFont = s.fontFamily === d.font, sameBorder = border === d.border, sameBg = s.backgroundColor === d.bg;
    const insetLook = ['inset', 'outset', 'groove', 'ridge'].includes(s.borderTopStyle) && num(s.borderTopWidth) > 0;
    if ((sameBorder && sameBg) || (sameFont && sameBorder) || insetLook) {
      out.push({rule: 'bare', a: describe(e), abox: box(r), detail: 'font ' + (sameFont ? 'default' : 'own') + ', border ' + (sameBorder ? 'default' : s.borderTopStyle) + ', background ' + (sameBg ? 'default' : 'own'), owner: ownerOfAll(e)});
    }
  }
  frame.remove();

  // ---- a sideways scroller that hides part of what it holds with no cue (no scrollbar, no fade): the person cannot know the rest is there
  for (const e of document.querySelectorAll('body *')) {
    if (!shown(e) || !inRoots(e)) continue;
    const cs = getComputedStyle(e);
    if (!['auto', 'scroll'].includes(cs.overflowX) || e.scrollWidth <= e.clientWidth + 1) continue;
    const bare = cs.scrollbarWidth === 'none' || getComputedStyle(e, '::-webkit-scrollbar').display === 'none';
    if (bare) out.push({rule: 'hidden', a: describe(e), abox: box(e.getBoundingClientRect()), detail: 'holds ' + e.scrollWidth + ' px in ' + e.clientWidth + ' px with no scrollbar', owner: ownerOf(e)});
  }

  // ---- the card: no neighbour card lies over any part of it, and its one key and its More key are whole, in view and the topmost thing at their centre
  const cardEl = document.querySelector('[role="dialog"].sheet');
  if (cardEl && shown(cardEl) && cardEl.querySelector('.in') && !cardEl.querySelector('.rows.more[data-open]')) { // with More open its key row has scrolled away by design
    const cr = cardEl.getBoundingClientRect();
    const scroller = cardEl.querySelector('.in').getBoundingClientRect();
    for (const n of document.querySelectorAll('.cardlayer .nbr')) {
      const b = n.getBoundingClientRect();
      if (shown(n) && b.width && b.height && b.left < cr.right - 0.5 && b.right > cr.left + 0.5 && b.top < cr.bottom - 0.5 && b.bottom > cr.top + 0.5) out.push({rule: 'covered', a: describe(n), abox: box(b), detail: 'a neighbour card lies over the card', owner: ownerOf(n)});
    }
    for (const sel of ['[data-primary]', '[data-more]']) {
      const k = cardEl.querySelector(sel);
      if (!k || !shown(k)) continue;
      const b = k.getBoundingClientRect();
      const at = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
      const whole = b.top >= scroller.top - 0.5 && b.bottom <= scroller.bottom + 0.5 && b.top >= -0.5 && b.bottom <= innerHeight + 0.5;
      if (!whole || !at || !(at === k || k.contains(at))) out.push({rule: 'covered', a: describe(k), abox: box(b), detail: 'the card\'s key is not whole in view or something lies over it', owner: ownerOf(k)});
    }
  }

  // ---- the items the contrast pass will sample (colour, size, weight, the box)
  const toSample = [];
  for (const {e, rects, svg, part} of items) {
    if (part < 0.9) continue; // cut by a scroller's edge: the part that shows is not a whole line, and the pixels at its cut are the edge's, not its ground
    const cs = getComputedStyle(e);
    if (e.closest('[disabled], [aria-disabled="true"]')) continue; // a key that cannot be pressed now is not read
    const r0 = rects[0];
    const points = [[0.5, 0.5], [0.1, 0.1], [0.9, 0.1], [0.1, 0.9], [0.9, 0.9]].map(([fx, fy]) => [r0.left + r0.width * fx, r0.top + r0.height * fy]);
    if (points.some(([x, y]) => { const top = document.elementFromPoint(x, y); return top && !(e.contains(top) || top.contains(e)); })) continue; // something else is drawn over part of it: the "covered" rule reports that
    // a line scrolled half under a sticky part (the card's band) is cut by it: what shows is not a whole line, and the pixels at the cut are the band's
    if (stuckParts.some((S) => !S.contains(e) && !e.contains(S) && S.getBoundingClientRect().height > 0 && r0.left < S.getBoundingClientRect().right && r0.right > S.getBoundingClientRect().left && r0.top < S.getBoundingClientRect().bottom + 4 && r0.bottom > S.getBoundingClientRect().top - 4)) continue; // 4 px beyond: the part's own edge and shadow
    // a floating part throws a shadow on what lies just beyond it: the pixels there are not the ground the text was drawn on, so they are not read
    if (sticky.some((S) => !S.contains(e) && !e.contains(S) && r0.left < S.getBoundingClientRect().right + 24 && r0.right > S.getBoundingClientRect().left - 24 && r0.top < S.getBoundingClientRect().bottom + 24 && r0.bottom > S.getBoundingClientRect().top - 24 && S.getBoundingClientRect().height > 0 && [S, ...S.querySelectorAll('*')].some((d) => shown(d) && getComputedStyle(d).boxShadow !== 'none') )) continue;
    // a numbered badge stands over the corner of its square by design (and ignores the pointer): the pixels there are the badge's, not the icon's ground, so an icon it overlaps is not read
    if (svg && [...document.querySelectorAll('.tk-badge')].some((B) => { const q = B.getBoundingClientRect(); return q.width > 0 && r0.left < q.right && r0.right > q.left && r0.top < q.bottom && r0.bottom > q.top; })) continue;
    let op = 1;
    for (let up = e; up && up !== document.documentElement; up = up.parentElement) op *= num(getComputedStyle(up).opacity);
    const fs = num(cs.fontSize), fw = num(cs.fontWeight);
    const large = svg || fs >= 24 || (fs >= 18.66 && fw >= 700);
    const colour = svg ? (cs.fill && cs.fill !== 'none' ? cs.fill : cs.color) : cs.color;
    toSample.push({desc: describe(e), box: box(rects[0]), rect: [rects[0].left, rects[0].top, rects[0].width, rects[0].height], colour, op, need: large ? 3 : 4.5, svg, owner: e.closest('.pf, .sq:has(> .pf)') ? 'c' : e.closest('.mk, .tile, .tray, .sq, .legend, .c-left') ? ownerOfAll(e) : '', quiet: !!e.closest('.parked, .empty, .resting, .flat, [data-state="parked"]')});
  }
  return {faults: out, toSample};
}
"""

# Pass two of the contrast rule: with the text and icons made see-through, the pixels behind each one are sampled from a screenshot.
HIDE_TEXT = """
() => {
  // a constructed sheet: the page's own content security policy refuses an inline <style>
  const sheet = new CSSStyleSheet();
  sheet.replaceSync('* { color: transparent !important; -webkit-text-fill-color: transparent !important; text-shadow: none !important; caret-color: transparent !important; } svg { visibility: hidden !important; }');
  window.__hide = sheet;
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
}
"""
SHOW_TEXT = "() => { document.adoptedStyleSheets = document.adoptedStyleSheets.filter((s) => s !== window.__hide); }"

SAMPLE = r"""
async ({png, items, width}) => {
  const img = new Image();
  img.src = 'data:image/png;base64,' + png;
  await img.decode();
  const c = document.createElement('canvas');
  c.width = img.width; c.height = img.height;
  const g = c.getContext('2d', {willReadFrequently: true});
  g.drawImage(img, 0, 0);
  const k = img.width / width;
  const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  const lum = (r, gg, b) => 0.2126 * lin(r) + 0.7152 * lin(gg) + 0.0722 * lin(b);
  const parse = (s) => { const m = s.match(/[\d.]+/g).map(Number); return [m[0], m[1], m[2], m.length > 3 ? m[3] : 1]; };
  const out = [];
  for (const it of items) {
    const [x, y, w, h] = it.rect;
    const x0 = Math.max(0, Math.floor(x * k)), y0 = Math.max(0, Math.floor(y * k));
    const x1 = Math.min(img.width, Math.ceil((x + w) * k)), y1 = Math.min(img.height, Math.ceil((y + h) * k));
    if (x1 - x0 < 1 || y1 - y0 < 1) continue;
    const data = g.getImageData(x0, y0, x1 - x0, y1 - y0).data;
    const [tr, tg, tb, ta0] = parse(it.colour);
    const ta = ta0 * it.op;
    const ratios = [];
    const step = Math.max(1, Math.floor(Math.sqrt(((x1 - x0) * (y1 - y0)) / 80)));
    for (let yy = 0; yy < y1 - y0; yy += step) for (let xx = 0; xx < x1 - x0; xx += step) {
      const o = (yy * (x1 - x0) + xx) * 4;
      const br = data[o], bg = data[o + 1], bb = data[o + 2];
      const fr = tr * ta + br * (1 - ta), fg = tg * ta + bg * (1 - ta), fb = tb * ta + bb * (1 - ta);
      const L1 = lum(fr, fg, fb), L2 = lum(br, bg, bb);
      ratios.push((Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05));
    }
    ratios.sort((a, b) => a - b);
    const low = ratios[Math.floor(ratios.length * 0.15)];
    out.push({desc: it.desc, box: it.box, ratio: Math.round(low * 100) / 100, need: it.need, owner: it.owner, svg: it.svg, quiet: it.quiet});
  }
  return out;
}
"""

SCROLLERS = r"""
() => {
  const shown = (e) => e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true});
  const list = [document.scrollingElement];
  for (const e of document.querySelectorAll('body *')) {
    const s = getComputedStyle(e);
    if ((s.overflowY === 'auto' || s.overflowY === 'scroll') && e.scrollHeight > e.clientHeight + 4 && shown(e)) list.push(e);
  }
  window.__scrollers = list;
  return list.map((e) => Math.max(0, e.scrollHeight - e.clientHeight));
}
"""
SCROLL_TO = (
    "([i, f]) => { const e = window.__scrollers[i]; e.scrollTop = Math.round((e.scrollHeight - e.clientHeight) * f); }"
)
SETTLED = """() => Promise.race([
  Promise.all(document.getAnimations().map((a) => a.finished.catch(() => {}))).then(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))),
  new Promise((r) => setTimeout(r, 1800)),
])"""


class WalkPage(Page):
    """The page class of the other browser tests, with a colour scheme and without the grid wait of a screen that is not the grid."""

    def __init__(self, browser, url, viewport, scheme):
        self.url = url
        self.phone = viewport is PHONE
        self.context = browser.new_context(
            viewport=viewport,
            has_touch=self.phone,
            is_mobile=self.phone,
            timezone_id="Europe/Lisbon",
            color_scheme=scheme,
        )
        self.page = self.context.new_page()
        self.page.set_default_timeout(12000)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.requests = []
        self.page.on("request", lambda r: self.requests.append(r))
        self.load()


@contextlib.contextmanager
def demo_service(grid):
    """One of the two demo grids (build, doug) under uvicorn, as the demo command serves it, on a day and a clock that never move."""
    uvicorn = pytest.importorskip("uvicorn")
    demo = mod("demo")
    var = demo.pathlib.Path(tempfile.mkdtemp(prefix="visual-walk-"))
    today = datetime.date(2026, 12, 7)
    path = demo.make_copy(grid, today, var)
    zone = ZoneInfo(demo.grid_settings(grid)["time_zone"])
    clock = datetime.datetime(2026, 12, 7, 18, 0, tzinfo=zone)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    store = mod("store").open_store(str(path))
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: clock, demo=grid, demo_var=var)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    assert server.started, "the service did not start"
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()
        import shutil

        shutil.rmtree(var, ignore_errors=True)


_SAMPLERS = {}


def sampler(context):
    """A blank page of the same browser context to read pixels in: the app's own page refuses data: images."""
    if context not in _SAMPLERS or _SAMPLERS[context].is_closed():
        _SAMPLERS[context] = context.new_page()
        _SAMPLERS[context].set_content("<html></html>")
    return _SAMPLERS[context]


def settle(page):
    page.page.evaluate(SETTLED)


LAYOUT_SIGNATURE = """() => JSON.stringify([...document.querySelectorAll('.tray, .legend, .board, .tk-cell, .notices, main, [role=dialog], .wr, .hist')].map((e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map(Math.round); }))"""


def analyse(page, screen):
    """Every fault of the page as it stands, at the top, the middle and the bottom of each thing that scrolls. Returns {key: fault dict}."""
    found = {}
    pg = page.page
    settle(page)
    maxes = pg.evaluate(SCROLLERS)
    plan = [(i, f) for i, m in enumerate(maxes) for f in ((0,) if m <= 0 else (0, 0.5, 1))]
    for i, f in plan:
        pg.evaluate("() => { for (const e of window.__scrollers) e.scrollTop = 0; }")
        pg.evaluate(SCROLL_TO, [i, f])
        pg.evaluate("new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")
        where = f"scroller {i} at {int(f * 100)}%" if len(plan) > 1 else "as it opens"
        # a bar stuck inside the card lets what scrolls under it pass, except at the card's own scroll end: the position that matters is the card's, not the page's
        card_pos = pg.evaluate(
            "() => { const e = document.querySelector('[role=dialog] .in'); return e && e.scrollHeight > e.clientHeight + 1 ? e.scrollTop / (e.scrollHeight - e.clientHeight) : null; }"
        )
        for _try in range(
            6
        ):  # the page can still be moving (a screen sliding in under load): measure only when it held still from the analysis to the picture
            before = pg.evaluate(LAYOUT_SIGNATURE)
            got = pg.evaluate(
                ANALYSE,
                {
                    "intended": [[s, r, None] for s, r in INTENDED_OVERLAYS],
                    "regions": [list(o) for o in OWNER_REGIONS],
                    "pos": card_pos if card_pos is not None else f,
                },
            )
            pg.evaluate(HIDE_TEXT)
            try:
                png = base64.b64encode(pg.screenshot(type="png")).decode()
            finally:
                pg.evaluate(SHOW_TEXT)
            if pg.evaluate(LAYOUT_SIGNATURE) == before:
                break
            pg.wait_for_timeout(300)
        measured = sampler(pg.context).evaluate(
            SAMPLE, {"png": png, "items": got["toSample"], "width": pg.viewport_size["width"]}
        )
        faults = list(got["faults"])
        for m in measured:
            if m["quiet"] and m["svg"]:  # a parked or empty square's icon is quiet by design
                continue
            if m["ratio"] < m["need"]:
                faults.append(
                    {
                        "rule": "contrast",
                        "a": m["desc"],
                        "abox": m["box"],
                        "detail": f"{m['ratio']}:1, needs {m['need']}:1",
                        "owner": m["owner"],
                    }
                )
        for f in faults:
            key = (f["rule"], f["a"], f.get("b", ""), f["owner"])
            if key not in found:
                found[key] = {**f, "screen": screen, "where": where}
    pg.evaluate("() => { for (const e of window.__scrollers || []) e.scrollTop = 0; }")
    return found


def line(f):
    boxes = f"{f['a']} {f['abox']}" + (f" and {f['b']} {f['bbox']}" if f.get("b") else "")
    return f"{f['screen']} ({f['where']}): {f['rule']}: {boxes}" + (f", {f['detail']}" if f.get("detail") else "")


# ---- the surfaces
NAV_ROWS = [
    "why",
    "history",
    "details",
    "confirm_achieved",
    "add_successor",
    "break_down",
    "open_block",
    "open_goal_grid",
]  # (done_yesterday writes at once, so it is left out)
KINDS = {
    "step": ".board [data-type=step]",
    "quest": ".board [data-type=quest]",
    "habit": ".board [data-type=habit]",
    "milestone": ".board [data-type=milestone]:not(.parked)",
    "milestone-parked": ".board [data-type=milestone].parked",
    "goal-main": ".board [data-type=goal].main",
    "goal": ".board [data-type=goal]:not(.main):not(.parked):not(.flat)",
    "goal-parked": ".board [data-type=goal].parked",
    "empty": ".board .sq.empty",
}


def node_of(page, selector):
    return page.page.evaluate("(s) => document.querySelector(s)?.dataset.node || ''", selector)


def go_home(p):
    p.reload()
    settle(p)


def unbroken(p):
    nodes = p.page.evaluate(
        "() => [...document.querySelectorAll('.board [data-type=goal]:not(.parked)')].map((e) => e.dataset.node)"
    )
    for n in nodes:
        p.hit(f'[data-view="overview"] [data-node="{n}"]')
        p.need('[data-view="block"]')
        if p.page.locator(".tile .unbroken").count():
            return
        go_home(p)
    raise AssertionError("no such square: every goal is broken down on this grid")


def walk_sheets(p, grid, size, scheme, visit, unreached):
    """Every kind of square opened as a card, and each card's own sub-screens, each one once."""
    seen_rows = set()
    for kind, sel in KINDS.items():
        go_home(p)
        node = node_of(p, sel)
        if not node and kind != "empty":
            unreached.append(f"{grid} {size} {scheme} sheet {kind}: no such square on this grid")
            continue
        target = f'.board [data-node="{node}"]' if node else sel

        def open_sheet(target=target, node=node):
            if node:
                p.open_panel(node)
            else:
                p.hit(target)
                p.need('[role="dialog"]')
            p.page.wait_for_timeout(400)

        visit(f"sheet {kind}", open_sheet)
        go_home(p)
        try:
            open_sheet()
        except Exception:
            continue
        rows = p.page.evaluate(
            "() => [...document.querySelectorAll('[role=dialog] button[data-action]')].map((e) => e.dataset.action)"
        )
        for action in rows:
            if action not in NAV_ROWS or action in seen_rows:
                continue
            seen_rows.add(action)

            def sub(action=action, open_sheet=open_sheet):
                open_sheet()
                if (
                    p.page.locator('[role="dialog"] [data-more]').count()
                    and not p.page.locator(f'[role="dialog"] button[data-action="{action}"]:visible').count()
                ):
                    p.hit('[role="dialog"] [data-more]')  # the card keeps its other keys behind More
                p.hit(f'[role="dialog"] button[data-action="{action}"]')
                p.page.wait_for_timeout(450)

            visit(f"sheet {kind} row {action}", sub)


def walk(browser, grid, size, scheme):
    """Every surface of one grid at one size in one colour scheme, one fresh page each. Returns (faults, unreached)."""
    viewport = PHONE if size == "phone" else DESKTOP
    found, unreached = {}, []
    with demo_service(grid) as url:
        p = WalkPage(browser, url, viewport, scheme)

        def visit(name, go):
            try:
                go_home(p)
                go()
                settle(p)
                found.update(analyse(p, f"{grid} {size} {scheme} {name}"))
            except Exception as err:
                unreached.append(
                    f"{grid} {size} {scheme} {name}: {type(err).__name__}: {' '.join(str(err).split())[:160]}"
                )

        visit("start", lambda: None)

        def menu_row(item):
            def go():
                p.open_menu()
                p.hit(f'#main-menu [data-item="{item}"]')
                p.page.wait_for_timeout(350)

            return go

        def menu_open():
            p.open_menu()

        visit("menu", menu_open)
        go_home(p)
        p.open_menu()
        items = p.page.evaluate(
            "() => [...document.querySelectorAll('#main-menu [data-item]')].map((e) => e.dataset.item)"
        )
        for item in [i for i in items if i != "low-capacity"]:  # that one is a state, walked last: it changes the day
            visit(f"menu row {item}", menu_row(item))

        def settings_picker(label):
            def go():
                menu_row("settings")()
                p.hit(p.page.locator("button.skey.low", has_text=label))
                p.page.wait_for_timeout(450)

            return go

        for label in ("Time zone", "Drawings", "The time I can give", "Sharpest hours", "The weekly review day"):
            visit(f"settings picker {label}", settings_picker(label))

        walk_sheets(p, grid, size, scheme, visit, unreached)

        def block(sel):
            def go():
                node = node_of(p, sel)
                p.hit(f'[data-view="overview"] [data-node="{node}"]')
                p.need('[data-view="block"]')

            return go

        visit("3x3 of a goal", block(".board [data-type=goal]:not(.main):not(.parked):not(.flat)"))
        visit("3x3 of the main goal", block(".board [data-type=goal].main"))

        visit("3x3 of a goal not broken down", lambda: unbroken(p))

        def not_today():
            p.hit('.tray [data-action="not_today"]')
            p.need("#notice")

        def done_notice():
            p.hit('.tray [data-action="done"]')
            p.need("#notice")

        visit("after a Done", done_notice)
        visit("after Not today", not_today)

        def low():
            menu_row("low-capacity")()

        visit("low-capacity day", low)
        p.close()
    return found, unreached
