"""Properties of the week builder with a brief (the week brief, stage 3), over made-up inputs.

The examples come from `tests.strategies.brief_week_inputs`, which draws a week of
`bricks_week_inputs` and then a brief its check passes; every number in them is made
up. The cases worked out by hand are in `test_week_brief.py`.
"""

from dataclasses import replace

from hypothesis import given

from app.athlete.availability import WEEKDAYS
from app.athlete.bricks import kind_of, main_leg
from app.planner.brief import WeekBrief, limits_of, long_bounds, long_planned, narrowed
from app.planner.fill import LONG_SPORTS, STEP
from app.planner.model import PlannedSession
from app.planner.week import SENTENCES, BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import WeekContext, validate_week
from tests.strategies import (
    bricks_week_inputs,
    brief_week_inputs,
    sports_week_inputs,
    week_inputs,
)


def narrowed_context(inputs: WeekInputs) -> WeekContext:
    """What a week with a brief is judged in: the windows its brief's days leave, of its
    planned days only, and its events (none unless drawn)."""
    days = inputs.week.week.days[: inputs.week.planned_days]
    brief = inputs.brief
    windows = narrowed(inputs.windows, None if brief is None else brief.days, inputs.sports)
    return WeekContext(
        methodology=inputs.methodology,
        windows={day: tuple(windows.get(day, ())) for day in days},
        limits=inputs.limits,
        fitness_before=inputs.fitness_before,
        before=inputs.before,
        planned_days=inputs.week.planned_days,
        events=inputs.events,
    )


def easy_of(sessions: tuple[PlannedSession, ...], sport: str) -> list[PlannedSession]:
    """The sport's easy sessions laid out on its slots: not key, and not a leg of a brick
    other than its main one."""
    mains = {}
    for day in {one.day for one in sessions if one.brick is not None}:
        legs = sorted(
            (one for one in sessions if one.day == day and one.brick is not None),
            key=lambda one: one.brick or 0,
        )
        kind = kind_of([one.sport for one in legs])
        assert kind is not None
        mains[day] = main_leg(kind)
    return [
        one
        for one in sessions
        if one.sport == sport and not one.key and (one.brick is None or mains[one.day] == one.sport)
    ]


@given(brief_week_inputs())
def test_the_answer_is_a_week_or_a_refusal_of_its_sentences_and_never_an_exception(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)

    assert isinstance(answer, BuiltWeek | Refusal)
    if isinstance(answer, Refusal):
        assert answer.case in SENTENCES
        assert answer.sentence == SENTENCES[answer.case]


@given(brief_week_inputs())
def test_a_week_built_with_a_brief_passes_every_check_on_the_windows_it_leaves(
    inputs: WeekInputs,
) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return

    assert validate_week(answer.week, narrowed_context(inputs)) == []


@given(brief_week_inputs())
def test_a_week_built_holds_what_its_brief_asks(inputs: WeekInputs) -> None:
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    brief = inputs.brief
    assert brief is not None
    sessions = answer.week.sessions
    phase = inputs.methodology.phase(inputs.week.phase)

    if brief.keys is not None:
        templates = {one.id: one for one in phase.key_sessions.templates}
        asked = []
        for choice in brief.keys:
            template = templates[choice.template]
            level = choice.level
            if level is None and template.levels is not None:
                level = min(inputs.levels.get(template.id, 0), len(template.levels) - 1)
            asked.append((choice.template, level))
        built = [(one.template_id, one.level) for one in sessions if one.key]
        assert sorted(built, key=repr) == sorted(asked, key=repr)
    if brief.long is not None:
        for sport, seconds in brief.long.items():
            easy = easy_of(sessions, sport)
            # The sport always has easy time, and its first slot is the long one: a
            # week's only easy session of it, or the one called long.
            assert easy
            if len(easy) == 1:
                assert easy[0].seconds == seconds
            else:
                (long,) = [one for one in easy if one.reason == "long"]
                assert long.seconds == seconds
    if brief.bricks == ():
        assert all(one.brick is None for one in sessions)
    if brief.days is not None:
        for one in sessions:
            wanted = brief.days.get(WEEKDAYS[one.day.weekday()])
            assert wanted is None or one.sport in wanted


@given(bricks_week_inputs())
def test_a_brief_asking_the_long_session_the_week_holds_builds_it_that_long(
    inputs: WeekInputs,
) -> None:
    """What `GET /plan/brief` answers as the long session the methodology fills
    (`long_planned` of the week built with no brief) is a length a brief may send back:
    asked, on a step and within `long_bounds`, it builds a week whose long session of
    that sport lasts exactly that."""
    answer = build_week(inputs)
    if not isinstance(answer, BuiltWeek):
        return
    bounds = limits_of(
        phase=inputs.methodology.phase(inputs.week.phase),
        sports=inputs.sports,
        week=inputs.week.week,
        planned_days=inputs.week.planned_days,
        windows=inputs.windows,
        preferences=inputs.preferences,
        load_most=None,
    )
    for sport in sorted(LONG_SPORTS):
        seconds = long_planned(answer.week.sessions, sport)
        held = long_bounds(sport, bounds)
        if seconds is None or held is None or seconds % STEP:
            continue
        if not held[0] <= seconds <= held[1]:
            continue
        asked = build_week(replace(inputs, brief=WeekBrief(long={sport: seconds})))
        assert isinstance(asked, BuiltWeek), asked
        assert long_planned(asked.week.sessions, sport) == seconds


@given(week_inputs())
def test_an_empty_brief_builds_what_no_brief_builds_for_the_bike(inputs: WeekInputs) -> None:
    assert build_week(replace(inputs, brief=WeekBrief())) == build_week(inputs)


@given(sports_week_inputs())
def test_an_empty_brief_builds_what_no_brief_builds_for_any_sports(inputs: WeekInputs) -> None:
    assert build_week(replace(inputs, brief=WeekBrief())) == build_week(inputs)


@given(bricks_week_inputs())
def test_an_empty_brief_builds_what_no_brief_builds_with_bricks(inputs: WeekInputs) -> None:
    assert build_week(replace(inputs, brief=WeekBrief())) == build_week(inputs)
