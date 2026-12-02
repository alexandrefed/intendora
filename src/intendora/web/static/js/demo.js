// The demo entry: a choice is a same-origin fetch, so the request names this page's Origin (a plain form post under
// `Referrer-Policy: no-referrer` would send `Origin: null` and be refused at the door).
for (const form of document.querySelectorAll("form.choice")) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      const got = await fetch(form.action, { method: "POST", body: new URLSearchParams(new FormData(form)), redirect: "manual" });
      if (got.ok || got.type === "opaqueredirect") { window.location.assign("/"); return; }
    } catch (_) { /* falls through: the button comes back */ }
    button.disabled = false;
  });
}
