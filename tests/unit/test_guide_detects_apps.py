"""Slice 2 (plan section 1, "What is detected, silently"): what the guide finds on the computer, and the order of the list of AIs.

In-process, with a throwaway HOME and a PATH that holds only the programs a test makes (no real `claude`, `cursor` ... is ever looked at). The
platform is set with `monkeypatch` so macOS and Linux are both pinned on whatever machine runs the suite.

The names the tests expect (the contract, since the plan names the module and not its functions); all are in `intendora.guide`:
    detect()            -> dict with a bool for each of "claude-code", "claude-desktop", "cursor", "vscode", "gemini-cli", "chatgpt", plus
                           "npx" (the absolute path `shutil.which` found, or None) and "remote_shell" (True when SSH_CONNECTION or SSH_TTY is set);
                           it reads the environment each time it is called (no cache)
    default_place()     -> "server" when a remote shell is detected, else "here"
    app_menu(place)     -> [(key, found), ...] in the order the list is shown; place is "here", "server" or "network"; keys on place "here":
                           chatgpt, claude-web, claude-desktop, claude-code, cursor, vscode, gemini-cli, other-web, none
    remote_route(...)   -> a function slice 4a fills in; here it only has to exist (slice 2 calls it for a remote choice)
Every refusal sits next to the allowed case that proves it is not a refusal of everything.
"""

import pathlib
import sys

import pytest

APPS = ["claude-code", "claude-desktop", "cursor", "vscode", "gemini-cli", "chatgpt"]
HERE_BASE = [
    "chatgpt",
    "claude-web",
    "claude-desktop",
    "claude-code",
    "cursor",
    "vscode",
    "gemini-cli",
    "other-web",
    "none",
]
MAC, LINUX = "darwin", "linux"
SUPPORT = {"darwin": "Library/Application Support", "linux": ".config"}


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A computer with nothing on it: HOME and PATH are empty folders and no remote shell."""
    home, bin_folder = tmp_path / "home", tmp_path / "bin"
    home.mkdir()
    bin_folder.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", str(bin_folder))
    for name in ("SSH_CONNECTION", "SSH_TTY", "WSL_DISTRO_NAME", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.delenv(name, raising=False)

    class Machine:
        pass

    m = Machine()
    m.home, m.bin = home, bin_folder
    m.platform = lambda name: monkeypatch.setattr(sys, "platform", name)
    m.setenv = monkeypatch.setenv

    def program(name):
        path = bin_folder / name
        path.write_text("#!/bin/sh\nexit 0\n")
        path.chmod(0o755)
        return path

    def folder(*parts):
        path = home.joinpath(*parts)
        path.mkdir(parents=True)
        return path

    m.program, m.folder = program, folder
    m.platform(LINUX)
    return m


def found():
    from intendora import guide

    return guide.detect()


def only(found_map, app):
    """The apps found other than `app`: what a test that made one sign asserts to be empty."""
    return [a for a in APPS if a != app and found_map[a]]


@pytest.mark.usefixtures("machine")
def test_nothing_on_the_computer_finds_nothing():
    got = found()
    assert [a for a in APPS if got[a]] == []
    assert got["npx"] is None and got["remote_shell"] is False


@pytest.mark.parametrize("platform", [MAC, LINUX])
@pytest.mark.parametrize(
    "app, how",
    [
        ("claude-code", ("program", "claude")),
        ("claude-code", ("file", ".claude.json")),
        ("cursor", ("program", "cursor")),
        ("cursor", ("folder", ".cursor")),
        ("vscode", ("program", "code")),
        ("gemini-cli", ("program", "gemini")),
        ("gemini-cli", ("folder", ".gemini")),
    ],
)
def test_an_app_is_found_by_its_program_or_its_own_folder_and_by_nothing_else(machine, platform, app, how):
    machine.platform(platform)
    assert found()[app] is False  # not found before the sign exists
    kind, name = how
    if kind == "program":
        machine.program(name)
    elif kind == "folder":
        machine.folder(name)
    else:
        (machine.home / name).write_text("{}")
    got = found()
    assert got[app] is True
    assert only(got, app) == [], f"{only(got, app)} were found because of {name}"


@pytest.mark.parametrize("platform", [MAC, LINUX])
def test_claude_desktop_is_found_by_its_config_folder_of_the_platform_and_vscode_by_its_own(machine, platform):
    machine.platform(platform)
    assert found()["claude-desktop"] is False and found()["vscode"] is False
    machine.folder(*(SUPPORT[platform] + "/Claude").split("/"))
    got = found()
    assert got["claude-desktop"] is True and got["vscode"] is False
    machine.folder(*(SUPPORT[platform] + "/Code").split("/"))
    assert found()["vscode"] is True


def test_the_other_platforms_folder_does_not_count_for_claude_desktop(machine):
    machine.platform(LINUX)
    machine.folder("Library", "Application Support", "Claude")  # a macOS folder on Linux
    assert found()["claude-desktop"] is False
    machine.platform(MAC)
    assert found()["claude-desktop"] is True  # allowed twin: the same folder where it belongs


def test_chatgpt_is_found_only_on_macos_by_its_own_folder(machine):
    machine.folder("Library", "Application Support", "com.openai.chat")
    machine.platform(MAC)
    assert found()["chatgpt"] is True
    machine.platform(LINUX)
    assert found()["chatgpt"] is False, "the macOS folder was taken for ChatGPT on Linux"


def test_npx_is_the_absolute_path_that_was_found_or_none(machine):
    assert found()["npx"] is None
    program = machine.program("npx")
    got = found()["npx"]
    assert got == str(program) and pathlib.Path(got).is_absolute()


@pytest.mark.parametrize("variable", ["SSH_CONNECTION", "SSH_TTY"])
def test_a_remote_shell_is_either_ssh_variable_and_makes_place_2_the_default(machine, variable):
    from intendora import guide

    assert guide.default_place() == "here" and found()["remote_shell"] is False
    machine.setenv(variable, "203.0.113.7 51234 198.51.100.2 22" if variable == "SSH_CONNECTION" else "/dev/pts/3")
    assert found()["remote_shell"] is True
    assert guide.default_place() == "server"


@pytest.mark.usefixtures("machine")
def test_with_nothing_found_the_list_is_the_base_order_with_chatgpt_first_and_no_mark():
    from intendora import guide

    menu = guide.app_menu("here")
    assert [k for k, _ in menu] == HERE_BASE
    assert [f for _, f in menu] == [False] * len(HERE_BASE)


def test_found_apps_move_to_the_top_in_their_base_order_and_the_others_keep_theirs(machine):
    from intendora import guide

    machine.program("claude")
    machine.folder(".cursor")
    menu = guide.app_menu("here")
    assert [k for k, _ in menu] == [
        "claude-code",
        "cursor",
        "chatgpt",
        "claude-web",
        "claude-desktop",
        "vscode",
        "gemini-cli",
        "other-web",
        "none",
    ]
    assert [f for _, f in menu] == [True, True] + [False] * 7


@pytest.mark.parametrize("place", ["server", "network"])
def test_the_list_for_a_server_or_another_computer_has_seven_choices_chatgpt_first_and_no_found_mark(machine, place):
    from intendora import guide

    machine.program("claude")
    machine.folder(".cursor")  # apps on this computer; the list for another computer does not mark them
    menu = guide.app_menu(place)
    assert len(menu) == 7 and menu[0][0] == "chatgpt"
    assert [f for _, f in menu] == [False] * 7


def test_the_remote_route_exists_for_slice_4a_to_fill_in():
    from intendora import guide

    assert callable(guide.remote_route)
