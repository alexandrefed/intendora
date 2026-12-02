// The one place that sends a write. It adds the phone contract's header when the page carries the token, gives each
// write its own idempotency key, and turns every way a write can fail into one plain shape: {ok: false, message}.
export const OFFLINE = "Server unavailable. Showing your last saved view. Changes are unavailable.";
// The worker marks a read it answered from the copy it kept, when the server could not be reached.
const KEPT = "X-Intendora-Kept";
const UNSAVED = "That did not save. Try again.";
const SIGN_IN = "sign_in_on_this_phone";

// The worker marks a shell it kept earlier; a page painted from it is read only, and sends nothing.
export const offlineShell = () => !!document.querySelector('meta[name="intendora-offline"]');

const key = () => {
  try {
    if (crypto && typeof crypto.randomUUID === "function") return crypto.randomUUID();
  } catch (_) {
    /* fall through */
  }
  return `k-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
};

const csrf = () => {
  const meta = document.querySelector('meta[name="intendora-csrf"]');
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const value = meta && meta.getAttribute("content");
  return value || null;
};

const gone = () => typeof navigator !== "undefined" && navigator.onLine === false;

// A read of the service. It carries no token and makes one request; a lost connection is `{ok: false, offline: true}`.
export async function read(path, { probe = false } = {}) {
  // `probe`: the page asks whether the server answers now, whatever the browser believes about its connection.
  if (!probe && gone()) return { ok: false, offline: true, message: OFFLINE };
  let response;
  try {
    response = await fetch(path, { credentials: "same-origin" });
  } catch (_) {
    return { ok: false, offline: true, message: OFFLINE };
  }
  let answer = null;
  try {
    answer = await response.json();
  } catch (_) {
    answer = null;
  }
  if (answer && answer.ok !== false && response.ok) return { ok: true, answer, kept: response.headers.get(KEPT) === "1" };
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const text = answer && answer.error && typeof answer.error.message === "string" ? answer.error.message.trim() : "";
  // `app`: the answer is Intendora's own error (the one error shape), not the phone door's sign-in refusal and not a provider's page.
  const own = !!answer && answer.ok === false && !!answer.error && typeof answer.error === "object" && answer.error.code !== SIGN_IN;
  return { ok: false, message: text || UNSAVED, ...(own ? { app: true, said: text } : {}) };
}

// Every listener hears every answer a write gets (the freshness of the page follows the seq it carries). A listener that
// throws never stops the others; `onAnswer` returns the function that takes the listener away.
const heard = new Set();
export const onAnswer = (listener) => {
  heard.add(listener);
  return () => heard.delete(listener);
};

// The page's own notes that something was shown (`note_shown`) go one at a time: several features note at load, and answers that
// came back out of order would each read as the page being behind and make it read the day.
let noting = Promise.resolve();

// The newest seq any answer has carried so far: a listener that comes later (the freshness of the page starts after the features
// have mounted) starts from it, so a note a feature wrote at load does not make the page think it is behind.
let heardSeq = 0;
export const seenSeq = () => heardSeq;

// Tells every listener about a write's successful answer and keeps the newest seq. A write that does not go through `write` (the
// photo upload) calls it with its own answer, so the page's freshness and the History hear it too.
export function announce(answer) {
  if (typeof answer.seq === "number") heardSeq = Math.max(heardSeq, answer.seq);
  for (const listener of [...heard]) {
    try {
      listener(answer);
    } catch (_) {
      /* one listener's failure is its own */
    }
  }
}

// `centre` names the Goal whose own 9x9 the person is looking at: the answer's patch is that grid's.
export function write(operation, body, centre = null) {
  if (operation !== "note_shown") return send(operation, body, centre);
  const mine = noting.then(() => send(operation, body, centre));
  noting = mine.catch(() => {});
  return mine;
}

// A write whose request got no answer (the network failed) keeps its key, so the same tap sent again cannot count twice. The
// signature is the operation, the centre and the body the caller passed; any answer, a success or a refusal, lets the key go.
const kept = new Map();

async function send(operation, body, centre) {
  if (offlineShell()) return { ok: false, message: OFFLINE };
  if (gone()) return { ok: false, offline: true, message: OFFLINE };
  const headers = { "Content-Type": "application/json" };
  const token = csrf();
  if (token) headers["Intendora-CSRF"] = token;
  const signature = JSON.stringify([operation, centre || null, JSON.stringify(body)]);
  const idempotencyKey = kept.get(signature) || key();
  let response;
  try {
    response = await fetch(`/api/ops/${operation}${centre ? `?centre=${encodeURIComponent(centre)}` : ""}`, {
      method: "POST",
      headers,
      credentials: "same-origin",
      body: JSON.stringify({ ...body, idempotency_key: idempotencyKey }),
    });
  } catch (_) {
    kept.set(signature, idempotencyKey);
    return { ok: false, offline: true, message: OFFLINE };
  }
  kept.delete(signature);
  let answer = null;
  try {
    answer = await response.json();
  } catch (_) {
    answer = null;
  }
  if (answer && answer.ok === true && response.ok) {
    announce(answer);
    return { ok: true, answer };
  }
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const text = answer && answer.error && typeof answer.error.message === "string" ? answer.error.message.trim() : "";
  const failure = { ok: false, message: text || UNSAVED };
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  if (answer && answer.error) {
    if (typeof answer.error.code === "string") failure.code = answer.error.code;
    if (typeof answer.error.rule === "string") failure.rule = answer.error.rule;
    if (answer.error.detail !== undefined) failure.detail = answer.error.detail;
  }
  return failure;
}
