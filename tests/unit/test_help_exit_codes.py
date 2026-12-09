"""`intendora --help` lists the exit codes, and each listed code is the one the code returns."""

import json
import re

from test_help_start_here import group, intendora

from conftest import day_grid
from intendora import guide
from intendora.cli import common
from intendora.share import base
from intendora.store import open_store

CODES = {
    "0": "done",
    "1": "stopped by itself",
    "2": "needs setup or refused",
    "5": "store held",
    "130": "stopped at a question",
}


def listed(text):
    out = {}
    for line in group(text, "Exit codes").splitlines():
        m = re.match(r"^\s+(\d+)\s{2,}(\S.*?)\s*$", line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def test_the_help_lists_the_five_exit_codes_in_their_words(tmp_path):
    proc = intendora(tmp_path, "--help")
    assert proc.returncode == 0, proc.stderr
    assert listed(proc.stdout) == CODES


def test_the_constants_behind_the_listed_codes(tmp_path):
    assert (base.EXIT_STOPPED, common.EXIT_REFUSED, common.EXIT_LOCKED, guide.EXIT_STOPPED) == (1, 2, 5, 130)


def test_code_2_is_what_a_refused_command_returns(tmp_path):
    bad = tmp_path / "grid.json"
    bad.write_text(json.dumps({"not": "a grid"}))
    assert intendora(tmp_path, "check", str(bad)).returncode == 2


def test_code_5_is_what_a_command_returns_when_the_store_is_held(tmp_path):
    grid = tmp_path / "grid.json"
    grid.write_text(json.dumps(day_grid()))
    path = tmp_path / "store"
    store = open_store(path)
    try:
        assert intendora(tmp_path, "load", str(grid), "--store", str(path)).returncode == 5
    finally:
        store.close()
