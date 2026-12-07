"""Properties of the week builder (spec 10.2, 10.3, 11.1, 11.2), over made-up inputs.

The examples come from `tests.strategies.week_inputs`; every number in them is
made up. The cases worked out by hand are in `test_week.py`,
`test_week_counts.py` and `test_week_refusals.py`: these hold for every input
the constructors accept. Each states what an answer must be, from the inputs
and the methodology, and never works the answer out again.

The builder's docstrings promise an equal answer for equal inputs, not for the
windows of a day or the week before given in another order, so the order is not
varied here.
"""

import math
import re
from dataclasses import replace
from datetime import date, time, timedelta

from hypothesis import given
from hypothesis import strategies as st

from app.athlete.availability import Window
from app.methodology.schema import Sport
from app.planner.week import SENTENCES, BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.violation import INVARIANTS
from app.validation.week import WeekContext, validate_week
from tests.strategies import week_inputs, windows_of_a_day

# What `limited_by` may say (spec 10.2 item 5).
LIMITED_BY = {"target", "hours", "windows", "distribution", "ramp"}

# How far a load may be past its target and still be on it: one comparison of
# floats, as the checks allow (spec 11.1).
ON_THE_TARGET = 1e-9

# Easy rides are planned in steps of five minutes.
FIVE_MINUTES = 5 * 60

TABLE = [one.id for one in INVARIANTS]


def planned(inputs: WeekInputs) -> list[date]:
    """The week's planned days: its first `planned_days` from the Monday."""
    return inputs.week.week.days[: inputs.week.planned_days]


def context_of(inputs: WeekInputs) -> WeekContext:
    """What the builder judges a week in: the windows of its planned days only."""
    return WeekContext(
        methodology=inputs.methodology,
        windows={day: tuple(inputs.windows.get(day, ())) for day in planned(inputs)},
        limits=inputs.limits,
        fitness_before=inputs.fitness_before,
        before=inputs.before,
        planned_days=inputs.week.planned_days,
    )


def seconds(moment: time) -> int:
    return moment.hour * 3_600 + moment.minute * 60 + moment.second


@given(week_inputs())
def test_the_answer_is_a_week_or_a_refusal_and_never_an_exception(inputs: WeekInputs) -> None:
    assert isinstance(build_week(inputs), BuiltWeek | Refusal)


# Every set of sports a week may be planned for, the bike alone first: a failing
# example shrinks towards it.
EVERY_SET_OF_SPORTS = [
    ("bike",),
    ("bike", "run"),
    ("bike", "swim"),
    ("bike", "run", "swim"),
    ("run",),
    ("swim",),
    ("run", "swim"),
]


@given(week_inputs(), st.sampled_from(EVERY_SET_OF_SPORTS))
def test_the_answer_is_a_week_or_a_refusal_whatever_the_sports(
    inputs: WeekInputs, sports: tuple[Sport, ...]
) -> None:
    # The snapshot of `week_inputs` holds a threshold pace and a CSS, so weeks
    # of the run and the swim get past their thresholds.
    assert isinstance(build_week(replace(inputs, sports=sports)), BuiltWeek | Refusal)


@given(week_inputs())
def test_a_built_week_passes_the_checks(inputs: WeekInputs) -> None:
    answer = build_week(inputs)

    if isinstance(answer, BuiltWeek):
        assert validate_week(answer.week, context_of(inputs)) == []


@given(week_inputs())
def test_every_session_starts_a_window_of_a_planned_day_that_holds_it_alone(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    taken: set[tuple[date, Window]] = set()

    for one in answer.week.sessions:
        assert one.day in planned(inputs)
        # The windows of a day never overlap, so at most one starts when it starts.
        holding = [
            window
            for window in inputs.windows.get(one.day, ())
            if (window.sports is None or one.sport in window.sports)
            and seconds(window.start) == one.start_seconds
            and one.end_seconds <= seconds(window.end)
        ]
        assert len(holding) == 1
        assert (one.day, holding[0]) not in taken
        taken.add((one.day, holding[0]))


@given(week_inputs())
def test_equal_inputs_give_an_equal_answer(inputs: WeekInputs) -> None:
    # An equal copy, built of new containers.
    copy = replace(
        inputs,
        windows={day: tuple(windows) for day, windows in inputs.windows.items()},
        levels=dict(inputs.levels),
        before=tuple(inputs.before),
    )

    assert build_week(inputs) == build_week(inputs) == build_week(copy)


@given(week_inputs())
def test_a_week_is_within_its_target_unless_marked_above_it(inputs: WeekInputs) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    target = inputs.week.target_load

    if answer.above_target:
        assert answer.load > target
    else:
        assert answer.load <= target + ON_THE_TARGET


@given(week_inputs())
def test_what_a_built_week_says_of_itself_is_true(inputs: WeekInputs) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    sessions = answer.week.sessions
    phase = inputs.methodology.phase(inputs.week.phase)
    key_ids = {one.id for one in phase.key_sessions.templates}
    fill_ids = {one.id for one in phase.fill_sessions.templates}
    easy = [one for one in sessions if not one.key]

    assert math.isclose(answer.load, math.fsum(one.load for one in sessions), abs_tol=1e-9)
    assert list(sessions) == sorted(sessions, key=lambda one: (one.day, one.start_seconds))
    for one in sessions:
        assert (one.reason == "key") is one.key
        assert one.template_id in (key_ids if one.key else fill_ids)
    longs = [one for one in sessions if one.reason == "long"]
    assert len(longs) <= 1
    assert not longs or len(easy) >= 2
    for one in easy:
        assert one.seconds % FIVE_MINUTES == 0
    assert answer.limited_by in LIMITED_BY


@given(week_inputs())
def test_the_key_sessions_are_as_many_as_the_phase_allows(inputs: WeekInputs) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    bounds = inputs.methodology.phase(inputs.week.phase).key_sessions
    keys = sum(one.key for one in answer.week.sessions)

    assert keys <= bounds.per_week.max
    assert keys <= bounds.per_sport_max.get("bike", 0)
    if inputs.week.planned_days == 7:
        assert keys >= bounds.per_week.min


@given(week_inputs())
def test_a_refusal_says_its_cases_sentence_and_names_what_broke(inputs: WeekInputs) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, Refusal):
        return

    assert answer.sentence == SENTENCES[answer.case]
    assert not re.search(r"\d", answer.sentence)
    if answer.case != "no_week_passes":
        assert answer.broken == ()
    else:
        assert answer.broken
        assert set(answer.broken) <= set(TABLE)
        assert list(answer.broken) == sorted(set(answer.broken), key=TABLE.index)


@given(week_inputs(), st.data())
def test_the_windows_of_days_not_planned_change_nothing(
    inputs: WeekInputs, data: st.DataObject
) -> None:
    week = inputs.week.week
    # The days of the week after its planned ones, and a day either side of it.
    unplanned = [
        week.first_day - timedelta(days=1),
        *week.days[inputs.week.planned_days :],
        week.last_day + timedelta(days=1),
    ]
    windows = {day: windows for day, windows in inputs.windows.items() if day in planned(inputs)}
    for day in unplanned:
        windows[day] = tuple(data.draw(windows_of_a_day()))

    assert build_week(replace(inputs, windows=windows)) == build_week(inputs)


@given(week_inputs())
def test_without_an_ftp_the_answer_is_no_ftp(inputs: WeekInputs) -> None:
    no_ftp = replace(inputs, snapshot=replace(inputs.snapshot, ftp=None))

    assert build_week(no_ftp) == Refusal("no_ftp", SENTENCES["no_ftp"], ())
