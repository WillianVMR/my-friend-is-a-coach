"""An event's race day, as its page reads it (spec 10.6 and 16; step B2 of stage 5).

`GET /goals/{goal_id}/race-day` answers what `app.planner.race.race_day` works out
for an event in force, against the thresholds in force today: each leg in the order
it is raced, its range as the file gives it and resolved in whole numbers, a ride's
power beside its heart rate, a run's ceiling, a swim's and a run's times, what is
missing, the warm-ups, and the fixed sentence of what the numbers rest on. Nothing
is stored: a threshold changed shows at once (the checker's ruling). A race day is
no session of the week, and nothing of the week reads it.

Each leg also says whether it is sent to Intervals.icu (step B2 of stage 5, part 2):
worked out by `app.publishing.decide_race.race_day_published` from the leg's event as a
publish would send it now and the row of `race_leg_published`, which holds what was sent
and never the numbers.

Every number is in a field whose name says its unit, as the coach's tools put them
(`app.chat.numbers` reads units from field names), so the coach's `get_race_day`
copies these words. The frontend formats them and works out none (D1, D2).

A goal that is not an event in force, a past or set-aside event, a marker goal, or
an id no goal of the athlete has, is not found, with one fixed sentence.
"""

import uuid
from collections.abc import Sequence
from datetime import date, datetime
from typing import Literal, Protocol, cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.athlete import goals as rules
from app.athlete.race_thresholds import thresholds_today
from app.athlete.thresholds import today_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.models import Goal as StoredGoal
from app.db.session import get_session
from app.methodology.schema import Sport
from app.planner import race
from app.publishing.decide_race import LegPublished, Published, race_day_published
from app.publishing.legs import stored_legs
from app.words.door import Sentence

router = APIRouter(prefix="/api/v1", tags=["goals"], dependencies=[Depends(require_session)])

# The fixed sentence of a goal with no race day: no such goal of the athlete's, a
# marker goal, or an event that is past or set aside.
NO_RACE_DAY = "There is no race day for that goal"

# The fixed sentence when no event is named and none is in force (the coach's tool).
NO_EVENT = "There is no event in force"

# What a race day's numbers rest on, in one fixed sentence with no number.
BASIS = (
    "The ranges are those of the methodology's race-day file, proposed from the sources"
    " it names; the numbers are worked out from the thresholds in force today."
)

# What a leg's range is set against: the bike's LTHR, the run's threshold pace, the CSS.
RaceAnchor = Literal["lthr", "threshold_pace", "css"]


class RaceTarget(BaseModel):
    """A range as the race-day file gives it, and resolved against the thresholds in force.

    Exactly one of `share_of_anchor` and `css_offset_s_per_100m` is set, by the anchor,
    and at most one of `target_bpm`, `target_s_per_km` and `target_s_per_100m`: the one
    of the anchor's unit, null when that threshold is not set.
    """

    anchor: RaceAnchor
    # Shares of the anchor, the smaller first: of the bike's LTHR for a ride, of the
    # threshold speed for a run. Null against the CSS.
    share_of_anchor: tuple[float, float] | None
    # A swim's range: seconds per 100 m added to the CSS, the smaller first, below
    # zero faster than the CSS. Null against any other anchor.
    css_offset_s_per_100m: tuple[float, float] | None
    # Whole beats per minute against the bike's LTHR, the low end first.
    target_bpm: tuple[int, int] | None
    # Whole seconds per kilometre against the threshold pace, the faster end first.
    target_s_per_km: tuple[int, int] | None
    # Whole seconds per 100 m against the CSS, the faster end first.
    target_s_per_100m: tuple[int, int] | None
    # A ride's power equivalent: the shares of FTP it stands for, the smaller first;
    # null for a run and a swim.
    power_share_of_ftp: tuple[float, float] | None
    # The same in whole watts, the low end first; null without an FTP, and for a run
    # and a swim.
    power_watts: tuple[int, int] | None


class RaceCeiling(BaseModel):
    """A run's heart rate ceiling: held at or below during the run."""

    # A share of the run's LTHR, below 1.
    share_of_run_lthr: float
    # The same in whole beats per minute; null when the run's LTHR is not set.
    ceiling_bpm: int | None


class RaceLeg(BaseModel):
    """One leg of the race, in the order raced."""

    sport: Sport
    # The row of the race-day file it takes (a format such as `half`, or a band's id);
    # null only where no row can be chosen: a cycling event with only a distance, a
    # swimming event with only a duration.
    row: str | None
    # Its length where the event gives one, in whole metres.
    distance_m: int | None
    # The event's duration in seconds, for a single-sport event that gives one; never
    # for a triathlon's leg.
    duration_seconds: int | None
    # Null only where `row` is.
    target: RaceTarget | None
    # A run's where its row has one; else null.
    hr_ceiling: RaceCeiling | None
    # The whole seconds a swim or a run with a length takes at the two ends of its
    # resolved paces, the faster first; null for a ride, a leg of no length, or no pace.
    time_seconds: tuple[int, int] | None
    # The thresholds the leg's numbers need and that are not set, in the order ftp,
    # lthr (the bike's), threshold_pace, run_lthr, css as they apply.
    missing: list[race.Threshold]
    # The fixed sentences that apply, in plain English with no number.
    sentences: list[Sentence]
    # Whether it is sent to Intervals.icu (step B2 of stage 5, part 2): `sent` as shown,
    # `changed` since it was sent, `not_sent` yet, `cannot` be sent, or `too_far`: the race
    # is not inside the window a publish sends.
    published: Published
    # When it was last sent; null when never.
    published_at: datetime | None
    # The fixed sentence of the state, with no number.
    published_sentence: Sentence


class RaceStep(BaseModel):
    """A stretch of a warm-up, by time, at its target."""

    kind: race.StepKind
    seconds: int
    target: RaceTarget


class RaceRepeat(BaseModel):
    """Steps done `count` times over."""

    count: int
    steps: list[RaceStep]


class RaceWarmup(BaseModel):
    """The warm-up in one sport, before the start."""

    sport: Sport
    # Its whole length, a repeat as many times as its count.
    seconds: int
    # In the order they are done, a repeat once with its count.
    steps: list[RaceStep | RaceRepeat]
    # The fixed sentences that apply.
    sentences: list[Sentence]


class RaceDay(BaseModel):
    """An event's race day: what it asks on its own day, worked out when read."""

    # The goal's id.
    id: uuid.UUID
    name: str
    # The day of the event, on the athlete's calendar.
    date: date
    priority: rules.Priority
    discipline: rules.Discipline
    # A triathlon's format; null for any other discipline.
    format: rules.Format | None
    # In the order raced: swim, bike, run for a triathlon; one leg otherwise.
    legs: list[RaceLeg]
    # In the order done, a triathlon's run before its swim; none for a leg with no row.
    warmups: list[RaceWarmup]
    # What the numbers rest on (`BASIS`).
    basis: Sentence


class RaceGoal(race.RaceEvent, Protocol):
    """An event as its race day's answer names it: a stored goal, or a made-up one."""

    @property
    def id(self) -> uuid.UUID: ...

    @property
    def name(self) -> str: ...

    @property
    def event_date(self) -> date | None: ...

    @property
    def priority(self) -> str | None: ...


def race_day_answer(
    goal: RaceGoal, day: race.RaceDay, published: Sequence[LegPublished]
) -> RaceDay:
    """The answer of the route, and of the coach's tool, for `goal`, its race day `day` and
    what is sent of each of its legs, `published`, in the order raced. Copies and renames;
    works nothing out."""
    return RaceDay(
        id=goal.id,
        name=goal.name,
        date=cast(date, goal.event_date),
        # The table takes only A, B and C, the four disciplines and the five formats.
        priority=cast(rules.Priority, goal.priority),
        discipline=day.discipline,
        format=cast(rules.Format | None, goal.format),
        legs=[_leg(one, sent) for one, sent in zip(day.legs, published, strict=True)],
        warmups=[_warmup(one) for one in day.warmups],
        basis=BASIS,
    )


def _target(target: race.RaceTarget) -> RaceTarget:
    resolved = target.resolved
    css = target.anchor == "css"
    return RaceTarget(
        # The race-day file's loader holds every target to these three anchors.
        anchor=cast(RaceAnchor, target.anchor),
        share_of_anchor=None if css else target.range,
        css_offset_s_per_100m=target.range if css else None,
        target_bpm=resolved if target.anchor == "lthr" else None,
        target_s_per_km=resolved if target.anchor == "threshold_pace" else None,
        target_s_per_100m=resolved if css else None,
        power_share_of_ftp=target.power_equivalent,
        power_watts=target.watts,
    )


def _leg(leg: race.RaceLeg, sent: LegPublished) -> RaceLeg:
    return RaceLeg(
        sport=leg.sport,
        row=leg.row,
        distance_m=leg.metres,
        duration_seconds=leg.seconds,
        target=None if leg.target is None else _target(leg.target),
        hr_ceiling=(
            None
            if leg.hr_ceiling is None
            else RaceCeiling(
                share_of_run_lthr=leg.hr_ceiling.share, ceiling_bpm=leg.hr_ceiling.beats
            )
        ),
        time_seconds=leg.times,
        missing=list(leg.missing),
        sentences=list(leg.sentences),
        published=sent.published,
        published_at=sent.published_at,
        published_sentence=sent.sentence,
    )


def _step(step: race.RaceStep) -> RaceStep:
    return RaceStep(kind=step.kind, seconds=step.seconds, target=_target(step.target))


def _warmup(warmup: race.RaceWarmup) -> RaceWarmup:
    return RaceWarmup(
        sport=warmup.sport,
        seconds=warmup.seconds,
        steps=[
            RaceRepeat(count=one.count, steps=[_step(inner) for inner in one.steps])
            if isinstance(one, race.RaceRepeat)
            else _step(one)
            for one in warmup.items
        ],
        sentences=list(warmup.sentences),
    )


@router.get("/goals/{goal_id}/race-day", responses={404: {"description": NO_RACE_DAY}})
def get_race_day(
    goal_id: uuid.UUID,
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> RaceDay:
    """The race day of an event in force, against the thresholds in force today. Writes
    nothing.

    Not found, with `NO_RACE_DAY`, before the first sync, for an id no goal of the
    athlete has, a marker goal, and an event that is past or set aside.
    """
    try:
        return read_race_day(session, athlete, goal_id, request.app.state.clock())
    except NoRaceDay as missing:
        raise HTTPException(status.HTTP_404_NOT_FOUND, missing.sentence) from None


class NoRaceDay(Exception):
    """No race day to answer, with its fixed sentence."""

    def __init__(self, sentence: str) -> None:
        super().__init__(sentence)
        self.sentence = sentence


def read_race_day(
    session: Session, athlete: Athlete | None, goal_id: uuid.UUID | None, now: datetime
) -> RaceDay:
    """The race day of the athlete's event `goal_id`, or of the next event in force when
    `goal_id` is None (the coach's `get_race_day`), against the thresholds in force on the
    athlete's today. Reads a goal and the confirmed thresholds; writes nothing.

    Raises `NoRaceDay`: with `NO_RACE_DAY` for a goal named that has none, with
    `NO_EVENT` when none is named and no event is in force, and with `NO_RACE_DAY`
    before the first sync.
    """
    if athlete is None:
        raise NoRaceDay(NO_RACE_DAY)
    today = today_of(athlete, now)
    if goal_id is None:
        events = rules.all_in_force(
            [one for one in rules.goals(session, athlete.id) if one.type == rules.EVENT], today
        )
        if not events:
            raise NoRaceDay(NO_EVENT)
        goal = events[0]
    else:
        found = session.scalars(
            select(StoredGoal).where(StoredGoal.id == goal_id, StoredGoal.athlete_id == athlete.id)
        ).first()
        if (
            found is None
            or found.type != rules.EVENT
            or rules.state_of(found.status, found.event_date, today=today) != "in_force"
        ):
            raise NoRaceDay(NO_RACE_DAY)
        goal = found
    day = race.race_day(goal, thresholds_today(session, athlete.id, today))
    published = race_day_published(
        today,
        goal.id,
        goal.name,
        cast(date, goal.event_date),
        day.discipline,
        day.legs,
        stored_legs(session, athlete.id, goal.id),
    )
    return race_day_answer(goal, day, published)
