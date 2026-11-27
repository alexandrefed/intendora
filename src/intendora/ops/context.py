"""The context an operation runs in: who acts, through which door, the stored settings and the clock (8.1, AD-6)."""

from dataclasses import dataclass
from datetime import datetime

from intendora import queries as q
from intendora.day import day_of, now_in
from intendora.model import DEFAULT_DAY_START

DEFAULT_SETTINGS = {"time_zone": "UTC", "day_start": DEFAULT_DAY_START}


@dataclass(frozen=True)
class Ctx:
    actor: str
    via: str
    settings: dict
    now: datetime | None = None
    connection: str | None = None

    def clock(self):
        """The moment of this write: given, or read from the machine once (here, `now_in`) and kept for every later call."""
        if self.now is not None:
            return self.now
        if "_read" not in self.__dict__:
            object.__setattr__(self, "_read", now_in(self.settings["time_zone"]))
        return self._read

    def day(self, at):
        return day_of(at, self.settings)

    def today(self):
        return self.day(self.clock())


def context_for(query, actor, via, now=None, connection=None):
    """A Ctx whose settings are the stored Settings (UTC and 04:00 on a store that has none).

    `query` is a callable that runs Cypher, such as `store.query` or `tx.query`.
    """
    rows = query(q.GET_SETTINGS)
    settings = {**DEFAULT_SETTINGS, **(rows[0]["props"] if rows else {})}
    return Ctx(actor=actor, via=via, settings=settings, now=now, connection=connection)
