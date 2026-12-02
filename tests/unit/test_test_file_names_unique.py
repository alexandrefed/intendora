"""No two test files share a basename (tests/ has no `__init__.py`, so pytest imports each test module by its basename: a second `test_x.py` anywhere under tests/ stops any run that collects both with
"import file mismatch"). Written by the tester; the builder never edits tests/.

`test_every_test_file_name_is_unique` fails naming both paths; `test_the_check_names_both_paths_of_a_duplicate` proves the check itself on a temporary pair.
"""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent  # tests/
SKIP = {"__pycache__", ".pytest_cache", ".venv", ".git", "node_modules"}


def duplicates(root):
    """`{basename: [paths]}` of every `test_*.py` whose basename is used by more than one file under `root`."""
    seen = {}
    for path in sorted(pathlib.Path(root).rglob("test_*.py")):
        if SKIP & set(path.parts):
            continue
        seen.setdefault(path.name, []).append(path)
    return {name: paths for name, paths in seen.items() if len(paths) > 1}


def duplicate_modules(root):
    """`{basename: [paths]}` of every importable `.py` (helpers such as `support_*.py` included, `conftest.py` and `__init__.py` excepted) whose basename is used by more than one file under `root`: with tests/service, tests/browser and tests on the pythonpath, a second `support_x.py` makes whichever is imported first shadow the other in a full run (1 Dec: two `support_followups.py` stopped four service files at import on the box only)."""
    seen = {}
    for path in sorted(pathlib.Path(root).rglob("*.py")):
        if SKIP & set(path.parts) or path.name in {"conftest.py", "__init__.py"}:
            continue
        seen.setdefault(path.name, []).append(path)
    return {name: paths for name, paths in seen.items() if len(paths) > 1}


def test_every_helper_module_name_is_unique():
    found = duplicate_modules(ROOT)
    assert not found, "two modules under tests/ share a basename (rename one): " + "; ".join(
        f"{name}: " + " and ".join(str(p.relative_to(ROOT.parent)) for p in paths) for name, paths in found.items()
    )


def test_the_module_check_names_a_duplicate_helper(tmp_path):
    (tmp_path / "service").mkdir()
    (tmp_path / "browser").mkdir()
    (tmp_path / "service" / "support_same.py").write_text("")
    (tmp_path / "browser" / "support_same.py").write_text("")
    (tmp_path / "browser" / "conftest.py").write_text("")
    (tmp_path / "service" / "conftest.py").write_text("")
    assert list(duplicate_modules(tmp_path)) == ["support_same.py"]


def test_every_test_file_name_is_unique():
    found = duplicates(ROOT)
    assert not found, "two test files share a basename (rename one): " + "; ".join(
        f"{name}: " + " and ".join(str(p.relative_to(ROOT.parent)) for p in paths) for name, paths in found.items()
    )


def test_the_check_names_both_paths_of_a_duplicate(tmp_path):
    (tmp_path / "service").mkdir()
    (tmp_path / "browser").mkdir()
    (tmp_path / "service" / "test_same_name.py").write_text("")
    (tmp_path / "browser" / "test_same_name.py").write_text("")
    (tmp_path / "browser" / "test_other_name.py").write_text("")
    found = duplicates(tmp_path)
    assert list(found) == ["test_same_name.py"]
    assert sorted(str(p.relative_to(tmp_path)) for p in found["test_same_name.py"]) == [
        "browser/test_same_name.py",
        "service/test_same_name.py",
    ]
    assert duplicates(tmp_path / "service") == {}, "the twin: one file of a name is no duplicate"
