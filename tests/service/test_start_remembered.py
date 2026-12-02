"""Slice 4a (plan section 1b, "`start --remembered`"): what a service runs, and the remembered start, with no question.

Every check runs the real command in a child process with no terminal (a service has none), with a throwaway HOME and INTENDORA_HOME and a
PATH that is only the stub folder (support_server_routes.py). `connection.json` is written by the test, as the guide writes it (plan
sections 5 and 1b: `place`, `apps`, `pending`, `route`, `port`, `set_up_on`, and `address`, `domain`, `public_port`, `service`).
Each refusal sits beside the allowed case that proves it is not a refusal of everything.

Red reasons. Needs slice 1 (`intendora.guide_words`) and slice 2 (`connection.json`). What belongs to slice 4a alone: `start` has no
`--remembered` today (argparse refuses it), so no route is run from the file and nothing says REMEMBERED_NEEDS_ASKING.

Contracts chosen where the plan is silent (the builder reads them here):
  - the `address` field decides the tunnel and the tunnel is forced: `funnel` the engine with `--tailscale`, `ngrok` with `--ngrok`,
    `tailnet` `tailscale serve <public port>`, `own-domain` no tunnel and `--public-url https://<domain> --public-port <public_port>`,
    `none` (route `local`) a plain start on `port`;
  - a service never switches tunnel on its own: a remembered Funnel that cannot run (Tailscale stopped, 443 taken) ends with exit 2 and does
    not start ngrok, whatever is saved;
  - a remembered ngrok runs on the setup in `share.json` (token and domain), or on ngrok's own account with only the domain saved; the token
    reaches ngrok through its environment, never its arguments;
  - when anything would have to be asked (no file, a file that does not parse, ngrok with nothing saved, an own domain with no domain in the
    file) the output is REMEMBERED_NEEDS_ASKING with a non-empty {what}, the exit code is 2, and nothing is started;
  - BUSY_MAYBE_OURS follows SAY_NGROK_BUSY on a remembered run, and is not printed on a first run with nothing remembered.
"""

import json
import re

import pytest
from support_guide import NEW_KEY, in_order, squash, template_regex, word
from support_guide_first_run import connection_file, write_connection
from support_onecmd import free_port
from support_server_routes import (
    funnel_runs,
    ngrok_runs,
    remote,
    save_ngrok_setup,
    scene,
    serve_runs,
    start_calls,
)
from support_share import DOMAIN, TS_NAME, flag_value, wait_until

BASE = f"https://{TS_NAME}"
OWN = "intendora.example.org"
SOON = 25


@pytest.fixture
def world(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="none")
        yield w


def remember(w, address, **fields):
    """The `connection.json` the guide writes for a public route to `address`."""
    doc = {
        "place": "server",
        "apps": ["claude-code"],
        "route": "public" if address != "none" else "local",
        "address": address,
        "service": "none",
    }
    doc.update(fields)
    return write_connection(w, **doc)


def said(done):
    return squash(done.stdout + done.stderr)


def nothing_started(w):
    assert start_calls(w) == [] and funnel_runs(w) == [] and serve_runs(w) == [] and ngrok_runs(w) == []


def needs_asking(done):
    pattern = template_regex("REMEMBERED_NEEDS_ASKING", what=1)
    found = re.search(pattern, said(done))
    assert found and found.group("what").strip(), f"REMEMBERED_NEEDS_ASKING was not said:\n{done.stdout}{done.stderr}"


# ---------------------------------------------------------------- each remembered route runs with no question


def test_a_remembered_local_route_serves_exactly_the_remembered_port_and_starts_no_tunnel(world):
    port = free_port()
    remember(world, "none", place="here", port=port, apps=["cursor"])
    run = world.share("start", "--remembered")
    assert run.wait_for(rf"Page: http://127\.0\.0\.1:{port}/", SOON), run.text
    nothing_started(world)


def test_a_remembered_funnel_runs_the_engine_forced_to_tailscale_and_never_ngrok(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        remember(w, "funnel")
        w.share("start", "--remembered")
        assert wait_until(lambda: funnel_runs(w) and start_calls(w), SOON)
        assert flag_value(start_calls(w)[0]["argv"], "--public-url") == BASE
        assert flag_value(start_calls(w)[0]["argv"], "--public-port") == funnel_runs(w)[0]["argv"][1]
        assert ngrok_runs(w) == []


def test_a_remembered_ngrok_runs_ngrok_from_the_saved_setup_even_though_funnel_is_ready_and_the_key_stays_in_the_environment(
    world,
):
    save_ngrok_setup(world, NEW_KEY, DOMAIN)
    remember(world, "ngrok")
    world.share("start", "--remembered")
    assert wait_until(lambda: ngrok_runs(world) and start_calls(world), SOON)
    ran = ngrok_runs(world)[0]
    assert any(DOMAIN in a for a in ran["argv"]), ran["argv"]
    assert ran["env"]["NGROK_AUTHTOKEN"] == NEW_KEY and all(NEW_KEY not in a for a in ran["argv"])
    assert flag_value(start_calls(world)[0]["argv"], "--public-url") == f"https://{DOMAIN}"
    assert funnel_runs(world) == [], "the engine took Funnel because it was ready, not the route that was remembered"


def test_a_remembered_ngrok_with_only_the_domain_saved_runs_on_ngroks_own_account(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        (w.data / "share.json").write_text(json.dumps({"ngrok_domain": DOMAIN}))
        remember(w, "ngrok")
        w.share("start", "--remembered")
        assert wait_until(lambda: ngrok_runs(w) and start_calls(w), SOON)
        assert funnel_runs(w) == [] and flag_value(start_calls(w)[0]["argv"], "--public-url") == f"https://{DOMAIN}"


def test_a_remembered_tailnet_serves_privately_on_the_public_port_and_never_funnel(world):
    remember(world, "tailnet")
    world.share("start", "--remembered")
    assert wait_until(lambda: serve_runs(world) and start_calls(world), SOON)
    argv = start_calls(world)[0]["argv"]
    assert serve_runs(world)[0]["argv"] == ["serve", flag_value(argv, "--public-port")]
    assert flag_value(argv, "--public-url") == BASE
    assert funnel_runs(world) == [] and ngrok_runs(world) == []


def test_a_remembered_own_domain_starts_with_the_domain_and_the_remembered_port_and_no_tunnel(world):
    port = free_port()
    remember(world, "own-domain", domain=OWN, public_port=port)
    world.share("start", "--remembered")
    assert wait_until(lambda: start_calls(world), SOON)
    argv = start_calls(world)[0]["argv"]
    assert flag_value(argv, "--public-url") == f"https://{OWN}" and flag_value(argv, "--public-port") == str(port)
    assert funnel_runs(world) == [] and serve_runs(world) == [] and ngrok_runs(world) == []


# ---------------------------------------------------------------- a service never switches tunnel on its own


@pytest.mark.parametrize(("state", "funnel"), [("Stopped", "free"), ("Running", "busy")])
def test_a_remembered_funnel_that_cannot_run_ends_with_exit_2_and_does_not_fall_back_to_ngrok(tmp_path, state, funnel):
    with remote(tmp_path) as w:
        scene(w, ts_state=state, funnel=funnel, ngrok_config="token")
        save_ngrok_setup(w, NEW_KEY, DOMAIN)
        remember(w, "funnel")
        done = w.plain("start", "--remembered")
        assert done.returncode == 2, done.stdout + done.stderr
        assert [c for c in w.calls("tailscale") if c["argv"][:1] == ["status"]], "the remembered Funnel was never tried"
        assert ngrok_runs(w) == [], "a service that remembered Funnel started ngrok"
        assert start_calls(w) == []


# ---------------------------------------------------------------- what would have to be asked is said in one line, with exit 2


def test_no_connection_file_is_one_plain_line_exit_2_and_nothing_started(world):
    assert not connection_file(world).exists()
    done = world.plain("start", "--remembered")
    assert done.returncode == 2, done.stdout + done.stderr
    needs_asking(done)
    nothing_started(world)


def test_a_connection_file_that_does_not_parse_is_treated_as_absent(world):
    connection_file(world).write_text("{not json")
    done = world.plain("start", "--remembered")
    assert done.returncode == 2, done.stdout + done.stderr
    needs_asking(done)
    nothing_started(world)
    assert connection_file(world).read_text() == "{not json", "the file was rewritten without the final yes"


@pytest.mark.parametrize("config", ["none", "token"])
def test_a_remembered_ngrok_with_no_domain_to_use_asks_for_it_instead_of_guessing(tmp_path, config):
    with remote(tmp_path) as w:
        scene(w, ngrok_config=config)  # no share.json: with an account on the computer the domain is still unknown
        remember(w, "ngrok")
        done = w.plain("start", "--remembered")
        assert done.returncode == 2, done.stdout + done.stderr
        needs_asking(done)
        nothing_started(w)


def test_a_remembered_own_domain_with_no_domain_in_the_file_asks_for_it(world):
    remember(world, "own-domain", public_port=free_port())
    done = world.plain("start", "--remembered")
    assert done.returncode == 2, done.stdout + done.stderr
    needs_asking(done)
    nothing_started(world)


# ---------------------------------------------------------------- the busy line says an earlier run may be ours, on a remembered run only


def busy_line():
    from intendora import share

    return share.SAY_NGROK_BUSY


def test_a_remembered_ngrok_that_is_busy_says_the_busy_line_and_then_that_it_may_be_an_earlier_run_of_ours(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="none", ngrok_mode="account_busy")
        save_ngrok_setup(w, NEW_KEY, DOMAIN)
        remember(w, "ngrok")
        done = w.plain("start", "--remembered")
        assert in_order(said(done), busy_line(), word("BUSY_MAYBE_OURS")), done.stdout + done.stderr


def test_a_first_run_with_nothing_remembered_gets_the_busy_line_without_the_earlier_run_hint(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="none", ngrok_mode="account_busy")
        assert not (w.data / "share.json").exists() and not connection_file(w).exists()
        done = w.plain("share", "--ngrok", INTENDORA_NGROK_AUTHTOKEN=NEW_KEY, INTENDORA_NGROK_DOMAIN=DOMAIN)
        flat = said(done)
        assert squash(busy_line()) in flat, done.stdout + done.stderr
        assert squash(word("BUSY_MAYBE_OURS")) not in flat, "a first run was told it may be an earlier run of ours"
