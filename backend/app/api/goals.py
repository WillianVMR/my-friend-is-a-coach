"""The athlete's goals: events and marker goals, setting one, changing it (spec 3, 16).

Several goals may be in force at once since step 17 of stage 3, events and
marker goals (one threshold to raise each, since step 16); without one the
athlete trains for a base, which is worked out when read. A goal is never
deleted, so there is no route that deletes one: a goal that no longer holds is
set aside, and may be taken back. An event is of one discipline, cycling,
running, swimming or triathlon, and a triathlon has a format. The two kinds
are sent as two bodies told apart by `type`. The rules, and the order the
refusals come in, are `app.athlete.goals`'s; here they become answers.
"""

import datetime as dt
import uuid
from collections.abc import Mapping, Sequence
from typing import Annotated, Literal, Self, cast

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.api.athlete import NO_ATHLETE
from app.api.intervals import athlete_id_of
from app.athlete import goals as rules
from app.athlete.profile import sports_of
from app.athlete.thresholds import BOUNDS as THRESHOLD_BOUNDS
from app.athlete.thresholds import confirmed, in_force, today_of
from app.athlete.week import block_first_day, week_of
from app.auth.accounts import session_athlete
from app.auth.session import require_session
from app.db.models import Athlete
from app.db.models import Goal as StoredGoal
from app.db.session import get_session
from app.methodology.loader import LoadedMethodology
from app.methodology.threshold_tests import LoadedThresholdTests
from app.planner import store
from app.words.door import Sentence

router = APIRouter(prefix="/api/v1", tags=["goals"], dependencies=[Depends(require_session)])

SportName = Literal["bike", "run", "swim"]


class Legs(BaseModel):
    """A triathlon's three legs, in kilometres."""

    swim_km: float
    bike_km: float
    run_km: float


class Goal(BaseModel):
    """What the athlete trains for: a stored event or marker goal, or the base when none is in
    force."""

    # Null for the base, which is no stored row.
    id: uuid.UUID | None
    type: Literal["event", "marker", "base"]
    # Worked out when read: set aside by the athlete; else past once its day
    # is over; else in force. The base is always in force.
    state: rules.State
    # Null for a marker goal, which the screens name by its threshold, and the base.
    name: str | None
    # Null for a marker goal and the base.
    discipline: rules.Discipline | None
    # The sports of the discipline, set by the server, in the order bike, run,
    # swim; a marker goal's one sport, that of its threshold; for the base,
    # the sports of the athlete's profile.
    sports: list[SportName]
    # A triathlon's format and legs; null for any other discipline and the base.
    format: rules.Format | None
    legs: Legs | None
    # The day of the event, on the athlete's calendar; a marker goal's day, which
    # names its test week. Null for the base.
    date: dt.date | None
    # For a triathlon, its three legs added up.
    distance_km: float | None
    # Hours without a leading zero and two digits of minutes: "5:30".
    duration: str | None
    priority: rules.Priority | None
    # How many lighter days a B event has just before its day; null for an A or
    # a C event and the base.
    light_days: int | None
    # Set aside, its day not passed, and, for an event, no event in force on its
    # day.
    can_take_back: bool
    # The goal's sports that the athlete's profile does not name, in the order
    # bike, run, swim; empty for the base. Worked out when read: the plan
    # trains the profile's sports whatever the goal.
    not_practiced: list[SportName]
    # A marker goal's (step 16 of stage 3); null for an event and the base.
    # The threshold it raises.
    marker: rules.Marker | None
    # Its target as stored, in the threshold's own unit: watts, whole seconds
    # per kilometre, seconds per 100 m whole or half. Null when it has none.
    target: float | None
    # How many weeks its focus block lasts, ending with its test week.
    focus_weeks: int | None
    # Worked out when read: the first day of the block, and the first and last
    # days of the test week, the week that holds its day.
    block_first_day: dt.date | None
    test_week_first_day: dt.date | None
    test_week_last_day: dt.date | None
    # The value of the athlete's own in force today for the marker, in the same
    # unit; null when none is confirmed.
    threshold_now: float | None
    # Worked out when read: whether `threshold_now` is at or past the target (an
    # FTP at or above, a pace at or below); null without a target or a value.
    reached: bool | None
    # Worked out when read, for a goal in force: why a plan of the week Generate
    # makes now does not plan it yet, a fixed sentence (`store.not_planned_yet`;
    # step 17 of stage 3, part 1); null when it is planned or nothing is to say,
    # for an earlier goal, and the base.
    not_planned_yet: Sentence | None
    # Worked out when read, for the marker goal a plan with an A event reads: what
    # its test week is in the plan towards that event, a fixed sentence
    # (`store.test_week_note`; step 17 of stage 3, part 2, ruling 10); null when
    # nothing is to say, for an event, an earlier goal and the base.
    test_week_note: Sentence | None


class Range(BaseModel):
    min: int
    max: int


class KmRange(BaseModel):
    min: float
    max: float


class DurationRange(BaseModel):
    min: str
    max: str


class LightDaysRange(BaseModel):
    """The lighter days a B event may have, and how many it has when none is said."""

    min: int
    max: int
    default: int


class FocusWeeksRange(BaseModel):
    """The lengths a marker goal's focus block may have, and its length when none is said."""

    min: int
    max: int
    default: int


class MarkerBounds(BaseModel):
    """A threshold a marker goal may raise: its sport, and the bounds of a target for it, in the
    unit of `Goal.target`, as `GET /athlete/thresholds` gives the threshold's own."""

    marker: rules.Marker
    sport: SportName
    lowest: int
    highest: int


class GoalBounds(BaseModel):
    """What may be sent at all. Outside them a goal is refused with a fixed sentence."""

    # Every distance and leg but a swim's.
    distance_km: Range
    # A swimming event's distance and a custom triathlon's swim leg.
    swim_km: KmRange
    duration: DurationRange
    name_length: Range
    # A B event's lighter days.
    light_days: LightDaysRange
    # A marker goal's block (step 16 of stage 3).
    focus_weeks: FocusWeeksRange
    # The thresholds a marker goal may raise, in the order FTP, threshold pace, CSS.
    markers: list[MarkerBounds]


class TestDay(BaseModel):
    """The day a marker goal's form starts from for one length of block."""

    focus_weeks: int
    # The last day of a block of that length counted from next week.
    date: dt.date


class TriathlonFormat(BaseModel):
    """A named format of a triathlon and its legs, in kilometres."""

    id: rules.NamedFormat
    swim_km: float
    bike_km: float
    run_km: float


class Goals(BaseModel):
    # Today on the athlete's calendar: the first day an event may be on. Null
    # before there is an athlete.
    today: dt.date | None
    # The latest day an event may be on. Null before there is an athlete.
    last_day: dt.date | None
    bounds: GoalBounds
    # The named formats of a triathlon, in the order sprint, olympic, half, full.
    formats: list[TriathlonFormat]
    # Every goal in force, events and marker goals together, earliest day first
    # (step 17 of stage 3). Empty when none is, and before there is an athlete.
    in_force: list[Goal]
    # The base, naming the sports of the profile, when no goal is in force;
    # null while one is, and before there is an athlete.
    base: Goal | None
    # Past and set-aside goals of both kinds, latest day first, then latest
    # created first. A goal in force is never listed here.
    earlier: list[Goal]
    # For each length of a marker goal's block, shortest first, the day its form
    # starts from. Empty before there is an athlete.
    test_days: list[TestDay]


class LegsSent(BaseModel):
    """A custom triathlon's three legs as sent, in kilometres, each perhaps missing.

    Not a number and the infinities reach the rule, like a distance's.
    """

    swim_km: float | None = None
    bike_km: float | None = None
    run_km: float | None = None


class EventSent(BaseModel):
    """An event the athlete sets.

    What a discipline does not have is not read: a triathlon's `distance_km`,
    which is its legs added up, and its `legs` unless its format is custom; a
    cycling, running or swimming event's `format` and `legs`. Nor what a
    priority does not have: `light_days` is read for a B event alone, none
    said (or left out) being the default.
    """

    type: Literal["event"]
    name: str
    discipline: rules.Discipline
    date: dt.date
    format: rules.Format | None = None
    legs: LegsSent | None = None
    # Not a number and the infinities reach the rule, which refuses them with
    # its sentence: the framework's own answer would repeat them, and cannot.
    distance_km: float | None = None
    # Hours and minutes: "5:30".
    duration: str | None = None
    priority: rules.Priority = "A"
    # A B event's lighter days, 3 to 5; left out or null is none said.
    light_days: int | None = None


class EventChanged(EventSent):
    """An event as the athlete changes it: its fields, and whether it is set aside."""

    status: rules.Status


# The kinds of threshold whose target is a pace, sent as text in `target_pace`.
_PACE_MARKERS = rules.PACE_MARKERS


class MarkerSent(BaseModel):
    """A marker goal the athlete sets (step 16 of stage 3).

    A marker that is none of the three is refused here, with the framework's
    own 422. Its target is sent as `POST /athlete/thresholds` takes a value of
    that threshold: an FTP as `target`, a number of watts; a threshold pace or
    a CSS as `target_pace`, text (`4:05`, `1:40.5`); the other field is left
    out, and both are left out for no target. A target in the wrong field is
    refused here too. Whether the text is a pace, and whether the value can
    be, is the rules' to say, in a fixed sentence.
    """

    type: Literal["marker"]
    marker: rules.Marker
    # The day that names the test week, on the athlete's calendar.
    date: dt.date
    # 6, 7 or 8; left out or null is none said, 8.
    focus_weeks: int | None = None
    # An FTP's target in watts. A number, never text: strict, as a threshold's.
    # Not a number and the infinities reach the rule, which refuses them with
    # the FTP's sentence: the framework's own answer would repeat them, and cannot.
    target: float | None = Field(default=None, strict=True)
    # A threshold pace's or a CSS's target, as the athlete writes it.
    target_pace: str | None = None

    @model_validator(mode="after")
    def _a_target_in_its_own_form(self) -> Self:
        if self.marker in _PACE_MARKERS:
            if self.target is not None:
                raise ValueError("a pace's target is sent as text, in `target_pace`")
        elif self.target_pace is not None:
            raise ValueError("an FTP's target is sent as a number, in `target`")
        return self


class MarkerChanged(MarkerSent):
    """A marker goal as the athlete changes it: its fields, and whether it is set aside."""

    status: rules.Status


# The two bodies a goal is sent as, told apart by `type`.
GoalSent = Annotated[EventSent | MarkerSent, Field(discriminator="type")]
GoalChanged = Annotated[EventChanged | MarkerChanged, Field(discriminator="type")]


BOUNDS = GoalBounds(
    distance_km=Range(min=rules.DISTANCE_KM_MIN, max=rules.DISTANCE_KM_MAX),
    swim_km=KmRange(min=rules.SWIM_KM_MIN, max=rules.SWIM_KM_MAX),
    duration=DurationRange(min=rules.DURATION_MIN, max=rules.DURATION_MAX),
    name_length=Range(min=1, max=rules.NAME_LENGTH_MAX),
    light_days=LightDaysRange(
        min=rules.LIGHT_DAYS_MIN, max=rules.LIGHT_DAYS_MAX, default=rules.LIGHT_DAYS_DEFAULT
    ),
    focus_weeks=FocusWeeksRange(
        min=rules.FOCUS_WEEKS_MIN, max=rules.FOCUS_WEEKS_MAX, default=rules.FOCUS_WEEKS_DEFAULT
    ),
    markers=[
        MarkerBounds(
            marker=marker,
            sport=sport,
            lowest=THRESHOLD_BOUNDS[(sport, marker)].lowest,
            highest=THRESHOLD_BOUNDS[(sport, marker)].highest,
        )
        for marker, sport in rules.MARKERS.items()
    ],
)


def _km(stored: int) -> float:
    """Whole metres as the kilometres answered."""
    return stored / 1000


FORMATS = [
    TriathlonFormat(
        id=name, swim_km=_km(legs.swim_m), bike_km=_km(legs.bike_m), run_km=_km(legs.run_m)
    )
    for name, legs in rules.FORMATS.items()
]

# What an event and the base answer in a marker goal's fields: nothing.
NO_MARKER: dict[str, object] = {
    "marker": None,
    "target": None,
    "focus_weeks": None,
    "block_first_day": None,
    "test_week_first_day": None,
    "test_week_last_day": None,
    "threshold_now": None,
    "reached": None,
}

# The base as the bike alone sees it; `_base` names the athlete's sports in it.
BASE = Goal.model_validate(
    {
        "id": None,
        "type": "base",
        "state": "in_force",
        "name": None,
        "discipline": None,
        "sports": ["bike"],
        "format": None,
        "legs": None,
        "date": None,
        "distance_km": None,
        "duration": None,
        "priority": None,
        "light_days": None,
        "can_take_back": False,
        "not_practiced": [],
        **NO_MARKER,
        "not_planned_yet": None,
        "test_week_note": None,
    }
)

_REFUSALS: dict[int | str, dict[str, object]] = {
    409: {
        "description": (
            "There is no athlete yet, the goal's day has passed, or an event in force"
            " is already on that day; the sentence says which"
        )
    },
    422: {"description": "What was sent cannot be a goal of its kind; the sentence says why"},
}


@router.get("/goals")
def get_goals(
    request: Request,
    session: Session = Depends(get_session),  # noqa: B008
    athlete: Athlete | None = Depends(session_athlete),  # noqa: B008
) -> Goals:
    """The goals in force, events and marker goals, or the base, and the goals before them.
    Writes nothing.

    Also the bounds of what may be sent and the named formats of a triathlon
    with their legs, before the first sync too, and the days a marker goal's
    form starts from.
    """
    return read_goals(
        session,
        athlete,
        request.app.state.clock(),
        tests=request.app.state.threshold_tests,
        installed=request.app.state.methodologies,
    )


@router.post("/goals", responses=_REFUSALS)
def set_goal(said: Annotated[GoalSent, Body()], request: Request) -> Goals:
    """Set a goal in force, an event or a marker goal. Answers with the goals as they then
    stand.

    The server sets the sports of the discipline, a named format's legs and a
    triathlon's distance. What a discipline does not have is not read: a
    triathlon's `distance_km`, and its `legs` unless its format is custom; a
    single sport's `format` and `legs`; an A or a C event's `light_days`, which
    is 3 for a B event when none is said. Refused in this order: 409 before the
    first sync, 422 with the first fault, 409 for an event on a day an event
    in force already holds. The same goal as one in force, in every field,
    writes nothing, so this is safe to send twice. A marker goal's sport
    follows from its marker; its target is read as a value of its threshold.
    """
    now = request.app.state.clock()
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            today = today_of(athlete, now)
            try:
                if isinstance(said, MarkerSent):
                    rules.set_marker(session, athlete, _marker_sent(said), today=today)
                else:
                    rules.set_event(session, athlete, _sent(said), today=today)
            except rules.Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
            except rules.NotNow as not_now:
                raise HTTPException(status.HTTP_409_CONFLICT, not_now.sentence) from None
        return read_goals(
            session,
            athlete,
            now,
            tests=request.app.state.threshold_tests,
            installed=request.app.state.methodologies,
        )


@router.put(
    "/goals/{goal_id}",
    responses={404: {"description": "The athlete has no such goal"}, **_REFUSALS},
)
def change_goal(
    goal_id: uuid.UUID, said: Annotated[GoalChanged, Body()], request: Request
) -> Goals:
    """Change a goal, set it aside, or take it back. Answers with the goals as they then stand.

    The discipline and the format may change; what is read of what was sent
    is as for `POST /goals`, and the fields the server sets follow in the same
    write. Refused in this order: 409 before the first sync, 404 for no such
    goal, 409 when its day has passed, 422 with the first fault, 409 when an
    event is put, or taken back, on a day another event in force holds. A goal never
    changes its kind: a change sent as the other kind is no such goal. Only
    the fields that differ are written, so the same content as stored writes
    nothing.
    """
    now = request.app.state.clock()
    athlete_id = athlete_id_of(request)
    with Session(request.app.state.engine) as session:
        with session.begin():
            athlete = None if athlete_id is None else session.get(Athlete, athlete_id)
            if athlete is None:
                raise HTTPException(status.HTTP_409_CONFLICT, NO_ATHLETE)
            today = today_of(athlete, now)
            try:
                if isinstance(said, MarkerChanged):
                    rules.change_marker(
                        session, athlete, goal_id, _marker_sent(said), said.status, today=today
                    )
                else:
                    rules.change_event(
                        session, athlete, goal_id, _sent(said), said.status, today=today
                    )
            except rules.NoSuchGoal as missing:
                raise HTTPException(status.HTTP_404_NOT_FOUND, missing.sentence) from None
            except rules.Refused as refused:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT, refused.sentence
                ) from None
            except rules.NotNow as not_now:
                raise HTTPException(status.HTTP_409_CONFLICT, not_now.sentence) from None
        return read_goals(
            session,
            athlete,
            now,
            tests=request.app.state.threshold_tests,
            installed=request.app.state.methodologies,
        )


def _sent(said: EventSent) -> rules.Sent:
    return rules.Sent(
        name=said.name,
        day=said.date,
        discipline=said.discipline,
        event_format=said.format,
        legs=(
            rules.LegsSent(
                swim_km=said.legs.swim_km, bike_km=said.legs.bike_km, run_km=said.legs.run_km
            )
            if said.legs is not None
            else None
        ),
        distance_km=said.distance_km,
        duration=said.duration,
        priority=said.priority,
        light_days=said.light_days,
    )


def _marker_sent(said: MarkerSent) -> rules.MarkerSent:
    return rules.MarkerSent(
        marker=said.marker,
        day=said.date,
        focus_weeks=said.focus_weeks,
        target_value=said.target,
        target_pace=said.target_pace,
    )


def read_goals(
    session: Session,
    athlete: Athlete | None,
    now: dt.datetime,
    *,
    tests: LoadedThresholdTests | None = None,
    installed: Mapping[str, LoadedMethodology] | None = None,
) -> Goals:
    """What `GET /goals` answers; the coach's tools read it too.

    `tests` are the installed threshold tests (`app.state.threshold_tests`), which
    `store.not_planned_yet` asks the plan's reading with. Without them, as the coach's
    tools read the goals, every goal's `not_planned_yet` is null: no tool sends it.
    `installed` are the installed methodologies (`app.state.methodologies`), which
    `store.test_week_note` reads the methodology chosen from (step 17 of stage 3, part
    2); the routes give both, and without them every goal's `test_week_note` is null,
    as `not_planned_yet` is: no tool sends it.
    """
    if athlete is None:
        return Goals(
            today=None,
            last_day=None,
            bounds=BOUNDS,
            formats=FORMATS,
            in_force=[],
            base=None,
            earlier=[],
            test_days=[],
        )
    today = today_of(athlete, now)
    practiced = sports_of(athlete)
    stored = rules.goals(session, athlete.id)
    current = rules.all_in_force(stored, today)
    held = {one.id for one in current}
    not_planned = {} if tests is None else store.not_planned_yet(session, athlete, tests, now)
    notes = (
        {}
        if tests is None or installed is None
        else store.test_week_note(session, athlete, installed, now)
    )
    answer = _Answering(session, athlete, stored, today, practiced)
    return Goals(
        today=today,
        last_day=rules.last_day(today),
        bounds=BOUNDS,
        formats=FORMATS,
        in_force=[
            answer.goal(one).model_copy(
                update={
                    "not_planned_yet": not_planned.get(one.id),
                    "test_week_note": notes.get(one.id),
                }
            )
            for one in current
        ],
        base=None if current else _base(athlete),
        earlier=[answer.goal(one) for one in stored if one.id not in held],
        test_days=[
            TestDay(focus_weeks=weeks, date=day)
            for weeks, day in rules.form_test_days(today).items()
        ],
    )


def _base(athlete: Athlete) -> Goal:
    """The base, naming the sports of the athlete's profile, which Generate plans
    (decided by the athlete on 2026-12-07, step 10 of stage 3)."""
    return BASE.model_copy(update={"sports": list(sports_of(athlete))})


class _Answering:
    """What every goal of one answer is worked out against: the goals stored, today, the
    sports of the profile, and the thresholds of the athlete's own as they hold today."""

    def __init__(
        self,
        session: Session,
        athlete: Athlete,
        stored: list[StoredGoal],
        today: dt.date,
        practiced: Sequence[str],
    ) -> None:
        self.session = session
        self.athlete = athlete
        self.stored = stored
        self.today = today
        self.practiced = practiced

    def goal(self, one: StoredGoal) -> Goal:
        if one.type == rules.MARKER:
            return self._marker(one)
        return _goal(one, self.stored, self.today, self.practiced)

    def _marker(self, one: StoredGoal) -> Goal:
        # The table takes only the three markers, and a marker goal has one, a
        # day and a block.
        marker = cast(rules.Marker, one.marker)
        day = cast(dt.date, one.event_date)
        weeks = cast(int, one.focus_weeks)
        sport = rules.MARKERS[marker]
        held = in_force(confirmed(self.session, self.athlete.id, sport).get(marker, []), self.today)
        now = held.value if held is not None else None
        test_week = week_of(day)
        return Goal(
            id=one.id,
            type="marker",
            state=rules.state_of(one.status, one.event_date, today=self.today),
            name=None,
            discipline=None,
            sports=[sport],
            format=None,
            legs=None,
            date=day,
            distance_km=None,
            duration=None,
            priority=None,
            light_days=None,
            can_take_back=rules.can_take_back(one, self.stored, self.today),
            not_practiced=[sport] if sport not in self.practiced else [],
            marker=marker,
            target=one.target_value,
            focus_weeks=weeks,
            block_first_day=block_first_day(day, weeks),
            test_week_first_day=test_week.first_day,
            test_week_last_day=test_week.last_day,
            threshold_now=now,
            reached=rules.reached(marker, one.target_value, now),
            not_planned_yet=None,
            test_week_note=None,
        )


def _goal(
    one: StoredGoal, stored: list[StoredGoal], today: dt.date, practiced: Sequence[str]
) -> Goal:
    sports = cast(list[SportName], one.sports)
    return Goal(
        id=one.id,
        type="event",
        state=rules.state_of(one.status, one.event_date, today=today),
        name=one.name,
        # The table takes only the four disciplines, and an event has one.
        discipline=cast(rules.Discipline, one.discipline),
        sports=sports,
        # The table takes only the five formats, and the three legs with one.
        format=cast(rules.Format | None, one.format),
        legs=(
            Legs(
                swim_km=_km(one.swim_m),
                bike_km=_km(one.bike_m),
                run_km=_km(one.run_m),
            )
            if one.swim_m is not None and one.bike_m is not None and one.run_m is not None
            else None
        ),
        date=one.event_date,
        distance_km=_km(one.distance_m) if one.distance_m is not None else None,
        duration=rules.duration_text(one.duration_s) if one.duration_s is not None else None,
        # The table takes only A, B and C.
        priority=cast(rules.Priority, one.priority),
        # A B event's, the default when none is stored; none for another priority.
        light_days=rules.light_days_of(one) if one.priority == rules.B_EVENT else None,
        can_take_back=rules.can_take_back(one, stored, today),
        not_practiced=[sport for sport in sports if sport not in practiced],
        **NO_MARKER,
        not_planned_yet=None,
        test_week_note=None,
    )
