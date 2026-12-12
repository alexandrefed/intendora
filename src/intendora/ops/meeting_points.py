"""The meeting points: the moments the person's AI sends them to the page, and which one is due now (pure; no store, no clock).

The page shows what the conversation builds, and the person learns the app by seeing it, so each point is one view of the page that the AI
links once, at a stop, with the words below. `due` reads the graph (a `setup_needs._Graph`), the Settings and the addresses and names the one
point to show now; `recorded` says what to write in Settings `app_shown` once it is said, so a second AI or a later sitting never repeats one.
Nothing is required of the person on the page: every sentence says so in its own way and the conversation goes on at once.
"""

# (key, what the person sees, what it teaches, the words the AI says). `{link}`, `{pillar}` and `{first}` are filled by `due`.
POINTS = (
    (
        "goal_in_the_middle",
        "The goal in gold, in the middle of the grid, and one line under Today saying the setup goes on with the AI.",
        "The page shows what is saved at once; the main goal sits in the middle.",
        "Your goal now sits in the middle of your grid: {link}. Have a look whenever you like; there is nothing to do there, and we go on here.",
    ),
    (
        "pillars_around_it",
        "The pillars around the gold square, each in its own colour; the empty squares simply wait.",
        "The pillars hold the main goal up; an empty square is not a task.",
        "Your pillars are around your goal now: {link}. Look at your pillars around your goal in the middle; the empty squares just wait.",
    ),
    (
        "first_three_by_three",
        "{pillar}'s own 3x3: the pillar in the middle, what was just named around it, each kind with its own outline.",
        "Each pillar opens into a 3x3 of the same shape; Back or Overview returns to the whole grid.",
        "{pillar} opens into its own 3x3: {link}. Back, or Overview, brings you to the whole grid.",
    ),
    (
        "today_and_done",
        "Today, above the grid: {first} first, with its Done key.",
        "Today lists what counts today, in order; Done records it, and Undo in the notice takes it back.",
        "Above the grid, Today shows {first} first: {link}. If you have already done it, press Done; if not, it waits for you there.",
    ),
    (
        "settings_and_menu",
        "Settings: the look and the icons, the day's start and time zone, and the AIs connected to you.",
        "The menu holds the weekly review and Settings; the look is yours to change.",
        "The menu holds your weekly review and Settings, where you can change the look and the icons: {link}.",
    ),
    (
        "another_three_by_three",
        "{pillar}'s own 3x3.",
        "The grid fills one pillar at a time.",
        "{pillar} has its own 3x3 now: {link}.",
    ),
    (
        "weekly_review",
        "The weekly review, opened from the menu.",
        "The weekly sitting lives in the menu.",
        "Your weekly review is open in the menu today: {link}.",
    ),
)
_POINT = {p[0]: p for p in POINTS}
_ANOTHER = "another_three_by_three:"
_GRID_POINTS = (
    "pillars_around_it",
    "first_three_by_three",
    "today_and_done",
)  # a point that shows more of the grid than the goal alone does


def _shown(settings):
    return set(settings.get("app_shown") or ())


def _linked_children(g, pillar_id):
    return any(v["under"] == pillar_id for v in g.views.values())


def _start_pillar(g, settings):
    chosen = next((p for p in g.ring if p["id"] == settings.get("start_goal")), None)
    return chosen or g.first_goal()


def needs_first_square(g, settings):
    """True when `today_and_done` is not said yet and the start pillar has a linked child: only then is the day's first square worth computing."""
    if "today_and_done" in _shown(settings):
        return False
    start = _start_pillar(g, settings)
    return bool(start) and _linked_children(g, start["id"])


def _candidates(g, settings, first_square):
    """Every point whose graph condition holds and that is not said yet, in the order of preference, as `(key, path, pillar title)`."""
    shown, centre = _shown(settings), g.centre
    if centre is None:
        return []
    ring = [p for p in g.ring if p["under"] == centre["id"]]
    start = _start_pillar(g, settings)
    found = []
    if first_square or (start and any(v["type"] == "Step" and v["under"] for v in g.views.values())):
        found.append(
            ("today_and_done", "/#see=today", None)
        )  # a Step dated later still opens Today, which holds it under Coming up
    if start and _linked_children(g, start["id"]):
        found.append(("first_three_by_three", f"/#open={start['id']}", start["title"]))
    if len(ring) >= 2:
        found.append(
            ("pillars_around_it", "/", None)
        )  # the whole board comes with the second pillar: with one, the page holds that pillar's 3x3
    if g.of("Habit", role="weekly_review") or settings.get("setup_complete_on"):
        found.append(("settings_and_menu", "/#see=settings", None))
    for p in g.ring:
        if (not start or p["id"] != start["id"]) and _linked_children(g, p["id"]):
            found.append((_ANOTHER + p["id"], f"/#open={p['id']}", p["title"]))
    if settings.get("setup_complete_on") and settings.get("review_due_today"):
        found.append(("weekly_review", "/#see=weekly-review", None))
    return [c for c in found if c[0] not in shown]


def due(g, settings, addresses, first_square=None):
    """The one point to show now: `{key, link, link_on_phone, they_see, it_teaches, words}`, or None when none is due or no address is known.

    `link` is on the public address when the app has one, never the loopback one; else on the computer's own address. `link_on_phone` is the same
    page on the public https address when `link` is not on it, else None."""
    base = addresses.get("app") or addresses.get("here")
    found = _candidates(g, settings, first_square)
    if not base or not found:
        return None
    key, path, pillar = found[0]
    _, they_see, it_teaches, words = _POINT[key.split(":")[0]]
    public = addresses.get("app")
    on_phone = public and public.startswith("https://") and public != base
    link = base + path
    fill = {"{link}": link, "{pillar}": pillar or "", "{first}": first_square or ""}
    out = {"key": key, "link": link, "link_on_phone": public + path if on_phone else None}
    if key == "today_and_done" and not first_square:
        they_see = "Today, above the grid, with the later Steps under Coming up."
        words = "Your Steps are on Today, above the grid: {link}. What is for another day waits under Coming up; if one is for today, press Done there when you have done it."
    for name, text in (("they_see", they_see), ("it_teaches", it_teaches), ("words", words)):
        for token, value in fill.items():
            text = text.replace(token, value)
        out[name] = text
    return out


def recorded(settings, shown):
    """The Settings properties to write once `shown` (what `due` returned) is said: `app_shown`, with the points it makes unnecessary."""
    keys = _shown(settings) | {shown["key"]}
    if shown["key"] in _GRID_POINTS or shown["key"].startswith(_ANOTHER):
        keys.add("goal_in_the_middle")
    if shown["key"] in ("first_three_by_three", "today_and_done"):
        keys.add("pillars_around_it")
    return {"app_shown": sorted(keys)}
