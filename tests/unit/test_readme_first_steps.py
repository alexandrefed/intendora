"""The README's first steps for a person who has never opened a terminal (persona runs 02, 07, 08, 10; the checks are text checks).

The section read is "Setup and run" (the no-key demo first, then the AI route). The words looked for are plain ones (a program name, a place, a system), so the owner can reword around
them. The allowed twin pins that the first command and the one-line installers stay where the older checks put them.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
README = ROOT / "README.md"
UVX_LINE = "`uvx intendora`"  # backticked so `uvx intendora demo` is not mistaken for it
DEMO_LINE = "uv run intendora demo"
SH_LINE = "curl -LsSf https://intendora.sursora.com/install.sh | sh"


def start_here():
    m = re.search(r"^## Setup and run\n(.*?)(?=^## )", README.read_text(), re.M | re.S)
    assert m, "no 'Setup and run' section"
    return m.group(1)


def toggle(text, title):
    """The body of the fold whose summary starts with `title` (the README keeps one fold per computer)."""
    for m in re.finditer(r"<details[^>]*>\s*<summary>(.*?)</summary>(.*?)</details>", text, re.S):
        if re.sub(r"<[^>]+>", "", m.group(1)).strip().lower().startswith(title.lower()):
            return m.group(2)
    raise AssertionError(f"no fold '{title}' in Setup and run")


def outside_folds(text):
    return re.sub(r"<details.*?</details>", "", text, flags=re.S)


def test_the_readme_says_how_to_open_a_terminal_on_windows(tmp_path):
    """Red today (run 02): the section says "In a terminal" and never how to open one."""
    # Now one fold per computer: the fold "On Windows" must say it (Start menu, PowerShell), so a Mac user never reads it.
    body = toggle(start_here(), "On Windows")
    assert re.search(r"(Start menu|Start button|Windows key)[^\n]{0,120}(PowerShell|Terminal)", body), (
        "no line on opening PowerShell or Terminal in the Windows fold"
    )


def test_the_readme_says_how_to_open_a_terminal_on_macos():
    """Red today (run 02): same, for the Mac (Spotlight, or Applications then Utilities)."""
    body = toggle(start_here(), "On a Mac")
    assert re.search(r"(Spotlight|Command[- ]Space|Utilities)[^\n]{0,200}Terminal", body), (
        "no line on opening Terminal in the Mac fold"
    )


def test_a_linux_server_line_sits_under_the_uvx_line_and_gives_the_curl_installer():
    """Red today (run 08): `uvx: command not found` on a fresh server and the README's next line does not say the server one.

    Now inside the fold "On Linux, or a server you reached with ssh": the uvx line first, then the server paragraph with curl.
    """
    body = toggle(start_here(), "On Linux")
    at = body.find(UVX_LINE)
    assert at >= 0
    paragraphs = [p for p in re.split(r"\n\s*\n", body) if SH_LINE in p and re.search(r"server", p, re.IGNORECASE)]
    assert paragraphs, "no paragraph that names a Linux server and the curl installer"
    assert at < body.find(paragraphs[0]), "the server line is not under `uvx intendora`"
    assert re.search(r"Linux", paragraphs[0] + body)


def test_the_readme_lists_the_supported_systems():
    """Red today (run 10): nowhere does the README say which systems it runs on.

    Now one 'Supported' line in each computer's fold, so a person reads only theirs; together they name macOS, Linux and Windows and 64-bit.
    """
    section = start_here()
    lines = {
        name: re.search(r"Supported[^\n]*", toggle(section, name)) for name in ("On a Mac", "On Windows", "On Linux")
    }
    for name, found in lines.items():
        assert found, f"no 'Supported' line in the fold '{name}'"
    assert "macOS" in lines["On a Mac"].group(0)
    assert "Windows" in lines["On Windows"].group(0) and "64-bit" in lines["On Windows"].group(0)
    assert "Linux" in lines["On Linux"].group(0) and "64-bit" in lines["On Linux"].group(0)


def test_the_chatgpt_free_line_stands_beside_the_ai_list_and_not_in_a_fold():
    """Red today (run 07): "ChatGPT Free ... do not accept connectors" is only in a folded paragraph, found after a detour."""
    visible = outside_folds(start_here())
    paragraphs = [p for p in re.split(r"\n\s*\n", visible) if re.search(r"ChatGPT Free", p)]
    assert paragraphs, "the ChatGPT Free line is not outside the folds of Setup and run"
    assert re.search(r"connector", paragraphs[0], re.IGNORECASE), paragraphs[0]


def test_the_first_command_and_the_one_line_installers_are_still_there():
    """The allowed twin (passes today): the additions leave the first command and both installers in the section."""
    section = start_here()
    assert re.search(r"`([^`]+)`", section).group(1) == DEMO_LINE  # the no-key demo first
    assert UVX_LINE in section
    assert SH_LINE in section and "irm https://intendora.sursora.com/install.ps1 | iex" in section
