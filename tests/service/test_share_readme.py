"""The README's "Use it with your AI" section tells the cloud steps for `intendora share`."""

import pathlib
import re

README = (pathlib.Path(__file__).resolve().parent.parent.parent / "README.md").read_text()


def section():
    m = re.search(r"^## Use it with your AI\n(.*?)(?=^## )", README, re.S | re.M)
    assert m, "the README has no 'Use it with your AI' section"
    return m.group(1)


def test_the_local_steps_stay():
    body = section()
    assert "intendora connect claude-code" in body and "Set up my Intendora" in body


def test_the_coming_wording_is_gone_from_the_readme():
    assert "(coming)" not in README
    assert "intendora share" in section()


def test_the_cloud_steps_name_the_account_the_connector_and_every_app():
    body = section()
    assert "ngrok" in body and "static domain" in body
    assert re.search(r"connector named .?Intendora", body)
    for app in ("Claude", "ChatGPT", "Gemini", "Grok", "Perplexity", "Le Chat"):
        assert app in body, f"{app} is not named in the cloud steps"
    for word in ("web", "desktop", "mobile"):
        assert word in body.lower()
    assert re.search(r"paid", body, re.I), "the ChatGPT paid-plan condition is not said"
    assert "--tailscale" in body
