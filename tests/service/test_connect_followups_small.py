"""Follow-ups of slice 1, finding 8 (the smaller ones) and the three contract changes of the review, the ones a person can see on a terminal.

Finding 8 here: the new key is kept only after ngrok says `started tunnel` (the two "refused twice" checks of test_connect_dead_ngrok_key.py
say the same from the other side); a key typed seconds ago is not called "saved on this computer"; a refusal's echo of the key is redacted
whoever knew the key; "Your static domain is at ..." and "Done? ..." are the guide's own constants.
Contract changes: W_QUIT_FIRST is said under --yes too (a notice, no question; stderr when piped); a file that is not plain JSON under
--yes exits 2 (a terminal without --yes stays as built: exit 0). The pure-function items of 8 are in tests/unit/test_connect_followups_small.py.
"""

import json
import sys

import pytest
from support_connect_followups import ADDRESS_PREFIX, dead_account, dead_saved_setup
from support_guide import (
    NEW_KEY,
    OLD_KEY,
    app_file,
    guide_world,
    squash,
    tree,
    word,
)
from support_share import DOMAIN, TOKEN, wait_until

COMMENTED = '{\n  // my servers\n  "mcpServers": {}\n}\n'


@pytest.fixture
def world(tmp_path):
    with guide_world(tmp_path) as w:
        yield w


def guide_constants():
    import importlib

    module = importlib.import_module("intendora.guide_words")
    return {n: v for n, v in vars(module).items() if n.isupper() and isinstance(v, str)}


# ---------------------------------------------------------------- the new key is kept only once ngrok has accepted it


def test_a_key_that_ngrok_accepts_is_kept_in_share_json_once_the_tunnel_has_started(world):
    path = dead_saved_setup(world)
    t = world.terminal("connect", "chatgpt")
    t.asked(word("K3"))
    assert t.wait_for_echo_off()
    t.send(NEW_KEY)
    t.asked(ADDRESS_PREFIX)
    assert wait_until(lambda: json.loads(path.read_text())["ngrok_authtoken"] == NEW_KEY, 10), path.read_text()
    assert json.loads(path.read_text())["ngrok_domain"] == DOMAIN
    assert t.interrupt() == 0


def test_a_key_that_ngrok_refuses_too_is_kept_nowhere_and_ngroks_file_is_neither_changed_nor_backed_up(world):
    bad = "none" + "-" + "will" + "-" + "match"
    path = dead_account(world, good_token=bad)
    original, share = path.read_bytes(), (world.data / "share.json").read_bytes()
    t = world.terminal("connect", "chatgpt")
    t.asked(word("K3"))
    assert t.wait_for_echo_off()
    t.send(NEW_KEY)
    assert t.read_until(r"Go ahead\?", 25), t.text
    t.send("")  # yes to the question: the write still waits for a tunnel that started
    t.asked(word("K4"))
    assert t.finish() == 2, t.text
    assert path.read_bytes() == original, "ngrok's own file got a key that ngrok refused"
    assert sorted(p.name for p in path.parent.iterdir()) == ["ngrok.yml"], (
        "a backup was made for a write that never happened"
    )
    assert (world.data / "share.json").read_bytes() == share


# ---------------------------------------------------------------- a key typed seconds ago is not "saved on this computer"


def first_run_with_a_dead_key(world):
    world.scenario(ts_state="Stopped", ngrok_mode="token_dead", good_token=NEW_KEY)
    t = world.terminal("connect", "chatgpt", "--ngrok")
    assert t.wait_for_echo_off()
    t.send(OLD_KEY)  # typed now, refused by ngrok
    assert t.read_until(r"ngrok domain:", 25), t.text
    t.send(DOMAIN)
    return t


def test_a_key_typed_a_moment_ago_and_refused_is_not_called_saved_or_reset_on_the_website(world):
    t = first_run_with_a_dead_key(world)
    t.asked(word("K3"))  # it still asks for another one
    flat = squash(t.text)
    assert squash(word("K1")) not in flat, "the wording for a key saved long ago was used for a key typed seconds ago"
    assert "saved on this computer" not in flat and "reset on the ngrok website" not in flat
    assert "ngrok" in flat.split("ngrok domain:", 1)[1], "it says nothing about the refusal"
    t.send(NEW_KEY)
    t.asked(ADDRESS_PREFIX)
    assert t.interrupt() == 0


def test_a_key_saved_long_ago_and_refused_still_gets_the_saved_key_wording(world):
    # the allowed twin: the first wording is kept for the case it was written for
    dead_saved_setup(world)
    t = world.terminal("connect", "chatgpt")
    t.asked(word("K1"))
    t.asked(word("K3"))
    t.close()


# ---------------------------------------------------------------- a refusal that echoes the key never shows it


NGROK_ECHO = """#!{py}
import pathlib, sys
args = sys.argv[1:]
if args[:1] in (["version"], ["--version"]):
    print("ngrok version 3.39.13"); sys.exit(0)
if args[:2] == ["config", "check"]:
    print("Valid configuration file at {config}"); sys.exit(0)
print("ERR_NGROK_105: The authtoken you specified does not look like a proper ngrok authtoken.", flush=True)
print("authtoken: {key}", flush=True)
sys.exit(1)
"""


@pytest.mark.parametrize("known", [False, True])
def test_a_refusal_that_echoes_the_authtoken_is_redacted_even_when_intendora_never_knew_the_key(world, known):
    if known:
        dead_saved_setup(world)  # Intendora's own key: the echo is redacted today and must stay so
        key, config = TOKEN, world.tmp / "ngrok-config" / "ngrok.yml"
    else:
        config = dead_account(world)  # the key sits in ngrok's own file: Intendora has never read it
        key = OLD_KEY
    stub = world.bin / "ngrok"
    stub.write_text(NGROK_ECHO.format(py=sys.executable, config=config, key=key))
    stub.chmod(0o755)
    out = world.plain("connect", "chatgpt")
    said = out.stdout + out.stderr
    assert out.returncode == 1, said
    assert "ERR_NGROK_105" in said or "stopped on its own" in said, "the refusal itself must still be shown"
    assert "authtoken" in said, "everything but the key must stay readable"
    assert key not in said, f"the key reached the screen:\n{said}"


# ---------------------------------------------------------------- the guide's own lines are constants


def test_the_static_domain_line_is_a_constant_of_the_guide_and_is_what_is_said(world):
    world.scenario(ts_state="Stopped", ngrok_config="token")
    t = world.terminal("connect", "chatgpt")
    assert t.read_until(r"ngrok domain:", 25), t.text
    said = [(n, v) for n, v in guide_constants().items() if "static domain" in v]
    assert said, "the line `Your static domain is at ...` is still a literal in share.py, not a constant of guide_words"
    assert any(squash(v) in squash(t.text) for _, v in said), f"the constant is not what is said:\n{t.text}"
    t.close()


def test_no_line_of_the_guide_starts_with_done_question_mark_and_claude_desktop_is_asked_the_plain_question(world):
    assert [n for n, v in guide_constants().items() if "Done?" in v] == [], (
        "a constant still says `Done?` before a question"
    )
    world.service()
    target = app_file(world.home, "claude-desktop")
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps({"mcpServers": {"files": {"command": "uvx"}}}))
    t = world.terminal("connect", "claude-desktop")
    assert t.read_until(r"Go ahead\?", 25), t.text
    flat = squash(t.text)
    assert squash(word("W_QUIT_FIRST")) in flat and "Done?" not in flat
    t.send("")
    assert t.finish() == 0, t.text
    assert word("W_DONE", app="Claude Desktop") in squash(t.text)
    assert squash(t.text).count("Done") == 1, "Done is said once: at the end"


# ---------------------------------------------------------------- contract: W_QUIT_FIRST under --yes, not plain JSON under --yes


def test_yes_on_a_terminal_still_tells_the_person_to_quit_claude_desktop_first_and_asks_nothing(world):
    world.service()
    t = world.terminal("connect", "claude-desktop", "--yes")
    assert t.finish() == 0, t.text
    flat = squash(t.text)
    assert squash(word("W_QUIT_FIRST")) in flat, "the file is written under --yes with no word about quitting first"
    assert "Go ahead?" not in flat
    assert flat.index(squash(word("W_QUIT_FIRST"))) < flat.index(word("W_DONE", app="Claude Desktop"))
    assert app_file(world.home, "claude-desktop").is_file()


def test_yes_on_a_pipe_says_it_on_stderr_and_cursor_is_never_told_to_quit(world):
    world.service()
    out = world.plain("connect", "claude-desktop", "--yes")
    assert out.returncode == 0, out.stderr
    assert squash(word("W_QUIT_FIRST")) in squash(out.stderr) and squash(word("W_QUIT_FIRST")) not in squash(out.stdout)
    assert app_file(world.home, "claude-desktop").is_file()
    cursor = world.plain("connect", "cursor", "--yes")  # the allowed twin
    assert cursor.returncode == 0 and squash(word("W_QUIT_FIRST")) not in squash(cursor.stdout + cursor.stderr)


def test_a_file_that_is_not_plain_json_under_yes_exits_2_and_is_left_alone(world):
    world.service()
    target = app_file(world.home, "cursor")
    target.parent.mkdir(parents=True)
    target.write_text(COMMENTED)
    before = tree(world.home)
    out = world.plain("connect", "cursor", "--yes")
    said = squash(out.stdout + out.stderr)
    assert out.returncode == 2, f"exit {out.returncode}: a script is told that something was written\n{said}"
    assert target.read_text() == COMMENTED and tree(world.home) == before
    assert word("W_NOT_JSON", path=str(target), app="Cursor") in said
    assert "intendora" in json.loads(out.stdout[out.stdout.index("{") :])["mcpServers"], (
        "the block to add by hand is still printed"
    )


def test_the_same_file_on_a_terminal_without_yes_and_on_a_pipe_without_yes_still_exits_0(world):
    # the allowed twins: only a script that asked for the write (--yes) is told it failed
    world.service()
    target = app_file(world.home, "cursor")
    target.parent.mkdir(parents=True)
    target.write_text(COMMENTED)
    t = world.terminal("connect", "cursor")
    t.asked(word("W_NOT_JSON", path=str(target), app="Cursor"))
    assert t.finish() == 0, t.text
    assert world.plain("connect", "cursor").returncode == 0
    assert target.read_text() == COMMENTED
