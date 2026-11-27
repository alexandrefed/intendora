const $ = id => document.getElementById(id);
function clearErr(){if($('err').textContent) $('err').textContent=''}
function el(tag, cls, text){const e=document.createElement(tag); if(cls) e.className=cls; if(text!==undefined) e.textContent=text; return e}
// The server sends nine blocks of nine cells in reading order (row by row), the centre at index 4 of each. Positions run
// clockwise from the top-left; the server has already placed each one, so the page only draws what it is given.
function kind(n){return n.type.toLowerCase()}
function fill(box, n, reason){
  box.dataset.node=n.id; box.append(el('span','badge'));
  box.append(el('span','kind '+kind(n), n.type), el('span','title',n.title));
  if(reason){const r=el('span','reason',reason); box.title=reason; box.append(r)}
}
// `view` is the Goal or Milestone whose own 9x9 the page shows, on any grid but the top (null: the top sheet and the whole sheet,
// whose squares the plain day read already holds). The day states and every write of a deeper
// grid carry it as `?centre=`, so it is read and patched as exactly the grid on the screen (architecture 8.1, AD-10).
let view = null, showToken = 0, emptyStore = false;
const EMPTY_SENTENCE = 'Your grid is empty. It fills after your goal-setting session.';
// An empty store (empty_reason, from the grid or the day read) shows one sentence and nothing to act on, never an error.
function setEmpty(on){
  emptyStore = on;
  const s=$('empty-state'); s.hidden=!on; s.textContent = on ? EMPTY_SENTENCE : '';
  $('toggle').hidden=on;
  if(on){$('grid').replaceChildren(); $('crumbs').replaceChildren(); $('agent-work').replaceChildren(); $('agent-work').hidden=true; $('notice').replaceChildren()}
}
function centreQuery(id){return id ? '?centre='+encodeURIComponent(id) : ''}
async function show(id){
  clearErr(); const mine=++showToken;
  try{
    const res = await fetch(id ? '/api/grid/'+encodeURIComponent(id) : '/api/grid');
    const g = await res.json();
    if(!res.ok) throw new Error((g.error && g.error.message) || res.status);
    if(g.empty_reason){if(mine!==showToken) return; view=null; setEmpty(true); await refreshDay(); return}
    setEmpty(false);
    const titles = await crumbTitles(g);
    if(mine!==showToken) return; // another grid was asked for meanwhile
    view = id || null; draw(g, titles); // every grid but the top sheet names itself
    await refreshDay();
  }catch(e){$('err').textContent='Could not load the grid: '+e.message}
}
// The titles are fetched first, so the crumbs and the block are drawn together and nothing redraws them later.
async function crumbTitles(g){
  const out=[];
  for(let i=0;i<g.breadcrumb.length;i++){
    const cid=g.breadcrumb[i], last=i===g.breadcrumb.length-1;
    if(last) out.push(g.centre.title);
    else out.push((await (await fetch('/api/grid/'+encodeURIComponent(cid))).json()).centre.title);
  }
  return out;
}
function crumbs(g, titles){
  const nav=$('crumbs'); nav.replaceChildren();
  for(let i=0;i<g.breadcrumb.length;i++){
    const cid=g.breadcrumb[i], last=i===g.breadcrumb.length-1;
    if(i) nav.append(el('span',null,'/'));
    if(last) nav.append(el('span','cur',titles[i]));
    else{const b=el('button',null,titles[i]); b.onclick=()=>show(i===0?null:cid); nav.append(b)}
  }
}
function draw(g, titles){
  const box=$('grid'); box.replaceChildren(); box.classList.remove('sheet'); $('toggle').textContent='Show the whole sheet';
  g.blocks[4].cells.forEach((n,i)=>{
    if(i===4){const c=el('div','cell centre'); fill(c,g.centre,null); box.append(c); return}
    if(!n){const c=el('div','cell empty'); c.setAttribute('aria-label','empty square'); box.append(c); return}
    const c = el('div', n.has_children ? 'cell open' : 'cell');
    fill(c,n,n.reason);
    if(n.has_children){
      c.append(el('span','more','open its grid')); c.setAttribute('role','button'); c.tabIndex=0;
      c.onclick=()=>show(n.id); c.onkeydown=ev=>{if(ev.key==='Enter'||ev.key===' '){ev.preventDefault(); show(n.id)}};
    }
    box.append(c);
  });
  paintAll();
  crumbs(g, titles);
}
function block(b){
  const box=el('div','block');
  b.cells.forEach((n,i)=>{
    const c=el('div', n ? (i===4?'cell mini centre':'cell mini') : 'cell mini empty'); if(n) fill(c,n,i===4?null:n.reason); box.append(c);
  });
  return box;
}
async function sheet(){
  clearErr();
  try{
    const g=await (await fetch('/api/grid')).json();
    showToken++; view=null;
    const box=$('grid'); box.replaceChildren(); box.classList.add('sheet'); $('crumbs').replaceChildren();
    g.blocks.forEach(b=>box.append(block(b)));
    await refreshDay();
    $('toggle').textContent='Show one block at a time';
  }catch(e){$('err').textContent='Could not load the sheet: '+e.message}
}

// ---- the day: states by node id, the cell map, and the seq the page last saw (architecture 9.3, AD-10)
let states = {}, cellMap = {}, pageSeq = null, pageDay = null, undoTimer = null, rolloverTimer = null, busy = false;
const pendingKeys = {}; // one key per square and action, kept until ANY answer arrives for it
function squares(id){return $('grid').querySelectorAll('[data-node="'+CSS.escape(id)+'"]')}
function paintSquare(box){
  const st = states[box.dataset.node]; if(!st) return;
  const badge = box.querySelector('.badge');
  const text = (st.type==='goal'||st.type==='milestone') ? '' : st.badge;
  if(badge && badge.textContent!==text) badge.textContent=text;
  const mini = box.classList.contains('mini');
  const isDone = !mini && (st.type==='step'||st.type==='habit') && st.target>0 && st.done_today>=st.target; // a Quest is finished by its end state, not by one Step
  if(box.classList.contains('is-done')!==isDone) box.classList.toggle('is-done', isDone);
  const oldWaiting = box.querySelector('.waiting'), wantWaiting = !mini && st.waiting_ack;
  if(wantWaiting && !oldWaiting){
    const w=el('span','waiting','Awaiting your acknowledgement'); const first=box.querySelector('button'); box.insertBefore(w, first);
  }else if(!wantWaiting && oldWaiting) oldWaiting.remove();
  const oldDone = box.querySelector('button[data-action="done"]'), oldUndo = box.querySelector('button[data-action="undo"]');
  const wantDone = !mini && st.actions.includes('done'), wantUndo = !mini && st.actions.includes('undo');
  if(wantUndo && !oldUndo){
    const b=el('button','undo','Undo'); b.type='button'; b.dataset.action='undo';
    b.setAttribute('aria-label','Undo: '+st.title); box.append(b);
  }else if(!wantUndo && oldUndo) oldUndo.remove();
  if(wantDone && !oldDone){
    const b=el('button','done','Done'); b.type='button'; b.dataset.action='done';
    b.setAttribute('aria-label','Done: '+st.title); box.insertBefore(b, box.querySelector('button[data-action="undo"]'));
  }else if(!wantDone && oldDone) oldDone.remove();
}
function paintNode(id){squares(id).forEach(paintSquare)}
function paintAll(){$('grid').querySelectorAll('[data-node]').forEach(paintSquare)}
async function loadDay(){
  const asked = view;
  const res = await fetch('/api/day'+centreQuery(asked)); const d = await res.json();
  if(!res.ok) throw new Error((d.error && d.error.message) || res.status);
  if(asked!==view) return false; // the page moved to another grid while this was on its way
  if(d.empty_reason) setEmpty(true);
  states = {}; d.nodes.forEach(n=>{states[n.node_id]=n});
  cellMap = {}; d.cells.forEach(c=>{cellMap[c.cell]=c.node_id});
  const changed = pageDay!==null && pageDay!==d.day;
  pageSeq = d.seq; pageDay = d.day;
  scheduleRollover(d.next_day_start_at);
  return changed;
}
// The day rolls over while the page is open: refetch at next_day_start_at and when the page is seen again (9.3).
function scheduleRollover(nextDayStartAt){
  clearTimeout(rolloverTimer);
  const wait = Date.parse(nextDayStartAt) - Date.now();
  if(Number.isFinite(wait) && wait < 2147483000) rolloverTimer = setTimeout(refreshDay, Math.max(wait, 0) + 1000);
}
async function loadAgentWork(){
  try{
    const res = await fetch('/api/agent_work'); const d = await res.json();
    if(!res.ok || !d.ok) throw new Error((d.error && d.error.message) || res.status);
    renderAgentWork(d.items);
  }catch(e){$('err').textContent='Could not load the agent work: '+e.message}
}
// The list under the grid: one row per agent Done that waits, with its evidence, Acknowledge and Reopen. Only this section is rebuilt.
function renderAgentWork(items){
  const box=$('agent-work'); box.replaceChildren();
  if(!items.length){box.hidden=true; return}
  box.hidden=false;
  box.append(el('h2',null,'Awaiting your acknowledgement'));
  items.forEach(it=>{
    const row=el('div','aw-row'); row.setAttribute('data-event', it.event_id);
    row.append(el('p','aw-text', it.title+': Done by '+it.agent+'. Awaiting your acknowledgement.'));
    const proof=[it.evidence, it.note].filter(Boolean).join(' - ');
    if(proof) row.append(el('p','evidence',proof));
    const yes=el('button',null,'Acknowledge'); yes.type='button'; yes.dataset.action='acknowledge';
    yes.setAttribute('aria-label','Acknowledge: '+it.title);
    const no=el('button',null,'Reopen'); no.type='button'; no.dataset.action='reopen';
    no.setAttribute('aria-label','Reopen: '+it.title);
    row.append(yes, no); box.append(row);
  });
}
async function refreshDay(){
  try{
    const [changed] = await Promise.all([loadDay(), emptyStore ? null : loadAgentWork()]); paintAll();
    if(changed) announce('A new day has started.');
  }catch(e){$('err').textContent='Could not load the day: '+e.message}
}
// A page part that changed something asks the page to read again: the grid and the day, repainted as after a day change.
window.addEventListener('intendora:refetch',()=>{show(view)});
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible') refreshDay()});
// ---- writes: one key per tap, reused for one retry after a network failure; a write is never queued (9.4)
function newKey(){
  if(crypto.randomUUID) return crypto.randomUUID();
  const b=crypto.getRandomValues(new Uint8Array(16)); return Array.from(b,x=>x.toString(16).padStart(2,'0')).join('');
}
function keyFor(name){return pendingKeys[name] || (pendingKeys[name]=newKey())}
async function post(url, body, keyName){
  const from = view; url += centreQuery(from); // the grid this write was sent from
  const init={method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)};
  let res;
  try{res = await fetch(url, init)}
  catch(e){res = await fetch(url, init)} // the same key: a retry cannot count twice
  delete pendingKeys[keyName]; // an answer arrived, a success or a refusal: the next tap is a new command
  const out = await res.json();
  if(!res.ok || !out.ok) throw new Error((out.error && out.error.message) || res.status);
  out.sentFrom = from;
  return out;
}
async function applyPatch(out){
  if(out.sentFrom===view && pageSeq!==null && out.patch.base_seq===pageSeq && out.day===pageDay){
    out.patch.nodes.forEach(n=>{states[n.node_id]=n; paintNode(n.node_id)});
    // a cell whose node changed: both nodes are repainted from the node map
    out.patch.cells.forEach(c=>{const was=cellMap[c.cell]; cellMap[c.cell]=c.node_id; if(was) paintNode(was); if(c.node_id) paintNode(c.node_id)});
    pageSeq = out.seq;
    if('agent_work_waiting' in out.patch.header) await loadAgentWork();
  }else await refreshDay(); // another grid, or the day moved: read it again instead of patching
}
function announce(text){
  const box=$('notice'); clearTimeout(undoTimer); box.replaceChildren(document.createTextNode(text));
  undoTimer=setTimeout(()=>showNotice(null),10000);
}
function showNotice(undo){
  const box=$('notice'); clearTimeout(undoTimer); box.replaceChildren();
  if(!undo) return;
  const b=el('button',null,'Undo'); b.type='button'; b.dataset.action='undo';
  b.onclick=()=>undoIt(undo.event_id);
  box.append(document.createTextNode('Recorded. '), b);
  undoTimer=setTimeout(()=>showNotice(null),10000);
}
async function act(work){
  if(busy) return; busy=true; clearErr();
  try{await work()}catch(e){$('err').textContent=e.message}
  finally{busy=false}
}
const doneIt = nodeId => act(async()=>{
  const name='done:'+nodeId;
  const out = await post('/api/ops/record_event',{kind:'done', node_id:nodeId, idempotency_key:keyFor(name)}, name);
  await applyPatch(out); showNotice(out.undo);
});
const undoIt = eventId => act(async()=>{
  const name='undo:'+eventId;
  const out = await post('/api/ops/reverse_event',{event_id:eventId, idempotency_key:keyFor(name)}, name);
  await applyPatch(out); showNotice(null);
});
const ackIt = (eventId, outcome) => act(async()=>{
  const name='ack:'+eventId+':'+outcome;
  const out = await post('/api/ops/acknowledge',{event_id:eventId, outcome:outcome, idempotency_key:keyFor(name)}, name);
  await applyPatch(out); await loadAgentWork(); showNotice(out.undo);
});
$('agent-work').addEventListener('click',ev=>{
  const b=ev.target.closest('button[data-action]'); if(!b) return;
  const row=b.closest('[data-event]'); if(!row) return;
  ackIt(row.getAttribute('data-event'), b.dataset.action==='acknowledge' ? 'accept' : 'reopen');
});
$('grid').addEventListener('click',ev=>{
  const b=ev.target.closest('button[data-action="done"], button[data-action="undo"]'); if(!b) return;
  ev.stopPropagation(); const id=b.closest('[data-node]').dataset.node;
  if(b.dataset.action==='undo'){const st=states[id]; if(st && st.undo_event_id) undoIt(st.undo_event_id)}
  else doneIt(id);
});
$('toggle').onclick=()=>$('grid').classList.contains('sheet') ? show(null) : sheet();
show(null);
