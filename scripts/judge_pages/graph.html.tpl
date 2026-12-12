<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>What just changed in the graph: a prototype</title>
<style>

/* Tokens copied from the app's tokens.css (light, then dark). */
:root {
  --board-wash-start: #F1E4DA; --board-wash-mid: #E3E6DF; --board-wash-end: #D6E2E4;
  --border: #B5C0C3; --ember-end: #3FC168; --focus-ring: #1E4F75;
  --goal-main: #D9A90F; --goal-main-text: #101418;
  --pillar-1: #2B2F77; --pillar-2: #2A3776; --pillar-3: #293E74; --pillar-4: #274573; --pillar-5: #264C71; --pillar-6: #24526F; --pillar-7: #22596D; --pillar-8: #1F5F6B;
  --square-neutral: #D4DFEB; --square-text: #101418; --square-empty-line: #6A787B;
  --surface-page: #F6F5F2; --surface-panel: #FFFFFF; --surface-subtle: #ECEFF0;
  --text-primary: #20292B; --text-secondary: #4F5E61; --refuse: #8F1D17; --refuse-bg: #FBE7E4;
  --side-darkening: 0.17; --key-fg: #101418; --new-bg: #FFF4CC; --new-line: #B58900; --block-tint: rgba(255,255,255,.28);
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --board-wash-start: #2A2530; --board-wash-mid: #1E2A30; --board-wash-end: #182A2C;
    --border: #687677; --ember-end: #00853C; --focus-ring: #B3DEFA; --goal-main: #E5B93A;
    --pillar-1: #444C93; --pillar-2: #445492; --pillar-3: #445A90; --pillar-4: #43618F; --pillar-5: #44688D; --pillar-6: #436E8B; --pillar-7: #437589; --pillar-8: #427C87;
    --square-neutral: #29313A; --square-text: #FFFFFF; --square-empty-line: #7A8788;
    --surface-page: #14171A; --surface-panel: #1D2527; --surface-subtle: #293336;
    --text-primary: #F2F5F4; --text-secondary: #B7C4C4; --refuse: #FFB4AC; --refuse-bg: #3A1C1A;
    --side-darkening: 0.1; --key-fg: #FFFFFF; --new-bg: #3B3414; --new-line: #E5B93A; --block-tint: rgba(255,255,255,.04);
  }
}
:root[data-theme="dark"] {
  --board-wash-start: #2A2530; --board-wash-mid: #1E2A30; --board-wash-end: #182A2C;
  --border: #687677; --ember-end: #00853C; --focus-ring: #B3DEFA; --goal-main: #E5B93A;
  --pillar-1: #444C93; --pillar-2: #445492; --pillar-3: #445A90; --pillar-4: #43618F; --pillar-5: #44688D; --pillar-6: #436E8B; --pillar-7: #437589; --pillar-8: #427C87;
  --square-neutral: #29313A; --square-text: #FFFFFF; --square-empty-line: #7A8788;
  --surface-page: #14171A; --surface-panel: #1D2527; --surface-subtle: #293336;
  --text-primary: #F2F5F4; --text-secondary: #B7C4C4; --refuse: #FFB4AC; --refuse-bg: #3A1C1A;
  --side-darkening: 0.1; --key-fg: #FFFFFF; --new-bg: #3B3414; --new-line: #E5B93A; --block-tint: rgba(255,255,255,.04);
}
* { box-sizing: border-box; }
html { color-scheme: light dark; }
:root[data-theme="light"] { color-scheme: light; }
:root[data-theme="dark"] { color-scheme: dark; }
body {
  margin: 0; background: var(--surface-page); color: var(--text-primary);
  font: 400 17px/1.45 system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  padding: 10px max(14px, env(safe-area-inset-right)) calc(12px + env(safe-area-inset-bottom)) max(14px, env(safe-area-inset-left));
  max-width: 1320px; margin-inline: auto;
}
@media (max-width: 640px) { body { font-size: 16px; padding: 8px 10px calc(8px + env(safe-area-inset-bottom)); } }
button {
  font-size: 17px; font-weight: 640; line-height: 1.2; font-family: inherit; color: var(--text-primary);
  min-height: 56px; min-width: 56px; padding: 0 22px; border-radius: 12px; border: 0; cursor: pointer;
  background: var(--surface-panel); box-shadow: 0 3px 0 var(--border), 0 0 0 1px var(--border);
  touch-action: manipulation; -webkit-tap-highlight-color: transparent; user-select: none;
}
button:active { transform: translateY(3px); box-shadow: 0 0 0 1px var(--border); }
button:disabled { opacity: .5; cursor: default; }
button.go { background: var(--ember-end); color: var(--key-fg); box-shadow: 0 4px 0 rgba(0,0,0,.3); min-width: 150px; }
button.go:active { transform: translateY(4px); box-shadow: none; }
button:focus-visible, summary:focus-visible { outline: 3px solid var(--focus-ring); outline-offset: 2px; }
.head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 18px; margin-bottom: 8px; }
.head h1 { font-size: 20px; line-height: 1.15; font-weight: 680; letter-spacing: -0.02em; margin: 0; flex: 1 1 260px; }
.marker { font-weight: 640; font-variant-numeric: tabular-nums; }
.dots { display: flex; gap: 6px; flex-wrap: wrap; }
.dots i { width: 11px; height: 11px; border-radius: 50%; background: var(--border); display: block; }
.dots i.on { background: var(--focus-ring); transform: scale(1.25); }
.dots i.past { background: var(--text-secondary); }
.nav { display: flex; gap: 10px; }
.caption {
  background: var(--surface-panel); border-radius: 14px; box-shadow: 0 0 0 1px var(--border);
  padding: 12px 16px; margin: 8px 0 12px; font-size: 20px; line-height: 1.3; font-weight: 640; letter-spacing: -0.01em;
  min-height: 3.3em; display: flex; align-items: center; max-width: 100%;
}
.caption.refused { background: var(--refuse-bg); color: var(--refuse); box-shadow: 0 0 0 2px var(--refuse); }
@media (max-width: 640px) { .caption { font-size: 18px; min-height: 3.5em; padding: 10px 12px; margin: 6px 0 8px; } }
.stage { display: grid; gap: 14px; grid-template-columns: minmax(0, .9fr) minmax(0, .9fr) minmax(0, 1.3fr); align-items: start; }
.story { display: contents; }
.col-grid { order: 3; } .col-talk { order: 1; } .col-store { order: 2; }
@media (max-width: 899px) {
  .stage { grid-template-columns: minmax(0, 1fr); gap: 10px; }
  .col-grid { order: 1; }
  .story { display: block; order: 2; background: var(--surface-panel); border-radius: 14px; box-shadow: 0 0 0 1px var(--border); padding: 10px 12px; }
  .story .panel { background: none; box-shadow: none; padding: 0; }
  .story .col-talk h2, .story .col-store h2 { display: none; }
  .story .col-store { margin-top: 10px; }
  .msg.old { display: none; }
  .callcard .fields { display: block; } .callcard .fields dt { display: none; } .callcard .fields dd { display: inline; } .callcard .fields dd + dt + dd::before { content: " · "; font-weight: 400; }
  .callcard { padding: 8px 12px; margin-bottom: 8px; } .tool { margin-right: 8px; margin-bottom: 4px; }
  .counters { margin: 0 0 4px; } details { margin-top: 2px; } .story .col-store { margin-top: 8px; }
  .stage .col-grid .board { max-width: 330px; } .stage .col-grid .label { min-height: 0; margin-bottom: 8px; } .stage .col-grid .crumbs { min-height: 0; font-size: 15px; }
  .caption { min-height: 3em; }
}
.panel { background: var(--surface-panel); border-radius: 14px; box-shadow: 0 0 0 1px var(--border); padding: 12px 14px; min-width: 0; }
.panel h2 { font-size: 17px; line-height: 1.2; font-weight: 680; margin: 0 0 8px; color: var(--text-secondary); }
.chat { display: flex; flex-direction: column; gap: 8px; }
.msg { padding: 10px 14px; border-radius: 14px; max-width: 92%; overflow-wrap: anywhere; max-width: min(92%, 34em); }
.msg small { display: block; font-size: 15px; font-weight: 640; margin-bottom: 2px; }
.msg.ai { align-self: flex-start; border-top-left-radius: 4px; }
.msg.me { align-self: flex-end; border-top-right-radius: 4px; }
.msg.old { background: var(--surface-subtle); color: var(--text-secondary); }
.msg.new.ai { background: var(--new-bg); box-shadow: 0 0 0 2px var(--new-line); color: var(--text-primary); }
.msg.new.me { background: var(--pillar-1); color: #fff; box-shadow: 0 0 0 3px var(--new-line); }
.callcard { border-radius: 14px; padding: 12px 14px; background: var(--new-bg); box-shadow: 0 0 0 2px var(--new-line); margin-bottom: 10px; }
.callcard.refuse { background: var(--refuse-bg); color: var(--refuse); box-shadow: 0 0 0 2px var(--refuse); }
.tool { display: inline-block; font: 640 17px/1.3 ui-monospace, SFMono-Regular, Menlo, monospace; background: var(--pillar-1); color: #fff; border-radius: 8px; padding: 2px 10px; margin-bottom: 6px; }
.fields { margin: 0; display: grid; grid-template-columns: auto 1fr; gap: 2px 12px; }
.fields dt { color: var(--text-secondary); } .callcard.refuse .fields dt { color: var(--refuse); }
.fields dd { margin: 0; overflow-wrap: anywhere; font-weight: 600; }
.store-line { font-weight: 640; margin: 0; overflow-wrap: anywhere; }
.rule { font: 600 16px/1.35 ui-monospace, SFMono-Regular, Menlo, monospace; overflow-wrap: anywhere; }
.counters { display: flex; gap: 16px; flex-wrap: wrap; margin: 4px 0 8px; color: var(--text-secondary); font-size: 16px; }
.counters b { color: var(--text-primary); font-size: 20px; font-variant-numeric: tabular-nums; }
.counters b.up { background: var(--new-bg); box-shadow: 0 0 0 2px var(--new-line); border-radius: 4px; padding: 0 4px; }
details { margin-top: 8px; } summary { cursor: pointer; min-height: 48px; display: inline-flex; align-items: center; font-weight: 640; color: var(--text-primary); padding: 0 14px; border-radius: 10px; box-shadow: 0 0 0 1px var(--border); }
pre { margin: 0; font: 400 15px/1.4 ui-monospace, SFMono-Regular, Menlo, monospace; white-space: pre-wrap; overflow-wrap: anywhere; background: var(--surface-subtle); padding: 10px; border-radius: 10px; }
/* the board */
.crumbs { font-size: 16px; color: var(--text-secondary); margin: 0 0 6px; min-height: 1.5em; overflow-wrap: anywhere; }
.crumbs b { color: var(--text-primary); }
.board {
  --gap-block: 12px; --cell-gap: 3px; width: 100%; max-width: 500px; margin: 0 auto;
  display: grid; grid-template-columns: repeat(3, 1fr); gap: var(--gap-block); padding: 8px 12px 14px 8px; border-radius: 20px; aspect-ratio: 1;
  background: linear-gradient(150deg, var(--board-wash-start), var(--board-wash-mid) 50%, var(--board-wash-end)); box-shadow: 0 0 0 1px var(--border);
  position: relative;
}
.board.one { grid-template-columns: 1fr; padding: 14px 20px 22px 14px; }
.block { display: grid; grid-template-columns: repeat(3, 1fr); gap: var(--cell-gap); min-width: 0; padding: 3px; border-radius: 10px; background: var(--block-tint); }
.board.one .block { gap: 10px; padding: 8px; border-radius: 16px; }
.cell { position: relative; aspect-ratio: 1; border-radius: 5px; display: grid; place-items: center; min-width: 0; --fold-ground: var(--board-wash-mid); }
.board.one .cell { border-radius: 12px; }
.cell.empty { outline: 1px dotted var(--square-empty-line); outline-offset: -1px; opacity: .55; }
.cell.sq::before { content: ""; position: absolute; inset: 0; border-radius: inherit; background: linear-gradient(rgba(255,255,255,.2), rgba(255,255,255,0) 45%); pointer-events: none; }
.cell.sq svg { width: 52%; height: 52%; fill: currentColor; position: relative; z-index: 1; }
.cell.step, .cell.habit, .cell.milestone { color: var(--square-text); }
.cell.habit::after, .cell.step::after, .cell.milestone::after { content: ""; position: absolute; inset: 0; border-radius: inherit; border: 1.5px solid var(--edge, currentColor); pointer-events: none; }
.board.one .cell.habit::after, .board.one .cell.step::after, .board.one .cell.milestone::after { border-width: 2.5px; }
.cell.habit::after { border-style: dashed; }
.cell.milestone { border-top-right-radius: 0; }
.cell.milestone .fold { position: absolute; right: 0; top: 0; width: 28%; height: 28%; z-index: 3; background: linear-gradient(225deg, var(--fold-ground) 0 calc(50% - 0.75px), var(--edge, currentColor) calc(50% - 0.75px) calc(50% + 0.75px), var(--fold-flap, currentColor) calc(50% + 0.75px)); }
.cell.centre { color: var(--goal-main-text); } .cell.pillar { color: #fff; }
.cell.newest { outline: 4px solid var(--focus-ring); outline-offset: 3px; z-index: 5; }
.board.one .cell.newest { outline-width: 5px; }
.label { margin-top: 8px; font-size: 17px; font-weight: 640; text-align: center; min-height: 3em; overflow-wrap: anywhere; }
.label small.why { background: var(--new-bg); box-shadow: 0 0 0 2px var(--new-line); border-radius: 10px; padding: 6px 10px; margin-top: 6px; color: var(--text-primary); font-weight: 500; }
.label small { display: block; font-weight: 400; color: var(--text-secondary); font-size: 16px; }
.linkchip { margin: 6px auto 0; max-width: 560px; border-radius: 12px; background: var(--new-bg); box-shadow: 0 0 0 2px var(--new-line); padding: 8px 12px; font-size: 16px; overflow-wrap: anywhere; }
.foot { margin: 12px 2px 0; color: var(--text-secondary); font-size: 16px; max-width: 60em; } .foot summary { display: inline-flex; }
/* the one thing that is new moves in; reduced motion: it simply appears */
.enter { animation: enter 380ms cubic-bezier(.2,.7,.2,1) both; }
.enter.d1 { animation-delay: 140ms; } .enter.d2 { animation-delay: 280ms; }
@keyframes enter { from { opacity: 0; transform: translateY(10px); } }
.cell.enter { animation-name: pop; } @keyframes pop { from { opacity: 0; transform: scale(.7); } }
.board.fade { animation: fade 320ms ease-out both; } @keyframes fade { from { opacity: 0; transform: scale(.96); } }
@media (prefers-reduced-motion: reduce) { .enter, .board.fade, .cell.enter { animation: none; } button:active { transform: none; } }
.bottom { display: none; }
@media (max-width: 899px) {
  .bottom { display: flex; gap: 10px; position: sticky; bottom: 0; padding: 8px 0 4px; background: var(--surface-page); }
  .bottom button { flex: 1; } .top-nav { display: none; }
  .head h1 { flex-basis: 100%; font-size: 18px; }
}

/* ---- this page */
.stage2 { display: grid; gap: 14px; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); align-items: start; }
@media (max-width: 899px) { .stage2 { grid-template-columns: minmax(0, 1fr); gap: 10px; } }
.said { display: flex; flex-wrap: wrap; gap: 4px 14px; margin: 0 0 10px; color: var(--text-secondary); }
.said b { color: var(--text-primary); font-weight: 640; }
.hero { display: flex; flex-direction: column; gap: 6px; margin-bottom: 12px; }
.ncard { border-radius: 14px; padding: 10px 14px; background: var(--surface-panel); box-shadow: 0 0 0 1px var(--border); overflow-wrap: anywhere; }
.ncard.new { background: var(--new-bg); box-shadow: 0 0 0 3px var(--new-line); }
.ncard .k { display: block; font-size: 15px; font-weight: 640; color: var(--text-secondary); margin-bottom: 1px; }
.ncard .t { font-size: 18px; font-weight: 640; line-height: 1.3; }
.ncard .p { display: block; margin-top: 4px; font: 400 15px/1.4 ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--text-secondary); }
.arrow { display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 2px 0; text-align: center; }
.arrow .line { width: 3px; height: 26px; background: var(--text-secondary); position: relative; border-radius: 2px; }
.arrow .line::after { content: ""; position: absolute; left: 50%; bottom: -3px; width: 12px; height: 12px; border-right: 3px solid var(--text-secondary); border-bottom: 3px solid var(--text-secondary); transform: translateX(-50%) rotate(45deg); }
.arrow .name { font: 640 16px/1.2 ui-monospace, SFMono-Regular, Menlo, monospace; background: var(--pillar-1); color: #fff; border-radius: 8px; padding: 3px 10px; }
.arrow .why { background: var(--new-bg); box-shadow: 0 0 0 2px var(--new-line); border-radius: 12px; padding: 6px 12px; max-width: 34em; overflow-wrap: anywhere; }
.arrow .why.none { background: none; box-shadow: 0 0 0 1px var(--border); color: var(--text-secondary); }
.arrow .sq { color: var(--text-secondary); font-size: 16px; }
.under { display: block; font-size: 15px; font-weight: 640; color: var(--text-secondary); margin: 0 0 2px; }
.edit { display: grid; grid-template-columns: auto 1fr; gap: 4px 12px; margin-top: 8px; }
.edit dt { color: var(--text-secondary); } .edit dd { margin: 0; font-weight: 600; overflow-wrap: anywhere; }
.edit .was { color: var(--text-secondary); font-weight: 400; text-decoration: line-through; }
.edit .now { background: var(--new-bg); box-shadow: 0 0 0 2px var(--new-line); border-radius: 8px; padding: 0 6px; }
.refusal { border-radius: 14px; padding: 12px 14px; background: var(--refuse-bg); color: var(--refuse); box-shadow: 0 0 0 2px var(--refuse); }
.refusal .r { font: 640 16px/1.35 ui-monospace, SFMono-Regular, Menlo, monospace; overflow-wrap: anywhere; display: block; margin: 4px 0; }
.box { background: var(--surface-panel); border-radius: 14px; box-shadow: 0 0 0 1px var(--border); padding: 12px 14px; margin-bottom: 10px; min-width: 0; }
.box h2 { font-size: 17px; line-height: 1.2; font-weight: 680; margin: 0 0 8px; color: var(--text-secondary); }
.counts { display: flex; gap: 8px 20px; flex-wrap: wrap; }
.counts span { font-size: 16px; color: var(--text-secondary); }
.counts b { color: var(--text-primary); font-size: 20px; font-variant-numeric: tabular-nums; }
.counts b.up { background: var(--new-bg); box-shadow: 0 0 0 2px var(--new-line); border-radius: 6px; padding: 0 5px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 0; padding: 0; list-style: none; }
.chips li { font: 600 15px/1.35 ui-monospace, SFMono-Regular, Menlo, monospace; background: var(--surface-subtle); border-radius: 8px; padding: 3px 9px; overflow-wrap: anywhere; }
.note { margin: 8px 0 0; color: var(--text-secondary); font-size: 16px; max-width: 34em; }
.tree { list-style: none; margin: 0; padding: 0; }
.tree li { padding: 4px 0 4px 0; overflow-wrap: anywhere; border-left: 2px solid var(--border); margin-left: calc(var(--d) * 18px); padding-left: 10px; color: var(--text-secondary); }
.tree li .k { font-size: 15px; font-weight: 640; }
.tree li.hot { color: var(--text-primary); font-weight: 640; background: var(--new-bg); border-radius: 0 8px 8px 0; border-left-color: var(--new-line); }
.tree li.dim { opacity: 1; }
.changes { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }
.changes button { width: 100%; text-align: left; min-height: 48px; padding: 6px 12px; font-size: 16px; font-weight: 500; box-shadow: 0 0 0 1px var(--border); }
.changes button[aria-current="true"] { background: var(--new-bg); box-shadow: 0 0 0 2px var(--new-line); font-weight: 640; }
.changes button:active { transform: none; }
details.fold > summary { min-height: 48px; box-shadow: none; padding: 0; font-weight: 680; color: var(--text-secondary); }
.fold[open] > summary { margin-bottom: 6px; }
details.fold > summary { display: flex; align-items: center; justify-content: space-between; }
details.fold > summary::after { content: "+"; font-size: 24px; font-weight: 400; line-height: 1; }
details.fold[open] > summary::after { content: "\2212"; }
.enter { animation: enter 380ms cubic-bezier(.2,.7,.2,1) both; } .enter.d1 { animation-delay: 140ms; } .enter.d2 { animation-delay: 280ms; }
@keyframes enter { from { opacity: 0; transform: translateY(10px); } }
@media (prefers-reduced-motion: reduce) { .enter { animation: none; } }
</style>
</head>
<body>
<div class="head">
  <h1>What just changed in the graph</h1>
  <span class="marker" id="marker"></span>
  <div class="dots" id="dots" aria-hidden="true"></div>
  <div class="nav top-nav"><button id="prev">Previous change</button><button id="next" class="go">Next change</button></div>
</div>
<div class="caption" id="caption" aria-live="polite"></div>
<div class="stage2">
  <div id="main"></div>
  <div id="side"></div>
</div>
<div class="bottom"><button id="prev2">Previous change</button><button id="next2" class="go">Next change</button></div>
<details class="foot"><summary>About this page</summary><p style="margin:8px 0 0">Doug is an invented claims adjuster. Every change here was made on an empty scratch store with the app's own operations, in the order the setup asks for them, and read back from the store afterwards. The rule names are the constraints the store declares for what was written; the store does not report which ones ran. Arrow keys, or a swipe, also move between changes.</p></details>
<script>
const STEPS = @@DATA@@.steps, N = STEPS.length;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
let cur = 0;
const KIND = { "Main goal": "Main goal", Pillar: "Pillar", Milestone: "Milestone", Step: "Step", Habit: "Habit" };

function heroHtml(S, e) {
  const h = S.hero, a = e ? " enter" : "";
  if (h.type === "add") {
    const why = h.link.reason ? `<div class="why${a} d1"><b>Because:</b> ${esc(h.link.reason)}</div>` : `<div class="why none${a} d1">No reason yet. The next question asks for it.</div>`;
    return `<div class="hero"><div class="ncard new${a}"><span class="k">New: ${esc(h.child.kind)}</span><span class="t">${esc(h.child.title)}</span></div>
      <div class="arrow${a} d1"><span class="line"></span><span class="name">${esc(h.link.name)}</span><span class="sq">square ${h.link.square}</span>${why}</div>
      <div class="ncard${a} d2"><span class="under">It hangs under</span><span class="t">${esc(h.parent.title)}</span></div></div>`;
  }
  if (h.type === "node") return `<div class="hero"><div class="ncard new${a}"><span class="k">New: ${esc(h.child.kind)}</span><span class="t">${esc(h.child.title)}</span>${h.props.map((p) => `<span class="p">${esc(p)}</span>`).join("")}</div><div class="why none">No link yet: nothing is above it.</div></div>`;
  if (h.type === "edit") return `<div class="hero"><div class="ncard${a}"><span class="k">${esc(h.target.kind)}</span><span class="t">${esc(h.target.title)}</span>
    <dl class="edit"><dt>${esc(h.field)}</dt><dd><span class="was">${esc(h.before)}</span></dd><dt>now</dt><dd><span class="now">${esc(h.after)}</span></dd><dt>revision</dt><dd>${h.rev[0]} → ${h.rev[1]}</dd></dl></div></div>`;
  if (h.type === "linkedit") return `<div class="hero"><div class="ncard${a}"><span class="k">${esc(h.child.kind)}</span><span class="t">${esc(h.child.title)}</span></div>
    <div class="arrow${a} d1"><span class="line"></span><span class="name">${esc(h.link.name)}</span><span class="sq">square ${h.link.square}</span><div class="why none"><span class="was" style="text-decoration:line-through">${esc(h.link.before)}</span></div><div class="why"><b>Because:</b> ${esc(h.link.after)}</div></div>
    <div class="ncard${a} d2"><span class="under">It hangs under</span><span class="t">${esc(h.parent.title)}</span></div></div>`;
  if (h.type === "refuse") return `<div class="hero"><div class="refusal${a}"><b>The store refused this save</b><span class="r">${esc(h.rule).replace(/_/g, "_<wbr>")}</span>${esc(h.message)}<span class="r" style="font-weight:400">The AI had sent ${esc(h.asked)}. Nothing was kept.</span></div></div>`;
  if (h.type === "event") return `<div class="hero"><div class="ncard new${a}"><span class="k">New: event ${esc(h.event.seq)}</span><span class="t">A ${esc(h.event.kind)}, by ${esc(h.event.actor)}</span><span class="p">day ${esc(h.event.day)}</span></div>
    <div class="arrow${a} d1"><span class="line"></span><span class="name">${esc(h.link.name)}</span><span class="sq">${esc(h.link.word)}</span></div>
    <div class="ncard${a} d2"><span class="k">${esc(h.target.kind)}</span><span class="t">${esc(h.target.title)}</span><span class="p">not edited</span></div></div>`;
  return "";
}
function depth(tree, n) { let d = 0, p = n.parent; while (p) { d++; p = (tree.find((x) => x.id === p) || {}).parent; } return d; }
function order(tree) { const out = [], kids = (id) => tree.filter((n) => n.parent === id).sort((a, b) => (a.pos || 0) - (b.pos || 0)); const walk = (n) => { out.push(n); kids(n.id).forEach(walk); }; tree.filter((n) => !n.parent).forEach(walk); return out; }
function render(animate) {
  const S = STEPS[cur], h = S.hero;
  const hot = h.child ? h.child.id : null;
  const hotId = h.type === "event" ? "paste-the-stripe-checkout" : h.type === "edit" ? (h.field === "schedule" ? "laptop-shut-at-7" : "ship-my-estimate-checker") : h.type === "linkedit" ? "live-and-taking-payments" : hot;
  $("caption").textContent = S.caption; $("caption").className = "caption" + (h.type === "refuse" ? " refused" : "");
  $("marker").textContent = `Change ${cur + 1} of ${N}`;
  $("dots").innerHTML = STEPS.map((_, i) => `<i class="${i === cur ? "on" : i < cur ? "past" : ""}"></i>`).join("");
  for (const id of ["prev", "prev2"]) $(id).disabled = cur === 0;
  for (const id of ["next", "next2"]) $(id).textContent = cur === N - 1 ? "Start again" : "Next change";
  const b = S.before, af = S.after, c = (k) => `<span><b class="${b[k] !== af[k] ? "up" : ""}">${b[k] === af[k] ? af[k] : b[k] + " → " + af[k]}</b> ${k}</span>`;
  const rules = S.rules.length ? `<ul class="chips">${S.rules.map((r) => `<li>${esc(r).replace(/_/g, "_<wbr>")}</li>`).join("")}</ul>` : "";
  $("main").innerHTML = `<p class="said"><span>Doug: <b>${esc(S.said)}</b></span><span>The AI called: <b>${esc(S.call)}</b></span></p>` + heroHtml(S, animate) +
    `<div class="box"><h2>What the store holds</h2><div class="counts">${c("things")}${c("links")}${c("events")}</div></div>` +
    `<div class="box"><h2>${S.rules.length ? "Rules Relate checked on what was written" : "Rules"}</h2>${rules}${S.rules_note ? `<p class="note">${esc(S.rules_note)}</p>` : ""}</div>` +
    `<details><summary>Show the call</summary><pre>${esc(JSON.stringify(S.raw, null, 2))}</pre></details>`;
  const tree = order(S.tree), wide = matchMedia("(min-width: 900px)").matches;
  const open = (document.getElementById("treeD") || {}).open;
  $("side").innerHTML = `<details class="box fold" id="treeD" ${wide || open ? "open" : ""}><summary>The whole graph so far (${S.tree.length} ${S.tree.length === 1 ? "thing" : "things"})</summary><ul class="tree">${tree.map((n) => `<li class="${n.id === hotId ? "hot" : ""}" style="--d:${depth(S.tree, n)}"><span class="k">${esc(n.kind)}</span> ${esc(n.title)}</li>`).join("")}</ul></details>` +
    `<details class="box fold" ${wide ? "open" : ""}><summary>All the changes</summary><ol class="changes">${STEPS.map((s, i) => `<li><button data-i="${i}" ${i === cur ? 'aria-current="true"' : ""}>${i + 1}. ${esc(s.call)}: ${esc(s.said.length > 34 ? s.said.slice(0, 33) + "…" : s.said)}</button></li>`).join("")}</ol></details>`;
  document.querySelectorAll(".changes button").forEach((bt) => { bt.onclick = () => { cur = +bt.dataset.i; render(true); }; });
  if (location.hash !== "#" + (cur + 1)) history.replaceState(null, "", "#" + (cur + 1));
}
function go(d) { if (d > 0 && cur === N - 1) { cur = 0; render(true); return; } const n = Math.min(N - 1, Math.max(0, cur + d)); if (n === cur) return; cur = n; render(true); }
for (const id of ["prev", "prev2"]) $(id).onclick = () => go(-1);
for (const id of ["next", "next2"]) $(id).onclick = () => go(1);
addEventListener("keydown", (e) => { if (e.key === "ArrowRight") go(1); else if (e.key === "ArrowLeft") go(-1); else if (e.key === "t" || e.key === "T") { const v = { auto: "light", light: "dark", dark: "auto" }[document.documentElement.dataset.theme || "auto"]; if (v === "auto") document.documentElement.removeAttribute("data-theme"); else document.documentElement.dataset.theme = v; } });
let sx = null, sy = null;
document.querySelector(".stage2").addEventListener("touchstart", (e) => { sx = e.touches[0].clientX; sy = e.touches[0].clientY; }, { passive: true });
document.querySelector(".stage2").addEventListener("touchend", (e) => { if (sx === null) return; const dx = e.changedTouches[0].clientX - sx, dy = e.changedTouches[0].clientY - sy; sx = null; if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) go(dx < 0 ? 1 : -1); }, { passive: true });
const hh = parseInt(location.hash.slice(1)); if (hh >= 1 && hh <= N) cur = hh - 1;
const qq = new URLSearchParams(location.search); if (qq.get("theme")) document.documentElement.dataset.theme = qq.get("theme");
render(false);
</script>
</body>
</html>
