"""Own sign-in, slice signin-code: `intendora.signin.OwnSignin` (settings) and `intendora.signin.code.CodeBook` (the one-time code).

Written by the tester; the builder never edits tests/.

Names the tests expect the builder to implement (the own-sign-in spec, sections 2.4 and 3):

    intendora.signin                 OwnSignin(base_url, state_dir, show=<prints one line, flushed>, redirect_hosts=DEFAULT_REDIRECT_HOSTS,
                                               clock=time.time), a frozen dataclass
                                     DEFAULT_REDIRECT_HOSTS (the 11 hosts), PAIRING_APPROVES_WRITES is True, SCOPE == "intendora"
    intendora.signin.code            CodeBook(show, clock)
                                     .issue(txn_id, client_id, label) -> (status, seconds)   "shown" | "live" | "wait"
                                     .check(txn_id, text)             -> (status, tries_left) "ok" | "wrong" | "spent" | "none"
                                     .forget(txn_id)
                                     CODE_SECONDS = 600, MAX_WRONG = 5, CODES_PER_CLIENT_PER_HOUR = 3, CODES_PER_HOUR = 30, ALPHABET
                                     the module uses `hmac.compare_digest` (reached as `intendora.signin.code.hmac`)
    the shown line is exactly f"Sign-in code for {label}: {code} (works once, for 10 minutes)" with code as XXXX-XXXX

Imports happen inside the tests so a missing package fails each test on its own.
Invented values carry DO-NOT-LEAK so the no-secret checks can find them.
"""

import collections
import dataclasses
import logging
import re
import time

import pytest

LABEL = "ChatGPT (chatgpt.com)"
LINE = re.compile(
    r"^Sign-in code for (?P<label>.+): (?P<code>[A-HJKMNP-TV-Z2-9]{4}-[A-HJKMNP-TV-Z2-9]{4}) \(works once, for 10 minutes\)$"
)
HOUR = 3600


class _Any:
    """Equal to anything: the tries-left value on "ok" is not pinned by the spec."""

    def __eq__(self, other):
        return True

    def __repr__(self):
        return "<anything>"


_ANY = _Any()


def code_mod():
    import importlib

    return importlib.import_module("intendora.signin.code")


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


class Rig:
    """A CodeBook on an injected clock whose `show` lines are kept."""

    def __init__(self, clock=None):
        self.lines = []
        self.clock = clock or Clock()
        self.book = code_mod().CodeBook(self.lines.append, self.clock)

    def code_of(self, line):
        found = LINE.match(line)
        assert found, f"not a sign-in code line: {line!r}"
        return found.group("code")

    def issue(self, txn="txn-A", client="client-A", label=LABEL):
        before = len(self.lines)
        result = self.book.issue(txn, client, label)
        shown = self.lines[before:]
        return result, shown

    def issue_code(self, txn="txn-A", client="client-A", label=LABEL):
        """Issue and return the code that was printed."""
        (status, _), shown = self.issue(txn, client, label)
        assert status == "shown" and len(shown) == 1, (status, shown)
        return self.code_of(shown[0])


def wrong_of(code):
    """A string that is certainly not `code` (one character changed), still in the right shape."""
    first = "A" if code[0] != "A" else "B"
    return first + code[1:]


# ---------------------------------------------------------------- settings: intendora.signin


def test_the_module_constants_are_pinned():
    import intendora.signin as signin

    # The hosts come from the research "Which redirect addresses the AI apps use when they sign in to a remote MCP server" (27 Nov 2026).
    assert signin.DEFAULT_REDIRECT_HOSTS == (
        "claude.ai",
        "claude.com",
        "chatgpt.com",
        "oauth-redirect.googleusercontent.com",
        "vertexaisearch.cloud.google.com",
        "grok.com",
        "console.x.ai",
        "perplexity.ai",
        "www.perplexity.ai",
        "enterprise.perplexity.ai",
        "callback.mistral.ai",
    )
    assert signin.PAIRING_APPROVES_WRITES is True
    assert signin.SCOPE == "intendora"


def test_code_module_constants_are_pinned():
    c = code_mod()
    assert c.CODE_SECONDS == 600
    assert c.MAX_WRONG == 5
    assert c.CODES_PER_CLIENT_PER_HOUR == 3
    assert c.CODES_PER_HOUR == 30
    assert c.ALPHABET == "ABCDEFGHJKMNPQRSTVWXYZ23456789"


def test_own_signin_is_a_frozen_dataclass_with_the_named_defaults(tmp_path):
    import intendora.signin as signin

    assert dataclasses.is_dataclass(signin.OwnSignin)
    settings = signin.OwnSignin(base_url="https://pair.example.org", state_dir=tmp_path / "signin")
    assert settings.base_url == "https://pair.example.org"
    assert settings.state_dir == tmp_path / "signin"
    assert settings.redirect_hosts == signin.DEFAULT_REDIRECT_HOSTS
    assert settings.clock is time.time
    assert callable(settings.show)
    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.base_url = "https://other.example.org"
    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.show = print
    # twin: the settings given are the settings kept (a frozen class that ignored its arguments would pass the checks above)
    seen = []
    mine = signin.OwnSignin(
        base_url="http://127.0.0.1:9",
        state_dir=tmp_path,
        show=seen.append,
        redirect_hosts=("example.org",),
        clock=lambda: 7.0,
    )
    assert mine.redirect_hosts == ("example.org",) and mine.clock() == 7.0
    mine.show("x")
    assert seen == ["x"]


def test_the_default_show_prints_one_flushed_line(tmp_path, capsys):
    import intendora.signin as signin

    settings = signin.OwnSignin(base_url="https://pair.example.org", state_dir=tmp_path)
    settings.show("hello DO-NOT-LEAK")
    assert capsys.readouterr().out == "hello DO-NOT-LEAK\n"


# ---------------------------------------------------------------- 1. the shown line


def test_the_shown_line_has_the_exact_shape():
    rig = Rig()
    (status, _), shown = rig.issue()
    assert status == "shown"
    assert len(shown) == 1
    assert re.match(
        r"^Sign-in code for ChatGPT \(chatgpt\.com\): [A-HJKMNP-TV-Z2-9]{4}-[A-HJKMNP-TV-Z2-9]{4} \(works once, for 10 minutes\)$",
        shown[0],
    )
    code = rig.code_of(shown[0])
    assert shown[0] == f"Sign-in code for {LABEL}: {code} (works once, for 10 minutes)"


def test_the_label_is_whatever_the_caller_names():
    rig = Rig()
    (status, _), shown = rig.issue(label="Claude (claude.ai)")
    assert status == "shown"
    assert shown[0].startswith("Sign-in code for Claude (claude.ai): ")


# ---------------------------------------------------------------- 2. what the person may type


@pytest.mark.parametrize(
    "variant",
    [
        lambda c: c,
        lambda c: c.lower(),
        lambda c: c.replace("-", ""),
        lambda c: c.replace("-", "").lower(),
        lambda c: f" {c[:2]} {c[2:4]} - {c[5:7]} {c[7:]} ",
        lambda c: c[:4] + " " + c[5:],
    ],
    ids=["as-shown", "lower", "no-dash", "lower-no-dash", "spaces-everywhere", "space-for-dash"],
)
def test_the_typed_code_is_accepted_in_any_of_these_forms(variant):
    rig = Rig()
    code = rig.issue_code()
    assert rig.book.check("txn-A", variant(code)) == ("ok", _ANY)


def test_a_different_code_in_the_same_forms_is_still_wrong():
    rig = Rig()
    code = rig.issue_code()
    bad = wrong_of(code)
    assert rig.book.check("txn-A", bad.lower().replace("-", ""))[0] == "wrong"
    assert rig.book.check("txn-A", f" {bad} ")[0] == "wrong"
    assert rig.book.check("txn-A", "")[0] == "wrong"
    # twin: the real code still works afterwards
    assert rig.book.check("txn-A", code)[0] == "ok"


# ---------------------------------------------------------------- 3. single use


def test_a_code_works_once():
    rig = Rig()
    code = rig.issue_code()
    assert rig.book.check("txn-A", code)[0] == "ok"
    assert rig.book.check("txn-A", code) == ("none", 0)


def test_a_sign_in_that_never_had_a_code_is_none():
    rig = Rig()
    assert rig.book.check("txn-never", "ABCD-EFGH")[0] == "none"
    # twin: a sign-in that has one is not none
    code = rig.issue_code("txn-B", "client-B")
    assert rig.book.check("txn-B", code)[0] == "ok"


def test_forget_drops_the_code_and_only_that_sign_in():
    rig = Rig()
    code_a = rig.issue_code("txn-A", "client-A")
    code_b = rig.issue_code("txn-B", "client-B")
    rig.book.forget("txn-A")
    assert rig.book.check("txn-A", code_a)[0] == "none"
    assert rig.book.check("txn-B", code_b)[0] == "ok"
    rig.book.forget("txn-never-existed")  # must not raise


# ---------------------------------------------------------------- 4. ten minutes


def test_the_code_works_at_599_seconds_and_not_at_600():
    rig = Rig()
    code = rig.issue_code("txn-A", "client-A")
    other = rig.issue_code("txn-B", "client-B")
    rig.clock.now += 599
    assert rig.book.check("txn-A", code)[0] == "ok"
    rig.clock.now += 1  # the second sign-in is now exactly 600 s old
    assert rig.book.check("txn-B", other) == ("none", 0)


def test_an_expired_sign_in_can_be_given_a_new_code():
    rig = Rig()
    first = rig.issue_code()
    rig.clock.now += 600
    (status, _), shown = rig.issue()
    assert status == "shown" and len(shown) == 1
    second = rig.code_of(shown[0])
    assert rig.book.check("txn-A", first if first != second else wrong_of(first))[0] == "wrong"
    assert rig.book.check("txn-A", second)[0] == "ok"


# ---------------------------------------------------------------- 5. five wrong tries


def test_five_wrong_tries_spend_the_code():
    rig = Rig()
    code = rig.issue_code()
    bad = wrong_of(code)
    assert [rig.book.check("txn-A", bad) for _ in range(4)] == [("wrong", 4), ("wrong", 3), ("wrong", 2), ("wrong", 1)]
    before = len(rig.lines)
    assert rig.book.check("txn-A", bad) == ("spent", 0)
    said = rig.lines[before:]
    assert len(said) == 1 and "no longer works" in said[0]
    assert code not in said[0] and code.replace("-", "") not in said[0]
    # the right code after that is refused
    assert rig.book.check("txn-A", code) == ("none", 0)


def test_four_wrong_tries_leave_the_right_code_working():
    rig = Rig()
    code = rig.issue_code()
    for _ in range(4):
        assert rig.book.check("txn-A", wrong_of(code))[0] == "wrong"
    assert rig.book.check("txn-A", code)[0] == "ok"


def test_a_spent_sign_in_can_get_a_new_code_that_works():
    rig = Rig()
    code = rig.issue_code()
    for _ in range(5):
        rig.book.check("txn-A", wrong_of(code))
    (status, _), shown = rig.issue()
    assert status == "shown" and len(shown) == 1
    fresh = rig.code_of(shown[0])
    assert rig.book.check("txn-A", fresh)[0] == "ok"


# ---------------------------------------------------------------- 6. per sign-in


def test_a_code_belongs_to_its_own_sign_in():
    rig = Rig()
    code_a = rig.issue_code("txn-A", "client-A")
    code_b = rig.issue_code("txn-B", "client-B")
    assert code_a != code_b
    assert rig.book.check("txn-B", code_a) == ("wrong", 4)
    # A is untouched by what happened on B
    assert rig.book.check("txn-A", code_a)[0] == "ok"
    # and B's own code still works
    assert rig.book.check("txn-B", code_b)[0] == "ok"


def test_wrong_tries_on_one_sign_in_do_not_spend_another():
    rig = Rig()
    code_a = rig.issue_code("txn-A", "client-A")
    code_b = rig.issue_code("txn-B", "client-B")
    for _ in range(5):
        rig.book.check("txn-B", wrong_of(code_b))
    assert rig.book.check("txn-A", code_a) == ("ok", _ANY)


# ---------------------------------------------------------------- 7. rate


def test_the_fourth_code_for_one_client_in_an_hour_waits_while_another_client_does_not():
    rig = Rig()
    for n in range(3):
        (status, _), shown = rig.issue(f"txn-{n}", "client-A")
        assert status == "shown" and len(shown) == 1
    (status, seconds), shown = rig.issue("txn-3", "client-A")
    assert status == "wait" and 0 < seconds <= HOUR + 1
    assert shown == []
    (status, _), shown = rig.issue("txn-other", "client-B")
    assert status == "shown" and len(shown) == 1


def test_a_refused_sign_in_has_no_code():
    rig = Rig()
    for n in range(3):
        rig.issue(f"txn-{n}", "client-A")
    (status, _), _ = rig.issue("txn-3", "client-A")
    assert status == "wait"
    assert rig.book.check("txn-3", "ABCD-EFGH")[0] == "none"


def test_the_wait_is_the_time_until_the_oldest_code_leaves_the_hour():
    rig = Rig()
    rig.issue("txn-0", "client-A")
    rig.clock.now += 100
    rig.issue("txn-1", "client-A")
    rig.issue("txn-2", "client-A")
    (status, seconds), _ = rig.issue("txn-3", "client-A")
    assert status == "wait"
    assert HOUR - 100 - 5 <= seconds <= HOUR - 100 + 5
    rig.clock.now += seconds + 1
    (status, _), shown = rig.issue("txn-3", "client-A")
    assert status == "shown" and len(shown) == 1


def test_thirty_codes_in_an_hour_stop_every_client():
    rig = Rig()
    for client in range(10):
        for n in range(3):
            (status, _), _ = rig.issue(f"txn-{client}-{n}", f"client-{client}")
            assert status == "shown", (client, n)
    (status, seconds), shown = rig.issue("txn-new", "client-brand-new")
    assert status == "wait" and 0 < seconds <= HOUR + 1
    assert shown == []
    rig.clock.now += HOUR + 1
    (status, _), shown = rig.issue("txn-new", "client-brand-new")
    assert status == "shown" and len(shown) == 1


def test_a_live_code_is_not_a_new_code_for_the_rate():
    rig = Rig()
    rig.issue("txn-0", "client-A")
    for _ in range(10):
        assert rig.book.issue("txn-0", "client-A", LABEL)[0] == "live"
    # only one code was counted: two more are still allowed for this client
    assert rig.issue("txn-1", "client-A")[0][0] == "shown"
    assert rig.issue("txn-2", "client-A")[0][0] == "shown"
    assert rig.issue("txn-3", "client-A")[0][0] == "wait"


# ---------------------------------------------------------------- 8. live


def test_issue_on_a_sign_in_with_a_live_code_prints_nothing_and_keeps_the_code():
    rig = Rig()
    code = rig.issue_code()
    (status, _), shown = rig.issue()
    assert status == "live" and shown == []
    assert len(rig.lines) == 1
    assert rig.book.check("txn-A", code)[0] == "ok"


# ---------------------------------------------------------------- 9. never kept in clear


def _walk(value, seen=None, depth=0):
    """Every string/bytes reachable from `value` through dicts, lists, tuples, sets and object attributes (not through callables)."""
    seen = set() if seen is None else seen
    if id(value) in seen or depth > 12:
        return
    seen.add(id(value))
    if isinstance(value, str):
        yield value
    elif isinstance(value, (bytes, bytearray)):
        yield bytes(value).decode("latin-1")
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _walk(k, seen, depth + 1)
            yield from _walk(v, seen, depth + 1)
    elif isinstance(value, (list, tuple, set, frozenset, collections.deque)):
        for item in value:
            yield from _walk(item, seen, depth + 1)
    elif callable(value) or isinstance(value, (int, float, bool, type(None), type)):
        return
    else:
        attrs = dict(getattr(value, "__dict__", {}))
        for name in getattr(type(value), "__slots__", ()) or ():
            if hasattr(value, name):
                attrs[name] = getattr(value, name)
        yield from _walk(attrs, seen, depth + 1)


def _forms(code):
    bare = code.replace("-", "")
    return {code, bare, code.lower(), bare.lower()}


def test_the_walker_can_see_a_code_it_is_given():
    # instrument check: a planted clear code in nested state is found, so "not found" below means something
    class Holder:
        def __init__(self):
            self.nested = {"x": [("AAAA-BBBB",)]}

    assert any("AAAA-BBBB" in s for s in _walk(Holder()))
    assert not any("AAAA-BBBB" in s for s in _walk({"x": [("CCCC-DDDD",)]}))


def test_the_book_keeps_no_code_in_clear():
    # GR30: a live code is held in memory once, as shown, so the owner's own page can read it (`live`); no other spelling is held,
    # and once the code is used nothing holds it.
    rig = Rig()
    codes = [rig.issue_code(f"txn-{n}", f"client-{n}") for n in range(5)]
    strings = list(_walk(rig.book))
    assert strings, "the walker found nothing in the book at all: it is not looking at its state"
    for code in codes:
        for form in _forms(code) - {code}:
            assert not any(form in s for s in strings), f"{form} is held in clear"
        assert sum(code in s for s in strings) == 1, f"{code} is held once, as shown"
    # a record per live sign-in must exist (a book that forgot everything would pass the check above)
    assert rig.book.check("txn-0", codes[0])[0] == "ok"
    assert not any(codes[0] in s for s in _walk(rig.book)), "a used code is held no more"


def test_the_book_keeps_no_code_in_clear_after_a_wrong_try_and_after_the_use():
    rig = Rig()
    code = rig.issue_code()
    rig.book.check("txn-A", wrong_of(code))
    typed = " " + code.lower() + " "
    rig.book.check("txn-A", typed)
    for text in list(_walk(rig.book)):
        for form in _forms(code):
            assert form not in text
        assert typed.strip() not in text
    wrong = wrong_of(code)
    assert not any(wrong in s for s in _walk(rig.book))


# ---------------------------------------------------------------- 10. nothing logs it


class DebugLogs:
    def __init__(self):
        self.records = []
        outer = self

        class Handler(logging.Handler):
            def emit(self, record):
                outer.records.append(record)

        self.handler = Handler(level=logging.DEBUG)
        self.attached = []

    def start(self):
        root = logging.getLogger()
        self.old = root.level
        root.addHandler(self.handler)
        root.setLevel(logging.DEBUG)
        for name in list(logging.root.manager.loggerDict):
            logger = logging.getLogger(name)
            if not isinstance(logger, logging.PlaceHolder) and not logger.propagate:
                logger.addHandler(self.handler)
                self.attached.append(logger)
        return self

    def stop(self):
        root = logging.getLogger()
        root.removeHandler(self.handler)
        root.setLevel(self.old)
        for logger in self.attached:
            logger.removeHandler(self.handler)

    def text(self):
        out = []
        for r in self.records:
            out.append(r.getMessage())
            out.append(repr(r.args))
            out.append(str(r.__dict__))
            if r.exc_info:
                out.append(repr(r.exc_info))
        return "\n".join(out)


def test_no_log_record_holds_a_code(capsys):
    logs = DebugLogs().start()
    try:
        logging.getLogger("intendora.probe").debug("probe DO-NOT-LEAK-PROBE")  # proves the capture works
        rig = Rig()
        code_a = rig.issue_code("txn-A", "client-A")
        code_b = rig.issue_code("txn-B", "client-B")
        code_c = rig.issue_code("txn-C", "client-C")
        rig.book.check("txn-A", wrong_of(code_a))  # wrong
        rig.book.check("txn-A", code_a)  # ok
        for _ in range(5):  # spent
            rig.book.check("txn-B", wrong_of(code_b))
        rig.book.check("txn-C", code_c.lower())  # ok, typed another way
        rig.book.issue("txn-D", "client-D", LABEL)
        rig.book.issue("txn-D", "client-D", LABEL)  # live
        rig.book.forget("txn-D")
    finally:
        logs.stop()
    assert "DO-NOT-LEAK-PROBE" in logs.text(), "the capture did not see a log line: the check below would prove nothing"
    text = logs.text()
    for code in (code_a, code_b, code_c):
        for form in _forms(code):
            assert form not in text
    # and nothing went to the terminal except through `show`
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""


def test_the_code_module_does_not_import_logging():
    import ast
    import pathlib

    source = pathlib.Path(code_mod().__file__).read_text()
    imported = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert "logging" not in imported
    # twin: the module does import what the comparison needs (a stub that imported nothing would pass the line above)
    assert {"hmac", "hashlib", "secrets"} <= imported


# ---------------------------------------------------------------- 11. nothing writes a file


def test_nothing_is_written_to_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("INTENDORA_HOME", str(tmp_path))
    rig = Rig()
    code_a = rig.issue_code("txn-A", "client-A")
    code_b = rig.issue_code("txn-B", "client-B")
    rig.book.check("txn-A", wrong_of(code_a))
    rig.book.check("txn-A", code_a)
    for _ in range(5):
        rig.book.check("txn-B", wrong_of(code_b))
    rig.book.issue("txn-C", "client-C", LABEL)
    rig.book.forget("txn-C")
    assert list(tmp_path.rglob("*")) == []
    # twin: the check can see a file when there is one
    (tmp_path / "probe").write_text("x")
    assert [p.name for p in tmp_path.rglob("*")] == ["probe"]


# ---------------------------------------------------------------- 12. constant-time comparison


def test_every_check_with_a_live_code_compares_through_hmac_compare_digest(monkeypatch):
    c = code_mod()
    calls = []
    real = c.hmac.compare_digest

    def counting(a, b):
        calls.append((type(a), type(b)))
        return real(a, b)

    monkeypatch.setattr(c.hmac, "compare_digest", counting)
    rig = Rig()
    code = rig.issue_code("txn-A", "client-A")
    calls.clear()
    rig.book.check("txn-A", wrong_of(code))
    assert len(calls) == 1
    rig.book.check("txn-A", "")
    assert len(calls) == 2
    rig.book.check("txn-A", code)
    assert len(calls) == 3
    # compared as digests of one length (bytes or str), never the code itself against a typed text of another length
    assert all(a is b for a, b in calls)
    # twin: with no live code there is nothing to compare (and nothing breaks)
    calls.clear()
    assert rig.book.check("txn-A", code)[0] == "none"
    assert rig.book.check("txn-unknown", code)[0] == "none"
    assert len(calls) <= 2


def test_the_stored_comparand_is_a_digest_not_the_code(monkeypatch):
    c = code_mod()
    seen = []
    real = c.hmac.compare_digest

    def spying(a, b):
        seen.append((a, b))
        return real(a, b)

    monkeypatch.setattr(c.hmac, "compare_digest", spying)
    rig = Rig()
    code = rig.issue_code()
    rig.book.check("txn-A", wrong_of(code))
    ((a, b),) = seen
    plain = {code, code.replace("-", ""), wrong_of(code), wrong_of(code).replace("-", "")}
    for side in (a, b):
        as_text = side.decode("latin-1") if isinstance(side, (bytes, bytearray)) else side
        assert as_text not in plain
    assert len(a) == len(b)


# ---------------------------------------------------------------- 13. the codes themselves


def test_a_thousand_codes_are_distinct_and_in_the_alphabet():
    c = code_mod()
    rig = Rig()
    codes = []
    n = 0
    while len(codes) < 1000:
        for _ in range(30):  # the hourly cap, then an hour passes
            client = f"client-{n // 3}"
            codes.append(rig.issue_code(f"txn-{n}", client))
            n += 1
            if len(codes) == 1000:
                break
        rig.clock.now += HOUR + 1
    assert len(codes) == 1000
    assert len(set(codes)) == 1000
    for code in codes:
        assert re.fullmatch(r"[A-Z0-9]{4}-[A-Z0-9]{4}", code)
        assert set(code.replace("-", "")) <= set(c.ALPHABET)
    # twin: the alphabet is used, not a single character repeated
    assert len(set("".join(codes).replace("-", ""))) >= 25
    # none of the look-alike characters ever appears
    assert not set("".join(codes)) & set("01OILU")
