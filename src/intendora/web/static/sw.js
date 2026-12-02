// The worker: it keeps the last good shell and day so that a phone with no signal still shows its last grid, read only.
// The network always answers first; the kept copy is used only when the network fails or answers for a service that is down. A write is never touched, queued or
// replayed. A refusal (401, 403) is never kept. A sign-in 401 empties everything kept and sends the page to /signin.
// __STATIC_VERSION__ and __STATIC_FILES__ are filled in when the file is served.
const VERSION = "__STATIC_VERSION__";
const STATIC_FILES = __STATIC_FILES__;
const STATIC_CACHE = `intendora-static-${VERSION}`;
const READ_CACHE = "intendora-last-read";
const SIGN_IN_CODE = "sign_in_on_this_phone";
const OFFLINE_META = '<meta name="intendora-offline" content="1">';

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(STATIC_CACHE);
      await Promise.all(
        STATIC_FILES.map(async (path) => {
          try {
            const r = await fetch(path, { cache: "reload", credentials: "same-origin" });
            if (r.ok && r.status === 200 && !r.redirected) await cache.put(path, r);
          } catch (_) {
            /* kept later, when the page asks for it */
          }
        })
      );
      await self.skipWaiting();
    })()
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        if (name !== STATIC_CACHE && name !== READ_CACHE) await caches.delete(name);
      }
      // No clients.claim(): the page that registered the worker is not taken over mid-visit; the next visit is.
    })()
  );
});

const keepable = (response) => response.status === 200 && response.ok && !response.redirected && response.type === "basic";

async function signInRefusal(response) {
  if (response.status !== 401) return false;
  try {
    const body = await response.clone().json();
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    return !!(body && body.error && body.error.code === SIGN_IN_CODE);
  } catch (_) {
    return false;
  }
}

async function emptyEverything() {
  for (const name of await caches.keys()) await caches.delete(name);
}

async function goToSignIn(clientId) {
  if (!clientId) return;
  const client = await self.clients.get(clientId);
  if (client && "navigate" in client) {
    try {
      await client.navigate("/signin");
    } catch (_) {
      /* the page is gone */
    }
  }
}

// The app's own failure: JSON in the one error shape, {ok: false, error: {...}}. It reaches the page, so the fault stays visible.
async function appError(response) {
  try {
    const body = await response.clone().json();
    return !!(body && body.ok === false && body.error && typeof body.error === "object");
  } catch (_) {
    return false;
  }
}

// An answer that is not the app's own: the address's provider answering for a service that is down (a 5xx that is not the app's JSON error), or a 200 that is not
// what the app sends there (the shell has its `shell` main, the day read is JSON). A 4xx is the app's own refusal and passes through.
async function notTheApp(response, opening) {
  if (response.status >= 500) return !(await appError(response));
  if (response.status !== 200 || response.redirected) return false;
  const type = response.headers.get("content-type") || "";
  if (!opening) return !type.includes("json");
  if (!type.includes("html")) return true;
  try {
    return !(await response.clone().text()).includes('class="shell"');
  } catch (_) {
    return true;
  }
}

// The network first. A refusal or a redirect reaches the page as the server sent it; only a good answer is kept.
async function networkFirst(event, opening) {
  const request = event.request;
  const cache = await caches.open(READ_CACHE);
  const keptCopy = async () => {
    const kept = (await cache.match(request.url)) || (opening ? (await cache.match("/")) || (await cache.match("/app")) : undefined);
    return kept ? (opening ? withOfflineMark(kept) : withKeptMark(kept)) : undefined;
  };
  let response;
  try {
    response = await fetch(request);
  } catch (failure) {
    const kept = await keptCopy();
    if (!kept) throw failure;
    return kept;
  }
  if (await notTheApp(response, opening)) return (await keptCopy()) || response;
  if (await signInRefusal(response)) {
    await emptyEverything();
    if (opening) return Response.redirect("/signin", 303);
    event.waitUntil(goToSignIn(event.clientId));
    return response;
  }
  if (keepable(response)) {
    await cache.put(request.url, response.clone());
  }
  return response;
}

// The shell kept earlier, told that it is a kept copy: the page reads this mark and goes read only.
async function withOfflineMark(kept) {
  const text = await kept.text();
  const marked = text.includes("</head>") ? text.replace("</head>", `${OFFLINE_META}</head>`) : OFFLINE_META + text;
  const headers = new Headers(kept.headers);
  headers.delete("content-length");
  return new Response(marked, { status: 200, statusText: "OK", headers });
}

// A read answered from the kept copy says so, so that the page never takes it for the server's answer.
async function withKeptMark(kept) {
  const headers = new Headers(kept.headers);
  headers.set("X-Intendora-Kept", "1");
  return new Response(await kept.blob(), { status: 200, statusText: "OK", headers });
}

async function cacheFirst(request) {
  const cache = await caches.open(STATIC_CACHE);
  const kept = await cache.match(request.url);
  if (kept) return kept;
  const response = await fetch(request);
  if (keepable(response)) await cache.put(request.url, response.clone());
  return response;
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return; // a write is never intercepted
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname === "/" || url.pathname === "/app") return event.respondWith(networkFirst(event, true));
  if (url.pathname === "/api/day") return event.respondWith(networkFirst(event, false));
  if (url.pathname === "/app-features.js" || url.pathname === "/app-features.css") return event.respondWith(cacheFirst(request));
  if (url.pathname.startsWith("/static/") && url.pathname !== "/static/sw.js") return event.respondWith(cacheFirst(request));
});
