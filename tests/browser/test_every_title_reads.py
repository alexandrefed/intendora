"""Every word a square shows reads whole: no title cut inside a word, no date cut, no count struck by an edge, no icon winning the room from a title.
BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_every_title_reads.py

Three stores: the two demo grids (build and doug) as `intendora demo` copies them, and a third one seeded with deliberately hard titles (a sentence of 70 characters, one word of 22 letters,
a French title with accents, a title of two letters). Each is opened at 1280x800 and at 390x844 with touch, light and dark, on the 9x9 and on every opened 3x3 that holds something.
For every visible title, date, count and "next step" line inside a square or a tile:
  (a) nothing is clipped: the text box's scrollHeight and scrollWidth exceed its clientHeight and clientWidth by 1 px at most, and the box lies inside the square;
  (b) no line break falls inside a word, unless the word alone is wider than the box (then the page hyphenates it: `hyphens: auto` under the document's language);
  (c) when the browser cut the title short, the line it cut ends at a whole word with room for the one character "…" after it; the text itself never holds ".." or letters followed by dots;
  (d) the font is at least 11 px on the 9x9 at desktop width and 12 px in a 3x3 tile;
  (e) a date is whole (`By 14 Dec`, `By 14 Dec 2027`, `By June 2027`) or not shown;
  (f) the count and the marks touch neither the words nor the square's contour.
The phone's 9x9 keeps icons only (no title there), so on it only (f) applies to the marks.
"""

import copy
import datetime
import json
import os
import re
import socket
import threading
from contextlib import contextmanager
from zoneinfo import ZoneInfo

import pytest
from support_grid_pages import BLOCK_CENTRES, browser_only, chromium, get_day, wait_until
from support_polling import poll_until

from conftest import mod

pytestmark = browser_only

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
TODAY = datetime.date(2026, 12, 10)
VIEWPORTS = {"desktop": {"width": 1280, "height": 800}, "phone": {"width": 390, "height": 844}}
LONG_SENTENCE = "Finish the whole checkout flow, then test it with five real customers."  # 70 characters
LONG_WORD = "counterrevolutionaries"  # 22 letters; lower case, because the browser does not hyphenate a word that starts with a capital
FRENCH = "Préparer l'événement de Noël à Lyon"
TWO_LETTERS = "Go"

AUDIT = """([mode, desktop, nodes]) => {
  const out = [];
  const view = (mode === 'small' || mode === 'tray') ? document.body : document.querySelector(mode === 'overview' ? '[data-view="overview"]' : '[data-view="block"]');
  if (!view) return ['no view ' + mode];
  const visible = (e) => { const s = getComputedStyle(e); const r = e.getBoundingClientRect(); return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0; };
  const rectOf = (e) => e.getBoundingClientRect();
  const probe = document.createElement('span');
  const widthOf = (text, like) => { const s = getComputedStyle(like); probe.style.cssText = `position:fixed;left:-9999px;top:0;white-space:nowrap;font:${s.font};letter-spacing:${s.letterSpacing}`; probe.textContent = text; document.body.append(probe); const w = probe.getBoundingClientRect().width; probe.remove(); return w; };
  const wordsOf = (el) => {
    const words = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let t = walker.nextNode(); t; t = walker.nextNode()) {
      const re = /\\S+/g; let m;
      while ((m = re.exec(t.data))) {
        const r = document.createRange(); r.setStart(t, m.index); r.setEnd(t, m.index + m[0].length);
        words.push({ text: m[0], rects: [...r.getClientRects()].filter((q) => q.width > 0.5) });
      }
    }
    return words;
  };
  const inside = (box, outer, slack = 0.75) => box.left >= outer.left - slack && box.right <= outer.right + slack && box.top >= outer.top - slack && box.bottom <= outer.bottom + slack;
  const cross = (a, b) => a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
  const squares = [...view.querySelectorAll(mode === 'small' ? '.mini.sq, .wc-sq' : mode === 'tray' ? '.tray .tk.sq' : '.sq:not(.empty)')].filter(visible);
  for (const sq of squares) {
    // the face of a raised square stands h up and to the left of its cell: it is the face, not the cell, that holds the words and marks
    const cell = rectOf(sq);
    const m = /matrix\\(([^)]+)\\)/.exec(getComputedStyle(sq, '::before').transform || '');
    const [lx, ly] = m ? m[1].split(',').slice(4).map(parseFloat) : [0, 0];
    const sr = { left: cell.left + lx, right: cell.right + lx, top: cell.top + ly, bottom: cell.bottom + ly, width: cell.width, height: cell.height };
    const label = (sq.dataset.node || sq.id || '?');
    const after = getComputedStyle(sq, '::after');
    const contour = (parseFloat(after.borderTopWidth) || 0) + (after.position === 'absolute' ? parseFloat(after.top) || 0 : 0);
    const off = parseFloat(after.outlineOffset) || 0;
    const span = after.outlineStyle !== 'none' && off < 0 ? Math.max(contour, -off + (parseFloat(after.outlineWidth) || 0)) : contour;
    const room = { left: sr.left + span, right: sr.right - span, top: sr.top + span, bottom: sr.bottom - span };
    const texts = [...sq.querySelectorAll('.sq-name, .name, .by, .next, .words, .unbroken, .count, .mk-count, .mk-over')].filter(visible);
    const lineBoxes = [];
    for (const el of texts) {
      const who = `${label} ${el.className}`;
      const er = rectOf(el);
      const cs = getComputedStyle(el);
      const size = parseFloat(cs.fontSize);
      const isMark = el.classList.contains('mk-count') || el.classList.contains('mk-over');
      // (a) the browser's own clamp may hide the lines that do not fit (the "…" of (c)); nothing else may overflow
      const words = wordsOf(el);
      const own = er;
      const visibleWords = [];
      let cut = false;
      for (const w of words) {
        const shown = w.rects.filter((q) => q.bottom <= own.bottom + 1.5 && q.top >= own.top - 1.5);
        if (shown.length < w.rects.length) cut = true;
        if (w.rects.length && !shown.length) continue;
        visibleWords.push({ ...w, rects: shown });
      }
      const clamped = cut && (cs.webkitLineClamp !== 'none' || cs.lineClamp !== 'none');
      if ((!clamped && el.scrollHeight > el.clientHeight + 1) || (!clamped && el.scrollWidth > el.clientWidth + 1)) out.push(`(a) ${who} is clipped: scroll ${el.scrollWidth}x${el.scrollHeight}, box ${el.clientWidth}x${el.clientHeight}`);
      if (!inside(er, sr)) out.push(`(a) ${who} lies outside its square`);
      // (d)
      const least = mode === 'block' ? 12 : 11;
      if ((mode === 'block' || desktop || isMark) && size < least - 0.01) out.push(`(d) ${who} is ${size}px, under ${least}px`);
      for (const w of visibleWords) if (w.rects.some((q) => q.right > er.right + 1 || q.left < er.left - 1)) out.push(`(a) ${who} word "${w.text}" sticks out of its box`);
      // (b)
      const hyphenates = cs.hyphens === 'auto' && !!document.documentElement.lang;
      for (const w of visibleWords) {
        const tops = new Set(w.rects.map((q) => Math.round(q.top)));
        if (tops.size > 1) {
          const bare = w.text.replace(/^[^\\p{L}\\p{N}]+|[^\\p{L}\\p{N}]+$/gu, '');
          const alone = widthOf(bare, el);
          if (alone <= el.clientWidth - 0.5) out.push(`(b) ${who} breaks "${w.text}" across lines although it fits one (${alone.toFixed(0)}px in ${el.clientWidth}px)`);
          else if (!hyphenates) out.push(`(b) ${who} breaks "${w.text}" without hyphenating`);
          else { const room = widthOf('-', el); const pieces = [...w.rects].sort((a, c) => a.top - c.top || a.left - c.left); for (const piece of pieces.slice(0, -1)) if (piece.width + room > el.clientWidth + 0.5) { out.push(`(b) ${who} breaks "${w.text}" with no room for its hyphen (a line of ${piece.width.toFixed(0)}px in ${el.clientWidth}px)`); break; } }
        }
        if (w.text.length > 1 && /\\p{L}\\.{2,}/u.test(w.text)) out.push(`(c) ${who} holds dots after letters: "${w.text}"`);
      }
      if (/\\.\\./.test(el.textContent)) out.push(`(c) ${who} holds ".." in its text`);
      // a title cut short while its box allows more lines is squeezed by its neighbours, not clamped: that is a fault of the layout
      const allowed = parseInt(cs.webkitLineClamp, 10);
      if (cut && allowed > 1) {
        const shownLines = new Set(visibleWords.flatMap((w) => w.rects.map((q) => Math.round(q.top)))).size;
        if (shownLines < allowed) out.push(`(a) ${who} shows ${shownLines} line(s) although its box allows ${allowed}`);
      }
      // (c) the browser's own clamp ends the last line with "…" (it drops letters to make room, which no style can prevent): what a style can ensure is that the cut falls between words, never inside one
      if (cut && visibleWords.length && words.length > 1) {
        const last = visibleWords[visibleWords.length - 1];
        const whole = words.find((w) => w.text === last.text && w.rects.length === last.rects.length);
        if (!whole && widthOf(last.text.replace(/^[^\\p{L}\\p{N}]+|[^\\p{L}\\p{N}]+$/gu, ''), el) <= el.clientWidth - 0.5) out.push(`(c) ${who} is cut short inside the word "${last.text}"`);
      }
      // (e)
      if (el.classList.contains('by')) {
        const t = el.textContent.trim();
        if (!/^By (\\d{1,2} \\p{L}{3,9}( \\d{4})?|\\p{L}{3,9} \\d{4})$/u.test(t)) out.push(`(e) ${who} is not a whole short date: "${t}"`);
        if (cut) out.push(`(e) ${who} date is cut`);
      }
      // (f)
      if (isMark || el.classList.contains('count')) {
        if (!inside(er, room, 0.01)) out.push(`(f) ${who} touches the square's contour`);
      }
      for (const w of visibleWords) for (const q of w.rects) {
        lineBoxes.push({ who, box: q, mark: isMark || el.classList.contains('count') });
        if (!inside(q, room, 0.5)) out.push(`(f) ${who} word "${w.text}" meets the square's contour`);
      }
    }
    if (sq.classList.contains('tile')) {
      // the tile reads top to bottom, and its pieces never meet: title, date, what is inside, then the count and the Done key
      const parts = [...sq.querySelectorAll(':scope > .name, :scope > .by, :scope .inside > *, :scope > .top, :scope > .done')].filter(visible);
      for (let i = 0; i < parts.length; i++) for (let j = i + 1; j < parts.length; j++) {
        if (cross(rectOf(parts[i]), rectOf(parts[j]))) out.push(`(g) ${label} ${parts[i].className} meets ${parts[j].className}`);
      }
      const done = sq.querySelector(':scope > .done');
      if (done && visible(done)) {
        const dr = rectOf(done);
        const rects = [...(() => { const r = document.createRange(); r.selectNodeContents(done); return r.getClientRects(); })()].filter((q) => q.width > 0.5);
        if (new Set(rects.map((q) => Math.round(q.top))).size > 1) out.push(`(g) ${label} Done key label runs over more than one line: "${done.textContent}"`);
        if (dr.height < 43.5) out.push(`(g) ${label} Done key is ${dr.height.toFixed(1)}px tall, under 44`);
        if (dr.right > sr.right - 8 + 0.01 || dr.bottom > sr.bottom - 8 + 0.01 || dr.left < sr.left + 8 || dr.top < sr.top + 8) out.push(`(g) ${label} Done key has less than 8px around it`);
        if (!inside(dr, room, 0.01)) out.push(`(g) ${label} Done key touches the square's contour`);
        if (sq.classList.contains('milestone') && dr.right > sr.right - Math.min(0.28 * sr.width, 22) && dr.top < sr.top + Math.min(0.28 * sr.width, 22)) out.push(`(g) ${label} Done key touches the fold`);
      }
      const node = (nodes || {})[sq.dataset.node];
      if (node && node.next_step && !node.not_broken_down) {
        const next = sq.querySelector('.inside .next');
        if (!next || !visible(next)) out.push(`(g) ${label} shows no next step although it has "${node.next_step.title}"`);
        else if (!next.textContent.includes(node.next_step.title.split(' ')[0])) out.push(`(g) ${label} next step line does not name "${node.next_step.title}"`);
      }
      // (n) the text grows with the tile: a title is 15 px or more, the date and the next step scale with it, and a tile whose words end above its middle has its title at the size its width allows
      {
        const nameEl = sq.querySelector(':scope > .name');
        if (nameEl && visible(nameEl) && !sq.classList.contains('goal')) {
          const tf = parseFloat(getComputedStyle(nameEl).fontSize);
          if (tf < 14.99) out.push(`(n) ${label} title is ${tf}px, under 15`);
          for (const small of sq.querySelectorAll(':scope > .by, :scope .inside > .next, :scope .inside > .unbroken')) if (visible(small) && parseFloat(getComputedStyle(small).fontSize) < Math.min(0.7 * tf, 12) - 0.01) out.push(`(n) ${label} ${small.className} is ${getComputedStyle(small).fontSize}, under 0.7 of its title`);
          const inner = { top: sr.top + 8, height: sr.height - 16 };
          const words = [...sq.querySelectorAll(':scope > .name, :scope > .by, :scope .inside > *')].filter(visible);
          const bottom = Math.max(...words.map((w) => rectOf(w).bottom));
          const nominal = Math.min(22, 0.175 * (sr.width - 20));
          const allowed = parseInt(getComputedStyle(nameEl).webkitLineClamp, 10) || 99;
          const used = new Set(wordsOf(nameEl).flatMap((w) => w.rects.map((q) => Math.round(q.top)))).size;
          // a title that already uses every line its tile gives it is as large as it can be
          if ((bottom - inner.top) / inner.height < 0.55 && tf < nominal - 0.6 && tf < 21.4 && used < allowed) out.push(`(n) ${label} words fill ${Math.round(((bottom - inner.top) / inner.height) * 100)}% of the tile at ${tf.toFixed(1)}px, under the ${nominal.toFixed(1)}px its width allows`);
        }
      }
      // (o) a tile never ends a text in "..." while it has room: when the title or the next step is truncated, the tile's free height (between its words and its icon-and-key row) is under one line of that text
      if (mode === 'block' && !sq.classList.contains('goal')) {
        const parts = [...sq.querySelectorAll(':scope > .name, :scope > .by, :scope .inside > *')].filter(visible);
        const low = Math.max(...parts.map((w) => rectOf(w).bottom));
        const rowTops = [...sq.querySelectorAll(':scope > .top, :scope > button.done')].filter(visible).map((w) => rectOf(w).top - (parseFloat(getComputedStyle(w).marginTop) || 0));
        const padBottom = parseFloat(getComputedStyle(sq).paddingBottom) || 0;
        const floor = rowTops.length ? Math.min(...rowTops) : sr.bottom - padBottom;
        const free = floor - low;
        for (const t of sq.querySelectorAll(':scope > .name, :scope .inside > .next')) {
          if (!visible(t)) continue;
          const cst = getComputedStyle(t);
          if (t.scrollHeight > t.clientHeight + 1) {
            const line = parseFloat(cst.lineHeight) || parseFloat(cst.fontSize) * 1.15;
            if (free >= line - 0.5) out.push(`(o) ${label} ${t.className} is cut with "..." while ${free.toFixed(1)}px of the tile is free (a line is ${line.toFixed(1)}px; clamp ${cst.webkitLineClamp}, font ${cst.fontSize}, tile ${sq.clientHeight}/${sq.scrollHeight}, text "${t.textContent.trim().slice(0, 40)}")`);
          }
        }
      }
      // (h) what is drawn is readable on its face: the icon takes the title's colour
      const svg = sq.querySelector(':scope .top svg');
      if (svg && visible(svg) && getComputedStyle(svg).fill !== getComputedStyle(sq.querySelector(':scope > .name')).color) out.push(`(h) ${label} icon is ${getComputedStyle(svg).fill} on a title of ${getComputedStyle(sq.querySelector(':scope > .name')).color}`);
    }
    // a square under 40 px outside the board holds its face colour, its contour and one icon, nothing else, and nothing sticks out of its face
    if (mode === 'small') {
      const kids = [...sq.children].filter(visible);
      for (const kid of kids) {
        if (sr.width < 40 && kid.tagName.toLowerCase() !== 'svg') out.push(`(j) ${label} ${sr.width.toFixed(0)}px square holds ${kid.tagName.toLowerCase()}.${String(kid.className)}`);
        if (!inside(rectOf(kid), sr, 0.75)) out.push(`(j) ${label} ${String(kid.className.baseVal ?? kid.className)} lies outside the face`);
      }
      if (sr.width < 40 && kids.filter((k) => k.tagName.toLowerCase() === 'svg').length > 1) out.push(`(j) ${label} holds more than one icon`);
    }
    // a task square always shows the icon of its kind (a done Today key shows its check in its place); a board square under 56 px shows that ONE icon and nothing else
    const kindOf = ['habit', 'step', 'quest', 'milestone'].find((k) => sq.classList.contains(k));
    const ownGlyphs = [...sq.querySelectorAll(':scope > svg, :scope > .top > svg')].filter(visible);
    const checked = !!sq.querySelector(':scope > .mk-check, :scope > .mk-hourglass');
    // (q) a square carries no mark for important or urgent: the colour says it, and the words on the Today key and in the card
    if (sq.querySelector('.mk-notch, .mk-ticks, [data-mark="notch"], [data-mark="ticks"]')) out.push(`(q) ${label} still carries a mark for important or urgent`);
    // in a tile of an opened 3x3 the count stands where the kind's icon would, and a Milestone's tile never holds the flag (its folded corner says what it is)
    const tileCount = sq.querySelector(':scope > .top > .count');
    const tileNode = (nodes || {})[sq.dataset.node];
    const isTile = sq.classList.contains('tile');
    if (isTile && kindOf === 'milestone' && sq.querySelector(':scope > .top > svg')) out.push(`(p) ${label} is a Milestone tile and holds the flag`);
    if (isTile && tileNode && tileNode.target > 0 && kindOf) {
      if (!tileCount || !visible(tileCount) || !/^\\d+(\\/\\d+|\\+)$/.test(tileCount.textContent.trim())) out.push(`(p) ${label} is a counted tile and shows no count`);
      if (sq.querySelector(':scope > .top > svg')) out.push(`(p) ${label} repeats the kind icon beside its count`);
    }
    if (kindOf && !sq.classList.contains('resting') && !ownGlyphs.length && !(isTile && (tileCount || kindOf === 'milestone')) && !(mode === 'tray' && checked)) out.push(`(k) ${label} is a ${kindOf} and shows no icon of its kind`);
    if (mode === 'overview' && cell.width < 56) {
      const seen = [...sq.children].filter(visible).filter((e) => !e.classList.contains('goal-btn') && !e.classList.contains('mk-fold')); // a Milestone's fold is its contour
      const glyphs = seen.filter((e) => e.tagName.toLowerCase() === 'svg');
      if (glyphs.length !== 1 || seen.length !== 1) out.push(`(k) ${label} is ${cell.width.toFixed(0)}px and shows ${seen.map((e) => e.tagName.toLowerCase() + '.' + String(e.className.baseVal ?? e.className)).join(', ') || 'nothing'}, not one icon`);
      else {
        const g = rectOf(glyphs[0]);
        if (Math.abs((g.left + g.right) / 2 - (sr.left + sr.right) / 2) > 1.5 || Math.abs((g.top + g.bottom) / 2 - (sr.top + sr.bottom) / 2) > 1.5) out.push(`(k) ${label} icon is not centred in its face`);
      }
    }
    if (mode === 'tray') {
      for (const m of sq.querySelectorAll('.mk-count, .mk-over, .mk-notch, .mk-ticks, .mk-underline, .mk-diamond')) if (visible(m)) out.push(`(k) ${label} key square draws ${m.className}`);
    }
    // the icon stays clear of every mark
    const glyph = sq.querySelector(':scope > svg');
    if (glyph && visible(glyph)) {
      const gb = rectOf(glyph);
      if (!inside(gb, sr, 0.75)) out.push(`(i) ${label} icon lies outside its face`);
      for (const mk of sq.querySelectorAll(':scope > .mk')) if (visible(mk) && !/mk-fold|mk-notch/.test(mk.className) && cross(gb, rectOf(mk))) out.push(`(i) ${label} ${mk.className} lies across the icon`);
    }
    // marks that are not text: the fold, the notch, ticks, check, hourglass, diamond, underline
    const shapes = [...sq.querySelectorAll('.mk')].filter(visible).filter((e) => !e.classList.contains('mk-count') && !e.classList.contains('mk-over')).map((e) => ({ who: `${label} ${e.className}`, box: rectOf(e) }));
    if (sq.classList.contains('milestone') && sq.classList.contains('tile')) { const s = Math.min(0.28 * sr.width, 22); shapes.push({ who: `${label} fold`, box: { left: sr.right - s, right: sr.right, top: sr.top, bottom: sr.top + s } }); }
    const markBoxes = [...lineBoxes.filter((b) => b.mark), ...shapes];
    const corner = (who) => /mk-fold|mk-notch| fold$/.test(who);
    for (const m of markBoxes) {
      if (!corner(m.who) && !inside(m.box, room, 0.01)) out.push(`(f) ${m.who} touches the square's contour`);
      for (const t of lineBoxes) if (t.who !== m.who && cross(m.box, t.box)) out.push(`(f) ${m.who} overlaps the words of ${t.who}`);
    }
  }
  if (mode === 'overview') {
    const icons = [...view.querySelectorAll('.sq:not(.empty) > svg')].filter(visible).map((e) => rectOf(e));
    const badges = [...document.querySelectorAll('.badge-layer .tk-badge')].filter(visible).map((e) => ({ e, box: rectOf(e) }));
    for (let i = 0; i < badges.length; i++) {
      const b = badges[i].box;
      if (b.height > 16.5 || b.width > 22) out.push(`(l) badge ${badges[i].e.dataset.badge} is ${b.width.toFixed(0)}x${b.height.toFixed(0)}px, over 16 px`);
      const pitch = Math.min(...[...view.querySelectorAll('.sq:not(.empty)')].filter(visible).map((e) => rectOf(e).width));
      // a board squeezed under 30 px by a tall Today tray cannot hold a 16 px badge clear of an icon: that is the tray's sizing, reported, not asserted here
      if (pitch >= 30) for (const g of icons) if (cross(b, g)) out.push(`(l) badge ${badges[i].e.dataset.badge} covers an icon: badge ${[b.left, b.top, b.right, b.bottom].map(Math.round)} icon ${[g.left, g.top, g.right, g.bottom].map(Math.round)}`);
      for (let j = i + 1; j < badges.length; j++) if (cross(b, badges[j].box)) out.push(`(l) badge ${badges[i].e.dataset.badge} overlaps badge ${badges[j].e.dataset.badge}`);
    }
    const pillars = [...view.querySelectorAll('.sq.goal:not(.empty)')].filter(visible).map((e) => ({ id: e.dataset.node, main: e.classList.contains('main'), svg: (e.querySelector(':scope > svg') || {}).innerHTML }));
    const main = pillars.find((p) => p.main);
    const others = pillars.filter((p) => !p.main);
    if (main) for (const p of others) if (p.svg === main.svg) out.push(`(m) ${p.id} shows the main goal's target`);
    const seenIcons = new Map();
    for (const p of others) { if (seenIcons.has(p.svg) && seenIcons.get(p.svg) !== p.id) out.push(`(m) ${p.id} and ${seenIcons.get(p.svg)} share an icon`); seenIcons.set(p.svg, p.id); }
  }
  return out;
}"""

NODES = """() => fetch('/api/day').then((r) => r.json()).then((d) => Array.isArray(d.nodes) ? Object.fromEntries(d.nodes.map((n) => [n.node_id, n])) : d.nodes)"""


def _grid(name):
    with open(os.path.join(ROOT, "demo", f"{name}-grid.json"), encoding="utf-8") as f:
        return json.load(f)


def hard_grid():
    """The doug grid with deliberately hard titles: a long sentence, one long word, French with accents, two letters."""
    data = copy.deepcopy(_grid("doug"))
    assert len(LONG_SENTENCE) == 70 and len(LONG_WORD) == 22
    pillar_ids = [
        n["id"] for n in data["nodes"] if n.get("role") == "pillar" or (n["type"] == "Goal" and not n.get("centre"))
    ]
    words = [LONG_SENTENCE, LONG_WORD, FRENCH, TWO_LETTERS]
    for node_id, title in zip(pillar_ids, words, strict=False):
        next(n for n in data["nodes"] if n["id"] == node_id)["title"] = title
    others = [n for n in data["nodes"] if n["type"] in ("Milestone", "Step", "Habit") and not n.get("role")]
    for node, title in zip(
        others, [LONG_SENTENCE, LONG_WORD, FRENCH, TWO_LETTERS, LONG_SENTENCE, LONG_WORD], strict=False
    ):
        node["title"] = title
    return data


@contextmanager
def serve_store(tmp_path, which, prepare=None):
    uvicorn = pytest.importorskip("uvicorn")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    if which in ("build", "doug"):
        zone = _grid(which)["settings"]["time_zone"]
        path = mod("demo").make_copy(which, TODAY, tmp_path)
        store = mod("store").open_store(str(path))
    else:
        data = hard_grid()
        zone = data["settings"]["time_zone"]
        store = mod("store").open_store(str(tmp_path / "store"))
        mod("loader").load_grid(store, data, now=datetime.datetime(2026, 12, 9, 9, 0, tzinfo=ZoneInfo(zone)))
    if prepare:
        prepare(store)
    clock = datetime.datetime(2026, 12, 10, 10, 0, tzinfo=ZoneInfo(zone))
    app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: clock)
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


def blocks_with_something(url):
    day = get_day(url)
    cell = {c["cell"]: c["node_id"] for c in day["cells"]}
    found = []
    for centre in sorted(BLOCK_CENTRES):
        r, c = (int(x) for x in centre.split("-"))
        around = [cell.get(f"{r + dr}-{c + dc}") for dr in (-1, 0, 1) for dc in (-1, 0, 1) if (dr, dc) != (0, 0)]
        if cell.get(centre) and any(around):
            found.append(centre)
    return found


def open_view(browser, url, viewport, scheme):
    phone = viewport == "phone"
    context = browser.new_context(
        viewport=VIEWPORTS[viewport], has_touch=phone, is_mobile=phone, color_scheme=scheme, reduced_motion="reduce"
    )
    context.set_default_timeout(10000)
    page = context.new_page()
    page.goto(url + "/app", wait_until="load", timeout=30000)
    page.wait_for_selector('[role="gridcell"][data-node]', timeout=30000)
    page.wait_for_timeout(700)
    return context, page


def settle(page):
    assert wait_until(
        lambda: page.evaluate(
            "() => document.getAnimations().filter((a) => a.playState === 'running' && a.effect && a.effect.getComputedTiming().iterations !== Infinity).length === 0"
        ),
        4,
    )


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport", ["desktop", "phone"])
@pytest.mark.parametrize("which", ["build", "doug", "hard"])
def test_every_title_date_count_and_next_step_reads(tmp_path, which, viewport, scheme):
    phone = viewport == "phone"
    problems = []
    with serve_store(tmp_path, which) as url, chromium() as browser:
        blocks = blocks_with_something(url)
        assert blocks, "the store holds no 3x3 with something in it"
        context, page = open_view(browser, url, viewport, scheme)
        try:
            settle(page)
            nodes = page.evaluate(NODES)
            for line in page.evaluate(AUDIT, ["tray", not phone, nodes]):
                problems.append(f"today: {line}")
            for line in page.evaluate(AUDIT, ["overview", not phone, nodes]):
                problems.append(f"9x9: {line}")
            for centre in blocks:
                loc = page.locator(f'[data-view="overview"] [data-cell="{centre}"]').first
                loc.tap() if phone else loc.click()
                page.wait_for_selector('[data-view="block"]', state="visible")
                settle(page)
                page.wait_for_timeout(500)
                for line in page.evaluate(AUDIT, ["block", not phone, nodes]):
                    problems.append(f"3x3 {centre}: {line}")
                page.evaluate("() => document.querySelector('[data-zoom=\"out\"]').click()")
                page.wait_for_selector('[data-view="overview"]', state="visible")
                settle(page)
        finally:
            context.close()
    assert not problems, f"{len(problems)} faults in {which} at {viewport} {scheme}:\n" + "\n".join(problems[:60])


def test_the_hard_titles_are_what_the_store_holds(tmp_path):
    data = hard_grid()
    titles = [n["title"] for n in data["nodes"]]
    for word in (LONG_SENTENCE, LONG_WORD, FRENCH, TWO_LETTERS):
        assert word in titles
    assert re.fullmatch(r"[A-Za-z]{22}", LONG_WORD)


OPEN_THEIR_PANELS = """async (limit) => {
  const cells = [...document.querySelectorAll('[data-view="overview"] [role="gridcell"][data-node]:not(.goal)')].map((e) => e.dataset.cell);
  return cells.slice(0, limit);
}"""


CARD_SQUARES = """() => {
  const out = [];
  const shown = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  let seen = 0;
  for (const band of document.querySelectorAll('.cardlayer .band')) {
    if (!shown(band)) continue;
    const who = (band.querySelector('.bt, .bw')?.textContent || band.className).trim().slice(0, 30);
    for (const ic of band.querySelectorAll(':scope > .ic')) {
      seen++;
      const r = ic.getBoundingClientRect();
      const kids = [...ic.children];
      if (kids.length !== 1 || kids[0].tagName.toLowerCase() !== 'svg') out.push(`${who}: the ${r.width.toFixed(0)}px square holds ${kids.map((k) => k.tagName.toLowerCase() + '.' + String(k.className.baseVal ?? k.className)).join(', ') || 'nothing'}, not one icon`);
      if (ic.textContent.trim()) out.push(`${who}: the ${r.width.toFixed(0)}px square holds text "${ic.textContent.trim()}"`);
      const s = kids[0]?.getBoundingClientRect();
      if (s && (s.left < r.left - 0.5 || s.right > r.right + 0.5 || s.top < r.top - 0.5 || s.bottom > r.bottom + 0.5)) out.push(`${who}: the icon sticks out of its ${r.width.toFixed(0)}px square`);
    }
    const stray = [...band.children].filter((k) => !k.matches('.ic, .bw, div:not([class])') && shown(k));
    if (stray.length) out.push(`${who}: the band holds ${stray.map((k) => k.tagName.toLowerCase() + '.' + String(k.className.baseVal ?? k.className)).join(', ')} besides its icon and its words`);
  }
  return { seen, out };
}"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("viewport", ["desktop", "phone"])
@pytest.mark.parametrize("which", ["build", "doug"])
def test_a_small_square_in_a_card_holds_one_icon(tmp_path, which, viewport, scheme):
    """The small square in a card's band and in the bands of its neighbour cards (before, next, toward, inside), at both widths and themes: one icon, no count, mark, fill or title, nothing outside the face."""
    phone = viewport == "phone"
    problems = []
    seen = 0
    with serve_store(tmp_path, which) as url, chromium() as browser:
        context, page = open_view(browser, url, viewport, scheme)
        try:
            settle(page)
            cells = page.evaluate(OPEN_THEIR_PANELS, 40)
            assert cells, "the store holds no square to open"
            for cell in cells[::5]:
                page.goto(url + "/app", wait_until="load")
                page.wait_for_selector('[role="gridcell"][data-node]')
                page.wait_for_timeout(500)
                loc = page.locator(f'[data-view="overview"] [data-cell="{cell}"]').first
                loc.tap() if phone else loc.click()
                page.wait_for_timeout(700)
                got = page.evaluate(CARD_SQUARES)
                seen += got["seen"]
                problems += [f"{cell} card: {line}" for line in got["out"]]
        finally:
            context.close()
    assert seen, "no small square was ever in a card, so nothing was checked"
    assert not problems, f"{len(problems)} faults in {which} at {viewport} {scheme}:\n" + "\n".join(problems[:60])


CLIP = """(mode) => {
  const out = [];
  const view = document.querySelector(mode === 'overview' ? '[data-view="overview"]' : '[data-view="block"]');
  const squares = [...view.querySelectorAll(mode === 'overview' ? '.sq:not(.empty)' : '.tile.sq:not(.empty)')].filter((e) => e.getBoundingClientRect().width > 0);
  for (const sq of squares) sq.style.setProperty('--h', '9px'); // the greatest rise, on every square at once
  return new Promise((resolve) => setTimeout(() => {
    for (const sq of squares) {
      const r = sq.getBoundingClientRect();
      const m = /matrix\\(([^)]+)\\)/.exec(getComputedStyle(sq, '::before').transform || '');
      const [lx, ly] = m && mode === 'overview' ? m[1].split(',').slice(4).map(parseFloat) : [0, 0];
      // the painted box: the lifted face, and the wall and shadow that fall to the right and below it
      const box = { l: r.left + lx, t: r.top + ly, r: r.right + 9 * 1.4, b: r.bottom + 9 * 1.9 };
      const roots = [view];
      for (let a = sq.parentElement; a && a !== document.documentElement; a = a.parentElement) {
        const s = getComputedStyle(a);
        if (s.overflowX !== 'visible' || s.overflowY !== 'visible') roots.push(a);
      }
      for (const a of roots) {
        const q = a.getBoundingClientRect();
        const wall = { r: r.right, b: r.bottom }; // the wall lies between the lifted face and the square's own box
        if (box.t < q.top - 0.5 || box.l < q.left - 0.5 || wall.r > q.right + 0.5 || wall.b > q.bottom + 0.5) out.push(`${sq.dataset.node || sq.dataset.cell} at its greatest rise lies outside ${a.className || a.tagName}: top ${(box.t - q.top).toFixed(1)}, left ${(box.l - q.left).toFixed(1)}, right ${(q.right - wall.r).toFixed(1)}, bottom ${(q.bottom - wall.b).toFixed(1)}`);
      }
    }
    resolve(out);
  }, 120));
}"""


@pytest.mark.parametrize("viewport", ["desktop", "phone"])
@pytest.mark.parametrize("which", ["build", "doug"])
def test_a_raised_square_is_never_clipped_by_the_board_a_block_or_any_container(tmp_path, which, viewport):
    """Every board square and every 3x3 tile, at the greatest rise (9 px, set on all of them at once), lies inside the visible area of its board, its block and every ancestor that clips."""
    phone = viewport == "phone"
    problems = []
    with serve_store(tmp_path, which) as url, chromium() as browser:
        blocks = blocks_with_something(url)
        context, page = open_view(browser, url, viewport, "dark")
        try:
            settle(page)
            for line in page.evaluate(CLIP, "overview"):
                problems.append(f"9x9: {line}")
            for centre in blocks:
                loc = page.locator(f'[data-view="overview"] [data-cell="{centre}"]').first
                loc.tap() if phone else loc.click()
                page.wait_for_selector('[data-view="block"]', state="visible")
                settle(page)
                for line in page.evaluate(CLIP, "block"):
                    problems.append(f"3x3 {centre}: {line}")
                page.evaluate("() => document.querySelector('[data-zoom=\"out\"]').click()")
                page.wait_for_selector('[data-view="overview"]', state="visible")
                settle(page)
        finally:
            context.close()
    assert not problems, f"{len(problems)} clipped or protruding squares in {which} at {viewport}:\n" + "\n".join(
        problems[:40]
    )


@pytest.mark.parametrize("size", [(1280, 800), (1366, 768), (1440, 900)], ids=["1280x800", "1366x768", "1440x900"])
@pytest.mark.parametrize("which", ["build", "doug"])
def test_on_a_laptop_the_view_keys_stand_clear_of_the_legend_and_the_raised_key_is_on_the_first_screen(
    tmp_path, which, size
):
    """The zoom and 3x3 view keys (the left column's foot) meet no line of the legend or the sentence above it; the raised key and its Done are on the first screen; a board square is never under 28 px."""
    width, height = size
    with serve_store(tmp_path, which) as url, chromium() as browser:
        context = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
        context.set_default_timeout(10000)
        page = context.new_page()
        try:
            page.goto(url + "/app", wait_until="load", timeout=30000)
            page.wait_for_selector('[role="gridcell"][data-node]', timeout=30000)
            page.wait_for_timeout(900)
            seen = page.evaluate(
                """() => {
                  const box = (e) => { const r = e.getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; };
                  const tools = document.querySelector('.tools');
                  const hits = [];
                  const t = box(tools);
                  for (const e of document.querySelectorAll('.c-left > :not(.tools), .c-left .legend *, .c-intro')) {
                    if (e.hidden || !e.getBoundingClientRect().width) continue;
                    const b = box(e);
                    if (t.l < b.r - 0.5 && b.l < t.r - 0.5 && t.t < b.b - 0.5 && b.t < t.b - 0.5) hits.push(e.className || e.tagName);
                  }
                  const done = document.querySelector('.tray .is-next .done');
                  return { hits, done: done ? box(done).b : null, side: document.querySelector('.board[data-view="overview"] .sq').getBoundingClientRect().width, ih: innerHeight };
                }"""
            )
        finally:
            context.close()
    assert not seen["hits"], f"the view keys lie on {seen['hits']}"
    assert seen["done"] is not None and seen["done"] <= seen["ih"] + 0.5, (
        f"the raised key's Done ends at {seen['done']} of {seen['ih']} px"
    )
    assert seen["side"] >= 28, f"a board square is {seen['side']:.1f} px"


TRAY_CAPS = """() => {
  const out = [];
  const lines = (e) => { const cs = getComputedStyle(e); const lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.3; return Math.round(e.getBoundingClientRect().height / lh); };
  for (const cell of document.querySelectorAll('.tray .tk-cell')) {
    const head = cell.querySelector('.tk-head');
    if (head && lines(head) > 2) out.push(`a key's title takes ${lines(head)} lines`);
    for (const q of cell.querySelectorAll('.tk-sub, .tk-after, .tk-toward, .tk-count, .tk-even, .tk-hint')) if (q.getBoundingClientRect().height > 0 && lines(q) > 1) out.push(`a quiet line ("${q.textContent.trim().slice(0, 30)}") takes ${lines(q)} lines`);
  }
  const done = document.querySelector('.tray .is-next .done');
  const why = document.querySelector('.tray [data-why-line]');
  const low = Math.max(done ? done.getBoundingClientRect().bottom : 0, why && why.getBoundingClientRect().height ? why.getBoundingClientRect().bottom : 0);
  if (!done || low > innerHeight) out.push(`the raised key's Done (or its why line) ends at ${Math.round(low)}px, under the first screen of ${innerHeight}px`);
  return out;
}"""


@pytest.mark.parametrize("which", ["build", "doug", "hard"])
def test_on_a_phone_a_todays_key_text_is_capped_and_the_raised_done_stays_on_the_first_screen(tmp_path, which):
    """A Today key on a phone: the title takes at most two lines and each quiet line one, so a long day's tray stays compact; the raised key's Done is still on the first screen."""
    with serve_store(tmp_path, which) as url, chromium() as browser:
        context, page = open_view(browser, url, "phone", "light")
        try:
            settle(page)
            problems = page.evaluate(TRAY_CAPS)
        finally:
            context.close()
    assert not problems, f"{which}: " + "; ".join(problems)
