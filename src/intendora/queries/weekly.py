"""Statements of the weekly sitting's read: the writes made on a day, with the time each was made."""

# The op and the via are tested by the caller: an equality here would leave the `day` index (see `PERSON_DONES_OF_DAY`).
EVENTS_OF_DAY_WITH_TIME = (
    "MATCH (e:Event) WHERE e.day = $day AND NOT EXISTS { MATCH (e)<-[:REVERSES]-(:Event) } "
    "RETURN e.at AS at, e.op AS op, e.via AS via"
)
