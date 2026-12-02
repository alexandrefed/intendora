"""The connector instructions tell the AI to read the script first whenever the person mentions a review or their setup, so a waiting setup part
comes before the review's own steps. Written by the lead.

The fault, seen in the rehearsal of 30 Nov (part 2b, day 7): "Let's do my weekly review" made ChatGPT invent its own review; only "What's next
for my Intendora setup?" made it read the waiting part, because the instructions said what the read returns but not when to call it.
"""

from pathlib import Path

import pytest

CONTENT = Path(__file__).resolve().parents[2] / "src" / "intendora" / "content"


@pytest.mark.parametrize("name", ["connector.md", "connector-v2.md"])
def test_a_review_or_the_setup_means_read_the_script_first(name):
    text = " ".join((CONTENT / name).read_text().split())
    # one step at a time (30 Nov): the rule is the loop's first step; the waiting part itself is the step the read answers
    assert "Whenever the person talks to you, above all about a review or their setup, read first." in text
