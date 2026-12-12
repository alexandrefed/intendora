"""The README's toggles under "Pick where your AI runs": what a person does for each kind of AI app, without the word `share`.

Plan 7 and decision 0017 point 2: the guided first run replaces `intendora share`, so the README never names it. The fold keeps the
cloud steps (as what the questions do for a web AI) and gains one short paragraph per place: a server, and another computer.
Wording is the writer's: each check pins a fact (a name, a command, a word a person looks for), not a sentence.
"""

import pathlib
import re

README = (pathlib.Path(__file__).resolve().parent.parent.parent / "README.md").read_text()


def fold():
    """What the README says for each place an AI runs: the toggles under "Pick where your AI runs", to the end of that section.

    REWRITTEN (the owner's layout of 12 Dec): the one fold "What it does for each AI app" became one toggle per place.
    """
    start = README.find("Pick where your AI runs")
    assert start >= 0, 'the README has no "Pick where your AI runs" line above its toggles'
    end = README.find("\n## ", start)
    body = README[start : end if end >= 0 else len(README)]
    assert body.count("<details>") >= 4, "the places an AI runs are no longer toggles"
    return body


def test_the_word_share_is_gone_from_the_whole_readme_and_the_fold_is_not():
    """Must-refuse first; must-allow beside it: the fold exists and still says how a web AI connects."""
    assert not re.search(r"\bintendora share\b", README), "the README still names `intendora share`"
    assert "--tailscale" not in README, "the README still names the old `--tailscale` flag"
    assert "ngrok" in fold()


def test_the_local_steps_stay():
    assert "intendora connect claude-code" in README and "Set up my Intendora" in README


def test_the_web_ai_steps_name_the_account_the_connector_and_every_app():
    body = fold()
    assert "ngrok" in body and "Tailscale" in body and "domain" in body
    assert re.search(r"connector", body, re.I)
    for app in ("Claude", "ChatGPT", "Gemini", "Grok", "Perplexity", "Le Chat"):
        assert app in body, f"{app} is not named in the web AI steps"
    for word in ("web", "phone"):
        assert word in body.lower()
    assert re.search(r"paid", body, re.I), "the ChatGPT paid-plan condition is not said"
    assert re.search(r"code", body, re.I), "the fold does not say where the sign-in code appears"


def test_a_server_has_its_paragraph_the_address_the_service_and_where_the_codes_appear():
    body = fold()
    assert re.search(r"\bserver\b|\bVPS\b", body)
    assert "Funnel" in body and "ngrok" in body, "a server's address: Tailscale Funnel or ngrok"
    assert re.search(r"own domain", body, re.I) and "Caddy" in body, "the own-domain route and its Caddy block"
    assert re.search(r"\bservice\b", body, re.I), "the service the questions can install"


def test_another_computer_has_its_paragraph_the_private_route_and_the_connect_command():
    body = fold()
    assert re.search(r"another computer|your network|second computer", body, re.I)
    assert re.search(r"private", body, re.I) and "Tailscale" in body
    assert re.search(r"uvx intendora connect <app> --to <address>", body), "the command to run on your own computer"
