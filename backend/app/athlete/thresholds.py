"""The athlete's thresholds: which value holds on a day, and what may be confirmed (spec 3.1, 6).

A threshold never changes without the athlete confirming it. Every
confirmation is kept as a row of its own (`app.db.models.Threshold`), and the
value that holds on a day follows from the rows: the one with the latest first
day not after it, and among several for the same day the one confirmed last.
So nothing is ever edited, and a correction is one more confirmation.

In this stage the thresholds are the bike's: the FTP, which is the trainer's,
because power is only prescribed there (decision D3), and the two heart rates
that outdoor rides are prescribed by.

The rules are pure functions. The functions at the end read and add rows. A
value confirmed as the model's estimate is held, as it is added, against the
estimate the stored rides give at that moment, so the source a row names is
always true.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, cast
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete.ftp import estimate, evidence
from app.db.models import Athlete, Threshold
from app.ingestion.schemas import SportSettings

Kind = Literal["ftp", "lthr", "max_hr"]
Source = Literal["manual", "imported", "estimated"]

# The sport whose thresholds are kept so far, and its kinds in the order a
# screen lists them.
BIKE = "bike"
KINDS: tuple[Kind, ...] = ("ftp", "lthr", "max_hr")


@dataclass(frozen=True)
class Bounds:
    lowest: int
    highest: int


# What a value may be at all. Defaults (spec 8), wide on purpose: they catch a
# slip of the finger, like a missing digit, and judge nobody's fitness.
BOUNDS: dict[Kind, Bounds] = {
    "ftp": Bounds(50, 600),
    "lthr": Bounds(80, 220),
    "max_hr": Bounds(100, 240),
}

_NAMES: dict[Kind, str] = {"ftp": "An FTP", "lthr": "An LTHR", "max_hr": "A maximum heart rate"}
_UNITS: dict[Kind, str] = {"ftp": "watts", "lthr": "beats per minute", "max_hr": "beats per minute"}


@dataclass(frozen=True)
class Confirmed:
    """One value the athlete confirmed."""

    value: float
    # The first day it holds, on the athlete's calendar.
    valid_from: date
    source: Source
    confirmed_at: datetime


def in_force(confirmed: Iterable[Confirmed], day: date) -> Confirmed | None:
    """The value that holds on `day`, or None when none had been confirmed for it yet.

    `confirmed` comes in the order the values were confirmed. The value with
    the latest first day not after `day` holds; of several for the same first
    day, the one confirmed last.
    """
    held: Confirmed | None = None
    for value in confirmed:
        if value.valid_from <= day and (held is None or value.valid_from >= held.valid_from):
            held = value
    return held


def timeline(confirmed: Iterable[Confirmed]) -> list[Confirmed]:
    """Every value that holds on some day, the one that holds last first.

    A value that was corrected, by a later confirmation for the same first
    day, holds on no day and is left out.
    """
    last_for_its_day = {value.valid_from: value for value in confirmed}
    return [last_for_its_day[day] for day in sorted(last_for_its_day, reverse=True)]


class Refused(Exception):
    """A value that cannot be confirmed. `sentence` says why, in words for a screen."""

    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


# Fixed sentences, like those of `check`: they hold no value of the athlete's.
ONLY_THE_FTP = "Only the FTP has an estimate of ours"
NOT_OUR_ESTIMATE = "That is not our estimate any more. Look at what your rides show again"


class NotOurEstimate(Exception):
    """An FTP claimed as our estimate that is not the estimate now: not now, rather than never.

    `sentence` says so, in words for a screen. Apart from Refused, because the
    same value may be our estimate again once the rides say so.
    """

    def __init__(self) -> None:
        super().__init__(NOT_OUR_ESTIMATE)
        self.sentence = NOT_OUR_ESTIMATE


def check(
    kind: Kind,
    value: float,
    *,
    valid_from: date,
    today: date,
    lthr: float | None = None,
    max_hr: float | None = None,
) -> None:
    """Raise Refused unless `value` can be confirmed for `kind` from `valid_from` on.

    `today` is today on the athlete's calendar. `lthr` and `max_hr` are the
    heart rates that hold on `valid_from`, where there are any: the two are
    held against each other, because a threshold above the maximum would turn
    every heart-rate target into nonsense.

    The sentences hold no value of the athlete's: they are fixed.
    """
    name, unit, bounds = _NAMES[kind], _UNITS[kind], BOUNDS[kind]
    if value != int(value):
        raise Refused(f"{name} is a whole number of {unit}")
    if not bounds.lowest <= value <= bounds.highest:
        raise Refused(f"{name} is between {bounds.lowest} and {bounds.highest} {unit}")
    if valid_from > today:
        raise Refused("A threshold cannot hold from a day that is still to come")
    if kind == "lthr" and max_hr is not None and value >= max_hr:
        raise Refused("The LTHR has to be below the maximum heart rate that holds on that day")
    if kind == "max_hr" and lthr is not None and value <= lthr:
        raise Refused("The maximum heart rate has to be above the LTHR that holds on that day")


@dataclass(frozen=True)
class HeldAtIntervals:
    """The bike's thresholds as Intervals.icu holds them now. Candidates, nothing more."""

    values: dict[Kind, int]
    # Intervals.icu keeps an FTP for the trainer apart from the one for the
    # road. True when the FTP here is that one.
    indoor_ftp: bool


# Of several groups of settings for bikes, the one to read, most wanted first.
_RIDE_TYPES = ("VirtualRide", "Ride")


def held_at_intervals(settings: Sequence[SportSettings]) -> HeldAtIntervals:
    """What Intervals.icu's sport settings hold for the bike (spec 7.1).

    Intervals.icu keeps one entry per group of sports. The one read is the
    group virtual rides belong to, because the FTP here is the trainer's, and
    without one the group of road rides. A value that is not set there, which
    comes as nothing or as zero, is left out.
    """
    group = next(
        (entry for wanted in _RIDE_TYPES for entry in settings if wanted in entry.types), None
    )
    if group is None:
        return HeldAtIntervals(values={}, indoor_ftp=False)
    indoor = bool(group.indoor_ftp)
    held: dict[Kind, int | None] = {
        "ftp": group.indoor_ftp if indoor else group.ftp,
        "lthr": group.lthr,
        "max_hr": group.max_hr,
    }
    return HeldAtIntervals(
        values={kind: value for kind, value in held.items() if value}, indoor_ftp=indoor
    )


# --- stored ---------------------------------------------------------------------------------


def confirmed(session: Session, athlete_id: object) -> dict[Kind, list[Confirmed]]:
    """Everything the athlete confirmed for the bike, by kind, in the order it was confirmed."""
    by_kind: dict[Kind, list[Confirmed]] = defaultdict(list)
    for row in session.scalars(
        select(Threshold)
        .where(
            Threshold.athlete_id == athlete_id,
            Threshold.sport == BIKE,
            Threshold.kind.in_(KINDS),
        )
        # Ids are UUIDv7, which follow the clock: they tell apart two rows
        # confirmed at the same moment.
        .order_by(Threshold.confirmed_at, Threshold.id)
    ):
        by_kind[cast(Kind, row.kind)].append(
            Confirmed(
                value=row.value,
                valid_from=row.valid_from,
                # The table takes only the three sources there are.
                source=cast(Source, row.source),
                confirmed_at=row.confirmed_at,
            )
        )
    return by_kind


def confirm(
    session: Session,
    athlete: Athlete,
    *,
    kind: Kind,
    value: float,
    valid_from: date | None,
    source: Source,
    now: datetime,
) -> bool:
    """Add a value the athlete confirmed. False when it already holds, and nothing was written.

    Without `valid_from` it holds from today on the athlete's calendar. Raises
    Refused, having written nothing, for a value that cannot be confirmed. A
    value confirmed as `estimated` has to be the bike's FTP and the model's
    estimate at this moment (`app.athlete.ftp`), or it raises Refused for any
    other threshold and NotOurEstimate for any other value, again having
    written nothing. A value that already holds on its first day would change
    no day at all, so it is not added: the same confirmation twice leaves
    things as they are.

    The caller owns the transaction.
    """
    today = today_of(athlete, now)
    first_day = valid_from or today
    stored = confirmed(session, athlete.id)
    holding = {one: in_force(stored[one], first_day) for one in KINDS}
    lthr, max_hr = holding["lthr"], holding["max_hr"]
    check(
        kind,
        value,
        valid_from=first_day,
        today=today,
        lthr=lthr.value if lthr else None,
        max_hr=max_hr.value if max_hr else None,
    )
    if source == "estimated":
        _hold_to_the_estimate(session, athlete, kind, value, today)
    held = holding[kind]
    if held is not None and held.value == value:
        return False
    session.add(
        Threshold(
            athlete_id=athlete.id,
            sport=BIKE,
            kind=kind,
            value=value,
            source=source,
            valid_from=first_day,
            confirmed_at=now,
        )
    )
    return True


def _hold_to_the_estimate(
    session: Session, athlete: Athlete, kind: Kind, value: float, today: date
) -> None:
    """Raise unless `value` is the bike's FTP the athlete model estimates now.

    The estimate is of the 90 days that end today, whatever day the value is
    to hold from: that first day is the athlete's own statement. Neither the
    verdict nor the rides still waiting play a part: an estimate below the FTP
    in force, or without the cross-check's support, is still ours to take.
    """
    if kind != "ftp":
        raise Refused(ONLY_THE_FTP)
    found = estimate(evidence(session, athlete.id, today).efforts)
    if found is None or found.value != value:
        raise NotOurEstimate


def today_of(athlete: Athlete, now: datetime) -> date:
    """Today on the athlete's own calendar: the last day a value may hold from."""
    return now.astimezone(ZoneInfo(athlete.timezone)).date()
