"""Slice 1 (guided first run, plan section 3): how Intendora adds itself to another program's JSON config without harming it.

The module is `intendora.appconfig`. The plan names the behaviour, not the functions, so this file fixes the names the builder implements:

    claude_desktop_path() -> pathlib.Path
        Claude Desktop's own file for the platform in `sys.platform` (read when called):
        darwin  ~/Library/Application Support/Claude/claude_desktop_config.json
        win32   %APPDATA%/Claude/claude_desktop_config.json
        else    ~/.config/Claude/claude_desktop_config.json
    plan(path, snippet, now=None) -> object with .exists (bool), .replaces (bool: an `intendora` entry is already there), .backup
        (pathlib.Path of `<file>.before-intendora-<YYYYmmddTHHMMSSZ>` when the file exists, else None). `snippet` is the document
        `_app_snippet` builds: {"mcpServers": {"intendora": {...}}}. Writes nothing. `now` is a timezone-aware datetime (UTC) for the stamp.
        Raises NotPlainJson when the file is not plain JSON or its top level, or the servers key, is not an object.
    write(path, snippet, now=None) -> the same object, describing what was done: backs the file up first (only when it existed),
        sets only `snippet[key]["intendora"]` under the servers key (an existing one is replaced), writes a temporary file in the
        same folder and `os.replace`s it, keeps the file's mode (a new file is 0600: it holds a token), two-space indent, final newline.
        Raises NotPlainJson before touching anything.
        A `path` that is a symlink is resolved first: the file is read and written at its target, the link stays a link, and the backup
        and the temporary file sit beside the target.
    claude_desktop_place(proc_version="/proc/version") -> "mac" | "windows" | "wsl" | "linux"
        read from sys.platform; on linux, "wsl" when the file `proc_version` names Microsoft (any case) or WSL_DISTRO_NAME is set.
        "windows" and "wsl" are the places where Intendora prints Claude Desktop's block and writes nothing.
    NotPlainJson   (a ValueError)

Each refusal sits next to the allowed case that proves the refusal is not a refusal of everything (coding standards 4.7).
"""

import datetime
import json
import os
import stat

import pytest

NOW = datetime.datetime(2026, 12, 1, 9, 5, 7, tzinfo=datetime.UTC)
STAMP = "20261201T090507Z"
ENTRY = {"command": "npx", "args": ["-y", "mcp-remote", "http://127.0.0.1:8771/mcp", "--allow-http"]}
SNIPPET = {"mcpServers": {"intendora": ENTRY}}
OTHERS = {
    "theme": "dark",
    "mcpServers": {
        "files": {"command": "uvx", "args": ["files-server"]},
        "notes": {"command": "node", "args": ["notes.js"], "env": {"A": "1"}},
    },
}


def appconfig():
    import importlib

    return importlib.import_module("intendora.appconfig")


def write_json(path, doc, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n")
    if mode is not None:
        path.chmod(mode)


def names(folder):
    return sorted(p.name for p in folder.iterdir())


# ---------------------------------------------------------------- the path of Claude Desktop's own file


@pytest.mark.parametrize(
    ("platform", "parts"),
    [
        ("darwin", ["home", "Library", "Application Support", "Claude", "claude_desktop_config.json"]),
        ("win32", ["roaming", "Claude", "claude_desktop_config.json"]),
        ("linux", ["home", ".config", "Claude", "claude_desktop_config.json"]),
    ],
)
def test_claude_desktops_file_is_where_that_platform_keeps_it(monkeypatch, tmp_path, platform, parts):
    monkeypatch.setattr("sys.platform", platform)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    assert appconfig().claude_desktop_path() == tmp_path.joinpath(*parts)


# ---------------------------------------------------------------- a missing file, and the allowed twin: a file that is there


def test_a_missing_file_and_its_folder_are_created_holding_only_our_entry_and_no_backup(tmp_path):
    path = tmp_path / "deep" / "er" / "mcp.json"
    made = appconfig().write(path, SNIPPET, now=NOW)
    assert json.loads(path.read_text()) == SNIPPET
    assert made.backup is None and made.exists is False and made.replaces is False
    assert names(path.parent) == ["mcp.json"]  # no backup, no temporary file
    assert stat.S_IMODE(path.stat().st_mode) == 0o600  # it will hold a token


def test_plan_says_what_would_happen_and_writes_nothing(tmp_path):
    path = tmp_path / "mcp.json"
    write_json(path, OTHERS)
    before = path.read_bytes()
    plan = appconfig().plan(path, SNIPPET, now=NOW)
    assert plan.exists is True and plan.replaces is False
    assert plan.backup == tmp_path / f"mcp.json.before-intendora-{STAMP}"
    assert path.read_bytes() == before and names(tmp_path) == ["mcp.json"]
    assert appconfig().plan(tmp_path / "none.json", SNIPPET, now=NOW).exists is False


# ---------------------------------------------------------------- merge: only our key is set


def test_two_other_servers_and_another_top_level_key_are_kept_equal(tmp_path):
    path = tmp_path / "mcp.json"
    write_json(path, OTHERS)
    appconfig().write(path, SNIPPET, now=NOW)
    after = json.loads(path.read_text())
    assert after["theme"] == "dark"
    assert after["mcpServers"]["files"] == OTHERS["mcpServers"]["files"]
    assert after["mcpServers"]["notes"] == OTHERS["mcpServers"]["notes"]
    assert after["mcpServers"]["intendora"] == ENTRY
    assert len(after["mcpServers"]) == 3 and len(after) == 2


def test_an_existing_intendora_entry_is_replaced_and_the_others_are_kept(tmp_path):
    path = tmp_path / "mcp.json"
    stale = {"command": "npx", "args": ["old-token-here"]}
    write_json(path, {**OTHERS, "mcpServers": {"intendora": stale, **OTHERS["mcpServers"]}})
    assert appconfig().plan(path, SNIPPET, now=NOW).replaces is True
    made = appconfig().write(path, SNIPPET, now=NOW)
    assert made.replaces is True
    after = json.loads(path.read_text())
    assert after["mcpServers"]["intendora"] == ENTRY
    assert "old-token-here" not in path.read_text()
    assert after["mcpServers"]["files"] == OTHERS["mcpServers"]["files"] and len(after["mcpServers"]) == 3


def test_a_file_with_an_empty_servers_object_or_no_servers_key_is_fine(tmp_path):
    # the allowed twins of the refusals below: valid JSON of another shape is not refused
    for doc in ({"mcpServers": {}}, {"theme": "dark"}, {}):
        path = tmp_path / f"{len(doc)}-{'mcpServers' in doc}.json"
        write_json(path, doc)
        appconfig().write(path, SNIPPET, now=NOW)
        assert json.loads(path.read_text())["mcpServers"] == {"intendora": ENTRY}
        assert {k: v for k, v in json.loads(path.read_text()).items() if k != "mcpServers"} == {
            k: v for k, v in doc.items() if k != "mcpServers"
        }


def test_the_file_is_written_with_two_spaces_a_final_newline_and_the_existing_order(tmp_path):
    path = tmp_path / "mcp.json"
    write_json(path, OTHERS)
    appconfig().write(path, SNIPPET, now=NOW)
    expected = {"theme": "dark", "mcpServers": {**OTHERS["mcpServers"], "intendora": ENTRY}}
    assert path.read_text() == json.dumps(expected, indent=2) + "\n"


# ---------------------------------------------------------------- the backup


def test_a_backup_is_made_first_named_with_the_utc_stamp_and_equal_to_the_original_bytes(tmp_path):
    path = tmp_path / "mcp.json"
    write_json(path, OTHERS)
    original = path.read_bytes()
    made = appconfig().write(path, SNIPPET, now=NOW)
    backup = tmp_path / f"mcp.json.before-intendora-{STAMP}"
    assert made.backup == backup
    assert backup.read_bytes() == original
    assert path.read_bytes() != original  # the backup is not the file
    assert names(tmp_path) == sorted(["mcp.json", backup.name])  # and no temporary file is left


def test_the_stamp_defaults_to_the_current_utc_time_in_that_format(tmp_path):
    import re

    path = tmp_path / "mcp.json"
    write_json(path, OTHERS)
    made = appconfig().write(path, SNIPPET)
    assert re.fullmatch(r"mcp\.json\.before-intendora-\d{8}T\d{6}Z", made.backup.name), made.backup.name


# ---------------------------------------------------------------- refusals: not plain JSON, nothing touched


@pytest.mark.parametrize(
    "text",
    [
        '{\n  // my servers\n  "mcpServers": {}\n}\n',  # a comment
        '{"mcpServers": {"a": {"command": "x"},}}\n',  # a trailing comma
        '["mcpServers"]\n',  # the top level is a list
        '{"mcpServers": "none"}\n',  # the servers key is a string
        '{"mcpServers": ["a"]}\n',  # the servers key is a list
    ],
    ids=["comment", "trailing-comma", "top-level-list", "servers-string", "servers-list"],
)
def test_a_file_that_is_not_plain_json_is_refused_and_left_exactly_as_it_was(tmp_path, text):
    module = appconfig()
    path = tmp_path / "mcp.json"
    path.write_text(text)
    path.chmod(0o640)
    with pytest.raises(module.NotPlainJson):
        module.plan(path, SNIPPET, now=NOW)
    with pytest.raises(module.NotPlainJson):
        module.write(path, SNIPPET, now=NOW)
    assert path.read_text() == text
    assert names(tmp_path) == ["mcp.json"]  # no backup, no temporary file
    assert stat.S_IMODE(path.stat().st_mode) == 0o640


def test_not_plain_json_is_a_value_error_so_a_caller_can_catch_it_as_one():
    assert issubclass(appconfig().NotPlainJson, ValueError)


# ---------------------------------------------------------------- mode and atomic write


@pytest.mark.parametrize(("mode", "after"), [(0o400, 0o400), (0o600, 0o600), (0o640, 0o600), (0o644, 0o600)])
def test_the_files_mode_is_never_looser_than_0600(tmp_path, mode, after):
    # pinned change (security review of 1 Dec 2026, issue 5): a stricter mode is kept, a looser one ends at 0o600
    path = tmp_path / "mcp.json"
    write_json(path, OTHERS, mode=mode)
    appconfig().write(path, SNIPPET, now=NOW)
    assert stat.S_IMODE(path.stat().st_mode) == after


def test_the_write_is_atomic_a_failed_replace_leaves_the_original_and_no_temporary_file(monkeypatch, tmp_path):
    path = tmp_path / "mcp.json"
    write_json(path, OTHERS)
    original = path.read_bytes()

    def refuse(*_args, **_kwargs):
        raise OSError("disk went away")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError, match="disk went away"):
        appconfig().write(path, SNIPPET, now=NOW)
    monkeypatch.undo()
    assert path.read_bytes() == original
    assert all(n == "mcp.json" or n.startswith("mcp.json.before-intendora-") for n in names(tmp_path)), names(tmp_path)
    # the allowed twin: the same call, once the disk is back, writes
    appconfig().write(path, SNIPPET, now=NOW)
    assert json.loads(path.read_text())["mcpServers"]["intendora"] == ENTRY


# ---------------------------------------------------------------- a config kept as a symlink (dotfiles): written at its target, the link stays


def test_a_symlinked_config_is_written_at_its_target_the_link_stays_a_link_and_the_backup_sits_beside_the_target(
    tmp_path,
):
    real = tmp_path / "dotfiles"
    real.mkdir()
    target = real / "mcp.json"
    write_json(target, OTHERS)
    original = target.read_bytes()
    home = tmp_path / "home"
    home.mkdir()
    link = home / "mcp.json"
    link.symlink_to(target)
    made = appconfig().write(link, SNIPPET, now=NOW)
    assert link.is_symlink() and os.readlink(link) == str(target), "the link was replaced by a file"
    assert json.loads(target.read_text())["mcpServers"]["intendora"] == ENTRY
    assert json.loads(target.read_text())["mcpServers"]["files"] == OTHERS["mcpServers"]["files"]
    assert (real / f"mcp.json.before-intendora-{STAMP}").read_bytes() == original
    assert made.backup == real / f"mcp.json.before-intendora-{STAMP}"
    assert names(home) == ["mcp.json"], "a backup or a temporary file was left beside the link"
    assert names(real) == sorted(["mcp.json", f"mcp.json.before-intendora-{STAMP}"])


def test_a_plain_file_is_still_written_in_its_own_folder(tmp_path):
    # the allowed twin of the symlink case
    path = tmp_path / "mcp.json"
    write_json(path, OTHERS)
    appconfig().write(path, SNIPPET, now=NOW)
    assert not path.is_symlink() and "intendora" in json.loads(path.read_text())["mcpServers"]


# ---------------------------------------------------------------- where Claude Desktop's file is, or that Intendora only prints


@pytest.mark.parametrize(
    ("platform", "proc", "wsl_env", "expected"),
    [
        ("darwin", None, None, "mac"),
        ("win32", None, None, "windows"),
        ("linux", "Linux version 6.1.0 (debian) #1 SMP", None, "linux"),
        ("linux", "Linux version 5.15.90.1-microsoft-standard-WSL2 (root@x) #1 SMP", None, "wsl"),
        ("linux", "Linux version 5.15.90.1-Microsoft (root@x) #1 SMP", None, "wsl"),
        ("linux", "Linux version 6.1.0 (debian) #1 SMP", "Ubuntu", "wsl"),
        ("linux", None, None, "linux"),  # no /proc/version at all
    ],
    ids=["mac", "windows", "linux", "wsl-kernel", "wsl-kernel-capital", "wsl-env", "linux-without-proc"],
)
def test_the_place_of_claude_desktop_says_when_intendora_only_prints(
    monkeypatch, tmp_path, platform, proc, wsl_env, expected
):
    """`claude_desktop_place(proc_version=<path to read, the seam>)` is one of "mac", "windows", "wsl", "linux"; the last is the only other
    place besides "mac" where Intendora writes; "windows" and "wsl" print the block (cmd /c npx) and both Windows paths."""
    monkeypatch.setattr("sys.platform", platform)
    monkeypatch.delenv("WSL_DISTRO_NAME", raising=False)
    if wsl_env:
        monkeypatch.setenv("WSL_DISTRO_NAME", wsl_env)
    seam = tmp_path / "version"
    if proc is not None:
        seam.write_text(proc + "\n")
    assert appconfig().claude_desktop_place(proc_version=seam) == expected
