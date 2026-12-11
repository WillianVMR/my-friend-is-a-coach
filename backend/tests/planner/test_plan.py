"""The plan made from its inputs (`app.planner.plan`).

The reference cyclist of `tests.planner.reference` (spec 11.3), made up, and
the made-up file of `tests.methodology.documents`. Every number is invented.
"""

import json
import math
from dataclasses import replace
from datetime import date, time, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from app.athlete.availability import WEEKDAYS, Weekday, Window
from app.athlete.bricks import BrickKind
from app.athlete.preferences import Preferences
from app.athlete.week import week_of
from app.methodology.schema import Sport
from app.planner.brief import KeyChoice, WeekBrief
from app.planner.ceiling import ceilings
from app.planner.model import EventDay, PlannedSession, Snapshot
from app.planner.outline import FirstWeek, OutlineInputs, build_outline
from app.planner.plan import (
    NOTHING_FITS,
    NOTHING_FITS_SENTENCE,
    Before,
    BriefBy,
    BriefRefusal,
    Event,
    MadePlan,
    PlanInputs,
    brief_reading,
    empty_phase,
    empty_phase_text,
    events_of,
    first_position,
    make_plan,
    refusal_text,
    title_of,
    week_brief,
)
from app.planner.week import BuiltWeek, Refusal, WeekInputs, build_week
from app.validation.week import WeekContext, validate_week
from tests.planner import reference
from tests.validation.weeks import MONDAY, methodology

EVENT = Event(name="A made-up race", day=reference.EVENT_DAY)

# The name of the made-up stored plan the week before comes from.
EARLIER_PLAN = "a made-up earlier plan"


def index_of(monday: date) -> int:
    """The place of the week from `monday` in the reference plan."""
    return next(
        at for at, one in enumerate(reference.plan()) if one.outline_week.week.first_day == monday
    )


def reference_inputs(monday: date) -> PlanInputs:
    """The reference cyclist's inputs for the week from `monday`, as the reference plan has
    them: the reference load is the target of the last build week before it in that plan,
    the fitness the one the plan carries to it, and the week before the one it built."""
    planned = reference.plan()
    at = index_of(monday)
    weeks = [one.outline_week for one in planned]
    last_build = max(back for back in range(at) if weeks[back].kind == "build")
    earlier = planned[at - 1].answer
    assert not isinstance(earlier, Refusal)
    return PlanInputs(
        today=monday - timedelta(days=2),
        week=week_of(monday),
        methodology=reference.polarized(),
        event=EVENT,
        template=reference.TEMPLATE,
        windows=reference.windows_of(weeks[at]),
        limits=reference.LIMITS,
        preferences=reference.PREFERENCES,
        snapshot=reference.SNAPSHOT,
        levels=reference.LEVELS,
        reference_load=weeks[last_build].target_load,
        fitness=planned[at].fitness_before,
        series_last_day=monday - timedelta(days=3),
        before=Before(plan=EARLIER_PLAN, position=None, sessions=earlier.week.sessions),
    )


def made(inputs: PlanInputs) -> MadePlan:
    answer = make_plan(inputs)
    assert isinstance(answer, MadePlan), answer
    return answer


# 8 February 2027 is the build week the recovery week of 15 February follows
# (`tests.planner.test_reference_weeks`).
BUILD_MONDAY = date(2027, 2, 8)
RECOVERY_MONDAY = date(2027, 2, 15)


# --- first_position ------------------------------------------------------------------------


def without_event(before: Before | None) -> PlanInputs:
    return replace(reference_inputs(BUILD_MONDAY), event=None, before=before)


def test_with_an_event_the_first_position_is_zero() -> None:
    # The places are counted back from the event, whatever the week before was.
    inputs = replace(
        reference_inputs(BUILD_MONDAY),
        before=Before(plan=EARLIER_PLAN, position=2, sessions=()),
    )
    assert first_position(inputs) == 0


def test_without_an_event_and_no_week_before_the_first_position_is_zero() -> None:
    assert first_position(without_event(None)) == 0


def test_a_week_before_from_a_plan_with_an_event_gives_zero() -> None:
    assert first_position(without_event(Before(plan=EARLIER_PLAN, position=None, sessions=()))) == 0


@pytest.mark.parametrize("name", ["", " ", "\t\n"])
def test_a_week_before_names_the_plan_it_comes_from(name: str) -> None:
    with pytest.raises(ValueError, match="names the stored plan"):
        Before(plan=name, position=None, sessions=())


@pytest.mark.parametrize(("before", "expected"), [(0, 1), (1, 2), (2, 3), (3, 0)])
def test_the_place_after_the_week_befores_wraps_round_the_cycle_of_four(
    before: int, expected: int
) -> None:
    # The Polarized file's cycle: 3 build weeks and 1 recovery week, 4 places.
    # The next place is (position + 1) mod 4: 3 wraps to 0.
    assert (
        first_position(without_event(Before(plan=EARLIER_PLAN, position=before, sessions=())))
        == expected
    )


# An A event on Sunday 7 February 2027, in the week before BUILD_MONDAY (step 17 of stage
# 3, the athlete's pick 3 of 2026-12-10), and one a week earlier.
A_BEFORE = EventDay(day=date(2027, 2, 7), priority="A")
A_TWO_WEEKS_BEFORE = EventDay(day=date(2027, 1, 31), priority="A")


def test_after_an_a_event_with_no_week_before_the_first_position_is_the_cycles_last() -> None:
    # The Polarized cycle has four places; the last, 3, is its recovery week.
    assert first_position(replace(without_event(None), events=(A_BEFORE,))) == 3


@pytest.mark.parametrize("before", [None, 0, 1, 2, 3])
def test_after_an_a_event_the_week_befores_place_is_not_read(before: int | None) -> None:
    inputs = replace(
        without_event(Before(plan=EARLIER_PLAN, position=before, sessions=())),
        events=(A_BEFORE,),
    )
    assert first_position(inputs) == 3


def test_an_a_event_two_weeks_before_leaves_the_place_after_the_week_befores() -> None:
    inputs = replace(
        without_event(Before(plan=EARLIER_PLAN, position=1, sessions=())),
        events=(A_TWO_WEEKS_BEFORE,),
    )
    assert first_position(inputs) == 2


@pytest.mark.parametrize("priority", ["B", "C"])
def test_a_b_or_a_c_event_in_the_week_before_leaves_the_place_as_it_was(priority: str) -> None:
    light = 3 if priority == "B" else 0
    event = EventDay(day=date(2027, 2, 7), priority=priority, light_days=light)  # type: ignore[arg-type]
    inputs = replace(
        without_event(Before(plan=EARLIER_PLAN, position=1, sessions=())), events=(event,)
    )
    assert first_position(inputs) == 2


def test_with_an_event_ahead_an_a_event_before_leaves_the_first_position_zero() -> None:
    assert first_position(replace(reference_inputs(BUILD_MONDAY), events=(A_BEFORE,))) == 0


def test_after_an_a_event_a_plan_with_no_event_starts_on_a_recovery_week() -> None:
    inputs = replace(
        without_event(Before(plan=EARLIER_PLAN, position=1, sessions=())),
        events=(A_BEFORE,),
    )

    plan = made(inputs)

    assert plan.first_position == 3
    assert [one.kind for one in plan.outline.weeks[:5]] == [
        "recovery",
        "build",
        "build",
        "build",
        "recovery",
    ]
    assert plan.built.week.phase == "base"


def test_after_an_a_event_a_plan_with_an_event_ahead_starts_on_a_recovery_week() -> None:
    # 8 February is a build week of the reference plan; after an A event it is a
    # recovery week, and the week after, 15 February, keeps its counted place, a
    # recovery week too.
    plain = made(reference_inputs(BUILD_MONDAY))
    plan = made(replace(reference_inputs(BUILD_MONDAY), events=(A_BEFORE,)))

    assert plain.outline.weeks[0].kind == "build"
    assert plan.first_position == 0
    assert plan.outline.weeks[0].kind == "recovery"
    assert [one.kind for one in plan.outline.weeks[1:]] == [
        one.kind for one in plain.outline.weeks[1:]
    ]


# --- make_plan -----------------------------------------------------------------------------


@pytest.mark.parametrize("monday", [BUILD_MONDAY, RECOVERY_MONDAY])
def test_the_reference_cyclists_week_is_the_reference_plans(monday: date) -> None:
    inputs = reference_inputs(monday)

    plan = made(inputs)

    found = reference.phase_ceilings()
    assert plan.ceilings == found
    assert plan.first_position == 0
    assert plan.inputs == inputs
    assert plan.outline == build_outline(
        OutlineInputs(
            methodology=reference.polarized(),
            first_week=week_of(monday),
            event_day=reference.EVENT_DAY,
            reference_load=inputs.reference_load,
            fitness=inputs.fitness,
            ceilings=found,
            first_position=0,
        )
    )
    planned = reference.plan()[index_of(monday)]
    assert plan.outline.weeks[0] == planned.outline_week
    assert plan.built == planned.answer
    assert plan.empty_phases == {}


def test_the_reference_build_week_is_the_fixtures() -> None:
    plan = made(reference_inputs(BUILD_MONDAY))

    stored = json.loads(reference.FIXTURE.read_text(encoding="utf-8"))
    week: dict[str, Any] = next(one for one in stored if one["monday"] == "2027-02-08")
    assert plan.built.load == week["load"]
    assert plan.built.above_target is week["above_target"]
    assert plan.built.limited_by == week["limited_by"]
    assert [
        (one.day.isoformat(), one.start.strftime("%H:%M"), one.template_id, one.load)
        for one in plan.built.week.sessions
    ] == [(one["date"], one["start"], one["template_id"], one["load"]) for one in week["sessions"]]


def test_a_refused_week_is_the_answer_and_nothing_is_made() -> None:
    inputs = replace(reference_inputs(BUILD_MONDAY), snapshot=Snapshot(ftp=None, lthr=160.0))

    answer = make_plan(inputs)

    assert answer == Refusal(
        case="no_ftp", sentence="A week cannot be planned without an FTP.", broken=()
    )


def test_a_week_above_its_target_is_made() -> None:
    # A reference load of 1: the build week aims at 1 x (1 + 0.06), the
    # Polarized file's increase, or less, under any key session, so the week is
    # planned above its target.
    inputs = replace(reference_inputs(BUILD_MONDAY), reference_load=1.0)

    plan = made(inputs)

    assert plan.outline.weeks[0].target_load <= 1.06 + 1e-9
    assert plan.built.above_target is True
    assert plan.built.load > plan.outline.weeks[0].target_load


def test_an_event_before_the_week_is_the_callers_fault() -> None:
    inputs = replace(
        reference_inputs(BUILD_MONDAY), event=Event(name="A made-up race", day=date(2027, 2, 7))
    )

    with pytest.raises(ValueError, match="event"):
        make_plan(inputs)


# A made-up athlete on the made-up file, from Monday 23 November 2026, with an
# A event on Sunday 20 December: four weeks, the file's build of 2 weeks last
# (7 and 14 December), the base before it (23 and 30 November). Windows of 30
# minutes, 18:00 to 18:30, every day: the made-up intervals at level 0 last 10 +
# 3 x (3 + 2) + 5 = 30 minutes and fit; the tempo, 35 minutes, and the easy
# rides, 45 minutes at least, do not. So the base, one key session, builds the
# intervals alone, and its ceiling is above 0.
HALF_HOURS: dict[Weekday, tuple[Window, ...]] = {
    name: (Window(start=time(18, 0), end=time(18, 30), sports=None),) for name in WEEKDAYS
}
MADE_UP_EVENT = Event(name="A made-up race", day=date(2026, 12, 20))
ON_THE_TRAINER = Preferences(long_ride_day=None, rest_day=None, easy_rides="trainer")


def made_up_inputs(tmp_path: Path, build_keys: dict[str, Any]) -> PlanInputs:
    def with_a_build(data: dict[str, Any]) -> None:
        data["phases"]["build"] = {"weeks": 2, "key_sessions": build_keys}

    loaded = methodology(tmp_path, with_a_build)
    week = week_of(MONDAY)
    return PlanInputs(
        today=MONDAY - timedelta(days=1),
        week=week,
        methodology=loaded,
        event=MADE_UP_EVENT,
        template=HALF_HOURS,
        windows={day: HALF_HOURS[WEEKDAYS[day.weekday()]] for day in week.days},
        limits=reference.LIMITS,
        preferences=ON_THE_TRAINER,
        snapshot=Snapshot(ftp=250.0, lthr=None),
        levels={},
        reference_load=40.0,
        fitness=10.0,
        series_last_day=None,
        before=None,
    )


def test_a_later_phase_with_a_refusal_is_marked_and_the_plan_is_made(tmp_path: Path) -> None:
    # The build asks for two key sessions: the intervals and the tempo. The
    # tempo fits no window of 30 minutes, and the shortest, the intervals,
    # fits one, so they cannot be placed otherwise.
    inputs = made_up_inputs(
        tmp_path, {"per_week": {"min": 2, "max": 2}, "per_sport_max": {"bike": 2}}
    )

    plan = made(inputs)

    assert [one.name for one in plan.outline.phases] == ["base", "build"]
    assert plan.outline.weeks[0].phase == "base"
    assert plan.ceilings["build"] == 0.0
    assert plan.ceilings["base"] > 0.0
    assert plan.empty_phases == {
        "build": Refusal(
            case="key_sessions_cannot_be_placed",
            sentence=(
                "The week's windows cannot hold the key sessions the methodology asks for "
                "and keep its rules between them."
            ),
            broken=(),
        )
    }


def test_a_later_phase_of_only_empty_weeks_is_marked_with_none(tmp_path: Path) -> None:
    # The build asks for no key session, and no easy ride fits a window: its
    # only week is empty, its ceiling 0, and there is no refusal.
    inputs = made_up_inputs(
        tmp_path, {"per_week": {"min": 0, "max": 0}, "per_sport_max": {"bike": 0}}
    )

    plan = made(inputs)

    assert plan.ceilings["build"] == 0.0
    assert plan.empty_phases == {"build": None}
    # The phases the outline does not have are not marked, ceiling 0 or not.
    assert set(plan.empty_phases) <= {one.name for one in plan.outline.phases}


def test_the_ceilings_come_from_the_weekly_template_not_the_weeks_windows(
    tmp_path: Path,
) -> None:
    # The week's own days have no window, the template has: the ceilings are
    # the template's, and the week is refused for its own windows.
    inputs = made_up_inputs(
        tmp_path, {"per_week": {"min": 1, "max": 1}, "per_sport_max": {"bike": 1}}
    )
    closed = replace(inputs, windows=dict.fromkeys(inputs.week.days, ()))

    answer = make_plan(closed)

    assert isinstance(answer, Refusal)
    assert answer.case == "no_window_for_a_key_session"
    found = ceilings(
        methodology=inputs.methodology,
        template=HALF_HOURS,
        limits=inputs.limits,
        preferences=inputs.preferences,
        snapshot=inputs.snapshot,
        levels={},
    )
    assert made(inputs).ceilings == found
    assert found["base"] > 0.0


# --- several sports (step 9 of stage 3) ----------------------------------------------------

EVERY: tuple[Sport, ...] = ("bike", "run", "swim")
# The reference cyclist's thresholds with a made-up threshold pace of 270 s/km and
# a CSS of 100 s/100 m.
EVERY_THRESHOLD = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=100.0)


def sports_inputs(
    sports: tuple[Sport, ...] = EVERY, *, snapshot: Snapshot = EVERY_THRESHOLD
) -> PlanInputs:
    """The reference build week's inputs (`reference_inputs`), planned for `sports` with
    `snapshot`; the reference week before, of rides, is kept."""
    return replace(reference_inputs(BUILD_MONDAY), sports=sports, snapshot=snapshot)


def test_a_plan_of_three_sports_has_a_first_week_of_the_three_that_passes_every_check() -> None:
    inputs = sports_inputs()

    plan = made(inputs)

    assert plan.ceilings == ceilings(
        methodology=inputs.methodology,
        template=inputs.template,
        limits=inputs.limits,
        preferences=inputs.preferences,
        snapshot=inputs.snapshot,
        levels=inputs.levels,
        sports=EVERY,
    )
    week = plan.built.week
    assert {one.sport for one in week.sessions} == {"bike", "run", "swim"}
    context = WeekContext(
        methodology=inputs.methodology,
        windows={day: tuple(inputs.windows.get(day, ())) for day in inputs.week.days},
        limits=inputs.limits,
        fitness_before=inputs.fitness,
        before=() if inputs.before is None else inputs.before.sessions,
        planned_days=plan.outline.weeks[0].planned_days,
    )
    assert validate_week(week, context) == []


def test_a_plan_of_the_bike_and_the_run_without_a_threshold_pace_is_refused() -> None:
    answer = make_plan(
        sports_inputs(("bike", "run"), snapshot=replace(EVERY_THRESHOLD, threshold_pace=None))
    )

    assert answer == Refusal(
        case="no_threshold_pace",
        sentence="A week with runs cannot be planned without a threshold pace.",
        broken=(),
    )


@pytest.mark.parametrize("sports", [(), ("run", "bike"), ("bike", "bike"), ("ski",)])
def test_sports_the_week_builder_refuses_reach_the_caller(sports: Any) -> None:
    with pytest.raises(ValueError, match="bike, run and swim"):
        make_plan(sports_inputs(sports))


def test_the_bike_alone_said_is_the_plan_of_the_default() -> None:
    inputs = reference_inputs(BUILD_MONDAY)

    assert inputs.sports == ("bike",)
    assert made(replace(inputs, sports=("bike",))) == made(inputs)


# --- the sentences -------------------------------------------------------------------------


def test_a_refusal_with_nothing_broken_is_its_sentence() -> None:
    refusal = Refusal(
        case="no_window_for_a_key_session",
        sentence="No window of the week is long enough for a key session.",
        broken=(),
    )

    assert refusal_text(refusal) == "No window of the week is long enough for a key session."


def test_a_refusal_with_two_invariants_names_their_checks_in_order() -> None:
    refusal = Refusal(
        case="no_week_passes",
        sentence="No week that the windows can hold passes the methodology's rules.",
        broken=("W-DIST", "W-SPACING"),
    )

    assert refusal_text(refusal) == (
        "No week that the windows can hold passes the methodology's rules. In the way: "
        "Share of planned time in each zone is within the methodology's min and max; "
        "Hours between key sessions at least the minimum."
    )


def test_a_refusal_with_broken_invariants_goes_there_and_back() -> None:
    refusal = Refusal(
        case="no_week_passes",
        sentence="No week that the windows can hold passes the methodology's rules.",
        broken=("W-DIST", "W-SPACING"),
    )

    case, sentence, broken = empty_phase(refusal)

    assert (case, broken) == ("no_week_passes", ("W-DIST", "W-SPACING"))
    assert sentence == refusal_text(refusal)
    assert empty_phase_text(case, broken) == sentence


def test_a_refusal_without_broken_invariants_goes_there_and_back() -> None:
    refusal = Refusal(case="no_ftp", sentence="A week cannot be planned without an FTP.", broken=())

    case, sentence, broken = empty_phase(refusal)

    assert (case, sentence, broken) == ("no_ftp", "A week cannot be planned without an FTP.", ())
    assert empty_phase_text(case, broken) == sentence


def test_a_phase_where_nothing_fits_goes_there_and_back() -> None:
    case, sentence, broken = empty_phase(None)

    assert (case, sentence, broken) == (
        "nothing_fits",
        "No session of this phase fits the windows of the weekly template.",
        (),
    )
    assert (case, sentence) == (NOTHING_FITS, NOTHING_FITS_SENTENCE)
    assert empty_phase_text(case, broken) == sentence


@pytest.mark.parametrize(
    ("case", "broken", "said"),
    [
        ("no_such_case", (), "a stored case"),
        ("no_week_passes", ("W-NOTHING",), "a stored invariant"),
        ("nothing_fits", ("W-DIST",), "nothing fits"),
    ],
)
def test_a_stored_case_that_is_not_known_is_refused(
    case: str, broken: tuple[str, ...], said: str
) -> None:
    with pytest.raises(ValueError, match=said):
        empty_phase_text(case, broken)


# --- title_of ------------------------------------------------------------------------------


def sessions_of_the_reference_build_week() -> tuple[PlannedSession, ...]:
    answer = reference.plan()[index_of(BUILD_MONDAY)].answer
    assert not isinstance(answer, Refusal)
    return answer.week.sessions


def test_a_key_sessions_title_is_its_templates_name() -> None:
    # The Polarized file names bike_long_intervals "Long intervals".
    session = next(
        one
        for one in sessions_of_the_reference_build_week()
        if one.template_id == "bike_long_intervals"
    )

    assert title_of(reference.polarized(), session) == "Long intervals"


def test_an_easy_rides_title_is_its_fill_templates_name() -> None:
    # The cyclist rides easy outdoors: bike_endurance_outdoor, "Endurance ride outdoors".
    session = next(one for one in sessions_of_the_reference_build_week() if not one.key)
    assert session.template_id == "bike_endurance_outdoor"

    assert title_of(reference.polarized(), session) == "Endurance ride outdoors"


def test_a_template_the_file_does_not_have_has_no_title() -> None:
    session = replace(sessions_of_the_reference_build_week()[0], template_id="bike_not_in_the_file")

    with pytest.raises(ValueError, match="no template"):
        title_of(reference.polarized(), session)


# --- the week brief (stage 3) ---------------------------------------------------------------

# The reference build week planned for the three sports (`sports_inputs`): a build
# week whose progression aims at the last build week's 441.87 x 1.06 = 468.38,
# under the most its ramp and ceiling allow. The brief asks a lighter week of 400,
# 60, 20 and 20 percent, Tuesday for the swim alone, the bike's long intervals at
# their second level and the swim's long intervals at the level they stand at, and
# a long ride of two hours.
A_BRIEF = WeekBrief(
    load=400.0,
    split={"bike": 60, "run": 20, "swim": 20},
    days={"tue": ("swim",)},
    keys=(KeyChoice("bike_long_intervals", 1), KeyChoice("swim_long_intervals")),
    long={"bike": 7_200},
)


def with_brief(inputs: PlanInputs, brief: WeekBrief | None) -> PlanInputs:
    return replace(inputs, brief=brief)


def test_a_brief_that_passes_is_built_into_the_first_week() -> None:
    inputs = with_brief(sports_inputs(), A_BRIEF)

    plan = made(inputs)

    first = plan.outline.weeks[0]
    assert (first.kind, first.target_load, first.set_by) == ("build", 400.0, "brief")
    sessions = plan.built.week.sessions
    # The keys asked, each at the level asked or its first (no level is set for it).
    assert [(one.template_id, one.level) for one in sessions if one.key] == [
        ("bike_long_intervals", 1),
        ("swim_long_intervals", 0),
    ]
    # Tuesday holds swims alone; the bike's first easy slot, Saturday's, lasts two hours.
    tuesday = inputs.week.days[1]
    assert {one.sport for one in sessions if one.day == tuesday} == {"swim"}
    saturday = inputs.week.days[5]
    assert [(one.sport, one.seconds) for one in sessions if one.day == saturday] == [
        ("bike", 7_200)
    ]
    # The split, the days and the long ride reach the builder as asked: the week is
    # the builder's with that brief on the outline's week.
    assert plan.built == build_week(
        WeekInputs(
            methodology=inputs.methodology,
            week=first,
            windows=inputs.windows,
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
            levels=inputs.levels,
            fitness_before=inputs.fitness,
            before=() if inputs.before is None else inputs.before.sessions,
            sports=inputs.sports,
            brief=A_BRIEF,
        )
    )
    assert plan.bricks_asked == ()
    assert plan.inputs == inputs


def test_the_weeks_after_a_load_set_in_a_brief_follow_from_it() -> None:
    plan = made(with_brief(sports_inputs(), WeekBrief(load=400.0)))

    # The next week is a recovery week: 400 x 0.65 = 260, the Polarized file's
    # factor; the build week after it 400 x 1.06 = 424, under its ramp and ceiling.
    recovery, build = plan.outline.weeks[1:3]
    assert (recovery.kind, recovery.set_by) == ("recovery", "progression")
    assert recovery.target_load == pytest.approx(260.0)
    assert (build.kind, build.set_by) == ("build", "progression")
    assert build.target_load == pytest.approx(424.0)


@pytest.mark.parametrize(
    ("brief", "case"),
    [
        (WeekBrief(split={"bike": 100}), "split_not_the_sports"),
        (WeekBrief(keys=(KeyChoice("no_such_template"),)), "no_such_key_session"),
        (WeekBrief(long={"swim": 1_800}), "no_long_session"),
    ],
)
def test_a_brief_that_does_not_pass_is_refused_with_its_case(brief: WeekBrief, case: str) -> None:
    # The coach's brief. A load above the most is no refusal for anyone since step C4 of
    # the coach (the next section); only a week that aims at nothing refuses it.
    answer = make_plan(replace(with_brief(sports_inputs(), brief), brief_by="coach"))

    assert answer == BriefRefusal(case)  # type: ignore[arg-type]
    assert isinstance(answer, BriefRefusal)
    assert answer.sentence


def test_a_refusals_sentence_is_its_cases() -> None:
    assert BriefRefusal("split_not_the_sports").sentence == (
        "The split names every sport of this week's plan, and no other"
    )


def test_a_brief_is_refused_before_the_week_is() -> None:
    closed = replace(sports_inputs(), windows=dict.fromkeys(sports_inputs().week.days, ()))

    assert make_plan(with_brief(closed, WeekBrief(split={"bike": 100}))) == BriefRefusal(
        "split_not_the_sports"
    )
    refused = make_plan(with_brief(closed, WeekBrief(load=400.0)))
    assert isinstance(refused, Refusal)
    assert refused.case == "no_window_for_a_key_session"


def test_a_brief_with_nothing_set_is_no_brief() -> None:
    inputs = sports_inputs()

    plan = made(with_brief(inputs, WeekBrief()))
    without = made(inputs)

    assert (plan.outline, plan.built, plan.ceilings, plan.empty_phases) == (
        without.outline,
        without.built,
        without.ceilings,
        without.empty_phases,
    )
    assert plan.outline.weeks[0].set_by != "brief"
    assert plan.bricks_asked == without.bricks_asked == ()


# --- a load taken as typed (decided by the athlete on 2026-12-11; the coach's brief too since
# step C4 of the coach) ---------------------------------------------------------------------


def ramped_inputs(by: BriefBy = "athlete") -> PlanInputs:
    """The three sports' reference build week from a made-up fitness of 20, where the ramp
    of 5 sets the most (7 x (5 / c + 20), about 368) under the ceiling, with a brief
    filled by `by` and none set yet."""
    return replace(sports_inputs(), fitness=20.0, brief_by=by)


def ramped_context(inputs: PlanInputs, plan: MadePlan) -> WeekContext:
    return WeekContext(
        methodology=inputs.methodology,
        windows={day: tuple(inputs.windows.get(day, ())) for day in inputs.week.days},
        limits=inputs.limits,
        fitness_before=inputs.fitness,
        before=() if inputs.before is None else inputs.before.sessions,
        planned_days=plan.outline.weeks[0].planned_days,
        events=events_of(inputs),
    )


@pytest.mark.parametrize("by", ["athlete", "coach"])
def test_a_load_above_the_most_is_made_with_the_ramps_warning_whoever_filled_the_brief(
    by: BriefBy,
) -> None:
    # The coach's brief as the athlete's since step C4 of the coach (contract section 7,
    # closing R240; before, the coach's was refused with load_above_most).
    inputs = ramped_inputs(by)
    first = brief_reading(inputs).first
    assert (first.set_by, first.most) == ("ramp", first.target)
    assert first.most is not None
    typed = 1.1 * first.most

    plan = made(with_brief(inputs, WeekBrief(load=typed)))

    week = plan.outline.weeks[0]
    assert (week.target_load, week.set_by) == (typed, "brief")
    assert plan.load_as_typed
    # The week reaches the load asked, past what the ramp allows, and W-RAMP says so
    # as its one warning; it breaks no other rule.
    assert plan.built.load > first.most
    assert not plan.built.above_target
    assert [one.invariant for one in plan.built.warnings] == ["W-RAMP"]
    assert validate_week(plan.built.week, ramped_context(inputs, plan)) == list(plan.built.warnings)


def test_a_load_far_above_the_most_is_made_with_the_ramps_warning() -> None:
    # Far above anything the ramp of the week allows, from the coach: once refused with
    # load_above_most, now taken as asked (step C4 of the coach).
    plan = made(with_brief(ramped_inputs("coach"), WeekBrief(load=10_000.0)))

    assert plan.load_as_typed
    assert plan.outline.weeks[0].target_load == 10_000.0
    assert "W-RAMP" in [one.invariant for one in plan.built.warnings]


@pytest.mark.parametrize("by", ["athlete", "coach"])
def test_a_load_within_the_most_is_made_as_before_whoever_filled_the_brief(by: BriefBy) -> None:
    inputs = ramped_inputs(by)
    most = brief_reading(inputs).first.most
    assert most is not None
    brief = WeekBrief(load=0.95 * most)

    plan = made(with_brief(inputs, brief))

    assert not plan.load_as_typed
    assert plan.built.warnings == ()
    # As the outline with that target and the week built from it, W-RAMP judged.
    outline = build_outline(
        replace(
            OutlineInputs(
                methodology=inputs.methodology,
                first_week=inputs.week,
                event_day=EVENT.day,
                reference_load=inputs.reference_load,
                fitness=inputs.fitness,
                ceilings=plan.ceilings,
            ),
            first_target=brief.load,
        )
    )
    assert plan.outline == outline
    assert plan.built == build_week(
        WeekInputs(
            methodology=inputs.methodology,
            week=outline.weeks[0],
            windows=inputs.windows,
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
            levels=inputs.levels,
            fitness_before=inputs.fitness,
            before=() if inputs.before is None else inputs.before.sessions,
            sports=inputs.sports,
            brief=brief,
            events=events_of(inputs),
        )
    )


def test_the_weeks_after_a_load_taken_as_typed_follow_from_it() -> None:
    # Ruling 4 of 2026-12-11: as from any first week's target. The recovery week is
    # the typed load eased by the Polarized file's 0.65; the build week after it the
    # lowest of 1.06 x the typed load, the ramp from the fitness the weeks before
    # leave, and the ceiling: the outline as built with that target taken as typed.
    inputs = ramped_inputs()
    most = brief_reading(inputs).first.most
    assert most is not None
    typed = 1.2 * most

    plan = made(with_brief(inputs, WeekBrief(load=typed)))

    recovery, build = plan.outline.weeks[1:3]
    assert (recovery.kind, recovery.set_by) == ("recovery", "progression")
    assert recovery.target_load == pytest.approx(0.65 * typed)
    assert (build.kind, build.set_by) == ("build", "ramp")
    assert build.target_load < 1.06 * typed
    assert plan.outline == build_outline(
        OutlineInputs(
            methodology=inputs.methodology,
            first_week=inputs.week,
            event_day=EVENT.day,
            reference_load=inputs.reference_load,
            fitness=inputs.fitness,
            ceilings=plan.ceilings,
            first_target=typed,
            first_target_as_typed=True,
        )
    )


def test_the_athletes_load_above_the_most_of_a_recovery_week_is_made() -> None:
    # A recovery week's most is its own target; the athlete may make it heavier.
    inputs = replace(reference_inputs(RECOVERY_MONDAY), brief_by="athlete")
    first = brief_reading(inputs).first
    assert (first.kind, first.most) == ("recovery", first.target)

    plan = made(with_brief(inputs, WeekBrief(load=1.1 * first.target)))

    assert plan.load_as_typed
    assert plan.outline.weeks[0].target_load == 1.1 * first.target


@pytest.mark.parametrize("by", ["athlete", "coach"])
def test_a_week_of_no_planned_days_refuses_a_load_whoever_filled_the_brief(by: BriefBy) -> None:
    # The A event on the week's Monday: no planned day, and nothing may be asked.
    inputs = replace(sports_inputs(), event=Event(name=EVENT.name, day=BUILD_MONDAY), brief_by=by)
    reading = brief_reading(inputs)
    assert (reading.first.planned_days, reading.first.most) == (0, 0.0)
    assert reading.limits.aims_at_nothing

    assert make_plan(with_brief(inputs, WeekBrief(load=1.0))) == BriefRefusal("load_above_most")


def test_what_a_brief_is_held_against_says_whether_the_week_aims_at_nothing() -> None:
    assert not brief_reading(sports_inputs()).limits.aims_at_nothing


# A brick of bike then run on Sunday, whose window of 07:00 to 10:00 allows every sport.
SUNDAY_BRICK: tuple[tuple[Weekday, BrickKind], ...] = (("sun", "bike_run"),)


def brick_inputs(before: Before | None) -> PlanInputs:
    """The reference build week of the three sports with a brick day on Sunday."""
    inputs = sports_inputs()
    return replace(
        inputs, preferences=replace(inputs.preferences, bricks=SUNDAY_BRICK), before=before
    )


def legs(plan: MadePlan) -> list[tuple[str, str, int]]:
    return [
        (one.day.strftime("%a"), one.sport, one.brick)
        for one in plan.built.week.sessions
        if one.brick is not None
    ]


def a_week_before(*, with_a_leg: bool) -> Before:
    """The reference week before (of rides, none a leg), or the same with its last session
    made the first leg of a brick."""
    before = reference_inputs(BUILD_MONDAY).before
    assert before is not None
    sessions = before.sessions
    if with_a_leg:
        sessions = (*sessions[:-1], replace(sessions[-1], brick=1))
    return replace(before, sessions=sessions)


def test_with_no_week_before_a_week_holds_no_brick() -> None:
    plan = made(brick_inputs(None))

    assert plan.bricks_asked == ()
    assert legs(plan) == []


def test_after_a_week_with_no_leg_a_week_holds_its_bricks() -> None:
    plan = made(brick_inputs(a_week_before(with_a_leg=False)))

    assert plan.bricks_asked == SUNDAY_BRICK
    assert legs(plan) == [("Sun", "bike", 1), ("Sun", "run", 2)]


def test_after_a_week_that_held_a_brick_a_week_holds_none() -> None:
    plan = made(brick_inputs(a_week_before(with_a_leg=True)))

    assert plan.bricks_asked == ()
    assert legs(plan) == []


def test_a_briefs_bricks_override_the_cadence_both_ways() -> None:
    asked = made(with_brief(brick_inputs(None), WeekBrief(bricks=SUNDAY_BRICK)))
    none = made(with_brief(brick_inputs(a_week_before(with_a_leg=False)), WeekBrief(bricks=())))

    assert asked.bricks_asked == SUNDAY_BRICK
    assert legs(asked) == [("Sun", "bike", 1), ("Sun", "run", 2)]
    assert none.bricks_asked == ()
    assert legs(none) == []


def test_a_brick_of_a_sport_not_planned_is_not_asked() -> None:
    inputs = replace(brick_inputs(a_week_before(with_a_leg=False)), sports=("bike", "swim"))

    plan = made(inputs)

    assert plan.bricks_asked == ()
    assert legs(plan) == []


def test_the_brief_a_week_is_built_with() -> None:
    wishes = brick_inputs(None).preferences
    plain = reference_inputs(BUILD_MONDAY).preferences
    rides = a_week_before(with_a_leg=False).sessions
    held = a_week_before(with_a_leg=True).sessions
    # No brief and no brick day: no brief at all, so the week is built as before.
    assert week_brief(None, plain, rides) is None
    assert week_brief(WeekBrief(), plain, rides) is None
    # No brief and a brick day: the bricks every second week, none at first.
    assert week_brief(None, wishes, None) == WeekBrief(bricks=())
    assert week_brief(None, wishes, rides) == WeekBrief(bricks=SUNDAY_BRICK)
    assert week_brief(None, wishes, held) == WeekBrief(bricks=())
    # A brief's own bricks stand; its other fields are kept as they are.
    assert week_brief(WeekBrief(bricks=()), wishes, rides) == WeekBrief(bricks=())
    assert week_brief(WeekBrief(load=300.0), wishes, rides) == WeekBrief(
        load=300.0, bricks=SUNDAY_BRICK
    )
    assert week_brief(WeekBrief(load=300.0), plain, rides) == WeekBrief(load=300.0, bricks=())


# --- what a brief is held against ---------------------------------------------------------------


def test_what_a_brief_of_the_made_up_athletes_week_is_held_against(tmp_path: Path) -> None:
    # The made-up athlete of `made_up_inputs`, with one key session a week in the
    # build: four weeks to the event, the first a build week of the base at place
    # 1 of the cycle of 2 build weeks and 1 recovery week. The progression asks 40 x
    # 1.05 = 42; the ramp of 4 from a fitness of 10 allows 7 (4 / c + 10) = 252.39
    # (`tests.planner.outlines`); the ceiling, the load of the intervals alone, is
    # under both, so it sets the week and is the most a brief may ask.
    inputs = made_up_inputs(
        tmp_path, {"per_week": {"min": 1, "max": 1}, "per_sport_max": {"bike": 1}}
    )

    reading = brief_reading(inputs)

    ceiling = reading.ceilings["base"]
    c = 1 - math.exp(-1 / 6)
    assert ceiling < 42.0 < 7 * (4 / c + 10)
    assert reading.first == FirstWeek(
        kind="build", planned_days=7, target=ceiling, set_by="ceiling", most=ceiling
    )
    assert reading.first_position == 0
    assert reading.outline.weeks[0].target_load == ceiling
    assert reading.limits.load_most == ceiling
    assert reading.limits.sports == ("bike",)
    assert reading.limits.planned_days == 7
    assert dict(reading.limits.days) == dict.fromkeys(WEEKDAYS, ("bike",))
    assert reading.limits.phase == inputs.methodology.phase("base")
    assert reading.bricks == ()
    # The week built with no brief: the intervals alone, the ceiling's load.
    assert isinstance(reading.built, BuiltWeek)
    assert [one.template_id for one in reading.built.week.sessions] == ["bike_made_up_intervals"]
    assert reading.built.load == ceiling
    assert reading.built == made(inputs).built


def test_what_a_brief_is_held_against_does_not_read_the_brief() -> None:
    inputs = sports_inputs()

    assert brief_reading(with_brief(inputs, A_BRIEF)) == brief_reading(inputs)


def test_the_bricks_a_week_holds_with_no_brief_are_read_with_it() -> None:
    assert brief_reading(brick_inputs(None)).bricks == ()
    reading = brief_reading(brick_inputs(a_week_before(with_a_leg=False)))
    assert reading.bricks == SUNDAY_BRICK
    assert isinstance(reading.built, BuiltWeek)
    assert any(one.brick is not None for one in reading.built.week.sessions)
    # A brick of a sport not planned is not among them.
    bike_and_swim = replace(brick_inputs(a_week_before(with_a_leg=False)), sports=("bike", "swim"))
    assert brief_reading(bike_and_swim).bricks == ()


# --- the athlete's own split (events, stage 3) -----------------------------------------------

# 20 %, 20 % and 60 % of the bike, the run and the swim, and the same as exact shares.
TOWARD_THE_SWIM: tuple[tuple[Sport, int], ...] = (("bike", 20), ("run", 20), ("swim", 60))
TOWARD_THE_SWIM_SHARES: dict[Sport, Fraction] = {
    "bike": Fraction(1, 5),
    "run": Fraction(1, 5),
    "swim": Fraction(3, 5),
}


def with_split(inputs: PlanInputs, split: Any) -> PlanInputs:
    return replace(inputs, split=split)


def test_a_plan_has_no_split_of_the_athletes_by_default() -> None:
    assert sports_inputs().split is None


@pytest.mark.parametrize(
    ("split", "match"),
    [
        # Not pairs of a sport and a whole percent.
        ([("bike", 20), ("run", 20), ("swim", 60)], "pairs of a sport and a whole percent"),
        ((), "pairs of a sport and a whole percent"),
        ((("bike", 20, 1), ("run", 20), ("swim", 60)), "pairs of a sport and a whole percent"),
        ((("bike", 20.0), ("run", 20), ("swim", 60)), "pairs of a sport and a whole percent"),
        ((("bike", True), ("run", 20), ("swim", 79)), "pairs of a sport and a whole percent"),
        ((("rowing", 20), ("run", 20), ("swim", 60)), "pairs of a sport and a whole percent"),
        # Not in the order bike, run, swim, or a sport twice.
        ((("run", 20), ("bike", 20), ("swim", 60)), "in the order bike, run, swim"),
        ((("bike", 20), ("bike", 20), ("swim", 60)), "in the order bike, run, swim"),
        # Not exactly the plan's three sports.
        ((("bike", 50), ("run", 50)), "every sport of the plan"),
        ((("bike", 100),), "every sport of the plan"),
        # What the rule of a split faults, with the rule's sentences.
        ((("bike", 33), ("run", 33), ("swim", 34)), "not on the split's steps"),
        ((("bike", 5), ("run", 35), ("swim", 60)), "below the least a sport keeps"),
        ((("bike", 50), ("run", 30), ("swim", 10)), "do not add up to the whole week"),
    ],
)
def test_a_split_no_plan_can_read_is_a_value_error(split: Any, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        with_split(sports_inputs(), split)


def test_a_split_of_the_plans_sports_is_taken() -> None:
    assert with_split(sports_inputs(), TOWARD_THE_SWIM).split == TOWARD_THE_SWIM
    assert with_split(sports_inputs(("bike",)), (("bike", 100),)).split == (("bike", 100),)


def test_the_default_split_as_the_athletes_makes_the_plan_none_makes() -> None:
    # 50 %, 30 % and 20 % are `SHARES` itself: every week the plan builds reads the
    # same shares, so the ceilings, the outline and the first week are the same.
    inputs = sports_inputs()
    own = made(with_split(inputs, (("bike", 50), ("run", 30), ("swim", 20))))
    plain = made(inputs)

    assert (own.ceilings, own.outline, own.built) == (plain.ceilings, plain.outline, plain.built)


def test_the_athletes_split_is_read_by_the_ceilings_and_the_first_week() -> None:
    inputs = with_split(sports_inputs(), TOWARD_THE_SWIM)

    plan = made(inputs)

    assert plan.ceilings == ceilings(
        methodology=inputs.methodology,
        template=inputs.template,
        limits=inputs.limits,
        preferences=inputs.preferences,
        snapshot=inputs.snapshot,
        levels=inputs.levels,
        sports=EVERY,
        shares=TOWARD_THE_SWIM_SHARES,
    )
    # The first week is the builder's with those shares on the outline's week.
    assert plan.built == build_week(
        WeekInputs(
            methodology=inputs.methodology,
            week=plan.outline.weeks[0],
            windows=inputs.windows,
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
            levels=inputs.levels,
            fitness_before=inputs.fitness,
            before=() if inputs.before is None else inputs.before.sessions,
            sports=EVERY,
            shares=TOWARD_THE_SWIM_SHARES,
        )
    )
    # Which is not the week with no split of the athlete's: the split is read.
    assert plan.built != made(sports_inputs()).built


def test_a_briefs_split_comes_before_the_athletes_in_the_first_week_and_not_in_the_ceilings() -> (
    None
):
    # The brief sets the load, 400, and a split of its own: the first week is the one
    # the brief makes with no split of the athlete's, while the ceilings, which read no
    # brief, are the athlete's.
    own = made(with_brief(with_split(sports_inputs(), TOWARD_THE_SWIM), A_BRIEF))
    plain = made(with_brief(sports_inputs(), A_BRIEF))

    assert own.built == plain.built
    assert own.ceilings == made(with_split(sports_inputs(), TOWARD_THE_SWIM)).ceilings
    # And the athlete's split moves them here, so the two above are not the same by chance.
    assert own.ceilings != plain.ceilings


def test_the_shares_a_week_aims_at_with_no_brief_say_whose_they_are() -> None:
    # Without a split of the athlete's, `SHARES` of the three sports: 0.5, 0.3, 0.2.
    plain = brief_reading(sports_inputs())
    assert dict(plain.shares) == {
        "bike": Fraction(1, 2),
        "run": Fraction(3, 10),
        "swim": Fraction(1, 5),
    }
    assert plain.shares_by == "default"
    # Of the bike and the swim alone, rescaled: 0.5 / 0.7 = 5 / 7 and 0.2 / 0.7 = 2 / 7.
    two = brief_reading(sports_inputs(("bike", "swim")))
    assert dict(two.shares) == {"bike": Fraction(5, 7), "swim": Fraction(2, 7)}
    assert two.shares_by == "default"
    # With one: 20 / 100, 20 / 100 and 60 / 100.
    own = brief_reading(with_split(sports_inputs(), TOWARD_THE_SWIM))
    assert dict(own.shares) == TOWARD_THE_SWIM_SHARES
    assert own.shares_by == "athlete"
    assert own.built == made(with_split(sports_inputs(), TOWARD_THE_SWIM)).built


# --- the events near the plan's weeks (step 15 of stage 3, part 2) ----------------------------

# A C event on the Wednesday of the reference build week, 10 February 2027.
C_EVENT = EventDay(day=date(2027, 2, 10), priority="C")
# The plan's own A event, as every week the plan builds takes it.
A_EVENT = EventDay(day=reference.EVENT_DAY, priority="A")


def with_events(inputs: PlanInputs, *events: EventDay) -> PlanInputs:
    """The inputs with `events`, the day of each B or C event among them closed."""
    shut = {one.day for one in events if one.priority in ("B", "C")}
    windows = {day: () if day in shut else tuple(of_day) for day, of_day in inputs.windows.items()}
    return replace(inputs, windows=windows, events=events)


def test_every_week_takes_the_plans_events_and_its_own_a_event_once() -> None:
    plain = reference_inputs(BUILD_MONDAY)
    assert events_of(plain) == (A_EVENT,)
    assert events_of(with_events(plain, C_EVENT)) == (C_EVENT, A_EVENT)
    # Given among the events already, it is not given twice.
    assert events_of(with_events(plain, A_EVENT, C_EVENT)) == (A_EVENT, C_EVENT)
    # With no A event, the plan's events alone.
    assert events_of(replace(with_events(plain, C_EVENT), event=None)) == (C_EVENT,)
    assert events_of(replace(plain, event=None)) == ()


def test_the_outline_takes_the_events_and_the_week_them_with_the_a_event() -> None:
    inputs = with_events(reference_inputs(BUILD_MONDAY), C_EVENT)

    plan = made(inputs)

    assert plan.outline == build_outline(
        OutlineInputs(
            methodology=reference.polarized(),
            first_week=week_of(BUILD_MONDAY),
            event_day=reference.EVENT_DAY,
            reference_load=inputs.reference_load,
            fitness=inputs.fitness,
            ceilings=plan.ceilings,
            first_position=0,
            events=(C_EVENT,),
        )
    )
    # Wednesday weighs nothing, so the week aims at six sevenths of the plain one.
    plain = made(reference_inputs(BUILD_MONDAY))
    assert plan.outline.weeks[0].target_load == pytest.approx(
        plain.outline.weeks[0].target_load * 6 / 7
    )
    assert plan.built == build_week(
        WeekInputs(
            methodology=reference.polarized(),
            week=plan.outline.weeks[0],
            windows=inputs.windows,
            limits=inputs.limits,
            preferences=inputs.preferences,
            snapshot=inputs.snapshot,
            levels=inputs.levels,
            fitness_before=inputs.fitness,
            before=() if inputs.before is None else inputs.before.sessions,
            events=(C_EVENT, A_EVENT),
        )
    )
    assert brief_reading(inputs).built == plan.built
    # The ceilings read no event.
    assert plan.ceilings == plain.ceilings


def test_a_plan_whose_a_event_is_among_its_events_is_the_plan_without_that_copy() -> None:
    inputs = with_events(reference_inputs(BUILD_MONDAY), C_EVENT)

    plan = made(inputs)
    copied = made(replace(inputs, events=(A_EVENT, C_EVENT)))

    assert (copied.ceilings, copied.outline, copied.built, copied.empty_phases) == (
        plan.ceilings,
        plan.outline,
        plan.built,
        plan.empty_phases,
    )


@pytest.mark.parametrize("events", [[C_EVENT], (date(2027, 2, 10),), None])
def test_plan_events_that_are_not_a_tuple_of_event_days_are_refused(events: Any) -> None:
    with pytest.raises(ValueError, match="tuple of EventDay"):
        replace(reference_inputs(BUILD_MONDAY), events=events)


def test_windows_on_a_c_events_day_of_the_plan_are_refused() -> None:
    # The reference template has a window on Wednesday.
    with pytest.raises(ValueError, match="no window"):
        replace(reference_inputs(BUILD_MONDAY), events=(C_EVENT,))
