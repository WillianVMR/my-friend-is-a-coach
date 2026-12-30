"""The plan reads a running benchmark series (spec 10.8; step B4, part 1):
`PlanInputs.benchmark`, the weeks the plan asks for the ride (`benchmark_asked`, by
`app.planner.benchmarks.wished`) and a ride left out (`benchmark_left_out`).

Nothing stores or reads the series yet: Generate passes no benchmark until part 2, so
every plan made by the application is the plan of before. These are the plan's own
rules, worked out by hand.

The made-up triathlete of the reference plans (`tests.planner.reference`): an FTP of 250
W, a threshold pace of 4:30/km, a CSS of 1:45/100 m, her template, limits, preferences
and event, on the shipped Polarized file with no levels. Her series runs on an FTP of
230 W, so that the ride is seen on the series' FTP and every other ride on her own.
Every number is made up.
"""

from dataclasses import replace
from datetime import date, time, timedelta
from functools import cache
from typing import Any

import pytest

from app.athlete.availability import WEEKDAYS
from app.athlete.week import week_of
from app.methodology.benchmark_rides import shipped
from app.planner import benchmarks
from app.planner.model import EventDay, PlannedStep
from app.planner.plan import (
    Before,
    Event,
    MadePlan,
    PlanInputs,
    benchmark_asked,
    benchmark_left_out,
    make_plan,
)
from tests.planner import reference

RIDE = shipped().ride
SERIES_FTP = 230
ASKED: benchmarks.Asked = (RIDE, SERIES_FTP)
EVENT = Event(name="A made-up race", day=reference.EVENT_DAY)
# Monday 4 January 2027, the first of the twelve weeks to the event on Sunday 28 March.
FIRST_MONDAY = reference.FIRST_MONDAY
# Her two recovery weeks, the third of the base and the fourth of the build phase.
FIRST_RECOVERY = date(2027, 1, 18)
SECOND_RECOVERY = date(2027, 2, 15)


def inputs_of(
    monday: date,
    *,
    benchmark: benchmarks.Asked | None = ASKED,
    before: Before | None = None,
    reference_load: float = reference.TRIATHLON_REFERENCE_LOAD,
    **given: Any,
) -> PlanInputs:
    """The triathlete's inputs for the week from `monday`: her template's windows on each
    day, none on the event's day, her reference load of 450 and fitness of 60 every
    week."""
    week = week_of(monday)
    usual: dict[str, Any] = {
        "today": monday - timedelta(days=2),
        "week": week,
        "methodology": reference.polarized(),
        "event": EVENT,
        "template": reference.TRIATHLON_TEMPLATE,
        "windows": {
            day: () if day == reference.EVENT_DAY else reference.TRIATHLON_TEMPLATE[WEEKDAYS[at]]
            for at, day in enumerate(week.days)
        },
        "limits": reference.TRIATHLON_LIMITS,
        "preferences": reference.TRIATHLON_PREFERENCES,
        "snapshot": reference.TRIATHLON_SNAPSHOT,
        "levels": {},
        "reference_load": reference_load,
        "fitness": reference.TRIATHLON_FITNESS,
        "series_last_day": None,
        "before": before,
        "sports": reference.TRIATHLON_SPORTS,
        "benchmark": benchmark,
    }
    return PlanInputs(**{**usual, **given})


def made(inputs: PlanInputs) -> MadePlan:
    answer = make_plan(inputs)
    assert isinstance(answer, MadePlan), answer
    return answer


@cache
def twelve_weeks(series: bool = True, reference_load: float = 450.0) -> tuple[MadePlan, ...]:
    """The twelve weeks to the event, each a plan made from the inputs of its week with the
    sessions of the week made just before, as Generate makes them one at a time; with her
    series running unless told otherwise."""
    benchmark = ASKED if series else None
    found: list[MadePlan] = []
    before: Before | None = None
    for at in range(12):
        monday = FIRST_MONDAY + timedelta(weeks=at)
        plan = made(
            inputs_of(monday, benchmark=benchmark, before=before, reference_load=reference_load)
        )
        found.append(plan)
        before = Before(plan=f"made-up plan {at}", position=None, sessions=plan.built.week.sessions)
    return tuple(found)


def rides_of(plan: MadePlan) -> list[tuple[date, time]]:
    return [(one.day, one.start) for one in benchmarks.rides(plan.built.week.sessions)]


# --- PlanInputs ------------------------------------------------------------------------------


def test_a_plan_reads_no_benchmark_by_default() -> None:
    assert PlanInputs.__dataclass_fields__["benchmark"].default is None
    assert inputs_of(FIRST_MONDAY, benchmark=None).benchmark is None


@pytest.mark.parametrize(
    ("benchmark", "words"),
    [
        (RIDE, "a ride and the FTP of its series"),
        ((RIDE,), "a ride and the FTP of its series"),
        ([RIDE, 230], "a ride and the FTP of its series"),
        ((RIDE.model_copy(update={"id": "made_up_benchmark"}), 230), "a shipped one"),
        ((RIDE, 0), "whole number of watts above zero"),
        ((RIDE, 230.0), "whole number of watts above zero"),
        ((RIDE, True), "whole number of watts above zero"),
    ],
    ids=["the ride alone", "one", "a list", "not shipped", "zero", "a float", "a boolean"],
)
def test_a_benchmark_a_plan_cannot_read_is_refused(benchmark: Any, words: str) -> None:
    with pytest.raises(ValueError, match=words):
        inputs_of(FIRST_MONDAY, benchmark=benchmark)


def test_a_plan_without_the_bike_is_refused_a_benchmark() -> None:
    with pytest.raises(ValueError, match="only with the bike among the sports planned"):
        inputs_of(FIRST_MONDAY, sports=("run", "swim"))


# --- the weeks the plan asks for the ride --------------------------------------------------


def test_a_plan_of_twelve_weeks_holds_the_ride_in_its_recovery_weeks_only() -> None:
    plans = twelve_weeks()

    # The file's cycle counted back from the event, as the outline lays it: two build
    # weeks and a recovery week in the base, three build weeks and a recovery week
    # twice in the build phase, the second recovery week's place taken by the taper.
    assert [(plan.outline.weeks[0].phase, plan.outline.weeks[0].kind) for plan in plans] == [
        ("base", "build"),
        ("base", "build"),
        ("base", "recovery"),
        ("build", "build"),
        ("build", "build"),
        ("build", "build"),
        ("build", "recovery"),
        ("build", "build"),
        ("build", "build"),
        ("build", "build"),
        ("taper", "taper"),
        ("taper", "taper"),
    ]
    asked = [benchmark_asked(plan.inputs, plan.outline) for plan in plans]
    assert [one is not None for one in asked] == [
        plan.outline.weeks[0].kind == "recovery" for plan in plans
    ]
    assert [one for one in asked if one is not None] == [ASKED, ASKED]
    # Each recovery week holds the ride on its Sunday, from her window's start at 07:00;
    # no other week holds one.
    assert [rides_of(plan) for plan in plans] == [
        [(date(2027, 1, 24), time(7, 0))]
        if at == 2
        else [(date(2027, 2, 21), time(7, 0))]
        if at == 6
        else []
        for at in range(12)
    ]
    assert not any(benchmark_left_out(plan) for plan in plans)


def test_the_ride_is_on_the_series_ftp_and_the_weeks_other_rides_on_her_own() -> None:
    # Her second recovery week, the seventh of the twelve.
    week = twelve_weeks()[6].built.week
    [ride] = benchmarks.rides(week.sessions)

    # 50% to 60%, 70% and 45% to 55% of 230 W.
    assert ride.steps == (
        PlannedStep("warmup", 600, "ftp", (0.50, 0.60), None, (115, 138)),
        PlannedStep("work", 3_600, "ftp", (0.70, 0.70), None, (161, 161)),
        PlannedStep("cooldown", 300, "ftp", (0.45, 0.55), None, (104, 127)),
    )
    assert ride.snapshot == replace(reference.TRIATHLON_SNAPSHOT, ftp=230.0)
    others = [one for one in week.sessions if one is not ride]
    assert others
    assert all(one.snapshot == reference.TRIATHLON_SNAPSHOT for one in others)
    # Its day's only session, with no key session the day before, and never the long
    # ride, which stands on her Saturday.
    assert [one for one in week.sessions if one.day == ride.day] == [ride]
    assert benchmarks.held(week.sessions)
    assert [(one.day, one.sport) for one in week.sessions if one.reason == "long"] == [
        (date(2027, 2, 20), "bike")
    ]


def test_a_week_that_wishes_no_ride_is_the_plan_made_with_no_series() -> None:
    for monday in (FIRST_MONDAY, date(2027, 2, 8), date(2027, 3, 15), date(2027, 3, 22)):
        with_series = made(inputs_of(monday))
        without = made(inputs_of(monday, benchmark=None))

        assert benchmark_asked(with_series.inputs, with_series.outline) is None
        assert replace(with_series, inputs=without.inputs) == without
        assert not benchmark_left_out(with_series)


def test_a_series_changes_nothing_of_a_plan_but_the_week_built() -> None:
    with_series = made(inputs_of(FIRST_RECOVERY))
    without = made(inputs_of(FIRST_RECOVERY, benchmark=None))

    # The outline, the ceilings, the cycle's place and the phases with no week are read
    # with no benchmark: a ride in one week moves no week's target.
    assert replace(with_series, inputs=without.inputs, built=without.built) == without
    assert with_series.built != without.built
    assert benchmark_asked(without.inputs, without.outline) is None
    assert not benchmark_left_out(without)


def test_a_plan_with_no_series_holds_no_ride_in_any_week() -> None:
    assert [rides_of(plan) for plan in twelve_weeks(series=False)] == [[]] * 12


def test_the_week_of_an_event_and_the_week_after_an_a_event_ask_none() -> None:
    # A C event on the Saturday of her first recovery week: the week holds an event's
    # day.
    c_event = (EventDay(day=date(2027, 1, 23), priority="C"),)
    windows = dict(inputs_of(FIRST_RECOVERY).windows)
    windows[date(2027, 1, 23)] = ()
    with_event = made(inputs_of(FIRST_RECOVERY, events=c_event, windows=windows))
    assert benchmark_asked(with_event.inputs, with_event.outline) is None
    assert rides_of(with_event) == []
    assert not benchmark_left_out(with_event)

    # An A event already run on the Sunday before it: the week comes after an A event.
    a_event = (EventDay(day=FIRST_RECOVERY - timedelta(days=1), priority="A"),)
    after = made(inputs_of(FIRST_RECOVERY, events=a_event))
    assert after.outline.weeks[0].kind == "recovery"
    assert benchmark_asked(after.inputs, after.outline) is None
    assert rides_of(after) == []


# --- a ride left out -----------------------------------------------------------------------


def test_a_small_recovery_week_is_planned_without_the_ride_and_says_so() -> None:
    # A reference load of 150: the recovery week aims at 97.5, under its key ride's
    # 71.1 and the benchmark ride's 57.2 together.
    with_series = made(inputs_of(SECOND_RECOVERY, reference_load=150.0))
    without = made(inputs_of(SECOND_RECOVERY, benchmark=None, reference_load=150.0))

    assert benchmark_asked(with_series.inputs, with_series.outline) == ASKED
    assert rides_of(with_series) == []
    assert benchmark_left_out(with_series)
    # The plan of the same inputs with no series, field for field.
    assert replace(with_series, inputs=without.inputs) == without
    assert [(one.template_id, one.key) for one in with_series.built.week.sessions] == [
        ("bike_short_intervals", True)
    ]
    assert benchmarks.LEFT_OUT.endswith("planned without it.")


def test_the_same_athletes_other_recovery_week_holds_it() -> None:
    # Her first recovery week, the third of the twelve made one after the other: its key
    # session is a swim of 39.3, and with the ride's 57.2 it is within the same target of
    # 97.5.
    plan = twelve_weeks(reference_load=150.0)[2]

    assert plan.outline.weeks[0].target_load == pytest.approx(97.5)
    assert rides_of(plan) == [(date(2027, 1, 24), time(7, 0))]
    assert not benchmark_left_out(plan)
    assert plan.built.load == pytest.approx(96.5, abs=0.05)
    assert not plan.built.above_target
