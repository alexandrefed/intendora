"""Brief 6, tester first: the shared pieces of `test_characterise_<function>.py`. Written by the tester; the builder never edits tests/.

A characterisation test calls a function at its ENTRY POINT (the operation or request a caller makes), once per case, and compares the whole answer with the answer
RECORDED from the code as it stood before the split. The expected answers are data in each test file (`EXPECTED`, between the markers `BEGIN RECORDED` and
`END RECORDED`); they are written by `characterise_record.py` running the current code, never typed. The only thing a person decides is which cases exist.

An answer is `{"returned": ...}` for a success, or `{"refused": {"code", "rule", "path"}}` for an `OpError`. Ids made at run time (`e-01m8...`) are
replaced by `<id1>`, `<id2>` in order of appearance, so two answers that name the same thing still say so.
"""

import ast
import inspect
import re
import textwrap

from intendora.ops import OpError

RUN_ID = re.compile(
    r"(?<![\w-])[a-z]{1,6}-(?:0[0-9a-z]{14,}|[0-9a-z]{8})(?![\w-])"
)  # `e-01m8pcc73h2zv68z`, `p-te110qmb`, `n-nzq3gyv5`


def _fixed_ids():
    """The ids the day grid names itself (`h-weekdays` is as long as a made id and must stay as it is)."""
    from conftest import day_grid

    return {n["id"] for n in day_grid()["nodes"]}


FIXED = _fixed_ids()


def normalise(value, seen=None):
    """`value` with every run-time id replaced by `<idN>`, the same id by the same N."""
    seen = {} if seen is None else seen

    def swap(text):
        return RUN_ID.sub(
            lambda m: m.group(0) if m.group(0) in FIXED else seen.setdefault(m.group(0), f"<id{len(seen) + 1}>"), text
        )

    if isinstance(value, str):
        return swap(value)
    if isinstance(value, dict):
        return {swap(str(k)): normalise(v, seen) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalise(v, seen) for v in value]
    return value


def settled(out):
    """A write result with the lists the service builds in no fixed order put in one: `patch.nodes` by title and type, `patch.cells` by cell. Nothing else is touched."""
    patch = out.get("patch") if isinstance(out, dict) else None
    if isinstance(patch, dict):
        patch = dict(patch)
        if isinstance(patch.get("nodes"), list):
            patch["nodes"] = sorted(
                patch["nodes"], key=lambda n: (str(n.get("title")), str(n.get("type")), str(n.get("node_id")))
            )
        if isinstance(patch.get("cells"), list):
            patch["cells"] = sorted(patch["cells"], key=lambda c: str(c.get("cell")))
        out = {**out, "patch": patch}
    return out


def answer_of(call):
    """Run `call()`: `{"returned": normalised}` or `{"refused": {...}}` for an OpError. Anything else is a failure of the test, not an answer."""
    try:
        out = call()
    except OpError as exc:
        return {"refused": {"code": exc.code, "rule": exc.rule, "path": exc.path}}
    return {"returned": normalise(settled(out))}


def rules_in(*functions):
    """Every refusal rule id a function can name: the first argument of `Invalid`, `Refused`, `NotFound`, `Waits`, `Conflict` or `Unavailable` in its source and
    in the module-level functions of the same module it calls, followed to any depth. Text built with an f-string is kept as written (`{name}_is_text`)."""
    found, todo, done = set(), list(functions), set()
    while todo:
        fn = todo.pop()
        if fn in done:
            continue
        done.add(fn)
        tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
        module = inspect.getmodule(fn)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
            if name in ("Invalid", "Refused", "NotFound", "Waits", "Conflict", "Unavailable") and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    found.add(first.value)
                elif isinstance(first, ast.JoinedStr):
                    found.add(
                        "".join(
                            p.value if isinstance(p, ast.Constant) else "{" + ast.unparse(p.value) + "}"
                            for p in first.values
                        )
                    )
            target = getattr(module, node.func.id, None) if isinstance(node.func, ast.Name) else None
            if inspect.isfunction(target) and target.__module__ == fn.__module__:
                todo.append(target)
    return found


def rules_answered(expected):
    """The rule ids that the recorded answers refuse with."""
    return {a["refused"]["rule"] for a in expected.values() if "refused" in a}


def unreached(rules, answered, excused=()):
    """The rules in `rules` that no answer refuses with. A rule written as an f-string (`{name}_is_text`) is reached by any answer that fits it."""
    out = set()
    for rule in rules:
        if rule in excused:
            continue
        pattern = re.compile("^" + re.sub(r"\\\{[^}]*\\\}", "[a-z0-9_]+", re.escape(rule)) + "$")
        if not any(pattern.match(a) for a in answered):
            out.add(rule)
    return out
