"""The tool `get_athlete_state`: where the athlete stands today (spec 15; step C1 of the coach).

Read from what the screens read: the profile and the thresholds
(`app.api.athlete`), the last day of each daily series (`app.api.stats`), the
methodology chosen (`app.api.methodologies`) and the event in force
(`app.api.goals`).
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.api.athlete import NO_ATHLETE, read_profile, read_thresholds
from app.api.goals import read_goals
from app.api.methodologies import read_methodologies
from app.api.stats import LoadSeries, Series, read_load
from app.athlete.goals import Discipline, Format
from app.chat.tool import Tool, ToolContext, ToolRefusal
from app.chat.tools.common import Anchor, NoArguments, by_unit, the_athlete

Sport = Literal["bike", "run", "swim"]


class ThresholdInForce(BaseModel):
    """A threshold that holds today, in the field of its unit; the other three are null."""

    sport: Sport
    kind: Anchor
    value_watts: float | None
    value_bpm: float | None
    value_s_per_km: float | None
    value_s_per_100m: float | None
    # The first day it holds.
    valid_from: date
    # Typed by the athlete (manual), taken from Intervals.icu (imported), or our
    # estimate the athlete confirmed (estimated).
    source: Literal["manual", "imported", "estimated"]


class StandingOn(BaseModel):
    """Fitness, fatigue, form and ramp of one series on its last stored day."""

    # All sports together, or one sport.
    series: Series
    # The series' last day: the day of the last sync, not always today.
    day: date
    fitness: float
    fatigue: float
    form: float
    # How far fitness moved in the seven days up to that day.
    ramp: float


class EventLegs(BaseModel):
    """A triathlon's three legs, in kilometres."""

    swim_km: float
    bike_km: float
    run_km: float


class EventAimed(BaseModel):
    """The event in force: what the plan counts back from."""

    name: str
    day: date
    # cycling, running, swimming or triathlon.
    discipline: Discipline
    # The sports of the discipline, in the order bike, run, swim.
    sports: list[Sport]
    # A triathlon's format: sprint, olympic, half, full or custom; null for any
    # other discipline. It changes no split of the plan.
    format: Format | None
    # A triathlon's three legs in kilometres, the athlete's for custom; null for
    # any other discipline.
    legs: EventLegs | None
    # For a triathlon, its three legs added up.
    distance_km: float | None
    # Hours and two digits of minutes, as the athlete set it: "5:30".
    duration_h_mm: str | None
    priority: Literal["A", "B", "C"] | None
    # How many days just before a B event's day are lighter days (3 to 5); null for
    # an A or a C event (step 15 of stage 3, part 2).
    light_days: int | None


class AthleteState(BaseModel):
    # Today on the athlete's calendar.
    today: date
    # The sports the athlete practices, in the order bike, run, swim.
    sports: list[Sport]
    # Only the thresholds that hold today, bike, run, then swim.
    thresholds: list[ThresholdInForce]
    # All sports together first, then each sport with a series. Empty before
    # the daily series has a day.
    standing: list[StandingOn]
    # The name of the methodology chosen; null while no installed one is.
    methodology: str | None
    # Null when the athlete trains for a base, with no event in force.
    event: EventAimed | None


def get_athlete_state(context: ToolContext, arguments: NoArguments) -> AthleteState:
    session = context.session
    athlete = the_athlete(context)
    profile = read_profile(athlete)
    thresholds = read_thresholds(session, context.now)
    every = read_load(session, "all", None, None)
    series = [every, *(read_load(session, one, None, None) for one in every.sports if one != "all")]
    chosen = read_methodologies(session, athlete, context.methodologies)
    names = {one.id: one.name for one in chosen.installed}
    goals = read_goals(session, athlete, context.now)
    event = (
        goals.in_force if goals.in_force is not None and goals.in_force.type == "event" else None
    )
    if thresholds.today is None:
        # Today is known whenever there is an athlete.
        raise ToolRefusal(NO_ATHLETE)
    return AthleteState(
        today=thresholds.today,
        sports=profile.sports,
        thresholds=[
            ThresholdInForce.model_validate(
                {
                    "sport": one.sport,
                    "kind": one.kind,
                    **by_unit(one.kind, one.in_force.value, "value"),
                    "valid_from": one.in_force.valid_from,
                    "source": one.in_force.source,
                }
            )
            for one in thresholds.thresholds
            if one.in_force is not None
        ],
        standing=[last for last in map(_last_day, series) if last is not None],
        methodology=None if chosen.chosen is None else names[chosen.chosen],
        event=None
        if event is None or event.name is None or event.date is None or event.discipline is None
        else EventAimed(
            name=event.name,
            day=event.date,
            discipline=event.discipline,
            sports=event.sports,
            format=event.format,
            legs=None
            if event.legs is None
            else EventLegs(
                swim_km=event.legs.swim_km, bike_km=event.legs.bike_km, run_km=event.legs.run_km
            ),
            distance_km=event.distance_km,
            duration_h_mm=event.duration,
            priority=event.priority,
            light_days=event.light_days,
        ),
    )


def _last_day(series: LoadSeries) -> StandingOn | None:
    if not series.days:
        return None
    last = series.days[-1]
    return StandingOn(
        series=series.sport,
        day=last.day,
        fitness=last.fitness,
        fatigue=last.fatigue,
        form=last.form,
        ramp=last.ramp,
    )


GET_ATHLETE_STATE = Tool(
    name="get_athlete_state",
    description=(
        "Where the athlete stands today. Returns today's date on the athlete's calendar, the"
        " sports they practice, every threshold that holds today with its first day and"
        " where it came from (a threshold's value is in the field of its unit: watts, beats"
        " per minute, seconds per kilometre or seconds per 100 m), fitness, fatigue, form and"
        " ramp on the last day of the daily series for all sports together and for each"
        " sport, the methodology chosen, and the event in force if there is one, with its"
        " discipline, priority (A, B or C), a B event's lighter days before it and, for a"
        " triathlon, its format and legs. Call it"
        " first in a conversation, and whenever you need today's date, a threshold or the"
        " athlete's fitness. Takes no arguments."
    ),
    arguments=NoArguments,
    label="Reading where you stand",
    run=get_athlete_state,
)
