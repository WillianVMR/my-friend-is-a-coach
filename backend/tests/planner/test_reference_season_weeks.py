"""The reference weeks of the triathlete with a season of two A events (spec 11.3):
`tests.planner.reference`, `SEASON_TRIATHLETE`.

She is the triathlete exactly as she is (`test_reference_triathlon_weeks.py`), with
one more A event, already run on Sunday 3 January 2027, the day before her plan's
first week, besides her A event on Sunday 28 March 2027 (step 17 of stage 3, part 1).
She has no B or C event and no marker goal.

Her calendar is the triathlete's: the base 4 to 18 January, the build 25 January to 8
March, the taper 15 and 22 March, the places counted back from the taper. The week of
4 January has the place (3 - 10) mod 4 = 1 counted back, a build place, but it comes
after an A event, so it is a recovery week whatever its place (the athlete's pick 3
of 2026-12-10, `after_an_a_event`); every week after it keeps its counted place, so
from the week of 11 January on her weeks' kinds are the triathlete's.

Worked out by hand from the Polarized file's cycle (each build week 6% above the last
build week, a recovery week at 65% of it, the taper 65% then 45% of it) and her
reference load of 450, every target set by the progression (the ramp's and the
ceiling's candidates stay above it):

- 4 January, recovery: 450 x 0.65 = 292.5;
- 11 January, build: 450 x 1.06 = 477; 18 January, recovery: 477 x 0.65 = 310.05;
- the build weeks of 25 January, 1 and 8 February: 505.62, 535.9572, 568.114632; the
  recovery week of 15 February: 568.114632 x 0.65 = 369.2745108;
- the build weeks of 22 February, 1 and 8 March: 602.20150992, 638.3336005152,
  676.633616546112;
- the taper: 676.633616546112 x 0.65 = 439.8118507549728, then the event's week, 6
  planned days of 7: 676.633616546112 x 0.45 x 6 / 7 = 260.98725209635748.

The triathlete's first week is a build week at 450 x 1.06 = 477, so every target of
hers from 11 January on is the triathlete's same week's divided by 1.06: one build step
fewer, the first week's having been a recovery week. Her fitness before each week from
11 January on is below the triathlete's, after a lighter first week, and the ramp sets
none of her targets.
"""

import json
from datetime import date
from functools import cache
from typing import Any

import pytest

from app.planner.events import after_an_a_event
from app.planner.week import BuiltWeek
from app.validation.outline import validate_outline
from app.validation.week import validate_week
from tests.planner.reference import (
    ATHLETES,
    EVENT_DAY,
    EVENTS,
    FIRST_MONDAY,
    MARKER_TRIATHLETE,
    SEASON_A_EVENT_DAY,
    SEASON_FIXTURE,
    SEASON_TRIATHLETE,
    TRIATHLETE,
    Planned,
    context_of,
    fixture,
    outline,
    phase_ceilings,
    plan,
    polarized,
    reference_weeks,
    shown,
)
from tests.planner.test_reference_weeks import differences

TARGETS = [
    292.5,
    477.0,
    310.05,
    505.62,
    535.9572,
    568.114632,
    369.2745108,
    602.20150992,
    638.3336005152,
    676.633616546112,
    439.8118507549728,
    260.98725209635748,
]
KINDS = [
    "recovery",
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


@cache
def weeks() -> tuple[Planned, ...]:
    return reference_weeks(SEASON_TRIATHLETE)


def built_of(planned: Planned) -> BuiltWeek:
    assert isinstance(planned.answer, BuiltWeek), planned.answer
    return planned.answer


def stored() -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads(SEASON_FIXTURE.read_text(encoding="utf-8"))
    return data


# --- who she is ----------------------------------------------------------------------------


def test_she_is_the_triathlete_with_an_a_event_the_day_before_her_first_week() -> None:
    for field in (
        "snapshot",
        "template",
        "limits",
        "preferences",
        "levels",
        "sports",
        "reference_load",
        "fitness",
        "file",
        "doubles",
        "goal",
        "distance",
        "first_monday",
    ):
        assert getattr(SEASON_TRIATHLETE, field) == getattr(TRIATHLETE, field), field
    assert [(one.day, one.priority, one.light_days) for one in SEASON_TRIATHLETE.events] == [
        (date(2027, 1, 3), "A", 0)
    ]
    assert SEASON_A_EVENT_DAY.weekday() == 6
    assert (FIRST_MONDAY - SEASON_A_EVENT_DAY).days == 1
    assert SEASON_TRIATHLETE.goal is None
    assert SEASON_TRIATHLETE.fixture.name == "reference_season_weeks.json"


def test_she_stands_last_the_fourteenth_and_no_other_has_an_a_event_before_her_plan() -> None:
    assert len(ATHLETES) == 14
    assert ATHLETES[-1] is SEASON_TRIATHLETE
    assert ATHLETES[-2] is MARKER_TRIATHLETE
    for athlete in ATHLETES[:-1]:
        assert all(one.priority != "A" for one in athlete.events), athlete.name


# --- her outline ---------------------------------------------------------------------------


def test_her_outline_is_the_triathletes_phases_with_a_recovery_week_first() -> None:
    hers = outline(phase_ceilings(SEASON_TRIATHLETE), SEASON_TRIATHLETE)
    triathletes = outline(phase_ceilings(TRIATHLETE), TRIATHLETE)
    assert hers.phases == triathletes.phases
    assert [one.week.first_day for one in hers.weeks] == [
        one.week.first_day for one in triathletes.weeks
    ]
    assert [one.kind for one in hers.weeks] == KINDS
    # From the second week on, the triathlete's kinds: the weeks keep their counted places.
    assert [one.kind for one in hers.weeks[1:]] == [one.kind for one in triathletes.weeks[1:]]
    assert triathletes.weeks[0].kind == "build"
    assert after_an_a_event(SEASON_TRIATHLETE.events, hers.weeks[0].week)
    assert not after_an_a_event(SEASON_TRIATHLETE.events, hers.weeks[1].week)
    assert validate_outline(hers, polarized(), SEASON_TRIATHLETE.fitness) == []


def test_her_targets_are_worked_out_by_hand_every_one_set_by_the_progression() -> None:
    hers = outline(phase_ceilings(SEASON_TRIATHLETE), SEASON_TRIATHLETE)
    assert [one.target_load for one in hers.weeks] == pytest.approx(TARGETS)
    assert {one.set_by for one in hers.weeks} == {"progression"}
    assert [one.planned_days for one in hers.weeks] == [7] * 11 + [6]


def test_from_her_second_week_each_target_is_one_build_step_below_the_triathletes() -> None:
    hers = outline(phase_ceilings(SEASON_TRIATHLETE), SEASON_TRIATHLETE).weeks
    triathletes = outline(phase_ceilings(TRIATHLETE), TRIATHLETE).weeks
    # Her first week differs in kind: a recovery week at 292.5, hers, against a build
    # week at 477, the triathlete's.
    assert triathletes[0].target_load == pytest.approx(477.0)
    for one, other in zip(hers[1:], triathletes[1:], strict=True):
        assert one.target_load * 1.06 == pytest.approx(other.target_load)
    # Her second week aims where the triathlete's first did.
    assert hers[1].target_load == pytest.approx(triathletes[0].target_load)


def test_after_a_lighter_first_week_her_fitness_stays_below_the_triathletes() -> None:
    hers = plan(SEASON_TRIATHLETE)
    triathletes = plan(TRIATHLETE)
    assert hers[0].fitness_before == triathletes[0].fitness_before == 60.0
    for one, other in zip(hers[1:], triathletes[1:], strict=True):
        assert one.fitness_before < other.fitness_before


# --- her weeks -----------------------------------------------------------------------------


def test_her_reference_weeks_are_the_two_after_the_event_then_the_triathletes_three() -> None:
    assert [
        (one.which, one.outline_week.week.first_day, one.outline_week.phase, one.outline_week.kind)
        for one in weeks()
    ] == [
        ("after_event", date(2027, 1, 4), "base", "recovery"),
        ("next", date(2027, 1, 11), "base", "build"),
        ("build", date(2027, 2, 8), "build", "build"),
        ("recovery", date(2027, 2, 15), "build", "recovery"),
        ("event", date(2027, 3, 22), "taper", "taper"),
    ]
    triathletes = [
        (one.which, one.outline_week.week.first_day) for one in reference_weeks(TRIATHLETE)
    ]
    assert [
        (one.which, one.outline_week.week.first_day)
        for one in weeks()
        if one.which not in ("after_event", "next")
    ] == triathletes


def test_every_week_takes_both_a_events_and_passes_the_checks() -> None:
    for one in plan(SEASON_TRIATHLETE):
        assert one.inputs.events == (*SEASON_TRIATHLETE.events, *EVENTS)
        assert [day.day for day in one.inputs.events] == [SEASON_A_EVENT_DAY, EVENT_DAY]
        assert validate_week(built_of(one).week, context_of(one.inputs)) == []


def test_her_first_week_holds_what_a_recovery_week_of_the_base_holds() -> None:
    first = plan(SEASON_TRIATHLETE)[0]
    sessions = built_of(first).week.sessions
    keys = [one for one in sessions if one.key]
    # One key session, the cycle's first template at the triathlete's level, as her first
    # week; and as the triathlete's recovery week of the base (18 January), no session
    # called long.
    assert [(one.template_id, one.level) for one in keys] == [("bike_short_intervals", 2)]
    assert all(one.reason != "long" for one in sessions)
    triathletes_recovery = plan(TRIATHLETE)[2]
    assert triathletes_recovery.outline_week.kind == "recovery"
    other = built_of(triathletes_recovery).week.sessions
    assert sum(one.key for one in other) == 1
    assert all(one.reason != "long" for one in other)
    # Her load stays within her target of 292.5.
    assert built_of(first).load <= TARGETS[0]
    assert not built_of(first).above_target


def test_nothing_on_the_monday_beside_the_events_day_and_no_hard_row_broken() -> None:
    first = plan(SEASON_TRIATHLETE)[0]
    sessions = built_of(first).week.sessions
    assert all(one.day != FIRST_MONDAY for one in sessions)
    context = context_of(first.inputs)
    assert SEASON_A_EVENT_DAY in {one.day for one in context.events}
    violations = validate_week(built_of(first).week, context)
    assert [one for one in violations if one.invariant == "W-HARDROW"] == []
    assert violations == []


def test_her_second_week_is_a_build_week_of_the_base_with_the_triathletes_keys() -> None:
    second = plan(SEASON_TRIATHLETE)[1]
    assert (second.outline_week.phase, second.outline_week.kind) == ("base", "build")
    keys = [one.template_id for one in built_of(second).week.sessions if one.key]
    triathletes = [
        one.template_id for one in built_of(plan(TRIATHLETE)[1]).week.sessions if one.key
    ]
    assert keys == triathletes == ["run_short_intervals", "swim_short_intervals"]


# --- her file and her lines ----------------------------------------------------------------


def test_the_plan_built_anew_equals_the_stored_file() -> None:
    # The file is written by `python -m tests.planner.reference --write`; a
    # difference fails until it is written anew on purpose, with the reason
    # in the commit message (spec 11.3).
    text = SEASON_FIXTURE.read_text(encoding="utf-8")
    assert differences(json.loads(text), fixture(SEASON_TRIATHLETE)) == []
    # In the form `--write` writes: indented by two, a newline at the end.
    assert text == json.dumps(json.loads(text), indent=2) + "\n"


def test_her_weeks_write_the_keys_the_triathletes_write_and_nothing_more() -> None:
    triathletes: list[dict[str, Any]] = json.loads(TRIATHLETE.fixture.read_text(encoding="utf-8"))
    week_keys = list(triathletes[0])
    session_keys = list(triathletes[0]["sessions"][0])
    for week in stored():
        assert list(week) == week_keys
        for session in week["sessions"]:
            assert list(session) == session_keys
    assert [week["which"] for week in stored()] == [
        "after_event",
        "next",
        "build",
        "recovery",
        "event",
    ]


def test_no_other_athletes_file_names_a_week_after_an_event() -> None:
    for athlete in ATHLETES[:-1]:
        for week in json.loads(athlete.fixture.read_text(encoding="utf-8")):
            assert week["which"] not in ("after_event", "next"), athlete.name


def test_her_lines_name_her_first_week_for_what_it_is() -> None:
    lines = shown(SEASON_TRIATHLETE).splitlines()
    assert lines[0].startswith(
        "After event week, Mon 4 Jan to Sun 10 Jan 2027: base phase, recovery week; "
        "target 292.5 (progression)"
    )
    assert "  After the A event on Sun 3 Jan: a recovery week" in lines
    assert any(line.startswith("Next week, Mon 11 Jan to Sun 17 Jan 2027") for line in lines)
    whole = lines[lines.index("The whole plan:") + 1 :]
    assert whole[0].endswith("  after an A event")
    assert not any(line.endswith("  after an A event") for line in whole[1:])


def test_the_triathletes_lines_say_no_a_event_before_her_plan() -> None:
    text = shown(TRIATHLETE)
    assert "After the A event" not in text
    assert "after an A event" not in text
