"""The environment variables that exist only for the tests are named in `src/intendora/seams.py` and nowhere else in `src/`."""

import pathlib
import re

import pytest

SRC = pathlib.Path(__file__).resolve().parents[2] / "src" / "intendora"
SEAMS = SRC / "seams.py"
NAMES = re.findall(r'^[A-Z_]+ = "(INTENDORA_[A-Z_]+)"$', SEAMS.read_text(encoding="utf-8"), re.MULTILINE)


def test_the_module_holds_the_five_test_only_variables():
    assert sorted(NAMES) == [
        "INTENDORA_ADDRESS_CHECK_BASE",
        "INTENDORA_PROXY_SLOW_AFTER",
        "INTENDORA_SERVICE_HEALTH_WAIT",
        "INTENDORA_SHARE_START_COMMAND",
        "INTENDORA_TAILSCALE_APP_BINARY",
    ]


@pytest.mark.parametrize("name", NAMES)
def test_no_file_of_src_but_seams_names_it(name):
    named = [
        str(p.relative_to(SRC))
        for p in SRC.rglob("*")
        if p.is_file()
        and p != SEAMS
        and p.suffix in (".py", ".js", ".json", ".md")
        and name in p.read_text(encoding="utf-8", errors="ignore")
    ]
    assert named == [], f"{name} is read outside seams.py: {named}"
