"""The plan in memory: what its constructors refuse, and what a session adds up to.

Every number is made up.
"""

from dataclasses import replace
from datetime import UTC, date, time, timedelta
from typing import Any, get_args

import pytest

from app.athlete.week import Week, week_of
from app.planner.model import (
    REASONS,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    PlannedWeek,
    Reason,
    Snapshot,
    flat_steps,
)
from tests.planner.plans import DAY, lthr_step, repeat, session, step

MONDAY = date(2026, 11, 23)
SUNDAY = date(2026, 11, 29)
WEEK = Week(first_day=MONDAY, last_day=SUNDAY)


# --- the snapshot -----------------------------------------------------------------------------


def test_a_snapshot_may_hold_either_threshold_or_neither() -> None:
    assert Snapshot(ftp=250.0, lthr=None).lthr is None
    assert Snapshot(ftp=None, lthr=160.0).ftp is None
    assert Snapshot(ftp=None, lthr=None) == Snapshot(ftp=None, lthr=None)


@pytest.mark.parametrize("value", [0.0, -250.0, float("nan"), float("inf"), True])
def test_a_snapshot_refuses_an_ftp_that_is_not_a_positive_number(value: float) -> None:
    with pytest.raises(ValueError, match="ftp"):
        Snapshot(ftp=value, lthr=160.0)


@pytest.mark.parametrize("value", [0.0, -160.0, float("nan"), float("inf"), True])
def test_a_snapshot_refuses_an_lthr_that_is_not_a_positive_number(value: float) -> None:
    with pytest.raises(ValueError, match="lthr"):
        Snapshot(ftp=250.0, lthr=value)


# --- a step -----------------------------------------------------------------------------------


def test_a_step_at_ftp_has_no_power_equivalent_and_one_at_lthr_has_one() -> None:
    assert step().power_equivalent is None
    assert lthr_step().power_equivalent == (0.55, 0.65)


def test_a_step_refuses_a_kind_it_does_not_know() -> None:
    with pytest.raises(ValueError, match="kind"):
        step(kind="repeat")  # type: ignore[arg-type]


@pytest.mark.parametrize("seconds", [0, -60])
def test_a_step_refuses_less_than_one_second(seconds: int) -> None:
    with pytest.raises(ValueError, match="second"):
        step(seconds)


@pytest.mark.parametrize("seconds", [60.5, True])
def test_a_step_refuses_seconds_that_are_not_a_whole_number(seconds: Any) -> None:
    with pytest.raises(ValueError, match="second"):
        step(seconds)


def test_a_step_refuses_an_anchor_it_does_not_know() -> None:
    with pytest.raises(ValueError, match="anchor"):
        step(anchor="css")  # type: ignore[arg-type]


@pytest.mark.parametrize("fraction", [(0.0, 0.5), (-0.1, 0.5)])
def test_a_step_refuses_a_target_whose_low_end_is_not_above_zero(
    fraction: tuple[float, float],
) -> None:
    with pytest.raises(ValueError, match="fraction"):
        step(fraction=fraction)


def test_a_step_refuses_a_target_whose_low_end_is_above_its_high_end() -> None:
    with pytest.raises(ValueError, match="fraction"):
        step(fraction=(0.80, 0.70))


@pytest.mark.parametrize("fraction", [(0.5, float("inf")), (float("nan"), 0.5)])
def test_a_step_refuses_a_target_that_is_not_a_finite_number(
    fraction: tuple[float, float],
) -> None:
    with pytest.raises(ValueError, match="fraction"):
        step(fraction=fraction)


def test_a_step_at_lthr_refuses_to_go_without_its_power_equivalent() -> None:
    with pytest.raises(ValueError, match="power_equivalent"):
        step(anchor="lthr", fraction=(0.70, 0.80), power_equivalent=None)


def test_a_step_at_ftp_refuses_a_power_equivalent() -> None:
    with pytest.raises(ValueError, match="power_equivalent"):
        step(anchor="ftp", power_equivalent=(0.55, 0.65))


@pytest.mark.parametrize("power_equivalent", [(0.0, 0.65), (0.65, 0.55), (0.55, float("inf"))])
def test_a_step_refuses_a_power_equivalent_that_is_not_a_range(
    power_equivalent: tuple[float, float],
) -> None:
    with pytest.raises(ValueError, match="power_equivalent"):
        lthr_step(power_equivalent=power_equivalent)


def test_a_step_refuses_resolved_numbers_whose_low_end_is_above_the_high_end() -> None:
    with pytest.raises(ValueError, match="resolved"):
        step(resolved=(163, 138))


@pytest.mark.parametrize("resolved", [(137.5, 163), (138, True)])
def test_a_step_refuses_resolved_numbers_that_are_not_whole(resolved: Any) -> None:
    with pytest.raises(ValueError, match="resolved"):
        step(resolved=resolved)


# --- a repeat ---------------------------------------------------------------------------------


@pytest.mark.parametrize("count", [0, -2])
def test_a_repeat_refuses_a_count_under_one(count: int) -> None:
    with pytest.raises(ValueError, match="count"):
        repeat(count, step())


@pytest.mark.parametrize("count", [2.0, True])
def test_a_repeat_refuses_a_count_that_is_not_a_whole_number(count: Any) -> None:
    with pytest.raises(ValueError, match="count"):
        repeat(count, step())


def test_a_repeat_refuses_to_hold_no_step() -> None:
    with pytest.raises(ValueError, match="step"):
        PlannedRepeat(count=3, steps=())


def test_a_repeat_refuses_to_hold_a_repeat() -> None:
    inner = repeat(2, step())

    with pytest.raises(ValueError, match="repeat"):
        PlannedRepeat(count=3, steps=(inner,))  # type: ignore[arg-type]


# --- a session --------------------------------------------------------------------------------

WARMUP = step(600, kind="warmup")
WORK = step(240, fraction=(1.06, 1.20), resolved=(265, 300))
RECOVERY = step(180, kind="recovery")
COOLDOWN = step(600, kind="cooldown")


def test_a_repeat_is_unrolled_in_the_flat_steps_of_a_session() -> None:
    planned = session(WARMUP, repeat(3, WORK, RECOVERY), COOLDOWN)

    assert flat_steps(planned.steps) == (
        WARMUP,
        WORK,
        RECOVERY,
        WORK,
        RECOVERY,
        WORK,
        RECOVERY,
        COOLDOWN,
    )


def test_a_session_lasts_as_long_as_its_flat_steps() -> None:
    planned = session(WARMUP, repeat(4, WORK, RECOVERY), COOLDOWN)

    # 600 + 4 x (240 + 180) + 600 = 600 + 1,680 + 600 = 2,880 seconds.
    assert planned.seconds == 2_880


def test_a_session_ends_its_length_after_its_start_in_seconds_from_midnight() -> None:
    planned = session(step(3_600), start=time(6, 30, 15))

    # 6:30:15 is 6 x 3,600 + 30 x 60 + 15 = 23,415; plus 3,600 is 27,015.
    assert planned.start_seconds == 23_415
    assert planned.end_seconds == 27_015


def test_a_session_that_passes_midnight_ends_past_a_day_and_is_not_wrapped() -> None:
    planned = session(step(5_400), step(1_800), start=time(23, 0))

    # 23:00 is 82,800; plus 5,400 + 1,800 = 7,200 is 90,000, past 86,400.
    assert planned.end_seconds == 90_000


def test_a_session_refuses_to_have_no_step() -> None:
    with pytest.raises(ValueError, match="step"):
        replace(session(), steps=())


def test_a_session_refuses_something_that_is_neither_a_step_nor_a_repeat() -> None:
    with pytest.raises(ValueError, match="step"):
        replace(session(), steps=("work",))  # type: ignore[arg-type]


@pytest.mark.parametrize("load", [-0.5, float("nan"), float("inf")])
def test_a_session_refuses_a_load_that_is_not_a_number_from_zero(load: float) -> None:
    with pytest.raises(ValueError, match="load"):
        session(load=load)


def test_a_session_may_plan_a_load_of_zero() -> None:
    assert session(load=0.0).load == 0.0


@pytest.mark.parametrize("level", [-1, True])
def test_a_session_refuses_a_level_that_is_not_an_index(level: Any) -> None:
    with pytest.raises(ValueError, match="level"):
        session(level=level)


def test_a_session_refuses_an_empty_template_id() -> None:
    with pytest.raises(ValueError, match="template"):
        replace(session(), template_id=" ")


def test_a_session_refuses_a_start_with_a_time_zone() -> None:
    # The athlete's clock has no zone (spec 3.3).
    with pytest.raises(ValueError, match="start"):
        session(start=time(18, 0, tzinfo=UTC))


def test_a_session_refuses_a_start_with_a_fraction_of_a_second() -> None:
    with pytest.raises(ValueError, match="start"):
        session(start=time(18, 0, 0, 500_000))


def test_a_session_refuses_a_sport_it_does_not_know() -> None:
    with pytest.raises(ValueError, match="sport"):
        replace(session(), sport="rowing")  # type: ignore[arg-type]


def test_a_session_refuses_an_environment_it_does_not_know() -> None:
    with pytest.raises(ValueError, match="environment"):
        replace(session(), environment="any")  # type: ignore[arg-type]


def test_a_session_refuses_a_category_it_does_not_know() -> None:
    with pytest.raises(ValueError, match="category"):
        replace(session(), category="threshold")  # type: ignore[arg-type]


def test_a_session_refuses_a_key_that_is_not_true_or_false() -> None:
    with pytest.raises(ValueError, match="key"):
        replace(session(), key=1)  # type: ignore[arg-type]


# --- a session's reason -----------------------------------------------------------------------


def test_a_key_session_is_there_as_a_key_session() -> None:
    assert session(key=True).reason == "key"


def test_a_session_that_is_not_key_is_fill_unless_told_otherwise() -> None:
    assert session().reason == "fill"
    assert session(reason="long").reason == "long"


def test_a_session_refuses_a_reason_it_does_not_know() -> None:
    with pytest.raises(ValueError, match="reason"):
        replace(session(), reason="tempo")  # type: ignore[arg-type]


@pytest.mark.parametrize("reason", ["long", "fill"])
def test_a_key_session_refuses_to_be_long_or_fill(reason: Reason) -> None:
    with pytest.raises(ValueError, match="reason"):
        replace(session(key=True), reason=reason)


def test_a_session_that_is_not_key_refuses_the_reason_key() -> None:
    with pytest.raises(ValueError, match="reason"):
        replace(session(), reason="key")


def test_every_reason_has_a_sentence_without_a_number() -> None:
    assert set(REASONS) == set(get_args(Reason))
    for sentence in REASONS.values():
        assert sentence.strip()
        assert sentence.endswith(".")
        assert not any(character.isdigit() for character in sentence)


def test_the_sentences_of_the_reasons() -> None:
    assert REASONS == {
        "key": "One of the week's key sessions.",
        "long": "The week's long ride.",
        "fill": "Easy riding that brings the week to its load.",
    }


# --- a week -----------------------------------------------------------------------------------


def test_a_week_holds_sessions_on_its_own_days() -> None:
    planned = PlannedWeek(
        week=WEEK,
        phase="base",
        sessions=(session(day=MONDAY), session(day=SUNDAY)),
    )

    assert len(planned.sessions) == 2


def test_a_week_may_plan_no_session() -> None:
    assert PlannedWeek(week=WEEK, phase="taper", sessions=()).sessions == ()


@pytest.mark.parametrize("day", [MONDAY - timedelta(days=1), SUNDAY + timedelta(days=1)])
def test_a_week_refuses_a_session_on_a_day_outside_it(day: date) -> None:
    with pytest.raises(ValueError, match="day"):
        PlannedWeek(week=WEEK, phase="base", sessions=(session(day=day),))


def test_a_week_refuses_a_phase_it_does_not_know() -> None:
    with pytest.raises(ValueError, match="phase"):
        PlannedWeek(week=WEEK, phase="race", sessions=())  # type: ignore[arg-type]


def test_a_week_refuses_a_week_that_does_not_run_from_monday_to_sunday() -> None:
    tuesday = MONDAY + timedelta(days=1)

    with pytest.raises(ValueError, match="week"):
        PlannedWeek(
            week=Week(first_day=tuesday, last_day=tuesday + timedelta(days=6)),
            phase="base",
            sessions=(),
        )


def test_the_session_day_of_the_shared_examples_lies_in_the_test_week() -> None:
    assert week_of(DAY) == WEEK


def test_a_step_is_frozen() -> None:
    planned: PlannedStep = step()

    with pytest.raises(AttributeError):
        planned.seconds = 60  # type: ignore[misc]


def test_a_session_is_frozen() -> None:
    planned: PlannedSession = session()

    with pytest.raises(AttributeError):
        planned.load = 0.0  # type: ignore[misc]
