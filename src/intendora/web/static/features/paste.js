// Copy and paste for any chat assistant, on the screens of Sessions 4 to 6 (Story 7.10; step 14a is the service half): `Copy the prompt` puts the
// service's own prompt on the clipboard, the person pastes the assistant's answer back, `Check` is a dry run that lists what was repaired and what
// would be proposed and applies nothing, and only `Accept` applies it, as waiting proposals, with one `Undo`. The prompt, the repairs and every
// refusal are the service's: this file builds none of them.
const WORDS = {
  copy: "Copy the prompt",
  copied: "The prompt is copied. Paste it into your chat assistant.",
  copyFailed: "The prompt could not be copied here. Select it below and copy it.",
  areaLabel: "Paste the assistant's answer here",
  check: "Check the answer",
  accept: "Accept",
  undo: "Undo",
  taken: "Taken back. Nothing of that paste is waiting.",
  repaired: "Repaired before checking",
  would: "These would wait for you to review",
  accepted: "Done. They wait in your list to review; nothing on your grid has changed.",
  shape: 'The answer must look like {"proposals": [{"title": "...", "type": "...", "reason": "..."}]}.',
};
const REPAIR_WORDS = {
  code_fence: "A code fence around the answer was removed.",
  trailing_comma: "A trailing comma was removed.",
  smart_quotes: "Curly quotes were made straight.",
};
const SESSIONS = ["ring", "block", "routine"]; // Sessions 4, 5 and 6: the others are the person's own words

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};
const key = (action, label, cls = "low") => {
  const b = el("button", cls, label);
  b.type = "button";
  b.dataset.action = action;
  return b;
};

export async function mount(app) {
  app.decorate("session", (screen, info) => {
    if (!SESSIONS.includes(info.session)) return;
    const region = el("section", "paste");
    region.dataset.paste = "";
    const base = { session: info.session, scope: info.scope };
    const askedOn = info.question ? { question: info.question } : {}; // the question on screen: the paste is filed under it
    // `question` goes only with the check and the accept of a paste, never with the prompt's read

    const copy = key("copy-prompt", WORDS.copy);
    const status = el("p", "paste-status");
    status.setAttribute("role", "status");
    const label = el("label", "paste-label", WORDS.areaLabel);
    const area = el("textarea", "pit");
    area.dataset.pasteArea = "";
    area.id = `paste-${info.session}-${info.question}`;
    area.rows = 5;
    area.setAttribute("enterkeyhint", "enter");
    area.setAttribute("autocomplete", "off");
    area.spellcheck = false;
    label.htmlFor = area.id;
    const check = key("check-paste", WORDS.check);
    const result = el("div", "paste-result");
    const keys = el("div", "paste-keys");
    keys.append(copy, check);
    region.append(keys, status, label, area, result);

    let checked = null; // the text that passed the check: Accept applies exactly that
    const alert = (lines) => {
      result.replaceChildren();
      const box = el("div", "paste-alert");
      box.setAttribute("role", "alert");
      for (const line of lines) box.append(el("p", "", line));
      result.append(box);
    };

    copy.addEventListener("click", async () => {
      status.textContent = "";
      result.replaceChildren();
      // One request. The clipboard write is made now, within the tap, with the prompt still on its way (a phone's browser allows a write only
      // inside the tap): the clipboard holds the prompt as soon as the service has answered.
      const asked = app.write("read_paste_prompt", base);
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      const promptOf = (out) => (out.ok ? out.answer.prompt || (out.answer.result || {}).prompt || "" : "");
      try {
        // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
        if (window.ClipboardItem && navigator.clipboard && navigator.clipboard.write) {
          const blob = asked.then((out) => {
            if (!out.ok) throw new Error(out.message);
            return new Blob([promptOf(out)], { type: "text/plain" });
          });
          await navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]);
        } else {
          const out = await asked;
          if (!out.ok) return alert([out.message]);
          await navigator.clipboard.writeText(promptOf(out));
        }
        status.textContent = WORDS.copied;
      } catch (_) {
        const out = await asked;
        if (!out.ok) return alert([out.message]);
        status.textContent = WORDS.copyFailed;
        const shown = el("textarea", "pit");
        shown.readOnly = true;
        shown.value = promptOf(out);
        shown.dataset.pastePrompt = "";
        result.replaceChildren(shown);
        shown.select();
      }
    });

    check.addEventListener("click", async () => {
      checked = null;
      result.replaceChildren();
      const text = area.value;
      const out = await app.write("propose_pasted", { ...base, ...askedOn, text, dry_run: true });
      if (!out.ok) return alert([out.message]);
      const found = out.answer.result || {};
      if ((found.problems || []).length) {
        return alert([...found.problems.map((p) => `${p.path}: ${p.message}`), WORDS.shape]);
      }
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      if (found.repairs && found.repairs.length) {
        const list = el("ul", "paste-repairs");
        for (const r of found.repairs) {
          const li = el("li", "", REPAIR_WORDS[r.kind] || r.kind);
          li.dataset.repair = r.kind;
          list.append(li);
        }
        result.append(el("p", "paste-head", WORDS.repaired), list);
      }
      const would = el("ul", "paste-would");
      for (const p of found.would_propose || []) {
        const li = el("li", "", p.title);
        li.dataset.wouldPropose = "";
        would.append(li);
      }
      result.append(el("p", "paste-head", WORDS.would), would);
      checked = text;
      const accept = key("accept-paste", WORDS.accept, "low go");
      accept.addEventListener("click", () => apply(accept));
      result.append(accept);
    });

    async function apply(accept) {
      if (checked === null) return;
      accept.disabled = true;
      const out = await app.write("propose_pasted", { ...base, ...askedOn, text: checked });
      if (!out.ok) {
        accept.disabled = false;
        return alert([out.message]);
      }
      // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
      const event = (out.answer.result || {}).event_id;
      checked = null;
      result.replaceChildren(el("p", "paste-head", WORDS.accepted));
      if (!event) return;
      const undo = key("undo-paste", WORDS.undo);
      undo.addEventListener("click", async () => {
        undo.disabled = true;
        const back = await app.write("reverse_event", { event_id: event });
        if (!back.ok) {
          undo.disabled = false;
          return alert([back.message]);
        }
        result.replaceChildren(el("p", "paste-head", WORDS.taken));
      });
      result.append(undo);
    }

    screen.append(region);
  });
}
