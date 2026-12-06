"""The silenced lint findings may only go down: `scripts/suppressions.py` counts them and `scripts/suppressions.json` holds the limits.

The limits are read from the file, so a stream that removes suppressions lowers the file and nothing here needs editing.
"""

import importlib.util
import json
from pathlib import Path

MARK = "no" + "qa"  # spelled in two parts so this file is not itself counted
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "suppressions.py"


def load():
    spec = importlib.util.spec_from_file_location("suppressions", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_app_is_within_its_limits(capsys):
    assert load().main([]) == 0, capsys.readouterr().out


def test_a_count_above_its_limit_fails(tmp_path, capsys):
    module = load()
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text(f"x = 1  # {MARK}: E501\ny = 2  # {MARK}: E501\n")
    limits = tmp_path / "limits.json"
    limits.write_text(json.dumps({MARK: 1, "biome_ignore": 0}))
    module.LIMITS = limits
    assert module.main([str(tmp_path)]) == 1
    assert "above limit" in capsys.readouterr().out
    limits.write_text(json.dumps({MARK: 2, "biome_ignore": 0}))
    assert module.main([str(tmp_path)]) == 0
