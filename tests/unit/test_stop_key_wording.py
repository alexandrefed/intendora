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


# ---- the installers (release 0.1.1): `intendora start` prints the stop key, so the installers must not say it too

INSTALLERS = {"install.sh": ROOT / "install.sh", "install.ps1": ROOT / "install.ps1"}
STARTING_LINE = "Starting Intendora. To start it later, run: intendora start"
RELEASE_FOR_THIS_SLICE = "0.1.1"


def installer_text(name):
    return INSTALLERS[name].read_text(encoding="utf-8")


def test_neither_installer_says_the_short_form_of_the_stop_key():
    found = [n for n in INSTALLERS if OLD in installer_text(n)]
    assert not found, f"still says the short form: {found}"


def test_each_installer_prints_the_exact_starting_line():
    for name in INSTALLERS:
        lines = [ln for ln in installer_text(name).splitlines() if "Starting Intendora" in ln]
        assert len(lines) == 1, f"{name}: expected one 'Starting Intendora' line, found {lines}"
        assert STARTING_LINE in lines[0], f"{name}: wrong line: {lines[0]}"
        # the line carries no stop key: exactly the sentence, then the closing quote of the command
        assert lines[0].rstrip().rstrip("\"'").endswith(STARTING_LINE), f"{name}: extra words after the line: {lines[0]}"


def test_neither_installer_mentions_a_stop_key_at_all():
    for name in INSTALLERS:
        low = installer_text(name).lower()
        for word in ("control-c", "ctrl", "press ", "to stop"):
            assert word not in low, f"{name} mentions a stop key ({word!r})"


def test_the_installers_still_end_by_starting_the_app():
    # must-allow beside the refusals: a script emptied of the line would pass the checks above
    assert "intendora start" in installer_text("install.sh")
    assert "intendora start" in installer_text("install.ps1")


def test_the_release_is_0_1_1():
    import tomllib

    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert version == RELEASE_FOR_THIS_SLICE, version


def test_both_installers_pin_the_same_release_as_pyproject():
    import re

    sh = re.search(r'^INTENDORA_RELEASE="([^"]+)"', installer_text("install.sh"), re.M)
    ps1 = re.search(r'^\$IntendoraRelease = "([^"]+)"', installer_text("install.ps1"), re.M)
    assert sh and ps1, "release constants not found"
    assert sh.group(1) == RELEASE_FOR_THIS_SLICE, f"install.sh pins {sh.group(1)}"
    assert ps1.group(1) == RELEASE_FOR_THIS_SLICE, f"install.ps1 pins {ps1.group(1)}"
