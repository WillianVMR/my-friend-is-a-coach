"""The week after an A event holds no key session (step 17 of stage 3, piece 4b): the week
builder, the brief's limits and the plan.

The athlete's answer of 2026-12-10, "No key session that week": a week that comes after an
A event (`after_an_a_event`, an A event in the seven days before its Monday), whatever its
kind, holds easy sessions only. The week builder tries only the count of none, tries no
marker goal's test, and plans no double day; a brief of the week names no key session.
The week stops where its checks stop it, short of its target if need be (the athlete,
2026-12-10, "Accept the lighter week").

The week is `tests.validation.weeks`' (Monday 23 to Sunday 29 November 2026) and the
Polarized file unless a test says otherwise; the A event is on the Sunday before, 22
November. Every day is made up.
"""

from dataclasses import replace
from datetime import time, timedelta

import pytest

from app.planner import focus, sessions, stored
from app.planner.brief import (
    BriefLimits,
    KeyChoice,
    WeekBrief,
    check,
    keys_least,
    keys_most,
    limits_of,
)
from app.planner.events import after_an_a_event
from app.planner.model import EventDay
from app.planner.plan import brief_reading
from app.planner.week import BuiltWeek, Refusal, build_week, weeks_by_count
from app.validation.week import validate_week
from tests.planner.templates import template_of
from tests.planner.test_plan import BUILD_MONDAY, made
from tests.planner.test_plan_focus import FTP_TEST, ftp_goal, with_goal
from tests.planner.test_week_focus import EVERY_DAY, WISHES, a_test_week, held_tests, norwegian
from tests.planner.week_inputs import SHORT, built, context_of, inputs
from tests.validation.weeks import BEFORE, PACES, WEDNESDAY, WEEK

A_LAST_SUNDAY = (EventDay(day=BEFORE[6], priority="A"),)


def keys(answer: BuiltWeek | Refusal) -> list[str]:
    assert isinstance(answer, BuiltWeek), answer
    return [template_of(one) for one in answer.week.sessions if one.key]


# --- the builder ---------------------------------------------------------------------------


def test_after_an_a_event_only_the_count_of_none_is_tried() -> None:
    # The build phase takes one to two key sessions: without the event 2 and 1 are tried
    # and the week holds two; after it only 0.
    plain = inputs()
    given = inputs(events=A_LAST_SUNDAY)
    assert after_an_a_event(given.events, given.week.week)

    counts = weeks_by_count(given, target=480.0, judge_ramp=True, first=None)
    before = weeks_by_count(plain, target=480.0, judge_ramp=True, first=None)

    assert not isinstance(counts, Refusal)
    assert not isinstance(before, Refusal)
    assert [one.count for one in counts] == [0]
    assert [one.count for one in before] == [2, 1]
    assert len(keys(build_week(plain))) == 2
    week = built(build_week(given), given)
    assert keys(week) == []
    assert {one.reason for one in week.week.sessions} <= {"fill", "long"}


@pytest.mark.parametrize("phase", ["base", "build", "taper"])
def test_a_week_after_an_a_event_holds_no_key_session_whatever_its_phase(phase: str) -> None:
    given = inputs(events=A_LAST_SUNDAY, phase=phase)  # type: ignore[arg-type]
    week = built(build_week(given), given)

    assert keys(week) == []


def test_an_a_event_two_weeks_before_changes_nothing_and_a_c_event_before_keeps_keys() -> None:
    # An A event on the Sunday two weeks before is not in the seven days before Monday.
    two_weeks = (EventDay(day=BEFORE[6] - timedelta(days=7), priority="A"),)
    assert build_week(inputs(events=two_weeks)) == build_week(inputs())
    # A C event on the Sunday before is a hard day beside Monday (W-HARDROW, step 15),
    # which may move a session, but it gives up no key session of this week: two.
    c_event = (EventDay(day=BEFORE[6], priority="C"),)
    given = inputs(events=c_event)
    assert not after_an_a_event(given.events, given.week.week)
    assert len(keys(built(build_week(given), given))) == 2


def test_a_marker_goals_test_after_an_a_event_is_not_tried_and_the_week_is_without_it() -> None:
    # The test week of `test_week_focus`, whose test goes to Sunday with no event.
    given = replace(a_test_week(), events=A_LAST_SUNDAY)
    answer = build_week(given)

    assert held_tests(built(build_week(a_test_week()), a_test_week()))
    assert answer == build_week(replace(given, test=None))
    week = built(answer, given)
    assert held_tests(week) == []
    assert keys(week) == []
    assert not focus.test_held(week.week.sessions, FTP_TEST)


def test_after_an_a_event_no_double_day_is_planned() -> None:
    # The Norwegian file plans double days in its build weeks, wished here on Tuesday
    # and Thursday; after an A event the week holds no key session at all.
    made_inputs = inputs(
        norwegian(), windows=EVERY_DAY, preferences=WISHES, snapshot=PACES, levels={}
    )
    given = replace(made_inputs, doubles=("tue", "thu"), events=A_LAST_SUNDAY)
    week = built(build_week(given), given)

    assert keys(week) == []


def test_a_kept_key_session_after_an_a_event_stays_and_its_warning_is_let_by() -> None:
    # A key session the athlete keeps is theirs: the week is built around it, and its
    # own `key_after_a_event` is in the baseline. Nothing else is a key session.
    given = inputs(events=A_LAST_SUNDAY)
    template = given.methodology.phase("build").key_sessions.templates[0]
    kept = sessions.key_session(template, 1, day=WEDNESDAY, start=time(18), snapshot=given.snapshot)
    with_kept = replace(given, kept=(kept,))
    answer = build_week(with_kept)

    assert isinstance(answer, BuiltWeek), answer
    assert [one for one in answer.week.sessions if one.key] == [kept]
    found = validate_week(answer.week, context_of(with_kept))
    assert [(one.invariant, one.case, one.where.day) for one in found] == [
        ("W-EVENT", "key_after_a_event", WEDNESDAY)
    ]


def test_a_brief_naming_a_key_session_after_an_a_event_is_a_refusal_not_a_raise() -> None:
    # `check` refuses such a brief first; given anyway, the builder answers a refusal.
    given = replace(inputs(events=A_LAST_SUNDAY), brief=WeekBrief(keys=(KeyChoice(SHORT),)))
    assert isinstance(build_week(given), Refusal)


# --- the brief's limits --------------------------------------------------------------------


def limits(events: tuple[EventDay, ...], test: bool = False) -> BriefLimits:
    given = inputs()
    return limits_of(
        phase=given.methodology.phase("build"),
        sports=("bike",),
        week=WEEK,
        planned_days=7,
        windows=given.windows,
        preferences=given.preferences,
        load_most=None,
        events=events,
        test=test,
    )


def test_after_an_a_event_a_brief_names_no_key_session() -> None:
    after = limits(A_LAST_SUNDAY)
    plain = limits(())

    assert after.after_a_event is True
    assert plain.after_a_event is False
    assert (keys_least(plain), keys_most(plain)) == (1, 2)
    assert (keys_least(after), keys_most(after)) == (0, 0)
    assert check(WeekBrief(keys=()), after) is None
    assert check(WeekBrief(keys=(KeyChoice(SHORT),)), after) == "too_many_key_sessions"
    assert check(WeekBrief(keys=(KeyChoice(SHORT),)), plain) is None


def test_an_a_event_in_the_week_itself_or_two_weeks_before_is_no_week_after() -> None:
    sunday = WEEK.first_day + timedelta(days=6)
    assert limits((EventDay(day=sunday, priority="A"),)).after_a_event is False
    assert limits((EventDay(day=BEFORE[6] - timedelta(days=7), priority="A"),)).after_a_event is (
        False
    )
    assert limits((EventDay(day=BEFORE[0], priority="A"),)).after_a_event is True


def test_the_limits_refuse_a_value_that_is_not_true_or_false() -> None:
    with pytest.raises(ValueError, match="after an A event"):
        replace(limits(()), after_a_event=1)  # type: ignore[arg-type]


# --- the plan ------------------------------------------------------------------------------


def test_a_test_week_after_an_a_event_holds_no_test_and_its_copy_says_it_left_out() -> None:
    # The plan's week is its marker goal's test week (8 February 2027), and an A event
    # was run on the Sunday before. The test is not tried: the week holds no key session,
    # and the stored copy says the test was left out by the rule of step 16, unchanged.
    event = (EventDay(day=BUILD_MONDAY - timedelta(days=1), priority="A"),)
    inputs_of = with_goal(ftp_goal(0), events=event)
    plan = made(inputs_of)

    assert [one.kind for one in plan.outline.weeks] == ["recovery"]
    assert [one for one in plan.built.week.sessions if one.key] == []
    assert stored.test_left_out(
        stored.parameters(plan), BUILD_MONDAY, plan.outline.weeks[0].phase, plan.built.week.sessions
    )
    # Without the event the week holds the test, and the copy says nothing left out.
    plain = made(with_goal(ftp_goal(0)))
    assert not stored.test_left_out(
        stored.parameters(plain),
        BUILD_MONDAY,
        plain.outline.weeks[0].phase,
        plain.built.week.sessions,
    )
    reading = brief_reading(inputs_of)
    assert reading.limits.after_a_event is True
    assert reading.limits.test is True
    assert (keys_least(reading.limits), keys_most(reading.limits)) == (0, 0)
    # What the methodology would fill in the week is the outline's, untouched: the
    # recovery week's target, which the week built without a key session stays within.
    assert reading.first.kind == "recovery"
    assert reading.first.target == pytest.approx(plan.outline.weeks[0].target_load)
    assert reading.first.most == pytest.approx(reading.first.target)
    assert isinstance(reading.built, BuiltWeek)
    assert reading.built == plan.built


def test_a_plan_after_an_a_event_reads_the_limits_of_a_week_after_one() -> None:
    event = (EventDay(day=BUILD_MONDAY - timedelta(days=1), priority="A"),)
    assert brief_reading(with_goal(None, events=event)).limits.after_a_event is True
    assert brief_reading(with_goal(None)).limits.after_a_event is False
