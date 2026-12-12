"""A refusal the connector can return says what to do, not only what is wrong (the owner, 12 Dec: "how can you expect to solve what is wrong if you are never told how").

The scan reads every place in `ops/` and `mcp/` that raises one of the five refusals and finds those with no `fix`. The ones still without one are listed in
`refusals_without_a_fix.txt`, one `file::rule` per line: the list may only get shorter. A refusal that gains a fix must leave the list (the second test fails
until it does), and a new refusal with no fix fails the first.
"""

import ast
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE.parent.parent / "src" / "intendora"
LIST = HERE / "refusals_without_a_fix.txt"
NAMES = {"Refused", "Invalid", "NotFound", "Conflict", "Unavailable"}
FOLDERS = (SRC / "ops", SRC / "mcp")


def _enclosing(tree):
    owner = {}
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for node in ast.walk(fn):
                owner.setdefault(id(node), fn.name)
    return owner


def refusals_without_a_fix():
    """{'ops/record.py::a_step_is_done_once', ...} for each raise of a refusal whose fix is missing or an empty string."""
    found = set()
    for folder in FOLDERS:
        for path in sorted(folder.rglob("*.py")):
            tree = ast.parse(path.read_text("utf-8"))
            owner = _enclosing(tree)
            for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call)):
                name = call.func.id if isinstance(call.func, ast.Name) else None
                if name not in NAMES:
                    continue
                fix = call.args[3] if len(call.args) >= 4 else None
                for kw in call.keywords:
                    if kw.arg == "fix":
                        fix = kw.value
                if fix is None or (isinstance(fix, ast.Constant) and fix.value == ""):
                    first = call.args[0] if call.args else None
                    rule = first.value if isinstance(first, ast.Constant) else f"<{owner.get(id(call), 'module')}>"
                    found.add(f"{path.relative_to(SRC).as_posix()}::{rule}")
    return found


def listed():
    return {line.strip() for line in LIST.read_text("utf-8").splitlines() if line.strip() and not line.startswith("#")}


def test_no_new_refusal_goes_out_without_a_fix():
    new = refusals_without_a_fix() - listed()
    assert not new, f"these refusals say what is wrong and not what to do; give each a fix: {sorted(new)}"


def test_a_refusal_that_gained_a_fix_leaves_the_list():
    gone = listed() - refusals_without_a_fix()
    assert not gone, f"these now have a fix: delete them from refusals_without_a_fix.txt: {sorted(gone)}"


def test_the_three_the_owner_named_are_not_on_the_list():
    for rule in (
        "an_item_is_one_thing_to_save",
        "a_resting_square_needs_plan_for_today_or_do_it_anyway",
        "a_things_goal_changes_in_the_app",
    ):
        assert not any(line.endswith(f"::{rule}") for line in listed()), rule
