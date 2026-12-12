# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""The time zone picker: typing a city finds its zone (no accents, any case), and the device's own zone is the first row."""

import re

import pytest
from support_setup_app import BROWSER, PHONE, eventually, pages  # noqa: F401
from test_settings_rest import (  # noqa: F401
    NOW,
    build,
    choose,
    clean,
    open_settings,
    ready_tap,
    settings_api,
    settled,
    world,  # noqa: F401
)

pytestmark = [pytest.mark.browser, BROWSER]


def open_picker(p):
    ready_tap(p, p.page.get_by_role("button", name=re.compile(r"^Time zone(\s|$)")).first)
    p.expect(p.page.get_by_label("Find a time zone")).to_be_visible()
    settled(p)


def shown(p):
    return p.page.locator(".srest-sheet button:visible").all_inner_texts()


@pytest.mark.parametrize(
    ("typed", "zone"),
    [
        ("Warsaw", "Europe/Warsaw"),
        ("warsaw", "Europe/Warsaw"),
        ("paris", "Europe/Paris"),
        ("new york", "America/New_York"),
        ("sao paulo", "America/Sao_Paulo"),
        ("São Paulo", "America/Sao_Paulo"),
    ],
)
def test_typing_a_city_shows_its_zone(world, pages, typed, zone):
    url, _store, _ = world()
    p = pages(url, size=PHONE)
    open_settings(p)
    open_picker(p)
    p.page.get_by_label("Find a time zone").fill(typed)
    assert zone in shown(p), (typed, shown(p)[:8])
    assert "Asia/Tokyo" not in shown(p)
    clean(p)


def test_the_devices_zone_is_the_first_row_and_one_tap_saves_it(world, pages):
    url, _store, _ = world()
    p = pages(url, size=PHONE)
    p.context.add_init_script(
        "Intl.DateTimeFormat.prototype.resolvedOptions = new Proxy(Intl.DateTimeFormat.prototype.resolvedOptions, "
        "{ apply: (t, self, a) => ({ ...Reflect.apply(t, self, a), timeZone: 'Asia/Tokyo' }) });"
    )
    p.page.reload()
    open_settings(p)
    open_picker(p)
    assert shown(p)[0] == "Use this device's zone: Asia/Tokyo", shown(p)[:3]
    ready_tap(p, p.page.get_by_role("button", name="Use this device's zone: Asia/Tokyo"))
    assert eventually(lambda: settings_api(url).get("pending_time_zone") == "Asia/Tokyo"), settings_api(url)
    clean(p)
