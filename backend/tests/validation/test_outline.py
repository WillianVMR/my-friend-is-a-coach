"""The outline's checks: W-RAMP, B-RECOVERY, B-TAPER and P-PHASES (spec 11.1).

Every outline here is made by hand, so that the checks are seen to find faults
the builder would not make. The made-up file holds a ramp of at most 4 a week
and a recovery week at least every 3 weeks unless a test changes it; how a
week moves fitness is worked out in `tests.planner.outlines`. Every number is
made up.
"""

from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.methodology.loader import LoadedMethodology
from app.validation.outline import validate_outline
from app.validation.violation import Violation, Where, case_of
from tests.planner.outlines import (
    C,
    gain,
    loaded,
    monday,
    no_ramp,
    outline,
    outline_week,
    phase,
    set_rule,
    sunday,
)


def only(found: list[Violation], invariant: str) -> list[tuple[Any, ...]]:
    """The violations of one invariant, each as (case, where, measured, bound)."""
    return [
        (one.case, one.where, one.measured, one.bound)
        for one in found
        if one.invariant == invariant
    ]


def on(day: date) -> Where:
    """Where a phase starts or ends: the day, in its week."""
    return Where(day - timedelta(days=day.weekday()), day)


def base_weeks(*kinds_and_targets: tuple[str, float]) -> tuple[Any, ...]:
    return tuple(
        outline_week(n, "base", kind, target)  # type: ignore[arg-type]  # a kind of the table
        for n, (kind, target) in enumerate(kinds_and_targets)
    )


# --- the table of cases -----------------------------------------------------------------


def test_the_new_cases_have_their_units() -> None:
    assert case_of("B-RECOVERY", "too_many_build_weeks").unit == "weeks"
    assert case_of("B-TAPER", "not_below_week_before").unit == "load"
    for name in (
        "no_phase",
        "first_not_at_start",
        "not_contiguous",
        "not_on_monday",
        "out_of_order",
        "last_not_at_end",
        "week_not_in_its_phase",
    ):
        assert case_of("P-PHASES", name).unit is None


# --- W-RAMP -----------------------------------------------------------------------------


def test_a_week_within_the_ramp_passes(tmp_path: Path) -> None:
    # 280 a week is 40 a day, the fitness: a gain of c (280 / 7 - 40) = 0.
    made = outline((phase("base", monday(0), sunday(0)),), outline_week(0, target=280.0))

    assert only(validate_outline(made, loaded(tmp_path), 40.0), "W-RAMP") == []


def test_a_week_above_the_ramp_fails_with_its_gain(tmp_path: Path) -> None:
    # 500 a week from 40: c (500 / 7 - 40) = 0.1535... x 31.428... = 4.824..., over 4.
    made = outline((phase("base", monday(0), sunday(0)),), outline_week(0, target=500.0))

    assert only(validate_outline(made, loaded(tmp_path), 40.0), "W-RAMP") == [
        ("above_max", Where(monday(0)), pytest.approx(C * (500 / 7 - 40)), 4)
    ]


def test_the_ramp_carries_fitness_from_week_to_week(tmp_path: Path) -> None:
    # Week 0 at 280 + 28 / c raises 40 by exactly 4, to 44; week 1 at
    # 7 x 44 + 28 / c raises 44 by exactly 4 too. From 40, week 1 would gain
    # 4 + 4c and fail.
    first = 280 + 28 / C
    second = 7 * 44 + 28 / C
    made = outline(
        (phase("base", monday(0), sunday(1)),),
        outline_week(0, target=first),
        outline_week(1, target=second),
    )

    assert only(validate_outline(made, loaded(tmp_path), 40.0), "W-RAMP") == []


def test_the_ramp_spreads_a_short_weeks_load_over_its_planned_days(tmp_path: Path) -> None:
    # An event on Thursday: 600 over Monday to Wednesday from 40 gains
    # slope(3) 600 + drift 40 = ((e^(-4/42) - e^(-1/6)) / 3) 600 - (1 - e^(-1/6)) 40
    # = 12.53... - 6.14... = 6.39..., over 4. Spread over seven days it would be
    # c (600 / 7 - 40) = 7.01...
    event = monday(0) + timedelta(days=3)
    made = outline(
        (phase("base", monday(0), event),),
        outline_week(0, target=600.0, planned_days=3),
        event_day=event,
    )

    assert only(validate_outline(made, loaded(tmp_path), 40.0), "W-RAMP") == [
        ("above_max", Where(monday(0)), pytest.approx(gain(40, 600, 3)), 4)
    ]


def test_a_phase_without_a_ramp_checks_none(tmp_path: Path) -> None:
    made = outline((phase("base", monday(0), sunday(0)),), outline_week(0, target=5_000.0))

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "W-RAMP") == []


def test_each_week_reads_the_ramp_of_its_own_phase(tmp_path: Path) -> None:
    # The build phase allows 8; 500 from 40 gains 4.824..., over the base's 4.
    def change(data: dict[str, Any]) -> None:
        constraints = [
            one for one in data["constraints"] if one["rule"] != "max_fitness_ramp_per_week"
        ]
        data["phases"]["build"] = {
            "weeks": 1,
            "constraints": [*constraints, {"rule": "max_fitness_ramp_per_week", "value": 8}],
        }

    made = outline((phase("build", monday(0), sunday(0)),), outline_week(0, "build", target=500.0))

    assert only(validate_outline(made, loaded(tmp_path, change), 40.0), "W-RAMP") == []


# --- B-RECOVERY -------------------------------------------------------------------------


def test_build_weeks_broken_by_recovery_pass(tmp_path: Path) -> None:
    made = outline(
        (phase("base", monday(0), sunday(4)),),
        *base_weeks(
            ("build", 100), ("build", 105), ("recovery", 70), ("build", 110), ("build", 115)
        ),
    )

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-RECOVERY") == []


def test_three_build_weeks_in_a_row_fail_at_the_third(tmp_path: Path) -> None:
    # A recovery week at least every 3 weeks: the third build week in a row is
    # at fault. A run of 4 is reported once, there; measured is the run's length,
    # 4, and bound the most build weeks in a row the rule leaves room for,
    # 3 - 1 = 2.
    made = outline(
        (phase("base", monday(0), sunday(4)),),
        *base_weeks(
            ("build", 100), ("build", 105), ("build", 110), ("build", 115), ("recovery", 80)
        ),
    )

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-RECOVERY") == [
        ("too_many_build_weeks", Where(monday(2)), 4, 2)
    ]
    assert case_of("B-RECOVERY", "too_many_build_weeks").sentence == (
        "Too many build weeks in a row: this week is one more than the methodology "
        "allows without a recovery week."
    )


def test_two_runs_are_each_reported_once(tmp_path: Path) -> None:
    # Two runs of 3 build weeks, each at fault at its third week: measured 3,
    # bound 3 - 1 = 2.
    made = outline(
        (phase("base", monday(0), sunday(6)),),
        *base_weeks(
            ("build", 100),
            ("build", 105),
            ("build", 110),
            ("recovery", 77),
            ("build", 115),
            ("build", 120),
            ("build", 125),
        ),
    )

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-RECOVERY") == [
        ("too_many_build_weeks", Where(monday(2)), 3, 2),
        ("too_many_build_weeks", Where(monday(6)), 3, 2),
    ]


def test_a_taper_week_ends_a_run_of_build_weeks(tmp_path: Path) -> None:
    made = outline(
        (phase("base", monday(0), sunday(4)),),
        *base_weeks(("build", 100), ("build", 105), ("taper", 70), ("build", 110), ("build", 115)),
    )

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-RECOVERY") == []


def test_the_value_is_that_of_the_phase_of_the_week_at_fault(tmp_path: Path) -> None:
    # The build phase allows a recovery week every 4: two base build weeks then
    # two build-phase build weeks make a run of 4; at the third week the run is
    # 3, under the build phase's 4, and at the fourth it reaches 4. measured is
    # the run's 4 and bound the build phase's room, 4 - 1 = 3.
    def change(data: dict[str, Any]) -> None:
        no_ramp(data)
        constraints = [one for one in data["constraints"] if one["rule"] != "recovery_week_every"]
        data["phases"]["build"] = {
            "weeks": 2,
            "constraints": [*constraints, {"rule": "recovery_week_every", "value": 4}],
        }

    made = outline(
        (phase("base", monday(0), sunday(1)), phase("build", monday(2), sunday(3))),
        outline_week(0, "base", "build", 100),
        outline_week(1, "base", "build", 105),
        outline_week(2, "build", "build", 110),
        outline_week(3, "build", "build", 115),
    )

    assert only(validate_outline(made, loaded(tmp_path, change), 40.0), "B-RECOVERY") == [
        ("too_many_build_weeks", Where(monday(3)), 4, 3)
    ]


def test_a_phase_without_the_rule_checks_none(tmp_path: Path) -> None:
    def change(data: dict[str, Any]) -> None:
        no_ramp(data)
        set_rule(data, "recovery_week_every")

    made = outline(
        (phase("base", monday(0), sunday(3)),),
        *base_weeks(("build", 100), ("build", 105), ("build", 110), ("build", 115)),
    )

    assert only(validate_outline(made, loaded(tmp_path, change), 40.0), "B-RECOVERY") == []


# --- B-TAPER ----------------------------------------------------------------------------


def taper_outline(*targets: tuple[str, float]) -> Any:
    return outline((phase("base", monday(0), sunday(len(targets) - 1)),), *base_weeks(*targets))


def test_a_falling_taper_passes(tmp_path: Path) -> None:
    made = taper_outline(("build", 100), ("taper", 75), ("taper", 50))

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == []


def test_a_taper_week_not_below_the_week_before_fails(tmp_path: Path) -> None:
    # The first taper week equals the build week before it; the second rises.
    made = taper_outline(("build", 100), ("taper", 100), ("taper", 50), ("taper", 60))

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == [
        ("not_below_week_before", Where(monday(1)), 100, 100),
        ("not_below_week_before", Where(monday(3)), 60, 50),
    ]


def test_a_taper_week_below_by_no_more_than_the_allowance_fails(tmp_path: Path) -> None:
    # 1e-9 is the allowance: 100 - 5e-10 is not below 100 by more than it.
    made = taper_outline(("build", 100), ("taper", 100 - 5e-10))

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == [
        ("not_below_week_before", Where(monday(1)), 100 - 5e-10, 100)
    ]


def test_two_zeros_in_a_row_pass(tmp_path: Path) -> None:
    made = taper_outline(("build", 100), ("taper", 0), ("taper", 0))
    zeros = taper_outline(("build", 0), ("taper", 0))

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == []
    assert only(validate_outline(zeros, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == []


def test_the_first_taper_week_is_not_held_against_a_recovery_week_before_it(
    tmp_path: Path,
) -> None:
    # A recovery week before a taper comes only after an A event (step 17 of stage 3,
    # pick 3); the taper week is the file's factor of the last build load, held below
    # it by the file's own checks, so it is not compared with the recovery week.
    made = taper_outline(("recovery", 70), ("taper", 70))
    above = taper_outline(("build", 100), ("recovery", 65), ("taper", 70))

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == []
    assert only(validate_outline(above, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == []


def test_a_second_taper_week_is_still_held_against_the_first_after_a_recovery_week(
    tmp_path: Path,
) -> None:
    # Week 1 follows a recovery week and is not compared; week 2 is not below week 1.
    made = taper_outline(("recovery", 65), ("taper", 70), ("taper", 70))

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == [
        ("not_below_week_before", Where(monday(2)), 70, 70)
    ]


def test_a_taper_week_not_below_a_build_week_before_it_is_still_reported(
    tmp_path: Path,
) -> None:
    made = taper_outline(("recovery", 65), ("build", 100), ("taper", 100))

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == [
        ("not_below_week_before", Where(monday(2)), 100, 100)
    ]


def test_a_taper_week_first_in_the_outline_has_nothing_to_be_below(tmp_path: Path) -> None:
    made = taper_outline(("taper", 100))

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == []


# B-TAPER with weighed weeks (step 15 of stage 3, part 2): the checker's ruling of
# 2026-12-09 compares a week with weights by target x planned days / its weights
# added up, and leaves out a week whose weights add up to 0.

# A Saturday B event with three lighter days at 0.5: the weights add up to 4.5.
SATURDAY_B = (1.0, 1.0, 0.5, 0.5, 0.5, 0.0, 1.0)
# Every day at half: the weights add up to 3.5, half of the planned days.
HALF = (0.5,) * 7
NOTHING = (0.0,) * 7


def test_a_week_before_the_taper_lowered_by_its_events_is_compared_without_them(
    tmp_path: Path,
) -> None:
    # 60 x 7 / 4.5 = 93.33...: the taper week of 75 is below it, though above 60.
    made = outline(
        (phase("base", monday(0), sunday(1)),),
        outline_week(0, "base", "build", 60, weights=SATURDAY_B),
        outline_week(1, "base", "taper", 75),
    )

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == []


def test_a_weighed_taper_week_is_compared_and_measured_without_its_events(
    tmp_path: Path,
) -> None:
    # 60 x 7 / 3.5 = 120, not below the build week's 100; 40 x 7 / 3.5 = 80 is.
    made = outline(
        (phase("base", monday(0), sunday(1)),),
        outline_week(0, "base", "build", 100),
        outline_week(1, "base", "taper", 60, weights=HALF),
    )
    falls = outline(
        (phase("base", monday(0), sunday(1)),),
        outline_week(0, "base", "build", 100),
        outline_week(1, "base", "taper", 40, weights=HALF),
    )

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == [
        ("not_below_week_before", Where(monday(1)), 120, 100)
    ]
    assert only(validate_outline(falls, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == []


def test_a_week_whose_days_weigh_nothing_is_left_out_and_its_neighbours_compared(
    tmp_path: Path,
) -> None:
    # Week 1 weighs nothing and is passed over: week 2 is held against week 0.
    made = outline(
        (phase("base", monday(0), sunday(2)),),
        outline_week(0, "base", "build", 100),
        outline_week(1, "base", "taper", 0, weights=NOTHING),
        outline_week(2, "base", "taper", 110),
    )
    falls = outline(
        (phase("base", monday(0), sunday(2)),),
        outline_week(0, "base", "build", 100),
        outline_week(1, "base", "taper", 0, weights=NOTHING),
        outline_week(2, "base", "taper", 80),
    )

    assert only(validate_outline(made, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == [
        ("not_below_week_before", Where(monday(2)), 110, 100)
    ]
    assert only(validate_outline(falls, loaded(tmp_path, no_ramp), 40.0), "B-TAPER") == []


# --- P-PHASES ---------------------------------------------------------------------------


def two_phases_weeks() -> tuple[Any, ...]:
    return (
        outline_week(0, "base"),
        outline_week(1, "base"),
        outline_week(2, "build"),
        outline_week(3, "build"),
    )


def phases_found(made: Any, methodology: LoadedMethodology) -> list[tuple[Any, ...]]:
    return [
        (case, where)
        for case, where, _, _ in only(validate_outline(made, methodology, 40.0), "P-PHASES")
    ]


def test_contiguous_phases_in_order_to_the_last_sunday_pass(tmp_path: Path) -> None:
    made = outline(
        (phase("base", monday(0), sunday(1)), phase("build", monday(2), sunday(3))),
        *two_phases_weeks(),
    )

    assert phases_found(made, loaded(tmp_path, no_ramp)) == []


def test_an_outline_with_no_phase_fails_and_so_does_each_week(tmp_path: Path) -> None:
    made = outline((), outline_week(0), outline_week(1))

    assert phases_found(made, loaded(tmp_path, no_ramp)) == [
        ("no_phase", Where(monday(0))),
        ("week_not_in_its_phase", Where(monday(0))),
        ("week_not_in_its_phase", Where(monday(1))),
    ]


def test_a_first_phase_that_starts_before_the_first_monday_fails(tmp_path: Path) -> None:
    made = outline(
        (phase("base", monday(-1), sunday(1)), phase("build", monday(2), sunday(3))),
        *two_phases_weeks(),
    )

    assert phases_found(made, loaded(tmp_path, no_ramp)) == [("first_not_at_start", on(monday(-1)))]


def test_a_gap_between_phases_fails_at_the_later(tmp_path: Path) -> None:
    # The base ends on Saturday; the build starts on Monday.
    made = outline(
        (
            phase("base", monday(0), sunday(1) - timedelta(days=1)),
            phase("build", monday(2), sunday(3)),
        ),
        *two_phases_weeks(),
    )

    assert phases_found(made, loaded(tmp_path, no_ramp)) == [("not_contiguous", on(monday(2)))]


def test_phases_that_overlap_fail_at_the_later(tmp_path: Path) -> None:
    # The build starts on the base's last day, a Sunday. A Sunday is not a
    # Monday, and phases change on Mondays, so the same day also fails that way.
    made = outline(
        (phase("base", monday(0), sunday(1)), phase("build", sunday(1), sunday(3))),
        *two_phases_weeks(),
    )

    assert phases_found(made, loaded(tmp_path, no_ramp)) == [
        ("not_contiguous", on(sunday(1))),
        ("not_on_monday", on(sunday(1))),
    ]


def test_a_phase_after_the_first_that_starts_on_another_day_than_monday_fails(
    tmp_path: Path,
) -> None:
    # The base ends on the Tuesday of week 2 and the build starts the next day,
    # a Wednesday: contiguous, and week 2's Monday still lies in the base, as
    # its week says. Only the day the build starts is at fault.
    tuesday = monday(2) + timedelta(days=1)
    wednesday = monday(2) + timedelta(days=2)
    made = outline(
        (phase("base", monday(0), tuesday), phase("build", wednesday, sunday(3))),
        outline_week(0, "base"),
        outline_week(1, "base"),
        outline_week(2, "base"),
        outline_week(3, "build"),
    )

    assert phases_found(made, loaded(tmp_path, no_ramp)) == [("not_on_monday", on(wednesday))]
    assert case_of("P-PHASES", "not_on_monday").sentence == (
        "This phase does not start on a Monday, and phases change on Mondays."
    )


def test_a_phase_after_the_first_that_starts_on_a_monday_passes(tmp_path: Path) -> None:
    made = outline(
        (phase("base", monday(0), sunday(1)), phase("build", monday(2), sunday(3))),
        *two_phases_weeks(),
    )

    assert [case for case, _ in phases_found(made, loaded(tmp_path, no_ramp))] == []


def test_phases_out_of_order_fail_at_the_later(tmp_path: Path) -> None:
    made = outline(
        (phase("build", monday(0), sunday(1)), phase("base", monday(2), sunday(3))),
        outline_week(0, "build"),
        outline_week(1, "build"),
        outline_week(2, "base"),
        outline_week(3, "base"),
    )

    assert phases_found(made, loaded(tmp_path, no_ramp)) == [("out_of_order", on(monday(2)))]


def test_a_phase_named_twice_is_out_of_order(tmp_path: Path) -> None:
    made = outline(
        (phase("base", monday(0), sunday(1)), phase("base", monday(2), sunday(3))),
        *(outline_week(n) for n in range(4)),
    )

    assert phases_found(made, loaded(tmp_path, no_ramp)) == [("out_of_order", on(monday(2)))]


def test_a_last_phase_that_ends_before_the_last_sunday_fails(tmp_path: Path) -> None:
    saturday = sunday(3) - timedelta(days=1)
    made = outline(
        (phase("base", monday(0), sunday(1)), phase("build", monday(2), saturday)),
        *two_phases_weeks(),
    )

    assert phases_found(made, loaded(tmp_path, no_ramp)) == [("last_not_at_end", on(saturday))]


def test_with_an_event_the_last_phase_ends_on_its_day(tmp_path: Path) -> None:
    event = monday(1) + timedelta(days=3)
    weeks = (outline_week(0, "base"), outline_week(1, "taper", "taper", 50, planned_days=3))
    ending_on_sunday = outline(
        (phase("base", monday(0), sunday(0)), phase("taper", monday(1), sunday(1))),
        *weeks,
        event_day=event,
    )
    ending_on_the_event = outline(
        (phase("base", monday(0), sunday(0)), phase("taper", monday(1), event)),
        *weeks,
        event_day=event,
    )

    assert phases_found(ending_on_sunday, loaded(tmp_path, no_ramp)) == [
        ("last_not_at_end", on(sunday(1)))
    ]
    assert phases_found(ending_on_the_event, loaded(tmp_path, no_ramp)) == []


def test_a_week_whose_phase_is_not_the_one_its_monday_lies_in_fails(tmp_path: Path) -> None:
    made = outline(
        (phase("base", monday(0), sunday(1)), phase("build", monday(2), sunday(3))),
        outline_week(0, "base"),
        outline_week(1, "base"),
        outline_week(2, "base"),
        outline_week(3, "build"),
    )

    assert phases_found(made, loaded(tmp_path, no_ramp)) == [
        ("week_not_in_its_phase", Where(monday(2)))
    ]


# --- the order of all of them -----------------------------------------------------------


def test_violations_come_in_the_order_of_the_table_then_by_where(tmp_path: Path) -> None:
    # Week 0 gains too much (W-RAMP); weeks 0 to 2 are three build weeks
    # (B-RECOVERY at week 2); week 3 is a taper week above week 2 (B-TAPER);
    # the last phase ends a day early (P-PHASES).
    saturday = sunday(3) - timedelta(days=1)
    made = outline(
        (phase("base", monday(0), saturday),),
        *base_weeks(("build", 500), ("build", 280), ("build", 280), ("taper", 300)),
    )

    found = validate_outline(made, loaded(tmp_path), 40.0)

    assert [(one.invariant, one.case, one.where) for one in found] == [
        ("W-RAMP", "above_max", Where(monday(0))),
        ("B-RECOVERY", "too_many_build_weeks", Where(monday(2))),
        ("B-TAPER", "not_below_week_before", Where(monday(3))),
        ("P-PHASES", "last_not_at_end", on(saturday)),
    ]
