"""Reading setup script version 2 (format intendora-setup-sessions/2) in tests, without leaning on the code under test.

Importable from every test folder (the `tests` folder is on the path through `conftest`). It holds no assertion.

    approved_v2()                 the approved version 2.0 file, parsed: `sessions.json` once that holds 2.0, else `sessions-v2.json`
    parts(script)                 the top-level `sessions` list: one part each, in file order
    walk(script)                  `(part id, question)` for every question: a part's own, its branches', then the captures (part id None)
    owner_of(script)              `{question id: part id}`; a capture's owner is None
    question_index(script)        `{question id: question object}`
    answers_v2()                  the invented person's 182 answers (`tests/fixtures/rehearsal-answers-v2-shapes.json`)
"""

import json

from conftest import ROOT

CONTENT = ROOT / "src" / "intendora" / "content"
V2_ANSWERS = ROOT / "tests" / "fixtures" / "rehearsal-answers-v2-shapes.json"


def approved_v2():
    served = json.loads((CONTENT / "sessions.json").read_text(encoding="utf-8"))
    if str(served.get("version", "")).startswith("2."):
        return served
    return json.loads((CONTENT / "sessions-v2.json").read_text(encoding="utf-8"))


def parts(script):
    return script["sessions"]


def walk(script):
    for part in script["sessions"]:
        for question in part["questions"]:
            yield part["id"], question
        for branch in part.get("branches", []):
            for question in branch.get("questions", []):
                yield part["id"], question
    for capture in script.get("captures", []):
        yield None, capture


def owner_of(script):
    return {q["id"]: pid for pid, q in walk(script)}


def question_index(script):
    return {q["id"]: q for _, q in walk(script)}


def part(script, pid):
    return next(p for p in script["sessions"] if p["id"] == pid)


def answers_v2():
    return json.loads(V2_ANSWERS.read_text(encoding="utf-8"))["answers"]
