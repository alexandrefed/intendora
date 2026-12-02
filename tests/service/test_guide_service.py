"""Slice 4b (plan sections 1b, 8, 10): after "Connected" on places 2 and 3, question 4 keeps Intendora running as a service; `service --remove` takes it away.

Every check runs the real command in a child process (a pseudo-terminal for the guide, a pipe for `service --remove`) in a throwaway HOME and
INTENDORA_HOME, with a PATH that is only the stub folder: the real `systemctl`, `loginctl`, `launchctl` and `uv` are never reached and nothing
is written under the real ~/.config/systemd or ~/Library/LaunchAgents (support_service.py holds the stubs and the hard rule). Each refusal sits
next to the allowed case that proves it is not a refusal of everything.

What each test needs from earlier slices, so that a red test is read for the right reason:
  - slice 1: the module `intendora.guide_words` (every `word(...)`), and `connect` doing the work;
  - slice 2: the guide on a terminal, the questions Q_PLACE and Q_APP, `connection.json`, the "What Intendora changed" block;
  - slice 4a: place 2 and 3, Q_ADDRESS (Tailscale Funnel as an answer), the fake start with `--public-url`, the remote page line;
  - slice 4b alone: everything after "Connected" (Q_SERVICE and what it does), `intendora service --remove`, and `intendora.service`.
`reach_connected` (support_service.py) is the one place that walks 4a's route; the tests below start where 4b starts.

Contracts chosen where the plan is silent (the builder reads them here):
  - the platform is read from `sys.platform` when the code runs (see support_service.py: `terminal_on`);
  - the data folder in the unit and the plist is `INTENDORA_HOME` as the guide's own environment had it (the world always sets it);
  - the program is installed for good (`uv tool install --upgrade intendora==<version>`) BEFORE the foreground run is stopped, so a failed
    install leaves the run going, "as on a No"; the foreground run is stopped before `enable --now`, so the service does not meet its own port busy;
  - the guide ends with exit 0 after a working service, exit 2 when the service did not answer in time, and the unit is then left for the person to read;
  - `connection.json` gets `"service": "systemd"` or `"launchd"` after a working service and `"none"` (or no key) otherwise;
  - `loginctl show-user <user> -p Linger` is read before `enable-linger` is run, and `enable-linger` is never run when Linger is already yes;
  - the wait for /api/health lasts INTENDORA_SERVICE_HEALTH_WAIT seconds (default 20) and is the only new environment variable;
  - `service --remove` leaves every file of the data folder byte for byte as it was, except that `connection.json` has its "service" field
    set to "none" and nothing else changed (the orchestrator's ruling A);
  - `service --remove` with nothing installed prints SERVICE_NONE, exits 0 and calls no disable or bootout;
  - `enable --now` failing prints SERVICE_FAILED, exits 2, leaves the unit on disk and does not start the foreground run again;
  - no `intendora` on PATH and not run from uv's cache prints SERVICE_NO_PROGRAM, writes nothing and leaves the run open;
  - on Windows question 4 is not asked and SERVICE_WINDOWS is the whole answer.
"""

import json
import os
import plistlib

import pytest
from support_guide import in_order, squash, word
from support_guide_first_run import (
    SSH_VALUE,
    choose,
    connection_file,
    read_connection,
    wait_for_connection,
    wait_for_menu,
    write_connection,
)
from support_service import (
    CONNECTED,
    DESCRIPTION,
    USER,
    argvs,
    assert_not_said,
    assert_says,
    called,
    chunks,
    foreign_unit,
    mutating,
    our_unit,
    reach_connected,
    says,
    service_world,
    stopped_foreground,
    tree_bytes,
    uid,
    unit_value,
    wait_for_call,
)

ENABLE = ["--user", "enable", "--now", "intendora"]
RELOAD = ["--user", "daemon-reload"]
DISABLE = ["--user", "disable", "--now", "intendora"]
SHORT_HEALTH = {"INTENDORA_SERVICE_HEALTH_WAIT": "2"}


def say_yes(t):
    t.asked(word("Q_SERVICE"))
    t.send("")  # Return alone is the capital Y of [Y/n]


def say_no(t):
    t.asked(word("Q_SERVICE"))
    t.send("n")


def version():
    from intendora import __version__

    return __version__


# ---------------------------------------------------------------- Linux: the question, the unit, the order of the calls


def test_yes_writes_the_unit_then_reloads_then_enables_and_nothing_is_run_with_sudo(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 0, t.text
        assert w.unit_path.is_file()
        sysd = mutating(w, "systemctl")
        assert argvs(sysd) == [RELOAD, ENABLE], "anything else changed, or the order is not reload then enable"
        assert sysd[0]["unit_exists"] is True, "daemon-reload ran before the unit file was there"
        # written with a temporary file and os.replace: no temporary file is left beside it
        assert sorted(p.name for p in w.unit_path.parent.iterdir()) == ["intendora.service"]
        assert w.calls("sudo") == []


def test_the_unit_it_writes_runs_the_remembered_start_of_the_program_found_on_the_path_with_the_data_folder(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 0, t.text
        text = w.unit_path.read_text()
        assert unit_value(text, "Service", "ExecStart") == f"{w.program} start --remembered"
        assert unit_value(text, "Service", "Environment") == f"INTENDORA_HOME={w.data}"
        assert unit_value(text, "Unit", "Description") == DESCRIPTION
        assert called(w, "uv", "tool") == [], "the program was not run from uv's cache: nothing is installed"


def test_run_from_the_uv_cache_it_installs_the_program_for_good_and_the_unit_runs_that_one(tmp_path):
    with service_world(tmp_path) as w:
        w.run_from_uv_cache()
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 0, t.text
        installs = called(w, "uv", "tool", "install")
        assert argvs(installs) == [["tool", "install", "--upgrade", f"intendora=={version()}"]]
        kept = w.home / ".local" / "bin" / "intendora"
        assert os.access(kept, os.X_OK), "the program that uv installed is not where the unit will look"
        assert unit_value(w.unit_path.read_text(), "Service", "ExecStart") == f"{kept} start --remembered"


def test_a_program_that_cannot_be_installed_prints_the_reason_installs_nothing_and_leaves_the_run_going(tmp_path):
    reason = "error: No solution found when resolving intendora==9.9.9 (it is not on PyPI)"
    with service_world(
        tmp_path, uv_install_exit=1, uv_install_stderr=reason + "\nsecond line that is not the reason"
    ) as w:
        w.run_from_uv_cache()
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        t.asked(reason)  # the first line of what uv said: the person sees why
        assert_says(t.text, "SERVICE_INSTALL_FAILED", reason=reason)
        assert "second line that is not the reason" not in t.text
        assert not w.unit_path.exists()
        assert mutating(w, "systemctl") == []
        assert t.proc.poll() is None, "the guide ended: the run should go on, as on a No"
        assert not stopped_foreground(w), "the run was stopped before the install was known to work"
        assert w.calls("sudo") == []
        t.interrupt()


def test_the_foreground_run_is_stopped_cleanly_before_the_unit_is_enabled(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 0, t.text
        enable = called(w, "systemctl", "enable")[0]
        assert enable["foreground_stopped"] is True, "enable --now ran while the foreground run still held the port"
        assert (w.start_folder / "start.stopped").read_text() == "stopped"  # it got SIGTERM, it was not killed


def test_the_service_is_said_to_run_only_once_it_answers_health(tmp_path):
    with service_world(tmp_path, health="gated") as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        wait_for_call(w, "systemctl", "enable")
        assert_not_said(t.text, "SERVICE_DONE_LINUX")  # nothing answers yet
        w.open_health_gate()
        t.asked(word("SERVICE_DONE_LINUX"))
        assert t.finish() == 0, t.text


def test_a_service_that_never_answers_says_so_with_the_log_command_exits_2_and_leaves_the_unit_to_read(tmp_path):
    with service_world(tmp_path, health="never") as w:
        t = w.terminal_on("linux", **SHORT_HEALTH)
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 2, t.text
        assert_says(t.text, "SERVICE_FAILED")
        assert "journalctl --user -u intendora" in t.text
        assert_not_said(t.text, "SERVICE_DONE_LINUX")
        assert w.unit_path.is_file(), "the unit was removed: the person has nothing to read"
        assert called(w, "systemctl", "disable") == []
        assert stopped_foreground(w), "SERVICE_FAILED says Intendora is not running now"


def test_the_screen_says_where_the_codes_appear_and_how_to_stop_and_remove_after_the_page_line(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 0, t.text
        assert in_order(
            t.text,
            CONNECTED,
            chunks("PAGE_REMOTE")[0],
            word("Q_SERVICE"),
            word("SERVICE_DONE_LINUX"),
            word("SERVICE_HOWTO_LINUX"),
        )


@pytest.mark.parametrize(
    "linger, refused, enable_calls, says_refused",
    [("no", 1, 1, True), ("no", 0, 1, False), ("yes", 0, 0, False)],
    ids=["linger no and refused", "linger no and allowed", "linger already yes"],
)
def test_linger_is_read_enabled_only_when_off_and_a_refusal_names_what_the_administrator_runs(
    tmp_path, linger, refused, enable_calls, says_refused
):
    with service_world(tmp_path, linger=linger, enable_linger_exit=refused) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 0, t.text  # a refused linger is advice, not a failure
        assert w.calls("loginctl")[0]["argv"][0] == "show-user" and USER in w.calls("loginctl")[0]["argv"]
        assert len(called(w, "loginctl", "enable-linger")) == enable_calls
        assert says(t.text, "LINGER_REFUSED", user=USER) is says_refused
        assert_says(t.text, "SERVICE_DONE_LINUX")


def test_a_yes_is_remembered_as_a_systemd_service(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 0, t.text
        doc = wait_for_connection(w, lambda d: d.get("service") == "systemd")
        assert doc["apps"] == ["chatgpt"] and doc["pending"] == []


def test_the_changed_block_names_the_unit_with_its_undo_after_a_yes(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 0, t.text
        assert in_order(t.text, word("Q_SERVICE"), word("CHANGED_HEAD"), word("CHANGED_SERVICE", path=str(w.unit_path)))


# ---------------------------------------------------------------- Linux: the answers that install nothing


def test_no_installs_nothing_says_so_and_the_run_goes_on_with_the_terminal(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        say_no(t)
        t.asked(word("SERVICE_NO"))
        t.asked(word("CHANGED_HEAD"))
        assert not w.unit_path.exists() and not w.unit_path.parent.exists()
        assert mutating(w, "systemctl") == [] and mutating(w, "loginctl") == []
        assert t.proc.poll() is None and not stopped_foreground(w), "the run should stay open while the terminal is"
        assert_not_said(t.text, "CHANGED_SERVICE")
        assert squash(word("CHANGED_CONNECTION", path=str(connection_file(w)))) in squash(
            t.text
        )  # the block itself is still printed
        assert read_connection(w).get("service", "none") == "none"
        t.interrupt()


@pytest.mark.parametrize("systemctl_found", [True, False], ids=["systemctl fails", "no systemctl at all"])
def test_without_a_user_service_manager_the_question_is_replaced_by_a_line_naming_the_user(tmp_path, systemctl_found):
    with service_world(tmp_path, systemctl=systemctl_found, sysd_env=1) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        t.asked(word("SERVICE_SKIPPED", user=USER))
        assert_not_said(t.text, "Q_SERVICE")
        assert not w.unit_path.exists()
        assert mutating(w, "systemctl") == [] and mutating(w, "loginctl") == []
        assert t.proc.poll() is None and not stopped_foreground(w), "Intendora runs while this terminal is open"
        assert read_connection(w).get("service", "none") == "none"
        t.interrupt()


def test_place_three_with_a_web_ai_asks_the_same_question_as_place_two(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("linux")
        reach_connected(t, place="PLACE_NETWORK")
        say_no(t)
        t.asked(word("SERVICE_NO"))
        assert_not_said(t.text, "SERVICE_SKIPPED")
        t.interrupt()


def test_this_computer_is_not_asked_and_no_service_command_is_even_run(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("linux")
        t.asked(word("G_INTRO"))
        choose(t, "Q_PLACE", "PLACE_HERE")
        choose(t, "Q_APP", "APP_CHATGPT")
        t.asked(word("AFTER_CHATGPT"))
        assert_not_said(t.text, "Q_SERVICE")
        assert_not_said(t.text, "SERVICE_SKIPPED")
        assert w.calls("systemctl") == [] and w.calls("loginctl") == [] and w.calls("launchctl") == []
        assert not w.unit_path.exists()
        t.interrupt()


def test_the_places_over_ssh_ask_it_too(tmp_path):
    # the default place under ssh is the server: Return at the first question is enough
    with service_world(tmp_path) as w:
        t = w.terminal_on("linux", SSH_CONNECTION=SSH_VALUE)
        t.asked(word("G_INTRO"))
        t.send("")
        choose(t, "Q_APP", "APP_CHATGPT")
        wait_for_menu(t, "Q_ADDRESS")
        t.send("")  # the default address: Funnel, which is ready
        t.asked(CONNECTED)
        say_no(t)
        t.asked(word("SERVICE_NO"))
        t.interrupt()


# ---------------------------------------------------------------- macOS


def test_on_a_mac_yes_writes_the_launch_agent_bootstraps_it_and_never_touches_systemd(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("darwin")
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 0, t.text
        doc = plistlib.loads(w.plist_path.read_bytes())
        assert doc["Label"] == "org.intendora"
        assert doc["ProgramArguments"] == [str(w.program), "start", "--remembered"]
        assert doc["StandardOutPath"] == str(w.data / "intendora.log")
        assert doc["EnvironmentVariables"] == {"INTENDORA_HOME": str(w.data)}  # the world sets INTENDORA_HOME
        boot = called(w, "launchctl", "bootstrap")
        assert [c["argv"] for c in boot] == [["bootstrap", f"gui/{uid()}", str(w.plist_path)]]
        assert boot[0]["plist_exists"] is True, "bootstrap ran before the plist was written"
        assert w.calls("systemctl") == [] and w.calls("loginctl") == []
        assert w.calls("sudo") == []


def test_on_a_mac_the_screen_says_it_starts_at_login_and_where_the_log_is(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("darwin")
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 0, t.text
        assert in_order(
            t.text,
            word("Q_SERVICE"),
            word("SERVICE_DONE_MAC"),
            word("SERVICE_LOG_MAC", log=str(w.data / "intendora.log")),
        )
        assert_not_said(t.text, "SERVICE_DONE_LINUX")
        assert says(t.text, "CHANGED_SERVICE", path=str(w.plist_path))
        assert wait_for_connection(w, lambda d: d.get("service") == "launchd")


def test_on_a_mac_no_writes_no_plist_and_runs_no_launchctl(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("darwin")
        reach_connected(t)
        say_no(t)
        t.asked(word("SERVICE_NO"))
        assert not w.plist_path.exists() and w.calls("launchctl") == []
        assert t.proc.poll() is None
        t.interrupt()


# ---------------------------------------------------------------- Windows (owner's call 9: not offered yet)


def test_on_windows_the_question_is_not_asked_and_one_line_says_a_service_is_not_offered_yet(tmp_path):
    with service_world(tmp_path) as w:
        t = w.terminal_on("win32")
        reach_connected(t)
        t.asked(word("SERVICE_WINDOWS"))
        assert_not_said(t.text, "Q_SERVICE")
        assert w.calls("systemctl") == [] and w.calls("launchctl") == []
        assert not w.unit_path.exists() and not w.plist_path.exists()
        t.interrupt()


# ---------------------------------------------------------------- the remembered start meets its own service


@pytest.mark.parametrize("service_field", ["systemd", "none"])
def test_a_terminal_run_while_the_service_runs_says_so_with_the_log_command_and_starts_nothing(tmp_path, service_field):
    with service_world(tmp_path) as w:
        running = w.service()
        write_connection(w, place="server", route="public", apps=["chatgpt"], port=running, service=service_field)
        t = w.terminal_on("linux")
        assert t.finish() == 0, t.text
        assert "Page: http" not in t.text, "a second Intendora was started"
        if service_field == "systemd":
            assert_says(t.text, "ALREADY_SERVICE")
            assert str(running) in t.text and "journalctl --user -u intendora" in t.text
            assert not says(
                t.text, "ALREADY_RUNNING_PLAIN", port=running
            )  # the filled text: the fixed pieces are shared with ALREADY_SERVICE
        else:  # the twin: the same file without a service is the plain sentence of slice 2
            assert says(t.text, "ALREADY_RUNNING_PLAIN", port=running)
            assert_not_said(t.text, "ALREADY_SERVICE")


# ---------------------------------------------------------------- intendora service --remove


def data_folder_with_a_store(w):
    (w.data / "store.db").write_bytes(b"the grid of the person")
    (w.data / "intendora.log").write_text("Sign-in code for ChatGPT: K7QM-3XRD\n")
    write_connection(w, place="server", route="public", apps=["chatgpt"], service="systemd")


def assert_data_untouched(w, before):
    after = tree_bytes(w.data)
    assert set(after) == set(before), f"a file of the data folder was added or deleted: {set(after) ^ set(before)}"
    mine = str(w.data / "connection.json")
    for path, content in before.items():
        if path != mine:
            assert after[path] == content, f"{path} was changed"
    # connection.json differs from before only in its "service" field, which is now "none"
    assert json.loads(after[mine]) == {**json.loads(before[mine]), "service": "none"}


def write_unit(w, text):
    w.unit_path.parent.mkdir(parents=True)
    w.unit_path.write_text(text)


def test_remove_disables_the_unit_deletes_the_file_and_says_the_data_is_untouched(tmp_path):
    with service_world(tmp_path) as w:
        write_unit(w, our_unit(w.program, w.data))
        data_folder_with_a_store(w)
        before = tree_bytes(w.data)
        out = w.plain_on("linux", "service", "--remove")
        assert out.returncode == 0, out.stdout + out.stderr
        disable = called(w, "systemctl", "disable")
        assert [c["argv"] for c in disable] == [DISABLE]
        assert disable[0]["unit_exists"] is True, "the unit was deleted before systemd was told to disable it"
        assert not w.unit_path.exists()
        assert_data_untouched(w, before)
        assert says(out.stdout, "SERVICE_REMOVED", folder=str(w.data))
        assert w.calls("sudo") == []


def test_remove_leaves_a_unit_that_is_not_ours_alone_and_says_whose_file_it_is(tmp_path):
    with service_world(tmp_path) as w:
        write_unit(w, foreign_unit(w.program))
        before = w.unit_path.read_bytes()
        out = w.plain_on("linux", "service", "--remove")
        assert "usage:" not in out.stderr, out.stderr
        assert w.unit_path.read_bytes() == before, "a unit that Intendora did not write was deleted or changed"
        assert called(w, "systemctl", "disable") == []
        assert says(out.stdout, "SERVICE_NOT_OURS", path=str(w.unit_path))
        assert not says(out.stdout, "SERVICE_REMOVED", folder=str(w.data))


def test_remove_on_a_mac_boots_the_agent_out_deletes_the_plist_and_keeps_the_data(tmp_path):
    with service_world(tmp_path) as w:
        w.plist_path.parent.mkdir(parents=True)
        w.plist_path.write_bytes(
            plistlib.dumps({"Label": "org.intendora", "ProgramArguments": [str(w.program), "start", "--remembered"]})
        )
        data_folder_with_a_store(w)
        before = tree_bytes(w.data)
        out = w.plain_on("darwin", "service", "--remove")
        assert out.returncode == 0, out.stdout + out.stderr
        out_calls = called(w, "launchctl", "bootout")
        assert len(out_calls) == 1 and out_calls[0]["argv"][1].startswith(f"gui/{uid()}"), w.calls("launchctl")
        assert out_calls[0]["plist_exists"] is True
        assert not w.plist_path.exists()
        assert_data_untouched(w, before)
        assert w.calls("systemctl") == []
        assert says(out.stdout, "SERVICE_REMOVED", folder=str(w.data))


def test_remove_on_a_mac_leaves_a_plist_with_another_label_alone(tmp_path):
    with service_world(tmp_path) as w:
        w.plist_path.parent.mkdir(parents=True)
        other = plistlib.dumps({"Label": "com.someone.else", "ProgramArguments": ["/usr/bin/true"]})
        w.plist_path.write_bytes(other)
        out = w.plain_on("darwin", "service", "--remove")
        assert "usage:" not in out.stderr, out.stderr
        assert w.plist_path.read_bytes() == other
        assert called(w, "launchctl", "bootout") == []
        assert says(out.stdout, "SERVICE_NOT_OURS", path=str(w.plist_path))


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_remove_with_nothing_installed_says_so_exits_0_and_calls_nothing(tmp_path, platform):
    with service_world(tmp_path) as w:
        out = w.plain_on(platform, "service", "--remove")
        assert "usage:" not in out.stderr, out.stderr
        assert out.returncode == 0, out.stdout + out.stderr
        assert called(w, "systemctl", "disable") == [] and called(w, "launchctl", "bootout") == []
        assert not w.unit_path.exists() and not w.plist_path.exists()
        assert says(out.stdout, "SERVICE_NONE")
        assert not says(out.stdout, "SERVICE_REMOVED", folder=str(w.data))


def test_an_enable_that_fails_says_service_failed_exits_2_keeps_the_unit_and_does_not_start_the_run_again(tmp_path):
    with service_world(tmp_path, enable_exit=1) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        assert t.finish() == 2, t.text
        assert w.unit_path.is_file()
        assert argvs(mutating(w, "systemctl")) == [RELOAD, ENABLE]
        assert called(w, "systemctl", "disable") == []
        starts = [c for c in (w.start_folder / "start.calls").read_text().splitlines() if c.strip()]
        assert len(starts) == 1, "the foreground run was started again by itself"
        assert stopped_foreground(w)
        assert_says(t.text, "SERVICE_FAILED")
        assert_not_said(t.text, "SERVICE_DONE_LINUX")


def test_no_program_on_the_path_and_not_run_from_the_uv_cache_says_so_writes_nothing_and_leaves_the_run_open(tmp_path):
    with service_world(tmp_path, program=False) as w:
        t = w.terminal_on("linux")
        reach_connected(t)
        say_yes(t)
        t.asked(word("SERVICE_NO_PROGRAM"))
        assert not w.unit_path.exists()
        assert mutating(w, "systemctl") == [] and mutating(w, "loginctl") == []
        assert called(w, "uv", "tool") == []
        assert t.proc.poll() is None and not stopped_foreground(w)
        t.interrupt()
