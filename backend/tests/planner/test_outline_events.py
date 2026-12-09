"""The outline with B and C events: what a week's days weigh in its target (step 15 of stage 3).

Decided by the athlete on 2026-12-08: in a week's target a lighter day counts as
the file's last taper factor of a day, and a B or a C event's day as nothing.
Every number is made up and every expected value worked out by hand; how a week
moves fitness is in `tests.planner.outlines`. The outline is a base of eight
weeks, the reference load 100 and the fitness 40 unless a test says otherwise:
the first week builds to 100 x 1.05 = 105.
"""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from app.planner.model import EventDay
from app.planner.outline import (
    FirstWeek,
    OutlineInputs,
    build_outline,
    first_week,
    lighter_day_weight,
)
from app.validation.outline import validate_outline
from tests.planner.outlines import C, inputs, loaded, monday, no_ramp, phased, targets

WITHOUT_EVENTS = [
    105.0,
    110.25,
    77.175,
    115.7625,
    121.550625,
    85.0854375,
    127.62815625,
    134.0095640625,
]


def wednesday(n: int) -> Any:
    return monday(n) + timedelta(days=2)


def saturday(n: int) -> Any:
    return monday(n) + timedelta(days=5)


def with_events(given: OutlineInputs, *events: EventDay) -> OutlineInputs:
    return replace(given, events=events)


def tapered(data: dict[str, Any]) -> None:
    # The shipped files' taper, 65% then 45%, and no ramp; the outline has no
    # event, so every week is a base week whatever the phases.
    phased(data, taper=(0.65, 0.45))
    no_ramp(data)


# --- the lighter day's weight -----------------------------------------------------------


def test_a_lighter_day_weighs_the_files_last_taper_factor(tmp_path: Path) -> None:
    assert lighter_day_weight(loaded(tmp_path, tapered)) == 0.45


def test_a_lighter_day_weighs_one_in_a_file_whose_taper_keeps_the_step_cycle(
    tmp_path: Path,
) -> None:
    # The made-up file has no taper phase of its own: its taper keeps the step cycle.
    methodology = loaded(tmp_path)

    assert methodology.weeks("taper") == 0
    assert lighter_day_weight(methodology) == 1.0


# --- targets ----------------------------------------------------------------------------


def test_a_c_event_in_the_first_week_takes_a_seventh_of_its_target(tmp_path: Path) -> None:
    # A C event on Wednesday: six days weigh one, the week aims at 105 x 6 / 7 = 90,
    # and the weeks after build on 90 / (6 / 7) = 105 as without the event.
    given = with_events(inputs(loaded(tmp_path, no_ramp)), EventDay(wednesday(0), "C"))

    built = build_outline(given)

    assert built.weeks[0].weights == (1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 1.0)
    assert (built.weeks[0].kind, built.weeks[0].set_by) == ("build", "progression")
    assert targets(built) == pytest.approx([90.0, *WITHOUT_EVENTS[1:]])
    assert all(one.weights is None for one in built.weeks[1:])
    assert validate_outline(built, given.methodology, given.fitness) == []


def test_a_saturday_b_event_with_three_lighter_days_aims_at_its_weights_share(
    tmp_path: Path,
) -> None:
    # The athlete's example: lighter Wednesday to Friday at 0.45, Saturday at 0:
    # (3 + 3 x 0.45) / 7 of 105 = 105 x 4.35 / 7 = 65.25.
    given = with_events(inputs(loaded(tmp_path, tapered)), EventDay(saturday(0), "B", light_days=3))

    built = build_outline(given)

    assert built.weeks[0].weights == (1.0, 1.0, 0.45, 0.45, 0.45, 0.0, 1.0)
    assert targets(built) == pytest.approx([65.25, *WITHOUT_EVENTS[1:]])
    assert validate_outline(built, given.methodology, given.fitness) == []


def test_with_no_taper_a_saturday_b_event_takes_only_its_own_day(tmp_path: Path) -> None:
    # Lighter days weigh one: (1, 1, 1, 1, 1, 0, 1), six sevenths of 105 = 90.
    given = with_events(inputs(loaded(tmp_path, no_ramp)), EventDay(saturday(0), "B", light_days=3))

    built = build_outline(given)

    assert built.weeks[0].weights == (1.0, 1.0, 1.0, 1.0, 1.0, 0.0, 1.0)
    assert built.weeks[0].target_load == pytest.approx(90.0)


def test_lighter_days_in_the_week_before_weigh_that_week(tmp_path: Path) -> None:
    # A B event on Tuesday of week 1 with three lighter days: Saturday and Sunday
    # of week 0 at 0.45 (105 x 5.9 / 7 = 88.5), Monday of week 1 at 0.45 and
    # Tuesday at 0 (110.25 x 5.45 / 7 = 85.8375).
    given = with_events(
        inputs(loaded(tmp_path, tapered)),
        EventDay(monday(1) + timedelta(days=1), "B", light_days=3),
    )

    built = build_outline(given)

    assert built.weeks[0].weights == (1.0, 1.0, 1.0, 1.0, 1.0, 0.45, 0.45)
    assert built.weeks[1].weights == (0.45, 0.0, 1.0, 1.0, 1.0, 1.0, 1.0)
    assert targets(built)[:3] == pytest.approx([88.5, 85.8375, 77.175])


def test_an_events_week_keeps_its_kind_and_its_place_in_the_cycle(tmp_path: Path) -> None:
    # Week 2 is a recovery week: with a C event it aims at 77.175 x 6 / 7 = 66.15,
    # and week 3 builds on the last build week, 110.25, as without it.
    given = with_events(inputs(loaded(tmp_path, no_ramp)), EventDay(wednesday(2), "C"))

    built = build_outline(given)

    assert [one.kind for one in built.weeks[:4]] == ["build", "build", "recovery", "build"]
    assert targets(built) == pytest.approx([105.0, 110.25, 66.15, *WITHOUT_EVENTS[3:]])


def test_a_week_set_by_the_ceiling_takes_it_in_proportion_to_its_share(tmp_path: Path) -> None:
    # A ceiling of 70: without the event the week sits on it; with a C event on
    # Wednesday on 70 x 6 / 7 = 60, below the progression's 90.
    plain = inputs(loaded(tmp_path, no_ramp), ceilings={"base": 70.0})
    given = with_events(plain, EventDay(wednesday(0), "C"))

    assert (build_outline(plain).weeks[0].target_load, build_outline(plain).weeks[0].set_by) == (
        70.0,
        "ceiling",
    )
    first = build_outline(given).weeks[0]
    assert first.set_by == "ceiling"
    assert first.target_load == pytest.approx(60.0)


def test_a_closed_sunday_takes_its_seventh_of_a_week_set_by_the_ramp(tmp_path: Path) -> None:
    # The made-up file's ramp of 4, a reference load of 1000, fitness 40: the
    # progression's 1050 is above the ramp's most, which sets the plain week.
    # A full week's gain is c (L / 7 - f), c = 1 - e^(-1/6), so the most is
    # L = 7 (4 / c + 40) = 7 x 66.0557... = 462.3887... A C event on Sunday
    # weighs six days of seven: the week aims at 6 (4 / c + 40) = 396.3332...,
    # still set by the ramp, as the same week without the event would be.
    plain = inputs(loaded(tmp_path), reference_load=1000.0)
    given = with_events(plain, EventDay(monday(0) + timedelta(days=6), "C"))

    first = build_outline(given).weeks[0]

    assert build_outline(plain).weeks[0].target_load == pytest.approx(7 * (4 / C + 40))
    assert first.set_by == "ramp"
    assert first.target_load == pytest.approx(6 * (4 / C + 40))
    assert first.target_load == pytest.approx(396.3331791143)
    assert validate_outline(build_outline(given), given.methodology, given.fitness) == []


def test_a_week_whose_planned_days_are_all_closed_aims_at_nothing(tmp_path: Path) -> None:
    # An A event on Tuesday plans Monday alone; a C event on Monday closes it.
    given = with_events(
        inputs(loaded(tmp_path, no_ramp), event_day=monday(0) + timedelta(days=1)),
        EventDay(monday(0), "C"),
    )

    built = build_outline(given)

    assert first_week(given) == FirstWeek("build", 1, 0.0, "progression", 0.0)
    assert (built.weeks[0].target_load, built.weeks[0].weights) == (0.0, (0.0,) * 7)


# --- the first week's brief -------------------------------------------------------------


def test_a_brief_is_held_to_the_most_of_its_weighed_week(tmp_path: Path) -> None:
    # A ceiling of 70 and a C event on Wednesday: the most is 70 x 6 / 7 = 60.
    given = with_events(
        inputs(loaded(tmp_path, no_ramp), ceilings={"base": 70.0}), EventDay(wednesday(0), "C")
    )

    most = first_week(given).most
    assert most == pytest.approx(60.0)
    asked = build_outline(replace(given, first_target=55.0))
    assert (asked.weeks[0].target_load, asked.weeks[0].set_by) == (55.0, "brief")
    # The week after builds on 55 / (6 / 7) = 64.1666..., raised by 5%, under its
    # ceiling of 70.
    assert asked.weeks[1].target_load == pytest.approx(55 * 7 / 6 * 1.05)
    with pytest.raises(ValueError, match="above the most"):
        build_outline(replace(given, first_target=61.0))
