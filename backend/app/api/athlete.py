"""The athlete's profile and thresholds (spec 3.1, 16).

The profile is the time zone, shown as the sync copied it from Intervals.icu,
and the sports practiced, the weighting of the heart-rate load and the two numbers
a session counts as hot and as at altitude from, which the athlete sets here
(`app.athlete.profile`).

The thresholds: what holds, confirming one, what Intervals.icu holds. A
threshold never changes without the athlete confirming it. So there is one
write here, and it is a confirmation: it adds a value that holds from a day,
and nothing is ever edited (`app.athlete.thresholds`). What Intervals.icu
holds, and what the athlete model estimates from the rides, are only shown,
as something the athlete may confirm.

The thresholds are nine (`app.athlete.thresholds.THRESHOLDS`): the bike's
FTP, LTHR and maximum heart rate, the run's threshold pace, LTHR and maximum
heart rate, and the swim's CSS, LTHR and maximum heart rate. A watt or a heart
rate is sent as a number, a pace as text, which the server reads
(`app.athlete.pace`): the screen formats and computes nothing (decided by the
athlete on 2026-12-06, step 2 of stage 3).
"""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    field_validator,
    model_validator,
)
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.intervals import CANNOT_ASK, athlete_id_of, intervals_client, work_of_the_session
from app.athlete import critical_speed, css_laps, profile
from app.athlete.activity_load import rebuild_activity_loads
from app.athlete.availability import Sport
from app.athlete.check_in import Refused as LineRefused
from app.athlete.curve import BestEffort
from app.athlete.daily import rebuild_daily_load
from app.athlete.ftp import (
    ESTIMATE_SHARE,
    MARGIN_SHARE,
    SHORTER_ASSUMES,
    SHORTER_SHARE,
    SUPPORT_SHARE_BELOW,
    Assessment,
    Ride,
    Verdict,
)
from app.athlete.ftp import Basis as FtpBasis
from app.athlete.heart import WEIGHTINGS
from app.athlete.pace import css_from_test_times, read_pace, read_time
from app.athlete.thresholds import (
    BIKE,
    BOUNDS,
    THRESHOLDS,
    Confirmed,
    CssAssessed,
    Kind,
    NotOurEstimate,
    PaceAssessed,
    Refused,
    Source,
    confirm,
    confirmed,
    css_assessed,
    ftp_assessed,
    held_at_intervals,
    threshold_pace_assessed,
    timeline,
    today_of,
)
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.session import get_session
from app.words.door import Sentence

router = APIRouter(
    prefix="/api/v1/athlete", tags=["athlete"], dependencies=[Depends(require_session)]
)

# A fixed sentence: the frontend repeats it to the athlete.
NO_ATHLETE = "There is no athlete yet. Sync with Intervals.icu first"
# A fixed sentence of the framework's refusal of a weighting that is not one.
NOT_A_WEIGHTING = "the heart-rate weighting is 1.67, 1.92 or none"

# The thresholds a load of ours is worked out with (`app.athlete.activity_load`):
# all nine since the heart-rate load reads every LTHR and maximum heart rate
# (step 4 of stage 3).
_LOAD_THRESHOLDS: frozenset[tuple[str, str]] = frozenset(THRESHOLDS)


class Profile(BaseModel):
    """The athlete's profile. Units are metric and are not collected."""

    # The athlete's time zone, as the last sync copied it from Intervals.icu's
    # profile; it is changed there. Null before the first sync.
    timezone: str | None
    # The sports practiced, always in the order bike, run, swim. Empty before
    # the first sync, when there is no athlete.
    sports: list[Sport]
    # The weighting of the heart-rate load: one of the two published constants,
    # 1.67 and 1.92, or null, as it starts, and always before the first sync.
    # Until it is set no heart-rate load of ours is worked out (spec 8.5).
    hr_weighting: float | None
    # A session counts as hot from this temperature up, in whole degrees Celsius, and as at
    # altitude from this mean altitude up, in whole metres. Null, as they start, marks none
    # by itself (`app.athlete.conditions`).
    hot_from_c: int | None
    altitude_from_m: int | None


class ProfileSent(BaseModel):
    """The sports practiced, the heart-rate weighting and the two numbers of the
    conditions, all always sent.

    A time zone or any other field is refused. A save is the whole of what the
    athlete sets here, as the sports always were: leaving the weighting or a
    number out is refused, and null is the choice of none.
    """

    model_config = ConfigDict(extra="forbid")

    # One to three of bike, run and swim, each once, in any order.
    sports: list[Sport] = Field(min_length=1)
    # One of the two published constants, or null for none. A number, never
    # text: strict.
    hr_weighting: float | None = Field(strict=True, allow_inf_nan=False)
    # Any number is taken here and judged by the rules, so one that is not whole is refused
    # in their words.
    hot_from_c: StrictInt | StrictFloat | None
    altitude_from_m: StrictInt | StrictFloat | None

    @field_validator("sports")
    @classmethod
    def _each_sport_once(cls, sports: list[Sport]) -> list[Sport]:
        if len(set(sports)) != len(sports):
            raise ValueError("each sport is named at most once")
        return sports

    @field_validator("hr_weighting")
    @classmethod
    def _a_published_weighting(cls, weighting: float | None) -> float | None:
        if weighting is not None and weighting not in WEIGHTINGS:
            raise ValueError(NOT_A_WEIGHTING)
        return weighting


class ThresholdValue(BaseModel):
    """One value the athlete confirmed."""

    # In the unit of its kind: watts for an FTP, beats per minute for a heart
    # rate, whole seconds per kilometre for a threshold pace (245 is 4:05), and
    # seconds per 100 m for a CSS, whole or half (100.5 is 1:40.5).
    value: float
    # The first day it holds, on the athlete's calendar.
    valid_from: date
    # Typed by the athlete, taken from Intervals.icu, or proposed by the athlete model.
    source: Source
    confirmed_at: datetime


class ThresholdOf(BaseModel):
    """One threshold: what holds today, and what held before."""

    sport: Sport
    kind: Kind
    # What a value may be at all, in the unit of `ThresholdValue.value`. A
    # confirmation outside them is refused.
    lowest: int
    highest: int
    # Null while nothing was confirmed.
    in_force: ThresholdValue | None
    # The values that held before it, the latest first.
    earlier: list[ThresholdValue]


class Thresholds(BaseModel):
    # Today on the athlete's calendar: the last day a value may hold from.
    # Null before the first sync, when there is no athlete to hold a threshold.
    today: date | None
    # Always all nine, in this order: the bike's FTP, LTHR and maximum heart
    # rate, the run's threshold pace, LTHR and maximum heart rate, the swim's
    # CSS, LTHR and maximum heart rate (decided by the athlete on 2026-12-06,
    # step 2 of stage 3; the swim's heart rates on 2026-12-07, step 4 of stage 3).
    thresholds: list[ThresholdOf]


class ThresholdsConfirmed(Thresholds):
    """The thresholds as they are after a confirmation, and what it changed at once."""

    # How many activities had their load worked out again by this confirmation:
    # those whose load, or the threshold behind it, changed. Every threshold
    # reaches a load: an FTP the rides' from power, a threshold pace or a CSS
    # the runs' or the swims' from pace, an LTHR or a maximum heart rate the
    # heart-rate loads.
    loads_changed: int


# The kinds that are paces, sent as text in `Confirmation.pace`.
PACES: frozenset[Kind] = frozenset({"threshold_pace", "css"})


class Confirmation(BaseModel):
    """A value the athlete confirms.

    One of the nine thresholds, and a pair that is not one is refused here,
    with the framework's own 422. A watt or a heart rate comes as `value`, a
    number; a pace as `pace`, text; the other field is left out. A pace sent as
    a number, or a number as text, is refused here too. Whether the text is a
    pace is the rules' to say, in a fixed sentence (`app.athlete.pace`).
    """

    sport: Sport
    kind: Kind
    # An FTP in watts, or an LTHR or a maximum heart rate in beats per minute.
    # A number, never text: strict (a ruling of step 2 of stage 3).
    value: float | None = Field(default=None, strict=True, allow_inf_nan=False)
    # A pace, as the athlete writes it: the run's threshold pace per kilometre
    # (`4:05`), the swim's CSS per 100 m (`1:40`, or `1:40.5` on a half second).
    # Text, never a number (decided by the athlete on 2026-12-06, step 2 of
    # stage 3; the name is a ruling of step 2 of stage 3).
    pace: str | None = None
    # The first day it holds: today on the athlete's calendar when left out,
    # and never a day to come.
    valid_from: date | None = None
    # Typed by the athlete, taken from what Intervals.icu holds, or our
    # estimate. A value claimed as our estimate has to be the FTP the rides
    # give at this moment, of the estimate the verdict rests on (its `basis`),
    # or the run's threshold pace the runs propose at this moment (step A2 of
    # stage 5), or the swim's CSS the pool swims' laps propose at this moment
    # (step A4); the claim is held to that before anything is written.
    source: Source

    @model_validator(mode="after")
    def _a_threshold_in_its_own_form(self) -> Self:
        if (self.sport, self.kind) not in THRESHOLDS:
            raise ValueError("that sport has no such threshold")
        if self.kind in PACES:
            if self.pace is None or self.value is not None:
                raise ValueError("a pace is sent as text, in `pace`, and without `value`")
        elif self.value is None or self.pace is not None:
            raise ValueError("this threshold is sent as a number, in `value`, and without `pace`")
        return self


class CssTestTimes(BaseModel):
    """A 400 m and a 200 m test time, as the athlete writes them. Nothing else is taken."""

    model_config = ConfigDict(extra="forbid")

    # Minutes and two digits of seconds, like `6:40` and `3:10`: whole seconds,
    # read by the server. The names are a ruling of step 2 of stage 3.
    time_400m: str
    time_200m: str


class CssFromTest(BaseModel):
    """The CSS two test times give. Nothing holds until the athlete confirms it."""

    # Seconds per 100 m, whole or half: (T400 - T200) / 2 (spec 8.4).
    css: float


class IntervalsThreshold(BaseModel):
    sport: Sport
    kind: Kind
    # In the unit of `ThresholdValue.value`: a pace in whole seconds per
    # kilometre or per 100 m, worked out from Intervals.icu's threshold pace read
    # as a speed (a Verify of spec 7.1).
    value: float


class IntervalsThresholds(BaseModel):
    """What Intervals.icu holds now. Nothing here holds in this application until confirmed."""

    # Intervals.icu keeps an FTP for the trainer apart from the one for the
    # road. True when the bike's FTP below is that one: ours is the trainer's (D3).
    indoor_ftp: bool
    # Only what Intervals.icu holds, in the order of `Thresholds.thresholds`,
    # and never a pace outside the bounds of its threshold.
    thresholds: list[IntervalsThreshold]


class ProposalEffort(BaseModel):
    """The highest power held for one duration, and the day of the ride that held it."""

    seconds: int
    watts: float
    day: date


class BestTwentyMinutes(BaseModel):
    """The best 20 minutes of the period, and the ride that held them."""

    watts: float
    day: date
    # Our id of the ride: its detail is asked by it.
    activity_id: uuid.UUID
    name: str | None


class ProposalCrossCheck(BaseModel):
    """A second reading of the curve: the critical power of the efforts from 3 to 15 minutes."""

    critical_power: float
    # (critical power - estimate) / estimate, with the unrounded estimate.
    difference: float
    # How far below the estimate the critical power may be and still support it.
    # Above it, it may be by any amount.
    tolerance: float
    supports: bool
    # The efforts that entered the fit, shortest first.
    efforts: list[ProposalEffort]


class ProposalEstimate(BaseModel):
    """The FTP the rides show: a share of the best 20 minutes."""

    # Whole watts: what confirming it would store.
    value: int
    # Unrounded.
    watts: float
    # The share of the best 20 minutes it is.
    share: float
    best: BestTwentyMinutes
    # (value - FTP in force) / FTP in force. Null when no FTP is in force.
    difference: float | None
    # How far from the FTP in force, either way, it is still in line with it.
    margin: float
    # Null when fewer than two of its durations are there.
    cross_check: ProposalCrossCheck | None


class ProposalShorterEstimate(BaseModel):
    """The FTP the rides show from shorter efforts: a share of the critical power of the
    efforts from 3 to 15 minutes (step A5 of stage 5)."""

    # Whole watts: what confirming it would store.
    value: int
    # Unrounded.
    watts: float
    # The share of the critical power it is.
    share: float
    # Of the fit, in watts.
    critical_power: float
    # (value - FTP in force) / FTP in force. Null when no FTP is in force.
    difference: float | None
    # How far from the FTP in force, either way, it is still in line with it.
    margin: float
    # The efforts that entered the fit, shortest first.
    efforts: list[ProposalEffort]
    # What it assumes, a fixed sentence for the screen to repeat.
    assumes: Sentence


class ThresholdProposal(BaseModel):
    """What the athlete model makes of one threshold. Never more than a proposal."""

    sport: Literal["bike"]
    kind: Literal["ftp"]
    verdict: Verdict
    # Which estimate the verdict rests on: `twenty_minutes` (`estimate`) or
    # `shorter_efforts` (`shorter`). Null when there is neither.
    basis: FtpBasis | None
    # The value that holds today, which the estimate is held against. Null when none does.
    in_force: float | None
    # The period the estimate is taken from: the last 90 days, on the athlete's calendar.
    first_day: date
    last_day: date
    # Rides of the period whose curves were read.
    rides: int
    # Rides of the period still waiting for their streams or their numbers:
    # once done, they may change the estimate.
    waiting: int
    # Null when no ride of the period reaches 20 minutes.
    estimate: ProposalEstimate | None
    # Null when the efforts from 3 to 15 minutes are too few, or too close together, for
    # their fit to stand alone.
    shorter: ProposalShorterEstimate | None


class RunProposalEffort(BaseModel):
    """The furthest distance covered in one duration, flat-equivalent, and the day of the run."""

    duration_seconds: int
    distance_m: float
    day: date


class RunThresholdProposal(BaseModel):
    """What the runs show for the run's threshold pace, from critical speed (step A2 of stage
    5). Never more than a proposal. Paces are whole seconds per kilometre; the critical
    speed itself is not sent, since the screen computes nothing."""

    sport: Literal["run"]
    kind: Literal["threshold_pace"]
    # no_fit, candidate (no pace in force), faster (the only proposal), in_line, slower.
    verdict: critical_speed.Verdict
    # What taking it would store. Null when no fit stands.
    pace_s_per_km: int | None
    # The threshold pace that holds today. Null when none does.
    in_force_s_per_km: int | None
    # (pace - in force) / in force: below zero for a faster pace. Null without both.
    difference: float | None
    # How far from the pace in force, either way, it is still in line with it.
    margin: float
    # The period: the last 90 days, on the athlete's calendar.
    first_day: date
    last_day: date
    # Outdoor runs of the period whose flat-equivalent efforts were read.
    runs: int
    # Outdoor runs of the period still waiting for their streams or their numbers.
    waiting: int
    # The best efforts of the period from 3 to 30 minutes, shortest first: those the fit
    # reads, whether or not it stands.
    efforts: list[RunProposalEffort]
    # Why no fit stands, with the verdict no_fit: its case and its fixed sentence.
    no_fit: critical_speed.NoFit | None
    why: Sentence | None
    # What it assumes, a fixed sentence for the screen to repeat.
    assumes: Sentence


class SwimProposalLap(BaseModel):
    """The fastest lap of one of the test's distances, and the day of its pool swim."""

    # 400 or 200.
    distance_m: int
    # Its moving time in whole seconds, a half going up: what the test's formula read.
    moving_seconds: int
    day: date


class SwimThresholdProposal(BaseModel):
    """What the pool swims show for the swim's CSS, from the fastest 400 m and 200 m laps
    of the last 90 days by the CSS test's formula (step A4 of stage 5). Never more than a
    proposal. A CSS is in seconds per 100 m, whole or half."""

    sport: Literal["swim"]
    kind: Literal["css"]
    # no_fit, candidate (no CSS in force), faster (the only proposal), in_line, slower.
    verdict: critical_speed.Verdict
    # What taking it would store. Null when none stands.
    css_s_per_100m: float | None
    # The CSS that holds today. Null when none does.
    in_force_s_per_100m: float | None
    # (css - in force) / in force: below zero for a faster CSS. Null without both.
    difference: float | None
    # How far from the CSS in force, either way, it is still in line with it.
    margin: float
    # The period: the last 90 days, on the athlete's calendar.
    first_day: date
    last_day: date
    # Pool swims of the period whose laps were read.
    swims: int
    # Pool swims of the period still waiting for their laps.
    waiting: int
    # The fastest 400 m lap, then the fastest 200 m lap, each only where there is one,
    # whether or not a CSS stands on them.
    laps: list[SwimProposalLap]
    # Why no CSS stands, with the verdict no_fit: its case and its fixed sentence.
    no_fit: css_laps.NoFit | None
    why: Sentence | None
    # What it assumes, a fixed sentence for the screen to repeat.
    assumes: Sentence


class ThresholdProposals(BaseModel):
    # Today on the athlete's calendar: the day the period ends. Null before the first sync.
    today: date | None
    # One per threshold the athlete model estimates: the bike's FTP, then the run's
    # threshold pace (step A2 of stage 5), then the swim's CSS (step A4), told apart by
    # `kind`. Empty before the first sync, when there is no athlete.
    proposals: list[
        Annotated[
            ThresholdProposal | RunThresholdProposal | SwimThresholdProposal,
            Field(discriminator="kind"),
        ]
    ]


@router.get("")
def get_profile(
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Profile:
    """The athlete's time zone and the sports practiced. Writes nothing.

    Before the first sync there is no athlete: no time zone and no sports.
    """
    return read_profile(athlete)


@router.put(
    "",
    responses={
        409: {"description": "There is no athlete yet: nothing was synced"},
        422: {
            "description": (
                "The sports are not one to three of bike, run and swim, each once, or the"
                " weighting is not 1.67, 1.92 or null, or a number of the conditions is not a"
                " whole one within its bounds"
            )
        },
    },
)
def save_profile(said: ProfileSent, request: Request) -> Profile:
    """Store the sports practiced, the heart-rate weighting and the two numbers of the
    conditions. Answers with the profile.

    A save is just the new set of sports, stored in the order bike, run, swim,
    and the weighting and numbers sent, and takes effect at once. Only what differs is
    written, so the same profile twice, the sports in any order, writes nothing
    and this is safe to send again. The time zone is not taken: it is changed
    in Intervals.icu (decided by the athlete on 2026-12-05, step 1 of stage 3).

    A new weighting reaches the heart-rate loads at once, as a confirmed
    threshold does: before the answer, the load of every activity is worked
    out again, then the daily series. This happens on every save, so sending
    it again finishes a first attempt that was cut after the weighting was
    stored; a rebuild writes only what differs. The answer says nothing of
    the loads. No load reads the numbers of the conditions, which only mark a
    session. One that cannot be is refused with a fixed sentence, having
    written nothing of the profile.
    """
    engine: Engine = request.app.state.engine
    athlete_id = athlete_id_of(request)
    with Session(engine) as session:
        with session.begin():
            athlete = session.get(Athlete, athlete_id) if athlete_id is not None else None
            if athlete_id is None or athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            profile.save_sports(session, athlete, said.sports)
            profile.save_hr_weighting(session, athlete, said.hr_weighting)
            try:
                profile.save_conditions_lines(
                    session, athlete, said.hot_from_c, said.altitude_from_m
                )
            except LineRefused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
        answer = read_profile(athlete)
    # As a confirmed threshold does: both wait for a rebuild that is running,
    # so neither is skipped.
    rebuild_activity_loads(engine, athlete_id)
    rebuild_daily_load(engine, athlete_id, now=request.app.state.clock(), wait=True)
    return answer


def read_profile(athlete: Athlete | None) -> Profile:
    """The profile as `GET /athlete` answers it; the coach's tools read it too."""
    if athlete is None:
        return Profile(
            timezone=None, sports=[], hr_weighting=None, hot_from_c=None, altitude_from_m=None
        )
    return Profile(
        timezone=athlete.timezone,
        sports=profile.sports_of(athlete),
        hr_weighting=athlete.hr_weighting,
        hot_from_c=athlete.hot_from_c,
        altitude_from_m=athlete.altitude_from_m,
    )


@router.get("/thresholds")
def get_thresholds(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Thresholds:
    """The thresholds that hold today, since when, and what held before."""
    return read_thresholds(session, athlete, request.app.state.clock())


@router.post(
    "/thresholds",
    responses={
        409: {
            "description": (
                "There is no athlete yet: nothing was synced. Or the value claimed as our"
                " estimate is not the estimate now; the sentence says which"
            )
        },
        422: {"description": "The value cannot be confirmed; the sentence says why"},
    },
)
def confirm_threshold(said: Confirmation, request: Request) -> ThresholdsConfirmed:
    """Confirm a value for one threshold. It holds from `valid_from`, or from today.

    Answers with the thresholds as they are afterwards. Nothing is edited: the
    value is added, and what held before stays on record. A value that already
    holds on that day changes nothing and is not added, so this is safe to
    repeat. A value that cannot be confirmed answers 422 with a fixed sentence,
    having written nothing. A value claimed as our estimate that is not the
    estimate at this moment answers 409, also with a fixed sentence and having
    written nothing: the rides may make it ours again.

    Any confirmed threshold reaches the loads at once: before the answer, the
    load of every activity is worked out again with the thresholds of its
    day, then the daily series, and the answer says how many loads changed.
    This happens also when the value already held, so sending it again
    finishes a first attempt that was cut after the value was stored. An
    LTHR or a maximum heart rate, of any sport, reaches the heart-rate loads
    (step 4 of stage 3).

    A pace comes as text and is read here, a pace badly written answering 422
    with a fixed sentence, after the athlete is found, like any value that
    cannot be (a ruling of step 2 of stage 3).
    """
    engine: Engine = request.app.state.engine
    now = request.app.state.clock()
    athlete_id = athlete_id_of(request)
    with Session(engine) as session, session.begin():
        athlete = session.get(Athlete, athlete_id) if athlete_id is not None else None
        if athlete_id is None or athlete is None:
            raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
        try:
            confirm(
                session,
                athlete,
                sport=said.sport,
                kind=said.kind,
                value=_value_of(said),
                valid_from=said.valid_from,
                source=said.source,
                now=now,
            )
        except Refused as refused:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence) from None
        except NotOurEstimate as not_ours:
            raise HTTPException(status.HTTP_409_CONFLICT, not_ours.sentence) from None
    loads_changed = 0
    # The bike's FTP, the run's threshold pace and the swim's CSS bring the
    # loads (the last two decided by the athlete on 2026-12-07, step 3 of
    # stage 3), and so does every LTHR and maximum heart rate (step 4).
    if (said.sport, said.kind) in _LOAD_THRESHOLDS:
        # Without the sync lock, so a sync that is running refuses nothing: a
        # sync writes nothing that depends on a threshold but these two
        # rebuilds, and they read committed rows. What matters is that neither
        # is skipped, so both wait for one that is running.
        loads_changed = rebuild_activity_loads(engine, athlete_id)
        rebuild_daily_load(engine, athlete_id, now=now, wait=True)
    with Session(engine) as session:
        after = read_thresholds(session, session.get(Athlete, athlete_id), now)
    return ThresholdsConfirmed(
        today=after.today, thresholds=after.thresholds, loads_changed=loads_changed
    )


@router.post(
    "/thresholds/css-from-test",
    responses={422: {"description": "The test times give no CSS; the sentence says why"}},
)
def work_out_css(said: CssTestTimes) -> CssFromTest:
    """The CSS a 400 m and a 200 m test time give, in seconds per 100 m (spec 8.4).

    Worked out by the rules (`app.athlete.pace`), whole or on a half second.
    It reads no table, needs no athlete and writes nothing, so it is safe to
    send twice: the test times are not kept, and the CSS holds only once the
    athlete confirms it through `POST /athlete/thresholds`, with its day, like
    any other value (decided by the athlete on 2026-12-06, step 2 of stage 3).
    Test times that give no CSS answer 422 with a fixed sentence.
    """
    try:
        css = css_from_test_times(read_time(said.time_400m), read_time(said.time_200m))
    except Refused as refused:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence) from None
    return CssFromTest(css=css)


@router.get("/threshold-proposals")
def get_threshold_proposals(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> ThresholdProposals:
    """What the rides and runs of the last 90 days show for each threshold, held against the
    one in force.

    The bike's FTP: 95% of the best 20 minutes, a cross-check of it, an
    estimate from the efforts from 3 to 15 minutes, and a verdict with the
    estimate it rests on. The run's threshold pace (step A2 of stage 5): the
    pace of the critical speed of the flat-equivalent efforts from 3 to 30
    minutes, and a verdict, or why no fit stands. The swim's CSS (step A4):
    the CSS test's formula on the fastest 400 m and 200 m laps of the pool
    swims, and a verdict, or why none stands. Worked out here from the stored
    curves and laps because the period ends today. Reads, and writes nothing:
    confirming an estimate is a confirmation like any other, with the source
    `estimated`.
    """
    if athlete is None:
        return ThresholdProposals(today=None, proposals=[])

    today = today_of(athlete, request.app.state.clock())
    assessed = ftp_assessed(session, athlete.id, today)
    held, found, assessment = assessed.held, assessed.evidence, assessed.assessment
    return ThresholdProposals(
        today=today,
        proposals=[
            ThresholdProposal(
                sport=BIKE,
                kind="ftp",
                verdict=assessment.verdict,
                basis=assessment.basis,
                in_force=held.value if held is not None else None,
                first_day=found.first_day,
                last_day=found.last_day,
                rides=found.rides,
                waiting=found.waiting,
                estimate=_estimate(found.estimate_ride, assessment),
                shorter=_shorter(assessment),
            ),
            _run_proposal(threshold_pace_assessed(session, athlete.id, today)),
            _swim_proposal(css_assessed(session, athlete.id, today)),
        ],
    )


@router.get("/thresholds/intervals", responses=CANNOT_ASK)
def get_thresholds_at_intervals(request: Request) -> IntervalsThresholds:
    """What Intervals.icu holds for the bike, the run and the swim now, asked at this moment.

    Something to confirm, not a threshold: nothing here is stored. For the FTP
    it is the one for the trainer where Intervals.icu keeps one apart. A
    threshold pace comes as the seconds the rules work out from Intervals.icu's
    value read as a speed, and only within its bounds (`held_at_intervals`).
    """
    with intervals_client(request, work_of_the_session(request).key) as client:
        held = held_at_intervals(client.list_sport_settings())
    return IntervalsThresholds(
        indoor_ftp=held.indoor_ftp,
        thresholds=[
            IntervalsThreshold(sport=sport, kind=kind, value=value)
            for (sport, kind), value in held.values.items()
        ],
    )


def _value_of(said: Confirmation) -> float:
    """The number a confirmation stands for: its `value`, or its `pace` read into seconds.

    Raises Refused, with the rules' fixed sentence, for a pace badly written.
    The request model has made sure the right one of the two is there.
    """
    if said.value is not None:
        return said.value
    # Only a CSS may stand on a half second.
    return read_pace(said.pace or "", half=said.kind == "css")


def read_thresholds(session: Session, athlete: Athlete | None, now: datetime) -> Thresholds:
    """The athlete's thresholds as `GET /athlete/thresholds` answers them; the coach's tools read
    them too."""
    sports = dict.fromkeys(sport for sport, _ in THRESHOLDS)
    stored = {
        sport: confirmed(session, athlete.id, sport) if athlete is not None else {}
        for sport in sports
    }
    thresholds = []
    for sport, kind in THRESHOLDS:
        holding = timeline(stored[sport].get(kind, []))
        thresholds.append(
            ThresholdOf(
                sport=sport,
                kind=kind,
                lowest=BOUNDS[(sport, kind)].lowest,
                highest=BOUNDS[(sport, kind)].highest,
                in_force=_value(holding[0]) if holding else None,
                earlier=[_value(one) for one in holding[1:]],
            )
        )
    return Thresholds(
        today=today_of(athlete, now) if athlete is not None else None, thresholds=thresholds
    )


def _value(one: Confirmed) -> ThresholdValue:
    return ThresholdValue(
        value=one.value,
        valid_from=one.valid_from,
        source=one.source,
        confirmed_at=one.confirmed_at,
    )


def _estimate(ride: Ride | None, assessment: Assessment) -> ProposalEstimate | None:
    """The estimate as the answer has it. Every number is the rules' own.

    The evidence names a ride exactly when a ride reaches 20 minutes, which is
    exactly when there is an estimate: both come from the same rides.
    """
    found, checked = assessment.estimate, assessment.cross_check
    if found is None or ride is None:
        return None
    return ProposalEstimate(
        value=found.value,
        watts=found.watts,
        share=ESTIMATE_SHARE,
        best=BestTwentyMinutes(
            watts=found.effort.watts,
            day=found.effort.day,
            activity_id=ride.activity_id,
            name=ride.name,
        ),
        difference=assessment.share,
        margin=MARGIN_SHARE,
        cross_check=ProposalCrossCheck(
            critical_power=checked.critical_power,
            difference=checked.difference,
            tolerance=SUPPORT_SHARE_BELOW,
            supports=checked.supports,
            efforts=[_effort(one) for one in checked.efforts],
        )
        if checked is not None
        else None,
    )


def _shorter(assessment: Assessment) -> ProposalShorterEstimate | None:
    """The estimate from shorter efforts as the answer has it. Every number is the rules'
    own."""
    found = assessment.shorter
    if found is None:
        return None
    return ProposalShorterEstimate(
        value=found.value,
        watts=found.watts,
        share=SHORTER_SHARE,
        critical_power=found.critical_power,
        difference=assessment.shorter_share,
        margin=MARGIN_SHARE,
        efforts=[_effort(one) for one in found.efforts],
        assumes=SHORTER_ASSUMES,
    )


def _effort(one: BestEffort) -> ProposalEffort:
    return ProposalEffort(seconds=one.seconds, watts=one.watts, day=one.day)


def _run_proposal(assessed: PaceAssessed) -> RunThresholdProposal:
    """The run's threshold pace as the answer has it. Every number is the rules' own."""
    found, assessment = assessed.evidence, assessed.assessment
    return RunThresholdProposal(
        sport="run",
        kind="threshold_pace",
        verdict=assessment.verdict,
        pace_s_per_km=assessment.pace,
        in_force_s_per_km=assessment.in_force,
        difference=assessment.share,
        margin=critical_speed.MARGIN_SHARE,
        first_day=found.first_day,
        last_day=found.last_day,
        runs=found.runs,
        waiting=found.waiting,
        efforts=[
            RunProposalEffort(duration_seconds=one.seconds, distance_m=one.metres, day=one.day)
            for one in found.efforts
            if one.seconds in critical_speed.FIT_SECONDS
        ],
        no_fit=assessment.no_fit,
        why=(
            critical_speed.NO_FIT_SENTENCES[assessment.no_fit]
            if assessment.no_fit is not None
            else None
        ),
        assumes=critical_speed.ASSUMES,
    )


def _swim_proposal(assessed: CssAssessed) -> SwimThresholdProposal:
    """The swim's CSS as the answer has it. Every number is the rules' own."""
    found, assessment = assessed.evidence, assessed.assessment
    return SwimThresholdProposal(
        sport="swim",
        kind="css",
        verdict=assessment.verdict,
        css_s_per_100m=assessment.css,
        in_force_s_per_100m=assessment.in_force,
        difference=assessment.share,
        margin=css_laps.MARGIN_SHARE,
        first_day=found.first_day,
        last_day=found.last_day,
        swims=found.swims,
        waiting=found.waiting,
        laps=[
            SwimProposalLap(distance_m=one.metres, moving_seconds=one.seconds, day=one.day)
            for one in (found.long, found.short)
            if one is not None
        ],
        no_fit=assessment.no_fit,
        why=(
            css_laps.NO_FIT_SENTENCES[assessment.no_fit] if assessment.no_fit is not None else None
        ),
        assumes=css_laps.ASSUMES,
    )
