"""S-TARGET of a work step's heart rate ceiling (spec 9.5, 11.1; the Norwegian step of
stage 3).

A step's ceiling is right when its beats are what `hr_ceiling_beats` gives for the
session's sport and snapshot: the bike's LTHR less its beats below LTHR for a ride,
the run's for a run, None without that LTHR. A number of beats lies within the sane
bounds of a heart rate target, 30 to 250 bpm. Every number is made up, and each
expected one is worked out beside it.
"""

from dataclasses import replace
from datetime import time
from pathlib import Path
from typing import Any

import pytest

from app.planner.model import PlannedHrCeiling, PlannedSession, PlannedStep, Snapshot
from app.validation.violation import CASES
from app.validation.week import validate_week
from tests.planner.plans import SNAPSHOT, repeat
from tests.validation.weeks import (
    PACES,
    THURSDAY,
    WEDNESDAY,
    context,
    low,
    measured,
    methodology,
    only,
    planned,
    ride,
    run,
    run_step,
)

# The run's LTHR, 170 bpm, beside `PACES`: a run's ceiling 5 below it is 165.
RUN_LTHR = replace(PACES, run_lthr=170.0)


def ceiling(below: int, beats: int | None) -> PlannedHrCeiling:
    return PlannedHrCeiling(below_lthr=below, beats=beats)


def held(one: PlannedStep, below: int, beats: int | None) -> PlannedStep:
    return replace(one, hr_ceiling=ceiling(below, beats))


def targets(tmp_path: Path, *sessions: PlannedSession) -> list[tuple[Any, ...]]:
    """The S-TARGET violations of the week, each as (case, measured, bound)."""
    week = planned(*sessions)
    return measured(only(validate_week(week, context(methodology(tmp_path))), "S-TARGET"))


def test_the_three_cases_follow_every_other_case_of_s_target_and_hold_no_number() -> None:
    names = [one.name for one in CASES if one.invariant == "S-TARGET"]
    assert names[-4:] == [
        "seconds_not_derived",
        "hr_ceiling_not_derived",
        "hr_ceiling_below_min",
        "hr_ceiling_above_max",
    ]
    for one in CASES:
        if one.name.startswith("hr_ceiling"):
            assert one.unit == "beats per minute"
            assert not any(character.isdigit() for character in one.sentence)


def test_right_ceilings_on_a_ride_and_a_run_are_no_violation(tmp_path: Path) -> None:
    # A ride: 160 - 5 = 155 bpm, inside a repeat too. A run: 170 - 5 = 165 bpm.
    week = (
        ride(held(low(), 5, 155), repeat(3, held(low(600), 5, 155), low(300))),
        run(held(run_step(), 5, 165), day=THURSDAY, snapshot=RUN_LTHR),
    )
    assert targets(tmp_path, *week) == []


def test_no_beats_without_the_sports_lthr_is_no_violation(tmp_path: Path) -> None:
    # The bike's LTHR missing for the ride, and the run's for the run (`PACES` has
    # none); the ride's step is at FTP, so it needs no LTHR of its own.
    no_lthr = Snapshot(ftp=250.0, lthr=None)
    week = (
        ride(held(low(), 5, None), snapshot=no_lthr),
        run(held(run_step(), 5, None), day=THURSDAY),
    )
    assert targets(tmp_path, *week) == []


def test_beats_other_than_the_snapshot_gives_are_not_derived(tmp_path: Path) -> None:
    # 160 - 5 = 155, and the step says 150.
    assert targets(tmp_path, ride(held(low(), 5, 150))) == [("hr_ceiling_not_derived", 150, 155)]
    # 170 - 5 = 165 against the run's LTHR, and the step says 155, the bike's.
    assert targets(tmp_path, run(held(run_step(), 5, 155), snapshot=RUN_LTHR)) == [
        ("hr_ceiling_not_derived", 155, 165)
    ]


def test_no_beats_where_the_snapshot_gives_some_are_not_derived_with_no_number(
    tmp_path: Path,
) -> None:
    assert targets(tmp_path, ride(held(low(), 5, None))) == [("hr_ceiling_not_derived", None, None)]


def test_beats_where_the_snapshot_has_no_such_lthr_are_not_derived_with_no_number(
    tmp_path: Path,
) -> None:
    # `PACES` holds no run's LTHR, and the bike's 160 is not a run's.
    assert targets(tmp_path, run(held(run_step(), 5, 155))) == [
        ("hr_ceiling_not_derived", None, None)
    ]


def test_beats_below_the_least_a_heart_rate_target_can_be(tmp_path: Path) -> None:
    # An LTHR of 30 bpm less 5 is 25, derived, and below the 30 bpm bound.
    low_lthr = Snapshot(ftp=250.0, lthr=30.0)
    assert targets(tmp_path, ride(held(low(), 5, 25), snapshot=low_lthr)) == [
        ("hr_ceiling_below_min", 25, 30)
    ]


def test_beats_above_the_most_a_heart_rate_target_can_be(tmp_path: Path) -> None:
    # An LTHR of 260 bpm less 5 is 255, derived, and above the 250 bpm bound.
    high_lthr = Snapshot(ftp=250.0, lthr=260.0)
    assert targets(tmp_path, ride(held(low(), 5, 255), snapshot=high_lthr)) == [
        ("hr_ceiling_above_max", 255, 250)
    ]


@pytest.mark.parametrize(("beats", "edge"), [(30, 35), (250, 255)])
def test_beats_on_a_bound_are_inside_it(tmp_path: Path, beats: int, edge: float) -> None:
    # 35 - 5 = 30 and 255 - 5 = 250, each on its bound.
    on_it = Snapshot(ftp=250.0, lthr=edge)
    assert targets(tmp_path, ride(held(low(), 5, beats), snapshot=on_it)) == []


def test_a_step_off_both_ways_reports_both_in_the_order_of_the_cases(tmp_path: Path) -> None:
    # 160 - 5 = 155 is derived; 20 is not, and is below 30. The step's own low end,
    # 137 for 138, comes first.
    off = replace(low(), resolved=(137, 163), hr_ceiling=ceiling(5, 20))
    assert targets(tmp_path, ride(off)) == [
        ("low_watts_not_derived", 137, 138),
        ("hr_ceiling_not_derived", 20, 155),
        ("hr_ceiling_below_min", 20, 30),
    ]


def test_a_ceiling_inside_a_repeat_is_reported_at_its_place(tmp_path: Path) -> None:
    session = ride(low(), repeat(2, low(300), held(low(600), 5, 150)), start=time(7, 0))
    found = only(validate_week(planned(session), context(methodology(tmp_path))), "S-TARGET")
    assert [(one.case, one.where.day, one.where.start, one.where.step) for one in found] == [
        ("hr_ceiling_not_derived", WEDNESDAY, time(7, 0), (1, 1))
    ]


def test_a_week_with_ceilings_breaks_nothing_else_a_week_without_them_does_not(
    tmp_path: Path,
) -> None:
    plain = planned(ride(low()), run(run_step(), day=THURSDAY, snapshot=RUN_LTHR))
    with_ceilings = planned(
        ride(held(low(), 5, 155)), run(held(run_step(), 5, 165), day=THURSDAY, snapshot=RUN_LTHR)
    )
    ctx = context(methodology(tmp_path))
    assert validate_week(with_ceilings, ctx) == validate_week(plain, ctx)
    assert SNAPSHOT.lthr == 160.0
