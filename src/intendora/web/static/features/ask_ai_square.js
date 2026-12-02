// "Ask my AI" from an empty square: beside `Add here` in the empty square's panel, `Ask ChatGPT` or `Ask Claude` (the AI connected most
// recently, when its app is known) opens that AI's own page in a new tab with the service's short prompt in the address; otherwise
// `Copy the prompt` puts the service's full prompt on the clipboard. The words are the service's (`square_prompt`); this file builds none
// of them and the address carries only the `linked` form. Nothing is written: the AI proposes and the person confirms in Proposals.
import { read } from "/static/js/api.js";
import { press } from "/static/js/panel.js";

const WORDS = {
  hint: "Your AI proposes; you confirm it here.",
  copy: "Copy the prompt",
  copied: "The prompt is copied. Paste it into your chat assistant.",
  copyFailed: "The prompt could not be copied here.",
};
const APPS = {
  chatgpt: { name: "ChatGPT", address: "https://chatgpt.com/?q=" },
  claude: { name: "Claude", address: "https://claude.ai/new?q=" },
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

// The AI to ask: live (approved, not disconnected), a known app, the most recently connected.
const chosen = (connections) => {
  const live = connections
    .filter((c) => !c.revoked_at && !c.waiting_for_approval && APPS[c.app])
    .sort((a, b) => String(b.created_at || "").localeCompare(String(a.created_at || "")));
  return live.length ? APPS[live[0].app] : null;
};

export async function mount(app) {
  document.addEventListener("intendora:empty-square", (event) => {
    const { panel, rows, parent_id, position } = event.detail;
    const body = { parent_id, position };
    const status = el("p", "ask-status");
    status.setAttribute("role", "status");
    status.hidden = true;
    const say = (text) => {
      status.textContent = text;
      status.hidden = !text;
    };
    panel.append(el("p", "ask-hint", WORDS.hint), status);
    const wordsOf = (out) => (out.ok ? out.answer.result || out.answer : null);

    const key = (label) => {
      const btn = el("button", "row ask-key");
      btn.type = "button";
      btn.append(el("span", "", label));
      press(btn);
      return btn;
    };

    const askKey = (ai) => {
      const btn = key(`Ask ${ai.name}`);
      btn.addEventListener("click", async () => {
        say("");
        // The tab is opened within the tap (a phone allows it only then) and sent to the address once the words have come.
        const tab = window.open("", "_blank");
        if (tab) tab.opener = null;
        const out = await app.write("square_prompt", body);
        const words = wordsOf(out);
        // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        if (!words || !words.linked) {
          if (tab) tab.close();
          return say(out.ok ? WORDS.copyFailed : out.message);
        }
        const address = ai.address + encodeURIComponent(words.linked);
        if (tab) tab.location.href = address;
        else window.open(address, "_blank");
      });
      return btn;
    };

    const copyKey = () => {
      const btn = key(WORDS.copy);
      btn.addEventListener("click", async () => {
        say("");
        // Written within the tap, with the words still on their way.
        const asked = app.write("square_prompt", body);
        // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        const fullOf = (out) => (wordsOf(out) || {}).full || "";
        try {
          // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
          if (window.ClipboardItem && navigator.clipboard && navigator.clipboard.write) {
            const blob = asked.then((out) => {
              if (!fullOf(out)) throw new Error(out.message || WORDS.copyFailed);
              return new Blob([fullOf(out)], { type: "text/plain" });
            });
            await navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]);
          } else {
            const out = await asked;
            if (!fullOf(out)) return say(out.message || WORDS.copyFailed);
            await navigator.clipboard.writeText(fullOf(out));
          }
          say(WORDS.copied);
        } catch (_) {
          const out = await asked;
          say(fullOf(out) ? WORDS.copyFailed : out.message || WORDS.copyFailed);
        }
      });
      return btn;
    };

    // The read starts now and the key is added when it answers; the panel never waits for it.
    read("/api/connections").then((out) => {
      const ai = out.ok ? chosen(out.answer.connections || []) : null;
      rows.append(ai ? askKey(ai) : copyKey());
    });
  });
}
