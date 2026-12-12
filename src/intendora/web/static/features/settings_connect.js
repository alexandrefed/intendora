// `Settings` in the menu: the screen headed `Connect your AI`. It shows the two addresses an AI can be given, an AI that waits for approval, a new key, the
// connected AIs, and the switch that lets them read the person's why and look back. It stands in place of what is on show; `Back` puts that back.
// Text goes through the DOM only (an AI's name is not trusted). A key lives in one local variable of the render that shows it, and the screen
// that shows it; nothing is stored. Nothing is polled: each read follows a tap.
import { read, write } from "/static/js/api.js";
import { registerMenuRow } from "/static/js/menu.js";
import { press } from "/static/js/panel.js";

const SWITCH = "Let connected AIs read my why and my look back";
const OFF_LINE = "Off. No connected AI reads your why or your look back.";
const ONCE = "Copy this key now. It is shown only once.";
const PRIVATE_LINE = "For an AI on your own computer or phone, such as Claude Code.";
const PUBLIC_LINE = "For ChatGPT: add it in ChatGPT as a connector and sign in with GitHub.";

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

const when = (iso) => {
  const t = el("time");
  t.setAttribute("datetime", iso);
  const d = new Date(iso);
  t.textContent = Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
  return t;
};

const privacy = (provider) =>
  `Everything this AI reads from Intendora, your why and your look back included, goes to ${provider} under its terms. ` +
  `What you say in the chat stays with ${provider} too; Intendora keeps only what the AI sends through the connector.`;

export function mount(app) {
  registerMenuRow({ id: "settings", label: "Settings", icon: "gear-six" });
  let screen = null; // the screen on show
  let away = null; // what it stands in place of
  let opening = false;

  const leave = () => {
    if (!screen) return;
    screen.replaceWith(away);
    screen = null;
    away = null;
    const menu = document.getElementById("menu-button");
    if (menu) menu.focus({ preventScroll: true });
  };

  async function open() {
    if (screen || opening) return;
    const shown = document.getElementById("setup") || app.trail[app.trail.length - 1].el;
    if (!shown?.isConnected) return;
    away = shown;
    opening = true;

    let connections = [];
    let readOnly = false;
    let asking = null;
    let publicAddress = null;
    let reads = true;

    const root = el("section", "scard connectscreen");
    const title = el("h2", "pltitle", "Connect your AI");
    title.tabIndex = -1;
    const status = el("p", "sstatus");
    status.setAttribute("role", "status");
    const say = (text) => {
      status.textContent = text || "";
    };

    const addresses = el("div", "cai-addresses");
    const waitingBox = el("div", "cai-waiting");
    const form = el("div", "cai-form");
    const keyPanel = el("div", "cai-keypanel");
    keyPanel.hidden = true;
    const listHeading = el("h3", "cai-heading", "Connected AIs");
    const listBox = el("div", "cai-list");
    const askBox = el("div", "cai-ask");

    // ---- the addresses
    const paintAddresses = () => {
      addresses.replaceChildren();
      const one = (address, line) => {
        const box = el("div", "cai-address");
        box.append(el("code", "cai-code", address), el("p", "cai-line", line));
        addresses.append(box);
      };
      one(`${location.origin}/mcp`, PRIVATE_LINE);
      if (publicAddress) one(publicAddress, PUBLIC_LINE);
    };

    // ---- the form: a name, two tiles, one key
    const label = el("label", "cai-label", "Name of the AI");
    label.setAttribute("for", "cai-name");
    const field = el("input", "pit");
    field.type = "text";
    field.id = "cai-name";
    field.maxLength = 40;
    field.autocomplete = "off";
    const tiles = el("div", "stiles");
    tiles.setAttribute("role", "group");
    tiles.setAttribute("aria-label", "What this AI may do");
    const canSave = key("Can save answers", () => choose(false), "stile");
    const readTile = key("Read only", () => choose(true), "stile");
    tiles.append(canSave, readTile);
    function choose(value) {
      readOnly = value;
      canSave.setAttribute("aria-pressed", String(!value));
      readTile.setAttribute("aria-pressed", String(value));
    }
    choose(false);

    const showKey = (token) => {
      keyPanel.replaceChildren(el("p", "cai-line", ONCE), el("code", "cai-code cai-token", token));
      keyPanel.hidden = false;
    };
    async function makeKey() {
      keyPanel.replaceChildren();
      keyPanel.hidden = true;
      say("");
      const out = await write("connect_ai", { name: field.value, read_only: readOnly });
      if (!out.ok) return say(out.message);
      let token = out.answer.result?.token;
      field.value = "";
      if (token) showKey(token);
      token = null;
      await load();
    }
    const make = key("Make a key", makeKey, "skey primary");
    form.append(label, field, tiles, make);

    // ---- an AI that waits, and the connected ones
    const act = async (work) => {
      say("");
      const out = await work();
      if (out && !out.ok) say(out.message);
      await load();
    };
    const paintWaiting = () => {
      waitingBox.replaceChildren();
      for (const c of connections.filter((x) => x.waiting_for_approval)) {
        const block = el("div", "cai-wants");
        block.dataset.connection = c.id;
        const keys = el("div", "skeyrow");
        keys.append(
          key("Approve", () =>
            act(async () => {
              const out = await write("approve_connection", { connection_id: c.id, read_only: false });
              if (out.ok) say(`Done. In ${c.name}, refresh this connector's tools so it can save your answers. Then start a new chat; the old one keeps saying it cannot save.`);
              return out;
            }),
          ),
          key("Approve, read only", () => act(() => write("approve_connection", { connection_id: c.id, read_only: true }))),
        );
        block.append(el("p", "cai-name", `${c.name} wants to connect`), el("p", "cai-line", privacy(c.provider || c.name)), keys);
        waitingBox.append(block);
      }
    };
    const paintList = () => {
      listBox.replaceChildren();
      const connected = connections.filter((x) => !x.waiting_for_approval);
      if (!connected.length) listBox.append(el("p", "cai-line", "No AI is connected yet."));
      for (const c of connected) {
        const row = el("div", "cai-row");
        row.dataset.connection = c.id;
        row.append(el("p", "cai-name", c.name));
        const facts = el("p", "cai-line");
        if (c.created_at) facts.append("Connected ", when(c.created_at));
        if (c.last_write_at) facts.append(" · Last wrote ", when(c.last_write_at));
        row.append(facts);
        if (c.read_only) row.append(el("p", "cai-tag", "Read only"));
        if (c.revoked_at) row.append(el("p", "cai-tag", "Disconnected"));
        else
          row.append(
            key("Disconnect", () => {
              asking = c;
              paintAsk();
            }),
          );
        listBox.append(row);
      }
    };
    function paintAsk() {
      askBox.replaceChildren();
      if (!asking) return;
      const c = asking;
      const keys = el("div", "skeyrow");
      keys.append(
        key("Keep", () => {
          asking = null;
          paintAsk();
        }),
        key("Disconnect", () => {
          asking = null;
          paintAsk();
          act(() => write("revoke_ai", { connection_id: c.id }));
        }),
      );
      askBox.append(el("p", "cai-name", `Disconnect ${c.name}?`), keys);
    }
    const paint = () => {
      paintWaiting();
      paintList();
      paintAsk();
    };
    async function load() {
      const out = await read("/api/connections");
      if (out.ok) connections = out.answer.connections || [];
      else say(out.message);
      paint();
    }

    // ---- the switch: a tray with one tile that slides; a tap writes at once, with no Save key
    const row = el("div", "cai-switchrow");
    const tray = el("div", "cai-switch");
    tray.setAttribute("role", "switch");
    tray.setAttribute("aria-label", SWITCH);
    tray.tabIndex = 0;
    tray.append(el("span", "cai-tile"));
    tray.firstChild.setAttribute("data-tile", "");
    let flipping = false;
    async function flip() {
      if (flipping) return;
      flipping = true;
      const was = reads;
      reads = !was;
      paintSwitch();
      say("");
      const out = await write("set_settings", { ai_reads_why: reads });
      if (!out.ok) {
        reads = was;
        paintSwitch();
        say(out.message);
      }
      flipping = false;
    }
    tray.addEventListener("click", flip);
    tray.addEventListener("keydown", (e) => {
      if (e.key === " " || e.key === "Enter") {
        e.preventDefault();
        flip();
      }
    });
    const words = el("div", "cai-switchwords");
    words.append(el("p", "cai-name", SWITCH));
    row.append(words, tray);
    // Below the switch: one line, there only while it is off.
    const offLine = el("p", "cai-line", OFF_LINE);
    offLine.id = "sw-state";
    offLine.setAttribute("role", "status");
    const paintSwitch = () => {
      tray.setAttribute("aria-checked", String(reads));
      offLine.hidden = reads;
    };
    paintSwitch();

    // A phone that came in through the public door cannot connect an AI (the service refuses it there): it keeps the switch and Back only.
    const onPhone = !!document.querySelector('meta[name="intendora-csrf"]');
    if (onPhone) root.append(status, row, offLine, key("Back", leave));
    else root.append(title, status, addresses, waitingBox, form, keyPanel, listHeading, listBox, askBox, row, offLine, key("Back", leave));
    // Another feature may add its parts above this one (the rest of Settings): it hands back what it is still waiting for.
    const waits = [];
    app.decorated("settings-screen", root, { waits });
    // The screen appears whole: its three reads come first, so it never shows a wrong switch or a missing address.
    const none = { ok: false, message: "" };
    const [conn, settings, listed] = await Promise.all([
      onPhone ? none : read("/api/connector"),
      read("/api/settings"),
      onPhone ? none : read("/api/connections"),
    ]);
    await Promise.all(waits);
    opening = false;
    if (conn.ok && conn.answer.public_address) publicAddress = String(conn.answer.public_address);
    if (listed.ok) connections = listed.answer.connections || [];
    else if (!onPhone) say(listed.message);
    if (settings.ok) {
      const stored = settings.answer.settings?.ai_reads_why;
      reads = stored === undefined || stored === null ? true : !!stored;
      paintSwitch();
    } else say(settings.message);
    paintAddresses();
    paint();
    // The way back is the first thing on the screen, and Esc takes it too: the Back at the foot is a long way down.
    root.prepend(key("Back", leave));
    root.addEventListener("keydown", (e) => e.key === "Escape" && leave());
    away.replaceWith(root);
    screen = root;
    (root.querySelector("h2") || title).focus({ preventScroll: true });
  }

  document.addEventListener("intendora:menu", (e) => e.detail.item === "settings" && open());
  document.addEventListener("intendora:menu-close", leave); // one screen at a time
}
