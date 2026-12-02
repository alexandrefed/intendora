"""Slice 4a (plan sections 1b, 5 and 8): places 2 and 3 of the guide, the address question, the own-domain wait, the private tailnet route.

Every check runs the real command in a child process on a pseudo-terminal (support_guide.GuideTerminal), with a throwaway HOME and
INTENDORA_HOME and a PATH that is only the stub folder, so no real `claude`, `npx`, `ngrok`, `tailscale`, `caddy` or `nginx` is reached
(support_server_routes.py says what the stubs and the three test-only variables are). Each refusal sits beside the allowed case that proves
it is not a refusal of everything.

Red reasons. These tests need slice 1 (`intendora.guide_words`, `connect`) and slice 2 (the guide, the two questions, `connection.json`,
the one read of Tailscale), which are not on this branch, so each fails first on a missing module or an unanswered question. What belongs to
slice 4a alone, and fails after those exist: no question 3 on places 2 and 3, no LOOKING line, no `--tailscale`/`--ngrok` forcing, no
own-domain route and no wait, no `serve` route, no operator line, a 20 s read of Tailscale, SIGHUP killing the guide with its children running.

Contracts chosen where the plan is silent (the builder reads them here):
  - question 3's lines are numbered like question 1's; a line is found by its constant (ADDR_*), and what follows the constant's text on
    the line is its found mark (FOUND_TAILSCALE, FOUND_NGROK, FOUND_PROXY with {name} "Caddy" or "nginx"), or nothing;
  - {app} and {key} of RUN_ON_YOUR_COMPUTER are "Claude Code" / "claude-code" and "Claude Desktop" / "claude-desktop", {url} is the bare
    address (`https://<host>`, no `/mcp`); UV_HINT follows on the same line, and for Claude Desktop NODE_HINT too;
  - the printed port of PROXY_1 is the first free port from 8781, and it is the port of `--public-port`;
  - `connection.json` records `place` ("server" or "network"), `route` "public", `address` (funnel | ngrok | tailnet | own-domain), and for
    an own domain `domain` and `public_port`;
  - `serve` is run as `tailscale serve <public port>`, the same port the start child is given;
  - a private route that cannot run because 443 of `tailscale serve` is taken prints a plain line, the new constant TS_SERVE_BUSY (the plan
    names none: it is added to section 8 by the builder, its text is the owner's), and starts nothing;
  - on Linux (`sys.platform` "linux", set by support_guide.as_platform) an unprivileged user gets TS_NEEDS_OPERATOR and no Funnel default.
  - the constants are `str.format` templates: a literal brace in PROXY_CADDY is doubled, and a test fills them with `word(name, **fill)`;
Question 4 (the service) is slice 4b's: after "Connected" a run may ask it, so these checks stop before it and never rely on an exit code.
"""

import os
import re
import signal
import time

import pytest
from support_guide import in_order, squash, template_regex, word
from support_guide_first_run import (
    SOON,
    go,
    held,
    interrupt_and_finish,
    snapshot,
    wait_for_connection,
)
from support_server_routes import (
    ADDRESS_SEAM,
    SLOW_SEAM,
    address_menu,
    default_of,
    filled,
    funnel_runs,
    marks_of,
    ngrok_runs,
    number_of,
    pick,
    remote,
    run_line,
    scene,
    serve_runs,
    standing,
    start_calls,
    tunnel_runs,
)
from support_share import DOMAIN, TS_NAME, flag_value, stopped, wait_until

BASE = f"https://{TS_NAME}"
CODE = ("Claude Code", "claude-code")
DESKTOP = ("Claude Desktop", "claude-desktop")
OWN = "intendora.example.org"


def server(t, app="APP_CLAUDE_CODE_REMOTE"):
    go(t, "PLACE_SERVER", app)


def network(t, app="APP_CLAUDE_CODE_REMOTE"):
    go(t, "PLACE_NETWORK", app)


def start_seen(w):
    return wait_until(lambda: start_calls(w), SOON)


def owned_domain(t, domain=OWN):
    """Choice 3 of question 3, and the domain typed; returns the port PROXY_1 names."""
    pick(t, "ADDR_OWN")
    t.asked(word("ASK_DOMAIN"))
    t.send(domain)
    pattern = template_regex("PROXY_1", domain=1, port=1)
    assert t.read_until(pattern, SOON), t.text
    return int(re.search(pattern, squash(t.text)).group("port"))


# ---------------------------------------------------------------- question 3: the marks and the default come from what is found


def test_with_tailscale_ready_and_443_free_question_3_marks_all_three_found_and_defaults_to_funnel(tmp_path):
    with remote(tmp_path, caddy=True) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        server(t)
        items, default = address_menu(t)
        assert in_order(t.text, word("LOOKING"), word("Q_ADDRESS")), "LOOKING must come before question 3"
        assert default == 1 and number_of(items, "ADDR_FUNNEL") == 1
        assert marks_of(items, "ADDR_FUNNEL") == squash(word("FOUND_TAILSCALE"))
        assert marks_of(items, "ADDR_NGROK") == squash(word("FOUND_NGROK"))
        assert marks_of(items, "ADDR_OWN") == squash(filled("FOUND_PROXY", name="Caddy"))
        interrupt_and_finish(t)


@pytest.mark.parametrize(("config", "marked"), [("token", True), ("none", False)])
def test_without_tailscale_funnel_is_not_marked_the_default_is_ngrok_and_it_is_marked_only_with_an_account(
    tmp_path, config, marked
):
    with remote(tmp_path, tailscale=False) as w:
        scene(w, ngrok_config=config)
        t = w.terminal()
        server(t)
        items, default = address_menu(t)
        assert default == 2, "ngrok is the default when Tailscale is not found"
        assert marks_of(items, "ADDR_FUNNEL") == ""
        assert marks_of(items, "ADDR_OWN") == "", "no reverse proxy is on this PATH, so nothing is marked"
        assert marks_of(items, "ADDR_NGROK") == (squash(word("FOUND_NGROK")) if marked else "")
        interrupt_and_finish(t)


def test_funnel_is_not_the_default_when_443_is_taken_and_the_allowed_twin_free_443_is_the_default(tmp_path):
    with remote(tmp_path) as w:
        scene(w, funnel="busy", ngrok_config="token")
        taken = w.terminal()
        server(taken)
        assert default_of(taken) == 2
        interrupt_and_finish(taken)
        scene(w, funnel="free", ngrok_config="token")
        free = w.terminal()
        server(free)
        assert default_of(free) == 1
        interrupt_and_finish(free)


# ---------------------------------------------------------------- choices 1 and 2 force their tunnel


def test_return_alone_picks_funnel_which_runs_funnel_and_never_ngrok_with_the_address_in_the_start_arguments(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        server(t)
        assert default_of(t) == 1
        t.send("")  # Return alone
        assert wait_until(lambda: funnel_runs(w), SOON), t.text
        argv = start_seen(w)[0]["argv"]
        assert flag_value(argv, "--public-url") == BASE
        assert flag_value(argv, "--public-port") == funnel_runs(w)[0]["argv"][1]
        assert ngrok_runs(w) == [], "the other tunnel was started"
        assert "reverse_proxy" not in t.text and squash(word("ASK_DOMAIN")) not in squash(t.text)
        t.asked(run_line(CODE[0], CODE[1], BASE))
        interrupt_and_finish(t)


def test_choice_2_runs_ngrok_even_though_funnel_is_ready_and_never_funnel(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        server(t)
        pick(t, "ADDR_NGROK")
        assert t.read_until(r"ngrok domain", SOON), t.text
        t.send(DOMAIN)
        assert wait_until(lambda: ngrok_runs(w), SOON), t.text
        assert flag_value(start_seen(w)[0]["argv"], "--public-url") == f"https://{DOMAIN}"
        assert funnel_runs(w) == [], "Funnel was started although ngrok was chosen"
        interrupt_and_finish(t)


# ---------------------------------------------------------------- choice 3: my own domain, through my own reverse proxy


def test_a_bad_domain_is_refused_with_its_words_and_asked_again_and_a_good_one_goes_on(tmp_path):
    with remote(tmp_path, caddy=True) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        server(t)
        pick(t, "ADDR_OWN")
        t.asked(word("ASK_DOMAIN"))
        for refused, bad in enumerate(
            ("https://intendora.example.org", "intendora.example.org/path", "two words.example.org"), 1
        ):
            t.send(bad)
            assert wait_until(lambda n=refused: squash(t.text).count(squash(word("BAD_DOMAIN"))) >= n, SOON), (
                bad,
                t.text,
            )
            assert wait_until(lambda n=refused: squash(t.text).count(squash(word("ASK_DOMAIN"))) >= n + 1, SOON), (
                f"the domain was not asked again after {bad!r}",
                t.text,
            )
        assert start_calls(w) == [] and ngrok_runs(w) == [] and funnel_runs(w) == []
        t.send(OWN)
        assert t.read_until(template_regex("PROXY_1", domain=1, port=1), SOON), t.text
        interrupt_and_finish(t)


def test_the_proxy_lines_name_the_held_port_and_the_start_child_gets_that_port_and_no_tunnel_runs(tmp_path):
    with remote(tmp_path, caddy=True) as w, held(8781) as mine:
        scene(w, ngrok_config="token")
        t = w.terminal()
        server(t)
        port = owned_domain(t)
        if mine is not None:
            assert port > 8781, "the first port was taken by another program and was still used"
        assert port >= 8781
        flat = squash(t.text)
        assert in_order(
            flat,
            word("PROXY_1", domain=OWN, port=port),
            word("PROXY_2"),
            word("PROXY_CADDY", domain=OWN, port=port),
            word("PROXY_NGINX", domain=OWN, port=port),
            word("PROXY_CERTBOT", domain=OWN),
            word("PROXY_WAIT", domain=OWN),
        )
        argv = start_seen(w)[0]["argv"]
        assert flag_value(argv, "--public-url") == f"https://{OWN}"
        assert flag_value(argv, "--public-port") == str(port)
        assert ngrok_runs(w) == [] and funnel_runs(w) == [] and serve_runs(w) == [], "a tunnel ran for an own domain"
        interrupt_and_finish(t)


def test_proxy_ok_comes_only_once_the_well_known_path_answers_200_then_the_steps_and_the_route_is_remembered(tmp_path):
    with remote(tmp_path, caddy=True) as w, standing() as stand:
        scene(w, ngrok_config="token")
        t = w.terminal(**{ADDRESS_SEAM: stand.base})
        server(t)
        port = owned_domain(t)
        assert wait_until(lambda: stand.hits, SOON), "the domain was never asked"
        assert set(stand.hits) == {"/.well-known/oauth-protected-resource/mcp"}, stand.hits
        flat = squash(t.text)
        assert squash(word("PROXY_OK")) not in flat, "PROXY_OK before the path answered"
        assert squash(run_line(CODE[0], CODE[1], f"https://{OWN}")) not in flat, (
            "the steps came before the check was over"
        )
        stand.answers = True
        t.asked(word("PROXY_OK"))
        t.asked(run_line(CODE[0], CODE[1], f"https://{OWN}"))
        saved = wait_for_connection(w, lambda d: d.get("address") == "own-domain")
        assert saved["domain"] == OWN and saved["public_port"] == port
        assert saved["place"] == "server" and saved["route"] == "public"
        interrupt_and_finish(t)


def test_after_the_slow_threshold_the_wait_explains_itself_once_and_keeps_asking(tmp_path):
    with remote(tmp_path, caddy=True) as w, standing() as stand:
        scene(w, ngrok_config="token")
        t = w.terminal(**{ADDRESS_SEAM: stand.base, SLOW_SEAM: "1"})
        server(t)
        owned_domain(t)
        t.asked(word("PROXY_SLOW"))
        assert wait_until(lambda: len(stand.hits) >= 3, SOON), "the wait stopped asking after it explained itself"
        assert squash(t.text).count(squash(word("PROXY_SLOW"))) == 1, "PROXY_SLOW was printed more than once"
        assert squash(word("PROXY_OK")) not in squash(t.text)
        interrupt_and_finish(t)


def test_before_the_slow_threshold_nothing_is_explained_the_allowed_twin_of_the_slow_line(tmp_path):
    with remote(tmp_path, caddy=True) as w, standing() as stand:
        scene(w, ngrok_config="token")
        t = w.terminal(**{ADDRESS_SEAM: stand.base})  # the default threshold, 60 s
        server(t)
        owned_domain(t)
        assert wait_until(lambda: len(stand.hits) >= 2, SOON), "the wait did not ask twice"
        assert squash(word("PROXY_SLOW")) not in squash(t.text), "explained far too early"
        interrupt_and_finish(t)


def test_return_during_the_wait_skips_the_check_says_so_and_goes_on_to_the_steps(tmp_path):
    with remote(tmp_path, caddy=True) as w, standing() as stand:
        scene(w, ngrok_config="token")
        t = w.terminal(**{ADDRESS_SEAM: stand.base})
        server(t)
        owned_domain(t)
        assert wait_until(lambda: stand.hits, SOON)
        assert squash(run_line(CODE[0], CODE[1], f"https://{OWN}")) not in squash(t.text)
        t.send("")  # Return
        t.asked(word("PROXY_SKIPPED"))
        t.asked(run_line(CODE[0], CODE[1], f"https://{OWN}"))
        assert squash(word("PROXY_OK")) not in squash(t.text), (
            "the domain never answered, yet it was reported as reaching Intendora"
        )
        interrupt_and_finish(t)


# ---------------------------------------------------------------- place 3: another computer on my network


def test_place_3_with_claude_code_and_tailscale_ready_serves_privately_asks_no_address_and_remembers_a_tailnet(
    tmp_path,
):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        network(t)
        assert wait_until(lambda: serve_runs(w), SOON), t.text
        served = serve_runs(w)[0]["argv"]
        argv = start_seen(w)[0]["argv"]
        assert served == ["serve", flag_value(argv, "--public-port")], served
        assert flag_value(argv, "--public-url") == BASE
        assert funnel_runs(w) == [] and ngrok_runs(w) == [], "a public tunnel ran for a private route"
        t.asked(run_line(CODE[0], CODE[1], BASE))
        t.asked(word("SAME_TAILNET"))
        flat = squash(t.text)
        assert squash(word("Q_ADDRESS")) not in flat and squash(word("NO_TAILNET")) not in flat
        assert not re.search(template_regex("TS_NEEDS_OPERATOR", user=1), flat), "an operator line for an operator"
        saved = wait_for_connection(w, lambda d: d.get("address") == "tailnet")
        assert saved["place"] == "network" and saved["route"] == "public"
        interrupt_and_finish(t)


@pytest.mark.parametrize("why", ["absent", "stopped"])
def test_place_3_without_a_ready_tailscale_offers_a_public_address_n_stops_with_nothing_and_y_asks_question_3(
    tmp_path, why
):
    with remote(tmp_path, tailscale=why != "absent") as w:
        scene(w, ts_state="Stopped", ngrok_config="token")
        before = snapshot(w)
        no = w.terminal()
        network(no)
        no.asked(word("NO_TAILNET"))
        no.send("n")
        assert no.finish() == 0, no.text
        assert snapshot(w) == before, "something was written although the answer was no"
        assert start_calls(w) == [] and serve_runs(w) == [] and funnel_runs(w) == [] and ngrok_runs(w) == []
        yes = w.terminal()
        network(yes)
        yes.asked(word("NO_TAILNET"))
        yes.send("y")
        assert default_of(yes) == 2
        assert marks_of(address_menu(yes)[0], "ADDR_FUNNEL") == ""
        interrupt_and_finish(yes)


def test_place_3_with_https_off_says_so_and_offers_the_public_address(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token", capmap=["funnel"], cert_domains=[])
        t = w.terminal()
        network(t)
        t.asked(word("NO_TAILNET"))
        assert in_order(t.text, word("TS_HTTPS_OFF"), word("NO_TAILNET"))
        assert serve_runs(w) == [], "serve ran although HTTPS certificates are off"
        interrupt_and_finish(t)


def test_place_3_on_linux_without_the_operator_says_so_then_offers_the_public_address_and_with_it_serves(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token", operator=False)
        t = w.terminal_as("linux", "connect")
        network(t)
        pattern = template_regex("TS_NEEDS_OPERATOR", user=1)
        assert t.read_until(pattern, SOON), t.text
        t.asked(word("NO_TAILNET"))
        flat = squash(t.text)
        assert re.search(pattern, flat).start() < flat.index(squash(word("NO_TAILNET"))), (
            "the offer came before its reason"
        )
        assert serve_runs(w) == []
        interrupt_and_finish(t)
        scene(w, ngrok_config="token", operator=True)  # the allowed twin
        twin = w.terminal_as("linux", "connect")
        network(twin)
        assert wait_until(lambda: serve_runs(w), SOON), twin.text
        assert not re.search(pattern, squash(twin.text)), "the operator line was printed for an operator"
        interrupt_and_finish(twin)


def test_place_3_with_443_of_serve_taken_says_so_in_one_plain_line_and_starts_nothing(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token", serve="busy")
        t = w.terminal()
        network(t)
        t.asked(word("TS_SERVE_BUSY"))
        interrupt_and_finish(t)  # whether it ended by itself or on Control-C, nothing may have started
        assert serve_runs(w) == [] and start_calls(w) == [] and funnel_runs(w) == [] and ngrok_runs(w) == []


def test_place_3_with_a_web_ai_asks_question_3_like_place_2_and_runs_no_private_serve(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        network(t, "APP_CHATGPT")
        items, default = address_menu(t)
        assert default == 1 and number_of(items, "ADDR_FUNNEL") == 1
        t.send("")
        assert wait_until(lambda: funnel_runs(w), SOON), t.text
        assert serve_runs(w) == [], (
            "the private route ran for a web AI, which the AI company's servers could never reach"
        )
        saved = wait_for_connection(w, lambda d: d.get("address") == "funnel")
        assert saved["place"] == "network"
        interrupt_and_finish(t)


# ---------------------------------------------------------------- the Linux operator on place 2


def test_on_linux_without_the_operator_place_2_never_defaults_to_funnel_and_names_the_line_and_with_it_funnel_is_default(
    tmp_path,
):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token", operator=False)
        t = w.terminal_as("linux", "connect")
        server(t)
        items, default = address_menu(t)
        pattern = template_regex("TS_NEEDS_OPERATOR", user=1)
        assert re.search(pattern, squash(t.text)), t.text
        assert default == 2, "Funnel stayed the default for a user who may not change Tailscale"
        assert marks_of(items, "ADDR_FUNNEL") == "", "Funnel is marked ready for a user who may not use it"
        interrupt_and_finish(t)
        scene(w, ngrok_config="token", operator=True)
        twin = w.terminal_as("linux", "connect")
        server(twin)
        assert default_of(twin) == 1
        assert not re.search(pattern, squash(twin.text))
        interrupt_and_finish(twin)


# ---------------------------------------------------------------- bounded detection


def test_a_tailscale_that_never_answers_is_given_up_on_after_5_seconds_so_question_3_appears_within_10(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token", hang=True)
        began = time.monotonic()
        t = w.terminal()
        server(t)
        items, default = address_menu(t, timeout=10)
        assert time.monotonic() - began < 10, "question 3 took 10 s or more"
        assert marks_of(items, "ADDR_FUNNEL") == "" and default == 2, "a hung Tailscale was treated as found"
        interrupt_and_finish(t)


def test_looking_is_said_on_places_2_and_3_and_not_on_place_1(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        here = w.terminal()
        go(here, "PLACE_HERE", "APP_CURSOR")
        assert here.read_until(r"Go ahead\?", SOON), here.text
        assert squash(word("LOOKING")) not in squash(here.text), "place 1 looked at a server that is not there"
        interrupt_and_finish(here)
        net = w.terminal()
        network(net)
        net.asked(word("LOOKING"))
        interrupt_and_finish(net)


# ---------------------------------------------------------------- what the person is told to run on their own computer


def test_the_line_for_claude_code_carries_the_uv_hint_and_for_claude_desktop_the_node_hint_too(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        code = w.terminal()
        server(code)
        code.send("")
        code.asked(run_line(CODE[0], CODE[1], BASE))
        assert in_order(code.text, run_line(CODE[0], CODE[1], BASE), word("UV_HINT"))
        assert squash(word("NODE_HINT")) not in squash(code.text), "Node.js is not needed for Claude Code"
        interrupt_and_finish(code)
        desk = w.terminal("connect")  # a bare `intendora` here is now the remembered start
        go(desk, "PLACE_SERVER", "APP_CLAUDE_DESKTOP_REMOTE")
        desk.send("")
        desk.asked(run_line(DESKTOP[0], DESKTOP[1], BASE))
        flat = squash(desk.text)
        after = flat[flat.index(squash(run_line(DESKTOP[0], DESKTOP[1], BASE))) :][:400]
        assert squash(word("UV_HINT")) in after and squash(word("NODE_HINT")) in after, after
        interrupt_and_finish(desk)


# ---------------------------------------------------------------- a dropped connection leaves nothing running


def test_a_hangup_stops_the_start_child_and_the_tunnel_like_a_terminate_and_leaves_no_stub_process(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        server(t)
        t.send("")
        t.asked(run_line(CODE[0], CODE[1], BASE))
        assert wait_until(lambda: funnel_runs(w) and start_calls(w), SOON)
        os.kill(t.proc.pid, signal.SIGHUP)  # what a dropped ssh gives the guide, and only the guide
        assert t.wait_for_exit(SOON), "the guide did not end on a hangup"
        assert wait_until(lambda: (w.start_folder / "start.stopped").exists(), SOON), "the start child was left running"
        assert wait_until(lambda: (w.bin / "tailscale.stopped").exists(), SOON), "the tunnel was left running"
        assert stopped(w.start_folder, "start") and stopped(w.bin, "tailscale", "funnel")
        assert tunnel_runs(w, "ngrok", "http") == []


def test_the_allowed_twin_a_terminate_stops_the_same_children_the_hangup_must_match(tmp_path):
    with remote(tmp_path) as w:
        scene(w, ngrok_config="token")
        t = w.terminal()
        server(t)
        t.send("")
        t.asked(run_line(CODE[0], CODE[1], BASE))
        assert wait_until(lambda: funnel_runs(w) and start_calls(w), SOON)
        os.kill(t.proc.pid, signal.SIGTERM)
        assert t.wait_for_exit(SOON)
        assert wait_until(lambda: (w.start_folder / "start.stopped").exists(), SOON)
        assert wait_until(lambda: (w.bin / "tailscale.stopped").exists(), SOON)
        assert wait_for_connection(w, lambda d: d.get("place") == "server")
