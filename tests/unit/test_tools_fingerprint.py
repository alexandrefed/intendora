"""The fingerprint of the connector's tool list: stable, changed by a tool's words, not by the order of the tools.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/unit/test_tools_fingerprint.py -q -p no:cacheprovider
"""

import dataclasses

from intendora import mcp


def tools():
    return mcp.load_tools("intendora.mcp")


def with_new_words(tool):
    def run(store, caller, **given):
        return tool.run(store, caller, **given)

    run.__doc__ = f"{tool.run.__doc__} And one more thing."
    return dataclasses.replace(tool, run=run)


def test_the_fingerprint_is_stable_across_two_calls():
    first, second = mcp.tools_fingerprint(tools()), mcp.tools_fingerprint(tools())
    assert first == second
    assert len(first) == 16 and set(first) <= set("0123456789abcdef")


def test_it_changes_when_one_tools_description_changes():
    before = tools()
    after = [with_new_words(before[0]), *before[1:]]
    assert mcp.tools_fingerprint(after) != mcp.tools_fingerprint(before)


def test_it_does_not_change_when_the_tools_come_in_another_order():
    before = tools()
    assert mcp.tools_fingerprint(list(reversed(before))) == mcp.tools_fingerprint(before)
