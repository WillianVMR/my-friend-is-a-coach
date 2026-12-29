"""What the Statistics screen reads by week (spec 4.3 and 16).

Reads only, and stores nothing: a week's sums follow at once from stored numbers
(spec 8.9), and so does what the matching of planned and done gives (spec 13.1) and how
the time done was spread over the zones (spec 11.4). An answer is whole weeks, the ones
that end with the week holding the athlete's today, oldest first; the frontend never
works out a week. Each week also says its four weeks, itself and the three before it, so
three weeks more than those answered are read.
"""

import math
import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal, cast
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adaptation import compliance, distribution
from app.adaptation.distribution import Counted, Reason, Scope, counted_or_why
from app.adaptation.intensity import (
    Lap,
    heart_zone_seconds,
    power_zone_seconds,
    speed_zone_seconds,
    swim_zone_seconds,
)
from app.adaptation.reads import matches
from app.api.calendar import NO_TARGET
from app.api.marked import MarkedSessions, as_answered, four_marked, marked_weeks
from app.api.matched import ratio
from app.athlete import thresholds
from app.athlete.availability import SPORTS
from app.athlete.availability import Sport as TrainedSport
from app.athlete.compute import MODEL_VERSION
from app.athlete.conditions_log import HEART_RATE_IN_CONDITIONS, Marked
from app.athlete.load import (
    Source,
    heart_rate_sport,
    load_brought,
    load_ftp,
    load_pace,
    zone_lthr,
)
from app.athlete.volume import FOUR, Done, Sport, by_week, four_weeks, sports_present
from app.athlete.week import duration, weeks_ending
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Activity, ActivityLap, Athlete
from app.db.session import get_session
from app.ingestion.encoding import decode_hr_time, decode_samples
from app.ingestion.origin import INTERVALS
from app.ingestion.sport import POOL_SWIM, is_strength
from app.methodology.loader import LoadedMethodology
from app.planner import zones
from app.planner.store import PlannedZones, newest_plans, planned_totals, planned_zones
from app.planner.zones import Zone
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/stats", tags=["statistics"], dependencies=[Depends(require_session)]
)

# How many weeks are answered unless asked otherwise, and at most.
DEFAULT_WEEKS = 12
MAX_WEEKS = 52

Weeks = Annotated[int, Query(ge=1, le=MAX_WEEKS)]

# Why a week shows no aim, with its fixed sentence. The two of a file that changed or is
# gone are the Calendar's.
NO_AIM: dict[distribution.NoAimCase, str] = {
    "no_plan": "No plan was generated for this week, so it has no aim.",
    "changed": NO_TARGET["changed"],
    "gone": NO_TARGET["gone"],
}

# The fixed sentence of four weeks one of which has no aim, or whose aims differ.
NOT_ONE_AIM = "These four weeks do not share one aim."

# The fixed sentence of why the plan and its aim stand beside the view by power and pace
# alone. A plan's time in the zones is that of its steps' targets: power on the trainer,
# pace in a run and a swim, heart rate in a ride outdoors.
HEART_RATE_NO_AIM = (
    "A plan counts time by the targets of its steps, which may be power, pace or heart rate,"
    " so the plan and its aim are shown only beside the view by power and pace."
)


class SportAmount(BaseModel):
    """What one sport adds up to in a week, from its activities that count."""

    sport: Sport
    activities: int
    seconds: int
    load: float


class PlannedAmount(BaseModel):
    """What a generated week's sessions that stand add up to."""

    sessions: int
    seconds: int
    load: float


class SportAverage(BaseModel):
    sport: Sport
    seconds: int
    load: float


class FourWeekVolume(BaseModel):
    """The average per week of a week and the three before it."""

    seconds: int
    load: float
    # The answer's `sports`, in that order, zeros included.
    by_sport: list[SportAverage]
    # The four weeks' together.
    marked: MarkedSessions


class VolumeWeek(BaseModel):
    first_day: date
    last_day: date
    # The week that holds today.
    under_way: bool
    # The Calendar's sums of the same week.
    activities: int
    seconds: int
    load: float
    # The answer's `sports`, in that order, zeros included.
    by_sport: list[SportAmount]
    # Null for a week no plan generated.
    planned: PlannedAmount | None
    # The week's workouts marked hot and at altitude. No other field reads them.
    marked: MarkedSessions
    four_weeks: FourWeekVolume


class Volume(BaseModel):
    # Today on the athlete's calendar. Null before the first sync.
    today: date | None
    # The sports with an activity in any week read, those before the first week
    # answered included. Strength is one of them, and `other` is then the rest.
    sports: list[Sport]
    # Oldest first.
    weeks: list[VolumeWeek]


class SessionCounts(BaseModel):
    """The planned sessions that stand, by the class the matching gives each."""

    planned: int
    done_as_planned: int
    partial: int
    exceeded: int
    missed: int
    # Those with no class yet.
    open: int
    # Those that have a class.
    judged: int
    # Done as planned over those judged, rounded as a ratio of the match is; null when
    # none is.
    share: float | None


class FourWeekCompliance(BaseModel):
    """A week and the three before it, added up."""

    # Of the generated weeks among the four; null when none is.
    sessions: SessionCounts | None
    key: SessionCounts | None
    unplanned: int
    # The four weeks' together.
    marked: MarkedSessions


class ComplianceWeek(BaseModel):
    first_day: date
    last_day: date
    # The week that holds today.
    under_way: bool
    # Null for a week no plan generated.
    sessions: SessionCounts | None
    # The key sessions among them.
    key: SessionCounts | None
    # The activities of a generated week that carried no session out, as the Calendar
    # marks them.
    unplanned: int
    # The week's workouts marked hot and at altitude. No other field reads them.
    marked: MarkedSessions
    four_weeks: FourWeekCompliance


class Compliance(BaseModel):
    # Today on the athlete's calendar. Null before the first sync.
    today: date | None
    # Oldest first.
    weeks: list[ComplianceWeek]


class ZoneBoundaries(BaseModel):
    """Where the zones meet (spec 8.1), for the screen to say; no second is zoned by it."""

    # Fractions of FTP, and of threshold speed: a value on one is in the zone below it.
    ftp_low_up_to: float
    ftp_moderate_up_to: float
    pace_low_up_to: float
    pace_moderate_up_to: float
    # Fractions of LTHR: a value on one is in the zone above it.
    lthr_low_under: float
    lthr_moderate_under: float
    # Seconds per 100 m from the CSS pace, a larger one slower: low above the first, high
    # under the second.
    css_low_above_seconds: float
    css_high_under_seconds: float


class DistributionShares(BaseModel):
    """Each zone's part of the time, as fractions, worked out before any rounding."""

    low: float
    moderate: float
    high: float


class DistributionLeftOut(BaseModel):
    reason: Reason
    activities: int
    seconds: int


class DistributionScope(BaseModel):
    """What a view counts of all three sports together, or of one."""

    scope: Scope
    # Whole seconds in each zone, and their sum.
    low: int
    moderate: int
    high: int
    counted_seconds: int
    # The time of every activity of the scope that counts, counted by the view or not.
    of_seconds: int
    # Null when nothing was counted.
    shares: DistributionShares | None
    # The activities counted, and those of them read against Intervals.icu's thresholds.
    activities: int
    on_intervals: int
    # Only the reasons that left an activity out, always in the same order.
    left_out: list[DistributionLeftOut]
    # Too little of the scope's time was counted to read its shares by.
    thin: bool


class DistributionView(BaseModel):
    # `all`, then the answer's `sports` in that order, zeros included.
    scopes: list[DistributionScope]


class PlannedScope(BaseModel):
    """The planned seconds in each zone of a generated week's sessions that stand."""

    scope: Scope
    low: int
    moderate: int
    high: int
    seconds: int
    shares: DistributionShares


class AimZone(BaseModel):
    """A zone's target, min and max in the week's phase, as shares of the week's time."""

    zone: Zone
    target: float
    min: float
    max: float


class Aim(BaseModel):
    """What the methodology sets for the three sports together. Nothing is judged by it."""

    # Low, moderate, high.
    zones: list[AimZone]
    # The two places where its split falls on a bar of shares: the low target, and the low
    # and moderate targets together.
    marks: list[float]


class NoAim(BaseModel):
    case: distribution.NoAimCase
    sentence: Sentence


class FourWeeksNoAim(BaseModel):
    case: Literal["not_one_aim"]
    sentence: Sentence


class OtherSports(BaseModel):
    """The activities of any other sport, which no view counts."""

    activities: int
    seconds: int


class FourWeekDistribution(BaseModel):
    """A week and the three before it, added up."""

    power_pace: DistributionView
    heart_rate: DistributionView
    planned: list[PlannedScope]
    # The one aim the four weeks share. Exactly one of this and `no_aim` is null.
    aim: Aim | None
    no_aim: FourWeeksNoAim | None
    # The four weeks' together.
    marked: MarkedSessions
    # Said beside `heart_rate` when any of them is marked, else null.
    heart_rate_note: Sentence | None


class DistributionWeek(BaseModel):
    first_day: date
    last_day: date
    # The week that holds today.
    under_way: bool
    other: OtherSports
    # The two ways of counting the same activities, never added together.
    power_pace: DistributionView
    heart_rate: DistributionView
    # Beside `power_pace` alone, and so is the aim. Only the scopes with planned time, a
    # sport that is not in the answer's `sports` included; empty when there are none.
    planned: list[PlannedScope]
    # Of `all` alone. Exactly one of this and `no_aim` is null.
    aim: Aim | None
    no_aim: NoAim | None
    # The week's workouts marked hot and at altitude. No other field reads them.
    marked: MarkedSessions
    # Said beside `heart_rate` when any of them is marked, else null.
    heart_rate_note: Sentence | None
    four_weeks: FourWeekDistribution


class Distribution(BaseModel):
    # Today on the athlete's calendar. Null before the first sync.
    today: date | None
    # The sports of the three with an activity in any week read, those before the first
    # week answered included.
    sports: list[TrainedSport]
    boundaries: ZoneBoundaries
    # Why no plan and no aim stand beside `heart_rate`.
    heart_rate_no_aim: Sentence
    # Oldest first.
    weeks: list[DistributionWeek]


@router.get("/volume")
def get_volume(
    request: Request,
    weeks: Weeks = DEFAULT_WEEKS,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Volume:
    """The hours and the load of each week by sport, beside what was planned."""
    return read_volume(session, athlete, weeks, now=request.app.state.clock())


def read_volume(session: Session, athlete: Athlete | None, weeks: int, *, now: datetime) -> Volume:
    """The `weeks` weeks that end with the one holding `now`, as `GET /stats/volume` answers."""
    if athlete is None:
        return Volume(today=None, sports=[], weeks=[])

    today = now.astimezone(ZoneInfo(athlete.timezone)).date()
    read = weeks_ending(today, weeks + FOUR - 1)
    volumes = by_week(read, _done(session, athlete, read[0].first_day, read[-1].last_day))
    sports = sports_present(volumes)
    first = FOUR - 1
    planned = planned_totals(session, athlete.id, read[first].first_day, read[-1].first_day)
    marked = marked_weeks(session, athlete, read)

    answered = []
    for index in range(first, len(volumes)):
        volume = volumes[index]
        four = four_weeks(volumes, index)
        total = planned.get(volume.week.first_day)
        answered.append(
            VolumeWeek(
                first_day=volume.week.first_day,
                last_day=volume.week.last_day,
                under_way=volume.week.first_day <= today <= volume.week.last_day,
                activities=volume.total.activities,
                seconds=volume.total.seconds,
                load=volume.total.load,
                by_sport=[
                    SportAmount(
                        sport=sport,
                        activities=volume.by_sport[sport].activities,
                        seconds=volume.by_sport[sport].seconds,
                        load=volume.by_sport[sport].load,
                    )
                    for sport in sports
                ],
                planned=None
                if total is None
                else PlannedAmount(sessions=total.sessions, seconds=total.seconds, load=total.load),
                marked=as_answered(marked[index]),
                four_weeks=FourWeekVolume(
                    seconds=four.total.seconds,
                    load=four.total.load,
                    by_sport=[
                        SportAverage(
                            sport=sport,
                            seconds=four.by_sport[sport].seconds,
                            load=four.by_sport[sport].load,
                        )
                        for sport in sports
                    ],
                    marked=as_answered(four_marked(marked, index)),
                ),
            )
        )
    return Volume(today=today, sports=sports, weeks=answered)


@router.get("/compliance")
def get_compliance(
    request: Request,
    weeks: Weeks = DEFAULT_WEEKS,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Compliance:
    """How many of each week's planned sessions were done as planned."""
    return read_compliance(session, athlete, weeks, now=request.app.state.clock())


def read_compliance(
    session: Session, athlete: Athlete | None, weeks: int, *, now: datetime
) -> Compliance:
    """The weeks `read_volume` answers, as `GET /stats/compliance` answers them."""
    if athlete is None:
        return Compliance(today=None, weeks=[])

    today = now.astimezone(ZoneInfo(athlete.timezone)).date()
    read = weeks_ending(today, weeks + FOUR - 1)
    found = compliance.by_week(
        read,
        matches(session, athlete, read[0].first_day, read[-1].last_day, today=today),
        newest_plans(session, athlete.id, read[0].first_day, read[-1].first_day).keys(),
    )
    marked = marked_weeks(session, athlete, read)

    answered = []
    for index in range(FOUR - 1, len(found)):
        one = found[index]
        four = compliance.four_weeks(found, index)
        answered.append(
            ComplianceWeek(
                first_day=one.week.first_day,
                last_day=one.week.last_day,
                under_way=one.week.first_day <= today <= one.week.last_day,
                sessions=_counts(one.sessions),
                key=_counts(one.key),
                unplanned=one.unplanned,
                marked=as_answered(marked[index]),
                four_weeks=FourWeekCompliance(
                    sessions=_counts(four.sessions),
                    key=_counts(four.key),
                    unplanned=four.unplanned,
                    marked=as_answered(four_marked(marked, index)),
                ),
            )
        )
    return Compliance(today=today, weeks=answered)


def _counts(counts: compliance.Counts | None) -> SessionCounts | None:
    if counts is None:
        return None
    return SessionCounts(
        planned=counts.planned,
        done_as_planned=counts.done_as_planned,
        partial=counts.partial,
        exceeded=counts.exceeded,
        missed=counts.missed,
        open=counts.open,
        judged=counts.judged,
        share=ratio(counts.share),
    )


@router.get("/distribution")
def get_distribution(
    request: Request,
    weeks: Weeks = DEFAULT_WEEKS,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Distribution:
    """The time of each week in the three zones, beside what was planned and its aim."""
    return read_distribution(
        session,
        athlete,
        weeks,
        now=request.app.state.clock(),
        methodologies=request.app.state.methodologies,
    )


def read_distribution(
    session: Session,
    athlete: Athlete | None,
    weeks: int,
    *,
    now: datetime,
    methodologies: Mapping[str, LoadedMethodology],
) -> Distribution:
    """The weeks `read_volume` answers, as `GET /stats/distribution` answers them."""
    if athlete is None:
        return _distribution(None, [], [])

    today = now.astimezone(ZoneInfo(athlete.timezone)).date()
    read = weeks_ending(today, weeks + FOUR - 1)
    found = distribution.by_week(
        read,
        _done_in_zones(session, athlete, read[0].first_day, read[-1].last_day),
        {
            monday: distribution.WeekPlan(
                by_sport=planned.by_sport, aim=_aim_of(planned, methodologies)
            )
            for monday, planned in planned_zones(
                session, athlete.id, read[0].first_day, read[-1].first_day
            ).items()
        },
    )
    sports = distribution.sports_present(found)
    marked = marked_weeks(session, athlete, read)

    answered = []
    for index in range(FOUR - 1, len(found)):
        one = found[index]
        four = distribution.four_weeks(found, index)
        fours_marks = four_marked(marked, index)
        aim = one.aim if isinstance(one.aim, distribution.Aim) else None
        why = one.aim if not isinstance(one.aim, distribution.Aim) else None
        answered.append(
            DistributionWeek(
                first_day=one.week.first_day,
                last_day=one.week.last_day,
                under_way=one.week.first_day <= today <= one.week.last_day,
                other=OtherSports(activities=one.other.activities, seconds=one.other.seconds),
                power_pace=_view(one.power_pace, sports),
                heart_rate=_view(one.heart_rate, sports),
                planned=_planned(one.planned),
                aim=None if aim is None else _aim(aim),
                no_aim=None if why is None else NoAim(case=why, sentence=NO_AIM[why]),
                marked=as_answered(marked[index]),
                heart_rate_note=_heart_rate_note(marked[index]),
                four_weeks=FourWeekDistribution(
                    power_pace=_view(four.power_pace, sports),
                    heart_rate=_view(four.heart_rate, sports),
                    planned=_planned(four.planned),
                    aim=None if four.aim is None else _aim(four.aim),
                    no_aim=(
                        FourWeeksNoAim(case="not_one_aim", sentence=NOT_ONE_AIM)
                        if four.aim is None
                        else None
                    ),
                    marked=as_answered(fours_marks),
                    heart_rate_note=_heart_rate_note(fours_marks),
                ),
            )
        )
    return _distribution(today, sports, answered)


def _distribution(
    today: date | None, sports: list[TrainedSport], weeks: list[DistributionWeek]
) -> Distribution:
    return Distribution(
        today=today,
        sports=sports,
        boundaries=ZoneBoundaries(
            ftp_low_up_to=zones.FTP_LOW_UP_TO,
            ftp_moderate_up_to=zones.FTP_MODERATE_UP_TO,
            pace_low_up_to=zones.PACE_LOW_UP_TO,
            pace_moderate_up_to=zones.PACE_MODERATE_UP_TO,
            lthr_low_under=zones.LTHR_LOW_UNDER,
            lthr_moderate_under=zones.LTHR_MODERATE_UNDER,
            css_low_above_seconds=zones.CSS_LOW_ABOVE,
            css_high_under_seconds=zones.CSS_HIGH_UNDER,
        ),
        heart_rate_no_aim=HEART_RATE_NO_AIM,
        weeks=weeks,
    )


def _heart_rate_note(marked: Marked) -> str | None:
    return HEART_RATE_IN_CONDITIONS if marked.hot or marked.at_altitude else None


def _view(view: distribution.View, sports: Sequence[TrainedSport]) -> DistributionView:
    named: tuple[Scope, ...] = ("all", *sports)
    return DistributionView(scopes=[_scope(scope, view[scope]) for scope in named])


def _scope(scope: Scope, figures: distribution.Figures) -> DistributionScope:
    low, moderate, high = (_whole(one) for one in (figures.low, figures.moderate, figures.high))
    return DistributionScope(
        scope=scope,
        low=low,
        moderate=moderate,
        high=high,
        # Of the three as answered, so that they add up on the screen.
        counted_seconds=low + moderate + high,
        of_seconds=figures.of_seconds,
        shares=None if figures.shares is None else _shares(figures.shares),
        activities=figures.activities,
        on_intervals=figures.on_intervals,
        left_out=[
            DistributionLeftOut(reason=one.reason, activities=one.activities, seconds=one.seconds)
            for one in figures.left_out
        ],
        thin=figures.thin,
    )


def _whole(seconds: float) -> int:
    """Whole seconds, a half going up."""
    return math.floor(seconds + 0.5)


def _shares(shares: distribution.Shares) -> DistributionShares:
    return DistributionShares(
        low=_rounded(shares.low), moderate=_rounded(shares.moderate), high=_rounded(shares.high)
    )


def _rounded(share: float) -> float:
    """A share as answered, rounded as a ratio of the match is."""
    return cast(float, ratio(share))


def _planned(planned: distribution.Planned) -> list[PlannedScope]:
    answered = []
    for scope, seconds in planned.items():
        shares = distribution.shares_of(seconds.low, seconds.moderate, seconds.high)
        if shares is None:
            # Never: a scope with no planned time is not in `planned`.
            continue
        answered.append(
            PlannedScope(
                scope=scope,
                low=seconds.low,
                moderate=seconds.moderate,
                high=seconds.high,
                seconds=seconds.total,
                shares=_shares(shares),
            )
        )
    return answered


def _aim(aim: distribution.Aim) -> Aim:
    return Aim(
        zones=[
            AimZone(zone=one.zone, target=one.target, min=one.min, max=one.max) for one in aim.zones
        ],
        marks=[_rounded(mark) for mark in aim.marks],
    )


def _aim_of(
    planned: PlannedZones, methodologies: Mapping[str, LoadedMethodology]
) -> distribution.Aim | Literal["changed", "gone"]:
    """The aim of a generated week's phase in the file its plan was made with, by the
    Calendar's rule: only while that file is installed with the same hash."""
    loaded = methodologies.get(planned.methodology_id)
    if loaded is None:
        return "gone"
    if loaded.sha256 != planned.methodology_hash:
        return "changed"
    return distribution.aim_of(loaded.phase(planned.phase).intensity_distribution)


@dataclass(frozen=True)
class _Thresholds:
    """What the athlete confirmed, each in the order it was confirmed."""

    ftp: Sequence[thresholds.Confirmed]
    threshold_pace: Sequence[thresholds.Confirmed]
    css: Sequence[thresholds.Confirmed]
    lthr: Mapping[TrainedSport, Sequence[thresholds.Confirmed]]


def _done_in_zones(
    session: Session, athlete: Athlete, first_day: date, last_day: date
) -> list[distribution.Done]:
    """The activities that count, of every sport, from `first_day` to `last_day`, each with
    what either view reads in it.

    A few columns, not the rows: an activity's stored payload is large.
    """
    by_sport = {sport: thresholds.confirmed(session, athlete.id, sport) for sport in SPORTS}
    held = _Thresholds(
        ftp=by_sport["bike"]["ftp"],
        threshold_pace=by_sport["run"]["threshold_pace"],
        css=by_sport["swim"]["css"],
        lthr={sport: by_kind["lthr"] for sport, by_kind in by_sport.items()},
    )
    within = (
        Activity.athlete_id == athlete.id,
        Activity.counts,
        Activity.local_date.between(first_day, last_day),
    )
    laps: dict[uuid.UUID, list[Lap]] = defaultdict(list)
    for activity_id, kind, distance_m, moving_seconds in session.execute(
        select(
            ActivityLap.activity_id,
            ActivityLap.kind,
            ActivityLap.distance_m,
            ActivityLap.moving_seconds,
        )
        .join(Activity, Activity.id == ActivityLap.activity_id)
        # Intervals.icu's pool swims alone, those whose laps the fetch asks for: how a
        # file's laps are timed is not settled (R457), so an upload's are not read.
        .where(*within, Activity.type == POOL_SWIM, Activity.origin == INTERVALS)
    ):
        laps[activity_id].append(
            Lap(kind=kind, distance_m=distance_m, moving_seconds=moving_seconds)
        )
    done = []
    for row in session.execute(
        select(
            Activity.id,
            Activity.local_date,
            Activity.sport,
            Activity.moving_seconds,
            Activity.elapsed_seconds,
            Activity.model_version,
            Activity.origin,
            Activity.streams_fetched_at,
            Activity.streams_error,
            Activity.type,
            Activity.laps_fetched_at,
            Activity.laps_error,
            Activity.power_time,
            Activity.speed_time,
            Activity.hr_time,
            Activity.intervals_ftp,
            Activity.intervals_threshold_pace,
            Activity.intervals_lthr,
        ).where(*within)
    ):
        in_a_view = row.sport in SPORTS
        unread = why_unread(
            origin=row.origin,
            streams_fetched_at=row.streams_fetched_at,
            streams_error=row.streams_error,
            model_version=row.model_version,
        )
        done.append(
            distribution.Done(
                day=row.local_date,
                sport=row.sport,
                seconds=duration(
                    moving_seconds=row.moving_seconds, elapsed_seconds=row.elapsed_seconds
                ),
                power_pace=(
                    None
                    if not in_a_view
                    else _by_power_or_pace(
                        held,
                        row.sport,
                        row.local_date,
                        unread=unread,
                        power_time=row.power_time,
                        speed_time=row.speed_time,
                        laps=laps.get(row.id),
                        waits_for_laps=laps_to_fetch(
                            activity_type=row.type,
                            origin=row.origin,
                            laps_fetched_at=row.laps_fetched_at,
                            laps_error=row.laps_error,
                        ),
                        intervals_ftp=row.intervals_ftp,
                        intervals_threshold_pace=row.intervals_threshold_pace,
                    )
                ),
                heart_rate=(
                    None
                    if not in_a_view
                    else _by_heart_rate(
                        held,
                        row.sport,
                        row.local_date,
                        unread=unread,
                        hr_time=row.hr_time,
                        intervals_lthr=row.intervals_lthr,
                    )
                ),
            )
        )
    return done


def why_unread(
    *,
    origin: str,
    streams_fetched_at: datetime | None,
    streams_error: str | None,
    model_version: int | None,
) -> Literal["no_recording", "not_worked_out"] | None:
    """Why an activity that counts has no seconds at each value from the current formulas.

    None when it has been through them. `not_worked_out` while a sync will still get to it,
    by the sync's own two conditions, `app.ingestion.streams.to_fetch` and
    `app.athlete.compute.to_compute`, repeated here over the columns already read: change
    them there and change them here. `no_recording` when it waits for neither, its streams
    refused or a file that never brought any. An activity that counts is not deleted, which
    is the condition of theirs not asked again.
    """
    if model_version == MODEL_VERSION:
        return None
    to_fetch = origin == INTERVALS and streams_fetched_at is None and streams_error is None
    to_compute = streams_fetched_at is not None
    return "not_worked_out" if to_fetch or to_compute else "no_recording"


def laps_to_fetch(
    *,
    activity_type: str,
    origin: str,
    laps_fetched_at: datetime | None,
    laps_error: str | None,
) -> bool:
    """Whether a sync would still ask for the laps of an activity that counts.

    The condition of the laps' fetch, `app.ingestion.laps.to_fetch`, repeated here over the
    columns already read: change it there and change it here. That the activity counts,
    which theirs asks too, is not asked again.
    """
    return (
        origin == INTERVALS
        and activity_type == POOL_SWIM
        and laps_fetched_at is None
        and laps_error is None
    )


def _by_power_or_pace(
    held: _Thresholds,
    sport: str,
    day: date,
    *,
    unread: Literal["no_recording", "not_worked_out"] | None,
    power_time: bytes | None,
    speed_time: bytes | None,
    laps: Sequence[Lap] | None,
    waits_for_laps: bool,
    intervals_ftp: int | None,
    intervals_threshold_pace: float | None,
) -> Counted | Reason:
    """A ride by its power against the FTP, a run by its speed against the threshold pace
    and a pool swim by its laps against the CSS, the ones a load of the day is worked out
    with; or why it is not counted."""
    if sport == "swim":
        # Read whatever `unread` says: laps are stored as they came, not by the pass, so
        # no formulas' version is behind them, and they wait for their own fetch alone.
        if laps is None:
            return "not_worked_out" if waits_for_laps else "no_laps"
        css = load_pace("swim", held.css, day, intervals=intervals_threshold_pace)
        if css is None:
            return "no_threshold"
        return counted_or_why(swim_zone_seconds(laps, css.pace), css.source)
    if unread is not None:
        return unread
    if sport == "bike":
        if power_time is None:
            return "no_power"
        ftp = load_ftp(held.ftp, day, intervals=intervals_ftp)
        if ftp is None:
            return "no_threshold"
        return counted_or_why(power_zone_seconds(decode_samples(power_time), ftp.ftp), ftp.source)
    if speed_time is None:
        return "no_pace"
    pace = load_pace("run", held.threshold_pace, day, intervals=intervals_threshold_pace)
    if pace is None:
        return "no_threshold"
    return counted_or_why(speed_zone_seconds(decode_samples(speed_time), pace.pace), pace.source)


def _by_heart_rate(
    held: _Thresholds,
    sport: str,
    day: date,
    *,
    unread: Literal["no_recording", "not_worked_out"] | None,
    hr_time: bytes | None,
    intervals_lthr: float | None,
) -> Counted | Reason:
    """An activity by its heart rate against the LTHR of its sport; or why it is not counted."""
    if unread is not None:
        return unread
    if hr_time is None:
        return "no_heart_rate"
    lthr = zone_lthr(held.lthr[heart_rate_sport(sport)], day, intervals_lthr=intervals_lthr)
    if lthr is None:
        return "no_threshold"
    return counted_or_why(heart_zone_seconds(decode_hr_time(hr_time), lthr.lthr), lthr.source)


def _done(session: Session, athlete: Athlete, first_day: date, last_day: date) -> list[Done]:
    """The activities that count, of every sport, from `first_day` to `last_day`.

    A few columns, not the rows: an activity's stored payload is large.
    """
    rows = session.execute(
        select(
            Activity.local_date,
            Activity.sport,
            Activity.type,
            Activity.moving_seconds,
            Activity.elapsed_seconds,
            Activity.load,
            Activity.model_version,
            Activity.intervals_load,
            Activity.load_pace_source,
            Activity.load_hr_source,
        ).where(
            Activity.athlete_id == athlete.id,
            Activity.counts,
            Activity.local_date.between(first_day, last_day),
        )
    )
    return [
        Done(
            day=row.local_date,
            sport=row.sport,
            strength=is_strength(row.type),
            seconds=duration(
                moving_seconds=row.moving_seconds, elapsed_seconds=row.elapsed_seconds
            ),
            brought=load_brought(
                sport=row.sport,
                ours=row.load,
                model_version=row.model_version,
                intervals=row.intervals_load,
                # The table takes only the two words.
                pace_source=cast(Source | None, row.load_pace_source),
                hr_source=cast(Source | None, row.load_hr_source),
            ),
        )
        for row in rows
    ]
