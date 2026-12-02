"""Brief 6, tester first: records the answers of `test_characterise_<function>.py` from the code as it stands, and writes them into the test file.

    uv run python tests/service/characterise_record.py record_event      (the name after `test_characterise_`)

It imports the test module, runs every case in `CASES` (`record_all()`), and replaces what lies between `# BEGIN RECORDED` and `# END RECORDED` with `EXPECTED = {...}` and
`RULES = [...]` (the refusal rules the function can name, found by reading its source; `UNREACHED` lists the ones no case reaches and why). The expected answers are therefore the
current code's, not a person's. Run it again only to re-record on purpose, in a reviewed change.
"""

import importlib
import pathlib
import pprint
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))


def main(name):
    module = importlib.import_module(f"test_characterise_{name}")
    recorded = module.record_all()
    rules = sorted(module.rules_of_the_function())
    block = (
        "# BEGIN RECORDED\n"
        f"EXPECTED = {pprint.pformat(recorded, width=140, sort_dicts=False)}\n\n"
        f"RULES = {pprint.pformat(rules, width=140)}\n"
        "# END RECORDED\n"
    )
    path = HERE / f"test_characterise_{name}.py"
    text = path.read_text()
    start, end = text.index("# BEGIN RECORDED"), text.index("# END RECORDED") + len("# END RECORDED\n")
    path.write_text(text[:start] + block + text[end:])
    answered = {a["refused"]["rule"] for a in recorded.values() if "refused" in a}
    from support_characterise import unreached

    missing = sorted(unreached(rules, answered, module.UNREACHED))
    sys.stdout.write(
        f"{name}: {len(recorded)} cases, {sum('returned' in a for a in recorded.values())} successes, {sum('refused' in a for a in recorded.values())} refusals\n"
    )
    sys.stdout.write(f"rules no case reaches: {missing or 'none'}\n")


if __name__ == "__main__":
    main(sys.argv[1])
