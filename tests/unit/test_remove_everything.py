"""`intendora remove`: take Intendora and everything it put on this computer away, and nothing else.

Every test runs in a scratch HOME with INTENDORA_HOME in a scratch folder; every program the command could start (systemctl, launchctl, uv, claude) is a
stand-in that records what it was asked, so the real machine is never reached. Each row of the inventory (README, "Remove it from your computer") is
created the way Intendora creates it, then must be gone after the command; each refusal sits beside the run that is allowed.
"""

import json
import os
import pathlib
import sys

import pytest

from conftest import day_grid, mod

APP_ENTRY = {
    "command": "npx",
    "args": ["-y", "mcp-remote@0.16.6", "http://127.0.0.1:8771/mcp", "--allow-http"],
    "env": {"AUTH_HEADER": "Bearer x"},
}
URL_ENTRY = {"url": "http://127.0.0.1:8771/mcp", "headers": {"Authorization": "Bearer x"}}
OTHERS = {"files": {"command": "uvx", "args": ["f"]}, "notes": {"command": "node", "args": ["n.js"]}}


class World:
    def __init__(self, tmp_path, monkeypatch, capsys):
        self.tmp, self.mp, self.capsys = tmp_path, monkeypatch, capsys
        self.home = tmp_path / "home"
        self.home.mkdir()
        self.data = tmp_path / "data"
        for name in ("INTENDORA_DEMO_VAR", "XDG_DATA_HOME", "APPDATA", "LOCALAPPDATA", "INTENDORA_AGENT", "CLAUDECODE"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("HOME", str(self.home))
        monkeypatch.setenv("USERPROFILE", str(self.home))
        monkeypatch.setenv("INTENDORA_HOME", str(self.data))
        monkeypatch.setenv("INTENDORA_DEMO_VAR", str(self.data / "demo"))
        monkeypatch.setattr(sys, "platform", "linux")
        self.calls = []  # every program the command would have run: (program, argv)
        self.claude_calls = []
        self.claude_cwds = []
        self.answers = []
        monkeypatch.setattr(mod("service"), "_run", lambda argv: self._stub("service", argv))
        monkeypatch.setattr(mod("remove"), "_run", lambda argv: self._stub("remove", argv))
        monkeypatch.setattr(mod("remove"), "_claude_exe", lambda: "/stub/claude")
        monkeypatch.setattr(mod("remove"), "_claude", self._claude)
        monkeypatch.setattr(mod("appconfig"), "read_line", self._read_line)
        monkeypatch.setattr(
            mod("remove"), "__file__", str(tmp_path / "site-packages" / "intendora" / "remove.py")
        )  # not "run from source"

    def _claude(self, _exe, *argv, cwd=None):
        self.claude_calls.append(argv)
        self.claude_cwds.append(cwd)
        return 0, ""

    def _stub(self, who, argv):
        self.calls.append((who, list(argv)))
        return 0, "", ""

    def _read_line(self, prompt=""):
        self.prompts = [*getattr(self, "prompts", []), prompt]
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)

    def changes(self):
        """The programs run that could change something: everything but uv's three read-only questions."""
        return [c for c in self.calls if not (c[0] == "remove" and c[1][0] == "uv")]

    def run(self, *argv, answers=()):
        self.answers = list(answers)
        code = mod("cli").main(["remove", *argv])
        out = self.capsys.readouterr()
        return code, out.out, out.err

    # ---- what Intendora makes ------------------------------------------------------------------------------------------------
    def folder(self):
        mod("home").private_data_folder(self.data)

    def own_grid(self):
        self.folder()
        store = mod("store").open_store(str(self.data / "store"))
        try:
            mod("loader").load_grid(store, day_grid())
        finally:
            store.close()

    def empty_store(self):
        self.folder()
        store = mod("store").open_store(str(self.data / "store"))
        try:
            mod("schema").ensure(store)
        finally:
            store.close()

    def demo_copy(self):
        self.folder()
        return mod("demo").make_empty(self.data / "demo")

    def put(self, name, text="x"):
        self.folder()
        target = self.data / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        return target

    def unit(self, home=None):
        path = mod("service").unit_path()
        mod("appconfig").write_atomic(
            path, mod("service").unit_text("/x/bin/intendora", str(home or self.data)).encode(), 0o644
        )
        return path

    def plist(self, home=None):
        path = mod("service").plist_path()
        mod("appconfig").write_atomic(
            path, mod("service").plist_text("/x/bin/intendora", home or self.data, True), 0o644
        )
        return path

    def app_file(self, app):
        return {
            "claude-desktop": mod("appconfig").claude_desktop_path(),
            "cursor": self.home / ".cursor" / "mcp.json",
            "gemini-cli": self.home / ".gemini" / "settings.json",
        }[app]

    def connected(self, app, entry=URL_ENTRY, extra=None):
        path = self.app_file(app)
        path.parent.mkdir(parents=True, exist_ok=True)
        doc = {
            "theme": "dark",
            "mcpServers": {"files": OTHERS["files"], "intendora": entry, "notes": OTHERS["notes"]},
            **(extra or {}),
        }
        path.write_text(json.dumps(doc, indent=2) + "\n")
        return path

    def snapshot(self):
        seen = {}
        for root, dirs, files in os.walk(self.tmp):
            for name in (*dirs, *files):
                p = pathlib.Path(root) / name
                st = p.lstat()
                seen[str(p)] = (st.st_size if p.is_file() else 0, st.st_mtime_ns)
        return seen


@pytest.fixture
def world(tmp_path, monkeypatch, capsys):
    return World(tmp_path, monkeypatch, capsys)


def tree(path):
    return sorted(str(p.relative_to(path)) for p in path.rglob("*")) if path.exists() else []


# --------------------------------------------------------------------------------------------------- the name and the help


def test_remove_is_a_registered_command_and_the_help_names_it_in_start_here():
    from intendora import guide_words

    start = guide_words.H1.split("Start here:")[1].split("Every day:")[0]
    assert "intendora remove" in start
    assert mod("cli").build_parser().parse_args(["remove", "--yes", "--dry-run"]).command == "remove"


def test_nothing_on_the_machine_says_so_and_changes_nothing(world):
    code, out, _ = world.run()
    assert code == 0 and "Nothing of Intendora was found" in out
    assert world.changes() == [] and world.claude_calls == [] and not world.data.exists()


# --------------------------------------------------------------------------------------------------- one test per inventory row


DEMO_ONLY_ROWS = [
    "connection.json",
    "share.json",
    "service-port",
    "intendora.log",
    "intendora.log.1",
    "signin-codes.log",
    "signin-store/state.json",
    "signin-demo-store/state.json",
    "demo-store/x",
    "demo-store-images/x.jpg",
]


@pytest.mark.parametrize("name", DEMO_ONLY_ROWS)
def test_each_file_or_folder_in_the_data_folder_is_listed_and_then_gone(world, name):
    world.put(name)
    code, out, _ = world.run("--dry-run")
    assert code == 0 and name.split("/")[0] in out
    assert (world.data / name).exists()
    code, out, _ = world.run("--yes")
    assert code == 0, out
    assert not world.data.exists(), tree(world.data)


def test_the_demo_copy_in_the_data_folder_is_gone(world):
    copy = world.demo_copy()
    assert copy.is_dir()
    code, out, _ = world.run("--yes")
    assert code == 0 and not world.data.exists(), (out, tree(world.data))


def test_a_demo_copy_in_a_named_var_folder_outside_the_data_folder_is_gone_and_only_that(world):
    var = world.tmp / "elsewhere"
    world.mp.setenv("INTENDORA_DEMO_VAR", str(var))
    mod("demo").make_empty(var)
    (var / "mine.txt").write_text("not Intendora's")
    code, out, _ = world.run("--yes")
    assert code == 0, out
    assert tree(var) == ["mine.txt"]


def test_the_marker_file_alone_is_a_data_folder_and_is_removed(world):
    world.folder()
    assert (world.data / ".intendora-home").is_file()
    code, _, _ = world.run("--yes")
    assert code == 0 and not world.data.exists()


def test_a_dead_process_record_is_cleaned_without_a_signal(world):
    running = world.data / "running"
    running.mkdir(parents=True)
    (running / "999999.json").write_text(json.dumps({"pid": 999999, "kind": "start", "port": 8771, "command": "x"}))
    world.folder()
    world.mp.setattr(mod("running"), "command_of", lambda _pid: None)
    killed = []
    world.mp.setattr(os, "kill", lambda pid, sig: killed.append((pid, sig)))
    code, _, _ = world.run("--yes")
    assert code == 0 and killed == [] and not world.data.exists()


def test_the_default_place_on_each_system_is_removed_when_no_variable_names_one(world):
    for platform, expected in (
        ("darwin", ("Library", "Application Support", "Intendora")),
        ("linux", (".local", "share", "intendora")),
    ):
        world.mp.setattr(sys, "platform", platform)
        world.mp.delenv("INTENDORA_HOME", raising=False)
        world.mp.delenv("INTENDORA_DEMO_VAR", raising=False)
        folder = world.home.joinpath(*expected)
        mod("home").private_data_folder(folder)
        (folder / "connection.json").write_text("{}")
        code, out, _ = world.run("--yes")
        assert code == 0 and not folder.exists(), (platform, out)


def test_an_own_grid_store_and_its_photos_backups_and_exports_go_with_the_typed_word(world):
    world.own_grid()
    for name in ("store-images/a.jpg", "backups/b/x", "exports/e.json", "store.before-restore-20261201T000000Z/y"):
        world.put(name)
    code, out, _ = world.run(answers=["remove"])
    assert code == 0, out
    assert not world.data.exists(), tree(world.data)


# --------------------------------------------------------------------------------------------------- the service row


def test_the_systemd_unit_is_stopped_and_deleted(world):
    world.folder()
    path = world.unit()
    code, out, _ = world.run("--yes")
    assert code == 0, out
    assert not path.exists()
    assert ("service", ["systemctl", "--user", "disable", "--now", "intendora"]) in world.calls


def test_the_launchagent_is_stopped_and_deleted(world):
    world.mp.setattr(sys, "platform", "darwin")
    world.folder()
    path = world.plist()
    code, out, _ = world.run("--yes")
    assert code == 0, out
    assert not path.exists()
    assert any(argv[:2] == ["launchctl", "bootout"] for who, argv in world.calls if who == "service")


def test_the_service_goes_before_the_process_it_keeps_alive(world):
    """A service that restarts what is stopped must be taken away first, or a stopped process comes back."""
    world.folder()
    world.unit()
    order = []
    world.mp.setattr(mod("service"), "_run", lambda _argv: (order.append("service"), (0, "", ""))[1])
    world.mp.setattr(mod("running"), "command_of", lambda _pid: "intendora start")
    running = world.data / "running"
    running.mkdir()
    (running / "4242.json").write_text(
        json.dumps({"pid": 4242, "kind": "start", "port": 1, "command": "intendora start"})
    )
    world.mp.setattr(mod("running"), "stop", lambda _body: (order.append("process"), True)[1])
    code, out, _ = world.run("--yes")
    assert code == 0, out
    assert order[0] == "service" and order.index("service") < order.index("process")


def test_a_unit_that_is_not_intendoras_is_left_alone_and_named(world):
    path = mod("service").unit_path()
    path.parent.mkdir(parents=True)
    path.write_text("[Unit]\nDescription=Somebody else's\n")
    world.folder()
    code, out, _ = world.run("--yes")
    assert path.exists() and "not Intendora's" in out
    assert code == 0 and not world.data.exists()


def test_a_service_made_for_another_data_folder_is_left_alone_and_named(world):
    world.folder()
    path = world.unit(home=world.tmp / "another-data-folder")
    code, out, _ = world.run("--yes")
    assert path.exists() and str(world.tmp / "another-data-folder") in out
    assert code == 0 and ("service", ["systemctl", "--user", "disable", "--now", "intendora"]) not in world.calls


# --------------------------------------------------------------------------------------------------- the AI apps' entries


@pytest.mark.parametrize(
    "app, entry",
    [("claude-desktop", APP_ENTRY), ("cursor", URL_ENTRY), ("gemini-cli", {"httpUrl": "http://127.0.0.1:8771/mcp"})],
)
def test_only_intendoras_entry_leaves_each_apps_file_and_every_backup_is_gone_at_the_end(world, app, entry):
    path = world.connected(app, entry)
    older = path.with_name(path.name + ".before-intendora-20261201T101010Z")
    older.write_text("an older copy made when it was connected")
    code, out, _ = world.run("--yes")
    assert code == 0, out
    after = json.loads(path.read_text())
    assert after == {"theme": "dark", "mcpServers": OTHERS}
    assert sorted(p.name for p in path.parent.iterdir()) == [path.name], "a backup copy is left beside the file"


def test_the_apps_file_is_written_back_in_one_step_and_a_backup_exists_until_the_end(world):
    world.connected("cursor")
    seen = []
    real_write = mod("appconfig").write_atomic

    def watching(real, data, mode):
        seen.append(sorted(p.name for p in real.parent.iterdir() if "before-intendora" in p.name))
        return real_write(real, data, mode)

    world.mp.setattr(mod("appconfig"), "write_atomic", watching)
    code, _, _ = world.run("--yes")
    assert code == 0
    assert seen and len(seen[0]) == 1, "the backup must exist before the file is replaced"


def test_a_foreign_entry_named_intendora_is_not_touched(world):
    path = world.connected("cursor", {"command": "node", "args": ["mine.js"]})
    before = path.read_text()
    code, out, _ = world.run("--yes")
    assert code == 0 and path.read_text() == before
    assert "left alone" in out and str(path) in out


def test_a_file_that_is_not_plain_json_is_left_untouched_and_named(world):
    path = world.app_file("cursor")
    path.parent.mkdir(parents=True)
    path.write_text('{ // a comment\n "mcpServers": {"intendora": {"url": "http://127.0.0.1:1/mcp"}}}')
    before = path.read_text()
    code, out, _ = world.run("--yes")
    assert path.read_text() == before and str(path) in out
    assert code == 2, "something could not be removed: the exit code says so"


def test_claude_codes_entry_is_removed_by_claude_itself_at_user_scope(world):
    (world.home / ".claude.json").write_text(
        json.dumps(
            {
                "mcpServers": {
                    "intendora": {"type": "http", "url": "http://127.0.0.1:8771/mcp"},
                    "other": {"command": "x"},
                }
            }
        )
    )
    before = (world.home / ".claude.json").read_text()
    code, out, _ = world.run("--yes")
    assert code == 0, out
    assert world.claude_calls == [("mcp", "remove", "intendora", "--scope", "user")]
    assert (world.home / ".claude.json").read_text() == before, (
        "Claude Code's own file is changed by Claude Code, not by us"
    )


def test_without_the_claude_program_the_exact_line_to_finish_by_hand_is_printed(world):
    (world.home / ".claude.json").write_text(
        json.dumps({"mcpServers": {"intendora": {"type": "http", "url": "http://127.0.0.1:8771/mcp"}}})
    )
    world.mp.setattr(mod("remove"), "_claude_exe", lambda: None)
    code, out, _ = world.run("--yes")
    assert code == 2 and "claude mcp remove intendora --scope user" in out


def test_a_demo_play_entry_is_named_with_its_line_never_changed(world):
    (world.home / ".claude.json").write_text(
        json.dumps(
            {
                "projects": {
                    "/p": {"mcpServers": {"intendora-demo": {"type": "http", "url": "http://127.0.0.1:8771/mcp"}}}
                }
            }
        )
    )
    code, out, _ = world.run("--yes")
    assert "claude mcp remove intendora-demo" in out and world.claude_calls == []
    assert code == 2


# --------------------------------------------------------------------------------------------------- the refusals, each beside an allowed run


def test_a_grid_of_your_own_is_not_removed_without_the_typed_word_not_even_with_yes(world):
    world.own_grid()
    before = world.snapshot()
    code, out, _ = world.run("--yes")
    assert code == 2 and "a grid of your own" in out and "intendora export" in out
    assert world.snapshot() == before


def test_a_wrong_word_removes_nothing_and_the_right_word_removes_it(world):
    world.own_grid()
    before = world.snapshot()
    code, _, _ = world.run(answers=["yes"])
    assert code == 2 and world.snapshot() == before
    code, _, _ = world.run(answers=["Remove please"])
    assert code == 2 and world.snapshot() == before
    code, out, _ = world.run(answers=["remove"])
    assert code == 0 and not world.data.exists(), out


def test_no_terminal_and_no_word_removes_nothing(world):
    world.own_grid()
    before = world.snapshot()
    code, _, err = world.run()  # read_line raises EOFError
    assert code == 2 and world.snapshot() == before
    assert "remove" in err


def test_an_empty_store_made_by_the_first_start_is_not_a_grid_of_your_own(world):
    world.empty_store()
    code, out, _ = world.run("--yes")
    assert code == 0 and not world.data.exists(), out


def test_a_store_that_cannot_be_read_asks_nothing_and_says_to_stop_intendora_first(world):
    world.empty_store()
    world.mp.setattr(mod("remove"), "_count_squares", lambda _folder: None)
    before = world.snapshot()
    code, out, _ = world.run("--yes", answers=["remove"])
    assert code == 5 and "could not be opened" in out and "Stop Intendora" in out
    assert "Type remove" not in "".join(world.prompts if hasattr(world, "prompts") else []), (
        "the word must not be invited"
    )
    assert world.snapshot() == before and world.answers == ["remove"], "no question was asked"


def test_the_demo_only_question_defaults_to_no(world):
    world.put("connection.json")
    before = world.snapshot()
    code, out, _ = world.run(answers=[""])
    assert code == 0 and world.snapshot() == before and "Nothing was removed" in out
    code, out, _ = world.run(answers=["y"])
    assert code == 0 and not world.data.exists(), out


def test_no_terminal_and_no_yes_on_a_demo_only_machine_asks_for_yes_and_changes_nothing(world):
    world.put("connection.json")
    before = world.snapshot()
    code, _, err = world.run()
    assert code == 2 and world.snapshot() == before and "--yes" in err


def test_dry_run_prints_every_row_and_changes_nothing_at_all(world):
    world.own_grid()
    world.put("connection.json")
    world.demo_copy()
    world.unit()
    world.connected("cursor")
    world.connected("claude-desktop", APP_ENTRY)
    (world.home / ".claude.json").write_text(
        json.dumps({"mcpServers": {"intendora": {"url": "http://127.0.0.1:8771/mcp"}}})
    )
    before = world.snapshot()
    code, out, _ = world.run("--dry-run", "--yes", answers=["remove"])
    assert code == 0 and world.snapshot() == before
    assert world.changes() == [] and world.claude_calls == []
    for found in ("connection.json", "systemd", "Cursor", "Claude Desktop", "Claude Code", "store"):
        assert found in out, (found, out)
    assert "nothing was changed" in out.lower()


@pytest.mark.parametrize("name", ["", "/"])
def test_a_data_folder_that_is_a_root_or_the_home_directory_is_refused(world, name):
    target = world.home if name == "" else pathlib.Path(name)
    world.mp.setenv("INTENDORA_HOME", str(target))
    (world.home / "keep.txt").write_text("mine")
    (world.home / "connection.json").write_text("{}")  # even with one of Intendora's own names in it
    before = world.snapshot()
    code, out, err = world.run("--yes")
    assert code == 2 and world.snapshot() == before, (out, err)


def test_a_folder_without_the_marker_and_without_intendoras_files_is_not_intendoras(world):
    folder = world.tmp / "Documents"
    folder.mkdir()
    (folder / "notes.txt").write_text("mine")
    (folder / "backups").mkdir()
    world.mp.setenv("INTENDORA_HOME", str(folder))
    before = world.snapshot()
    code, out, err = world.run("--yes")
    assert code == 2 and world.snapshot() == before, (out, err)


def test_an_older_folder_with_no_marker_but_with_intendoras_files_is_accepted(world):
    world.data.mkdir()
    (world.data / "connection.json").write_text(
        json.dumps({"place": "here", "route": "local", "apps": [], "port": 8771})
    )
    assert not (world.data / ".intendora-home").exists()
    code, out, _ = world.run("--yes")
    assert code == 0 and not world.data.exists(), out


def test_a_file_that_is_not_in_the_inventory_stays_and_is_named_and_so_does_the_folder(world):
    world.put("connection.json")
    stranger = world.put("my-notes.txt")
    code, out, _ = world.run("--yes")
    assert stranger.read_text() == "x" and "my-notes.txt" in out
    assert not (world.data / "connection.json").exists()
    assert code == 0


def test_a_link_inside_the_data_folder_is_removed_as_a_link_and_its_target_is_untouched(world):
    outside = world.tmp / "outside"
    outside.mkdir()
    (outside / "precious.txt").write_text("mine")
    world.folder()
    (world.data / "backups").symlink_to(outside, target_is_directory=True)
    code, out, _ = world.run(answers=["remove"])  # a backups folder with files in it is a grid's, so the word is asked
    assert code == 0, out
    assert (outside / "precious.txt").read_text() == "mine", out
    assert not (world.data / "backups").is_symlink() and not world.data.exists()


# --------------------------------------------------------------------------------------------------- the last words: the downloaded package


@pytest.mark.parametrize(
    "how, lines",
    [
        ("uvx", ["uv cache clean intendora"]),
        ("uv-tool", ["uv tool uninstall intendora"]),
        ("pipx", ["pipx uninstall intendora"]),
        ("pip", ["-m pip uninstall intendora"]),
        ("source", ["delete the folder"]),
    ],
)
def test_only_the_line_for_the_way_it_was_run_is_printed(world, how, lines):
    world.mp.setattr(mod("remove"), "_package", lambda: (how, lines))
    code, out, _ = world.run("--yes")
    assert code == 0
    tail = out.strip().splitlines()[-1]
    assert lines[0] in tail
    for other in ("uv cache clean intendora", "uv tool uninstall intendora", "pipx uninstall intendora"):
        if other != lines[0]:
            assert other not in out


@pytest.mark.parametrize(
    "prefix_at, kind",
    [
        ("uv-tools/intendora", "uv-tool"),
        ("uv-cache/archive-v0/x", "uvx"),
        ("pipx/venvs/intendora", "pipx"),
        ("venv", "pip"),
    ],
)
def test_the_way_it_was_run_is_read_from_where_the_python_lives(world, prefix_at, kind):
    uvs = {"tool dir": str(world.tmp / "uv-tools"), "cache dir": str(world.tmp / "uv-cache")}
    world.mp.setattr(mod("remove"), "_run", lambda argv: (0, uvs.get(" ".join(argv[1:3]), "") + "\n", ""))
    world.mp.setattr(sys, "prefix", str(world.tmp / prefix_at))
    (world.tmp / prefix_at).mkdir(parents=True)
    assert mod("remove")._package()[0] == kind


def test_a_run_from_a_copy_of_the_source_says_to_delete_that_folder(world):
    world.mp.setattr(mod("remove"), "__file__", str(ROOT / "src" / "intendora" / "remove.py"))
    how, lines = mod("remove")._package()
    assert how == "source" and str(ROOT) in lines[0]


def test_a_run_from_uvx_that_a_service_turned_into_a_tool_names_both_lines(world):
    calls = {"tool dir": str(world.tmp / "t"), "cache dir": str(world.tmp / "c")}
    world.mp.setattr(
        mod("remove"),
        "_run",
        lambda argv: (
            0,
            "intendora v1.0.0\n" if argv[1:3] == ["tool", "list"] else calls.get(" ".join(argv[1:3]), "") + "\n",
            "",
        ),
    )
    world.mp.setattr(sys, "prefix", str(world.tmp / "c" / "env"))
    (world.tmp / "c" / "env").mkdir(parents=True)
    how, lines = mod("remove")._package()
    assert how == "uvx" and lines == ["uv cache clean intendora", "uv tool uninstall intendora"]


# --------------------------------------------------------------------------------------------------- the writers: what makes the records


def test_the_data_folder_gets_its_marker_and_nothing_else_when_made(tmp_path):
    folder = tmp_path / "f"
    mod("home").private_data_folder(folder)
    assert tree(folder) == [".intendora-home"]
    mod("home").private_data_folder(folder)
    assert tree(folder) == [".intendora-home"]


def test_a_running_start_has_a_record_while_it_serves_and_none_after(world):
    seen = []
    world.mp.setattr(mod("web.app"), "serve", lambda *_a, **_k: seen.append(tree(world.data / "running")))
    assert mod("cli").main(["start", "--no-browser", "--port", "49311"]) == 0
    assert len(seen) == 1 and len(seen[0]) == 1 and seen[0][0].endswith(f"{os.getpid()}.json")
    assert tree(world.data / "running") == []


def test_the_record_holds_the_pid_the_port_and_the_command_line(tmp_path):
    with mod("running").note(tmp_path, "start", 8771):
        [(body, _)] = mod("running").records(tmp_path)
    assert body["pid"] == os.getpid() and body["port"] == 8771 and body["kind"] == "start"
    assert body["command"] == mod("running").command_of(os.getpid()) and body["command"]
    assert mod("running").records(tmp_path) == []


def test_the_demo_keeps_a_record_in_its_own_folder_and_ends_with_the_one_line_that_names_remove(world, capsys):
    app = mod("web.app")
    seen = []
    world.mp.setattr(app, "serve", lambda *_a, **_k: seen.append(tree(world.data / "demo" / "running")))
    world.mp.setenv("INTENDORA_TODAY", "2026-12-07")
    assert mod("cli").main(["demo", "--no-browser"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(seen[0]) == 1
    assert "intendora remove" in lines[-1] and lines[-1].endswith(".") and lines[-1].count(". ") == 0
    assert str(world.data / "demo" / "demo-store") in lines[-1]
    assert "intendora remove" not in "\n".join(lines[:-1])


def test_the_demo_that_deletes_its_copy_says_so_in_its_last_line(world, capsys):
    from intendora import demo as demo_mod

    world.mp.setattr(mod("web.app"), "serve", lambda *_a, **_k: None)
    world.mp.setenv("INTENDORA_TODAY", "2026-12-07")
    assert mod("cli").main(["demo", "--play", "--no-browser"]) == 0
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert last == demo_mod.PLAY_DELETED and "deleted" in last and "intendora remove" in last


# --------------------------------------------------------------------------------------------------- the README, the help, the log


ROOT = pathlib.Path(__file__).resolve().parent.parent.parent


def test_the_readme_has_a_section_to_remove_it_after_try_it_and_a_line_in_commands():
    text = (ROOT / "README.md").read_text("utf-8")
    heading = "## Remove it from your computer"
    assert heading in text
    assert text.index("## Try it") < text.index(heading) < text.index("## Built with AI, and when")
    section = text.split(heading)[1].split("\n## ")[0]
    for needed in ("intendora remove", "--dry-run", "--yes", "intendora export"):
        assert needed in section, needed
    for refused in ("task", "board", "preset"):
        assert refused not in section.lower().replace("tasks-check", ""), refused
    commands = text.split("## Commands")[1].split("\n## ")[0]
    assert "intendora remove" in commands


def test_the_changelog_names_the_command_in_the_release_in_progress():
    text = (ROOT / "CHANGELOG.md").read_text("utf-8")
    newest = text.split("\n## [")[1].split("\n## [")[0]  # the first section: [Unreleased], or the release being cut
    assert "intendora remove" in newest


def test_the_command_has_its_own_help_with_its_flags():
    parser = mod("cli").build_parser()
    args = parser.parse_args(["remove", "--yes", "--dry-run"])
    assert args.yes is True and args.dry_run is True


# ================================================================================================ review fixes, each test red before its fix


def installed_world(world, tmp_path):
    """A world where the demo is the installed one: its data comes from a wheel's demo_data folder, not from a clone, so its copy goes in `<data>/demo`."""
    import shutil

    shutil.copytree(ROOT / "demo", tmp_path / "demo_data")
    world.mp.setattr(mod("demo"), "DEMO_DIR", tmp_path / "demo_data")
    world.mp.delenv("INTENDORA_DEMO_VAR", raising=False)
    world.mp.setenv("INTENDORA_TODAY", "2026-12-07")
    world.mp.setattr(mod("web.app"), "serve", lambda *_a, **_k: None)


def test_an_installed_demo_leaves_a_folder_remove_accepts_and_empties(world, tmp_path, capsys):
    installed_world(world, tmp_path)
    assert mod("cli").main(["demo", "--grid", "doug", "--no-browser"]) == 0
    capsys.readouterr()
    assert (world.data / ".intendora-home").is_file() and (world.data / "demo" / "demo-store").is_dir()
    code, out, err = world.run("--yes")
    assert code == 0, out + err
    assert not world.data.exists(), tree(world.data)


def test_the_folder_a_1_0_0_demo_left_has_no_marker_and_is_accepted_all_the_same(world, tmp_path, capsys):
    """1.0.0's demo made `<data>/demo/demo-store` with a plain mkdir: no marker, no running folder."""
    installed_world(world, tmp_path)
    assert mod("cli").main(["demo", "--grid", "doug", "--no-browser"]) == 0
    capsys.readouterr()
    (world.data / ".intendora-home").unlink()
    import shutil

    shutil.rmtree(world.data / "demo" / "running")
    code, out, err = world.run("--yes")
    assert code == 0 and not world.data.exists(), out + err


def test_a_blank_start_demo_also_marks_the_folder(world, tmp_path):
    installed_world(world, tmp_path)
    mod("demo").make_empty(world.data / "demo")
    assert (world.data / ".intendora-home").is_file()


def test_a_plain_folder_named_store_is_not_enough_to_be_intendoras(world):
    folder = world.tmp / "project"
    (folder / "store").mkdir(parents=True)
    (folder / "store" / "code.py").write_text("mine")
    (folder / "backups").mkdir()
    (folder / "backups" / "b.txt").write_text("mine")
    world.mp.setenv("INTENDORA_HOME", str(folder))
    before = world.snapshot()
    code, out, err = world.run("--yes")
    assert code == 2 and world.snapshot() == before and "not Intendora's" in err


def test_a_folder_with_a_real_store_and_no_marker_is_accepted(world):
    world.own_grid()
    (world.data / ".intendora-home").unlink()
    code, out, _ = world.run(answers=["remove"])
    assert code == 0 and not world.data.exists(), out


def test_a_connection_file_that_is_not_the_guides_is_not_a_sign(world):
    world.data.mkdir()
    (world.data / "connection.json").write_text(json.dumps({"host": "db"}))
    code, _, err = world.run("--yes")
    assert code == 2 and (world.data / "connection.json").exists() and "not Intendora's" in err


# ---- (2) demo --play: found, stopped, its temporary folder and its Claude Code entry taken away


def test_a_play_run_keeps_a_note_in_the_demo_folder_naming_its_temporary_copy(world, tmp_path):
    installed_world(world, tmp_path)
    seen = []

    def serve(*_a, **_k):
        notes = list((world.data / "demo" / "running").glob("*.json"))
        seen.append(json.loads(notes[0].read_text()))

    world.mp.setattr(mod("web.app"), "serve", serve)
    assert mod("cli").main(["demo", "--play", "--no-browser"]) == 0
    assert seen[0]["kind"] == "play" and pathlib.Path(seen[0]["folder"]).name.startswith("intendora-play-")


def test_a_recorded_play_process_and_its_temporary_folder_are_taken_away(world, tmp_path):
    import tempfile

    installed_world(world, tmp_path)
    copy = pathlib.Path(tempfile.mkdtemp(prefix="intendora-play-"))
    (copy / "demo-store").mkdir()
    running = world.data / "demo" / "running"
    running.mkdir(parents=True)
    world.folder()
    body = {"pid": 4243, "kind": "play", "port": 8771, "command": "intendora demo --play", "folder": str(copy)}
    (running / "4243.json").write_text(json.dumps(body))
    stopped = []
    world.mp.setattr(mod("running"), "command_of", lambda _pid: "intendora demo --play")
    world.mp.setattr(mod("running"), "stop", lambda b: (stopped.append(b["pid"]), True)[1])
    try:
        code, out, _ = world.run("--yes")
        assert code == 0, out
        assert stopped == [4243] and not copy.exists() and not world.data.exists()
    finally:
        import shutil

        shutil.rmtree(copy, ignore_errors=True)


def test_a_play_note_never_makes_remove_delete_a_folder_that_is_not_a_play_copy(world, tmp_path):
    installed_world(world, tmp_path)
    precious = world.tmp / "precious"
    precious.mkdir()
    (precious / "mine.txt").write_text("mine")
    running = world.data / "demo" / "running"
    running.mkdir(parents=True)
    world.folder()
    (running / "1.json").write_text(
        json.dumps({"pid": 4244, "kind": "play", "port": 1, "command": "x", "folder": str(precious)})
    )
    world.mp.setattr(mod("running"), "command_of", lambda _pid: None)
    code, out, _ = world.run("--yes")
    assert (precious / "mine.txt").read_text() == "mine"


def claude_json(world, **servers):
    (world.home / ".claude.json").write_text(json.dumps(servers))


def test_the_demo_entry_on_this_computer_is_removed_at_user_scope_and_in_its_project(world):
    project = world.tmp / "my project"
    project.mkdir()
    entry = {"type": "http", "url": "http://127.0.0.1:8771/mcp"}
    claude_json(
        world, mcpServers={"intendora-demo": entry}, projects={str(project): {"mcpServers": {"intendora-demo": entry}}}
    )
    code, out, _ = world.run("--yes")
    assert code == 0, out
    assert ("mcp", "remove", "intendora-demo", "--scope", "user") in world.claude_calls
    assert ("mcp", "remove", "intendora-demo", "--scope", "local") in world.claude_calls
    assert world.claude_cwds == [None, str(project)]


def test_a_demo_entry_that_points_somewhere_else_is_left_alone_and_named(world):
    claude_json(world, mcpServers={"intendora-demo": {"type": "http", "url": "https://example.org/mcp"}})
    code, out, _ = world.run("--yes")
    assert world.claude_calls == [] and "intendora-demo" in out and "left alone" in out and code == 0


def test_the_line_for_a_project_that_is_not_there_quotes_its_path(world):
    claude_json(
        world, projects={"/no such/my project": {"mcpServers": {"intendora-demo": {"url": "http://127.0.0.1:1/mcp"}}}}
    )
    code, out, _ = world.run("--yes")
    assert world.claude_calls == [] and code == 2
    assert "'/no such/my project'" in out or '"/no such/my project"' in out


# ---- (3) a start nobody recorded still answers: the folders stay


def test_an_unrecorded_start_that_still_answers_keeps_every_folder_and_says_what_to_do(world):
    world.own_grid()
    world.mp.setattr(mod("remove"), "_answering", lambda _folder: 8771)
    before = world.snapshot()
    code, out, _ = world.run(answers=["remove"])
    assert code == 5, out
    assert world.snapshot() == before
    assert "8771" in out and "Control-C" in out and "run `intendora remove` again" in out


def test_the_same_machine_with_nothing_answering_is_removed(world):
    world.own_grid()
    world.mp.setattr(mod("remove"), "_answering", lambda _folder: None)
    code, _, _ = world.run(answers=["remove"])
    assert code == 0 and not world.data.exists()


# ---- (5) what stays is named, and only what was checked


def test_the_last_lines_name_what_stays_and_the_uv_lines_only_for_a_uv_run(world):
    world.put("connection.json", json.dumps({"route": "local", "apps": []}))
    world.mp.setattr(
        mod("remove"),
        "_run",
        lambda argv: (0, str(world.tmp / "c") + "\n" if argv[1:3] == ["cache", "dir"] else "\n", ""),
    )
    world.mp.setattr(sys, "prefix", str(world.tmp / "c" / "env"))
    (world.tmp / "c" / "env").mkdir(parents=True)
    code, out, _ = world.run("--yes")
    assert code == 0
    assert ".vscode/mcp.json" in out and "127.0.0.1" in out and "clear the site data" in out
    assert "uv cache prune" in out and "uv cache clean" in out and "uv python dir" in out and "disposable" in out
    assert out.strip().splitlines()[-1].strip() == "uv cache clean intendora"


def test_a_pip_run_does_not_mention_uv_caches(world):
    world.put("connection.json", json.dumps({"route": "local", "apps": []}))
    code, out, _ = world.run("--yes")
    assert ".vscode/mcp.json" in out and "uv cache" not in out and "uv python dir" not in out


def test_the_uv_leftover_sentences_match_uvs_own_wording():
    words = mod("remove").leftovers("uvx")
    text = " ".join(words)
    assert "removes unused cache entries and cached environments" in text, (
        "uv cache prune --help: Prune dangling cache entries and cached environments"
    )
    assert "empties uv's whole cache" in text


# ---- (6) smaller


def test_the_pip_line_uses_uv_when_the_environment_has_no_pip(world):
    world.mp.setattr(mod("remove").importlib.util, "find_spec", lambda _name: None)
    how, lines = mod("remove")._package()
    assert how == "pip" and lines[0].startswith("uv pip uninstall --python ") and lines[0].endswith(" intendora")


def test_the_pip_line_uses_pip_when_it_is_there(world):
    world.mp.setattr(mod("remove").importlib.util, "find_spec", lambda _name: object())
    assert "-m pip uninstall intendora" in mod("remove")._package()[1][0]


def test_the_hand_line_on_windows_is_del_for_a_file_and_rmdir_for_a_folder(world, tmp_path):
    world.mp.setattr(sys, "platform", "win32")
    f = tmp_path / "a file.txt"
    f.write_text("x")
    d = tmp_path / "a folder"
    d.mkdir()
    assert mod("remove")._hand_delete(f) == f'del /f /q "{f}"'
    assert mod("remove")._hand_delete(d) == f'rmdir /s /q "{d}"'


def test_the_hand_line_on_unix_quotes_a_path_with_a_space(world, tmp_path):
    assert mod("remove")._hand_delete(tmp_path / "a b") == f"rm -r '{tmp_path / 'a b'}'"


def test_the_linger_note_claims_only_what_is_known(world):
    world.folder()
    world.unit()
    world.mp.setattr(mod("service"), "linger_on", lambda _user: True)
    code, out, _ = world.run("--yes")
    assert "keep no record of whether they did" in out and "loginctl disable-linger" in out
    assert "had asked" not in out


def test_a_copy_that_cannot_be_deleted_is_named_and_there_is_no_traceback(world):
    path = world.connected("cursor")
    older = path.with_name(path.name + ".before-intendora-20261201T101010Z")
    older.write_text("copy")
    real = pathlib.Path.unlink

    def refusing(self, *a, **k):
        if ".before-intendora-" in self.name:
            raise PermissionError("no")
        return real(self, *a, **k)

    world.mp.setattr(pathlib.Path, "unlink", refusing)
    code, out, err = world.run("--yes")
    assert code == 2 and older.name in out and "Traceback" not in err


def test_one_helper_finds_the_unrecorded_port():
    import inspect

    source = inspect.getsource(mod("remove"))
    assert "_unrecorded_port_left" not in source
