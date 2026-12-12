"""The README tells a person the one message and each local app's exact command, in Setup and run (plan 7, decision 0017).

`## Use it with your AI` and `intendora share` are gone; the local apps and the web AIs now sit in Setup and run, in the fold
"What it does for each AI app". Written by the tester; the builder never edits tests/.
"""

import pathlib
import re

import pytest

README = pathlib.Path(__file__).resolve().parent.parent.parent / "README.md"
APPS = {
    "Claude Code": "intendora connect claude-code",
    "Claude Desktop": "intendora connect claude-desktop",
    "Cursor": "intendora connect cursor",
    "VS Code": "intendora connect vscode",
    "Gemini CLI": "intendora connect gemini-cli",
}


def readme():
    return README.read_text(encoding="utf-8")


def setup_and_run():
    m = re.search(r"^## Setup and run\s*\n(.*?)(?=^## )", readme(), re.M | re.S)
    assert m, "the README has no '## Setup and run' section"
    return m.group(1)


def fold():
    for m in re.finditer(r"<details[^>]*>\s*<summary>(.*?)</summary>(.*?)</details>", setup_and_run(), re.S):
        if "what it does for each ai app" in m.group(1).lower():
            return m.group(2)
    raise AssertionError('Setup and run has no fold "What it does for each AI app"')


def web_fold():
    for m in re.finditer(r"<details[^>]*>\s*<summary>(.*?)</summary>(.*?)</details>", setup_and_run(), re.S):
        if "an ai app on the web" in re.sub(r"<[^>]+>", "", m.group(1)).lower():
            return m.group(2)
    raise AssertionError('Setup and run has no fold "An AI app on the web or your phone"')


def test_setup_and_run_comes_before_the_commands():
    text = readme()
    assert text.index("## Setup and run") < text.index("## Commands")


@pytest.mark.parametrize("app", sorted(APPS))
def test_each_local_app_is_listed_with_its_exact_command(app):
    """The app's name, and its connect key: the full command, or the key in backticks in the paragraph of `intendora connect`."""
    body = setup_and_run()
    command = APPS[app]
    key = command.rsplit(" ", 1)[1]
    paragraph = next((b for b in body.split("\n\n") if "`intendora connect " in b), "")
    assert app in body, app
    assert f"`{command}`" in body or f"`{key}`" in paragraph, (app, command)
    assert "`intendora connect " in paragraph, (
        "no paragraph in Setup and run names an `intendora connect <app>` command"
    )


def test_it_gives_the_one_message():
    assert "Set up my Intendora" in setup_and_run()


def test_the_web_ais_are_named_in_the_fold_and_share_is_nowhere():
    # The web AIs sit in the fold "An AI app on the web or your phone"; ChatGPT Free and Copilot in the line above the folds.
    body = web_fold() + setup_and_run()
    for cloud in ("Claude", "ChatGPT", "Gemini", "Grok"):
        assert cloud in body, cloud
    assert "(coming)" not in readme()
    assert not re.search(r"\bintendora share\b", readme())
    assert "ChatGPT Free" in body and "Copilot" in body


def test_the_checks_fail_on_a_readme_without_them():
    """Twin: the section and share checks really fail on a README that lacks the fold or still has share."""
    with pytest.raises(AssertionError):
        assert re.search(r"^## Setup and run\s*\n(.*?)(?=^## )", "# Intendora\n\n## Commands\n", re.M | re.S), "missing"
    assert re.search(r"\bintendora share\b", "run `intendora share` now")
