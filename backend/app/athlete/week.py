"""The weeks of the Calendar, and what a week adds up to (spec 4.1).

Pure functions. Where a week starts is decided here and nowhere else: the
Calendar asks for a period and is answered in whole weeks, so the frontend
never has to know the rule.

A week's time and load are added up from its activities when they are read.
They are not stored: they follow at once from stored numbers, and a stored
sum would be one more thing to keep in step with the activities (spec 8.9).
"""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from app.athlete.load import Brought

# A week starts on Monday (0, as `date.weekday` counts). It is the training
# week: the weekly adaptation runs on Sunday evening, at its end (spec 5.5).
FIRST_WEEKDAY = 0

DAYS_IN_A_WEEK = 7


@dataclass(frozen=True)
class Week:
    first_day: date
    last_day: date

    @property
    def days(self) -> list[date]:
        return [self.first_day + timedelta(days=offset) for offset in range(DAYS_IN_A_WEEK)]


def week_of(day: date) -> Week:
    """The week a day belongs to."""
    first_day = day - timedelta(days=(day.weekday() - FIRST_WEEKDAY) % DAYS_IN_A_WEEK)
    return Week(first_day=first_day, last_day=first_day + timedelta(days=DAYS_IN_A_WEEK - 1))


def weeks_touching(first_day: date, last_day: date) -> list[Week]:
    """Every week that shares a day with the period, oldest first."""
    weeks = [week_of(first_day)]
    while weeks[-1].last_day < last_day:
        weeks.append(week_of(weeks[-1].last_day + timedelta(days=1)))
    return weeks


def weeks_ending(day: date, count: int) -> list[Week]:
    """The `count` weeks that end with the week of `day`, oldest first."""
    if count < 1:
        raise ValueError("at least one week has to be asked for")
    first_day = week_of(day).first_day - timedelta(weeks=count - 1)
    return weeks_touching(first_day, day)


def duration(*, moving_seconds: int | None, elapsed_seconds: int | None) -> int | None:
    """How long an activity took: its moving time, as the load counts it (spec 8.5).

    The time from start to finish stands in where a device gave no moving time.
    """
    return moving_seconds if moving_seconds is not None else elapsed_seconds


@dataclass(frozen=True)
class Done:
    """What a week's sums need to know about one activity that counts."""

    seconds: int | None
    brought: Brought | None


@dataclass(frozen=True)
class Standing:
    """Fitness, fatigue and form of all sports together on one day (spec 8.6)."""

    fitness: float
    fatigue: float
    form: float


@dataclass(frozen=True)
class Summary:
    activities: int
    seconds: int
    load: float
    # Of the activities that bring a load: how many there are, and how many bring ours.
    with_load: int
    with_our_load: int
    # Where the athlete stood on `as_of`: the week's last day, or the last day
    # of it the daily series reaches. Neither when the series has no day in it.
    standing: Standing | None
    as_of: date | None


def summarize(week: Week, done: Iterable[Done], series: Mapping[date, Standing]) -> Summary:
    """What one week adds up to, from its activities that count and the daily series."""
    done = list(done)
    brought = [activity.brought for activity in done if activity.brought is not None]
    as_of = max((day for day in week.days if day in series), default=None)
    return Summary(
        activities=len(done),
        seconds=sum(activity.seconds or 0 for activity in done),
        # The same total in whatever order the activities come.
        load=math.fsum(one.load for one in brought),
        with_load=len(brought),
        with_our_load=sum(one.source == "ours" for one in brought),
        standing=series[as_of] if as_of is not None else None,
        as_of=as_of,
    )


def block_first_day(test_day: date, weeks: int) -> date:
    """The first day of a marker goal's focus block of `weeks` weeks (spec 3.2, 10.2).

    The block ends with the test week, the week that holds `test_day`, and
    begins on the first day of the week `weeks - 1` weeks before it. Worked out
    when read and stored nowhere.
    """
    return week_of(test_day).first_day - timedelta(weeks=weeks - 1)


def block_last_day_from(today: date, weeks: int) -> date:
    """The last day of a block of `weeks` weeks counted from next week.

    Next week is the week after the one that holds `today`. The day a marker
    goal's form starts from for that length (ruling 4 of step 16 of stage 3).
    """
    next_week = week_of(today).last_day + timedelta(days=1)
    return next_week + timedelta(weeks=weeks) - timedelta(days=1)
