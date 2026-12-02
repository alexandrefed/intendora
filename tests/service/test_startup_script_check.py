"""Slice 5c: the service checks the session script at start and refuses to start on a broken one. Written by the tester; the builder never edits tests/.

Pins the start-up half of the plan's "Delivers" for 5c (architecture 8.3, "The script itself"): `intendora serve` stops with exit 2 on a
script the check finds a problem with, names the question and the rule, and never calls `uvicorn.run`; the committed script reaches it.

Names the builder must implement:

    intendora.web.routes.setup.START_CHECKS = [<function returning the script's problem lines>]
        the function calls `content.check_script(content.load_script())`; `serve` joins the lines into `a_start_check_failed`
        (r-split) and exits 2, printing them on stderr.

Choices of the tester:
  * The script is replaced by `content.load_script` being swapped (here, in every module that imported it by name), as the plan says.
  * The broken copy names a store field the database does not have (`settings.not_a_setting`) on one question. The line `check_script`
    already gives for it is `<question id> stores: a_question_stores_an_unknown_name settings.not_a_setting`.
"""

import copy
import json

import pytest
from support_setup_drafts_and_tools import SCRIPT, ScriptSwap

from conftest import DEMO, mod

BROKEN_QUESTION = "1.2"
RULE = "a_question_stores_an_unknown_name"
FIELD = "settings.not_a_setting"


@pytest.fixture
def swap():
    s = ScriptSwap()
    yield s
    s.restore()


@pytest.fixture
def run_spy(monkeypatch):
    """`uvicorn.run` replaced by a recorder: a serve that reaches it was allowed to listen."""
    calls = []
    monkeypatch.setattr(mod("web.app").uvicorn, "run", lambda *a, **kw: calls.append((a, kw)))
    return calls


@pytest.fixture
def served(tmp_path):
    """A store folder the service may serve: the demo grid, loaded and closed again."""
    path = tmp_path / "served"
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, json.loads(DEMO.read_text()))
    s.close()
    return path


def broken_script():
    script = copy.deepcopy(SCRIPT)
    for part in script["sessions"]:
        for q in part["questions"]:
            if q["id"] == BROKEN_QUESTION:
                q["stores"] = FIELD
    return script


def test_serve_exits_2_naming_the_question_and_the_rule_and_never_listens_on_a_broken_script(
    swap, run_spy, served, capsys
):
    swap.use(broken_script())
    assert mod("cli").main(["serve", "--store", str(served)]) == 2
    err = capsys.readouterr().err
    assert BROKEN_QUESTION in err and RULE in err and FIELD in err, err
    assert "a_start_check_failed" in err
    assert run_spy == []  # uvicorn.run was never called


def test_serve_reaches_uvicorn_with_the_committed_script(run_spy, served):
    """The twin (and a guard: it passes before the slice too). The shipped script is sound, so the service listens."""
    assert mod("cli").main(["serve", "--store", str(served)]) == 0
    assert len(run_spy) == 1


def test_the_start_check_is_the_script_check_and_nothing_else(swap):
    """Derived: the check is a registered START_CHECKS function; with the committed script it finds no problem, with the broken copy it finds that one."""
    checks = mod("web.routes.setup").START_CHECKS
    assert len(checks) == 1
    assert checks[0]() == []
    swap.use(broken_script())
    problems = checks[0]()
    assert len(problems) == 1 and problems[0].startswith(f"{BROKEN_QUESTION} ") and RULE in problems[0]
