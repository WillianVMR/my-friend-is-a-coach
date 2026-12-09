"""What the plan makes of an event's day (step 15 of stage 3, part 2).

Pure functions of a list of events (`app.planner.model.EventDay`), with no
table and no clock: an event is read by its day, not by whether it has passed.
Every rule about events lives here, and the validator, the outline and the
week builder ask it; none of them writes one again. Decided by the athlete on
2026-12-08:

- every event's day, A, B or C, is a hard day (`event_days`);
- the day of a B or a C event is closed and stands for one of its week's key
  sessions (`closed_days`, `keys_given_up`);
- the `light_days` days just before a B event's day are lighter days
  (`light_days`); a day that is itself an event's day is never one.
"""

from collections.abc import Collection, Iterable
from datetime import date, timedelta

from app.planner.model import EventDay

# The priorities whose day is closed and gives up a key session.
_CLOSING = frozenset({"B", "C"})


def event_days(events: Iterable[EventDay]) -> frozenset[date]:
    """The day of every event, whatever its priority."""
    return frozenset(one.day for one in events)


def closed_days(events: Iterable[EventDay]) -> frozenset[date]:
    """The days of the B and the C events."""
    return frozenset(one.day for one in events if one.priority in _CLOSING)


def light_days(events: Collection[EventDay]) -> frozenset[date]:
    """The lighter days: for each B event, the `light_days` days just before its day.

    A day that is an event's day, of any priority, is not a lighter day, though it
    falls among a B event's days before.
    """
    before = {
        one.day - timedelta(days=back)
        for one in events
        if one.priority == "B"
        for back in range(1, one.light_days + 1)
    }
    return frozenset(before - event_days(events))


def keys_given_up(events: Iterable[EventDay], days: Collection[date]) -> int:
    """How many B and C events have their day among `days`: each stands for a key session."""
    return sum(one.priority in _CLOSING and one.day in days for one in events)
