// The way into a review (weekly or monthly): the setup part that waits for it comes first, offered with `Do this now` and `Not now`, then the review's own steps.
// The server names the waiting part on the review's day (the header's `setup.next_session`); this file decides nothing about it beyond whether it belongs to this review.
// `Do this now` opens the part exactly as `Setup questions` does (the `intendora:open-part` event, one way to open a part); `Not now` writes nothing.

const WORDS = { now: "Do this now", notNow: "Not now" };

const button = (action, label, cls) => {
  const b = document.createElement("button");
  b.className = cls;
  b.type = "button";
  b.dataset.action = action;
  b.textContent = label;
  return b;
};

// The part waiting for this review, or null: `due` says the review's day, `belongs` says the part is one of this review's own (the header's parts carry no moment).
export function waitingPart(header, due, belongs) {
  // biome-ignore lint/complexity/useOptionalChain: existing finding, ratchet of 30 Nov
  const setup = (header && header.setup) || {};
  if (!due || !setup.next_session) return null;
  return (setup.parts || []).find((p) => p.id === setup.next_session && belongs(p)) || null;
}

// The offer's step. `stepClass` is the review's own step class; `region` is the review's view, hidden while the part is open and shown again after.
// `onKept` / `onFail` / `onNotNow` let the review drop the offer and paint its own first step.
export function offerStep({ part, stepClass, region, onKept, onFail, onNotNow }) {
  const step = document.createElement("div");
  step.className = stepClass;
  step.dataset.step = "setup-part";
  const heading = document.createElement("h3");
  heading.textContent = part.label;
  const row = document.createElement("div");
  row.className = stepClass.replace(/-step$/, "-keys");
  const now = button("setup-now", WORDS.now, "low go");
  now.addEventListener("click", () => {
    region.hidden = true;
    const back = () => {
      region.hidden = false;
    };
    document.dispatchEvent(
      new CustomEvent("intendora:open-part", {
        detail: { id: part.id, scope: part.scope, onKept: () => { back(); onKept(); }, onFail: () => { back(); onFail(); } },
      }),
    );
  });
  const later = button("setup-not-now", WORDS.notNow, "low");
  later.addEventListener("click", onNotNow);
  row.append(now, later);
  step.append(heading, row);
  return step;
}
