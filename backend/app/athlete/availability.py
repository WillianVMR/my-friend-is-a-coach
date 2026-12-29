"""The athlete's weekly template of windows, and the limits on their week (spec 3).

A window is a stretch of a weekday when the athlete can train, on their own
clock: kept without a zone and never converted. It may name the sports that
fit in it; naming none means any sport. A weekday without a window is a day
they cannot train. The limits are how many sessions fit in a day and, if the
athlete says so, how many hours in a week; without that the windows are the
limit.

An override sets the windows of one day of the calendar in place of the
template's for its weekday; an empty list is a day the athlete cannot train.
Its day is from today to `OVERRIDE_DAYS_AHEAD` days on. One whose day has
passed stays stored, is no longer listed, and can no longer be changed or
removed; nothing but the athlete removes one.

The rule for one day's windows is `day_fault`. The overrides of single days
use it too, so it answers the fault as the tail of a sentence, which each
caller puts into a sentence of its own: the template names the day in front,
an override says it on its own.

The rules are pure functions. The functions at the end read and write rows;
each write holds the athlete's row first, like every write of the athlete's
inputs.
"""

import itertools
import math
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete.inputs import (
    PLANNING_DEFAULTS,
    Refused,
    lock_athlete,
    planning_setting,
    set_planning,
)
from app.db.models import Athlete, AvailabilityOverride, AvailabilityWindow

Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
Sport = Literal["bike", "run", "swim"]

WEEKDAYS: tuple[Weekday, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_NAMES: dict[Weekday, str] = {
    "mon": "Monday",
    "tue": "Tuesday",
    "wed": "Wednesday",
    "thu": "Thursday",
    "fri": "Friday",
    "sat": "Saturday",
    "sun": "Sunday",
}
# The order a window's sports are stored and answered in.
SPORTS: tuple[Sport, ...] = ("bike", "run", "swim")

# Bounds that catch a slip of the finger and judge nobody's week.
WINDOWS_PER_DAY_MAX = 4
WINDOW_MINUTES_MIN = 15
WEEKLY_HOURS_MIN = 1
WEEKLY_HOURS_MAX = 40

# The tails of the sentences for a day's windows, in the order they are
# checked. Lower case: each caller puts one into a sentence of its own. No
# full stop, and no value the athlete typed.
TOO_MANY_WINDOWS = "a day can have at most 4 windows"
ENDS_BEFORE_IT_STARTS = "a window has to end after it starts"
TOO_SHORT = "a window has to be at least 15 minutes long"
NO_SPORTS = "a window that names sports has to name at least one"
OVERLAP = "two windows overlap"
# All that `day_fault` can answer, in that order.
DAY_FAULTS = (TOO_MANY_WINDOWS, ENDS_BEFORE_IT_STARTS, TOO_SHORT, NO_SPORTS, OVERLAP)

# The fixed sentence for the weekly limit, checked after every day.
WEEKLY_HOURS_OUT_OF_BOUNDS = "The weekly hours have to be between 1 and 40, in half hours"

# An override's day is from today to this many days on, both included.
OVERRIDE_DAYS_AHEAD = 365

# The fixed sentences for an override's day, checked before its windows.
OVERRIDE_DAY_HAS_PASSED = "A day that has passed cannot be changed"
OVERRIDE_TOO_FAR_AHEAD = "A day can be set at most 365 days ahead"


@dataclass(frozen=True)
class Window:
    """A stretch of a day on the athlete's clock, and the sports that fit in it (None: any)."""

    start: time
    end: time
    sports: tuple[str, ...] | None


def _seconds(moment: time) -> int:
    return moment.hour * 3600 + moment.minute * 60 + moment.second


def length_seconds(window: Window) -> int:
    """How long a window is, in seconds."""
    return _seconds(window.end) - _seconds(window.start)


def day_fault(windows: Sequence[Window]) -> str | None:
    """The first fault of one day's windows, as the tail of a sentence; None if there is none.

    In this order: more than `WINDOWS_PER_DAY_MAX` windows; then each window in
    the order given, ending at or before its start (a window across midnight
    is one), shorter than `WINDOW_MINUTES_MIN`, naming an empty list of
    sports; then two that overlap, judged on the windows ordered by start. One
    that starts when the one before it ends does not overlap it; two with the
    same start do.
    """
    if len(windows) > WINDOWS_PER_DAY_MAX:
        return TOO_MANY_WINDOWS
    for window in windows:
        if window.end <= window.start:
            return ENDS_BEFORE_IT_STARTS
        if length_seconds(window) < WINDOW_MINUTES_MIN * 60:
            return TOO_SHORT
        if window.sports is not None and not window.sports:
            return NO_SPORTS
    by_start = sorted(windows, key=lambda one: one.start)
    # Ordered by start, any two that overlap make a pair next to each other overlap.
    for before, after in itertools.pairwise(by_start):
        if after.start < before.end:
            return OVERLAP
    return None


def on_day(day: Weekday, tail: str) -> str:
    """A tail of `day_fault` as the template's sentence: "On Tuesday, two windows overlap"."""
    return f"On {DAY_NAMES[day]}, {tail}"


def on_its_own(tail: str) -> str:
    """A tail of `day_fault` as an override's sentence: "Two windows overlap"."""
    return tail[:1].upper() + tail[1:]


def check_week(week: Mapping[Weekday, Sequence[Window]]) -> None:
    """Refused for the first fault of the week, the days from Monday on.

    A day not given has no windows, so it has no fault.
    """
    for day in WEEKDAYS:
        tail = day_fault(week.get(day, []))
        if tail is not None:
            raise Refused(on_day(day, tail))


def weekly_minutes(hours: float | None) -> int | None:
    """The weekly limit in the whole minutes stored; None for none. Refused out of bounds.

    From `WEEKLY_HOURS_MIN` to `WEEKLY_HOURS_MAX` hours, both included, in half
    hours: twice the hours is a whole number, so the minutes are too.
    """
    if hours is None:
        return None
    if (
        not math.isfinite(hours)
        or not WEEKLY_HOURS_MIN <= hours <= WEEKLY_HOURS_MAX
        or not (hours * 2).is_integer()
    ):
        raise Refused(WEEKLY_HOURS_OUT_OF_BOUNDS)
    return round(hours * 60)


def weekly_hours(minutes: int | None) -> float | None:
    """The stored weekly limit in hours, as answered; None for none."""
    return minutes / 60 if minutes is not None else None


def override_last_day(today: date) -> date:
    """The latest day an override may be set for."""
    return today + timedelta(days=OVERRIDE_DAYS_AHEAD)


def check_override_day(day: date, *, today: date) -> None:
    """Refused when the day has passed: it is on record, and stays as it was.

    What giving a day back to the template asks of the day. A day after the
    last day has no override to give back, so it is no fault here.
    """
    if day < today:
        raise Refused(OVERRIDE_DAY_HAS_PASSED)


def check_override(day: date, windows: Sequence[Window], *, today: date) -> None:
    """Refused for the first fault of an override: its day, then its windows.

    In this order: a day before today; a day after `override_last_day`; then
    the first fault of `day_fault`, said on its own. Today and the last day
    are both allowed. No windows is a day the athlete cannot train, which is
    no fault.
    """
    check_override_day(day, today=today)
    if day > override_last_day(today):
        raise Refused(OVERRIDE_TOO_FAR_AHEAD)
    tail = day_fault(windows)
    if tail is not None:
        raise Refused(on_its_own(tail))


def ordered_sports(sports: Iterable[str] | None) -> list[str] | None:
    """A window's sports in the order bike, run, swim. None (any sport) stays None.

    All three named stay named: that is not turned into any sport.
    """
    if sports is None:
        return None
    named = set(sports)
    return [sport for sport in SPORTS if sport in named]


def clock_time(text: str) -> time:
    """A time written "HH:MM", as the model lets it through."""
    hours, minutes = text.split(":")
    return time(int(hours), int(minutes))


def clock_text(moment: time) -> str:
    """A time as "HH:MM"."""
    return f"{moment.hour:02d}:{moment.minute:02d}"


def windows_seconds(windows: Iterable[Window]) -> int:
    """The lengths of the windows added up, in seconds."""
    return sum(length_seconds(window) for window in windows)


def by_start(windows: Iterable[Window]) -> list[Window]:
    """Windows ordered by start, their sports in the order stored."""
    return sorted(
        (
            Window(start=one.start, end=one.end, sports=_tuple(ordered_sports(one.sports)))
            for one in windows
        ),
        key=lambda one: one.start,
    )


def _tuple(sports: list[str] | None) -> tuple[str, ...] | None:
    return tuple(sports) if sports is not None else None


def to_stored(windows: Iterable[Window]) -> list[dict[str, Any]]:
    """An override's windows as kept in its JSON column: by start, sports bike, run, swim.

    So the same windows sent in another order, or with their sports in
    another order, are kept the same.
    """
    return [
        {
            "start": clock_text(one.start),
            "end": clock_text(one.end),
            "sports": list(one.sports) if one.sports is not None else None,
        }
        for one in by_start(windows)
    ]


def from_stored(stored: Iterable[Mapping[str, Any]]) -> list[Window]:
    """An override's windows as kept, read back the way windows sent are: by start."""
    return by_start(
        Window(
            start=clock_time(one["start"]),
            end=clock_time(one["end"]),
            sports=_tuple(one["sports"]),
        )
        for one in stored
    )


def windows_on(
    day: date,
    template: Mapping[Weekday, Sequence[Window]],
    overrides: Mapping[date, Sequence[Window]],
) -> tuple[Window, ...]:
    """The windows that hold on a day of the calendar (spec 3.3).

    The day's own windows when `overrides` names it, none meaning the athlete
    cannot train that day; otherwise the template's for its weekday, and none
    for a weekday the template does not name.
    """
    if day in overrides:
        return tuple(overrides[day])
    return tuple(template.get(WEEKDAYS[day.weekday()], ()))


# --- stored ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Limits:
    """The limits on the athlete's week as stored."""

    max_sessions_per_day: int
    weekly_minutes_max: int | None


def stored_week(session: Session, athlete_id: uuid.UUID) -> dict[Weekday, list[Window]]:
    """The athlete's template: every weekday, Monday first, each day's windows by start."""
    week: dict[Weekday, list[Window]] = {day: [] for day in WEEKDAYS}
    rows = session.scalars(
        select(AvailabilityWindow)
        .where(AvailabilityWindow.athlete_id == athlete_id)
        .order_by(AvailabilityWindow.start_time)
    )
    for row in rows:
        # The table takes only the seven weekdays.
        week[row.weekday].append(  # type: ignore[index]
            Window(start=row.start_time, end=row.end_time, sports=_tuple(row.sports))
        )
    return week


def stored_limits(session: Session, athlete_id: uuid.UUID) -> Limits:
    """The athlete's limits, or the defaults before any were saved."""
    row = planning_setting(session, athlete_id)
    if row is None:
        return Limits(
            max_sessions_per_day=PLANNING_DEFAULTS["max_sessions_per_day"],
            weekly_minutes_max=PLANNING_DEFAULTS["weekly_minutes_max"],
        )
    return Limits(
        max_sessions_per_day=row.max_sessions_per_day,
        weekly_minutes_max=row.weekly_minutes_max,
    )


def save_week(
    session: Session,
    athlete: Athlete,
    week: Mapping[Weekday, Sequence[Window]],
    *,
    max_sessions_per_day: int,
    weekly_hours_max: float | None,
) -> bool:
    """Replace the athlete's template and limits with what was sent. False when nothing changed.

    Raises Refused for the first fault, having written nothing: the days from
    Monday on, then the weekly hours. A day not sent has no windows: what is
    stored and not sent is removed.

    Only what differs is written. A window is known by its weekday and start:
    one whose end or sports changed is changed in place, one no longer sent is
    removed, a new one is added. The same week twice writes nothing, and
    leaves every `updated_at` where it was. Of the planning row only the
    limits are written; the preferences stay as they were.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
    check_week(week)
    minutes = weekly_minutes(weekly_hours_max)

    wanted: dict[tuple[str, time], Window] = {
        (day, one.start): one for day in WEEKDAYS for one in by_start(week.get(day, []))
    }
    rows = session.scalars(
        select(AvailabilityWindow).where(AvailabilityWindow.athlete_id == athlete.id)
    ).all()
    changed = False
    kept: set[tuple[str, time]] = set()
    for row in rows:
        key = (row.weekday, row.start_time)
        one = wanted.get(key)
        if one is None:
            session.delete(row)
            changed = True
            continue
        kept.add(key)
        sports = list(one.sports) if one.sports is not None else None
        if row.end_time != one.end:
            row.end_time = one.end
            changed = True
        if row.sports != sports:
            row.sports = sports
            changed = True
    # The removals go to the database before the additions. The unit of work
    # inserts before it deletes, which the unique weekday and start would
    # refuse if a new row ever took the key of a removed one. Matching by key
    # means none does today; this keeps it so if the matching changes.
    session.flush()
    for (day, start), one in wanted.items():
        if (day, start) in kept:
            continue
        session.add(
            AvailabilityWindow(
                athlete_id=athlete.id,
                weekday=day,
                start_time=start,
                end_time=one.end,
                sports=list(one.sports) if one.sports is not None else None,
            )
        )
        changed = True

    limits = {"max_sessions_per_day": max_sessions_per_day, "weekly_minutes_max": minutes}
    return set_planning(session, athlete.id, limits) or changed


@dataclass(frozen=True)
class Override:
    """One day of the calendar whose windows are the athlete's own, not the template's."""

    day: date
    windows: list[Window]


def overrides_from(session: Session, athlete_id: uuid.UUID, today: date) -> list[Override]:
    """The athlete's overrides from `today` on, oldest first, however far ahead.

    The ones whose day has passed stay stored and are left out.
    """
    rows = session.scalars(
        select(AvailabilityOverride)
        .where(
            AvailabilityOverride.athlete_id == athlete_id,
            AvailabilityOverride.local_date >= today,
        )
        .order_by(AvailabilityOverride.local_date)
    )
    return [Override(day=row.local_date, windows=from_stored(row.windows)) for row in rows]


def overrides_between(
    session: Session, athlete_id: uuid.UUID, first_day: date, last_day: date
) -> list[Override]:
    """The athlete's overrides from `first_day` to `last_day`, both included, oldest first,
    the ones whose day has passed included.

    What a week is checked against when it is edited reads the single days of all
    its seven days as stored (step 11 of stage 3): a session already on a past day
    stays inside or outside the window its day had.
    """
    rows = session.scalars(
        select(AvailabilityOverride)
        .where(
            AvailabilityOverride.athlete_id == athlete_id,
            AvailabilityOverride.local_date >= first_day,
            AvailabilityOverride.local_date <= last_day,
        )
        .order_by(AvailabilityOverride.local_date)
    )
    return [Override(day=row.local_date, windows=from_stored(row.windows)) for row in rows]


def _override(session: Session, athlete_id: uuid.UUID, day: date) -> AvailabilityOverride | None:
    return session.scalars(
        select(AvailabilityOverride).where(
            AvailabilityOverride.athlete_id == athlete_id,
            AvailabilityOverride.local_date == day,
        )
    ).first()


def set_override(
    session: Session, athlete: Athlete, day: date, windows: Sequence[Window], *, today: date
) -> bool:
    """Set the windows of one day, replacing what it had. False when nothing changed.

    Raises Refused for the first fault (`check_override`), having written
    nothing. A day that had an override has its row changed in place. The
    same windows twice, in whatever order and with their sports in whatever
    order, write nothing and leave `updated_at` where it was. `today` is today
    on the athlete's calendar.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
    check_override(day, windows, today=today)
    wanted = to_stored(windows)
    row = _override(session, athlete.id, day)
    if row is None:
        session.add(AvailabilityOverride(athlete_id=athlete.id, local_date=day, windows=wanted))
        return True
    if row.windows == wanted:
        return False
    row.windows = wanted
    return True


def clear_override(session: Session, athlete: Athlete, day: date, *, today: date) -> bool:
    """Give one day back to the weekly template. False when it had no override.

    Raises Refused when the day has passed, having written nothing. Removes
    the athlete's row for that day and no other; a day without one, however
    far ahead, changes nothing. Nothing else in the application removes an
    override. `today` is today on the athlete's calendar.

    The caller owns the transaction.
    """
    lock_athlete(session, athlete)
    check_override_day(day, today=today)
    row = _override(session, athlete.id, day)
    if row is None:
        return False
    session.delete(row)
    return True
