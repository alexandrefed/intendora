// The connected AIs on the plain page: an AI that waits for approval, the list of connected AIs, and "Connect your AI".
// Text is always written through the DOM (an AI's name is not trusted); a private key lives only in a local variable of
// the one render that shows it.
const modules = document.getElementById('modules');
const origin = location.origin;

const sheet = document.createElement('link');
sheet.rel = 'stylesheet';
sheet.href = '/static/modules/connections_12a.css';
document.head.appendChild(sheet);

function el(tag, text, attrs) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (attrs) for (const k of Object.keys(attrs)) node.setAttribute(k, attrs[k]);
  return node;
}
function button(label, onTap, attrs) {
  const b = el('button', label, Object.assign({type: 'button'}, attrs));
  b.addEventListener('click', onTap);
  return b;
}
function when(iso) {
  const t = el('time', null, {datetime: iso});
  const d = new Date(iso);
  t.textContent = isNaN(d) ? String(iso) : d.toLocaleString('en-GB', {dateStyle: 'medium', timeStyle: 'short'});
  return t;
}

const banner = el('div', null, {id: 'ai-waiting', hidden: ''});
const section = el('section', null, {id: 'connections'});
const refreshLine = el('p', null, {id: 'ai-refresh', class: 'ai-refresh', role: 'status', hidden: ''});
modules.appendChild(banner);
modules.appendChild(refreshLine);
modules.appendChild(section);

// ---- writes: one key per tap, reused for one retry after a network failure
function newKey() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const b = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(b, x => x.toString(16).padStart(2, '0')).join('');
}
async function write(operation, body) {
  const init = {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(Object.assign({}, body, {idempotency_key: newKey()})),
  };
  let res;
  try { res = await fetch('/api/ops/' + operation, init); }
  catch (e) { res = await fetch('/api/ops/' + operation, init); } // the same key: a retry cannot count twice
  const out = await res.json();
  if (!res.ok || !out.ok) throw new Error((out.error && out.error.message) || String(res.status));
  return out;
}

// ---- state of the page part
let connections = [];
let publicAddress = null;
let asking = null;   // the connection a Disconnect question is open for
let notice = '';     // the server's own words after a refusal
const noticeLine = el('p', '', {role: 'alert', class: 'ai-notice'});
const keyPanel = el('div', null, {class: 'ai-key', hidden: ''});
const listBox = el('div', null, {class: 'ai-list'});
const askBox = el('div', null, {class: 'ai-ask'});

function tellToRefresh(name) { // after Approve: the AI keeps the tools it saw until it is asked to read them again
  refreshLine.textContent = 'Done. In ' + name + ", refresh this connector's tools so it can save your answers.";
  refreshLine.hidden = false;
}

function say(text) {
  notice = text;
  noticeLine.textContent = text;
}

async function reload() {
  try {
    const res = await fetch('/api/connections');
    const d = await res.json();
    if (!res.ok || !d.ok) throw new Error((d.error && d.error.message) || String(res.status));
    connections = d.connections || [];
  } catch (e) {
    say('Could not load the connected AIs: ' + e.message);
  }
  paint();
}

async function act(work) {
  say('');
  try { await work(); }
  catch (e) { say(e.message); }
  await reload();
}

// ---- the AI that waits
function privacy(provider) {
  return 'Everything this AI reads from Intendora, your why and your look back included, goes to ' + provider +
    ' under its terms. What you say in the chat stays with ' + provider +
    ' too; Intendora keeps only what the AI sends through the connector.';
}
function paintBanner() {
  banner.replaceChildren();
  const waiting = connections.filter(c => c.waiting_for_approval);
  banner.hidden = waiting.length === 0;
  for (const c of waiting) {
    const block = el('div', null, {'data-connection': c.id, class: 'ai-wants'});
    block.appendChild(el('p', c.name + ' wants to connect', {class: 'ai-wants-name'}));
    block.appendChild(el('p', privacy(c.provider || c.name)));
    const row = el('div', null, {class: 'ai-buttons'});
    row.appendChild(button('Approve', () => act(async () => { await write('approve_connection', {connection_id: c.id, read_only: false}); tellToRefresh(c.name); })));
    row.appendChild(button('Approve, read only', () => act(() => write('approve_connection', {connection_id: c.id, read_only: true}))));
    block.appendChild(row);
    banner.appendChild(block);
  }
}

// ---- the list
function paintList() {
  listBox.replaceChildren();
  for (const c of connections) {
    const row = el('div', null, {'data-connection': c.id, class: 'ai-row'});
    row.appendChild(el('p', c.name, {class: 'ai-name'}));
    const facts = el('p', null, {class: 'ai-facts'});
    if (c.created_at) { facts.appendChild(document.createTextNode('Connected ')); facts.appendChild(when(c.created_at)); }
    if (c.last_write_at) {
      facts.appendChild(document.createTextNode(' · Last wrote '));
      facts.appendChild(when(c.last_write_at));
    }
    row.appendChild(facts);
    if (c.read_only) row.appendChild(el('p', 'Read only', {class: 'ai-tag'}));
    if (c.revoked_at) row.appendChild(el('p', 'Disconnected', {class: 'ai-tag'}));
    else row.appendChild(button('Disconnect', () => { asking = c; paintAsk(); }));
    listBox.appendChild(row);
  }
}
function paintAsk() {
  askBox.replaceChildren();
  if (!asking) return;
  const c = asking;
  askBox.appendChild(el('p', 'Disconnect ' + c.name + '?'));
  const row = el('div', null, {class: 'ai-buttons'});
  row.appendChild(button('Keep', () => { asking = null; paintAsk(); }));
  row.appendChild(button('Disconnect', () => { asking = null; paintAsk(); act(() => write('revoke_ai', {connection_id: c.id})); }));
  askBox.appendChild(row);
}

// ---- Connect your AI: the form is made when it is opened, so a closed page holds no text field
let readOnly = false;
let nameField = null;
let canSave = null;
let readOnlyChoice = null;
function choose(value) {
  readOnly = value;
  canSave.setAttribute('aria-pressed', String(!readOnly));
  readOnlyChoice.setAttribute('aria-pressed', String(readOnly));
}

function showKey(token) {
  keyPanel.replaceChildren();
  keyPanel.appendChild(el('p', 'Copy this key now. It is shown only once.'));
  keyPanel.appendChild(el('code', token, {class: 'ai-token'}));
  keyPanel.hidden = false;
}
async function makeKey() {
  keyPanel.replaceChildren();
  keyPanel.hidden = true;
  say('');
  let token = null;
  try {
    const out = await write('connect_ai', {name: nameField.value, read_only: readOnly});
    token = out.result.token;
    nameField.value = '';
    showKey(token);
  } catch (e) {
    say(e.message);
  }
  token = null;
  await reload();
}

function addressBlock(address, line) {
  const box = el('div', null, {class: 'ai-address'});
  box.appendChild(el('code', address));
  box.appendChild(el('p', line));
  return box;
}
const addresses = el('div', null, {class: 'ai-addresses'});
function paintAddresses() {
  addresses.replaceChildren();
  addresses.appendChild(addressBlock(origin + '/mcp', 'For an AI on your own computer or phone, such as Claude Code.'));
  if (publicAddress) {
    addresses.appendChild(addressBlock(String(publicAddress),
      'For ChatGPT: add it in ChatGPT as a connector and sign in with GitHub.'));
  }
}

function paint() {
  noticeLine.textContent = notice;
  paintBanner();
  paintList();
  paintAsk();
}

// ---- build once
const form = el('div', null, {class: 'ai-form'});
function openForm() {
  if (nameField) return;
  nameField = el('input', null, {type: 'text', id: 'ai-name', maxlength: '40', autocomplete: 'off'});
  canSave = button('Can save answers', () => choose(false), {class: 'ai-choice'});
  readOnlyChoice = button('Read only', () => choose(true), {class: 'ai-choice'});
  form.appendChild(el('label', 'Name of the AI', {for: 'ai-name'}));
  form.appendChild(nameField);
  const choices = el('div', null, {class: 'ai-buttons', role: 'group', 'aria-label': 'What this AI may do'});
  choices.appendChild(canSave);
  choices.appendChild(readOnlyChoice);
  form.appendChild(choices);
  form.appendChild(button('Make a key', makeKey));
  choose(false);
  nameField.focus();
}
const opener = button('Connect your AI', openForm, {class: 'ai-open'});
section.appendChild(el('h2', 'Connected AIs'));
section.appendChild(opener);
section.appendChild(form);
section.appendChild(noticeLine);
section.appendChild(keyPanel);
section.appendChild(addresses);
section.appendChild(listBox);
section.appendChild(askBox);
paintAddresses();

async function start() {
  try {
    const res = await fetch('/api/connector');
    const d = await res.json();
    if (res.ok && d.ok && d.public_address) publicAddress = d.public_address;
  } catch (e) { /* only the private address then */ }
  paintAddresses();
  await reload();
}
start();
