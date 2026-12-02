"""Slice 1, check K (plan section 4b): a saved ngrok key that ngrok refuses (ERR_NGROK_107) is replaced through a hidden prompt.

The case on the owner's Mac: ngrok's own config still holds the key from before he reset it on the ngrok website. The stub ngrok has a
mode "token_dead" (support_share_auto.py): `http` prints ERR_NGROK_107 and exits 1 unless the key it gets (NGROK_AUTHTOKEN, else the
`authtoken:` line of the config file the scenario names) equals the scenario's `good_token`. Tailscale is "not ready", so ngrok is the way.
The key lives in one of two places: ngrok's own config (rewritten in place) or Intendora's share.json (rewritten with `_save`).

Pinned here (plan 4b, numbered as there):
  1-2  the 107 line (K1) and K2 are said, then the hidden prompt K3; the address is not announced for the attempt that failed
  3    only the value of the `authtoken:` line changes (version 3 under `agent:`, version 2 at the top), every other line, the order and
       the file's mode are kept; share.json is rewritten with the new key and the same domain
  4    the key (old or new) is in no argument of any stub, not in the output, not on stderr, not in a file of INTENDORA_HOME (share.json
       excepted: it is where the new key is kept); a retried ngrok gets it through its environment or the rewritten file
  5    refused again: K1 again and K4, exit 2, one prompt only, and the file keeps the value it had (follow-up 8: kept only after `started tunnel`)
  6    no terminal: K1 and K5, exit 2, no prompt, no file changed
and the allowed twins: 108 still gives the busy line and 105 the reset advice, neither with a prompt; a live key goes straight through.
"""

import json
import re
import stat

import pytest
from support_guide import (
    NEW_KEY,
    OLD_KEY,
    guide_world,
    ngrok_http_calls,
    squash,
    template_regex,
    wait_for_http_calls,
    word,
)
from support_share import DOMAIN, TOKEN, alive, calls, files_holding, wait_until

ADDRESS_PREFIX = "Add a connector named Intendora in your AI app with this address"
SAY_NGROK_BUSY = (
    "Your ngrok account is already in use by another program (the free plan allows one at a time). "
    "Stop it, or use Tailscale: intendora connect --tailscale"
)
CONFIG = {
    "v3": 'version: "3"\nagent:\n  authtoken: {key}\n  log: stdout\n  region: eu\n',
    "v2": 'version: "2"\nauthtoken: {key}\nregion: eu\nlog: stdout\n',
}


@pytest.fixture
def world(tmp_path):
    with guide_world(tmp_path) as w:
        yield w


def config_file(w):
    return w.tmp / "ngrok-config" / "ngrok.yml"


def dead_account(w, version="v3", good_token=NEW_KEY, mode=0o640, ngrok_mode="token_dead", slow_refusal=False):
    """ngrok's own config holds OLD_KEY (dead), the domain is already known to Intendora, Tailscale is not ready."""
    w.scenario(
        ts_state="Stopped",
        ngrok_config="token",
        ngrok_mode=ngrok_mode,
        good_token=good_token,
        slow_refusal=slow_refusal,
    )
    path = config_file(w)
    path.write_text(CONFIG[version].format(key=OLD_KEY))
    path.chmod(mode)
    (w.data / "share.json").write_text(json.dumps({"ngrok_domain": DOMAIN}))
    return path


def saved_setup(w):
    """Intendora's own share.json holds a key and the domain; ngrok's scenario is left to the test."""
    path = w.data / "share.json"
    path.write_text(json.dumps({"ngrok_authtoken": TOKEN, "ngrok_domain": DOMAIN}))
    path.chmod(0o600)


def dead_saved_setup(w, good_token=NEW_KEY, ngrok_mode="token_dead"):
    """Intendora's own share.json holds TOKEN (dead) and the domain."""
    w.scenario(ts_state="Stopped", ngrok_mode=ngrok_mode, good_token=good_token)
    path = w.data / "share.json"
    path.write_text(json.dumps({"ngrok_authtoken": TOKEN, "ngrok_domain": DOMAIN}))
    path.chmod(0o600)
    return path


def every_stub_argv(w):
    return [a for name in ("ngrok", "tailscale", "claude", "npx") for c in w.calls(name) for a in c.get("argv", [])] + [
        a for c in calls(w.start_folder, "start") for a in c["argv"]
    ]


def key_never_leaks(w, t, *keys, allowed=()):
    argv = every_stub_argv(w)
    for key in keys:
        assert not any(key in a for a in argv), "a key is on a command line"
        assert key not in t.out, "a key was printed"
        for hit in files_holding(w.data, key):
            assert hit in allowed, f"a key is in {hit}"
    for call in calls(w.start_folder, "start"):
        assert call["env"]["NGROK_AUTHTOKEN"] is None and call["env"]["INTENDORA_NGROK_AUTHTOKEN"] is None


STAMPED = re.compile(r"\.before-intendora-\d{8}T\d{6}Z$")


def k6(t):
    """The question before ngrok's own settings are rewritten; the match carries the path and the backup it names."""
    assert t.read_until(template_regex("K6", path=1, backup=1), 25), f"no K6 question:\n{t.text}"
    return re.search(template_regex("K6", path=1, backup=1), squash(t.text))


def walk_to_the_prompt(t):
    """K1, K2, then the hidden prompt K3, in that order; the terminal is hidden when the prompt is up."""
    t.asked(word("K1"))
    t.asked(word("K2"))
    t.asked(word("K3"))
    assert t.wait_for_echo_off(), "the new key would be echoed"


# ---------------------------------------------------------------- the key in ngrok's own config


@pytest.mark.parametrize("version", ["v3", "v2"])
def test_a_dead_key_in_ngroks_config_is_replaced_in_place_after_a_yes_and_a_backup_and_the_tunnel_then_opens(
    world, version
):
    path = dead_account(world, version)
    original = path.read_bytes()
    before = path.read_text().splitlines()
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    ask = k6(t)
    assert ask.group("path") == str(path), "K6 must name ngrok's own file"
    assert STAMPED.search(ask.group("backup")) and ask.group("backup").startswith(f"{path}.before-intendora-")
    assert path.read_bytes() == original and sorted(p.name for p in path.parent.iterdir()) == ["ngrok.yml"], (
        "written before the yes"
    )
    t.send("")  # Return is yes
    t.asked(ADDRESS_PREFIX)
    after = path.read_text()
    swapped = [ln.replace(OLD_KEY, NEW_KEY) if "authtoken" in ln else ln for ln in before]
    assert after.splitlines() == swapped, "more than the authtoken value changed"
    assert after.count(NEW_KEY) == 1 and OLD_KEY not in after and after.endswith("\n")
    assert stat.S_IMODE(path.stat().st_mode) == 0o640, "the file's mode was not kept"
    (backup,) = [p for p in path.parent.iterdir() if p.name != "ngrok.yml"]
    assert str(backup) == ask.group("backup"), "the backup K6 named is the one made"
    assert backup.read_bytes() == original, "the backup is not a copy of the file as it was"
    assert len(ngrok_http_calls(world)) == 2, "the tunnel was not tried a second time"
    flat = squash(t.text)
    assert flat.count(ADDRESS_PREFIX) == 1, "the address was announced for the attempt that failed"
    assert flat.index(squash(word("K1"))) < flat.index(squash(word("K2"))) < flat.index(ADDRESS_PREFIX)
    key_never_leaks(world, t, OLD_KEY, NEW_KEY)
    assert t.interrupt() == 0


def test_no_to_k6_leaves_ngroks_settings_untouched_and_uses_the_new_key_for_this_run_only(world):
    path = dead_account(world)
    original, mode = path.read_bytes(), stat.S_IMODE(path.stat().st_mode)
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    k6(t)
    t.send("n")
    t.asked(word("K7"))
    t.asked(ADDRESS_PREFIX)  # the run goes on
    assert (path.read_bytes(), stat.S_IMODE(path.stat().st_mode)) == (original, mode), (
        "ngrok's settings changed after a No"
    )
    assert sorted(p.name for p in path.parent.iterdir()) == ["ngrok.yml"], (
        "a backup was made although nothing was written"
    )
    first, second = ngrok_http_calls(world)[:2]
    assert second["env"]["NGROK_AUTHTOKEN"] == NEW_KEY, (
        "the new key must reach this run through ngrok's environment only"
    )
    assert first["env"]["NGROK_AUTHTOKEN"] in (None, OLD_KEY)
    key_never_leaks(world, t, OLD_KEY, NEW_KEY)
    assert files_holding(world.data, NEW_KEY) == [] and files_holding(path.parent, NEW_KEY) == [], (
        "the new key was written after a No"
    )
    assert t.interrupt() == 0


def test_the_new_key_is_not_echoed_as_it_is_typed(world):
    dead_account(world)
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    mark = len(t.out)
    t.send(NEW_KEY)
    k6(t)
    t.send("")
    t.asked(ADDRESS_PREFIX)
    assert NEW_KEY not in t.out[mark:], "what was typed came back on the terminal"
    t.close()


def test_a_live_key_in_ngroks_config_goes_straight_through_with_no_prompt_and_the_file_untouched(world):
    # the allowed twin: the same account, but the key ngrok has is the good one
    path = dead_account(world, good_token=OLD_KEY)
    before = (path.read_bytes(), stat.S_IMODE(path.stat().st_mode))
    t = world.terminal("connect", "chatgpt")
    t.asked(ADDRESS_PREFIX)
    assert word("K1") not in squash(t.text) and word("K3") not in squash(t.text)
    assert not re.search(template_regex("K6", path=1, backup=1), squash(t.text)), (
        "K6 was asked although the key is fine"
    )
    assert (path.read_bytes(), stat.S_IMODE(path.stat().st_mode)) == before
    assert len(ngrok_http_calls(world)) == 1
    assert t.interrupt() == 0


def test_refused_twice_says_so_with_k4_exits_2_keeps_the_latest_key_and_asks_only_once(world):
    path = dead_account(world, good_token="none" + "-" + "will" + "-" + "match")
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    k6(t)
    t.send("")
    t.asked(word("K4"))
    assert t.finish() == 2, t.text
    flat = squash(t.text)
    assert flat.count(squash(word("K3"))) == 1, "it asked for a key more than once"
    assert flat.count(squash(word("K1"))) >= 2, "the 107 line was not said again"
    assert path.read_text().count(OLD_KEY) == 1 and NEW_KEY not in path.read_text(), (
        "a key that ngrok refused was written (follow-up 8: a key is kept only after `started tunnel`)"
    )
    assert len(ngrok_http_calls(world)) == 2
    key_never_leaks(world, t, OLD_KEY, NEW_KEY)
    assert all(not alive(c["pid"]) for c in calls(world.start_folder, "start")), "Intendora was left running"


# ---------------------------------------------------------------- the key in Intendora's own share.json


def test_a_dead_key_in_share_json_is_replaced_there_with_the_same_domain_and_the_tunnel_opens(world):
    path = dead_saved_setup(world)
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    t.asked(ADDRESS_PREFIX)
    saved = json.loads(path.read_text())
    assert saved == {"ngrok_authtoken": NEW_KEY, "ngrok_domain": DOMAIN}
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    first, second = ngrok_http_calls(world)[:2]
    assert first["env"]["NGROK_AUTHTOKEN"] == TOKEN and second["env"]["NGROK_AUTHTOKEN"] == NEW_KEY
    key_never_leaks(world, t, TOKEN, NEW_KEY, allowed=(str(path),))
    assert files_holding(world.data, NEW_KEY) == [str(path)], "the new key is kept in share.json only"
    assert not re.search(template_regex("K6", path=1, backup=1), squash(t.text)), (
        "share.json is Intendora's own file: no question"
    )
    assert files_holding(world.data, TOKEN) == []
    assert t.interrupt() == 0


def test_refused_twice_with_a_saved_key_says_k4_and_exits_2(world):
    dead_saved_setup(world, good_token="none" + "-" + "will" + "-" + "match")
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    t.asked(word("K4"))
    assert t.finish() == 2, t.text
    assert json.loads((world.data / "share.json").read_text())["ngrok_authtoken"] == TOKEN, (
        "a key that ngrok refused was kept (follow-up 8: a key is kept only after `started tunnel`)"
    )


# ---------------------------------------------------------------- no terminal: say it, change nothing


def test_without_a_terminal_it_says_k1_and_k5_exits_2_asks_nothing_and_changes_no_file(world):
    path = dead_account(world)
    before = (path.read_bytes(), stat.S_IMODE(path.stat().st_mode))
    saved_before = (world.data / "share.json").read_bytes()
    out = world.plain("connect", "chatgpt")
    said = squash(out.stdout + out.stderr)
    assert out.returncode == 2, said
    assert squash(word("K1")) in said and squash(word("K5")) in said, said
    assert squash(word("K3")) not in said and squash(word("K4")) not in said
    assert (path.read_bytes(), stat.S_IMODE(path.stat().st_mode)) == before, (
        "ngrok's config was changed with nobody to ask"
    )
    assert (world.data / "share.json").read_bytes() == saved_before
    assert len(ngrok_http_calls(world)) == 1, "it tried again with nothing new to try"
    assert OLD_KEY not in out.stdout + out.stderr
    assert all(wait_until(lambda c=c: not alive(c["pid"])) for c in calls(world.start_folder, "start"))


def test_without_a_terminal_a_live_key_still_runs(world):
    # the allowed twin
    dead_account(world, good_token=OLD_KEY)
    s = world.share("connect", "chatgpt")
    assert s.wait_for(ADDRESS_PREFIX, 25), s.text
    assert squash(word("K1")) not in squash(s.text)
    assert s.interrupt() == 0


# ---------------------------------------------------------------- 108 and 105 are different problems


@pytest.mark.parametrize("where", ["account", "saved"])
def test_a_busy_account_gets_the_busy_line_and_no_prompt_even_next_to_a_dead_looking_key(world, where):
    mode = "account_busy"
    path = dead_account(world, ngrok_mode=mode) if where == "account" else dead_saved_setup(world, ngrok_mode=mode)
    before = path.read_bytes()
    t = world.terminal("connect", "chatgpt")
    t.asked(SAY_NGROK_BUSY)
    assert t.finish() == 2, t.text
    flat = squash(t.text)
    assert squash(word("K1")) not in flat and squash(word("K3")) not in flat
    assert path.read_bytes() == before


@pytest.mark.parametrize("where", ["account", "saved"])
def test_a_malformed_key_gets_the_reset_advice_and_no_prompt(world, where):
    mode = "badtoken"
    dead_account(world, ngrok_mode=mode) if where == "account" else dead_saved_setup(world, ngrok_mode=mode)
    t = world.terminal("connect", "chatgpt")
    t.asked("intendora connect --reset")
    t.finish()
    flat = squash(t.text)
    assert squash(word("K1")) not in flat and squash(word("K3")) not in flat and SAY_NGROK_BUSY not in flat
    assert wait_for_http_calls(world) and len(ngrok_http_calls(world)) == 1


# ---------------------------------------------------------------- the address only on ngrok's own sign that the tunnel started


def test_a_refusal_that_takes_longer_than_a_second_still_gets_the_dead_key_prompt_and_no_address_before_it(world):
    dead_account(world, slow_refusal=True)
    t = world.terminal("connect", "chatgpt")
    assert wait_until(lambda: (world.bin / "ngrok.waiting").exists(), 25), "the stub never reached its wait"
    # a bounded read, not a sleep: under the old fixed second the address and the clicks would be printed well inside these 3 seconds
    assert not t.read_until(ADDRESS_PREFIX, 3), f"the address was announced before ngrok said anything good:\n{t.text}"
    flat = squash(t.text)
    assert squash(word("STEPS_CHATGPT", url="x").splitlines()[0]) not in flat, (
        "the app's clicks were printed before the tunnel started"
    )
    assert squash(word("K1")) not in flat, "the stub has not refused yet"
    (world.bin / "gate").write_text("open")  # now ngrok refuses
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    k6(t)
    t.send("")
    t.asked(ADDRESS_PREFIX)
    assert squash(t.text).count(ADDRESS_PREFIX) == 1
    assert t.interrupt() == 0


def test_a_tunnel_that_never_says_it_started_never_gets_its_address_announced(world):
    # the other half of the same rule: no sign, no address, whatever time passes
    saved_setup(world)
    world.scenario(ts_state="Stopped", ngrok_mode="never_started")
    t = world.terminal("connect", "chatgpt", "--ngrok")
    assert wait_for_http_calls(world), "ngrok was never started"
    assert not t.read_until(ADDRESS_PREFIX, 3), f"the address was announced without ngrok's started line:\n{t.text}"
    t.close()


def test_every_ngrok_run_is_started_with_the_json_log_and_no_key_among_its_arguments(world):
    saved_setup(world)
    t = world.terminal("connect", "chatgpt", "--ngrok")
    t.asked(ADDRESS_PREFIX)
    for call in ngrok_http_calls(world):
        assert "--log=stdout" in call["argv"] and "--log-format=json" in call["argv"], call["argv"]
        assert not any(TOKEN in a for a in call["argv"])
    assert t.interrupt() == 0
