"""finish-public slice: the README, facts only (no wording is pinned beyond the commands and names a person types)."""

import pathlib
import re
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
README = ROOT / "README.md"
RELEASE = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
ARCHIVE_FORM = f"archive/refs/tags/v{RELEASE}.tar.gz"
INSTALL_BASE = (
    "https://intendora.sursora.com/"  # redirects to the scripts at the repository root (public-host-allowed, 1 Dec)
)


def text():
    return README.read_text(encoding="utf-8")


def first_screen():
    """The Setup and run section: where the install lines and the AI route now live."""
    m = re.search(r"^## Setup and run\n(.*?)(?=^## )", text(), re.M | re.S)
    assert m, "the README has no '## Setup and run' section"
    return m.group(1)


def test_nothing_says_the_package_is_not_published_yet():
    t = text().lower()
    assert "once published" not in t and "(coming)" not in t and "until the package is on pypi" not in t


def test_no_command_installs_the_bare_package_name_from_an_index():
    t = text()
    assert not re.search(r"uv tool install intendora(?![\w@ /.-])", t), "bare `uv tool install intendora`"
    assert not re.search(r"uv tool install intendora\s*[`\n]", t)
    assert "pip install intendora" not in t
    # `uvx intendora` alone is right since the package is on PyPI (owner, 1 Dec); a `--from` still names an archive or a path.
    for m in re.finditer(r"uvx\b[^\n`]*\bintendora\b", t):
        line = m.group(0)
        if "--from" in line:
            assert "github.com/alexandrefed/intendora/archive" in line or "." in line.split("--from")[1].split()[0], (
                line
            )


def test_the_first_screen_has_both_one_line_installers():
    s = first_screen()
    assert INSTALL_BASE + "install.sh" in s and INSTALL_BASE + "install.ps1" in s


def test_the_first_screen_has_connect_and_the_one_message_and_never_share():
    """Plan 7 and decision 0017 point 2: the word `share` leaves the README; `intendora connect` and the one message stay."""
    s = first_screen()
    assert "intendora connect" in s
    assert "Set up my Intendora" in s
    assert not re.search(r"\bintendora share\b", s), "the first screen still names `intendora share`"


def test_the_manual_route_uses_the_archive_of_the_current_release():
    t = text()
    assert ARCHIVE_FORM in t, f"no manual route with {ARCHIVE_FORM}"
    for m in re.finditer(r"archive/refs/tags/v([\w.\-]+?)\.tar\.gz", t):
        assert m.group(1) == RELEASE, f"a manual route names release {m.group(1)}, the package is {RELEASE}"
    assert re.search(r"intendora @ https://github\.com/alexandrefed/intendora/archive/refs/tags/v", t)


def test_a_reference_or_commands_heading_follows_the_first_screen():
    t = text()
    after = t[len(first_screen()) :]
    heads = re.findall(r"^## (.+)$", after, re.M)
    assert any(re.search(r"Reference|Commands", h) for h in heads), heads


def test_the_first_screen_is_not_the_technical_part():
    s = first_screen()
    for technical in ("intendora-grid/1", "--allow-host", "INTENDORA_OAUTH_STATE_DIR", "--person-device"):
        assert technical not in s, technical
