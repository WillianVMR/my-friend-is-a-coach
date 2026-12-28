"""The athlete's thresholds: which value holds on a day, and what may be confirmed (spec 3.1, 6).

A threshold never changes without the athlete confirming it. Every
confirmation is kept as a row of its own (`app.db.models.Threshold`), and the
value that holds on a day follows from the rows: the one with the latest first
day not after it, and among several for the same day the one confirmed last.
So nothing is ever edited, and a correction is one more confirmation.

There are nine thresholds (`THRESHOLDS`), each a sport and a kind: the
bike's FTP, which is the trainer's, because power is only prescribed there
(decision D3), and its LTHR and maximum heart rate; the run's threshold pace,
LTHR and maximum heart rate; and the swim's CSS, LTHR and maximum heart rate
(the swim's heart rates decided by the athlete on 2026-12-07, step 4 of stage
3, for the heart-rate load of a swim). Each sport's values are its own: the
run's heart rates are held against each other, and so are the swim's, never
against the bike's. A pace is kept in whole
seconds, per kilometre for the run and per 100 m for the swim, where it may
stand on a half second (`app.athlete.pace`).

The rules are pure functions. The functions at the end read and add rows. A
value confirmed as the model's estimate is held, as it is added, against the
estimate the stored rides give at that moment, so the source a row names is
always true. Since step A2 of stage 5 the run's threshold pace has an estimate
of ours too, from critical speed (`app.athlete.critical_speed`), held the same
way against the stored runs, and taken only where it stands as a proposal. Since
step A4 so has the swim's CSS, from the fastest 400 m and 200 m laps of the pool
swims (`app.athlete.css_laps`), held and taken the same way.
"""

import math
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, cast
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete import critical_speed, css_laps
from app.athlete.availability import Sport
from app.athlete.ftp import Assessment, Evidence, assess, evidence
from app.athlete.pace import (
    CSS_HIGHEST,
    CSS_LOWEST,
    THRESHOLD_PACE_HIGHEST,
    THRESHOLD_PACE_LOWEST,
    pace_of_speed,
    write_pace,
)

# A value that cannot be confirmed raises the exception of `app.athlete.pace`,
# so a text that is no pace and a value that cannot be are refused alike. It
# is named here too, where it has always been imported from.
from app.athlete.pace import Refused as Refused
from app.db.models import Athlete, Threshold
from app.ingestion.schemas import SportSettings

Kind = Literal["ftp", "threshold_pace", "css", "lthr", "max_hr"]
# The bike's kinds.
BikeKind = Literal["ftp", "lthr", "max_hr"]
Source = Literal["manual", "imported", "estimated"]

BIKE: Sport = "bike"
BIKE_KINDS: tuple[BikeKind, ...] = ("ftp", "lthr", "max_hr")
# Each sport's kinds, in the order a screen lists them; the sports in the
# order bike, run, swim (decided by the athlete on 2026-12-06, step 2 of
# stage 3; the swim's heart rates on 2026-12-07, step 4 of stage 3). Nothing
# else is a threshold: the run and the swim have no FTP.
KINDS: dict[Sport, tuple[Kind, ...]] = {
    "bike": BIKE_KINDS,
    "run": ("threshold_pace", "lthr", "max_hr"),
    "swim": ("css", "lthr", "max_hr"),
}
THRESHOLDS: tuple[tuple[Sport, Kind], ...] = tuple(
    (sport, kind) for sport, kinds in KINDS.items() for kind in kinds
)


@dataclass(frozen=True)
class Bounds:
    lowest: int
    highest: int


# What a value may be at all. Defaults (spec 8), wide on purpose: they catch a
# slip of the finger, like a missing digit, and judge nobody's fitness. The
# run's and the swim's were decided by the athlete on 2026-12-06, step 2 of
# stage 3: the run's heart rates as the bike's, a threshold pace from 2:30 to
# 10:00 per kilometre and a CSS from 0:50 to 5:00 per 100 m, in seconds. The
# swim's heart rates as the run's (decided on 2026-12-07, step 4 of stage 3).
BOUNDS: dict[tuple[Sport, Kind], Bounds] = {
    ("bike", "ftp"): Bounds(50, 600),
    ("bike", "lthr"): Bounds(80, 220),
    ("bike", "max_hr"): Bounds(100, 240),
    ("run", "threshold_pace"): Bounds(THRESHOLD_PACE_LOWEST, THRESHOLD_PACE_HIGHEST),
    ("run", "lthr"): Bounds(80, 220),
    ("run", "max_hr"): Bounds(100, 240),
    ("swim", "css"): Bounds(CSS_LOWEST, CSS_HIGHEST),
    ("swim", "lthr"): Bounds(80, 220),
    ("swim", "max_hr"): Bounds(100, 240),
}


@dataclass(frozen=True)
class _Words:
    """How the fixed sentences of `check` name a kind and its unit."""

    name: str
    unit: str
    # A pace, whose bounds are written as paces (`2:30`), not as numbers.
    pace: bool = False
    # Whether a value may stand on a half: only a CSS, which test times give so.
    half: bool = False


_WORDS: dict[Kind, _Words] = {
    "ftp": _Words("An FTP", "watts"),
    "lthr": _Words("An LTHR", "beats per minute"),
    "max_hr": _Words("A maximum heart rate", "beats per minute"),
    "threshold_pace": _Words("A threshold pace", "per kilometre", pace=True),
    "css": _Words("A CSS", "per 100 m", pace=True, half=True),
}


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


# Fixed sentences: they hold no value of the athlete's. The first three are `check`'s,
# beside those it builds from `_WORDS` and `BOUNDS`.
DAY_STILL_TO_COME = "A threshold cannot hold from a day that is still to come"
LTHR_NOT_BELOW = "The LTHR has to be below the maximum heart rate that holds on that day"
MAX_HR_NOT_ABOVE = "The maximum heart rate has to be above the LTHR that holds on that day"
NOT_A_THRESHOLD = "That sport has no such threshold"
# Since step A2 of stage 5 the run's threshold pace has an estimate of ours too, and
# since step A4 the swim's CSS.
ONLY_THE_ESTIMATED = (
    "Only the FTP, the run's threshold pace and the swim's CSS have an estimate of ours"
)
NOT_OUR_ESTIMATE = "That is not our estimate any more. Look at what your rides show again"
NOT_OUR_PACE = "That is not a pace your runs propose now. Look at what your runs show again"
NOT_OUR_CSS = "That is not a CSS your swims propose now. Look at what your swims show again"


class NotOurEstimate(Exception):
    """A value claimed as our estimate that is not the estimate now: not now, rather than
    never.

    `sentence` says so, in words for a screen: the FTP's by default, the run's
    threshold pace's `NOT_OUR_PACE`, the swim's CSS's `NOT_OUR_CSS`. Apart from
    Refused, because the same value may be our estimate again once the rides, the
    runs or the swims say so.
    """

    def __init__(self, sentence: str = NOT_OUR_ESTIMATE) -> None:
        super().__init__(sentence)
        self.sentence = sentence


def check(
    sport: Sport,
    kind: Kind,
    value: float,
    *,
    valid_from: date,
    today: date,
    lthr: float | None = None,
    max_hr: float | None = None,
) -> None:
    """Raise Refused unless `value` can be confirmed for `sport` and `kind` from `valid_from` on.

    `today` is today on the athlete's calendar. `lthr` and `max_hr` are the
    heart rates of the same sport that hold on `valid_from`, where there are
    any: the two are held against each other, because a threshold above the
    maximum would turn every heart-rate target into nonsense. Another sport's
    are never given.

    In this order: a pair that is not one of `THRESHOLDS`, the form of the
    number, the bounds, a day still to come, the two heart rates against each
    other. The sentences hold no value of the athlete's: they are fixed.
    """
    if (sport, kind) not in THRESHOLDS:
        # A ruling of step 2 of stage 3: refused like any value that cannot be.
        raise Refused(NOT_A_THRESHOLD)
    words, bounds = _WORDS[kind], BOUNDS[(sport, kind)]
    if words.half and value * 2 != int(value * 2):
        raise Refused(form_sentence(kind))
    if not words.half and value != int(value):
        raise Refused(form_sentence(kind))
    if not bounds.lowest <= value <= bounds.highest:
        if words.pace:
            lowest, highest = write_pace(bounds.lowest), write_pace(bounds.highest)
            raise Refused(f"{words.name} is between {lowest} and {highest} {words.unit}")
        raise Refused(f"{words.name} is between {bounds.lowest} and {bounds.highest} {words.unit}")
    if valid_from > today:
        raise Refused(DAY_STILL_TO_COME)
    if kind == "lthr" and max_hr is not None and value >= max_hr:
        raise Refused(LTHR_NOT_BELOW)
    if kind == "max_hr" and lthr is not None and value <= lthr:
        raise Refused(MAX_HR_NOT_ABOVE)


def form_sentence(kind: Kind) -> str:
    """The sentence `check` refuses a value of `kind` with when it is off its steps: a whole
    number, or a whole or a half for a CSS. A marker goal's target that is not finite is
    refused with it too (`app.athlete.goals.check_marker`), so the two cannot drift apart."""
    words = _WORDS[kind]
    if words.half:
        return f"{words.name} is a whole or a half number of seconds {words.unit}"
    unit = f"seconds {words.unit}" if words.pace else words.unit
    return f"{words.name} is a whole number of {unit}"


@dataclass(frozen=True)
class HeldAtIntervals:
    """The thresholds as Intervals.icu holds them now. Candidates, nothing more."""

    # By sport and kind, in the order of `THRESHOLDS`, only what is held. A
    # pace in the unit we store it in: seconds per kilometre or per 100 m.
    values: dict[tuple[Sport, Kind], float]
    # Intervals.icu keeps an FTP for the trainer apart from the one for the
    # road. True when the bike's FTP here is that one.
    indoor_ftp: bool


# Of several groups of settings for a sport, the one to read, most wanted
# first. For bikes the trainer's. For runs and swims a ruling of step 2 of
# stage 3: the group of the plain sport, then the others it may hold.
_RIDE_TYPES = ("VirtualRide", "Ride")
_RUN_TYPES = ("Run", "VirtualRun", "TrailRun")
_SWIM_TYPES = ("Swim", "OpenWaterSwim")


def _group(settings: Sequence[SportSettings], wanted: tuple[str, ...]) -> SportSettings | None:
    return next((entry for one in wanted for entry in settings if one in entry.types), None)


def _pace(speed: float | None, metres: int, bounds: Bounds) -> float | None:
    """A threshold pace Intervals.icu holds, in seconds per `metres`; None when there is none.

    It is read as a speed in metres per second, whatever its `pace_units`
    names (`app.athlete.pace.pace_of_speed`), a unit still **Verify** for both
    sports (spec 7.1, R49). A speed not set, zero or below, is none. So is a
    pace outside the bounds of its threshold, and nothing is offered that
    could not be confirmed (a ruling of step 2 of stage 3). The bounds catch a
    number kept in seconds, per kilometre or per 100 m, which read as a speed
    comes out at a few seconds; they do not catch one kept in minutes, which
    read as a speed can land inside them. That is left to the athlete, who
    sees what is offered before confirming it.
    """
    if speed is None or not math.isfinite(speed) or speed <= 0:
        return None
    pace = pace_of_speed(speed, metres)
    return pace if bounds.lowest <= pace <= bounds.highest else None


def held_at_intervals(settings: Sequence[SportSettings]) -> HeldAtIntervals:
    """What Intervals.icu's sport settings hold for the nine thresholds (spec 7.1).

    Intervals.icu keeps one entry per group of sports. For the bike the one
    read is the group virtual rides belong to, because the FTP here is the
    trainer's, and without one the group of road rides. For the run, the group
    of runs, then of virtual runs, then of trail runs: its LTHR, its maximum
    heart rate and its threshold pace. For the swim, the group of swims, then
    of open-water swims: its threshold pace as the CSS, its LTHR and its
    maximum heart rate (the heart rates decided by the athlete on 2026-12-07,
    step 4 of stage 3). A value that is not set there, which comes as nothing or as
    zero, is left out, and so is a pace outside its bounds (`_pace`).
    """
    held: dict[tuple[Sport, Kind], float | None] = {}
    bike = _group(settings, _RIDE_TYPES)
    indoor = bike is not None and bool(bike.indoor_ftp)
    if bike is not None:
        held[(BIKE, "ftp")] = bike.indoor_ftp if indoor else bike.ftp
        held[(BIKE, "lthr")] = bike.lthr
        held[(BIKE, "max_hr")] = bike.max_hr
    run = _group(settings, _RUN_TYPES)
    if run is not None:
        held[("run", "threshold_pace")] = _pace(
            run.threshold_pace, 1000, BOUNDS[("run", "threshold_pace")]
        )
        held[("run", "lthr")] = run.lthr
        held[("run", "max_hr")] = run.max_hr
    swim = _group(settings, _SWIM_TYPES)
    if swim is not None:
        held[("swim", "css")] = _pace(swim.threshold_pace, 100, BOUNDS[("swim", "css")])
        held[("swim", "lthr")] = swim.lthr
        held[("swim", "max_hr")] = swim.max_hr
    return HeldAtIntervals(
        values={pair: value for pair in THRESHOLDS if (value := held.get(pair))},
        indoor_ftp=indoor,
    )


# --- stored ---------------------------------------------------------------------------------


def confirmed(session: Session, athlete_id: object, sport: Sport) -> dict[Kind, list[Confirmed]]:
    """Everything the athlete confirmed for `sport`, by kind, in the order it was confirmed.

    Only the sport's own kinds (`KINDS`): another sport's values are never read
    as this one's.
    """
    by_kind: dict[Kind, list[Confirmed]] = defaultdict(list)
    for row in session.scalars(
        select(Threshold)
        .where(
            Threshold.athlete_id == athlete_id,
            Threshold.sport == sport,
            Threshold.kind.in_(KINDS[sport]),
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
    sport: Sport,
    kind: Kind,
    value: float,
    valid_from: date | None,
    source: Source,
    now: datetime,
) -> bool:
    """Add a value the athlete confirmed. False when it already holds, and nothing was written.

    The value is stored for `sport`, and held against that sport's own heart
    rates. Without `valid_from` it holds from today on the athlete's calendar.
    Raises Refused, having written nothing, for a value that cannot be
    confirmed, a pair that is not a threshold among them. A value confirmed as
    `estimated` has to be the bike's FTP, the run's threshold pace or the swim's CSS, and the
    model's estimate at this moment (`_hold_to_the_estimate`), or it raises
    Refused for any other threshold and NotOurEstimate for any other value,
    again having written nothing. A value that already holds on its first day would change
    no day at all, so it is not added: the same confirmation twice leaves
    things as they are.

    The caller owns the transaction.
    """
    today = today_of(athlete, now)
    first_day = valid_from or today
    # The sport's own values alone: its heart rates are held against each
    # other, never against another sport's. A pair that is not a threshold is
    # refused by `check` before `holding` is asked for it.
    stored = confirmed(session, athlete.id, sport)
    holding = {one: in_force(stored[one], first_day) for one in KINDS[sport]}
    lthr, max_hr = holding.get("lthr"), holding.get("max_hr")
    check(
        sport,
        kind,
        value,
        valid_from=first_day,
        today=today,
        lthr=lthr.value if lthr else None,
        max_hr=max_hr.value if max_hr else None,
    )
    if source == "estimated":
        _hold_to_the_estimate(session, athlete, sport, kind, value, today)
    held = holding[kind]
    if held is not None and held.value == value:
        return False
    session.add(
        Threshold(
            athlete_id=athlete.id,
            sport=sport,
            kind=kind,
            value=value,
            source=source,
            valid_from=first_day,
            confirmed_at=now,
        )
    )
    return True


def _hold_to_the_estimate(
    session: Session, athlete: Athlete, sport: Sport, kind: Kind, value: float, today: date
) -> None:
    """Raise unless `value` is the bike's FTP, the run's threshold pace or the swim's CSS, the
    athlete model estimates now.

    The estimate is the one the assessment of this moment rests on (its `basis`,
    `app.athlete.ftp.assess`): the 20-minute one wherever it leads, the one from
    shorter efforts where that one speaks (step A5 of stage 5). It is of the 90 days
    that end today, held against the FTP in force today, whatever day the value is to
    hold from: that first day is the athlete's own statement. Otherwise neither the
    verdict nor the rides still waiting play a part: an estimate below the FTP in
    force, or without the cross-check's support, is still ours to take.

    The row stored says `estimated` and nothing more: the table's sources are three
    (R379), so which of the two estimates was taken is not kept.

    The run's threshold pace (step A2 of stage 5) is held more tightly: the value has to
    be the pace the assessment of the 90 days that end today proposes, in whole seconds
    per kilometre, and the verdict has to be one under which it may be taken
    (`critical_speed.MAY_BE_TAKEN`): faster than the pace in force by more than the
    margin, or a candidate with none in force, as an FTP may be taken with none. A pace
    in line with the one in force, or slower, is never ours to take.

    The swim's CSS (step A4 of stage 5) is held as the run's pace is: the value has to be
    the CSS the fastest laps of the 90 days that end today give, whole or half, under a
    verdict of `css_laps.MAY_BE_TAKEN`.
    """
    if (sport, kind) == ("run", "threshold_pace"):
        assessment = threshold_pace_assessed(session, athlete.id, today).assessment
        if assessment.verdict not in critical_speed.MAY_BE_TAKEN or assessment.pace != value:
            raise NotOurEstimate(NOT_OUR_PACE)
        return
    if (sport, kind) == ("swim", "css"):
        swim = css_assessed(session, athlete.id, today).assessment
        if swim.verdict not in css_laps.MAY_BE_TAKEN or swim.css != value:
            raise NotOurEstimate(NOT_OUR_CSS)
        return
    if (sport, kind) != (BIKE, "ftp"):
        raise Refused(ONLY_THE_ESTIMATED)
    found = ftp_assessed(session, athlete.id, today).assessment.value
    if found is None or found != value:
        raise NotOurEstimate


@dataclass(frozen=True)
class FtpAssessed:
    """The bike's FTP in force today, the evidence of the last 90 days, and what is made of
    them (`app.athlete.ftp.assess`)."""

    held: Confirmed | None
    evidence: Evidence
    assessment: Assessment


def ftp_assessed(session: Session, athlete_id: uuid.UUID, today: date) -> FtpAssessed:
    """What `GET /athlete/threshold-proposals` answers of the bike's FTP, read in one place: the
    route and the weekly rules (step 5 of stage 4) both read it here, and so does taking
    the estimate (`confirm`). A proposal stands when the verdict is `proposed`, of the
    estimate its `basis` names (step A5 of stage 5)."""
    held = in_force(confirmed(session, athlete_id, BIKE)["ftp"], today)
    found = evidence(session, athlete_id, today)
    # A confirmed FTP is always a whole number of watts (`check`).
    return FtpAssessed(
        held=held,
        evidence=found,
        assessment=assess(found.efforts, int(held.value) if held is not None else None),
    )


@dataclass(frozen=True)
class PaceAssessed:
    """The run's threshold pace in force today, the runs' evidence of the last 90 days, and
    what is made of them (`app.athlete.critical_speed.assess`)."""

    held: Confirmed | None
    evidence: critical_speed.Evidence
    assessment: critical_speed.Assessment


def threshold_pace_assessed(session: Session, athlete_id: uuid.UUID, today: date) -> PaceAssessed:
    """What `GET /athlete/threshold-proposals` answers of the run's threshold pace, read in one
    place, as `ftp_assessed` is for the FTP: the route and taking the estimate (`confirm`)
    both read it here (step A2 of stage 5). Reads stored numbers and stores nothing."""
    held = in_force(confirmed(session, athlete_id, "run")["threshold_pace"], today)
    found = critical_speed.evidence(session, athlete_id, today)
    # A confirmed threshold pace is always a whole number of seconds per km (`check`).
    return PaceAssessed(
        held=held,
        evidence=found,
        assessment=critical_speed.assess(
            found.efforts, int(held.value) if held is not None else None
        ),
    )


@dataclass(frozen=True)
class CssAssessed:
    """The swim's CSS in force today, the pool swims' evidence of the last 90 days, and what
    is made of them (`app.athlete.css_laps.assess`)."""

    held: Confirmed | None
    evidence: css_laps.Evidence
    assessment: css_laps.Assessment


def css_assessed(session: Session, athlete_id: uuid.UUID, today: date) -> CssAssessed:
    """What `GET /athlete/threshold-proposals` answers of the swim's CSS, read in one place, as
    `threshold_pace_assessed` is for the run: the route and taking the estimate (`confirm`)
    both read it here (step A4 of stage 5). Reads stored laps and stores nothing."""
    held = in_force(confirmed(session, athlete_id, "swim")["css"], today)
    found = css_laps.evidence(session, athlete_id, today)
    # A confirmed CSS is a whole or a half number of seconds per 100 m (`check`).
    return CssAssessed(
        held=held,
        evidence=found,
        assessment=css_laps.assess(
            found.long, found.short, held.value if held is not None else None
        ),
    )


def today_of(athlete: Athlete, now: datetime) -> date:
    """Today on the athlete's own calendar: the last day a value may hold from."""
    return now.astimezone(ZoneInfo(athlete.timezone)).date()
