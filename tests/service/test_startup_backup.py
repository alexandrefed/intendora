"""Slice 3c: the service starts safely: a backup before a migration, and the right database version. Written by the tester; the builder never edits tests/.

Names the tests expect the builder to implement (also listed in the tester's report):

    intendora.model.RELATE_DB_VERSION == "1.5.0"
    intendora.entry.run()                      the console entry point; checks `importlib.metadata.version("relate-db")` FIRST,
                                               then `from intendora import cli` and `cli.run()` (so `cli.main` is what runs)
    pyproject.toml [project.scripts] intendora = "intendora.entry:run"   (and the installed script, after `uv sync`)
    intendora.web.app.serve: reads Meta.version (queries.GET_META) after opening the store and BEFORE `schema.ensure`; when the
        store is older than `model.SCHEMA_VERSION` it calls `intendora.ops.backup.backup(store, backup_dir, label=f"before-migration-{old}-to-{new}")`.
        It must look `backup` up when it runs (as `ops.backup.backup`, or as the name `backup` already imported in web.app: the
        tests replace both) and call `schema.ensure(...)` through the `schema` module, because the tests wrap them there. `new` is read from
        `model.SCHEMA_VERSION` when serve runs (not copied into another constant).

How the tests reach what the brief leaves open:
  * Through `intendora.cli.main(["serve", ...])` with `intendora.web.app.uvicorn.run` replaced, as in test_serve_starts.py. The printed
    messages are read from stdout and stderr together.
  * The failing backup is staged two ways: `ops.backup.backup` replaced by a function that raises, and (no matter how serve calls it)
    `shutil.disk_usage` reporting no free space, which makes the real backup refuse.
  * The library version is staged by replacing `importlib.metadata.version` (only for the name relate-db) and re-running the import
    of `intendora.entry` under that patch, so both `import importlib.metadata` and `from importlib.metadata import version` see it.
  * `intendora.cli` is made unimportable while the check fails, to prove the check runs before the import.
"""

import contextlib
import importlib
import importlib.metadata
import json
import pathlib
import subprocess
import sys
import tomllib
from unittest import mock

import pytest
from support_backup_restore_export import dated, folder_counts, names, rows, stage_disk

from conftest import ROOT, mod

LABEL = "before-migration-1-to-2"
NEWER = "This store was made by a newer Intendora. Update the app."
NOT_INSTALLED = "relate_db_1_5_0_is_needed: relate-db 1.5.0 is needed and is not installed. Run uv sync."


def other_version(v):
    return f"relate_db_1_5_0_is_needed: relate-db 1.5.0 is needed; this environment has {v}. Run uv sync."


def meta_version(path, read_only=False):
    s = mod("store").open_store(str(path), read_only=read_only)
    try:
        return s.query("MATCH (m:Meta {key:'schema'}) RETURN m.version AS v")[0]["v"]
    finally:
        s.close()


def make_store(path, demo, version=None):
    """The demo, loaded; version=1 made to look like a store written before slice 2a (as test_serve_starts.make_store does)."""
    s = mod("store").open_store(str(path))
    try:
        mod("loader").load_grid(s, demo)
        if version is not None:
            s.query("MATCH (m:Meta {key:'schema'}) SET m.version = $v", {"v": version})
        if version == 1:
            s.query("MATCH (n:Node {id:$id}) REMOVE n.placement_reason_source", {"id": "m-dinner-party-2"})
    finally:
        s.close()
    return pathlib.Path(path)


def folders(path):
    """Every entry of the folder `backups` beside the store (empty when it does not exist)."""
    return names(pathlib.Path(path).parent / "backups")


class Spy:
    def __init__(self):
        self.events = []  # "backup", "ensure", "run", in the order they happened
        self.backup_calls = []  # (args, kwargs) of each ops.backup.backup call
        self.ensure_versions = []  # Meta.version of the live store at the moment schema.ensure was called
        self.run_calls = 0


@pytest.fixture
def spy(monkeypatch):
    s = Spy()
    backup_mod, schema_mod = mod("ops.backup"), mod("schema")
    real_backup, real_ensure = backup_mod.backup, schema_mod.ensure

    def seen_backup(*args, **kw):
        s.events.append("backup")
        s.backup_calls.append((args, kw))
        return real_backup(*args, **kw)

    def seen_ensure(store):
        s.events.append("ensure")
        rows_ = store.query("MATCH (m:Meta {key:'schema'}) RETURN m.version AS v")
        s.ensure_versions.append(rows_[0]["v"] if rows_ else None)
        return real_ensure(store)

    def fake_run(*args, **kw):
        s.events.append("run")
        s.run_calls += 1
        app = args[0] if args else kw.get("app")
        assert callable(app), "uvicorn.run needs the ASGI app"
        s.app = app

    _SPY[:] = [s]
    patch_backup(monkeypatch, seen_backup)
    monkeypatch.setattr(schema_mod, "ensure", seen_ensure)
    monkeypatch.setattr(mod("web.app").uvicorn, "run", fake_run)
    return s


_SPY = []


def patch_backup(monkeypatch, replacement):
    """Replace `ops.backup.backup`, and the name `backup` inside `web.app` when it has one (whichever serve calls)."""
    monkeypatch.setattr(mod("ops.backup"), "backup", replacement)
    if hasattr(mod("web.app"), "backup"):
        monkeypatch.setattr(mod("web.app"), "backup", replacement)


def serve(capsys, *argv):
    """Run `intendora serve`. The spy's record starts empty here, so it holds only what the service itself did and not the
    calls the test's own setup made (loading the demo runs `schema.ensure` too)."""
    for s in _SPY:
        s.events.clear(), s.backup_calls.clear(), s.ensure_versions.clear()
        s.run_calls = 0
    capsys.readouterr()
    code = mod("cli").main(["serve", *map(str, argv)])
    out = capsys.readouterr()
    return code, out.out + out.err


# ================================================================ a backup before a migration
def test_a_version_1_store_gets_exactly_one_labelled_backup_before_it_is_migrated(spy, tmp_path, demo, capsys):
    s = make_store(tmp_path / "store", demo, version=1)
    assert meta_version(s) == 1  # the setup really made it old
    code, text = serve(capsys, "--store", s)
    assert code == 0, text
    assert spy.events == ["backup", "ensure", "run"], spy.events  # the copy is taken before anything is changed
    assert spy.ensure_versions == [1]  # when ensure ran the live store was still version 1
    ((args, kw),) = spy.backup_calls
    assert kw.get("label") == LABEL or LABEL in map(str, args), (args, kw)
    made = [n for n in folders(s) if n.endswith(f"-{LABEL}")]
    assert len(made) == 1 and folders(s) == made, folders(s)  # exactly one folder, and nothing else in `backups`
    assert made[0].split("-", 1)[0].endswith("Z")  # `<UTC stamp>-<label>`


def test_the_backup_holds_the_old_store_and_the_live_store_is_migrated_when_it_listens(spy, tmp_path, demo, capsys):
    s = make_store(tmp_path / "store", demo, version=1)
    before = rows(s, "MATCH (n:Node) RETURN count(n) AS n")[0]["n"]
    code, text = serve(capsys, "--store", s)
    assert code == 0, text
    (name,) = folders(s)
    copy = tmp_path / "backups" / name / "store"
    assert meta_version(copy, read_only=True) == 1  # the copy still reads version 1
    assert rows(copy, "MATCH (n:Node) RETURN count(n) AS n")[0]["n"] == before > 0
    check = json.loads((tmp_path / "backups" / name / "restore-check.json").read_text())
    assert check["ok"] is True and check["copy"]["schema_version"] == 1
    assert spy.run_calls == 1
    assert meta_version(s) == mod("model").SCHEMA_VERSION == 2  # the live store was migrated
    assert spy.events.index("ensure") < spy.events.index("run")  # and the migration was done before anything listened


def test_the_backup_goes_to_the_backup_dir_when_one_is_named(spy, tmp_path, demo, capsys):  # noqa: ARG001
    s = make_store(tmp_path / "store", demo, version=1)
    where = tmp_path / "elsewhere"
    code, text = serve(capsys, "--store", s, "--backup-dir", where)
    assert code == 0, text
    assert [n for n in names(where) if n.endswith(LABEL)] and folders(s) == []  # there, and not beside the store


def test_serving_the_migrated_store_again_takes_no_second_backup(spy, tmp_path, demo, capsys):  # the twin
    s = make_store(tmp_path / "store", demo, version=1)
    assert serve(capsys, "--store", s)[0] == 0
    first = folders(s)
    spy.events.clear()
    assert serve(capsys, "--store", s)[0] == 0
    assert folders(s) == first and len(first) == 1
    assert spy.events == ["ensure", "run"], spy.events


def test_the_label_is_made_from_the_two_versions_not_copied(
    spy,  # noqa: ARG001
    tmp_path,
    demo,
    capsys,
    monkeypatch,  # noqa: ARG001
):  # derived  # noqa: ARG001
    s = make_store(tmp_path / "store", demo, version=1)
    monkeypatch.setattr(mod("model"), "SCHEMA_VERSION", 3)
    monkeypatch.setitem(mod("schema").MIGRATIONS, 3, lambda tx: None)  # noqa: ARG005
    code, text = serve(capsys, "--store", s)
    assert code == 0, text
    assert [n for n in folders(s) if n.endswith("-before-migration-1-to-3")], folders(s)


# ================================================================ a backup that cannot be taken stops the start
def assert_untouched(spy, s, capsys_text, before_counts):
    assert spy.run_calls == 0 and "run" not in spy.events  # it listens on nothing
    assert "ensure" not in spy.events  # a migration never runs without its backup
    assert meta_version(s) == 1  # the store is still the old one
    assert folder_counts(s) == before_counts  # and nothing in it changed (the seven counts)
    assert "The store needs an update and the backup before it failed: " in capsys_text
    assert capsys_text.rstrip().endswith("Nothing was changed.") or "Nothing was changed." in capsys_text


def test_when_the_backup_raises_serve_says_so_exits_2_and_changes_nothing(spy, tmp_path, demo, capsys, monkeypatch):
    s = make_store(tmp_path / "store", demo, version=1)
    before = folder_counts(s)

    def boom(*a, **kw):  # noqa: ARG001
        spy.events.append("backup")
        raise mod("ops").Unavailable("the_disk_is_gone", "the disk went away")

    patch_backup(monkeypatch, boom)
    code, text = serve(capsys, "--store", s)
    assert code == 2, text
    assert_untouched(spy, s, text, before)
    assert "the disk went away" in text  # the reason is the one that was raised
    assert [n for n in folders(s)] == []


def test_when_there_is_no_room_for_the_real_backup_serve_refuses_the_same_way(spy, tmp_path, demo, capsys, monkeypatch):
    s = make_store(tmp_path / "store", demo, version=1)
    before = folder_counts(s)
    stage_disk(monkeypatch, 0)  # no free space at all
    code, text = serve(capsys, "--store", s)
    assert code == 2, text
    assert_untouched(spy, s, text, before)
    assert dated(tmp_path / "backups") == []  # nothing was written under the backups folder
    assert not [n for n in folders(s) if n.endswith(LABEL)]  # no finished backup was made


def test_when_the_backup_works_again_the_same_store_starts(spy, tmp_path, demo, capsys):  # the twin of the two above
    s = make_store(tmp_path / "store", demo, version=1)
    code, text = serve(capsys, "--store", s)
    assert code == 0 and "The store needs an update" not in text, text
    assert spy.run_calls == 1 and meta_version(s) == 2


# ================================================================ a store that needs no backup
def test_a_current_store_takes_no_backup_and_makes_no_folder(spy, tmp_path, demo, capsys):
    s = make_store(tmp_path / "store", demo)
    assert meta_version(s) == mod("model").SCHEMA_VERSION
    code, text = serve(capsys, "--store", s)
    assert code == 0, text
    assert spy.backup_calls == [] and spy.events == ["ensure", "run"], spy.events
    assert folders(s) == [] and not (tmp_path / "backups").exists()


def test_a_new_store_takes_no_backup_and_is_served_as_an_empty_grid(spy, tmp_path, capsys):
    s = tmp_path / "fresh"
    code, text = serve(capsys, "--store", s)
    assert code == 0, text
    assert spy.backup_calls == [] and spy.events == ["ensure", "run"], spy.events
    assert folders(s) == []
    assert meta_version(s) == mod("model").SCHEMA_VERSION  # created at the current version
    # Story 3.3, the empty store: the app serves 81 empty squares and says the setup has not started
    from starlette.testclient import TestClient

    store = mod("store").open_store(str(s))
    try:
        app = mod("web.app").create_app(store, allowed_hosts=["testserver"])
        r = TestClient(app, client=("127.0.0.1", 50000)).get("/api/day")
        body = r.json()
        assert r.status_code == 200 and body["ok"] is True and body["empty_reason"] == "setup_not_started"
        assert len(body["cells"]) == 81 and all(c["node_id"] is None for c in body["cells"])
    finally:
        store.close()


def test_a_store_with_content_does_not_say_the_setup_has_not_started(
    tmp_path, demo, client
):  # the twin of the pin above
    s = mod("store").open_store(str(tmp_path / "full"))
    try:
        mod("loader").load_grid(s, demo)
        body = client(s).get("/api/day").json()
        assert body["ok"] is True and "empty_reason" not in body
        assert any(c["node_id"] for c in body["cells"])
    finally:
        s.close()


def test_a_newer_store_is_refused_with_the_plain_sentence_and_no_backup(spy, tmp_path, demo, capsys):
    s = make_store(tmp_path / "store", demo)
    st = mod("store").open_store(str(s))
    try:
        st.query("MATCH (m:Meta {key:'schema'}) SET m.version = 99")  # raw Cypher: no newer program exists
    finally:
        st.close()
    before = folder_counts(s)
    code, text = serve(capsys, "--store", s)
    assert code == 2, text
    assert NEWER in text
    assert spy.run_calls == 0 and spy.backup_calls == []  # nothing is copied for a store this program must not touch
    assert folders(s) == [] and meta_version(s) == 99 and folder_counts(s) == before


# ================================================================ Story 3.3, what already holds
def test_a_second_process_opening_a_held_store_exits_5(tmp_path, demo):
    s = make_store(tmp_path / "store", demo)
    holder = mod("store").open_store(str(s))
    try:
        done = subprocess.run(
            [sys.executable, "-m", "intendora.cli", "serve", "--store", str(s), "--port", "1"],
            capture_output=True, text=True, timeout=60, env=_clean_env(),
        )  # fmt: skip
        assert done.returncode == 5, (done.returncode, done.stdout, done.stderr)
        assert "another process" in done.stderr or "Stop" in done.stderr
    finally:
        holder.close()
    assert folders(s) == []  # a held store is never backed up by the process that was refused


def test_a_store_nobody_holds_is_served_by_a_second_process_start(tmp_path, demo, spy, capsys):  # the twin, in-process
    s = make_store(tmp_path / "store", demo)
    assert serve(capsys, "--store", s)[0] == 0 and spy.run_calls == 1


def _clean_env():
    import os

    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "INTENDORA_AGENT", "INTENDORA_URL")}
    return env  # noqa: RET504


# ================================================================ the library version
@contextlib.contextmanager
def entry_with(version, poison_cli=True):
    """The module `intendora.entry`, imported afresh while relate-db reads as `version` (an Exception instance is raised instead)
    and, when `poison_cli`, with `intendora.cli` unimportable. Everything is put back, and `entry` reloaded, on the way out."""
    real = importlib.metadata.version
    seen = {"calls": []}

    def fake(name):
        if name.replace("_", "-").replace(".", "-").lower() == "relate-db":
            seen["calls"].append(name)
            if isinstance(version, Exception):
                raise version
            return version
        return real(name)

    pkg = importlib.import_module("intendora")
    had_cli = hasattr(pkg, "cli")
    saved_cli = getattr(pkg, "cli", None)
    patches = [mock.patch.object(importlib.metadata, "version", fake)]
    if poison_cli:
        patches.append(mock.patch.dict(sys.modules, {"intendora.cli": None}))
    with contextlib.ExitStack() as stack:
        for p in patches:
            stack.enter_context(p)
        if poison_cli and had_cli:
            del pkg.cli
        try:
            sys.modules.pop("intendora.entry", None)
            entry = importlib.import_module(
                "intendora.entry"
            )  # a module-level import of cli would raise ImportError here
            yield entry, seen
        finally:
            if had_cli:
                pkg.cli = saved_cli
    sys.modules.pop("intendora.entry", None)
    importlib.import_module("intendora.entry")  # back to the real library reading


def run_entry(entry, capsys):
    capsys.readouterr()
    with pytest.raises(SystemExit) as stop:
        entry.run()
    out = capsys.readouterr()
    return stop.value.code, out.out + out.err


def test_the_model_names_the_library_version_it_is_built_for():
    assert mod("model").RELATE_DB_VERSION == "1.5.0"
    pinned = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    assert "relate-db==1.5.0" in pinned
    assert (
        importlib.metadata.version("relate-db") == mod("model").RELATE_DB_VERSION
    )  # this environment is the right one


def test_the_console_script_points_at_the_entry_point_that_checks_first():
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]
    assert scripts == {"intendora": "intendora.entry:run"}
    installed = [e for e in importlib.metadata.entry_points(group="console_scripts") if e.name == "intendora"]
    assert [e.value for e in installed] == ["intendora.entry:run"]  # needs `uv sync` to refresh the installed script


def test_a_missing_library_is_said_plainly_and_cli_is_not_imported(capsys):
    with entry_with(importlib.metadata.PackageNotFoundError("relate-db")) as (entry, seen):
        code, text = run_entry(entry, capsys)
    assert code == 2 and NOT_INSTALLED in text, (code, text)
    assert seen["calls"], "the library's version was never read"


@pytest.mark.parametrize("found", ["1.3.0", "1.4.0", "1.5.1", "2.0.0"])
def test_another_version_is_refused_and_both_versions_are_named(capsys, found):
    with entry_with(found) as (entry, _):
        code, text = run_entry(entry, capsys)
    assert code == 2 and other_version(found) in text, (code, text)
    assert "1.5.0" in text and found in text


def test_the_right_version_goes_on_to_the_command_line(capsys, monkeypatch):  # the twin of the refusals
    called = []
    with entry_with("1.5.0", poison_cli=False) as (entry, seen):
        monkeypatch.setattr(mod("cli"), "main", lambda argv=None: called.append(argv) or 0)
        code, text = run_entry(entry, capsys)
    assert code == 0 and len(called) == 1 and "relate_db_1_5_0_is_needed" not in text
    assert seen["calls"]  # it did read the library's version


def test_a_refusal_does_not_reach_the_command_line_even_when_cli_is_importable(capsys, monkeypatch):
    called = []
    with entry_with("1.1.0", poison_cli=False) as (entry, _):
        monkeypatch.setattr(mod("cli"), "main", lambda argv=None: called.append(argv) or 0)
        code, text = run_entry(entry, capsys)
    assert code == 2 and called == []  # a wrong library never gets as far as running a command


def test_the_real_environment_runs_the_command_line_end_to_end():
    done = subprocess.run(
        [sys.executable, "-c", "from intendora import entry; entry.run()", "--help"],
        capture_output=True, text=True, timeout=60, env=_clean_env(),
    )  # fmt: skip
    assert done.returncode == 0, (done.stdout, done.stderr)
    assert "serve" in done.stdout and "backup" in done.stdout


def test_the_check_is_in_front_of_every_command_in_a_real_process(tmp_path):
    """A process where the library reads as the wrong version never starts a command: exit 2 and the sentence, no store touched."""
    code = (
        "import importlib.metadata as md\n"
        "real = md.version\n"
        "md.version = lambda n: '1.1.0' if n.replace('_','-').lower() == 'relate-db' else real(n)\n"
        "from intendora import entry\n"
        "entry.run()\n"
    )
    store = tmp_path / "untouched"
    done = subprocess.run(
        [sys.executable, "-c", code, "serve", "--store", str(store), "--port", "1"],
        capture_output=True, text=True, timeout=60, env=_clean_env(),
    )  # fmt: skip
    assert done.returncode == 2, (done.returncode, done.stdout, done.stderr)
    assert other_version("1.1.0") in done.stdout + done.stderr
    assert not store.exists()  # the store was never opened
