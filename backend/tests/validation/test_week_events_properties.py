"""Properties of the week's checks with events (step 15 of stage 3), over made-up weeks.

The examples come from `tests.strategies`; every number and day in them is
made up. The cases worked out by hand are in `test_week_events.py`.

A week with no event, or with events far from it, must be checked exactly as
before events: the oracles below are W-KEYS and W-HARDROW as they stood before
the step, written out again so the test does not take them from the code it
tests.
"""

from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import timedelta
from typing import get_args

from hypothesis import given
from hypothesis import strategies as st

from app.methodology.primitives import MaxHardDaysInRow
from app.methodology.schema import Methodology, Sport
from app.planner.events import after_an_a_event, keys_given_up, light_days
from app.planner.model import PlannedSession, PlannedWeek
from app.planner.zones import time_in_zones
from app.validation.week import WeekContext, validate_week
from tests.strategies import CheckedWeek, checked_weeks, events_far

# The checks as they were before events: (case, day, measured, bound).
Found = tuple[str, object, float | None, float | None]


def _hard(session: PlannedSession) -> bool:
    zones = time_in_zones(session.steps)
    return zones.moderate + zones.high > 0


def keys_before_events(week: PlannedWeek, phase: Methodology, planned_days: int) -> Iterator[Found]:
    """W-KEYS before events."""
    keys = [session for session in week.sessions if session.key]
    bounds = phase.key_sessions
    if planned_days == 7 and len(keys) < bounds.per_week.min:
        yield ("below_min", None, len(keys), bounds.per_week.min)
    if len(keys) > bounds.per_week.max:
        yield ("above_max", None, len(keys), bounds.per_week.max)
    sports: tuple[Sport, ...] = get_args(Sport)
    for sport in sports:
        count = sum(session.sport == sport for session in keys)
        most = bounds.per_sport_max.get(sport, 0)
        if count > most:
            yield (f"{sport}_above_max", None, count, most)


def hard_days_before_events(
    week: PlannedWeek, phase: Methodology, before: Sequence[PlannedSession]
) -> Iterator[Found]:
    """W-HARDROW before events."""
    rule = phase.constraint(MaxHardDaysInRow)
    if rule is None:
        return
    hard = {session.day for session in (*before, *week.sessions) if _hard(session)}
    one_day = timedelta(days=1)
    for first in sorted(hard):
        if first - one_day in hard:
            continue
        run = [first]
        while run[-1] + one_day in hard:
            run.append(run[-1] + one_day)
        beyond = [
            day for day in run[rule.value :] if week.week.first_day <= day <= week.week.last_day
        ]
        if beyond:
            yield ("too_many_in_row", beyond[0], len(run), rule.value)


def found(checked: CheckedWeek, invariant: str) -> list[Found]:
    return sorted(
        (
            (one.case, one.where.day, one.measured, one.bound)
            for one in validate_week(checked.week, checked.context)
            if one.invariant == invariant
        ),
        key=repr,
    )


def without_the_field(context: WeekContext) -> WeekContext:
    """The same context made without naming the events."""
    return WeekContext(
        methodology=context.methodology,
        windows=context.windows,
        limits=context.limits,
        fitness_before=context.fitness_before,
        before=context.before,
        planned_days=context.planned_days,
    )


@given(checked_weeks(bricks=True))
def test_with_no_events_the_answer_is_the_answer_before_events(checked: CheckedWeek) -> None:
    context = replace(checked.context, events=())
    week = checked.week
    phase = context.methodology.phase(week.phase)
    before = [one for one in context.before if one.day < week.week.first_day]
    checked = CheckedWeek(week, context)

    assert validate_week(week, context) == validate_week(week, without_the_field(context))
    assert found(checked, "W-KEYS") == sorted(
        keys_before_events(week, phase, context.planned_days), key=repr
    )
    assert found(checked, "W-HARDROW") == sorted(
        hard_days_before_events(week, phase, before), key=repr
    )
    assert found(checked, "W-EVENT") == []


@given(checked_weeks(bricks=True), st.data())
def test_events_far_from_the_week_change_nothing(checked: CheckedWeek, data: st.DataObject) -> None:
    far = data.draw(events_far(checked.week.week))
    context = replace(checked.context, events=())

    assert validate_week(checked.week, replace(context, events=far)) == validate_week(
        checked.week, context
    )


@given(checked_weeks(bricks=True, events=True))
def test_the_checks_never_raise_on_weeks_and_events_the_constructors_accepted(
    checked: CheckedWeek,
) -> None:
    validate_week(checked.week, checked.context)


@given(checked_weeks(bricks=True, events=True))
def test_every_violation_of_w_event_names_a_session_of_the_week_on_a_lighter_day(
    checked: CheckedWeek,
) -> None:
    # Or, for `key_after_a_event` (step 17 of stage 3), a key session of a week that
    # comes after an A event, whatever its day.
    lighter = light_days(checked.context.events)
    after = after_an_a_event(checked.context.events, checked.week.week)

    for one in validate_week(checked.week, checked.context):
        if one.invariant != "W-EVENT":
            continue
        at = [
            session
            for session in checked.week.sessions
            if session.day == one.where.day and session.start == one.where.start
        ]
        assert at
        if one.case == "key_after_a_event":
            assert after
            assert any(session.key for session in at)
        else:
            assert one.where.day in lighter


@given(checked_weeks(bricks=True, events=True))
def test_the_overall_count_of_key_sessions_holds_the_b_and_c_events_of_the_week(
    checked: CheckedWeek,
) -> None:
    keys = sum(one.key for one in checked.week.sessions)
    given_up = keys_given_up(checked.context.events, checked.week.week.days)

    for one in validate_week(checked.week, checked.context):
        if one.invariant == "W-KEYS" and one.case in ("below_min", "above_max"):
            assert one.measured == keys + given_up
