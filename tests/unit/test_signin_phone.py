"""Slice P1 `phone-sessions`: the keeper of phone sign-ins, `intendora.signin.phone.PhoneSessions`. Written by the tester; the builder never edits tests/.

What a phone session is (the phone sign-in plan, sections 2.1, 2.2, 2.5 and 3): a person who opens the public address on their phone asks for a
one-time code (it appears on the terminal where Intendora runs), types it on the phone, and from then on the phone holds a long-lived cookie. This file pins the
object that keeps those sessions, with no web layer around it. Everything here is invented and every secret-looking value is made at run time; a value that must
never reach a file or a log carries `DO-NOT-LEAK`. Time is a `Clock` the test moves; nothing sleeps.

Contract (the names are the builder's to honour exactly):
  constants   IDLE_SECONDS = 90*24*3600, RENEW_SECONDS = 24*3600, MAX_PHONES = 10, MAX_PENDING = 10, PENDING_SECONDS = 600, SESSION_PREFIX = "itdo_p_",
              COOKIE = "__Host-intendora-phone", PLAIN_COOKIE = "intendora-phone", PAIR_COOKIE = "__Host-intendora-pair", PLAIN_PAIR_COOKIE = "intendora-pair"
  PhoneSessions(settings: OwnSignin, codes=None)
  label_for(user_agent, device) -> str      "a phone (iPhone, Safari, from 203.0.113.7)"; "a phone (a device, a browser)" when nothing is known
  start(pair_key, device, user_agent) -> (status, seconds)       status: shown | wait | busy | full
  async check(pair_key, text) -> (status, tries_left, token)      status: ok | wrong | spent | none | unknown | full; the raw token only on `ok`
  async verify(token) -> Phone | None        Phone: id, label, created_at, last_seen_at, renew (all numbers are epoch seconds)
  async touch(token), async revoke(id) -> bool, async revoke_all() -> int, async listing() -> list[dict]
  csrf_for(token) -> str, csrf_ok(token, sent) -> bool

What this file does NOT pin (the plan leaves it open, so a test would be a guess): the `unknown` status of `check`, the cookie attributes (the web slice), and what `start`
answers when ten phones are already signed in (`shown` and `full` are both allowed; test 5 accepts either and pins that `check` then mints nothing).

The twelve tests of the brief, each with its allowed twin (the arm that must still hold, so a check that refuses everything cannot pass):
  1 the two shown lines            2 the token and its verification     3 wrong tries and spent      4 rates per device and overall
  5 the pending and live caps      6 idle expiry and renewal            7 revoking                   8 the address a record is bound to
  9 the CSRF value                10 restart                           11 files                     12 logs
"""

import asyncio
import hashlib
import hmac
import logging
import re
import stat

import pytest

import intendora.signin.phone as phone_module
from intendora.signin import OwnSignin
from intendora.signin.phone import (
    COOKIE,
    IDLE_SECONDS,
    MAX_PENDING,
    MAX_PHONES,
    PAIR_COOKIE,
    PENDING_SECONDS,
    PLAIN_COOKIE,
    PLAIN_PAIR_COOKIE,
    RENEW_SECONDS,
    SESSION_PREFIX,
    PhoneSessions,
)

BASE = "https://pair.example.org"
OTHER_BASE = "https://other.example.org"
HOUR = 3600
DAY = 24 * 3600
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
ANDROID = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
DEVICE = "203.0.113.7"
CODE_LINE = re.compile(
    r"^Sign-in code for (.+): ([A-HJKMNP-TV-Z2-9]{4}-[A-HJKMNP-TV-Z2-9]{4}) \(works once, for 10 minutes\)$"
)
WARNING_LINE = "Type it only on your own phone. If you did not ask for it, ignore it."
WRONG = "DO-NOT-LEAK-WRONG-TEXT"  # a typed guess that is not the code, and never reaches a file or a log
PAIR_KEY = "pair-DO-NOT-LEAK-key"  # the value of the pre-sign-in cookie: a cookie value, so it never reaches a file or a log either


def run(coro):
    return asyncio.run(coro)


class Clock:
    """A float clock the test moves."""

    def __init__(self, start=1_800_000_000.0):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class Rig:
    def __init__(self, tmp_path, base=BASE, name="signin", clock=None):
        self.tmp_path, self.name, self.base = tmp_path, name, base
        self.clock = clock or Clock()
        self.lines = []
        self.state_dir = tmp_path / name
        self.phones = self.build(base)

    def build(self, base=None, name=None):
        settings = OwnSignin(
            base_url=base or self.base,
            state_dir=self.tmp_path / (name or self.name),
            show=self.lines.append,
            clock=self.clock,
        )
        return PhoneSessions(settings)

    def code(self):
        """The code of the newest `Sign-in code for` line the terminal was shown."""
        found = [m.group(2) for line in self.lines if (m := CODE_LINE.match(line))]
        assert found, self.lines
        return found[-1]

    def sign_in(self, key=PAIR_KEY, device=DEVICE, agent=IPHONE, phones=None):
        """start, read the code from the terminal, type it: the token, or the failing result."""
        phones = phones or self.phones
        status, _ = phones.start(key, device, agent)
        assert status == "shown", status
        result = run(phones.check(key, self.code()))
        assert result[0] == "ok", result
        return result[2]

    def burn(self, key):
        """End a pending sign-in the way a wrong guesser would: five wrong tries (the pending slot is free again, the rate counters are not)."""
        for _ in range(5):
            run(self.phones.check(key, WRONG))


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


# ---------------------------------------------------------------- the constants and the label
def test_the_constants_are_the_ones_of_the_plan():
    assert IDLE_SECONDS == 90 * 24 * 3600
    assert RENEW_SECONDS == 24 * 3600
    assert (MAX_PHONES, MAX_PENDING, PENDING_SECONDS) == (10, 10, 600)
    assert SESSION_PREFIX == "itdo_p_"
    assert COOKIE == "__Host-intendora-phone" and PLAIN_COOKIE == "intendora-phone"
    assert PAIR_COOKIE == "__Host-intendora-pair" and PLAIN_PAIR_COOKIE == "intendora-pair"


def test_a_label_names_the_device_the_browser_and_where_it_came_from(rig):
    assert rig.phones.label_for(IPHONE, DEVICE) == "a phone (iPhone, Safari, from 203.0.113.7)"
    assert rig.phones.label_for(IPHONE, "") == "a phone (iPhone, Safari)"
    assert rig.phones.label_for(ANDROID, DEVICE) == "a phone (Android, Chrome, from 203.0.113.7)"
    assert rig.phones.label_for("", "") == "a phone (a device, a browser)"  # nothing known: the plain words, no blank


def test_a_label_never_carries_a_character_that_could_bend_a_terminal_line(rig):
    label = rig.phones.label_for("evil\x1b[31m\nagent\r DO-NOT-LEAK-UA", "198.51.100.9\r\n\x1b[2Jx")
    assert not any(ch in label for ch in ("\x1b", "\n", "\r")), repr(label)
    assert label.startswith("a phone (")


# ---------------------------------------------------------------- 1 the two shown lines (plan 2.1 step 3)
def test_1_start_shows_exactly_the_two_lines_of_the_plan(rig):
    assert rig.phones.start(PAIR_KEY, DEVICE, IPHONE) == ("shown", 0)
    assert len(rig.lines) == 2, rig.lines
    first = CODE_LINE.match(rig.lines[0])
    assert first, rig.lines[0]
    assert first.group(1) == "a phone (iPhone, Safari, from 203.0.113.7)"
    assert (
        rig.lines[0]
        == f"Sign-in code for a phone (iPhone, Safari, from 203.0.113.7): {first.group(2)} (works once, for 10 minutes)"
    )
    assert rig.lines[1] == WARNING_LINE


def test_1_twin_a_refused_start_shows_nothing_and_a_second_start_for_a_live_pair_shows_no_second_code(rig):
    rig.phones.start(PAIR_KEY, DEVICE, IPHONE)
    shown = list(rig.lines)
    status, _ = rig.phones.start(PAIR_KEY, DEVICE, IPHONE)  # the same pending sign-in again (a reload of the page)
    assert status != "shown" or rig.lines == shown, "a reload printed a second code"
    assert sum(1 for line in rig.lines if CODE_LINE.match(line)) == 1


# ---------------------------------------------------------------- 2 the token
def test_2_ok_returns_a_token_that_verifies_and_a_changed_character_does_not(rig):
    token = rig.sign_in()
    assert token.startswith(SESSION_PREFIX) and len(token) >= len(SESSION_PREFIX) + 32
    phone = run(rig.phones.verify(token))
    assert phone is not None
    assert re.fullmatch(r"[0-9a-f]{8}", phone.id), phone.id
    assert phone.label == "a phone (iPhone, Safari, from 203.0.113.7)"
    assert float(phone.created_at) == pytest.approx(rig.clock.now, abs=1) and float(
        phone.last_seen_at
    ) == pytest.approx(rig.clock.now, abs=1)
    assert phone.renew is False
    flipped = token[:-1] + ("A" if token[-1] != "A" else "B")
    assert run(rig.phones.verify(flipped)) is None
    assert run(rig.phones.verify(token[len(SESSION_PREFIX) :])) is None  # without its prefix
    assert run(rig.phones.verify("")) is None


def test_2_twin_two_sign_ins_are_two_different_tokens_and_two_ids(rig):
    one = rig.sign_in("pair-one", "203.0.113.1")
    two = rig.sign_in("pair-two", "203.0.113.2", ANDROID)
    assert one != two
    assert run(rig.phones.verify(one)).id != run(rig.phones.verify(two)).id
    assert run(rig.phones.verify(two)).label == "a phone (Android, Chrome, from 203.0.113.2)"


# ---------------------------------------------------------------- 3 wrong tries
def test_3_wrong_counts_down_four_to_one_then_spent_and_the_right_code_after_that_is_none(rig):
    rig.phones.start(PAIR_KEY, DEVICE, IPHONE)
    code = rig.code()
    results = [run(rig.phones.check(PAIR_KEY, WRONG)) for _ in range(4)]
    assert [(status, left) for status, left, _ in results] == [("wrong", 4), ("wrong", 3), ("wrong", 2), ("wrong", 1)]
    assert all(not token for _, _, token in results), "a token came back with a wrong code"
    status, left, token = run(rig.phones.check(PAIR_KEY, WRONG))
    assert status == "spent" and not token
    status, _, token = run(rig.phones.check(PAIR_KEY, code))
    assert status == "none" and not token, "the right code worked after the fifth wrong try"
    assert run(rig.phones.listing()) == []


def test_3_twin_the_right_code_after_wrong_tries_still_works_and_works_once(rig):
    rig.phones.start(PAIR_KEY, DEVICE, IPHONE)
    code = rig.code()
    run(rig.phones.check(PAIR_KEY, WRONG))
    status, _, token = run(rig.phones.check(PAIR_KEY, code))
    assert status == "ok" and token.startswith(SESSION_PREFIX)
    assert run(rig.phones.check(PAIR_KEY, code))[0] == "none", "a code worked twice"
    assert len(run(rig.phones.listing())) == 1


def test_3_twin_a_code_is_typed_the_way_people_type_it_and_lives_ten_minutes(rig):
    rig.phones.start("pair-late", DEVICE, IPHONE)
    late = rig.code()
    rig.clock.advance(PENDING_SECONDS + 1)
    assert run(rig.phones.check("pair-late", late))[0] == "none", "a code worked after ten minutes"
    rig.phones.start("pair-spaced", "203.0.113.50", IPHONE)
    typed = rig.code().lower().replace("-", " ")
    rig.clock.advance(PENDING_SECONDS - 1)
    assert run(rig.phones.check("pair-spaced", typed))[0] == "ok", "the code was refused in lower case without its dash"


# ---------------------------------------------------------------- 4 the rates
def test_4_the_fourth_start_from_one_device_in_an_hour_waits_while_another_device_is_shown(rig):
    for n in range(3):
        assert rig.phones.start(f"pair-{n}", DEVICE, IPHONE)[0] == "shown"
        rig.burn(f"pair-{n}")
    status, seconds = rig.phones.start("pair-3", DEVICE, IPHONE)
    assert status == "wait" and 0 < seconds <= HOUR, (status, seconds)
    assert rig.phones.start("pair-other", "198.51.100.8", IPHONE)[0] == "shown", (
        "one device used up another device's budget"
    )
    shown = sum(1 for line in rig.lines if CODE_LINE.match(line))
    assert shown == 4, "a refused start printed a code"


def test_4_twin_after_the_hour_the_same_device_may_ask_again(rig):
    for n in range(3):
        rig.phones.start(f"pair-{n}", DEVICE, IPHONE)
        rig.burn(f"pair-{n}")
    assert rig.phones.start("pair-3", DEVICE, IPHONE)[0] == "wait"
    rig.clock.advance(HOUR + 1)
    assert rig.phones.start("pair-4", DEVICE, IPHONE)[0] == "shown"


def test_4_without_a_device_each_start_is_its_own_key_up_to_thirty_an_hour_overall(rig):
    for n in range(30):
        assert rig.phones.start(f"pair-{n}", "", IPHONE)[0] == "shown", (
            f"start {n + 1} of 30 was refused: one stranger locked the bucket"
        )
        rig.burn(f"pair-{n}")
    status, seconds = rig.phones.start("pair-31", "", IPHONE)
    assert status == "wait" and 0 < seconds <= HOUR
    rig.clock.advance(HOUR + 1)
    assert rig.phones.start("pair-32", "", IPHONE)[0] == "shown"


# ---------------------------------------------------------------- 5 the caps
def test_5_the_eleventh_pending_sign_in_is_busy(rig):
    for n in range(MAX_PENDING):
        assert rig.phones.start(f"pair-{n}", f"203.0.113.{n}", IPHONE)[0] == "shown"
    status, _ = rig.phones.start("pair-eleven", "203.0.113.99", IPHONE)
    assert status == "busy"
    assert sum(1 for line in rig.lines if CODE_LINE.match(line)) == MAX_PENDING, "a busy start printed a code"


def test_5_twin_a_pending_slot_comes_back_when_a_sign_in_ends_or_expires(rig):
    for n in range(MAX_PENDING):
        rig.phones.start(f"pair-{n}", f"203.0.113.{n}", IPHONE)
    assert rig.phones.start("pair-a", "203.0.113.90", IPHONE)[0] == "busy"
    rig.burn("pair-0")  # one pending sign-in ends
    assert rig.phones.start("pair-b", "203.0.113.91", IPHONE)[0] == "shown"
    rig.clock.advance(PENDING_SECONDS + 1)  # and the others lapse on their own
    assert rig.phones.start("pair-c", "203.0.113.92", IPHONE)[0] == "shown"


def test_5_with_ten_live_phones_a_new_sign_in_mints_nothing(rig):
    tokens = [rig.sign_in(f"pair-{n}", f"203.0.113.{n}") for n in range(MAX_PHONES)]
    assert len(run(rig.phones.listing())) == MAX_PHONES
    status, _ = rig.phones.start("pair-eleven", "203.0.113.99", IPHONE)
    assert status in ("shown", "full"), status
    if status == "shown":
        result = run(rig.phones.check("pair-eleven", rig.code()))
        assert result[0] == "full" and not result[2], result
    assert len(run(rig.phones.listing())) == MAX_PHONES, "an eleventh phone was signed in"
    assert all(run(rig.phones.verify(t)) is not None for t in tokens)


def test_5_twin_signing_one_phone_out_makes_room_for_a_new_one(rig):
    tokens = [rig.sign_in(f"pair-{n}", f"203.0.113.{n}") for n in range(MAX_PHONES)]
    first = run(rig.phones.verify(tokens[0]))
    assert run(rig.phones.revoke(first.id)) is True
    token = rig.sign_in("pair-eleven", "203.0.113.99")
    assert run(rig.phones.verify(token)) is not None
    assert len(run(rig.phones.listing())) == MAX_PHONES


# ---------------------------------------------------------------- 6 idle expiry and renewal
def test_6_a_phone_is_live_one_second_before_ninety_idle_days_and_gone_one_second_after(rig):
    token = rig.sign_in()
    rig.clock.advance(IDLE_SECONDS - 1)
    assert run(rig.phones.verify(token)) is not None
    rig.clock.advance(2)
    assert run(rig.phones.verify(token)) is None
    assert run(rig.phones.listing()) == [], "the dead record was kept"
    assert run(rig.build().verify(token)) is None


def test_6_a_touch_moves_the_idle_window_and_an_untouched_twin_still_expires(rig):
    used = rig.sign_in("pair-used", "203.0.113.1")
    unused = rig.sign_in("pair-unused", "203.0.113.2")
    rig.clock.advance(80 * DAY)
    run(rig.phones.touch(used))
    rig.clock.advance(85 * DAY)  # 165 days after sign-in, 85 after the touch
    assert run(rig.phones.verify(used)) is not None, "a phone used 85 days ago was expired"
    assert run(rig.phones.verify(unused)) is None, "a phone unused for 165 days was kept"


def test_6_renew_is_true_only_after_a_day_of_use_and_a_touch_resets_the_window(rig):
    token = rig.sign_in()
    assert run(rig.phones.verify(token)).renew is False
    rig.clock.advance(RENEW_SECONDS - 1)
    assert run(rig.phones.verify(token)).renew is False
    rig.clock.advance(2)
    assert run(rig.phones.verify(token)).renew is True
    run(rig.phones.touch(token))
    phone = run(rig.phones.verify(token))
    assert phone.renew is False and float(phone.last_seen_at) == pytest.approx(rig.clock.now, abs=1)
    rig.clock.advance(RENEW_SECONDS - 1)
    assert run(rig.phones.verify(token)).renew is False
    rig.clock.advance(2)
    assert run(rig.phones.verify(token)).renew is True


def test_6_a_verify_alone_never_renews_a_session(rig):
    token = rig.sign_in()
    rig.clock.advance(2 * DAY)
    first = run(rig.phones.verify(token))
    again = run(rig.phones.verify(token))
    assert first.renew is True and again.renew is True, "a read moved the window: only touch does"
    assert float(first.last_seen_at) == pytest.approx(float(again.last_seen_at))


# ---------------------------------------------------------------- 7 revoking
def test_7_after_revoke_the_token_no_longer_verifies_and_the_others_still_do(rig):
    tokens = [rig.sign_in(f"pair-{n}", f"203.0.113.{n}") for n in range(3)]
    listing = run(rig.phones.listing())
    assert len(listing) == 3 and all(
        {"id", "label", "created_at", "last_seen_at"} <= set(entry) for entry in listing
    ), listing
    gone = run(rig.phones.verify(tokens[1]))
    assert run(rig.phones.revoke(gone.id)) is True
    assert run(rig.phones.verify(tokens[1])) is None
    assert run(rig.phones.verify(tokens[0])) is not None and run(rig.phones.verify(tokens[2])) is not None
    assert gone.id not in [entry["id"] for entry in run(rig.phones.listing())]


def test_7_twin_revoking_an_unknown_or_an_already_revoked_id_is_false_and_harms_nothing(rig):
    token = rig.sign_in()
    phone = run(rig.phones.verify(token))
    assert run(rig.phones.revoke("ffffffff")) is False
    assert run(rig.phones.revoke("")) is False
    assert run(rig.phones.verify(token)) is not None
    assert run(rig.phones.revoke(phone.id)) is True
    assert run(rig.phones.revoke(phone.id)) is False


def test_7_revoke_all_counts_and_leaves_nothing(rig):
    tokens = [rig.sign_in(f"pair-{n}", f"203.0.113.{n}") for n in range(3)]
    assert run(rig.phones.revoke_all()) == 3
    assert all(run(rig.phones.verify(t)) is None for t in tokens)
    assert run(rig.phones.listing()) == []
    assert run(rig.phones.revoke_all()) == 0


def test_7_the_listing_never_shows_the_token_or_its_digest(rig):
    token = rig.sign_in()
    shown = repr(run(rig.phones.listing()))
    assert token not in shown and hashlib.sha256(token.encode()).hexdigest() not in shown


# ---------------------------------------------------------------- 8 bound to the address
def test_8_a_record_made_under_one_address_is_refused_and_deleted_under_another(rig):
    token = rig.sign_in()
    other = rig.build(OTHER_BASE)  # built on the same folder, for another public address
    assert run(other.verify(token)) is None
    assert run(other.listing()) == []
    assert run(rig.build(BASE).verify(token)) is None, "the record survived being met under another address"
    assert run(rig.build(BASE).listing()) == []


def test_8_twin_under_the_same_address_the_record_is_kept(rig):
    token = rig.sign_in()
    again = rig.build(BASE)
    assert run(again.verify(token)) is not None
    assert len(run(again.listing())) == 1


# ---------------------------------------------------------------- 9 the CSRF value
def test_9_csrf_is_deterministic_per_token_and_differs_between_tokens(rig):
    one = rig.sign_in("pair-one", "203.0.113.1")
    two = rig.sign_in("pair-two", "203.0.113.2")
    assert rig.phones.csrf_for(one) == rig.phones.csrf_for(one)
    assert rig.phones.csrf_for(one) != rig.phones.csrf_for(two)
    value = rig.phones.csrf_for(one)
    assert value and value != one and hashlib.sha256(one.encode()).hexdigest() not in value


def test_9_csrf_ok_accepts_its_own_value_and_nothing_else(rig):
    one = rig.sign_in("pair-one", "203.0.113.1")
    two = rig.sign_in("pair-two", "203.0.113.2")
    assert rig.phones.csrf_ok(one, rig.phones.csrf_for(one)) is True
    assert rig.phones.csrf_ok(one, rig.phones.csrf_for(two)) is False
    assert rig.phones.csrf_ok(one, "") is False
    assert rig.phones.csrf_ok(one, one) is False
    assert rig.phones.csrf_ok(one, rig.phones.csrf_for(one)[:-1]) is False


def test_9_csrf_ok_compares_with_hmac_compare_digest(rig, monkeypatch):
    token = rig.sign_in()
    value = rig.phones.csrf_for(token)
    calls = []
    real = hmac.compare_digest

    def counted(a, b):
        calls.append(1)
        return real(a, b)

    monkeypatch.setattr(phone_module.hmac, "compare_digest", counted)
    assert rig.phones.csrf_ok(token, value) is True
    assert rig.phones.csrf_ok(token, value + "x") is False
    assert len(calls) >= 2, "csrf_ok did not go through hmac.compare_digest"


# ---------------------------------------------------------------- 10 restart
def test_10_a_second_instance_on_the_same_folder_verifies_the_first_ones_token(rig):
    token = rig.sign_in()
    second = rig.build()
    phone = run(second.verify(token))
    assert phone is not None and phone.label == "a phone (iPhone, Safari, from 203.0.113.7)"
    assert len(run(second.listing())) == 1
    assert run(second.revoke(phone.id)) is True
    assert run(rig.phones.verify(token)) is None, "a revoke in one instance was not seen by the other"


def test_10_twin_an_instance_on_another_folder_knows_nothing_of_it(rig):
    token = rig.sign_in()
    stranger = rig.build(name="signin-demo-store")
    assert run(stranger.verify(token)) is None
    assert run(stranger.listing()) == []


# ---------------------------------------------------------------- 11 files
def every_file(folder):
    return [path for path in folder.rglob("*") if path.is_file()]


def test_11_no_file_holds_the_token_the_code_or_the_csrf_value_and_the_folder_is_private(rig):
    rig.phones.start(PAIR_KEY, DEVICE, IPHONE)
    code = rig.code()
    run(rig.phones.check(PAIR_KEY, WRONG))
    token = run(rig.phones.check(PAIR_KEY, code))[2]
    csrf = rig.phones.csrf_for(token)
    run(rig.phones.touch(token))
    secrets_ = {
        "the token": token,
        "its body": token[len(SESSION_PREFIX) :],
        "the code": code,
        "the code without its dash": code.replace("-", ""),
        "the csrf value": csrf,
        "the pair cookie": PAIR_KEY,
        "a typed guess": WRONG,
    }
    files = every_file(rig.state_dir)
    assert files, "nothing was written: a session that survives a restart has to be on disk"
    for path in files:
        blob = path.read_bytes() + str(path.relative_to(rig.state_dir)).encode()
        for what, value in secrets_.items():
            assert value.encode() not in blob, f"{what} is in {path}"
    assert stat.S_IMODE(rig.state_dir.stat().st_mode) == 0o700


def test_11_twin_the_folder_is_made_private_even_when_it_did_not_exist_or_was_open(tmp_path):
    fresh = Rig(tmp_path, name="made-here")
    assert stat.S_IMODE(fresh.state_dir.stat().st_mode) == 0o700
    opened = tmp_path / "was-open"
    opened.mkdir()
    opened.chmod(0o755)
    Rig(tmp_path, name="was-open")
    assert stat.S_IMODE(opened.stat().st_mode) == 0o700


def test_11_a_revoked_session_leaves_no_secret_behind_either(rig):
    token = rig.sign_in()
    phone = run(rig.phones.verify(token))
    run(rig.phones.revoke(phone.id))
    for path in every_file(rig.state_dir):
        assert token.encode() not in path.read_bytes()


# ---------------------------------------------------------------- 12 logs
def test_12_no_log_record_at_debug_holds_the_token_the_code_or_the_csrf_value(rig, caplog):
    caplog.set_level(logging.DEBUG)
    logging.getLogger("probe").debug("probe-marker")  # the twin: the capture works, so silence below means something
    rig.phones.start(PAIR_KEY, DEVICE, IPHONE)
    code = rig.code()
    run(rig.phones.check(PAIR_KEY, WRONG))
    token = run(rig.phones.check(PAIR_KEY, code))[2]
    csrf = rig.phones.csrf_for(token)
    rig.phones.csrf_ok(token, csrf)
    phone = run(rig.phones.verify(token))
    run(rig.phones.touch(token))
    run(rig.phones.listing())
    run(rig.phones.revoke(phone.id))
    run(rig.phones.revoke_all())
    assert "probe-marker" in caplog.text, "the log capture did not work"
    forbidden = [token, token[len(SESSION_PREFIX) :], code, code.replace("-", ""), csrf, PAIR_KEY, WRONG]
    for record in caplog.records:
        text = record.getMessage() + (record.exc_text or "") + repr(record.args)
        for value in forbidden:
            assert value not in text, f"{value!r} reached the log: {text}"
