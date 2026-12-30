"""Properties of the week builder asked for the benchmark ride (spec 10.8; step B4, part
1), over made-up inputs.

The examples come from `tests.strategies.benchmark_week_inputs`, which draws a week of
one of the builder's other strategies that plans the bike (with bricks, kept sessions,
events, a focus, double days wished or a brief), makes it a recovery week and asks the
shipped ride of it, with a drawn FTP of the series, often with a target and a long
window or two so that the ride has room; every number in them is made up. The cases
worked out by hand are in `test_benchmarks_week.py`. That a week asked for no benchmark
is built byte for byte as before the step was measured on thousands of drawn weeks
against the builder before it, taken out by `git archive`; the first properties here
hold it from now on.
"""

from dataclasses import replace
from datetime import timedelta
from unittest.mock import patch

from hypothesis import given, settings

from app.athlete.availability import WEEKDAYS
from app.planner import benchmarks
from app.planner.events import event_days
from app.planner.events import light_days as lighter_days
from app.planner.model import PlannedWeek
from app.planner.schedule import finding
from app.planner.week import SENTENCES, BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import is_long, long_key_ids, validate_week
from tests.planner.test_week_brief_properties import narrowed_context
from tests.strategies import (
    benchmark_week_inputs,
    bricks_week_inputs,
    brief_week_inputs,
    doubles_week_inputs,
    focus_week_inputs,
    kept_week_inputs,
    sports_week_inputs,
)

# Three times the profile's examples for the properties of a week that holds the ride:
# about a quarter of the weeks drawn hold it, the others being built without it (no
# day, no room under the target, a key session it would cost) or refused, and each
# example builds its week twice.
EXAMPLES = 300


def without(inputs: WeekInputs) -> WeekInputs:
    return replace(inputs, benchmark=None)


# --- a week asked for no benchmark is the week of before -----------------------------------


def _never(*_: object, **__: object) -> None:
    raise AssertionError("a week asked for no benchmark reads nothing of the benchmark's try")


def _built_reading_no_benchmark(inputs: WeekInputs) -> None:
    """The week is asked for no benchmark, and is built without the benchmark's try: with
    the three functions the try alone calls made to fail, the answer is the answer."""
    assert inputs.benchmark is None
    answer = build_week(inputs)
    with (
        patch.object(benchmarks, "days_tried", _never),
        patch.object(benchmarks, "ride_of", _never),
        patch.object(benchmarks, "held", _never),
    ):
        assert build_week(inputs) == answer
    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, BuiltWeek):
        assert benchmarks.rides(answer.week.sessions) == ()


@given(sports_week_inputs())
def test_a_week_asked_for_no_benchmark_reads_nothing_of_it(inputs: WeekInputs) -> None:
    _built_reading_no_benchmark(inputs)


@given(bricks_week_inputs(events=True))
def test_a_week_with_bricks_and_events_asked_for_none_reads_nothing_of_it(
    inputs: WeekInputs,
) -> None:
    _built_reading_no_benchmark(inputs)


@given(brief_week_inputs())
def test_a_week_with_a_brief_asked_for_none_reads_nothing_of_it(inputs: WeekInputs) -> None:
    _built_reading_no_benchmark(inputs)


@given(kept_week_inputs())
def test_a_week_around_kept_sessions_asked_for_none_reads_nothing_of_it(
    inputs: WeekInputs,
) -> None:
    _built_reading_no_benchmark(inputs)


@given(doubles_week_inputs())
def test_a_week_wishing_double_days_asked_for_none_reads_nothing_of_it(
    inputs: WeekInputs,
) -> None:
    _built_reading_no_benchmark(inputs)


@given(focus_week_inputs(events=True))
def test_a_week_with_a_focus_asked_for_none_reads_nothing_of_it(inputs: WeekInputs) -> None:
    _built_reading_no_benchmark(inputs)


# --- a week asked for the ride -------------------------------------------------------------


@given(benchmark_week_inputs())
def test_asking_the_ride_never_raises_and_never_changes_a_refusal(inputs: WeekInputs) -> None:
    assert inputs.benchmark is not None
    answer = build_week(inputs)
    plain = build_week(without(inputs))

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, Refusal):
        assert answer.case in SENTENCES
        assert answer.sentence == SENTENCES[answer.case]
    # A week refused without the ride is refused the same with it, and a week built
    # without it is never refused for it.
    assert isinstance(answer, Refusal) == isinstance(plain, Refusal)
    if isinstance(plain, Refusal):
        assert answer == plain


@settings(max_examples=EXAMPLES)
@given(benchmark_week_inputs())
def test_a_week_that_does_not_hold_the_ride_is_the_week_built_without_it(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)
    if isinstance(answer, BuiltWeek) and benchmarks.rides(answer.week.sessions):
        return

    # Field for field: the sessions, the load, what limited it, whether it is above its
    # target and its warnings.
    assert answer == build_week(without(inputs))
    if isinstance(answer, BuiltWeek):
        assert benchmarks.left_out(inputs.benchmark, answer.week.sessions)


@given(benchmark_week_inputs())
def test_a_week_with_no_day_to_try_is_the_week_built_without_the_ride(
    inputs: WeekInputs,
) -> None:
    # The try is all the ride adds: with no day to try, nothing of the answer moves.
    with patch.object(benchmarks, "days_tried", lambda *_, **__: ()):
        answer = build_week(inputs)

    assert answer == build_week(without(inputs))


@settings(max_examples=EXAMPLES)
@given(benchmark_week_inputs())
def test_a_week_that_holds_the_ride_holds_it_by_every_rule(inputs: WeekInputs) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek) or not benchmarks.rides(answer.week.sessions):
        return
    plain = build_week(without(inputs))
    assert isinstance(plain, BuiltWeek)
    assert inputs.benchmark is not None
    sessions = answer.week.sessions

    # Exactly one ride of the benchmark, as the shipped file and the series' FTP make it.
    [ride] = benchmarks.rides(sessions)
    assert ride == benchmarks.ride_of(
        inputs.benchmark, inputs.snapshot, day=ride.day, start=ride.start
    )
    assert not benchmarks.left_out(inputs.benchmark, sessions)

    # Within its target: a week with the ride is never answered above it.
    assert not answer.above_target
    if inputs.week.target_load is not None:
        assert answer.load <= inputs.week.target_load + 1e-9

    # Ruling A: no fewer key sessions than the week built without it.
    assert sum(one.key for one in sessions) >= sum(one.key for one in plain.week.sessions)

    # Ruling B: its day's only session, a planned day that is not the rest day, not an
    # event's day and not a lighter day before a B event.
    assert [one for one in sessions if one.day == ride.day] == [ride]
    planned = inputs.week.week.days[: inputs.week.planned_days]
    assert ride.day in planned
    assert WEEKDAYS[ride.day.weekday()] != inputs.preferences.rest_day
    assert ride.day not in event_days(inputs.events)
    assert ride.day not in lighter_days(inputs.events)

    # Ruling C: no key session the day before, the week before's last day included.
    eve = ride.day - timedelta(days=1)
    assert not any(one.key and one.day == eve for one in (*sessions, *inputs.before))
    assert benchmarks.held(sessions, inputs.before)

    # Ruling D: not a key session, and never its sport's long session.
    assert (ride.key, ride.reason, ride.brick) == (False, "fill", None)
    phase = inputs.methodology.phase(inputs.week.phase)
    assert not is_long(ride, long_key_ids(phase))

    # Every kept session stands as it was.
    for kept in inputs.kept:
        assert kept in sessions


@settings(max_examples=EXAMPLES)
@given(benchmark_week_inputs())
def test_a_week_that_holds_the_ride_passes_every_check_with_nothing_excused(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek) or not benchmarks.rides(answer.week.sessions):
        return

    # Judged as any week is: in the windows its brief's days leave, with its events and
    # the week before. Nothing is excused for the ride; what the kept sessions break
    # alone is theirs, as in any week built around kept sessions, and a load taken as
    # typed has its W-RAMP as a warning.
    context = narrowed_context(inputs)
    alone = PlannedWeek(
        inputs.week.week,
        inputs.week.phase,
        tuple(sorted(inputs.kept, key=lambda one: (one.day, one.start_seconds))),
    )
    baseline = {finding(one) for one in validate_week(alone, context)}
    warned = {finding(one) for one in answer.warnings}
    found = {finding(one) for one in validate_week(answer.week, context)}
    assert found <= baseline | warned
    assert all(one.invariant == "W-RAMP" for one in answer.warnings)
