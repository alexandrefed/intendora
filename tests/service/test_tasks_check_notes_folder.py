"""Step 5d1: a task in a notes folder carries a goal reference an agent follows to the chain, and a check lists tasks pointing at nothing (Story 4.6; architecture section 18 FR-40,
Appendix C B12). Written by the tester; the builder never edits tests/.

Spec wording tested:
    Story 4.6: "Given no adapter configured, when the service starts, then no adapter module is imported"; "Given a folder of Markdown notes with `goal:` frontmatter keys, when the Obsidian
    adapter is asked `goal_of("obsidian:<note>")`, `tasks_for(<goal id>)` and `exists("obsidian:<note>")`, then it answers from the frontmatter only and writes nothing"; "Given three open
    tasks pointing at an open node, an archived node and a missing id, when `intendora tasks-check --adapter obsidian --path <dir>` runs, then it lists the two bad ones by task reference as
    failing and exits non-zero"; "Given the service unreachable, when the check runs, then it reports that it could not check, never a pass"; "Given an agent handed a task with a `goal_ref`,
    when it calls `goal_chain` with that id, then it gets the chain on the first call".
    B12: the interface has three read-only calls: `goal_of(task_ref)` returns `(goal_ref, goal_reason)` or none, `tasks_for(goal_id)` lists the tasks that point at the goal, `exists(task_ref)` is
    true or false; a task reference is `<system>:<id>`, here `obsidian:<note name>`.

Names the builder implements (derived where the spec is silent; the tests use only these):
    `intendora.adapters.obsidian.ObsidianAdapter(folder)` with `goal_of(ref)`, `tasks_for(goal_id)` (a list of refs, sorted), `exists(ref)`. A note is `<folder>/<name>.md`, its ref `obsidian:<name>`;
    its frontmatter keys are `goal:` (an Intendora node id) and `goal_reason:` (text). A note without a `goal:` key points at nothing to check: it is not a task of a goal and the check does not
    list it as failing (derived).
    `intendora tasks-check --adapter obsidian --path <dir> [--url <service>]` prints one line per task that points at a goal; a line of a failing task holds its reference and the word `failing`
    (derived wording); a task that points at an open node is not marked failing; the exit code is 0 when none fails and not 0 otherwise. With the service unreachable it prints that it could not check
    (the words `could not check`) and exits non-zero, with no task shown as passing.
"""

import subprocess
import sys

import pytest
from support_cli import dead_url, loaded_path, run, serving

from conftest import mod

NOTES = {
    "open-task": "---\ntitle: Open task\ngoal: g-a\ngoal_reason: It moves the first goal.\n---\nBody of the note.\n",
    "archived-task": "---\ntitle: Archived task\ngoal: g-g\ngoal_reason: Points at a goal that was archived.\n---\nBody.\n",
    "missing-task": "---\ntitle: Missing task\ngoal: g-nosuch\ngoal_reason: Points at nothing.\n---\nBody.\n",
    "plain-note": "Just a note, no frontmatter at all.\n",
}


def write_notes(folder, notes=NOTES):
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in notes.items():
        (folder / f"{name}.md").write_text(text, encoding="utf-8")
    return folder


def snapshot(folder):
    return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in sorted(folder.rglob("*")) if p.is_file()}


@pytest.fixture
def store_path(tmp_path):
    path = loaded_path(tmp_path)
    s = mod("store").open_store(str(path))
    try:
        from datetime import datetime

        done = s.query(
            "MATCH (n:Node {id: 'g-g'}) SET n.archived_at = $at RETURN count(n) AS n",
            {"at": datetime(2026, 12, 1, 9, 0)},
        )
        assert done[0]["n"] == 1
    finally:
        s.close()
    return path


def check(capsys, folder, *more, adapter="obsidian"):
    r = run(capsys, "tasks-check", "--adapter", adapter, "--path", folder, *more)
    assert "invalid choice" not in r.text and "unrecognized arguments" not in r.text, (
        f"`tasks-check` does not exist yet: {r.text}"
    )
    return r


def lines_with(text, needle):
    return [ln for ln in text.splitlines() if needle in ln]


# ---------------------------------------------------------------- the check, refusals first beside the twin that passes
def test_the_check_lists_the_archived_and_the_missing_reference_as_failing_and_exits_non_zero(
    store_path, tmp_path, capsys
):
    folder = write_notes(tmp_path / "notes")
    with serving(store_path, tmp_path) as url:
        r = check(capsys, folder, "--url", url)
    assert r.code != 0, r.text
    for ref in ("obsidian:archived-task", "obsidian:missing-task"):
        found = lines_with(r.text, ref)
        assert found and all("failing" in ln.lower() for ln in found), (ref, r.text)
    assert not [ln for ln in lines_with(r.text, "obsidian:open-task") if "failing" in ln.lower()], r.text
    assert not [ln for ln in lines_with(r.text, "obsidian:plain-note") if "failing" in ln.lower()], (
        "a note with no goal is not a task of a goal"
    )


def test_when_every_task_points_at_an_open_node_the_check_exits_zero_and_lists_nothing_failing(
    store_path, tmp_path, capsys
):
    folder = write_notes(tmp_path / "notes", {"open-task": NOTES["open-task"], "plain-note": NOTES["plain-note"]})
    with serving(store_path, tmp_path) as url:
        r = check(capsys, folder, "--url", url)
    assert r.code == 0, r.text
    assert "failing" not in r.text.lower(), r.text


def test_with_the_service_unreachable_the_check_says_it_could_not_check_and_never_passes(tmp_path, capsys):
    folder = write_notes(tmp_path / "notes")
    r = check(capsys, folder, "--url", dead_url())
    assert r.code != 0, r.text
    assert "could not check" in r.text.lower(), r.text
    assert "pass" not in r.text.lower() and "all ok" not in r.text.lower(), r.text


def test_the_check_with_the_same_folder_and_a_reachable_service_does_check(store_path, tmp_path, capsys):
    """the twin of the unreachable case: the same folder, the service up, it does not say `could not check`."""
    folder = write_notes(tmp_path / "notes")
    with serving(store_path, tmp_path) as url:
        r = check(capsys, folder, "--url", url)
    assert "could not check" not in r.text.lower(), r.text


def test_an_unknown_adapter_or_a_missing_folder_is_refused_and_says_so(tmp_path, capsys):
    folder = write_notes(tmp_path / "notes")
    unknown = check(capsys, folder, "--url", dead_url(), adapter="nonesuch")
    assert unknown.code != 0 and "nonesuch" in unknown.text, unknown.text
    missing = check(capsys, tmp_path / "no-such-folder", "--url", dead_url())
    assert missing.code != 0 and "no-such-folder" in missing.text, missing.text


def test_the_check_writes_nothing_in_the_notes_folder(store_path, tmp_path, capsys):
    folder = write_notes(tmp_path / "notes")
    before = snapshot(folder)
    with serving(store_path, tmp_path) as url:
        check(capsys, folder, "--url", url)
    assert snapshot(folder) == before


# ---------------------------------------------------------------- the Obsidian adapter answers from the frontmatter only
def adapter(folder):
    return mod("adapters.obsidian").ObsidianAdapter(folder)


def test_goal_of_gives_the_goal_and_its_reason_and_none_where_a_note_has_no_goal(tmp_path):
    folder = write_notes(tmp_path / "notes")
    a = adapter(folder)
    assert tuple(a.goal_of("obsidian:open-task")) == ("g-a", "It moves the first goal.")
    assert a.goal_of("obsidian:plain-note") is None
    assert a.goal_of("obsidian:no-such-note") is None


def test_exists_is_true_for_a_note_and_false_for_one_that_is_not_there(tmp_path):
    a = adapter(write_notes(tmp_path / "notes"))
    assert a.exists("obsidian:open-task") is True and a.exists("obsidian:plain-note") is True
    assert a.exists("obsidian:no-such-note") is False


def test_tasks_for_lists_the_notes_that_point_at_the_goal_and_only_them(tmp_path):
    a = adapter(write_notes(tmp_path / "notes"))
    assert list(a.tasks_for("g-a")) == ["obsidian:open-task"]
    assert list(a.tasks_for("g-nosuch")) == [
        "obsidian:missing-task"
    ]  # it answers from the note, whether or not the node exists
    assert list(a.tasks_for("g-b")) == []


def test_the_adapter_calls_write_nothing(tmp_path):
    folder = write_notes(tmp_path / "notes")
    before = snapshot(folder)
    a = adapter(folder)
    a.goal_of("obsidian:open-task"), a.tasks_for("g-a"), a.exists("obsidian:open-task")
    assert snapshot(folder) == before


# ---------------------------------------------------------------- no adapter configured: none imported
def test_the_service_imports_no_adapter_module_when_none_is_configured():
    """guard (green once the package exists or not): starting the app imports nothing from `intendora.adapters`."""
    code = (
        "import sys, tempfile, pathlib\n"
        "sys.path[:0] = ['src']\n"
        "from intendora import store as s\n"
        "from intendora.web.app import create_app\n"
        "d = tempfile.mkdtemp(); st = s.open_store(str(pathlib.Path(d) / 'x'))\n"
        "create_app(st)\n"
        "print(sorted(m for m in sys.modules if m.startswith('intendora.adapters')))\n"
    )
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().endswith("[]"), out.stdout


# ---------------------------------------------------------------- an agent follows a goal reference to the chain
def test_an_agent_that_calls_goal_chain_with_the_goal_ref_gets_the_chain_on_the_first_call(tmp_path):
    """guard: `goal_of` gives `g-a`; `goal_chain("g-a")` through the connector answers at once with the path up to the centre."""
    from support_connector_serve import call_json, connect, live_app, make_store

    store = make_store(tmp_path / "c")
    token, _ = connect(store)
    live = live_app(store)
    try:
        chain = call_json(live, token, "goal_chain", {"node_id": "g-a"})
    finally:
        live.stop()
        store.close()
    assert "g-centre" in str(chain) and "g-a" in str(chain), chain
