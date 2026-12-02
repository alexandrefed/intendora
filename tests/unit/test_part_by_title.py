"""An AI may name a part by its title or label, as the person reads it, not only by its id. Written by the lead.

The fault, seen in the rehearsal of 30 Nov (part 2b, day 36): asked for this month's choice, ChatGPT got "did not recognise the session name":
the tools took only the id (`month-choice`), and the person and the AI know the part as `This month's choice`.
"""

import pytest

from conftest import mod
from intendora import content


@pytest.mark.parametrize(
    "name", ["month-choice", "This month's choice", "this month's choice", "First monthly revision · 2 of 3"]
)
def test_a_part_is_found_by_its_id_its_title_or_its_label(name):
    part = mod("ops.setup_position").part_of(content.load_script(), name)
    assert part is not None and part["id"] == "month-choice", name  # must-match


def test_a_name_that_is_no_part_is_still_none():
    assert mod("ops.setup_position").part_of(content.load_script(), "the monthly thing") is None  # twin
