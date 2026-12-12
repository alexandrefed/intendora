"""The public repository's checks run named test files; one that was renamed or removed made the whole job end with "no tests ran" (exit 5)."""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "checks.yml"


def test_every_test_file_the_workflow_names_exists():
    named = re.findall(r"^\s+(tests/[\w/]+\.py)\s*$", WORKFLOW.read_text(encoding="utf-8"), re.M)
    assert named, "the workflow names no test file: the pattern here no longer matches its list"
    missing = [name for name in named if not (ROOT / name).is_file()]
    assert not missing, f"the workflow names files that do not exist: {missing}"
