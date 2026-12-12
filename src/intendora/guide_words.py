"""Every line `intendora connect` says to the person in this slice, in one place so the owner can veto each one.

Each constant is a plain text; `{name}` is filled with `str.format`. The engine's own lines (what a tunnel is doing) stay in share.py.
"""

# The guide: the two questions, `intendora` with no arguments on a terminal.
G_INTRO = (
    "Intendora: a few questions, so it starts the shortest way for your setup. "
    "Nothing is changed until you say yes; Control-C leaves at any time."
)
G_WHERE_HINT = "Run this on the machine where Intendora should live."
Q_PLACE = "Where are you running this?"
PLACE_HERE = "On the computer where I use my AI"
PLACE_SERVER = "On this server or VPS (I reached it with ssh)"
PLACE_NETWORK = "On another computer on my network (not this one)"
Q_APP = "Which AI will you use with Intendora?"
APP_CHATGPT = "ChatGPT (on the web, the app or your phone; paid plans only)"
APP_CLAUDE_WEB = "Claude on the web or your phone (claude.ai)"
APP_CLAUDE_ANY = "Claude (on the web, the desktop app or your phone, through a Claude connector)"
APP_CLAUDE_DESKTOP = "Claude Desktop"
APP_CLAUDE_DESKTOP_REMOTE = "Claude Desktop (on your own computer, without a Claude connector)"
APP_CLAUDE_CODE = "Claude Code"
APP_CLAUDE_CODE_REMOTE = "Claude Code (on your own computer)"
APP_CURSOR = "Cursor"
APP_VSCODE = "VS Code"
APP_GEMINI_CLI = "Gemini CLI"
APP_IDE_REMOTE = "Cursor, VS Code or Gemini CLI (on your own computer)"
APP_OTHER_WEB = "Another AI on the web (Gemini, Grok, Perplexity, Le Chat)"
APP_NONE = "None yet: show me an example first"
FOUND_MARK = "(found on this computer)"
PICK_PROMPT = "Type a number and press Return (Return alone picks {default}):"
PICK_AGAIN = "Type one of the numbers shown, then Return."
NOT_CONNECTED_YET = "{app} is not connected yet; run `intendora` to see the steps again."
STOPPED = "Stopped. Nothing was changed."

# A server (place 2) or another computer on the network (place 3): what is looked at, the address question, the own domain.
LOOKING = "Looking at what is installed on this server..."
Q_ADDRESS = "How will your AI reach Intendora on this server?"
ADDR_FUNNEL = "Tailscale Funnel"
ADDR_NGROK = "A free ngrok account"
ADDR_OWN = "My own domain, through my own reverse proxy on this server"
FOUND_TAILSCALE = "(found, signed in)"
FOUND_NGROK = "(found on this computer)"
FOUND_PROXY = "({name} found)"
ASK_DOMAIN = "Your domain, such as intendora.example.org:"
BAD_DOMAIN = "The domain is a bare host name such as intendora.example.org (no https://, no slash, no spaces)."
PROXY_1 = (
    "Point {domain} at this server, then make your reverse proxy send everything for it to http://127.0.0.1:{port}."
)
PROXY_2 = (
    "That port answers only the connector, its sign-in, its logo and a signed-in phone; it refuses everything else."
)
PROXY_CADDY = "For Caddy:\n  {domain} {{\n      reverse_proxy 127.0.0.1:{port}\n  }}"
PROXY_NGINX = (
    "For nginx: proxy_pass http://127.0.0.1:{port}; "
    "with proxy_set_header Host $host; and proxy_set_header X-Forwarded-For $remote_addr;"
)
PROXY_CERTBOT = (
    "Caddy gets its https certificate by itself; with nginx, get one first with certbot (certbot --nginx -d {domain})."
)
PROXY_WAIT = (
    "Waiting for https://{domain} to reach Intendora. A new domain can take 5 to 30 minutes to answer "
    "(press Return to skip the check, Control-C to stop)..."
)
PROXY_OK = "Your domain reaches Intendora."
PROXY_SLOW = (
    "Still no answer. The usual causes: the domain does not point at this server yet (DNS can take a while), "
    "the proxy was not reloaded, or ports 80 and 443 are closed. Press Return to go on without the check."
)
PROXY_SKIPPED = "Going on without the check; the AI app will say so if it cannot reach Intendora."
NO_TAILNET = (
    "Intendora on another computer is reached privately through Tailscale (free: tailscale.com/download; "
    "install it here and on your computer and sign in on both, then run this again). "
    "Use a public address instead? [Y/n]"
)
TS_NEEDS_OPERATOR = "Tailscale needs your permission once: sudo tailscale set --operator={user}, then run it again."
TS_SERVE_BUSY = (
    "Tailscale already serves something on port 443 of this computer, so the private address is not used: "
    "it would replace it."
)

# What the person runs on their own computer, and what `connect --to` says.
RUN_ON_YOUR_COMPUTER = "On the computer where you use {app}, run: uvx intendora connect {key} --to {url}"
IDE_OTHER_KEYS = "(for VS Code or Gemini CLI, write vscode or gemini-cli in place of cursor)"
UV_HINT = "(uv: astral.sh/uv)"
NODE_HINT = "(it needs Node.js there: nodejs.org)"
SAME_TAILNET = "(that computer must be signed in to the same Tailscale)"
CC_ADD_LINE = "Or, if Claude Code is already installed there, add it yourself: claude mcp add --transport http intendora {url}/mcp"
CC_CODE_LINE = (
    "Then in Claude Code type /mcp, pick intendora and choose Authenticate. "
    "The sign-in code appears in this terminal, the one where Intendora runs."
)
CURSOR_LINE = "For Cursor on that computer: uvx intendora connect cursor --to {url}"
AFTER_REMOTE_APP = "Now in {app}: send: Set up my Intendora"
PAGE_REMOTE = "On your phone or laptop, open {url}/ and sign in once with the code that appears here."
TO_CLAUDE_CODE_AUTH = (
    "In Claude Code, type /mcp, pick intendora, choose Authenticate, and type the code shown where Intendora runs."
)
TO_NO_ANSWER = (
    "{address} does not answer from this computer. Check that Intendora runs there "
    "(and, for your own domain, that the domain points at it), then run this again."
)
TO_NOT_TAILNET = (
    "{address} is a private Tailscale address, and this computer is not on Tailscale. "
    "Install Tailscale here and sign in to the same account (tailscale.com/download), then run this again."
)

# The remembered start (`start --remembered`, and a bare `intendora` on a terminal).
REMEMBERED_NEEDS_ASKING = "Intendora needs an answer to start this way ({what}). Run `intendora connect` in a terminal."
ALREADY_SERVICE = "Intendora already runs on port {port} (as a service). Sign-in codes: {log}"
LOG_COMMAND_LINUX = "journalctl --user -u intendora -f"
LOG_COMMAND_MAC = "tail -f '{log}'"
BUSY_MAYBE_OURS = "(it may be an earlier Intendora run that is still going: pgrep -fl 'ngrok|intendora')"

# Question 4: keep Intendora running as a service (service.py, guide.py).
Q_SERVICE = "Keep Intendora running on this server, also after you log out and after a restart? [Y/n]"
SERVICE_NO = "Intendora runs while this terminal is open."
SERVICE_DONE_LINUX = (
    "Intendora now runs as a service. Sign-in codes appear in its log: journalctl --user -u intendora -f"
)
SERVICE_HOWTO_LINUX = "Stop it: systemctl --user stop intendora. Remove it: intendora service --remove"
LINGER_REFUSED = (
    "So it also starts at boot before anyone logs in, ask your administrator to run once: "
    "sudo loginctl enable-linger {user}"
)
SERVICE_DONE_MAC = (
    "Intendora now runs in the background. It starts when you log in to this Mac; "
    "to have it run after a restart with nobody logged in, turn on automatic login (System Settings, Users and Groups)."
)
SERVICE_LOG_MAC = "Sign-in codes appear in its log: tail -f '{log}'"
SERVICE_WINDOWS = "On Windows, keep this window open; a service is not offered yet."
SERVICE_SKIPPED = (
    "Intendora cannot install itself as a service from this session "
    "(no user service manager here; this happens after su or sudo, or in a container). "
    "Log in to this server directly with ssh as {user} and run `intendora connect` to be offered it. "
    "Until then, Intendora runs while this terminal is open."
)
SERVICE_KEEP_RUNNING = (
    "Intendora will stop when this session ends. To keep it running after you log out, start it with tmux "
    "(`tmux new -s intendora intendora start`, leave with Control-b then d) or with nohup "
    "(`nohup intendora start > intendora.log 2>&1 &`)."
)
SERVICE_NO_PROGRAM = (
    "Intendora is not installed as a program here, so it cannot run as a service. "
    "Install it with: uv tool install intendora"
)
SERVICE_INSTALL_FAILED = (
    "Intendora could not install itself for good ({reason}). "
    "Install it with `uv tool install intendora`, then run `intendora connect` again to be offered the service."
)
SERVICE_FAILED = (
    "The service did not answer within {seconds} seconds. Its log says why: {log}. "
    "Intendora is not running now; run `intendora` to start it in this terminal."
)
SERVICE_REMOVED = "The Intendora service is removed. Your data is untouched in {folder}."
SERVICE_NOT_OURS = "{path} was not written by Intendora, so it is left alone."
SERVICE_NONE = "No Intendora service is installed here."
CHANGED_SERVICE = "{path}: to undo, run intendora service --remove"

# After the guide's write: what runs now, and the next start.
NOW_SEND = "Intendora runs. In {app}, send: Set up my Intendora"
KEEP_OPEN = "Keep this terminal open while you use it; Control-C stops Intendora."
ALREADY_RUNNING = "Intendora already runs on port {port}; {app} is connected to it. In {app}, send: Set up my Intendora"
ALREADY_RUNNING_PLAIN = "Intendora already runs on port {port}."
REMEMBERED = (
    "Starting Intendora for {apps}, as set up on {date}. To connect another AI or start over: intendora connect"
)
REMEMBERED_PORT_TAKEN = (
    "Port {port} is taken by another program, and {app} expects Intendora there. "
    "Close that program, or run `intendora connect` to set {app} up again."
)
REMEMBERED_PENDING = "{app} was not connected last time. Here are the steps again:"
DEMO_ELSEWHERE = (
    "The example is best seen on the computer where you read it, not on this server. "
    "Run this there: uvx intendora demo (uv: astral.sh/uv)"
)
DEMO_CHOSEN = "Opening a finished example (nothing of yours is touched). When you have an AI app (ChatGPT, Claude, Cursor, VS Code or Gemini CLI) and want your own grid, run: intendora"
CHANGED_CONNECTION = "{path}: to undo, delete it (the next `intendora` asks the questions again)"
CHANGED_DATA = "{path}: your grid lives here; Intendora never deletes it"

# The one read of Tailscale (share.py).
TS_FUNNEL_NOT_ALLOWED = "Your Tailscale does not allow Funnel yet. Switch it on once here:"
TS_FUNNEL_LINK = "https://login.tailscale.com/admin/acls"
TS_HTTPS_OFF = (
    "HTTPS certificates are off in your Tailscale. Turn them on once (admin console, DNS, HTTPS Certificates)."
)
TS_RUN_AGAIN = "Then run it again."
TS_NGROK_THIS_TIME = "ngrok is used this time; once that is switched on, the next run uses Tailscale."

# The same two refusals on a run that goes on to ngrok (not forced to Tailscale).
# What Intendora writes into another program's settings, and the one question before it.
W_CONSENT = (
    "Intendora will add itself to {path}. Your other servers stay as they are, "
    "and a copy of the file is kept as {backup}. Go ahead? [Y/n]"
)
W_CONSENT_NEW = "Intendora will create {path} with itself in it. Go ahead? [Y/n]"
W_REPLACES = "This replaces the Intendora entry already there."
W_DONE = "Done: {app} now knows Intendora."
W_NOT_JSON = "{path} is not plain JSON, so Intendora leaves it alone. Add this to it yourself, then restart {app}:"
W_DECLINED = "Nothing was written. Add this to {path} yourself, then restart {app}:"
W_VSCODE = "Add this to .vscode/mcp.json in your project, then restart VS Code:"
W_QUIT_FIRST = (
    "Quit Claude Desktop completely first (Claude menu, Quit Claude): "
    "it may rewrite this file when it quits and drop the new entry."
)
W_WINDOWS_PRINT = (
    "On Windows, Intendora does not write Claude Desktop's settings itself. "
    "Add this to claude_desktop_config.json, then restart Claude Desktop. "
    "The file is {appdata_path}, or, for Claude from the Microsoft Store, {store_path}:"
)
W_WSL_PRINT = (
    "Inside WSL, Claude Desktop's settings live on the Windows side, so Intendora does not write them. "
    "In Windows, add this to claude_desktop_config.json ({appdata_path}, "
    "or for the Microsoft Store version {store_path}), then restart Claude Desktop:"
)

W_CURSOR_WSL_PRINT = (
    "Inside WSL, Cursor runs on the Windows side and reads its settings from your Windows profile, so Intendora does not write them. "
    "In Windows, add this to .cursor/mcp.json in your user folder, then restart Cursor:"
)
W_PLACEHOLDER = (
    "Nothing was changed and no new token was made, so the token above is only a placeholder. "
    "Run this again and answer yes to get one that works."
)

TOKEN_PLACEHOLDER = "<token>"

# Claude Code.
CC_CONSENT = "Intendora will run `claude mcp add` to add itself to Claude Code for every folder. Go ahead? [Y/n]"
CC_REPLACE = "Claude Code already has a server named intendora. Replace it with this one? [Y/n]"
OLD_KEY_STILL_WORKS = (
    "The new key for {app} is in place, but {count} earlier key(s) could not be ended and still works. "
    "End them in the app under Connected AIs."
)
CC_DECLINED = "Nothing was changed. Paste this line into a terminal yourself:"
CC_NOT_ON_PATH = (
    "`claude` is not on this computer's PATH, so Intendora cannot add itself to Claude Code. "
    "Paste this line where Claude Code runs (the token is shown only now):"
)
CC_FAILED = "claude mcp add did not work ({reason}). Paste this line into a terminal yourself:"

# Claude Desktop needs Node.js (npx).
NEED_NODE = (
    "Claude Desktop needs Node.js (a free helper from nodejs.org), and this computer does not have it. "
    "Nothing is made public unless you say yes here. "
    "Use Intendora's public address instead? It works in Claude on the web and on your phone too. [Y/n]"
)
NEED_NODE_NO = "Install Node.js (nodejs.org), then run `intendora connect` again."

# After a write.
RESTART_CLAUDE_DESKTOP = "Open Claude Desktop again."
RESTART_CLAUDE_CODE = "Start a new Claude Code session. When it asks to use Intendora's tools, allow them (choose the answer that does not ask again)."
RESTART_CURSOR = "Restart Cursor."
RESTART_VSCODE = "Restart VS Code."
RESTART_GEMINI_CLI = "Start gemini again."

# What Intendora changed, said at the end of `connect`.
CHANGED_HEAD = "What Intendora changed:"
CHANGED_APP_FILE = "{path}: to undo, put back the copy {backup}"
CHANGED_APP_FILE_NEW = "{path}: created by Intendora; to undo, delete it"
CHANGED_CLAUDE_CODE = "Claude Code: to undo, run claude mcp remove intendora --scope user"
REMOVE_NOT_THERE = "There is no Intendora entry in {where}; nothing was changed."
REMOVE_DONE = "Removed Intendora from {path}. The copy before the change is {backup}."
REMOVE_DONE_CLAUDE_CODE = "Removed Intendora from Claude Code."
REMOVE_FAILED = "Claude Code could not remove Intendora: {reason}"
CHANGED_SHARE = "{path}: to undo, run intendora connect --reset"
CHANGED_NGROK = "{path}: to undo, put back the copy {backup}"
CHANGED_NOT_WRITTEN = "{path}: Intendora does not write this file; what to add is above"
CHANGED_NOTHING = "{path}: nothing was written (you chose No); what to add by hand is above"

# The web AIs: what to click, then what to send.
STEPS_CHATGPT = (
    "In ChatGPT (chatgpt.com, on a paid plan):\n"
    "  1. Open Plugins, press Add, then Add custom MCP server.\n"
    "  2. Name: Intendora. Server URL: {url}/mcp. Leave the sign-in on OAuth.\n"
    '  3. Tick "I understand and want to continue", press Create, then Connect.\n'
    "  4. On Intendora's sign-in page, type the code that appears below, then press Connect."
)
STEPS_CHATGPT_NGROK = (
    "In ChatGPT (chatgpt.com, on a paid plan):\n"
    "  1. Open Plugins, press Add, then Add custom MCP server.\n"
    "  2. Name: Intendora. Server URL: {url}/mcp. Leave the sign-in on OAuth.\n"
    '  3. Tick "I understand and want to continue", press Create, then Connect.\n'
    "  4. If ngrok shows a warning page first, press Visit Site.\n"
    "  5. On Intendora's sign-in page, type the code that appears below, then press Connect."
)
AFTER_CHATGPT = (
    "Now in ChatGPT: start a new chat, press +, pick Intendora (at the very bottom of the list), "
    "and send: Set up my Intendora"
)
STEPS_CLAUDE_WEB = (
    "In Claude (claude.ai):\n"
    "  1. Open Plugins, press Add, then add a custom connector.\n"
    "  2. Name: Intendora. URL: {url}/mcp. Keep the sign-in Claude detects (Sign in now, Register automatically), press Add, then Connect.\n"
    "  3. On Intendora's sign-in page, type the code that appears below, then press Connect.\n"
    "Added once, it also works in the Claude desktop app and on your phone."
)
STEPS_CLAUDE_WEB_NGROK = (
    "In Claude (claude.ai):\n"
    "  1. Open Plugins, press Add, then add a custom connector.\n"
    "  2. Name: Intendora. URL: {url}/mcp. Keep the sign-in Claude detects (Sign in now, Register automatically), press Add, then Connect.\n"
    "  3. If ngrok shows a warning page first, press Visit Site.\n"
    "  4. On Intendora's sign-in page, type the code that appears below, then press Connect.\n"
    "Added once, it also works in the Claude desktop app and on your phone."
)
KEEP_AWAKE = (
    "On this computer it works only while the computer is awake and this terminal stays open: "
    "if it sleeps, your AI cannot reach Intendora until it wakes."
)
TEAM_PLAN = (
    "If your Claude comes from your company or a Claude Team plan, only the plan's Owner can add a connector: "
    "ask them to add it, or use a personal Claude account."
)
AFTER_CLAUDE_WEB = "Now in Claude: start a new chat and send: Set up my Intendora"
STEPS_OTHER_WEB = (
    "In your AI's settings, add a custom connector (it may be called an app, a plugin or an MCP server). "
    "Name: Intendora. Address: {url}/mcp. Sign-in: OAuth. "
    "On Intendora's sign-in page, type the code that appears below.\n"
    "Gemini (gemini.google.com): as far as we know it does not let you add a connector of your own on the web. "
    "If you do not see one in its settings, use Claude or ChatGPT instead; Gemini CLI works too (pick it in the first list)."
)
AFTER_OTHER_WEB = "Now in your AI: send: Set up my Intendora"

# A saved ngrok key that ngrok refuses (ERR_NGROK_107), and an ngrok that is too old.
K1 = "The ngrok key saved on this computer no longer works (it was probably reset on the ngrok website)."
K1_TYPED = "ngrok did not accept the authtoken you typed."
K2 = "Copy your current authtoken from dashboard.ngrok.com/get-started/your-authtoken"
K3 = "New ngrok authtoken (not shown):"
K4 = "Check that you copied the whole authtoken, then run it again."
K5 = "Run `intendora connect` in a terminal to give the new key."
K6 = (
    "Intendora will put the new key into {path}, ngrok's own settings; "
    "a copy of the file is kept as {backup}. Go ahead? [Y/n]"
)
K7 = "Nothing was written. Intendora uses the new key for this run only."
NGROK_TOO_OLD = "This ngrok is version {version}; Intendora needs 3.16 or newer. Update it, then run it again:"
# The `msg` of ngrok's JSON log line that says a tunnel started (ngrok 3.39.13; not printed).
NGROK_STARTED_MSG = "started tunnel"

STATIC_DOMAIN = "Your static domain is at dashboard.ngrok.com/domains (it looks like quiet-otter-17.ngrok-free.dev)"
SHARE_RENAMED = "`intendora share` is now part of `intendora connect`."

# The first run of ngrok (share.py).
N1 = (
    "ChatGPT and the other web AIs need a public address for Intendora. "
    "It uses a free ngrok account: one address that never changes."
)
N2 = "1. Sign up or sign in: dashboard.ngrok.com/signup"
N3 = "2. Copy your authtoken: dashboard.ngrok.com/get-started/your-authtoken"
N4 = (
    "3. Copy your domain: dashboard.ngrok.com/domains "
    "(every free account already has one, such as quiet-otter-17.ngrok-free.dev; you create nothing)"
)
N5 = "When it asks for the authtoken, paste it and press Return: nothing shows while you paste, and that is normal."

STEPS = {"chatgpt": STEPS_CHATGPT, "claude-web": STEPS_CLAUDE_WEB, "other-web": STEPS_OTHER_WEB}
STEPS_NGROK = {"chatgpt": STEPS_CHATGPT_NGROK, "claude-web": STEPS_CLAUDE_WEB_NGROK, "other-web": STEPS_OTHER_WEB}
AFTER = {"chatgpt": AFTER_CHATGPT, "claude-web": AFTER_CLAUDE_WEB, "other-web": AFTER_OTHER_WEB}
RESTART = {
    "claude-desktop": RESTART_CLAUDE_DESKTOP,
    "claude-code": RESTART_CLAUDE_CODE,
    "cursor": RESTART_CURSOR,
    "vscode": RESTART_VSCODE,
    "gemini-cli": RESTART_GEMINI_CLI,
}


# `intendora --help`: the whole text, one constant. `share` is registered but left out on purpose.
H1 = """\
Intendora: one goal in the centre of a 9x9 grid, broken down until each day shows what to do next.

Start here:
  intendora            the first time, a few questions connect your AI; after that, it starts Intendora
  intendora connect    connect an AI app (or another one), or start the questions again
  intendora demo       look at a finished example first
  intendora service --remove    stop the service the questions installed
  intendora remove     take Intendora and everything it made off this computer

Every day:
  intendora start      start without questions: the page and the AI connector
  intendora today      show the day          intendora done / undo    record or undo
  intendora reflect    the morning lines     intendora phones         the phones signed in

Your data:
  intendora backup | restore | export | export-obsidian
  intendora notes      write what you have said as one file to hand to your AI at setup
  intendora guide      write the setup questions out as one file, or change the words of one question

For developers:
  intendora check | load | serve | connect-ai | tasks-check

Exit codes:
  0    done
  1    stopped by itself
  2    needs setup or refused
  5    store held
  130  stopped at a question

`intendora <command> --help` says more about one command."""
