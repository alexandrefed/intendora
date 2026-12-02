"""Fix slice fix-ai-1, fault 3: the connector's rate limit is one bucket per connection. Written by the tester; the builder never edits tests/.

Today `intendora.mcp.build_mcp` gives FastMCP's `RateLimitingMiddleware` no `get_client_id`, so every caller shares one bucket: one AI's
burst refuses another's next call. Wanted: the bucket is per connection (the private token, or the signed-in connection). The numbers stay
as m-split pins them (5 a second, a burst of 20): `test_connector_package.py` still holds, and the twin here repeats its burst test.

Derived: raw MCP calls over the live app, as m-split's rate-limit test does, with two private-token connections on one store.
"""

import concurrent.futures
import json
import time

import support_connector_world
from support_connector_serve import open_session, raw_call, rpc

world = support_connector_world.world  # the fixture, shared with this slice's other connector tests
GUIDE = "The Intendora method guide"
BURST = 40  # more than the burst of 20, sent at once
CALLS = 12  # what the other connection then sends, well inside its own burst of 20 (two of which its handshake used)


def burst(live, token, session, first_id, count=BURST):
    """`count` calls of `read_method_guide` sent at once on one connection: `(allowed, refused)` message lists."""

    def one(n):
        return rpc(raw_call(live, token, "read_method_guide", first_id + n, session))

    with concurrent.futures.ThreadPoolExecutor(count) as pool:
        messages = list(pool.map(one, range(count)))
    refused = [m for m in messages if "error" in m and "rate limit" in json.dumps(m).lower()]
    allowed = [m for m in messages if "result" in m and not m["result"].get("isError")]
    assert len(refused) + len(allowed) == count, "a call was neither answered nor refused by the limit"
    return allowed, refused


def test_a_burst_from_one_connection_is_still_refused_with_the_same_thresholds(
    world,
):  # the twin: m-split's own pin, here too
    w = world()
    session = open_session(w.live, w.token)
    allowed, refused = burst(w.live, w.token, session, 100)
    assert len(refused) >= 10, (len(refused), len(allowed))
    assert len(allowed) >= 15, (len(refused), len(allowed))
    assert all(GUIDE in json.dumps(m) for m in allowed)


def test_one_connections_refused_burst_does_not_refuse_another_connections_next_calls(world):
    w = world()
    other_token, _ = w.another("Second")
    session_a = open_session(w.live, w.token)
    session_b = open_session(w.live, other_token)  # B's handshake is done before A's burst
    allowed_a, refused_a = burst(w.live, w.token, session_a, 100)
    assert len(refused_a) >= 10, (len(refused_a), len(allowed_a))  # A really did run into the limit
    # B's calls come at once, right after A's burst: from one shared bucket nearly all of them would be refused
    allowed_b, refused_b = burst(w.live, other_token, session_b, 500, CALLS)
    assert len(refused_b) == 0 and len(allowed_b) == CALLS, (len(allowed_b), len(refused_b))
    assert all(GUIDE in json.dumps(m) for m in allowed_b)  # a success is a real answer


def test_two_connections_each_get_a_whole_burst_of_their_own(world):
    w = world()
    other_token, _ = w.another("Second")
    session_a = open_session(w.live, w.token)
    session_b = open_session(w.live, other_token)
    allowed_a, _ = burst(w.live, w.token, session_a, 100, 18)  # 18 + the handshake is the whole burst of 20
    allowed_b, _ = burst(w.live, other_token, session_b, 500, 18)
    assert len(allowed_a) == 18 and len(allowed_b) == 18, (len(allowed_a), len(allowed_b))


def test_the_connection_that_ran_into_the_limit_is_still_limited_while_the_other_is_not(world):
    w = world()
    other_token, _ = w.another("Second")
    session_a = open_session(w.live, w.token)
    session_b = open_session(w.live, other_token)
    _, refused_a = burst(w.live, w.token, session_a, 100)
    assert refused_a
    again = [
        rpc(raw_call(w.live, w.token, "read_method_guide", 900 + n, session_a)) for n in range(4)
    ]  # A straight after its own burst
    assert any("error" in m and "rate limit" in json.dumps(m).lower() for m in again), (
        again
    )  # at 5 a second, not all four get through
    fine = rpc(raw_call(w.live, other_token, "read_method_guide", 901, session_b))
    assert "result" in fine and not fine["result"].get("isError"), fine


def test_calls_one_after_another_on_two_connections_are_not_limited(world):  # the twin
    w = world()
    other_token, _ = w.another("Second")
    sessions = [(w.token, open_session(w.live, w.token)), (other_token, open_session(w.live, other_token))]
    for n in range(10):
        for token, session in sessions:
            message = rpc(raw_call(w.live, token, "read_method_guide", 200 + n, session))
            assert "result" in message and not message["result"].get("isError"), (n, message)
        time.sleep(0.02)
