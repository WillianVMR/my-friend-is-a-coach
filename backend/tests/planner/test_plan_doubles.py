"""The plan reads the athlete's double threshold days (double-threshold days, stage 3,
piece 4b): `PlanInputs.doubles`, the weeks it asks them of (`app.planner.doubles.wished`),
the copy of its inputs (`parameters`, `doubles_planned`, `same_inputs`) and the days a
week was wished and does not hold (`doubles_left_out`).

The made-up cyclist of the reference plans (`tests.planner.reference`), his FTP of 250 W,
LTHR of 160 bpm, limits, preferences and event, but for his weekly template, which has
a second window on Tuesday and Thursday so that a day can hold two sessions: Tuesday
and Thursday 06:00 to 07:30 and 17:30 to 19:00, Wednesday and Friday 06:00 to 07:30,
Saturday 08:00 to 12:00, Sunday 08:00 to 11:00, Monday none. He is planned with the
shipped Norwegian file with a `double_days` block laid on (2 a week, 6 hours apart,
`double_days_laid`), and no levels. Every number is made up.
"""

import json
from dataclasses import replace
from datetime import date, time, timedelta
from typing import Any

import pytest

from app.athlete.availability import WEEKDAYS, Weekday, Window
from app.athlete.week import week_of
from app.methodology.loader import LoadedMethodology
from app.planner.doubles import double_days
from app.planner.plan import Before, Event, MadePlan, PlanInputs, make_plan
from app.planner.stored import doubles_left_out, doubles_planned, parameters, same_inputs
from tests.planner import reference
from tests.strategies import double_days_laid, shown_norwegian

LAID = double_days_laid(shown_norwegian(), 2, 6)
EVENT = Event(name="A made-up race", day=reference.EVENT_DAY)


def _window(start: time, end: time) -> Window:
    return Window(start=start, end=end, sports=None)


TWICE = (_window(time(6, 0), time(7, 30)), _window(time(17, 30), time(19, 0)))
TEMPLATE: dict[Weekday, tuple[Window, ...]] = {
    "mon": (),
    "tue": TWICE,
    "wed": (_window(time(6, 0), time(7, 30)),),
    "thu": TWICE,
    "fri": (_window(time(6, 0), time(7, 30)),),
    "sat": (_window(time(8, 0), time(12, 0)),),
    "sun": (_window(time(8, 0), time(11, 0)),),
}

# Monday 4 January 2027, the first of the twelve weeks to the event on Sunday 28 March.
FIRST_MONDAY = reference.FIRST_MONDAY


def inputs_of(
    monday: date,
    *,
    doubles: tuple[Weekday, ...] = ("tue", "thu"),
    before: Before | None = None,
    methodology: LoadedMethodology = LAID,
) -> PlanInputs:
    """The cyclist's inputs for the week from `monday`: the template's windows on each
    day, none on the event's day, a reference load of 350 and a fitness of 50 every week."""
    week = week_of(monday)
    return PlanInputs(
        today=monday - timedelta(days=2),
        week=week,
        methodology=methodology,
        event=EVENT,
        template=TEMPLATE,
        windows={
            day: () if day == reference.EVENT_DAY else TEMPLATE[WEEKDAYS[at]]
            for at, day in enumerate(week.days)
        },
        limits=reference.LIMITS,
        preferences=reference.PREFERENCES,
        snapshot=reference.SNAPSHOT,
        levels={},
        reference_load=350.0,
        fitness=50.0,
        series_last_day=None,
        before=before,
        doubles=doubles,
    )


def made(inputs: PlanInputs) -> MadePlan:
    answer = make_plan(inputs)
    assert isinstance(answer, MadePlan), answer
    return answer


def twelve_weeks(doubles: tuple[Weekday, ...]) -> list[MadePlan]:
    """The twelve weeks to the event, each a plan made from the inputs of its week with the
    sessions of the week made just before, as Generate makes them one at a time."""
    found: list[MadePlan] = []
    before: Before | None = None
    for at in range(12):
        plan = made(inputs_of(FIRST_MONDAY + timedelta(weeks=at), doubles=doubles, before=before))
        found.append(plan)
        before = Before(plan=f"made-up plan {at}", position=None, sessions=plan.built.week.sessions)
    return found


def held(plan: MadePlan) -> list[date]:
    """The double days of the plan's first week, by `double_days` on its phase."""
    first = plan.outline.weeks[0]
    return sorted(double_days(plan.built.week.sessions, LAID.phase(first.phase)))


# --- PlanInputs ------------------------------------------------------------------------------


def test_the_plans_double_days_are_none_by_default() -> None:
    inputs = replace(inputs_of(FIRST_MONDAY), doubles=())

    assert inputs.doubles == ()
    assert PlanInputs.__dataclass_fields__["doubles"].default == ()


@pytest.mark.parametrize(
    "doubles",
    [("thu", "tue"), ("tue", "tue"), ("someday",), ("Tue",), ["tue"], "tue", None, (1,)],
    ids=["out of order", "twice", "no weekday", "capital", "a list", "text", "null", "number"],
)
def test_double_days_a_plan_cannot_read_are_refused(doubles: Any) -> None:
    with pytest.raises(ValueError, match="double days are weekdays in weekday order, each once"):
        inputs_of(FIRST_MONDAY, doubles=doubles)


# --- the weeks the plan asks for double days -----------------------------------------------


def test_a_plan_of_twelve_weeks_holds_double_days_in_its_build_weeks_only() -> None:
    plans = twelve_weeks(("tue", "thu"))

    kinds = [plan.outline.weeks[0].kind for plan in plans]
    # The file's cycle counted back from the event, as the outline lays it: two build
    # weeks and a recovery week in the base, three build weeks and a recovery week twice
    # in the build phase, then two weeks of taper.
    assert kinds == [
        "build",
        "build",
        "recovery",
        "build",
        "build",
        "build",
        "recovery",
        "build",
        "build",
        "build",
        "taper",
        "taper",
    ]
    # A build week holds both, or Thursday's alone where two double days find no week
    # within its target (the checker's ruling of piece 6: the earliest gives way), as
    # each of these does, every week being made from a reference load of 350; no other
    # week holds one.
    for plan, kind in zip(plans, kinds, strict=True):
        tuesday, thursday = plan.inputs.week.days[1], plan.inputs.week.days[3]
        if kind == "build":
            assert held(plan) in ([tuesday, thursday], [thursday])
            assert not plan.built.above_target
        else:
            assert held(plan) == []


def test_a_recovery_or_a_taper_week_is_made_as_with_none_wished() -> None:
    # Each week not of kind build, from its own inputs, is the same plan with none
    # wished: the double days change nothing in it but the inputs that name them.
    #
    # What was found, and is not forced here: over the twelve weeks in a row, the three
    # recovery and taper weeks with double days wished are not the weeks of the plan
    # with none wished, because each comes after a build week that held double days, and
    # the week before is read by the builder (the spacing, the cycle of key templates).
    # Given the same week before, they are equal, which is what this test holds.
    for plan in twelve_weeks(("tue", "thu")):
        if plan.outline.weeks[0].kind == "build":
            continue
        none = made(replace(plan.inputs, doubles=()))
        assert replace(plan, inputs=none.inputs) == none


def test_the_ceilings_do_not_read_the_double_days() -> None:
    with_them = made(inputs_of(FIRST_MONDAY))
    without = made(inputs_of(FIRST_MONDAY, doubles=()))

    assert with_them.ceilings == without.ceilings
    # The first week is a build week, and the double days make it another week: its
    # target is too small for two within it, so it holds Thursday's alone (the
    # checker's ruling of piece 6).
    assert held(with_them) == [date(2027, 1, 7)]
    assert held(without) == []


# --- the copy of the inputs ---------------------------------------------------------------


def through_json(value: Any) -> Any:
    return json.loads(json.dumps(value))


def test_a_plan_with_no_double_day_writes_none_in_its_copy() -> None:
    copy = parameters(made(inputs_of(FIRST_MONDAY, doubles=())))

    assert copy["preferences"] == {
        "long_ride_day": "sat",
        "rest_day": "mon",
        "easy_rides": "outdoor",
    }
    assert doubles_planned(copy) == ()
    assert copy["version"] == 1


def test_a_plan_with_double_days_writes_them_in_its_copy_and_reads_them_back() -> None:
    copy = parameters(made(inputs_of(FIRST_MONDAY, doubles=("tue", "thu"))))

    assert copy["preferences"] == {
        "long_ride_day": "sat",
        "rest_day": "mon",
        "easy_rides": "outdoor",
        "doubles": ["tue", "thu"],
    }
    assert copy["version"] == 1
    assert through_json(copy) == copy
    assert doubles_planned(through_json(copy)) == ("tue", "thu")


def test_plans_that_differ_by_their_double_days_are_not_the_same() -> None:
    with_them = parameters(made(inputs_of(FIRST_MONDAY, doubles=("tue", "thu"))))
    without = parameters(made(inputs_of(FIRST_MONDAY, doubles=())))
    one_day = through_json(with_them)
    one_day["preferences"]["doubles"] = ["tue"]
    taken_out = through_json(with_them)
    del taken_out["preferences"]["doubles"]

    assert not same_inputs(with_them, without)
    assert not same_inputs(without, with_them)
    assert not same_inputs(with_them, one_day)
    # Only the double days told the two copies apart.
    assert same_inputs(taken_out, without)
    assert same_inputs(with_them, through_json(with_them))


def test_a_copy_without_preferences_read_no_double_day() -> None:
    assert doubles_planned({"today": "2027-01-02"}) == ()
    assert doubles_planned({"preferences": {"rest_day": "mon"}}) == ()


@pytest.mark.parametrize(
    "stored",
    [[], "tue", None, ["someday"], [1], ["thu", "tue"], ["tue", "tue"], [["tue"]]],
    ids=["none", "text", "null", "no weekday", "number", "out of order", "twice", "a pair"],
)
def test_double_days_stored_in_another_shape_are_refused(stored: Any) -> None:
    with pytest.raises(ValueError, match="a plan's double days"):
        doubles_planned({"preferences": {"doubles": stored}})


# --- the double days a week was wished and does not hold ------------------------------------


def test_a_week_that_holds_one_of_two_wished_days_names_the_other() -> None:
    # Wednesday has one window: no pair of sessions fits it, and the week holds Tuesday's
    # double day alone.
    plan = made(inputs_of(FIRST_MONDAY, doubles=("tue", "wed")))
    first = plan.outline.weeks[0]
    copy = parameters(plan)

    assert held(plan) == [date(2027, 1, 5)]
    assert doubles_left_out(
        copy, first.kind, plan.built.week.sessions, LAID.phase(first.phase)
    ) == ("wed",)


def test_a_week_that_holds_every_wished_day_names_none() -> None:
    # Thursday alone wished: the first week holds it.
    plan = made(inputs_of(FIRST_MONDAY, doubles=("thu",)))
    first = plan.outline.weeks[0]
    assert held(plan) == [date(2027, 1, 7)]

    assert (
        doubles_left_out(
            parameters(plan), first.kind, plan.built.week.sessions, LAID.phase(first.phase)
        )
        == ()
    )


def test_a_copy_with_no_double_day_or_a_week_not_of_build_names_none() -> None:
    plan = made(inputs_of(FIRST_MONDAY, doubles=()))
    phase = LAID.phase(plan.outline.weeks[0].phase)
    wished_copy = parameters(made(inputs_of(FIRST_MONDAY, doubles=("tue", "wed"))))

    assert doubles_left_out(parameters(plan), "build", plan.built.week.sessions, phase) == ()
    # The same copy that names Wednesday in a build week names nothing in a recovery or
    # a taper week, which wishes none.
    assert doubles_left_out(wished_copy, "recovery", plan.built.week.sessions, phase) == ()
    assert doubles_left_out(wished_copy, "taper", plan.built.week.sessions, phase) == ()
