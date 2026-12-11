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
  (`light_days`); a day that is itself an event's day is never one;
- in a week's target load a lighter day counts as the methodology file's last
  taper factor of a day, and a B or a C event's day as nothing (`day_weights`).

Decided by the athlete on 2026-12-10 (step 17 of stage 3, pick 3): the week after
the week of an A event is a recovery week (`after_an_a_event`), unless it is a
taper week of the next A event's plan; one week whatever the event's size, a
default no source backs (R9). And, the same day, on seeing such a week: "No key
session that week". A week after an A event, whatever its kind, holds easy sessions
only: the validator reports a key session there (W-EVENT) and holds it to no least
(W-KEYS), the week builder plans none, and a brief of the week names none.
"""

from collections.abc import Collection, Iterable, Sequence
from datetime import date, timedelta

from app.athlete.week import DAYS_IN_A_WEEK, Week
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


def after_an_a_event(events: Iterable[EventDay], week: Week) -> bool:
    """Whether `week` comes after an A event: an event of priority A among `events` whose
    day is in the seven days before `week`'s Monday.

    The outline makes such a week a recovery week unless it is a taper week, and a
    plan with no event and no goal places it last in the cycle
    (`app.planner.plan.first_position`). Whatever its kind it holds no key session:
    W-KEYS and W-EVENT (`app.validation.week`), the week builder's counts
    (`app.planner.week`) and the brief's limits (`app.planner.brief.limits_of`) ask
    this. All of them ask it, and nothing else decides it.
    """
    monday = week.first_day
    before = monday - timedelta(days=DAYS_IN_A_WEEK)
    return any(one.priority == "A" and before <= one.day < monday for one in events)


def keys_given_up(events: Iterable[EventDay], days: Collection[date]) -> int:
    """How many B and C events have their day among `days`: each stands for a key session."""
    return sum(one.priority in _CLOSING and one.day in days for one in events)


def day_weights(
    days: Sequence[date], planned: int, events: Collection[EventDay], lighter: float
) -> tuple[float, ...] | None:
    """What each of a week's days weighs in its target, or None when every planned day weighs one.

    `days` are the week's days from its Monday, `planned` how many of them from
    the Monday are planned (the days before an A event in its week, else all of
    them) and `lighter` what a lighter day weighs. A day at or after `planned`
    weighs 0, a B or a C event's day 0, a lighter day `lighter`, and any other
    planned day 1. When every planned day weighs 1 (no closed day among them,
    and no lighter day or lighter days that weigh 1) the answer is None: such a
    week is weighed by its planned days alone, as before events, so the two
    ways of weighing it can never differ.
    """
    closed = closed_days(events)
    lighter_days = light_days(events)
    weights = tuple(
        0.0 if index >= planned or day in closed else lighter if day in lighter_days else 1.0
        for index, day in enumerate(days)
    )
    if all(weight == 1.0 for weight in weights[:planned]):
        return None
    return weights
