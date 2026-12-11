"""The week builder on the shipped Norwegian file (spec 9.5, 10.2, 11.1), over made-up inputs.

The drawn inputs are `week_inputs` and `sports_week_inputs` as they are, with the
methodology put in place afterwards, so every example is drawn as before. They draw
no run's LTHR, so a run's heart rate ceiling has no beats there; drawn with
`hr_ceiling=True`, the snapshot holds the run's LTHR too, and the ceiling has its beats.
Either way the week passes every check or is refused, a built week holds at most one
high key session, and every work step of a session of the file's four threshold rides
and runs carries its heart rate ceiling, 5 beats below the LTHR of its sport, and no
other step one.

The made-up cyclist's and triathlete's plans on this file are
`tests.planner.reference`'s `NORWEGIAN_CYCLIST` and `NORWEGIAN_TRIATHLETE`, whose
weeks are also their reference weeks (`test_reference_norwegian_weeks.py`,
`test_reference_norwegian_triathlon_weeks.py`). On their 12 weeks each this file
holds what the athlete accepted with the file's numbers on 2026-12-08: the share of
high and threshold sessions, the 44 hours between key sessions, the ceilings, and
the counts of weeks with three, two and one key sessions that the measurement gave.
"""

from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta
from itertools import pairwise

from hypothesis import given

from app.planner.model import PlannedHrCeiling, PlannedSession, flat_steps
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import validate_week
from tests.planner.reference import (
    NORWEGIAN_CYCLIST,
    NORWEGIAN_TRIATHLETE,
    Athlete,
    context_of,
    plan,
)
from tests.planner.templates import template_of
from tests.strategies import shown_norwegian, sports_week_inputs, week_inputs

# The file's key templates with a heart rate ceiling, each 5 beats below the LTHR of
# its sport (`norwegian.yaml`, `hr_ceiling: {below_lthr: 5}`).
CEILING_BELOW = 5
CEILING_TEMPLATES = {
    "bike_threshold_8min",
    "bike_threshold_12min",
    "run_threshold_6min",
    "run_threshold_3min",
}


def _passes_or_refuses(inputs: WeekInputs) -> None:
    answer = build_week(inputs)

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, BuiltWeek):
        assert validate_week(answer.week, context_of(inputs)) == []


@given(week_inputs())
def test_a_week_of_the_bike_on_norwegian_passes_every_check_or_is_refused(
    inputs: WeekInputs,
) -> None:
    _passes_or_refuses(replace(inputs, methodology=shown_norwegian()))


@given(sports_week_inputs())
def test_a_week_of_any_sports_on_norwegian_passes_every_check_or_is_refused(
    inputs: WeekInputs,
) -> None:
    _passes_or_refuses(replace(inputs, methodology=shown_norwegian()))


@given(sports_week_inputs(hr_ceiling=True))
def test_a_week_of_any_sports_on_norwegian_with_the_runs_lthr_passes_or_is_refused(
    inputs: WeekInputs,
) -> None:
    # The drawn ceilinged methodology gives way to the shipped file; the snapshot keeps
    # the run's LTHR the draw put in it.
    assert inputs.snapshot.run_lthr is not None
    _passes_or_refuses(replace(inputs, methodology=shown_norwegian()))


# --- what a built week holds on the file ----------------------------------------------


def _category(template_id: str) -> str:
    templates = shown_norwegian().methodology.key_sessions.templates
    return next(one.category for one in templates if one.id == template_id)


def _highs(sessions: tuple[PlannedSession, ...]) -> int:
    return sum(one.key and _category(template_of(one)) == "high" for one in sessions)


def _expected_ceiling(one: PlannedSession) -> PlannedHrCeiling | None:
    """The ceiling a work step of the session carries, worked out by hand: none off the
    four templates, else 5 below the LTHR of its sport, the bike's for a ride and the
    run's for a run, every LTHR a whole number; no beats without that LTHR."""
    if one.template_id not in CEILING_TEMPLATES:
        return None
    lthr = one.snapshot.lthr if one.sport == "bike" else one.snapshot.run_lthr
    beats = None if lthr is None else int(lthr) - CEILING_BELOW
    return PlannedHrCeiling(below_lthr=CEILING_BELOW, beats=beats)


def _ceilings_hold(sessions: tuple[PlannedSession, ...]) -> None:
    for one in sessions:
        expected = _expected_ceiling(one)
        for step in flat_steps(one.steps):
            if step.kind == "work":
                assert step.hr_ceiling == expected, (one.template_id, step)
            else:
                assert step.hr_ceiling is None, (one.template_id, step)


@given(sports_week_inputs(hr_ceiling=True))
def test_a_built_week_on_norwegian_holds_one_high_session_at_most_and_its_ceilings(
    inputs: WeekInputs,
) -> None:
    # The drawn ceilinged methodology gives way to the shipped file; the snapshot keeps
    # the run's LTHR the draw put in it.
    on_the_file = replace(inputs, methodology=shown_norwegian())
    answer = build_week(on_the_file)

    if isinstance(answer, BuiltWeek):
        assert validate_week(answer.week, context_of(on_the_file)) == []
        assert _highs(answer.week.sessions) <= 1
        _ceilings_hold(answer.week.sessions)


# --- the made-up cyclist's and triathlete's 12 weeks ------------------------------------


def _weeks(athlete: Athlete) -> list[tuple[PlannedSession, ...]]:
    weeks = []
    for one in plan(athlete):
        assert isinstance(one.answer, BuiltWeek), one.answer
        weeks.append(one.answer.week.sessions)
    return weeks


ATHLETES = (NORWEGIAN_CYCLIST, NORWEGIAN_TRIATHLETE)


def test_no_week_holds_two_high_sessions_and_each_with_a_key_session_holds_a_threshold() -> None:
    for athlete in ATHLETES:
        weeks = _weeks(athlete)
        assert len(weeks) == 12
        for sessions in weeks:
            categories = [_category(template_of(one)) for one in sessions if one.key]
            assert categories.count("high") <= 1, (athlete.name, categories)
            if categories:
                assert "moderate" in categories, (athlete.name, categories)


def test_a_week_of_three_key_sessions_holds_two_threshold_sessions_and_one_high() -> None:
    for athlete in ATHLETES:
        for sessions in _weeks(athlete):
            categories = sorted(_category(template_of(one)) for one in sessions if one.key)
            if len(categories) == 3:
                assert categories == ["high", "moderate", "moderate"], athlete.name


def test_the_triathletes_week_of_three_key_sessions_holds_one_of_each_sport() -> None:
    threes = [
        sorted(one.sport for one in sessions if one.key)
        for sessions in _weeks(NORWEGIAN_TRIATHLETE)
        if sum(one.key for one in sessions) == 3
    ]
    assert threes
    assert all(sports == ["bike", "run", "swim"] for sports in threes)


def test_key_sessions_start_44_hours_apart_at_least_and_never_on_two_days_in_a_row() -> None:
    # Across the whole plan, so the last key session of a week and the first of the next
    # are held to it too.
    for athlete in ATHLETES:
        keys = sorted(
            (one for sessions in _weeks(athlete) for one in sessions if one.key),
            key=lambda one: (one.day, one.start),
        )
        for earlier, later in pairwise(keys):
            apart = datetime.combine(later.day, later.start) - datetime.combine(
                earlier.day, earlier.start
            )
            assert apart >= timedelta(hours=44), (athlete.name, earlier.day, later.day)
            assert (later.day - earlier.day).days >= 2, (athlete.name, earlier.day, later.day)


def test_the_work_steps_of_the_threshold_rides_and_runs_carry_the_ceiling_and_no_other_step() -> (
    None
):
    # 160 - 5 = 155 bpm on a ride's work step (the bike's LTHR of both athletes),
    # 170 - 5 = 165 on the triathlete's run's (her run's LTHR); the swims and the high
    # templates none.
    seen: Counter[tuple[str, int | None]] = Counter()
    for athlete in ATHLETES:
        for sessions in _weeks(athlete):
            for one in sessions:
                for step in flat_steps(one.steps):
                    if one.template_id in CEILING_TEMPLATES and step.kind == "work":
                        beats = 155 if one.sport == "bike" else 165
                        assert step.hr_ceiling == PlannedHrCeiling(below_lthr=5, beats=beats)
                        seen[(one.sport, beats)] += 1
                    else:
                        assert step.hr_ceiling is None, (one.template_id, step)
    assert set(seen) == {("bike", 155), ("run", 165)}


def _counts(athlete: Athlete) -> tuple[int, int, int]:
    """How many weeks hold three, two and one key sessions."""
    by_count = Counter(sum(one.key for one in sessions) for sessions in _weeks(athlete))
    return by_count[3], by_count[2], by_count[1]


def test_the_weeks_of_three_two_and_one_key_sessions_are_those_the_measurement_gave() -> None:
    # The measurement of 2026-12-08 on the file the athlete accepted, made before the
    # heart rate ceiling existed, which changes no session's time or load.
    assert _counts(NORWEGIAN_CYCLIST) == (8, 2, 2)
    assert _counts(NORWEGIAN_TRIATHLETE) == (11, 1, 0)
