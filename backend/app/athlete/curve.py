"""The athlete's power curve: the best of the rides' curves (spec 8.2).

Each ride with trainer power has a curve of its own, computed from its streams
and stored (`app.athlete.compute`). The athlete's curve over a period is the
highest value at each duration among the rides of that period. It follows from
the stored curves and from which day it is, so it is worked out when it is
read: a best effort leaves the last 90 days as the days pass, sync or no sync.

Pure functions. Nothing here reads a stream or touches the database.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta

# How long a period of the curve is, in days. A default (spec 8).
WINDOW_DAYS = 90


@dataclass(frozen=True)
class RideCurve:
    """What the athlete's curve needs to know about one ride that counts."""

    day: date
    # The ride's best average power, in watts, by duration in seconds.
    best: Mapping[int, float]


@dataclass(frozen=True)
class BestEffort:
    """The highest power held for one duration, and the day of the ride that held it."""

    seconds: int
    watts: float
    day: date


@dataclass(frozen=True)
class Window:
    """A period the curve is shown for. Without days, it is all of the history."""

    name: str
    first_day: date | None
    last_day: date | None

    def holds(self, day: date) -> bool:
        return (self.first_day is None or day >= self.first_day) and (
            self.last_day is None or day <= self.last_day
        )


def best_efforts(rides: Iterable[RideCurve]) -> list[BestEffort]:
    """The best of the rides at each duration any of them reaches, shortest duration first.

    When two rides tie, the later one holds the best: it is the one the athlete
    remembers, and the one that stays longest in a rolling period.
    """
    best: dict[int, BestEffort] = {}
    for ride in rides:
        for seconds, watts in ride.best.items():
            held = best.get(seconds)
            if held is None or (watts, ride.day) > (held.watts, held.day):
                best[seconds] = BestEffort(seconds=seconds, watts=watts, day=ride.day)
    return [best[seconds] for seconds in sorted(best)]


def windows(today: date) -> tuple[Window, Window, Window]:
    """The last 90 days, the 90 before them, and all of the history (spec 4.3).

    The last 90 days end today, on the athlete's calendar.
    """
    days = timedelta(days=WINDOW_DAYS)
    one = timedelta(days=1)
    return (
        Window("last_90_days", today - days + one, today),
        Window("previous_90_days", today - 2 * days + one, today - days),
        Window("all_time", None, None),
    )
