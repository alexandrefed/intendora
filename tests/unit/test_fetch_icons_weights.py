"""scripts/fetch_icons.py writes the bold file as before and, with `--weight duotone`, the duotone file; a missing icon writes nothing.

Run:  uv run pytest -q -p no:cacheprovider tests/unit/test_fetch_icons_weights.py

Contract (derived):
  * `--weight duotone --from-dir D` reads `<name>-duotone.svg` for every name in NAMES and writes a header that says "duotone weight".
  * A missing file exits 1, names the icon on stderr and writes no file at all.
  * With no `--weight`, fed the bold files, the file is byte-identical to the committed icons.js.
"""

import importlib.util
import re

from conftest import ROOT

STATIC = ROOT / "src" / "intendora" / "web" / "static" / "js"


def script():
    spec = importlib.util.spec_from_file_location("fetch_icons_weights", ROOT / "scripts" / "fetch_icons.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def committed():
    return (STATIC / "icons.js").read_text()


def unjs(text):
    return text.replace("\\n", "\n").replace("\\'", "'").replace("\\\\", "\\")


def bold_dir(tmp_path, weight="bold", names=None):
    """A scratch folder of fake svg files made from the committed icons.js, plus its LICENSE."""
    head = committed().split(" */")[0]
    licence = "\n".join(re.sub(r"^ \* ?", "", ln) for ln in head.splitlines()[2:])
    (tmp_path / "LICENSE").write_text(licence)
    held = dict(re.findall(r"'([a-z0-9-]+)':\s*'(.*?)',?\n", committed()))
    for name in names if names is not None else held:
        (tmp_path / f"{name}-{weight}.svg").write_text(f'<svg viewBox="0 0 256 256">{unjs(held[name])}</svg>')
    return tmp_path


def test_no_weight_is_byte_identical_to_the_committed_file(tmp_path):
    (tmp_path / "in").mkdir()
    src = bold_dir(tmp_path / "in")
    out = tmp_path / "out.js"
    assert script().main(["--from-dir", str(src), "--out", str(out)]) == 0
    assert out.read_text() == committed()


def test_the_bold_weight_given_by_name_is_the_same_file(tmp_path):
    (tmp_path / "in").mkdir()
    src = bold_dir(tmp_path / "in")
    out = tmp_path / "out.js"
    assert script().main(["--weight", "bold", "--from-dir", str(src), "--out", str(out)]) == 0
    assert out.read_text() == committed()


def test_duotone_reads_the_duotone_files_and_says_so_in_the_header(tmp_path):
    (tmp_path / "in").mkdir()
    src = bold_dir(tmp_path / "in", weight="duotone")
    out = tmp_path / "duo.js"
    assert script().main(["--weight", "duotone", "--from-dir", str(src), "--out", str(out)]) == 0
    text = out.read_text()
    assert "duotone weight" in text.splitlines()[0] and "bold weight" not in text
    assert "MIT License" in text
    assert set(re.findall(r"^  '([a-z0-9-]+)':", text, re.M)) == set(script().NAMES)


def test_a_missing_duotone_icon_exits_one_and_writes_nothing(tmp_path, capsys):
    (tmp_path / "in").mkdir()
    names = [n for n in script().NAMES if n != "kanban"]
    src = bold_dir(tmp_path / "in", weight="duotone", names=names)
    out = tmp_path / "duo.js"
    assert script().main(["--weight", "duotone", "--from-dir", str(src), "--out", str(out)]) == 1
    assert not out.exists()
    assert "kanban" in capsys.readouterr().err


def test_a_bold_file_is_not_taken_for_a_duotone_one(tmp_path):
    (tmp_path / "in").mkdir()
    src = bold_dir(tmp_path / "in", weight="bold")
    out = tmp_path / "duo.js"
    assert script().main(["--weight", "duotone", "--from-dir", str(src), "--out", str(out)]) == 1
    assert not out.exists()
