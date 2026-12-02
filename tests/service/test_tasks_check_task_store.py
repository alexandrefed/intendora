"""Step 5d2: the owner's own task store answers the same three calls, read-only, from the private folder (Story 4.6; architecture Appendix C B12). Written by the tester; the builder never edits tests/.

Acceptance check of the node: `intendora tasks-check --adapter-file adapters/task_store.py in the private root` reports blind on a 500 and never writes (private root, not app/).

Spec wording tested (B12): "the adapter lives at `adapters/task_store.py` in the private root in the private root ... It implements the public interface in `intendora/adapters/`. Only `intendora tasks-check
--adapter-file <path>` loads it, by file path; the service never does. A task reference has the form `um:<task id>` ... The three calls are read-only requests to the task store's HTTP API, using
`MEMORY_BASE_URL` and `MEMORY_TOKEN`: `goal_of(task_ref)`: `GET /v1/tasks/<id>`, returning `(goal_ref, goal_reason)` or none. `tasks_for(goal_id)`: lists open tasks following `next_cursor` to the end,
because `page` and `offset` are ignored, and keeps those with `goal_ref == goal_id`. `exists(task_ref)`: 200 gives true, 404 gives false, and anything else raises, so the check reports blind. It never
writes." Story 4.6: "Given the service unreachable ... it reports that it could not check, never a pass"; the check "lists the two bad ones by task reference as failing and exits non-zero".

The private adapter cannot be loaded by a test of `app/`, so the contract is run on a REFERENCE adapter file (support_task_store.py) over a SYNTHETIC task store, and on the owner's file too when
INTENDORA_TASK_STORE_ADAPTER names it (then it still talks only to the synthetic store). What the CLI must do with a file adapter is pinned here: load it by path, work with it exactly as with the
Obsidian adapter, report blind when a call raises, and never import it unless it is named. Wording ("blind", "failing", "could not check") and the entry point `Adapter` are derived.
"""

import pytest
from support_cli import dead_url, loaded_path, run, serving
from support_task_store import PRIVATE_ENV, TOKEN, FakeTaskStore, adapter_files

from conftest import mod

ADAPTERS = ["reference", "private-file"]


@pytest.fixture(params=ADAPTERS)
def adapter_file(request, tmp_path):
    found = dict(adapter_files(tmp_path))
    if request.param not in found:
        pytest.skip(f"the owner's adapter file is tried only when {PRIVATE_ENV} names it")
    return found[request.param]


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


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("INTENDORA_AGENT", raising=False)
    monkeypatch.delenv("INTENDORA_URL", raising=False)
    monkeypatch.setenv("MEMORY_TOKEN", TOKEN)
    return monkeypatch


def check(capsys, *args):
    r = run(capsys, "tasks-check", *args)
    assert (
        "invalid choice" not in r.text
        and "unrecognized arguments" not in r.text
        and "arguments are required" not in r.text
    ), f"`tasks-check --adapter-file` does not exist yet: {r.text}"
    return r


def lines_with(text, needle):
    return [ln for ln in text.splitlines() if needle in ln]


# ---------------------------------------------------------------- it works exactly as with the Obsidian adapter
def test_with_an_adapter_file_the_check_lists_the_archived_and_the_missing_reference_as_failing_and_exits_non_zero(
    adapter_file, store_path, tmp_path, capsys, clean_env
):
    with FakeTaskStore() as tasks, serving(store_path, tmp_path) as url:
        clean_env.setenv("MEMORY_BASE_URL", tasks.url)
        r = check(capsys, "--adapter-file", adapter_file, "--url", url)
    assert r.code != 0, r.text
    for ref in ("um:t-arch", "um:t-missing"):
        found = lines_with(r.text, ref)
        assert found and all("failing" in ln.lower() for ln in found), (ref, r.text)
    assert not [ln for ln in lines_with(r.text, "um:t-open") if "failing" in ln.lower()], r.text
    assert not [ln for ln in lines_with(r.text, "um:t-nogoal") if "failing" in ln.lower()], (
        "a task with no goal reference is not a task of a goal"
    )


def test_with_an_adapter_file_and_every_task_pointing_at_an_open_node_the_check_exits_zero(
    adapter_file, store_path, tmp_path, capsys, clean_env
):
    only_good = [t for t in __import__("support_task_store").TASKS if t["id"] in ("t-open", "t-nogoal")]
    with FakeTaskStore(tasks=only_good) as tasks, serving(store_path, tmp_path) as url:
        clean_env.setenv("MEMORY_BASE_URL", tasks.url)
        r = check(capsys, "--adapter-file", adapter_file, "--url", url)
    assert r.code == 0 and "failing" not in r.text.lower(), r.text


def test_the_listing_follows_next_cursor_to_the_end(adapter_file, store_path, tmp_path, capsys, clean_env):
    """Two tasks to a page, four tasks: the last task is on the second page, and a check that stopped at the first page would never list it."""
    with FakeTaskStore() as tasks, serving(store_path, tmp_path) as url:
        clean_env.setenv("MEMORY_BASE_URL", tasks.url)
        r = check(capsys, "--adapter-file", adapter_file, "--url", url)
    assert "um:t-missing" in r.text, r.text  # the third task, on the second page
    assert len([x for x in tasks.requests if x["path"].rstrip("/") == "/v1/tasks"]) >= 2, tasks.requests


# ---------------------------------------------------------------- blind on a 500, and never a pass
@pytest.mark.parametrize("broken", [["/v1/tasks/"], ["/v1/tasks/t-arch"]], ids=["the listing", "one task"])
def test_a_500_from_the_task_store_makes_the_check_report_blind_and_never_pass(
    adapter_file, store_path, tmp_path, capsys, clean_env, broken
):
    with FakeTaskStore(fail=broken) as tasks, serving(store_path, tmp_path) as url:
        clean_env.setenv("MEMORY_BASE_URL", tasks.url)
        r = check(capsys, "--adapter-file", adapter_file, "--url", url)
    assert r.code != 0, r.text
    assert "blind" in r.text.lower(), r.text
    assert "pass" not in r.text.lower() and "all ok" not in r.text.lower(), r.text
    assert TOKEN not in r.text, "the token was printed"


def test_the_same_check_with_the_task_store_answering_is_not_blind(
    adapter_file, store_path, tmp_path, capsys, clean_env
):
    with FakeTaskStore() as tasks, serving(store_path, tmp_path) as url:
        clean_env.setenv("MEMORY_BASE_URL", tasks.url)
        r = check(capsys, "--adapter-file", adapter_file, "--url", url)
    assert "blind" not in r.text.lower(), r.text


def test_a_task_store_nobody_listens_on_is_blind_too(adapter_file, store_path, tmp_path, capsys, clean_env):
    with serving(store_path, tmp_path) as url:
        clean_env.setenv("MEMORY_BASE_URL", dead_url())
        r = check(capsys, "--adapter-file", adapter_file, "--url", url)
    assert r.code != 0 and "blind" in r.text.lower(), r.text


def test_with_the_intendora_service_unreachable_the_check_says_it_could_not_check(
    adapter_file,
    tmp_path,  # noqa: ARG001
    capsys,
    clean_env,  # noqa: ARG001
):
    with FakeTaskStore() as tasks:
        clean_env.setenv("MEMORY_BASE_URL", tasks.url)
        r = check(capsys, "--adapter-file", adapter_file, "--url", dead_url())
    assert r.code != 0 and "could not check" in r.text.lower(), r.text


# ---------------------------------------------------------------- it never writes
def test_the_check_sends_only_reads_and_carries_the_token_as_a_bearer_and_prints_it_nowhere(
    adapter_file, store_path, tmp_path, capsys, clean_env
):
    with FakeTaskStore() as tasks, serving(store_path, tmp_path) as url:
        clean_env.setenv("MEMORY_BASE_URL", tasks.url)
        r = check(capsys, "--adapter-file", adapter_file, "--url", url)
    assert tasks.requests, "the adapter never asked the task store anything"
    assert tasks.methods() == ["GET"], tasks.methods()
    assert {x["auth"] for x in tasks.requests} == {f"Bearer {TOKEN}"}
    assert TOKEN not in r.text


def test_the_check_with_an_adapter_file_changes_nothing_in_the_intendora_store(
    adapter_file, store_path, tmp_path, capsys, clean_env
):
    with FakeTaskStore() as tasks, serving(store_path, tmp_path) as url:
        clean_env.setenv("MEMORY_BASE_URL", tasks.url)
        before = _counts_through(url)
        check(capsys, "--adapter-file", adapter_file, "--url", url)
        assert _counts_through(url) == before


def _counts_through(url):
    import json
    import urllib.request

    with urllib.request.urlopen(url + "/api/day", timeout=10) as r:
        body = json.loads(r.read())
    return body["seq"]


# ---------------------------------------------------------------- a file adapter is loaded only when named, and only by file path
def test_an_adapter_file_is_imported_only_when_it_is_named(tmp_path, capsys, store_path):
    marker = tmp_path / "imported.marker"
    probe = tmp_path / "probe_adapter.py"
    probe.write_text(
        f"import pathlib\npathlib.Path({str(marker)!r}).write_text('imported')\n\nclass Adapter:\n    def refs(self): return []\n"
        "    def goal_of(self, ref): return None\n    def tasks_for(self, goal): return []\n    def exists(self, ref): return False\n",
        encoding="utf-8",
    )
    notes = tmp_path / "notes"
    notes.mkdir()
    with serving(store_path, tmp_path) as url:
        r = check(capsys, "--adapter", "obsidian", "--path", notes, "--url", url)
        assert r.code == 0 and not marker.exists(), "the Obsidian check imported a file nobody named"
        check(capsys, "--adapter-file", probe, "--url", url)
    assert marker.exists(), "the named adapter file was not loaded"


def test_no_task_store_adapter_is_part_of_the_app_and_the_service_knows_no_name_for_it():
    """guard (green today): the owner's adapter is private; `app/` holds none and `intendora.adapters` lists only Obsidian, so no name loads it."""
    import pathlib

    root = pathlib.Path(mod("adapters").__file__).resolve().parents[1]
    assert not [p for p in root.rglob("*.py") if p.name == "task_store.py"], "the private adapter must not sit in app/"
    assert set(mod("adapters").KNOWN) == {"obsidian"}


@pytest.mark.parametrize("name", ["task_store", "um", "taskstore"])
def test_no_name_loads_the_private_adapter_through_adapter(tmp_path, capsys, name):
    notes = tmp_path / "notes"
    notes.mkdir()
    r = check(capsys, "--adapter", name, "--path", notes, "--url", dead_url())
    assert r.code != 0 and name in r.text, r.text


def test_a_bad_adapter_file_is_refused_naming_the_file_and_never_crashes(tmp_path, capsys):
    missing = tmp_path / "no_such_adapter.py"
    no_class = tmp_path / "no_class.py"
    no_class.write_text("X = 1\n", encoding="utf-8")
    explodes = tmp_path / "explodes.py"
    explodes.write_text("raise RuntimeError('boom on import')\n", encoding="utf-8")
    for path in (missing, no_class, explodes):
        r = check(capsys, "--adapter-file", path, "--url", dead_url())
        assert r.code != 0 and path.name in r.text, (path.name, r.text)
        assert "Traceback" not in r.text, r.text


def test_an_adapter_and_an_adapter_file_together_are_refused_and_so_is_neither(tmp_path, capsys):
    notes = tmp_path / "notes"
    notes.mkdir()
    both = check(
        capsys, "--adapter", "obsidian", "--path", notes, "--adapter-file", tmp_path / "x.py", "--url", dead_url()
    )
    assert both.code != 0, both.text
    neither = run(capsys, "tasks-check", "--url", dead_url())
    assert neither.code != 0, neither.text
    notes_ok = check(
        capsys, "--adapter", "obsidian", "--path", notes, "--url", dead_url()
    )  # the twin: Obsidian alone is still accepted
    assert "No task points at a goal." in notes_ok.text or notes_ok.code in (0, 1), notes_ok.text
