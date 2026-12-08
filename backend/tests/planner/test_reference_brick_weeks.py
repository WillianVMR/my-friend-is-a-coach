"""The reference weeks of the triathlete with a brick (spec 11.3): `tests.planner.reference`,
`BRICK_TRIATHLETE`.

She is the triathlete exactly as she is (`test_reference_triathlon_weeks.py`),
with one more preference: a brick of bike then run on Saturday, her long ride's
day. So her calendar, her three reference weeks' Mondays, phases and kinds are
the triathlete's.

What a brick must show is read from the plan and the file, not typed in: in a
week that holds the brick, Saturday holds exactly a ride then a run, back to
back, places 1 and 2, the run (the leg that is not the main one) lasting the
least of the outdoor easy run, rounded up to a step (`app.planner.bricks`); a
week asked for it that does not hold it names it in `left_out`.

With no brief a week is asked for its bricks every second week, and for none
in a week with no generated week before it (decided by the athlete on
2026-12-08; `app.planner.plan.week_brief`): her first week holds no brick, and
from there they alternate, so her build week (the sixth) and her event week
(the twelfth) hold it and her recovery week (the seventh) does not.
"""

import json
import math
from datetime import date, datetime, timedelta
from functools import cache

from app.athlete.bricks import BRICKS
from app.planner.bricks import left_out
from app.planner.fill import STEP
from app.planner.model import PlannedSession
from app.planner.week import BuiltWeek
from app.validation.week import validate_week
from tests.planner.reference import (
    BRICK_FIXTURE,
    BRICK_TRIATHLETE,
    TRIATHLETE,
    Planned,
    context_of,
    fixture,
    plan,
    polarized,
    reference_weeks,
)
from tests.planner.test_reference_weeks import differences

SATURDAY = 5


@cache
def weeks() -> tuple[Planned, ...]:
    return reference_weeks(BRICK_TRIATHLETE)


def built_of(planned: Planned) -> BuiltWeek:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer


def sessions_of(planned: Planned) -> tuple[PlannedSession, ...]:
    return built_of(planned).week.sessions


def _asked(planned: Planned) -> tuple[tuple[str, str], ...]:
    """The bricks the week was asked to hold: its brief's, which the plan fills for her."""
    brief = planned.inputs.brief
    assert brief is not None
    assert brief.bricks is not None
    return tuple(brief.bricks)


def _left_out(planned: Planned) -> tuple[tuple[date, str], ...]:
    inputs = planned.inputs
    brief = inputs.brief
    assert brief is not None
    assert brief.bricks is not None
    return left_out(
        brief.bricks,
        inputs.week.week,
        inputs.week.planned_days,
        inputs.preferences.rest_day,
        inputs.sports,
        sessions_of(planned),
    )


def _ends(one: PlannedSession) -> datetime:
    return datetime.combine(one.day, one.start) + timedelta(seconds=one.seconds)


def test_she_is_the_triathlete_with_a_brick_of_bike_then_run_on_saturday() -> None:
    assert BRICK_TRIATHLETE.preferences.bricks == (("sat", "bike_run"),)
    assert BRICK_TRIATHLETE.preferences.long_ride_day == "sat"
    for field in ("snapshot", "template", "limits", "levels", "sports"):
        assert getattr(BRICK_TRIATHLETE, field) == getattr(TRIATHLETE, field), field
    assert BRICK_TRIATHLETE.reference_load == TRIATHLETE.reference_load
    assert BRICK_TRIATHLETE.fitness == TRIATHLETE.fitness
    # Her preferences are the triathlete's but for the bricks.
    others = vars(BRICK_TRIATHLETE.preferences) | {"bricks": ()}
    assert others == vars(TRIATHLETE.preferences)


def test_the_three_weeks_are_the_triathletes_mondays_phases_and_kinds() -> None:
    line = [
        (one.which, one.outline_week.week.first_day, one.outline_week.phase, one.outline_week.kind)
        for one in weeks()
    ]
    assert line == [
        (one.which, one.outline_week.week.first_day, one.outline_week.phase, one.outline_week.kind)
        for one in reference_weeks(TRIATHLETE)
    ]


def test_every_week_of_the_plan_passes_the_checks_in_the_context_it_was_built_in() -> None:
    for one in plan(BRICK_TRIATHLETE):
        assert validate_week(built_of(one).week, context_of(one.inputs)) == []


def test_a_week_that_holds_the_brick_has_a_ride_then_a_run_back_to_back_on_saturday() -> None:
    # The run is the leg that is not the main one: it lasts the least of the
    # first easy run template (outdoors before the treadmill), rounded up to a step.
    held = 0
    for planned in weeks():
        saturday = [one for one in sessions_of(planned) if one.day.weekday() == SATURDAY]
        if not any(one.brick is not None for one in saturday):
            continue
        held += 1
        ordered = sorted(saturday, key=lambda one: one.start)
        assert [one.sport for one in ordered] == list(BRICKS["bike_run"])
        assert [one.brick for one in ordered] == [1, 2]
        ride, run = ordered
        assert _ends(ride) == datetime.combine(run.day, run.start)
        assert not ride.key
        assert not run.key
        assert run.reason == "fill"
        phase = polarized().phase(planned.outline_week.phase)
        easy_run = next(
            one for one in phase.fill_sessions.templates if one.id == "run_endurance_outdoor"
        )
        assert run.template_id == easy_run.id
        assert run.seconds == math.ceil(easy_run.duration.min / STEP) * STEP
        assert _left_out(planned) == ()
    # Her build and event weeks hold the brick, her recovery week does not.
    assert held == 2
    assert [(one.which, _asked(one)) for one in weeks()] == [
        ("build", (("sat", "bike_run"),)),
        ("recovery", ()),
        ("event", (("sat", "bike_run"),)),
    ]


def test_the_brick_is_asked_every_second_week_from_the_second() -> None:
    # Twelve weeks, from Monday 4 January 2027 to the event's week: the first
    # has no generated week before it, and each later one is asked for the
    # brick when the week before holds none of its legs.
    asked = [_asked(one) for one in plan(BRICK_TRIATHLETE)]
    assert len(asked) == 12
    assert asked == [() if at % 2 == 0 else (("sat", "bike_run"),) for at in range(12)]


def test_a_week_asked_for_the_brick_holds_it_or_names_it_as_left_out() -> None:
    for planned in plan(BRICK_TRIATHLETE):
        holds = any(
            one.brick is not None and one.day.weekday() == SATURDAY for one in sessions_of(planned)
        )
        missing = _left_out(planned)
        if holds or not _asked(planned):
            assert missing == ()
        else:
            saturday = planned.outline_week.week.first_day + timedelta(days=SATURDAY)
            assert missing == ((saturday, "bike_run"),)


def test_a_week_not_asked_for_the_brick_holds_no_leg() -> None:
    for planned in plan(BRICK_TRIATHLETE):
        if not _asked(planned):
            assert all(one.brick is None for one in sessions_of(planned))


def test_no_session_but_a_saturday_leg_is_a_leg() -> None:
    for planned in plan(BRICK_TRIATHLETE):
        for one in sessions_of(planned):
            if one.brick is not None:
                assert one.day.weekday() == SATURDAY


# --- the stored file ---------------------------------------------------------------------


def test_the_plan_built_anew_equals_the_stored_file() -> None:
    # The file is written by `python -m tests.planner.reference --write`; a
    # difference fails until it is written anew on purpose, with the reason
    # in the commit message (spec 11.3).
    text = BRICK_FIXTURE.read_text(encoding="utf-8")
    stored = json.loads(text)
    assert differences(stored, fixture(BRICK_TRIATHLETE)) == []
    # In the form `--write` writes: indented by two, a newline at the end.
    assert text == json.dumps(stored, indent=2) + "\n"


def test_the_stored_file_writes_brick_only_for_a_leg() -> None:
    stored = json.loads(BRICK_FIXTURE.read_text(encoding="utf-8"))
    for week, planned in zip(stored, weeks(), strict=True):
        for data, one in zip(week["sessions"], sessions_of(planned), strict=True):
            if one.brick is None:
                assert "brick" not in data
            else:
                assert data["brick"] == one.brick
