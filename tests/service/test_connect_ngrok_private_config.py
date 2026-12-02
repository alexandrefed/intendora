"""The key Intendora supplies must not lose to the dead key in ngrok's own config file (found by walk W2 on release 0.2.1).

ngrok 3 prefers the authtoken of its default config file over NGROK_AUTHTOKEN, so a key typed at the hidden prompt was never used while the
dead one sat in ngrok's own file. When Intendora supplies the key it therefore starts ngrok with `--config=<private file>`: a file made for
this run alone, mode 0600, holding only `version: "3"`, removed when the run ends. The key still reaches ngrok through NGROK_AUTHTOKEN only.
With no key supplied (the person's own saved account) ngrok reads its own file and gets no `--config`. The ngrok stub models the precedence
(see support_share_auto.py) and records the text and mode of the `--config` file at the moment of the call.
"""

import json
import pathlib

import pytest
from support_connect_dead_key import dead_account, dead_saved_setup, walk_to_the_prompt
from support_guide import NEW_KEY, OLD_KEY, guide_world, ngrok_http_calls, word
from support_share import TOKEN, wait_until

ADDRESS_PREFIX = "Add a connector named Intendora in your AI app with this address"


@pytest.fixture
def world(tmp_path):
    with guide_world(tmp_path) as w:
        yield w


def config_argument(call):
    return [a for a in call["argv"] if a.startswith("--config")]


def test_a_key_typed_over_a_dead_one_in_ngroks_own_file_is_accepted_through_a_private_config(world):
    ngrok_file = dead_account(world)
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    t.read_until(r"Go ahead\?", 25)
    t.send("n")
    t.asked(
        ADDRESS_PREFIX
    )  # the stub refuses unless the file in use holds no dead authtoken and the environment holds the new key
    first, second = ngrok_http_calls(world)[:2]
    assert config_argument(first) == [], "the person's own saved account must be read by ngrok itself"
    (argument,) = config_argument(second)
    assert argument.startswith("--config=") and NEW_KEY not in argument and OLD_KEY not in argument
    assert second["env"]["NGROK_AUTHTOKEN"] == NEW_KEY
    assert not any(NEW_KEY in a for a in second["argv"]), "the key is on ngrok's command line"
    text = second["config_text"]
    assert text is not None and "authtoken" not in text and NEW_KEY not in text and OLD_KEY not in text
    assert text.strip() == 'version: "3"', text
    assert second["config_mode"] == "0o600"
    assert ngrok_file.read_text().count(OLD_KEY) == 1, "ngrok's own file was changed"
    assert t.interrupt() == 0
    private = pathlib.Path(argument.split("=", 1)[1])
    assert wait_until(lambda: not private.exists() and not private.parent.exists(), 10), (
        "the private config was left behind"
    )


def test_a_saved_key_in_share_json_gets_the_private_config_on_the_first_try_too(world):
    path = dead_saved_setup(world, good_token=TOKEN)
    t = world.terminal("connect", "chatgpt")
    t.asked(ADDRESS_PREFIX)
    (call,) = ngrok_http_calls(world)[:1]
    (argument,) = config_argument(call)
    assert call["env"]["NGROK_AUTHTOKEN"] == TOKEN and call["config_text"].strip() == 'version: "3"'
    assert json.loads(path.read_text())["ngrok_authtoken"] == TOKEN
    assert t.interrupt() == 0
    assert wait_until(lambda: not pathlib.Path(argument.split("=", 1)[1]).exists(), 10)


def test_the_private_config_is_removed_when_the_key_is_refused_too(world):
    dead_account(world, good_token="none" + "-" + "will" + "-" + "match")
    t = world.terminal("connect", "chatgpt")
    walk_to_the_prompt(t)
    t.send(NEW_KEY)
    t.asked(word("K4"))
    assert t.finish() == 2, t.text
    (argument,) = config_argument(ngrok_http_calls(world)[1])
    assert not pathlib.Path(argument.split("=", 1)[1]).parent.exists(), (
        "the private config was left behind after a refusal"
    )
