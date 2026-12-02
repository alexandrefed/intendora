// Keeps the open page in step with the service without ever polling. The page learns it is behind from a write's answer
// (its patch was taken at another seq), when it comes back into view, and when the day changes (one timer, set for the
// service's own next_day_start_at). Each time it makes one read of the day and paints only what differs.
import { read, onAnswer, seenSeq } from "./api.js";

const REARM_MS = 60000;
const MAX_MS = 2 ** 31 - 1;
const SAY_MS = 10000;

const order = (_key, value) =>
  value && typeof value === "object" && !Array.isArray(value)
    ? Object.fromEntries(Object.keys(value).sort().map((k) => [k, value[k]]))
    : value;
const same = (a, b) => JSON.stringify(a, order) === JSON.stringify(b, order);

export function createFreshness({ day, trail, menu, onDay, onRefreshFailed = () => {}, onRefreshed = () => {} }) {
  let seq = Math.max(typeof day.seq === "number" ? day.seq : 0, seenSeq());
  let today = day.day;
  let header = day.header || {};
  let timer = 0;
  let flight = null;
  let readAt = day.generated_at || "";
  let failure = null; // the last read's own-error answer, when it was one
  const stale = new Set();
  const top = () => trail[trail.length - 1];

  const say = (words) => {
    const el = document.getElementById("notice");
    if (!el) return;
    el.replaceChildren(document.createTextNode(words));
    setTimeout(() => {
      if (el.textContent === words) el.replaceChildren();
    }, SAY_MS);
  };

  // What the read says that the grid does not already show.
  const paint = (ctx, body) => {
    const have = new Map(ctx.grid.cells.map((c) => [c.cell, c.node_id]));
    const patch = {
      nodes: (body.nodes || []).filter((n) => !same(n, ctx.grid.nodeOf(n.node_id))),
      cells: (body.cells || []).filter((c) => have.get(c.cell) !== c.node_id),
    };
    if (patch.nodes.length || patch.cells.length) {
      ctx.grid.apply(patch, true);
      ctx.views.refresh(patch);
    }
    stale.delete(ctx);
  };

  const load = (centre, probe = false) => {
    if (flight && flight.centre === centre && !probe) return flight.promise;
    const promise = (async () => {
      try {
        failure = null;
        const out = await read(`/api/day${centre ? `?centre=${encodeURIComponent(centre)}` : ""}`, { probe });
        // A copy the worker kept (the server could not be reached) is not an answer: nothing is painted from it.
        if (out.app) failure = out;
        return out.ok && !out.kept && Array.isArray(out.answer.cells) ? out.answer : null;
      } finally {
        flight = null;
      }
    })();
    flight = { centre, promise };
    return promise;
  };

  const arm = (iso, delay) => {
    clearTimeout(timer);
    const target = Date.parse(iso);
    if (Number.isNaN(target)) return;
    const wait = delay !== undefined ? delay : target - Date.now() > 0 ? target - Date.now() : REARM_MS;
    timer = setTimeout(() => (Date.now() < target - 500 && delay === undefined ? arm(iso) : crossed(iso)), Math.min(wait, MAX_MS));
  };

  const crossed = async (iso) => {
    const result = await sync();
    if (!result) return arm(iso, REARM_MS);
    if (result.newDay) say("A new day has started.");
  };

  // One read of the day for `ctx` (the grid on show by default) and a repaint of what differs. Answers false when it could not.
  async function sync(ctx = top(), probe = false) {
    const body = await load(ctx.centre, probe);
    if (!body && failure) onRefreshFailed({ message: failure.said, at: readAt });
    if (body) onRefreshed();
    if (!body || !trail.includes(ctx) || (typeof body.seq === "number" && body.seq < seq)) return false;
    const moved = typeof body.seq === "number" && body.seq !== seq;
    const newDay = !!body.day && body.day !== today;
    paint(ctx, body);
    if (body.generated_at) readAt = body.generated_at;
    if (moved || newDay) for (const c of trail) if (c !== ctx) stale.add(c);
    if (typeof body.seq === "number") seq = body.seq;
    const changed = Object.keys(body.header || {}).filter((k) => !same(body.header[k], header[k]));
    if (changed.length) menu.update(Object.fromEntries(changed.map((k) => [k, body.header[k]])));
    header = body.header || header;
    if (newDay) {
      today = body.day;
      onDay(body.day);
    }
    if (body.next_day_start_at) arm(body.next_day_start_at);
    return { newDay };
  }

  // A write's answer names the seq its patch was taken at: another seq than the page's own means the page was behind.
  onAnswer((answer) => {
    const patch = answer.patch || {};
    const behind = (typeof patch.base_seq === "number" && patch.base_seq !== seq) || (!!answer.day && answer.day !== today);
    if (typeof answer.seq === "number") seq = Math.max(seq, answer.seq);
    if (!behind) return;
    for (const c of trail) if (c !== top()) stale.add(c);
    sync();
  });

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState !== "visible") return;
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    sync().then((r) => r && r.newDay && say("A new day has started."));
  });

  if (day.next_day_start_at) arm(day.next_day_start_at);

  return {
    // The page's one read of the main day, shared: asked while one is on its way, it is the same read (never a second request).
    readDay: () => load(null),
    // One read now, painted; true when the server answered. `readAt` is the time of the last good read.
    retry: async () => !!(await sync(top(), true)),
    readAt: () => readAt,
    // The grids other than `writer` no longer show what a write in `writer` changed.
    leftBehind(writer) {
      for (const c of trail) if (c !== writer) stale.add(c);
    },
    // A grid comes back into view: one read if anything was written or changed while it was away.
    arrive(ctx) {
      if (stale.has(ctx)) sync(ctx);
    },
    // A read of another grid made by the page (a Goal's own 9x9) names the seq it saw.
    seen(body) {
      if (typeof body.seq === "number" && body.seq !== seq) {
        for (const c of trail) stale.add(c);
        seq = Math.max(seq, body.seq);
      }
    },
  };
}
