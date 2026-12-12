// The rest of Settings, above `Connect your AI` on the screen `Menu` then `Settings` opens: the time zone, the day start,
// the time to give each day, the weekly review day, the worst-day list, the morning sentence and the when-and-where line, then `Back up now`
// and `Export`. Every change saves at once, with no Save key. The page decides nothing: the choices, what is pending, the words of a backup and
// which weekday the review is on all come from the service (GET /api/settings/screen); this file draws them and sends what the person chose.
import { read, write } from "/static/js/api.js";
import { press } from "/static/js/panel.js";
import { loadDrawings, redrawInsides, drawingStyle, sampleSquare } from "/static/js/square.js";

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
};

const key = (label, onTap, cls = "skey low") => {
  const b = el("button", cls, label);
  b.type = "button";
  b.addEventListener("click", onTap);
  press(b);
  return b;
};

const csrf = () => {
  const meta = document.querySelector('meta[name="intendora-csrf"]');
  return (meta?.getAttribute("content")) || null;
};

async function postBackup() {
  const headers = { "Content-Type": "application/json" };
  const token = csrf();
  if (token) headers["Intendora-CSRF"] = token;
  try {
    const response = await fetch("/api/settings/backup", { method: "POST", headers, credentials: "same-origin", body: "{}" });
    const answer = await response.json().catch(() => null);
    if (answer && answer.ok === true && response.ok) return { ok: true, answer };
    const text = answer?.error && typeof answer.error.message === "string" ? answer.error.message.trim() : "";
    return { ok: false, message: text || "That did not save. Try again." };
  } catch (_) {
    return { ok: false, message: "That did not save. Try again." };
  }
}

export function mount(app) {
  app.decorate("settings-screen", (root, info) => info.waits.push(build(app, root)));
}

async function build(app, root) {
  const loaded = await read("/api/settings/screen");
  const part = el("section", "srest");
  const head = el("h2", "pltitle", "Settings");
  head.tabIndex = -1;
  const status = el("p", "sstatus");
  status.setAttribute("role", "status");
  const say = (text) => {
    status.textContent = text || "";
  };
  if (!loaded.ok) {
    say(loaded.message);
    part.append(status);
    root.prepend(head, part);
    return;
  }
  let data = loaded.answer.screen;
  const paints = [];

  // ---- a choice from a list: a key named by its label and followed by its value; a tile in a sheet saves it at once
  const choiceKey = (label, shown, sub, open) => {
    const k = key("", open);
    const name = el("span", "srest-name", label);
    const value = el("span", "srest-value");
    const extra = el("span", "srest-sub");
    k.append(name, " ", value, " ", extra);
    paints.push(() => {
      value.textContent = shown();
      const line = sub ? sub() : "";
      extra.textContent = line || "";
      extra.hidden = !line;
    });
    return k;
  };
  let titleCount = 0;
  const plain = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[_/]+/g, " ");
  const pick = ({ title, options, current, onPick, find, first }) => {
    const box = el("div", "srest-sheet");
    const id = `srest-sheet-title-${++titleCount}`;
    const heading = el("h3", "stext", title);
    heading.id = id;
    const tiles = el("div", "stiles srest-tiles");
    tiles.setAttribute("role", "radiogroup");
    tiles.setAttribute("aria-labelledby", id);
    const lead = first
      ? key(first.label, async () => {
          app.sheet.close();
          await first.onPick();
        }, "stile")
      : null;
    if (lead) tiles.append(lead);
    const made = options.map((o) => {
      const t = key(o.label, async () => {
        app.sheet.close();
        if (o.id !== current()) await onPick(o.id);
      }, "stile");
      if (o.sample) {
        t.classList.add("has-sample");
        t.prepend(o.sample());
      }
      t.setAttribute("role", "radio");
      t.setAttribute("aria-checked", String(o.id === current()));
      tiles.append(t);
      return [o, t];
    });
    box.append(heading);
    if (find) {
      const f = el("input", "pit");
      f.type = "text";
      f.autocomplete = "off";
      f.setAttribute("aria-label", find);
      f.addEventListener("input", () => {
        const q = plain(f.value.trim());
        if (lead) lead.hidden = !!q;
        for (const [o, t] of made) t.hidden = !!q && !plain(o.label).includes(q);
      });
      box.append(f);
    }
    box.append(tiles);
    app.sheet.open(box, { labelledby: id, focusInside: true });
  };

  const reload = async () => {
    const out = await read("/api/settings/screen");
    if (out.ok) data = out.answer.screen;
    else say(out.message);
    for (const f of paints) f();
  };
  const save = async (operation, body) => {
    say("");
    const out = await write(operation, body);
    if (!out.ok) {
      say(out.message);
      return false;
    }
    const state = out.answer.result?.state;
    if (state) {
      Object.assign(data, state); // the write's own answer says what changed: no second read
      for (const f of paints) f();
    } else await reload();
    return true;
  };

  // ---- time zone
  const deviceZone = () => {
    try {
      return Intl.DateTimeFormat().resolvedOptions().timeZone || "";
    } catch {
      return "";
    }
  };
  const zone = choiceKey(
    "Time zone",
    () => data.time_zone,
    () => data.pending_time_zone_line,
    () => {
      const here = deviceZone();
      pick({
        title: "Time zone",
        first:
          here && here !== data.time_zone && data.time_zones.includes(here)
            ? { label: `Use this device's zone: ${here}`, onPick: () => save("set_settings", { time_zone: here }) }
            : null,
        options: data.time_zones.map((z) => ({ id: z, label: z })),
        current: () => data.time_zone,
        find: "Find a time zone",
        onPick: (z) => save("set_settings", { time_zone: z }),
      });
    },
  );

  // ---- day start: a pit, saved as typed once the field is left
  const dayLabel = el("label", "srest-label", "Day start");
  dayLabel.setAttribute("for", "srest-day-start");
  const dayField = el("input", "pit");
  dayField.type = "text";
  dayField.id = "srest-day-start";
  dayField.autocomplete = "off";
  dayField.inputMode = "numeric";
  dayField.maxLength = 5;
  dayField.addEventListener("change", async () => {
    const typed = dayField.value.trim();
    if (typed === data.day_start) return;
    pending.replaceChildren(el("p", "srest-line srest-now", `Saving ${typed}.`)); // only what was typed; the service's own words replace it
    if (!(await save("set_settings", { day_start: typed }))) for (const f of paints) f();
  });
  const nextDay = el("p", "srest-line");
  const pending = el("div", "srest-pending");
  paints.push(() => {
    if (document.activeElement !== dayField) dayField.value = data.day_start;
    nextDay.textContent = data.next_day_line;
    pending.replaceChildren(...data.pending_lines.map((t) => el("p", "srest-line srest-now", t)));
  });

  // ---- the drawings in the squares: a look of this device, kept here and never sent to the service
  const DRAWINGS = [
    { id: "fill", label: "Plain" },
    { id: "dots", label: "Dots" },
    { id: "ring", label: "Ring" },
    { id: "bars", label: "Bars" },
    { id: "illustrated", label: "Illustrated" },
  ].map((o) => ({ ...o, sample: () => sampleSquare(o.id) }));
  const drawingNow = drawingStyle;
  const drawings = choiceKey(
    "Drawings in the squares",
    () => DRAWINGS.find((o) => o.id === drawingNow()).label,
    null,
    () =>
      pick({
        title: "Drawings in the squares",
        options: DRAWINGS,
        current: drawingNow,
        onPick: async (id) => {
          try {
            localStorage.setItem("intendora-drawings", id);
          } catch (_) {
            // no storage: the choice holds until the page is closed
          }
          document.documentElement.dataset.drawings = id;
          await loadDrawings();
          redrawInsides([document, ...app.trail.map((c) => c.el)]);
          for (const f of paints) f();
        },
      }),
  );
  // ---- the time to give each day, the weekly review day
  const daily = choiceKey(
    "The time I can give each day",
    () => data.daily_time_label,
    null,
    () =>
      pick({
        title: "The time I can give each day",
        options: data.daily_times,
        current: () => data.daily_time,
        onPick: (id) => save("set_settings", { daily_time: id }),
      }),
  );
  const sharpest = choiceKey(
    "Sharpest hours",
    () => data.sharpest_hours_label,
    null,
    () =>
      pick({
        title: "Sharpest hours",
        options: data.sharpest_hours_choices,
        current: () => data.sharpest_hours,
        onPick: (id) => save("set_settings", { sharpest_hours: id }),
      }),
  );
  const review = choiceKey(
    "The weekly review day",
    () => (data.weekdays.find((d) => d.id === data.review_weekday) || { label: "Not set" }).label,
    null,
    () =>
      pick({
        title: "The weekly review day",
        options: data.weekdays,
        current: () => data.review_weekday,
        onPick: (id) => save("set_settings", { review_day: id }),
      }),
  );

  // ---- the worst-day list: a tile for every live Habit; a tap writes the whole list at once
  const worst = el("div", "srest-group");
  worst.append(el("p", "srest-label", "The worst-day list"));
  const wtiles = el("div", "stiles");
  wtiles.setAttribute("role", "group");
  wtiles.setAttribute("aria-label", "The worst-day list");
  const tileOf = new Map();
  for (const h of data.habits) {
    const t = key(h.title, async () => {
      const ticked = new Set(data.worst_day);
      if (ticked.has(h.id)) ticked.delete(h.id);
      else ticked.add(h.id);
      await save("set_settings", { worst_day: data.habits.map((x) => x.id).filter((id) => ticked.has(id)) });
    }, "stile");
    t.setAttribute("role", "checkbox");
    tileOf.set(h.id, t);
    wtiles.append(t);
  }
  paints.push(() => {
    for (const h of data.habits) tileOf.get(h.id).setAttribute("aria-checked", String(data.worst_day.includes(h.id)));
  });
  worst.append(wtiles);

  // ---- three pits of words
  const words = (id, label, field) => {
    const box = el("div", "srest-group");
    const l = el("label", "srest-label", label);
    l.setAttribute("for", id);
    const t = el("textarea", "pit");
    t.id = id;
    t.rows = 2;
    t.maxLength = 500;
    t.addEventListener("change", async () => {
      if (t.value.trim() !== data[field]) await save("set_settings", { [field]: t.value });
    });
    paints.push(() => {
      if (document.activeElement !== t) t.value = data[field];
    });
    box.append(l, t);
    return box;
  };

  // ---- backups and export
  const said = el("p", "srest-line srest-now");
  const lastLines = el("div", "srest-pending");
  let wrote = null;
  paints.push(() => {
    said.textContent = wrote || "";
    said.hidden = !wrote;
    lastLines.replaceChildren(...(data.last_backup ? data.last_backup.lines : []).map((t) => el("p", "srest-line", t)));
  });
  const backupKey = key("Back up now", async () => {
    say("");
    wrote = null;
    const out = await postBackup();
    if (!out.ok) {
      for (const f of paints) f();
      return say(out.message);
    }
    wrote = out.answer.said;
    data = { ...data, last_backup: out.answer.last_backup };
    for (const f of paints) f();
  });
  const exportLink = el("a", "skey low srest-export", "Export");
  exportLink.href = "/api/settings/export";
  exportLink.setAttribute("download", "");

  const dayBox = el("div", "srest-group");
  dayBox.append(dayLabel, dayField, nextDay, pending);
  const backupKeys = el("div", "skeyrow");
  backupKeys.append(backupKey, exportLink);
  // A phone session signs out here: the service forgets this phone and the next load is the sign-in screen.
  const outKey = csrf()
    ? key("Sign out of this phone", async () => {
        try {
          await fetch("/signout", { method: "POST", headers: { "Intendora-CSRF": csrf() }, credentials: "same-origin" });
        } catch (_) {
          return; // no answer: the phone is not signed out, so the page stays
        }
        location.assign("/signin");
      })
    : null;
  part.append(
    status, zone, dayBox, drawings, daily, sharpest, review, worst,
    words("srest-worst-note", "A note for your worst days", "worst_day_note"),
    words("srest-morning", "Morning sentence", "morning_sentence"),
    words("srest-when", "When and where", "grid_time_and_place"),
    backupKeys, said, lastLines,
  ); // fmt: skip
  if (outKey) part.append(outKey);
  for (const f of paints) f();
  root.prepend(head, part);
}
