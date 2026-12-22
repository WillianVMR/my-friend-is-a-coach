"""The tool `get_athlete_state`: where the athlete stands today (spec 15; step C1 of the coach).

Read from what the screens read: the profile and the thresholds
(`app.api.athlete`), the last day of each daily series (`app.api.stats`), the
methodology chosen (`app.api.methodologies`) and the goals in force
(`app.api.goals`): every event and marker goal in force, in the goals' order
(step 17 of stage 3, the athlete's pick 6).
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.api.athlete import NO_ATHLETE, read_profile, read_thresholds
from app.api.goals import Goal, read_goals
from app.api.methodologies import read_methodologies
from app.api.stats import LoadSeries, Series, read_load
from app.athlete.goals import Discipline, Format, Marker
from app.chat.tool import Tool, ToolContext, ToolRefusal
from app.chat.tools.common import Anchor, NoArguments, by_unit, the_athlete
from app.planner import focus
from app.planner.model import MarkerGoalRead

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
    """An event in force: the A event the plan aims at, or any other in `events`."""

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


class MarkerGoalAimed(BaseModel):
    """A marker goal in force: a threshold the athlete wants to raise, with a test week."""

    # The threshold it raises: the bike's FTP, the run's threshold pace or the
    # swim's CSS.
    marker: Marker
    # The sport of that threshold.
    sport: Sport
    # The first and last days of its test week, the week that holds its day.
    test_week_first_day: date
    test_week_last_day: date
    # How many weeks its focus block lasts, ending with its test week (6, 7 or 8).
    focus_weeks: int
    # The first day of the block.
    block_first_day: date
    # Its target, in the field of its unit; the other two null, all three with
    # no target.
    target_watts: float | None
    target_s_per_km: float | None
    target_s_per_100m: float | None
    # Whether the athlete's own threshold in force today is at or past the
    # target (an FTP at or above, a pace at or below); null without a target or
    # without such a threshold.
    reached: bool | None
    # True when the athlete's profile does not name its sport.
    not_practiced: bool
    # Whether a plan reads it: it is the first marker goal in force, its sport is
    # among the sports the athlete practices, which a plan plans (step 16 of stage 3,
    # part 2), and, when an event of priority A is in force, its test week is not
    # after the week of the first such event, since a later one waits for the event
    # (step 17 of stage 3, part 2, ruling 12). False for every marker goal in force
    # but the first.
    read_by_the_plan: bool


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
    # The A event the plan aims at: the first event of priority A in force, the
    # earliest. Null when no A event is in force: since step 17 of stage 3 a B or a
    # C event alone is not here (it was while one goal was in force) but in `events`.
    event: EventAimed | None
    # Every event in force, earliest day first, the A event the plan aims at among
    # them; empty with none (step 17 of stage 3).
    events: list[EventAimed]
    # The first marker goal in force, the earliest; null with none (step 16 of
    # stage 3).
    marker_goal: MarkerGoalAimed | None
    # Every marker goal in force, earliest day first, the first being
    # `marker_goal`; empty with none (step 17 of stage 3).
    marker_goals: list[MarkerGoalAimed]


def get_athlete_state(context: ToolContext, arguments: NoArguments) -> AthleteState:
    session = context.session
    athlete = the_athlete(context)
    profile = read_profile(athlete)
    thresholds = read_thresholds(session, athlete, context.now)
    every = read_load(session, athlete, "all", None, None)
    others = [one for one in every.sports if one != "all"]
    series = [every, *(read_load(session, athlete, one, None, None) for one in others)]
    chosen = read_methodologies(session, athlete, context.methodologies)
    names = {one.id: one.name for one in chosen.installed}
    goals = read_goals(session, athlete, context.now)
    # The goals in force come earliest day first (`read_goals`), so the first of a
    # kind is the earliest; every value below is a field of that read.
    events = [aimed for aimed in map(_event_of, goals.in_force) if aimed is not None]
    # The day of the first event of priority A in force, the earliest, or None.
    a_event_day = next(
        (
            one.date
            for one in goals.in_force
            if one.type == "event" and one.priority == "A" and one.date is not None
        ),
        None,
    )
    markers = [one for one in goals.in_force if one.type == "marker"]
    marker_goals = [
        aimed
        for aimed in (
            # The plan reads one marker goal, the earliest test week; two that share
            # a test week are decided by the plan's own tie rule (`store.goal_read`),
            # which this tool does not ask: the list's first is taken.
            _marker_of(one, read_by_a_plan=index == 0 and _beside(one, a_event_day))
            for index, one in enumerate(markers)
        )
        if aimed is not None
    ]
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
        event=next((one for one in events if one.priority == "A"), None),
        events=events,
        marker_goal=marker_goals[0] if marker_goals else None,
        marker_goals=marker_goals,
    )


def _event_of(event: Goal) -> EventAimed | None:
    """An event of the goals' read as the coach is given it; None for a marker goal."""
    if (
        event.type != "event"
        or event.name is None
        or event.date is None
        or event.discipline is None
    ):
        return None
    return EventAimed(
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
    )


def _beside(marker: Goal, a_event_day: date | None) -> bool:
    """Whether a plan with its A event on `a_event_day` may read the marker goal: always
    with no A event in force, else when its test week is not after the event's week
    (`focus.read_beside_event`, the plan's own rule; step 17 of stage 3, part 2, ruling
    12). A goal the read gives without its marker, day or block is given as no goal
    (`_marker_of`), so it answers True here."""
    if (
        a_event_day is None
        or marker.marker is None
        or len(marker.sports) != 1
        or marker.date is None
        or marker.focus_weeks is None
    ):
        return True
    goal = MarkerGoalRead(
        marker=marker.marker,
        sport=marker.sports[0],
        day=marker.date,
        focus_weeks=marker.focus_weeks,
    )
    return focus.read_beside_event(goal, a_event_day)


def _marker_of(marker: Goal, *, read_by_a_plan: bool) -> MarkerGoalAimed | None:
    """A marker goal of the goals' read as the coach is given it.

    `read_by_a_plan` says whether a plan may read it at all (the first marker goal in
    force, and beside an A event in force one whose test week is not after that event's
    week, `_beside`); it is then read when its sport is practiced.
    """
    if (
        marker.marker is None
        or len(marker.sports) != 1
        or marker.focus_weeks is None
        or marker.block_first_day is None
        or marker.test_week_first_day is None
        or marker.test_week_last_day is None
    ):
        return None
    practiced = marker.sports[0] not in marker.not_practiced
    return MarkerGoalAimed.model_validate(
        {
            "marker": marker.marker,
            "sport": marker.sports[0],
            "test_week_first_day": marker.test_week_first_day,
            "test_week_last_day": marker.test_week_last_day,
            "focus_weeks": marker.focus_weeks,
            "block_first_day": marker.block_first_day,
            **{
                key: value
                for key, value in by_unit(marker.marker, marker.target, "target").items()
                if key != "target_bpm"
            },
            "reached": marker.reached,
            "not_practiced": not practiced,
            # A plan plans the profile's sports, so it reads the goal only when its
            # sport is practiced (`store.goal_read`, step 16 of stage 3, part 2).
            "read_by_the_plan": read_by_a_plan and practiced,
        }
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
        " sport, the methodology chosen, every event in force, earliest first, with its"
        " discipline, priority (A, B or C), a B event's lighter days before it and, for a"
        " triathlon, its format and legs, the A event the plan aims at (the earliest A"
        " event) on its own, and every marker goal in force, earliest first, a threshold"
        " the athlete wants to raise with a test week, the earliest on its own, and"
        " whether the plan reads it (it does when its sport is practiced and, with an A"
        " event in force, its test week is not after that event's week; only the earliest"
        " is read). Call it"
        " first in a conversation, and whenever you need today's date, a threshold or the"
        " athlete's fitness. Takes no arguments."
    ),
    arguments=NoArguments,
    label="Reading where you stand",
    run=get_athlete_state,
)
