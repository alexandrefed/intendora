"""The one predicate every browser helper uses for "a write of the person's". Written by the tester; the builder never edits tests/. Pure: no browser needed."""

import pytest
from support_writes import is_persons_write


@pytest.mark.parametrize(
    "method,url,expected",
    [
        ("POST", "http://127.0.0.1:1234/api/ops/record_event", True),
        ("POST", "/api/ops/record_event?centre=g-meals", True),
        ("POST", "/api/ops/reverse_event", True),
        ("POST", "/api/ops/note_shown", False),  # the page's own note (AD-21): not a write by the person
        ("POST", "http://127.0.0.1:1234/api/ops/note_shown?x=1", False),
        ("POST", "/api/ops/note_shown_later", True),  # a different operation that merely starts with the same letters
        ("GET", "/api/ops/record_event", False),
        ("POST", "/api/day", False),
    ],
)
def test_only_a_post_to_an_operation_other_than_note_shown_is_the_persons_write(method, url, expected):
    assert is_persons_write(method, url) is expected
