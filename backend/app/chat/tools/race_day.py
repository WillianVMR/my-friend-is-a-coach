"""The tool `get_race_day`: an event's race day as its page shows it (spec 10.6 and 15; step
B2 of stage 5).

Read from the page's own read (`app.api.race_day.read_race_day`), for the event in force
on a day the coach names, or the next event in force when it names none. An event is
named by its day, not its id: `get_athlete_state` gives the events in force by day and no
id, and one day holds at most one event in force (`app.athlete.goals`).

Its fields are the page's, renamed so the number check reads their units
(`app.chat.numbers`): a share of a threshold ends in `_ratio`, since a share above 1 (a
run at 1.02 of threshold speed) supports its percent only as a ratio; the rest keep the
page's unit-bearing names. Nothing is worked out.
"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.api.race_day import (
    NoRaceDay,
    RaceAnchor,
    RaceDay,
    RaceLeg,
    RaceRepeat,
    RaceStep,
    RaceTarget,
    RaceWarmup,
    read_race_day,
)
from app.athlete import goals as rules
from app.athlete.thresholds import today_of
from app.chat.tool import Tool, ToolContext, ToolRefusal
from app.chat.tools.common import the_athlete
from app.methodology.schema import Sport
from app.planner import race

# The fixed sentence when no event in force is on the day named.
NO_EVENT_THAT_DAY = "There is no event in force on that day"


class RaceDayArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: date | None = Field(
        description=(
            "The day of an event in force, as YYYY-MM-DD, as `get_athlete_state` gives it;"
            " null for the next event in force."
        )
    )


class Target(BaseModel):
    """A range as the race-day file gives it, and in whole numbers in the field of its
    unit; the fields of the other units are null."""

    # lthr (the bike's), threshold_pace or css: what the range is set against.
    anchor: RaceAnchor
    # Shares of the anchor, the smaller first: of the bike's LTHR for a ride, of the
    # threshold speed for a run. Null against the CSS.
    range_ratio: list[float] | None
    # A swim's range: seconds per 100 m added to the CSS, below zero faster. Null
    # against any other anchor.
    css_offset_s_per_100m: list[float] | None
    target_bpm: list[int] | None
    # The faster end first.
    target_s_per_km: list[int] | None
    target_s_per_100m: list[int] | None
    # A ride's power equivalent: shares of FTP, and the same in watts (null without an
    # FTP). Both null for a run and a swim.
    power_ftp_ratio: list[float] | None
    power_watts: list[int] | None


class Leg(BaseModel):
    """One leg, in the order raced."""

    sport: Sport
    # The row of the race-day file it takes; null where none can be chosen.
    row: str | None
    distance_m: int | None
    # A single-sport event's duration; never a triathlon leg's.
    duration_seconds: int | None
    # Null only where `row` is.
    target: Target | None
    # A run's heart rate ceiling, in beats per minute (null without the run's LTHR) and as
    # a share of the run's LTHR; both null for a leg without one.
    hr_ceiling_bpm: int | None
    hr_ceiling_run_lthr_ratio: float | None
    # The time a swim or a run with a length takes at the two ends of its range, the
    # faster first; null for a ride or without a pace.
    time_seconds: list[int] | None
    # The thresholds its numbers need that are not set.
    missing: list[race.Threshold]
    # The application's fixed sentences for it.
    sentences: list[str]


class Step(BaseModel):
    """A stretch of a warm-up, by time, at its target."""

    # warmup, work or recovery.
    kind: str
    seconds: int
    target: Target


class Repeat(BaseModel):
    """Steps done `times` over."""

    times: int
    steps: list[Step]


class Warmup(BaseModel):
    """The warm-up in one sport, before the start."""

    sport: Sport
    seconds: int
    steps: list[Step | Repeat]
    sentences: list[str]


class RaceDayResult(BaseModel):
    """An event's race day: the ranges to hold on the day, not times to chase."""

    name: str
    day: date
    priority: str
    # cycling, running, swimming or triathlon.
    discipline: str
    # A triathlon's format; null for any other discipline.
    format: str | None
    # In the order raced.
    legs: list[Leg]
    # In the order done.
    warmups: list[Warmup]
    # What the numbers rest on: the application's fixed sentence.
    basis: str


def get_race_day(context: ToolContext, arguments: RaceDayArguments) -> RaceDayResult:
    athlete = the_athlete(context)
    goal_id = None
    if arguments.day is not None:
        today = today_of(athlete, context.now)
        held = [
            one
            for one in rules.all_in_force(rules.goals(context.session, athlete.id), today)
            if one.type == rules.EVENT and one.event_date == arguments.day
        ]
        if not held:
            raise ToolRefusal(NO_EVENT_THAT_DAY)
        goal_id = held[0].id
    try:
        answer = read_race_day(context.session, athlete, goal_id, context.now)
    except NoRaceDay as missing:
        raise ToolRefusal(missing.sentence) from None
    return _result(answer)


def _result(answer: RaceDay) -> RaceDayResult:
    return RaceDayResult(
        name=answer.name,
        day=answer.date,
        priority=answer.priority,
        discipline=answer.discipline,
        format=answer.format,
        legs=[_leg(one) for one in answer.legs],
        warmups=[_warmup(one) for one in answer.warmups],
        basis=answer.basis,
    )


def _pair[T](pair: tuple[T, T] | None) -> list[T] | None:
    return None if pair is None else list(pair)


def _target(target: RaceTarget) -> Target:
    return Target(
        anchor=target.anchor,
        range_ratio=_pair(target.share_of_anchor),
        css_offset_s_per_100m=_pair(target.css_offset_s_per_100m),
        target_bpm=_pair(target.target_bpm),
        target_s_per_km=_pair(target.target_s_per_km),
        target_s_per_100m=_pair(target.target_s_per_100m),
        power_ftp_ratio=_pair(target.power_share_of_ftp),
        power_watts=_pair(target.power_watts),
    )


def _leg(leg: RaceLeg) -> Leg:
    ceiling = leg.hr_ceiling
    return Leg(
        sport=leg.sport,
        row=leg.row,
        distance_m=leg.distance_m,
        duration_seconds=leg.duration_seconds,
        target=None if leg.target is None else _target(leg.target),
        hr_ceiling_bpm=None if ceiling is None else ceiling.ceiling_bpm,
        hr_ceiling_run_lthr_ratio=None if ceiling is None else ceiling.share_of_run_lthr,
        time_seconds=_pair(leg.time_seconds),
        missing=leg.missing,
        sentences=leg.sentences,
    )


def _step(step: RaceStep) -> Step:
    return Step(kind=step.kind, seconds=step.seconds, target=_target(step.target))


def _warmup(warmup: RaceWarmup) -> Warmup:
    return Warmup(
        sport=warmup.sport,
        seconds=warmup.seconds,
        steps=[
            Repeat(times=one.count, steps=[_step(inner) for inner in one.steps])
            if isinstance(one, RaceRepeat)
            else _step(one)
            for one in warmup.steps
        ],
        sentences=warmup.sentences,
    )


GET_RACE_DAY = Tool(
    name="get_race_day",
    description=(
        "An event's race day as its page shows it, worked out from the thresholds in force"
        " today: each leg in the order raced with the range to hold (in the field of its"
        " unit: beats per minute for a ride, with its power in watts beside it, seconds per"
        " kilometre for a run, seconds per 100 m for a swim), a run's heart rate ceiling,"
        " a swim's and a run's time at the two ends of its range, the thresholds missing,"
        " the warm-ups with their steps, and what the numbers rest on. Its numbers are"
        " ranges to hold, not target times. Call it when the athlete asks how to race an"
        " event or warm up for it. The argument `day` is an event's day from"
        " `get_athlete_state`, or null for the next event in force."
    ),
    arguments=RaceDayArguments,
    label="Reading the race day",
    run=get_race_day,
)
