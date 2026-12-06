"""The install fixes the persona walks asked for, as checks on the real guide (`intendora` on a pseudo-terminal, stub PATH).

Each test names the persona run it comes from ("run 02" is `personas/runs/02-*.md`, in the order of the priority list: Windows Claude
Desktop first, Gemini last). Every refusal sits beside the allowed case that proves it is not a refusal of everything: the allowed twins
(`..._still_...`) pass on today's code by design; the other tests are red on it, each for the reason in its docstring.

Contracts chosen where the brief is silent (the builder reads them here, derived):
  - no check depends on the exact words of a constant that is meant to change: the tests look for the meaning in a few plain words
    (`Node.js`, `free helper`, `nothing is made public`, `5 to 30 minutes`, `awake`, `paid plans only`), so the owner can reword around them;
  - Windows is the guide run with sys.platform "win32" and APPDATA set to a throwaway folder; macOS likewise "darwin";
  - "no Homebrew" is a PATH that holds only the stubs, with or without a `brew` stub;
  - a question that is asked ends in `[Y/n]`; a check that waits for it never answers it unless it says so;
  - the resume after ngrok is remembered however the builder likes (a file, a field): a second `intendora` is the only thing the check does.
"""

import contextlib
import re

import pytest
from support_guide import GuideTerminal, squash, tree, word
from support_guide_first_run import (
    SOON,
    choose,
    connection_file,
    go,
    guided,
    interrupt_and_finish,
    put_config,
    same_trees,
    snapshot,
    wait_for_menu,
)
from support_server_routes import pick, remote, scene
from support_service import as_platform_all
from support_share import TS_NAME
from support_share_auto import NGROK_BODY, _source

BASE = f"https://{TS_NAME}"
CONSENT = r"add itself to (?P<path>\S+)\.[\s\S]*?kept as (?P<backup>\S+)\. Go ahead\? \[Y/n\]"
NODE_QUESTION = r"Node\.js[\s\S]*?\[Y/n\]"
TWO_SERVERS = {"mcpServers": {"files": {"command": "uvx", "args": ["files-server"]}}}
NGROK_DOWNLOAD = "ngrok.com/download"
A_PLACE_FOR_THE_FILE = r"/usr/local/bin|\.local/bin"
HOMEBREW_IS_MISSING = r"(no|without|not|n't have) Homebrew|Homebrew (is|was) (not|missing)|Homebrew isn't"
NOTHING_SHOWS = r"nothing (will |else )?(show|appear|is shown|is displayed)"


_OPEN = []


@pytest.fixture(autouse=True)
def _close_terminals():
    yield
    while _OPEN:
        with contextlib.suppress(BaseException):
            _OPEN.pop().close()


def terminal_on(w, platform, **env):
    """The guide on a pseudo-terminal as if on `platform` (sys.platform is set once the program is imported; `which` still finds the stubs)."""
    t = GuideTerminal(w.env(**env), argv=as_platform_all(platform), cwd=w.project)
    _OPEN.append(t)
    return t


def seen(t, *patterns, timeout=SOON):
    """Wait until any of the patterns is on the screen (so a refusal is read at once, not after a long wait); returns the screen."""
    t.read_until("|".join(patterns), timeout)
    return squash(t.text)


def first_at(flat, pattern):
    found = re.search(pattern, flat, re.IGNORECASE)
    return found.start() if found else None


def windows_file(w):
    return w.home / "AppData" / "Roaming" / "Claude" / "claude_desktop_config.json"


def appdata(w):
    return str(w.home / "AppData" / "Roaming")


# ---------------------------------------------------------------- 1. Windows Claude Desktop (run 02)


def test_windows_claude_desktop_without_node_asks_about_node_and_prints_no_json_to_edit_by_hand(tmp_path):
    """Red today: the Windows branch skips the Node.js check (guide.py `_local`) and prints a JSON block to paste into a hidden file."""
    with guided(tmp_path, npx=False, ngrok=False, tailscale=False) as w:
        before = snapshot(w)
        t = terminal_on(w, "win32", APPDATA=appdata(w))
        go(t, "PLACE_HERE", "APP_CLAUDE_DESKTOP")
        flat = seen(t, NODE_QUESTION, r"mcpServers")
        assert "mcpServers" not in flat, f"a JSON block was printed to hand-edit:\n{t.text}"
        assert re.search(NODE_QUESTION, flat), f"no Node.js question on Windows:\n{t.text}"
        t.send("n")
        assert t.finish() == 0
        assert "mcpServers" not in squash(t.text), "a JSON block was printed after the No"
        same_trees(w, before)  # nothing written: not the app's file, not the data folder


def test_windows_claude_desktop_without_node_a_yes_takes_the_public_address_and_writes_no_file(tmp_path):
    """Red today for the same reason: there is no question to say yes to."""
    with guided(tmp_path, npx=False, ngrok=False) as w:
        t = terminal_on(w, "win32", APPDATA=appdata(w))
        go(t, "PLACE_HERE", "APP_CLAUDE_DESKTOP")
        flat = seen(t, NODE_QUESTION, r"mcpServers")
        assert re.search(NODE_QUESTION, flat) and "mcpServers" not in flat, f"no Node.js question on Windows:\n{t.text}"
        t.send("y")
        t.asked(word("AFTER_CLAUDE_WEB"))
        assert not windows_file(w).exists() and "mcpServers" not in squash(t.text)
        interrupt_and_finish(t)


def test_windows_claude_desktop_with_node_writes_the_file_after_a_yes_with_a_backup_and_keeps_the_other_servers(
    tmp_path,
):
    """Red today: with `npx` found Windows still only prints the block; it asks nothing and writes nothing."""
    import json

    with guided(tmp_path, ngrok=False, tailscale=False) as w:
        original = put_config(windows_file(w), TWO_SERVERS)
        t = terminal_on(w, "win32", APPDATA=appdata(w))
        go(t, "PLACE_HERE", "APP_CLAUDE_DESKTOP")
        flat = seen(t, r"Go ahead\?", r"mcpServers")
        assert "mcpServers" not in flat, f"the block was printed instead of asking:\n{t.text}"
        assert t.read_until(CONSENT, SOON), t.text
        found = re.search(CONSENT, squash(t.text))
        assert found.group("path").endswith("claude_desktop_config.json") and found.group("backup"), found.groups()
        t.send("")  # yes
        t.asked(word("NOW_SEND", app="Claude Desktop"))
        doc = json.loads(windows_file(w).read_text())
        assert set(doc["mcpServers"]) == {"files", "intendora"}, doc
        kept = [p for p in windows_file(w).parent.iterdir() if p != windows_file(w)]
        assert [p.read_bytes() for p in kept] == [original], "the backup is missing, or is not a copy of the old file"
        interrupt_and_finish(t)


def test_windows_claude_desktop_with_node_a_no_changes_nothing(tmp_path):
    """The No beside the yes above: the file stays byte for byte (red today too: there is no question to refuse)."""
    with guided(tmp_path, ngrok=False, tailscale=False) as w:
        original = put_config(windows_file(w), TWO_SERVERS)
        t = terminal_on(w, "win32", APPDATA=appdata(w))
        go(t, "PLACE_HERE", "APP_CLAUDE_DESKTOP")
        flat = seen(t, r"Go ahead\?", r"mcpServers")
        assert "mcpServers" not in flat, f"the block was printed instead of asking:\n{t.text}"
        assert t.read_until(CONSENT, SOON), t.text
        t.send("n")
        t.finish()
        assert windows_file(w).read_bytes() == original and tree(windows_file(w).parent) == [windows_file(w).name]


# ---------------------------------------------------------------- 2. macOS Claude Desktop without Node.js (run 09)


def test_mac_claude_desktop_without_node_says_it_is_a_free_helper_and_nothing_is_made_public_before_the_question(
    tmp_path,
):
    """Red today: the question is asked bare ("Use Intendora's public address instead?") with neither line before it."""
    with guided(tmp_path, npx=False, ngrok=False, tailscale=False) as w:
        t = terminal_on(w, "darwin")
        go(t, "PLACE_HERE", "APP_CLAUDE_DESKTOP")
        assert t.read_until(r"\[Y/n\]", SOON), t.text
        asked = squash(t.text)
        before_question = asked[: asked.index("[Y/n]")]
        assert re.search(r"Node\.js\b[^.?!]{0,40}\bfree helper", before_question, re.IGNORECASE), before_question[-400:]
        assert re.search(r"nothing is made public", before_question, re.IGNORECASE), before_question[-400:]
        t.send("n")
        t.finish()


def test_mac_claude_desktop_with_node_still_asks_no_node_question_and_says_nothing_about_public(tmp_path):
    """The allowed twin (passes today): with Node.js found the helper lines are not printed."""
    with guided(tmp_path, ngrok=False, tailscale=False) as w:
        t = terminal_on(w, "darwin")
        go(t, "PLACE_HERE", "APP_CLAUDE_DESKTOP")
        t.read_until(r"Go ahead\?", SOON)
        flat = squash(t.text)
        assert "free helper" not in flat and "nothing is made public" not in flat.lower(), flat
        interrupt_and_finish(t)


# ---------------------------------------------------------------- 3. A Mac with no Homebrew (runs 01, 05)


def ngrok_missing_screen(tmp_path, brew):
    with guided(tmp_path, ngrok=False, tailscale=False) as w:
        if brew:
            stub = w.bin / "brew"
            stub.write_text("#!/bin/sh\nexit 0\n")
            stub.chmod(0o755)
        t = terminal_on(w, "darwin")
        go(t, "PLACE_HERE", "APP_CHATGPT")
        t.finish()
        return squash(t.text)


def test_on_a_mac_with_no_homebrew_the_ngrok_screen_names_where_the_downloaded_file_goes(tmp_path):
    """Red today: the screen lists `brew install ngrok` and `ngrok.com/download` and never says where the file must be put."""
    flat = ngrok_missing_screen(tmp_path, brew=False)
    assert NGROK_DOWNLOAD in flat, flat
    assert re.search(A_PLACE_FOR_THE_FILE, flat), f"no place for the downloaded file is named:\n{flat}"


def test_on_a_mac_with_no_homebrew_a_brew_line_never_stands_alone(tmp_path):
    """Red today: the brew line is printed with no word that Homebrew may be missing."""
    flat = ngrok_missing_screen(tmp_path, brew=False)
    if "brew install ngrok" in flat:
        assert re.search(HOMEBREW_IS_MISSING, flat, re.IGNORECASE), f"`brew install ngrok` stands alone:\n{flat}"


def test_on_a_mac_with_homebrew_the_brew_line_is_still_printed(tmp_path):
    """The allowed twin (passes today): a Mac that has `brew` on its PATH is still told the one-line way."""
    flat = ngrok_missing_screen(tmp_path, brew=True)
    assert "brew install ngrok" in flat and NGROK_DOWNLOAD in flat, flat


# ---------------------------------------------------------------- 4. Resume after ngrok is installed (runs 06, 05)


def install_ngrok(w):
    stub = w.bin / "ngrok"
    stub.write_text(_source("ngrok", NGROK_BODY))
    stub.chmod(0o755)


def test_after_ngrok_is_installed_a_second_intendora_resumes_at_the_ngrok_sign_up_not_at_question_one(tmp_path):
    """Red today: the second run starts again at "Where are you running this?" and asks both questions a second time."""
    with guided(tmp_path, ngrok=False, tailscale=False) as w:
        first = w.terminal()
        go(first, "PLACE_HERE", "APP_CHATGPT")
        assert first.finish() == 2
        install_ngrok(w)
        w.scenario(ngrok_config="none")
        second = w.terminal()
        flat = seen(second, r"Return alone picks", r"dashboard\.ngrok\.com/signup")
        assert "dashboard.ngrok.com/signup" in flat, (
            f"the second run asked question 1 again instead of resuming:\n{second.text}"
        )
        assert squash(word("Q_PLACE")) not in flat and squash(word("Q_APP")) not in flat, (
            "the two questions were asked again"
        )
        interrupt_and_finish(second)


def test_a_first_ever_intendora_still_asks_question_one(tmp_path):
    """The allowed twin (passes today): nothing remembered, so nothing to resume; the questions come first."""
    with guided(tmp_path, ngrok=False, tailscale=False) as w:
        t = w.terminal()
        t.asked(word("G_INTRO"))
        wait_for_menu(t, "Q_PLACE")
        assert not connection_file(w).exists()
        interrupt_and_finish(t)


# ---------------------------------------------------------------- 5. The authtoken prompt (runs 05, 06)


def test_the_authtoken_prompt_says_nothing_shows_while_pasting(tmp_path):
    """Red today: the prompt is hidden (nothing is echoed) and no line says so."""
    with guided(tmp_path, tailscale=False) as w:
        w.scenario(ngrok_config="none")
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CHATGPT")
        assert t.wait_for_echo_off(SOON), f"the authtoken prompt never came:\n{t.text}"
        flat = squash(t.text)
        asked_at = flat.lower().rfind("authtoken")
        assert re.search(NOTHING_SHOWS, flat[max(0, asked_at - 400) : asked_at + 120], re.IGNORECASE), (
            f"nothing tells the person that nothing shows while they paste:\n{t.text}"
        )
        interrupt_and_finish(t)


def test_the_domain_prompt_after_the_authtoken_is_not_a_hidden_one(tmp_path):
    """The allowed twin (passes today): only the key is hidden; the domain is typed in plain sight."""
    with guided(tmp_path, tailscale=False) as w:
        w.scenario(ngrok_config="token")
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CHATGPT")
        assert t.read_until(r"ngrok domain", SOON), t.text
        assert not t.echo_is_off()
        interrupt_and_finish(t)


# ---------------------------------------------------------------- 6. ChatGPT paid plans only, Claude Team (runs 07, 05)


@pytest.mark.parametrize("place", ["PLACE_HERE", "PLACE_SERVER"])
def test_question_two_says_chatgpt_needs_a_paid_plan_only(tmp_path, place):
    """Red today: the line says "needs a paid plan"; the words asked for are "paid plans only"."""
    with remote(tmp_path) as w:
        t = w.terminal()
        t.asked(word("G_INTRO"))
        choose(t, "Q_PLACE", place)
        items, _ = wait_for_menu(t, "Q_APP")
        chatgpt = [label for _, label in items if label.startswith("ChatGPT")]
        assert len(chatgpt) == 1, items
        assert "paid plans only" in squash(chatgpt[0]).lower(), chatgpt[0]
        interrupt_and_finish(t)


@pytest.mark.parametrize("place", ["PLACE_HERE", "PLACE_SERVER"])
def test_question_two_still_lists_chatgpt_first(tmp_path, place):
    """The allowed twin (passes today): saying it plainly does not drop or move the ChatGPT line."""
    with remote(tmp_path) as w:
        t = w.terminal()
        t.asked(word("G_INTRO"))
        choose(t, "Q_PLACE", place)
        items, _ = wait_for_menu(t, "Q_APP")
        assert [label for _, label in items if label.startswith("ChatGPT")], items
        interrupt_and_finish(t)


TEAM_PLAN = r"(company|work).{0,80}(Claude Team|Team plan)|(Claude Team|Team plan).{0,80}(company|work)"
ADDRESS_STARTS = r"Using your Tailscale|Using your ngrok|Add a connector|In Claude \(claude\.ai\)|Now in Claude"


def test_claude_on_the_web_asks_about_a_company_or_team_plan_before_the_public_address(tmp_path):
    """Red today: nothing asks; the guide goes straight to the public address (only an Owner can add a connector on a Team plan)."""
    with guided(tmp_path, ngrok=False) as w:
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CLAUDE_WEB")
        flat = seen(t, TEAM_PLAN, ADDRESS_STARTS)
        asked = first_at(flat, TEAM_PLAN)
        address = first_at(flat, ADDRESS_STARTS)
        assert asked is not None, f"no question on a company or Claude Team plan:\n{t.text}"
        assert address is None or asked < address, "the plan question comes after the public address"
        interrupt_and_finish(t)


def test_cursor_on_this_computer_never_asks_about_a_team_plan(tmp_path):
    """The allowed twin (passes today): an app on this computer makes nothing public, so the plan question is not asked."""
    with guided(tmp_path, ngrok=False) as w:
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_CURSOR")
        t.read_until(r"Go ahead\?", SOON)
        assert not re.search(TEAM_PLAN, squash(t.text), re.IGNORECASE)
        interrupt_and_finish(t)


# ---------------------------------------------------------------- 7. Claude Code and Cursor lines on a server (run 03)


def test_claude_code_on_a_server_prints_the_add_command_and_says_the_code_appears_in_this_terminal(tmp_path):
    """Red today: the steps say "type /mcp, pick intendora" with no add command, so /mcp lists no server."""
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        go(t, "PLACE_SERVER", "APP_CLAUDE_CODE_REMOTE")
        t.send("")  # the address question: Return alone (Funnel)
        t.asked("Now in Claude Code")
        flat = squash(t.text)
        assert f"claude mcp add --transport http intendora {BASE}/mcp" in flat, flat
        assert re.search(r"code (appears|is shown|shows)[^.]{0,40}\bthis terminal", flat, re.IGNORECASE), flat
        add_at, mcp_at = flat.find("claude mcp add --transport http"), flat.find("type /mcp")
        assert mcp_at < 0 or add_at < mcp_at, "the add command comes after the /mcp steps"
        interrupt_and_finish(t)


def test_the_ide_line_on_a_server_still_names_the_connect_command_for_cursor(tmp_path):
    """The allowed twin (passes today): choosing Cursor, VS Code or Gemini CLI prints the `connect cursor --to` line."""
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        go(t, "PLACE_SERVER", "APP_IDE_REMOTE")
        t.send("")
        t.asked("Now in")
        assert f"connect cursor --to {BASE}" in squash(t.text), t.text
        interrupt_and_finish(t)


def test_claude_code_on_a_server_also_prints_the_cursor_line_with_the_address(tmp_path):
    """Red today: the person who names Claude Code first and Cursor next is given no Cursor line (derived reading of "a Cursor line on every route")."""
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        go(t, "PLACE_SERVER", "APP_CLAUDE_CODE_REMOTE")
        t.send("")
        t.asked("Now in Claude Code")
        assert f"connect cursor --to {BASE}" in squash(t.text), t.text
        interrupt_and_finish(t)


# ---------------------------------------------------------------- 8. The own-domain wait (run 03)


def test_the_own_domain_wait_names_five_to_thirty_minutes_and_how_to_skip(tmp_path):
    """Red today: the wait says only "Waiting for https://... (press Return to skip the check, Control-C to stop)..." with no time."""
    from support_server_routes import ADDRESS_SEAM, standing

    with remote(tmp_path, caddy=True) as w, standing() as stand:
        scene(w, ngrok_config="token")
        t = w.terminal(**{ADDRESS_SEAM: stand.base})
        go(t, "PLACE_SERVER", "APP_CLAUDE_CODE_REMOTE")
        pick(t, "ADDR_OWN")
        t.asked(word("ASK_DOMAIN"))
        t.send("intendora.example.org")
        assert t.read_until(r"Waiting for https://intendora\.example\.org", SOON), t.text
        flat = squash(t.text)
        assert re.search(r"5 to 30 minutes", flat), f"the wait names no time:\n{flat}"
        assert re.search(r"press Return to skip", flat, re.IGNORECASE), f"the wait names no way to skip:\n{flat}"
        interrupt_and_finish(t)


# ---------------------------------------------------------------- 9. Question 1 names ssh (run 08)


def test_question_one_names_ssh_on_the_server_option_and_says_the_network_option_is_not_this_one(tmp_path):
    """Red today: option 2 says "On a server or VPS (I reached it with ssh)" and option 3 "another computer ... (not the one I chat on)";
    a person on ssh to their own box hesitates between them. The fix named in the run: 2 is "this server" and 3 "not this one"."""
    with guided(tmp_path) as w:
        t = w.terminal()
        t.asked(word("G_INTRO"))
        items, _ = wait_for_menu(t, "Q_PLACE")
        labels = [squash(label) for _, label in items]
        assert len(labels) == 3, labels
        assert re.search(r"this server", labels[1], re.IGNORECASE) and "ssh" in labels[1].lower(), labels[1]
        assert re.search(r"not this one", labels[2], re.IGNORECASE), labels[2]
        interrupt_and_finish(t)


def test_question_one_keeps_the_computer_i_use_my_ai_on_as_the_first_and_default_option(tmp_path):
    """The allowed twin (passes today): the first option and the default are unchanged."""
    with guided(tmp_path) as w:
        t = w.terminal()
        t.asked(word("G_INTRO"))
        items, default = wait_for_menu(t, "Q_PLACE")
        assert default == 1 and squash(items[0][1]) == squash(word("PLACE_HERE")), items
        interrupt_and_finish(t)


# ---------------------------------------------------------------- 10. The closing line on a laptop route (runs 01, 04, 05, 09)


@pytest.mark.parametrize(
    ("app", "ai", "closing"),
    [("APP_CHATGPT", None, "AFTER_CHATGPT"), ("APP_CLAUDE_WEB", "Claude (claude.ai)", "AFTER_CLAUDE_WEB")],
)
def test_a_web_ai_on_this_computer_ends_by_saying_it_works_while_the_computer_is_awake_and_the_terminal_open(
    tmp_path, app, ai, closing
):
    """Red today: the closing says "Keep this terminal open" and never that the computer must stay awake."""
    with guided(tmp_path, ngrok=False) as w:
        t = w.terminal(**({"START_STUB_AI": ai} if ai else {}))
        go(t, "PLACE_HERE", app)
        t.asked(word(closing))
        t.drain()
        flat = squash(t.text)
        assert re.search(r"\bawake\b", flat, re.IGNORECASE), f"no word about the computer staying awake:\n{flat}"
        assert re.search(r"terminal (open|stays open|is open)|Keep this terminal open", flat, re.IGNORECASE), flat
        interrupt_and_finish(t)


def test_a_web_ai_on_a_server_does_not_tell_the_person_to_keep_a_computer_awake(tmp_path):
    """The allowed twin (passes today): a server does not sleep, so the laptop line is only for the laptop route."""
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        go(t, "PLACE_SERVER", "APP_CHATGPT")
        t.send("")
        t.asked(word("AFTER_CHATGPT"))
        t.drain()
        assert not re.search(r"\bawake\b", squash(t.text), re.IGNORECASE), t.text
        interrupt_and_finish(t)


# ---------------------------------------------------------------- 11. Gemini (run 06), the last of the guide's items


GEMINI_STEPS = r"gemini\.google\.com"
GEMINI_FALLBACK = r"(choose|use|pick|try) (Claude|ChatGPT)"


def test_another_ai_on_the_web_prints_geminis_own_steps_or_a_plain_fallback_to_claude_or_chatgpt(tmp_path):
    """Red today: the steps for "another AI on the web" are one generic line ("In your AI's settings, add a custom connector ...")
    and say nothing of Gemini, whose custom apps are not in "settings" and may not exist on a plan."""
    with guided(tmp_path, ngrok=False) as w:
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_OTHER_WEB")
        t.asked(word("AFTER_OTHER_WEB"))
        flat = squash(t.text)
        said = flat[flat.rfind("Return alone picks") :]  # what comes after the last menu: the steps
        assert "Gemini" in said, f"the steps never mention Gemini:\n{said}"
        assert re.search(GEMINI_STEPS, said) or re.search(GEMINI_FALLBACK, said, re.IGNORECASE), said
        interrupt_and_finish(t)


def test_another_ai_on_the_web_still_prints_the_generic_connector_line_with_the_address(tmp_path):
    """The allowed twin (passes today): Grok, Perplexity and Le Chat keep the generic line with the name, the address and OAuth."""
    with guided(tmp_path, ngrok=False) as w:
        t = w.terminal()
        go(t, "PLACE_HERE", "APP_OTHER_WEB")
        t.asked(word("AFTER_OTHER_WEB"))
        flat = squash(t.text)
        assert "Intendora" in flat and f"{BASE}/mcp" in flat and "OAuth" in flat, flat
        interrupt_and_finish(t)
