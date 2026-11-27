"""The stop key is called Control-C everywhere a person reads it (on a Mac people mix it up with Command)."""

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OLD = "Ctrl" + "-C"
NEW = "Control-C"
STOP_LINE = "Press Control-C to stop (the Control key, also on a Mac)."


def src_files():
    return sorted(
        p
        for p in (ROOT / "src" / "intendora").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )


def test_no_readme_or_source_string_says_the_short_form():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    found = [str(ROOT / "README.md")] if OLD in readme else []
    found += [str(p) for p in src_files() if OLD in p.read_bytes().decode("utf-8", errors="ignore")]
    assert not found, f"still says the short form: {found}"


def test_the_readme_and_the_source_do_say_control_c():
    assert NEW in (ROOT / "README.md").read_text(encoding="utf-8"), "README no longer says how to stop"
    assert any(NEW in p.read_bytes().decode("utf-8", errors="ignore") for p in src_files())


def test_start_and_share_print_the_exact_stop_line():
    texts = {p.name: p.read_text(encoding="utf-8") for p in src_files() if p.suffix == ".py"}
    for name in ("cli.py", "share.py"):
        assert STOP_LINE in texts[name], f"{name} does not print the exact stop line"
