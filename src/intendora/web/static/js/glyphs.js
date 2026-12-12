// What is drawn inside an action square, as inline SVG on a 24 grid: line art in the square's own text colour with a body at low opacity.
// No colour is typed here: everything is `currentColor`.
//   kindGlyph(type, done, target)        the Illustrated style: a Step, Habit, Quest or Milestone glyph that shows its kind and its progress
//                                        in itself (a page in a ring of segments, a loop closing round a mark, stairs filling up to a star,
//                                        a flag rising on its pole); "" for any other type.
//   progressDrawing(style, done, target) the progress drawings of the other styles, in a span `.pd`: "dots", "ring" or "bars". "" for anything else.
const BODY = 'fill="currentColor" fill-opacity="0.12"';
const wrap = (inner, cls = "") => `<svg viewBox="0 0 24 24" aria-hidden="true"${cls ? ` class="${cls}"` : ""}>${inner}</svg>`;
const num = (n) => String(Math.round(n * 10) / 10);
const share = (done, target) => (target > 0 ? Math.min(Math.max(done, 0), target) / target : 0);

// ---- Illustrated
// Traced from the owner's reference sheet: a thin dark outline (1.6 on the 24 grid), a light body (the text colour at 0.2), and filled parts solid
// in the text colour. At done the glyph is whole.
const THIN = 'stroke="currentColor" stroke-width="1.2" stroke-linejoin="round" stroke-linecap="round"';
const polar = (rad, deg) => {
  const a = ((deg - 90) * Math.PI) / 180;
  return `${num(12 + rad * Math.cos(a))} ${num(12 + rad * Math.sin(a))}`;
};
// A band of a ring from one angle to another (degrees clockwise from twelve o'clock).
const band = (R, r, from, to) => {
  const big = to - from > 180 ? 1 : 0;
  return `M${polar(R, from)}A${R} ${R} 0 ${big} 1 ${polar(R, to)}L${polar(r, to)}A${r} ${r} 0 ${big} 0 ${polar(r, from)}z`;
};
const solid = (d, extra = "") => `<path d="${d}" fill="currentColor" stroke="none" ${extra}/>`;
const open = (d, extra = "") => `<path d="${d}" ${BODY} ${THIN} ${extra}/>`;

// A Step: a page inside a ring of three thick, separate segments that fill dark one by one, clockwise from the right.
function step(p) {
  const on = Math.round(p * 3);
  let ring = "";
  for (let i = 0; i < 3; i++) {
    const d = band(11, 9.1, 120 * i + 8, 120 * (i + 1) - 8);
    ring += i < on ? solid(d, 'data-seg="on"') : open(d, 'data-seg="off"');
  }
  const page =
    `<path d="M8.6 6.6h4.8l2.4 2.4v8.4H8.6z" ${BODY} ${THIN}/>` +
    `<path d="M13.4 6.6V9h2.4M10.4 11h3.4M10.4 13.1h4.4M10.4 15.2h4.4" fill="none" stroke="currentColor" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/>`;
  return wrap(ring + page, "kg");
}

// A Habit: a loop arrow round a pencil. The loop starts at the lower right and runs clockwise to the arrowhead; its arc thickens and darkens as the
// day's count fills, and the arrowhead goes dark when it is nearly closed.
const LOOP_FROM = 122;
const LOOP_TO = 338;
function habit(p) {
  const split = LOOP_FROM + (LOOP_TO - LOOP_FROM) * p;
  let loop = "";
  if (p > 0) loop += solid(band(10.4, 8.6, LOOP_FROM, split));
  if (p < 1) loop += open(band(10.4, 8.6, split, LOOP_TO));
  const head = `M12 1L15.6 2.9 12 4.8z`;
  const arrow = `<path d="${head}" ${p >= 0.66 ? 'fill="currentColor" stroke="none"' : `${BODY} ${THIN}`} transform="rotate(${LOOP_TO + 5} 12 12)"/>`;
  const pencil =
    `<g transform="translate(6.9 17.1) rotate(-45)">` +
    `<path d="M0 0L3-1.9H9.6V1.9H3z" ${BODY} ${THIN}/>` +
    `<path d="M3-1.9V1.9M9.6-1.9h1.6a1.9 1.9 0 0 1 0 3.8H9.6" fill="none" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/>` +
    `<path d="M0 0L1.5-0.95V0.95z" fill="currentColor"/></g>`;
  return wrap(`<g data-arc="${num(100 * p)}">${loop}</g>${arrow}${pencil}`, "kg");
}

// A Quest: stairs of flush bars, widest at the bottom and stepping in to the right edge, that fill dark from the bottom; the star above the top
// step is outlined and lights (a solid star with rays) only when every stair is filled.
function quest(p, target) {
  const k = Math.min(Math.max(target, 2), 5);
  const on = Math.round(p * k);
  const h = 12 / k;
  let out = "";
  for (let i = 0; i < k; i++) {
    const left = 2 + (i * 12) / k;
    const box = `x="${num(left)}" y="${num(21 - h * (i + 1))}" width="${num(22 - left)}" height="${num(h)}" rx="0.6"`;
    out +=
      i < on
        ? `<rect ${box} fill="currentColor" stroke="none" data-step="solid"/>`
        : `<rect ${box} ${BODY} ${THIN} data-step="open"/>`;
  }
  const lit = on === k && p >= 1;
  const cx = 22 - (22 - (2 + ((k - 1) * 12) / k)) / 2;
  const cy = 21 - 12 - 5.2;
  const pts = [];
  for (let i = 0; i < 10; i++) {
    const a = (Math.PI / 5) * i - Math.PI / 2;
    const d = i % 2 ? 1.4 : 3.1;
    pts.push(`${num(cx + d * Math.cos(a))} ${num(cy + d * Math.sin(a))}`);
  }
  const rays = lit ? `<path d="M${num(cx)} ${num(cy - 4.2)}v1M${num(cx - 3.6)} ${num(cy - 2.4)}l0.8 0.7M${num(cx + 3.6)} ${num(cy - 2.4)}l-0.8 0.7" fill="none" stroke="currentColor" stroke-width="1.1" stroke-linecap="round"/>` : "";
  const star = `<path d="M${pts.join("L")}z" ${lit ? 'fill="currentColor" stroke="none"' : `${BODY} ${THIN}`} data-star="${lit ? "on" : "off"}"/>`;
  return wrap(out + star + rays, "kg");
}

// A Milestone: a flag on a pole with a ball on top and a base, rising from the bottom of the pole (nothing done) to the top (done).
function milestone(p) {
  const y0 = 14 - 9 * p;
  const flag = `M6.6 ${num(y0)}C9 ${num(y0 - 1.6)} 11.6 ${num(y0 + 1.8)} 17.6 ${num(y0 + 0.2)}L15.6 ${num(y0 + 3.2)}L17.6 ${num(y0 + 6.2)}C11.8 ${num(y0 + 7.6)} 9.4 ${num(y0 + 4.6)} 6.6 ${num(y0 + 6.2)}z`;
  return wrap(
    `<path d="M6.6 4.4V20.6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/>` +
      `<circle cx="6.6" cy="3.2" r="1.5" fill="currentColor"/>` +
      `<path d="M3.2 21.6c0-1.6 1.6-2.4 3.4-2.4s3.4 0.8 3.4 2.4z" ${BODY} ${THIN}/>` +
      `<path d="${flag}" ${BODY} ${THIN} data-y="${num(y0)}"/>`,
    "kg",
  );
}

export function kindGlyph(type, done, target) {
  const p = share(done, target);
  if (type === "habit") return habit(p);
  if (type === "step") return step(p);
  if (type === "quest") return quest(p, target);
  if (type === "milestone") return milestone(p);
  return "";
}

// ---- Dots, Ring and Bars (Plain's other drawings, after the ChatGPT sheet)

// Dots and Bars are one mark per count, so they hold up to five; past that the square draws its fill instead (see square.js).
export const MAX_MARKS = 5;

const FULL = "0.85"; // filled parts, in the square's own text colour
const EMPTY = "0.3"; // empty parts

function dots(done, target) {
  const slot = 24 / target;
  const r = Math.min(3.6, slot * 0.38);
  let out = "";
  for (let i = 0; i < target; i++) {
    const on = i < done;
    out += `<circle cx="${num(slot * (i + 0.5))}" cy="12" r="${num(r)}" ${on ? `fill="currentColor" fill-opacity="${FULL}" stroke="none"` : `fill="none" stroke="currentColor" stroke-opacity="${EMPTY}" stroke-width="1.8"`} data-dot data-on="${on ? 1 : 0}"/>`;
  }
  return out;
}

// A ring that closes: a track and an arc of done/target of it, from twelve o'clock. Empty it is the track alone.
function ring(done, target) {
  const dash = num(100 * share(done, target));
  return (
    `<circle cx="12" cy="12" r="8.6" fill="none" stroke="currentColor" stroke-width="3" stroke-opacity="${EMPTY}"/>` +
    `<circle cx="12" cy="12" r="8.6" fill="none" stroke="currentColor" stroke-opacity="${FULL}" stroke-width="3" stroke-linecap="round" pathLength="100" stroke-dasharray="${dash} 100" transform="rotate(-90 12 12)" data-arc="${dash}"/>`
  );
}

// Stacked bars that fill from the bottom, one per count.
function bars(done, target) {
  const h = Math.min(5, (20 - 2 * (target - 1)) / target);
  const top = (24 - (target * h + (target - 1) * 2)) / 2;
  let out = "";
  for (let i = 0; i < target; i++) {
    const on = i >= target - done;
    out += `<rect x="3" y="${num(top + i * (h + 2))}" width="18" height="${num(h)}" rx="${num(h / 2)}" ${on ? `fill="currentColor" fill-opacity="${FULL}" stroke="none"` : `fill="none" stroke="currentColor" stroke-opacity="${EMPTY}" stroke-width="1.6"`} data-bar data-on="${on ? 1 : 0}"/>`;
  }
  return out;
}

export function progressDrawing(style, done, target) {
  const body = style === "dots" ? dots(done, target) : style === "ring" ? ring(done, target) : style === "bars" ? bars(done, target) : "";
  return body ? `<span class="pd" data-style="${style}" aria-hidden="true">${wrap(body)}</span>` : "";
}
