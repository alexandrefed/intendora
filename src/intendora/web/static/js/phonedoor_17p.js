// The phone's door on the page: every same-origin request carries `ngrok-skip-browser-warning: 1`, and every same-origin write
// (any method but GET and HEAD) carries `Intendora-CSRF`, the value the service put in `<meta name="intendora-csrf">` for this
// phone's session. Nothing cross-origin is touched, no header is added when the meta is absent (the computer's own page), and this
// file mounts nothing and edits nothing: it only wraps `window.fetch`, once.
(() => {
  const original = window.fetch;
  if (typeof original !== 'function' || original.phoneDoor) return;

  function csrfValue() {
    const meta = document.querySelector('meta[name="intendora-csrf"]');
    return meta ? meta.getAttribute('content') : null;
  }

  function wrapped(input, init) {
    let url = null;
    try {
      const raw = input && typeof input === 'object' && 'url' in input ? input.url : String(input);
      url = new URL(raw, location.href);
    // biome-ignore lint/correctness/noUnusedVariables: existing finding, ratchet of 30 Nov
    } catch (e) {
      return original.call(this, input, init);
    }
    if (url.origin !== location.origin) return original.call(this, input, init);
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    const method = String((init && init.method) || (input && typeof input === 'object' && input.method) || 'GET').toUpperCase();
    const headers = new Headers(input && typeof input === 'object' && 'headers' in input ? input.headers : undefined);
    // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
    if (init && init.headers) for (const [k, v] of new Headers(init.headers)) headers.set(k, v);
    headers.set('ngrok-skip-browser-warning', '1');
    if (method !== 'GET' && method !== 'HEAD') {
      const value = csrfValue();
      if (value) headers.set('Intendora-CSRF', value);
    }
    return original.call(this, input, Object.assign({}, init, {headers}));
  }

  wrapped.phoneDoor = true;
  window.fetch = wrapped;
})();
