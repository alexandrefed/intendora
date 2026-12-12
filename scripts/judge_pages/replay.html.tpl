<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>How Intendora sets up a goal: step by step</title>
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
.cell.tl { grid-template: "t" 1fr "b" auto "i" auto / 1fr; align-items: start; justify-items: start; padding: 8% 9% 7%; text-align: left; }
.cell.tl .tt { font-weight: 650; line-height: 1.15; letter-spacing: -0.01em; font-size: clamp(15px, 2.6vw, 20px); hyphens: auto; overflow-wrap: break-word; max-width: 100%; position: relative; z-index: 1; }
.cell.tl .tb { font-size: 15px; line-height: 1.2; position: relative; z-index: 1; }
.cell.tl .ti { display: flex; align-items: center; justify-content: space-between; width: 100%; position: relative; z-index: 1; min-height: 20px; }
.cell.tl .ti svg { position: static; width: 22px; height: 22px; fill: currentColor; }
.cell.tl .tc { margin-left: auto; font-size: 15px; font-weight: 700; font-variant-numeric: tabular-nums; }
.cell.tl .tt { hyphens: manual; overflow-wrap: normal; }
.cell.tl.milestone .tb, .cell.tl.milestone .ti { display: inline; }
.cell.tl.milestone { display: flex; flex-wrap: wrap; align-content: flex-start; }
.cell.tl.milestone .tt { flex: 0 0 100%; }
.cell.tl.milestone .tb { margin-right: auto; align-self: flex-end; }
.cell.tl.milestone .ti { margin-left: auto; align-self: flex-end; width: auto; }
.callcard .store-line { margin-top: 8px; }
.cell.sq.tl::before { z-index: 0; }
.olds > summary { display: none; }
.chat > .olds { order: -1; }
.closing-box { padding: 4px 2px; } .closing-box p { margin: 0 0 12px; font-size: 18px; line-height: 1.4; font-weight: 600; max-width: 34em; }
.closing-box.next p { font-weight: 500; } .closing-box code { font: 600 15px/1.4 ui-monospace, SFMono-Regular, Menlo, monospace; background: var(--surface-subtle); border-radius: 6px; padding: 1px 6px; overflow-wrap: anywhere; }
body.closing .col-talk h2, body.closing .col-store h2 { display: none; }
@media (max-width: 899px) {
  .bottom { display: flex; gap: 10px; position: fixed; left: 0; right: 0; bottom: 0; padding: 8px 10px calc(8px + env(safe-area-inset-bottom)); background: var(--surface-page); box-shadow: 0 -1px 0 var(--border); z-index: 10; }
  body { padding-bottom: calc(96px + env(safe-area-inset-bottom)); }
  .head h1 { display: none; }
  .olds > summary { display: inline-flex; min-height: 48px; align-items: center; padding: 0 14px; border-radius: 10px; box-shadow: 0 0 0 1px var(--border); font-weight: 640; cursor: pointer; margin-bottom: 6px; }
  .stage .col-grid .board { padding: 6px 9px 10px 6px; }
  .stage .col-grid .board.one { padding: 8px 12px 12px 8px; }
  .board.one .block { gap: 5px; padding: 5px; border-radius: 10px; }
  .cell.tl .tt { font-size: 15px; } .cell.tl { padding: 6% 7% 6%; }
  .stage .col-grid .crumbs.one { display: none; }
  .stage .col-grid .label:has(small) .lt { display: none; }
  .stage .col-grid .label small.sub { display: none; } .stage .col-grid .label:has(small.sub) { display: none; }
  .callcard .store-line { margin-top: 0; }
  .cell.tl.milestone .tt { margin-top: 27%; }
  .callcard.refuse p:not(.rule):not(.store-line) { display: none; }
  #oldsPhone .olds { margin: 0 0 4px; }
  .callcard .rule { font-size: 15px; margin: 2px 0; } .callcard.refuse .tool { margin-bottom: 2px; }
  .stage .col-grid .label small.why { margin-top: 0; }
  .stage .col-grid .board { max-width: 244px; } .stage .col-grid .board.one { max-width: 292px; }
  .stage .col-grid .label:not(:has(small)) { display: none; }
  .stage .col-grid .crumbs { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-bottom: 4px; }
  .callcard .fields dt:nth-of-type(3), .callcard .fields dd:nth-of-type(3) { display: none; }
  .caption { padding: 8px 12px; margin: 4px 0 6px; min-height: 0; font-size: 17px; }
  .head { margin-bottom: 2px; gap: 4px 12px; }
  .story { padding: 8px 10px; } .msg { padding: 7px 11px; } .chat { gap: 6px; }
  .callcard { padding: 8px 12px; margin-bottom: 6px; }
  .callcard .store-line { display: inline; margin-right: 6px; } .callcard .store-line + p { display: inline; }
  .story .col-store { margin-top: 6px; }
  .bottom button { flex: 1; } .top-nav { display: none; }
  .head h1 { flex-basis: 100%; font-size: 18px; }
}
</style>
</head>
<body>
<div class="head">
  <h1>How Intendora sets up a goal, step by step</h1>
  <span class="marker" id="marker">Step 1 of 14</span>
  <div class="dots" id="dots" aria-hidden="true"></div>
  <div class="nav top-nav"><button id="prev">Previous step</button><button id="next" class="go">Next step</button></div>
</div>
<div class="caption" id="caption" aria-live="polite"></div>
<div class="stage" id="stage">
  <div class="story">
  <section class="panel col-talk"><h2>Doug and his AI</h2><div class="chat" id="chat"></div></section>
  <section class="panel col-store"><h2>What the AI and Intendora say to each other</h2><div id="call"></div><div id="oldsPhone"></div></section>
  </div>
  <section class="col-grid"><p class="crumbs" id="crumbs"></p><div class="board" id="board" role="img" aria-label="Doug's grid, filling in"></div><div class="label" id="label"></div></section>
</div>
<div class="bottom"><button id="prev2">Previous step</button><button id="next2" class="go">Next step</button></div>
<details class="foot"><summary>About this replay</summary><p style="margin:8px 0 0">Doug is an invented claims adjuster shipping his first paid app. The questions are the setup script (version @@VERSION@@) as the store holds it; the answers are what the store gave when the same calls were made on an empty store. Arrow keys, or a swipe, also move between steps.</p></details>
<script>
const DATA = @@DATA@@;
const ICONS = @@ICONS@@;
const STEPS = DATA.steps, N = STEPS.length;
const RING = [0, 1, 2, 5, 8, 7, 6, 3];           // positions 1..8 run clockwise from the top left
const TITLES = @@TITLES@@;
const $ = (id) => document.getElementById(id);
let cur = 0, dir = 1;

function stateAt(k) {
  const sq = { overview: {}, pillars: {}, milestone: {} }; let done = false, reasons = {}; const P = (id) => (sq.pillars[id] = sq.pillars[id] || {});
  for (let i = 0; i <= k; i++) {
    const n = STEPS[i].new; if (!n) continue;
    if (n.kind === "goal") sq.overview["4:4"] = { kind: "centre", id: n.id };
    else if (n.kind === "pillar") { const b = RING[n.pos - 1]; sq.overview["4:" + b] = { kind: "pillar", n: n.pos, id: n.id }; sq.overview[b + ":4"] = { kind: "pillar", n: n.pos, id: n.id }; P(n.id)["4:4"] = { kind: "pillar", n: n.pos, id: n.id }; }
    else if (n.kind === "milestone") { sq.overview[RING[n.ppos - 1] + ":" + RING[n.pos - 1]] = { kind: "milestone", id: n.id }; P(n.parent)["4:" + RING[n.pos - 1]] = { kind: "milestone", id: n.id }; sq.milestone["4:4"] = { kind: "milestone", id: n.id }; }
    else if (n.kind === "habit") { sq.overview[RING[n.ppos - 1] + ":" + RING[n.pos - 1]] = { kind: "habit", id: n.id }; P(n.parent)["4:" + RING[n.pos - 1]] = { kind: "habit", id: n.id }; }
    else if (n.kind === "step") sq.milestone["4:" + RING[n.pos - 1]] = { kind: "step", id: n.id };
    else if (n.kind === "done") done = true;
    else if (n.kind === "reason") reasons[n.id] = n.text;
  }
  return { sq, done, reasons };
}

function css(v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); }
function hexToRgb(h) { h = h.replace("#", ""); return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)); }
function darken(h, k) { const [r, g, b] = hexToRgb(h); const f = 1 - k; return `rgb(${Math.round(r * f)},${Math.round(g * f)},${Math.round(b * f)})`; }
function wall(face, height, scale) {
  const k = parseFloat(css("--side-darkening")) || 0.17, col = darken(face, k), h = height * scale, steps = [];
  for (let i = 1; i <= Math.floor(h); i++) steps.push(`${(i * 0.8).toFixed(1)}px ${i}px 0 ${col}`);
  if (h > Math.floor(h)) steps.push(`${(h * 0.8).toFixed(2)}px ${h.toFixed(2)}px 0 ${col}`);
  steps.push(`${(h * 1.4).toFixed(1)}px ${(h * 1.9).toFixed(1)}px ${(3 + h).toFixed(1)}px rgba(20,20,30,.22)`);
  return steps.join(",");
}
const icon = (name) => `<svg viewBox="0 0 256 256" aria-hidden="true">${ICONS[name]}</svg>`;
const PILLAR_ICON = @@PILLAR_ICON@@;
const TILE = @@TILE@@;
const TYPE_ICON = { centre: "target", pillar: "target", milestone: "flag-pennant", step: "arrow-fat-line-right", habit: "repeat" };
const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

function cellEl(sq, scale, newId, done, animate, tile) {
  const el = document.createElement("div");
  if (!sq) { el.className = "cell empty"; return el; }
  el.className = "cell sq " + sq.kind;
  let face, h;
  if (sq.kind === "centre") { face = css("--goal-main"); h = 6; }
  else if (sq.kind === "pillar") { face = css("--pillar-" + sq.n); h = 6; }
  else {
    face = css("--square-neutral"); h = sq.kind === "milestone" ? 1.5 : 2;
    if (sq.kind === "step" && done) { face = css("--ember-end"); h = 9; el.style.color = "#fff"; }
    el.style.setProperty("--edge", darken(face, 0.45)); el.style.setProperty("--fold-flap", darken(face, 0.25));
  }
  el.style.background = face; el.style.boxShadow = wall(face, h, scale);
  if (sq.kind === "pillar" || sq.kind === "centre") el.style.transform = "translate(-1px,-1px)";
  const ic = sq.kind === "pillar" ? PILLAR_ICON[sq.id] : TYPE_ICON[sq.kind], T = TILE[sq.id] || {};
  if (tile) {
    el.classList.add("tl");
    const done2 = sq.kind === "step" && done;
    el.innerHTML = `<span class="tt">${esc(T.t || "")}</span>` + (T.by ? `<span class="tb">${esc(T.by)}</span>` : "") +
      `<span class="ti">${sq.kind === "milestone" || sq.kind === "habit" ? "" : icon(ic)}${T.ct ? `<span class="tc">${esc(T.ct)}</span>` : ""}</span>` + (sq.kind === "milestone" ? '<i class="fold"></i>' : "");
  } else el.innerHTML = icon(ic) + (sq.kind === "milestone" ? '<i class="fold"></i>' : "");
  if (sq.id === newId) el.classList.add("newest"); if (sq.id === newId && animate) el.classList.add("enter");
  return el;
}
function buildBoard(S, st, animate, fade) {
  const board = $("board"), view = S.view, newId = S.new && S.new.id;
  board.className = "board" + (view === "overview" ? "" : " one") + (fade ? " fade" : "");
  board.innerHTML = "";
  const w = board.clientWidth || 360;
  if (view === "overview") {
    const scale = Math.min(1, ((w - 60) / 9) / 46);
    for (let b = 0; b < 9; b++) {
      const blk = document.createElement("div"); blk.className = "block";
      for (let c = 0; c < 9; c++) blk.append(cellEl(st.sq.overview[b + ":" + c], scale, newId, st.done, animate));
      board.append(blk);
    }
  } else {
    const scale = Math.min(2.4, ((w - 80) / 3) / 46), blk = document.createElement("div"); blk.className = "block";
    const set = view === "milestone" ? st.sq.milestone : st.sq.pillars[view.slice(7)]; for (let c = 0; c < 9; c++) blk.append(cellEl(set["4:" + c], scale, newId, st.done, animate, true));
    board.append(blk);
  }
}
function crumbsFor(S) {
  const a = ["Main goal"]; if (S.view === "milestone") a.push(TITLES[@@P1@@], TITLES[@@M1@@]); else if (S.view !== "overview") a.push(TITLES[S.view.slice(7)]);
  return a.map((x, i) => i === a.length - 1 ? `<b>${esc(x)}</b>` : esc(x)).join(" › ");
}
function labelFor(S, st) {
  const n = S.new; if (!n) return S.close ? "Doug's grid after his first sitting" : "";
  const kind = { goal: "Main goal", pillar: "Pillar", milestone: "Milestone", step: "Step", habit: "Habit", done: "Step done", view: "Pillar", mark: "Main goal", reason: "Pillar" }[n.kind];
  if (n.kind === "done") return `Step done: ${esc(TITLES[n.id])}<small>It rose and turned green.</small>`;
  if (n.kind === "reason") return `<span class="lt">Pillar: ${esc(TITLES[n.id])}</span><small class="why">The link says: ${esc(n.text)}</small>`;
  if (n.kind === "sched") return `Habit: ${esc(TITLES[n.id])}<small class="sub">${n.ok ? "Its schedule is saved: daily." : "Its schedule is not saved yet."}</small>`;
  if (n.kind === "mark") return `Main goal<small class="sub">It now has a finish line.</small>`;
  return `${kind}: ${esc(TITLES[n.id] || "")}`;
}
function renderCall(S, animate) {
  const c = S.call, e = animate ? " enter" : "", ref = S.refused;
  let h = `<div class="callcard${ref ? " refuse" : ""}${e}"><span class="tool">${esc(c.tool)}</span><dl class="fields"><dt>What</dt><dd>${esc(c.kind)}</dd>` +
    (c.value ? `<dt>Words</dt><dd>${esc(c.value)}</dd>` : "") + (c.under ? `<dt>Under</dt><dd>${esc(c.under)}</dd>` : "") + `</dl>` +
    `<p class="store-line">${ref ? "The store refused" : "The store answered"}</p>` +
    (ref ? `<p class="rule">${esc(ref.rule).replace(/_/g, "_<wbr>")}</p><p style="margin:4px 0 0">${esc(ref.message)}</p>` : `<p style="margin:0">${esc(S.store)}</p>`) +
    (S.nextq ? `<p style="margin:4px 0 0"><b>The next question:</b> ${esc(S.nextq)}</p>` : "") + `</div>`;
  const prev = cur ? STEPS[cur - 1].counts : { things: 0, links: 0, events: 0 }, c2 = S.counts;
  h += `<div class="counters" aria-label="What the store holds">` + ["things", "links", "events"].map((k) => `<span><b class="${c2[k] !== prev[k] ? "up" : ""}">${c2[k]}</b> ${k}</span>`).join("") + `</div>`;
  h += `<details><summary>Show the call</summary><pre>${esc(JSON.stringify(S.raw, null, 2))}</pre></details>`;
  $("call").innerHTML = h;
}
function renderChat(animate) {
  const lines = [];
  for (let i = 0; i <= cur; i++) {
    const S = STEPS[i]; if (S.ai) lines.push({ who: "ai", text: S.ai, now: i === cur }); if (S.me) lines.push({ who: "me", text: S.me, now: i === cur });
  }
  const keep = lines.slice(-4), wide = matchMedia("(min-width: 900px)").matches;
  const bub = (l) => `<div class="msg ${l.who} ${l.now ? "new" : "old"}${l.now && animate ? " enter" : ""}"><small>${l.who === "ai" ? "AI" : "Doug"}</small>${esc(l.text)}</div>`;
  const olds = keep.filter((l) => !l.now), news = keep.filter((l) => l.now);
  const oldsHtml = olds.length ? `<details class="olds" ${wide ? "open" : ""}><summary>Earlier</summary>${olds.map(bub).join("")}</details>` : "";
  $("chat").innerHTML = (wide ? oldsHtml : "") + news.map(bub).join(""); $("oldsPhone").innerHTML = wide ? "" : oldsHtml;
}
function renderClose() {
  $("chat").innerHTML = `<div class="closing-box"><p>The questions, their order and the rules live in the Relate store, not in the AI.</p><p>Every answer is a node, with its reason on a link.</p><p>A refusal comes from the store, by name.</p></div>`;
  $("call").innerHTML = `<div class="closing-box next"><b>Next</b><p>Open the demo and look at Doug's finished grid: <code>uv run intendora demo</code>.</p><p>Or connect your own AI to Doug's grid: <code>uvx intendora start --demo</code>, then <code>uvx intendora connect claude-code</code>.</p></div>`;
}
let lastView = null;
function render(animate) {
  const S = STEPS[cur], st = stateAt(cur);
  $("caption").textContent = S.caption; $("caption").className = "caption" + (S.refused ? " refused" : "");
  $("marker").textContent = `Step ${cur + 1} of ${N}`;
  $("dots").innerHTML = STEPS.map((_, i) => `<i class="${i === cur ? "on" : i < cur ? "past" : ""}"></i>`).join("");
  for (const id of ["prev", "prev2"]) $(id).disabled = cur === 0;
  for (const id of ["next", "next2"]) { $(id).disabled = false; $(id).textContent = cur === N - 1 ? "Start again" : "Next step"; }
  if (S.close) renderClose(); else { renderChat(animate); renderCall(S, animate); }
  document.body.classList.toggle("closing", !!S.close);
  const viewChanged = lastView !== null && lastView !== S.view; lastView = S.view;
  buildBoard(S, st, animate, animate && viewChanged);
  $("crumbs").innerHTML = crumbsFor(S); $("crumbs").classList.toggle("one", S.view === "overview"); $("label").innerHTML = labelFor(S, st); { const lb = $("label"); if (lb.firstChild && lb.firstChild.nodeType === 3) { const sp = document.createElement("span"); sp.className = "lt"; sp.textContent = lb.firstChild.textContent; lb.replaceChild(sp, lb.firstChild); } }
  if (location.hash !== "#" + (cur + 1)) history.replaceState(null, "", "#" + (cur + 1));
}
function go(d) { if (d > 0 && cur === N - 1) { cur = 0; render(true); return; } const n = Math.min(N - 1, Math.max(0, cur + d)); if (n === cur) return; dir = d; cur = n; render(true); }
for (const id of ["prev", "prev2"]) $(id).onclick = () => go(-1);
for (const id of ["next", "next2"]) $(id).onclick = () => go(1);
addEventListener("keydown", (e) => {
  if (e.key === "ArrowRight") go(1); else if (e.key === "ArrowLeft") go(-1);
  else if (e.key === "t" || e.key === "T") { const v = { auto: "light", light: "dark", dark: "auto" }[document.documentElement.dataset.theme || "auto"]; if (v === "auto") document.documentElement.removeAttribute("data-theme"); else document.documentElement.dataset.theme = v; render(false); }
});
let sx = null, sy = null;
$("stage").addEventListener("touchstart", (e) => { sx = e.touches[0].clientX; sy = e.touches[0].clientY; }, { passive: true });
$("stage").addEventListener("touchend", (e) => { if (sx === null) return; const dx = e.changedTouches[0].clientX - sx, dy = e.changedTouches[0].clientY - sy; sx = null; if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) go(dx < 0 ? 1 : -1); }, { passive: true });
addEventListener("resize", () => render(false));
const h = parseInt(location.hash.slice(1)); if (h >= 1 && h <= N) cur = h - 1;
const q = new URLSearchParams(location.search); if (q.get("step")) cur = Math.min(N, Math.max(1, +q.get("step"))) - 1; if (q.get("theme")) { document.documentElement.dataset.theme = q.get("theme"); }
render(false);
</script>
</body>
</html>
