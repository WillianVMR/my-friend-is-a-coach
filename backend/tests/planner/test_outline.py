"""The outline of a plan: its weeks, its phases and each week's target load (spec 10.1).

Every number is made up; how a week moves fitness is worked out in
`tests.planner.outlines`. Unless a test says otherwise the reference load is
100 and the fitness 40, and a file with build 3, peak 2 and a taper of 75%
then 50% has no ramp, so the progression stands alone.
"""

import math
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from app.methodology.loader import INSTALLED_DIR, load_file
from app.methodology.schema import PHASE_NAMES
from app.planner.outline import (
    WEEKS_WITHOUT_EVENT,
    FirstWeek,
    OutlineInputs,
    PlanPhase,
    build_outline,
    first_week,
)
from app.validation.outline import validate_outline
from tests.planner.outlines import (
    FIRST,
    C,
    four_phases,
    inputs,
    loaded,
    monday,
    most_under,
    no_ramp,
    phased,
    set_rule,
    sunday,
    targets,
    week,
)

# --- without an event -------------------------------------------------------------------


def test_without_an_event_eight_weeks_of_base_climb_and_ease_by_the_cycle(
    tmp_path: Path,
) -> None:
    methodology = loaded(tmp_path, no_ramp)
    built = build_outline(inputs(methodology))

    assert WEEKS_WITHOUT_EVENT == 8
    assert built.event_day is None
    assert built.phases == (PlanPhase("base", monday(0), sunday(7)),)
    assert [one.week for one in built.weeks] == [week(n) for n in range(8)]
    # Places 0, 1, 2, 0, 1, 2, 0, 1 of a cycle of 2 build weeks and 1 recovery week.
    assert [one.kind for one in built.weeks] == [
        "build",
        "build",
        "recovery",
        "build",
        "build",
        "recovery",
        "build",
        "build",
    ]
    assert {(one.phase, one.planned_days, one.set_by) for one in built.weeks} == {
        ("base", 7, "progression")
    }
    assert targets(built) == pytest.approx(
        [
            105.0,  # 100 x 1.05
            110.25,  # 105 x 1.05
            77.175,  # 110.25 x 0.7, the last build week's
            115.7625,  # 110.25 x 1.05, across the recovery week
            121.550625,  # 115.7625 x 1.05
            85.0854375,  # 121.550625 x 0.7
            127.62815625,  # 121.550625 x 1.05
            134.0095640625,  # 127.62815625 x 1.05
        ]
    )
    assert validate_outline(built, methodology, 40.0) == []


@pytest.mark.parametrize(
    ("first_position", "kinds"),
    [
        (0, "BBRBBRBB"),
        (1, "BRBBRBBR"),  # places 1, 2, 0, 1, 2, 0, 1, 2
        (2, "RBBRBBRB"),  # places 2, 0, 1, 2, 0, 1, 2, 0
    ],
)
def test_without_an_event_the_first_week_takes_the_place_given(
    tmp_path: Path, first_position: int, kinds: str
) -> None:
    methodology = loaded(tmp_path, no_ramp)
    built = build_outline(inputs(methodology, first_position=first_position))

    words = {"B": "build", "R": "recovery"}
    assert [one.kind for one in built.weeks] == [words[letter] for letter in kinds]
    assert validate_outline(built, methodology, 40.0) == []


def test_a_first_week_of_recovery_eases_from_the_reference_load(tmp_path: Path) -> None:
    built = build_outline(inputs(loaded(tmp_path, no_ramp), first_position=2))

    assert targets(built)[:4] == pytest.approx(
        [
            70.0,  # 100 x 0.7: the reference load is the last build week
            105.0,  # 100 x 1.05
            110.25,  # 105 x 1.05
            77.175,  # 110.25 x 0.7
        ]
    )


# --- with an event: the phases ----------------------------------------------------------


def test_an_event_far_enough_has_all_four_phases_counted_back(tmp_path: Path) -> None:
    # Ten weeks to an event on the Sunday of week 9: taper 2, peak 2, build 3,
    # and the base the 3 that remain.
    methodology = loaded(tmp_path, four_phases)
    built = build_outline(inputs(methodology, event_day=sunday(9)))

    assert built.event_day == sunday(9)
    assert built.phases == (
        PlanPhase("base", monday(0), sunday(2)),
        PlanPhase("build", monday(3), sunday(5)),
        PlanPhase("peak", monday(6), sunday(7)),
        PlanPhase("taper", monday(8), sunday(9)),
    )
    # Before the taper, week n counted back has place (2 - n) mod 3: n = 8, 7,
    # ..., 1 give 0, 1, 2, 0, 1, 2, 0, 1.
    assert [(one.phase, one.kind, one.planned_days) for one in built.weeks] == [
        ("base", "build", 7),
        ("base", "build", 7),
        ("base", "recovery", 7),
        ("build", "build", 7),
        ("build", "build", 7),
        ("build", "recovery", 7),
        ("peak", "build", 7),
        ("peak", "build", 7),
        ("taper", "taper", 7),
        ("taper", "taper", 6),  # an event on Sunday leaves Monday to Saturday
    ]
    assert targets(built) == pytest.approx(
        [
            105.0,
            110.25,
            77.175,
            115.7625,
            121.550625,
            85.0854375,
            127.62815625,
            134.0095640625,
            100.507173046875,  # 0.75 x 134.0095640625, the last build week
            57.4326703125,  # 100.507173046875 x 0.5 / 0.75 = 67.00478203125, x 6 / 7
        ]
    )
    assert validate_outline(built, methodology, 40.0) == []


def test_an_event_in_the_first_week_keeps_only_the_tapers_last_week(tmp_path: Path) -> None:
    # An event on the Thursday of week 0: one week, of the taper's two, the
    # last kept with its factor 0.5; three planned days, Monday to Wednesday.
    methodology = loaded(tmp_path, four_phases)
    event = monday(0) + timedelta(days=3)
    built = build_outline(inputs(methodology, event_day=event))

    assert built.phases == (PlanPhase("taper", monday(0), event),)
    assert [(one.kind, one.planned_days) for one in built.weeks] == [("taper", 3)]
    # 0.5 x 100 x 3 / 7 = 150 / 7.
    assert targets(built) == pytest.approx([150 / 7])
    assert validate_outline(built, methodology, 40.0) == []


def test_a_taper_cut_short_keeps_its_last_factors(tmp_path: Path) -> None:
    # A taper of three weeks at 90%, 60% and 30%, and two weeks to an event on
    # the Sunday of week 1: the weeks at 60% and 30% are kept.
    def change(data: dict[str, Any]) -> None:
        no_ramp(data)
        phased(data, taper=(0.9, 0.6, 0.3))

    methodology = loaded(tmp_path, change)
    built = build_outline(inputs(methodology, event_day=sunday(1)))

    assert built.phases == (PlanPhase("taper", monday(0), sunday(1)),)
    assert targets(built) == pytest.approx(
        [
            60.0,  # 0.6 x 100, the reference load standing in for the last build week
            180 / 7,  # 60 x 0.3 / 0.6 = 30, x 6 / 7
        ]
    )
    assert validate_outline(built, methodology, 40.0) == []


def test_an_event_so_near_that_the_base_and_the_build_are_left_out(tmp_path: Path) -> None:
    # Three weeks: taper 2, then the peak gets 1 of its 2; no build, no base.
    methodology = loaded(tmp_path, four_phases)
    built = build_outline(inputs(methodology, event_day=sunday(2)))

    assert built.phases == (
        PlanPhase("peak", monday(0), sunday(0)),
        PlanPhase("taper", monday(1), sunday(2)),
    )
    # Week 0 is n = 1 before the taper: place (2 - 1) mod 3 = 1, a build week.
    assert [(one.phase, one.kind) for one in built.weeks] == [
        ("peak", "build"),
        ("taper", "taper"),
        ("taper", "taper"),
    ]
    assert targets(built) == pytest.approx(
        [
            105.0,  # 100 x 1.05
            78.75,  # 0.75 x 105
            45.0,  # 78.75 x 0.5 / 0.75 = 52.5, x 6 / 7
        ]
    )
    assert validate_outline(built, methodology, 40.0) == []


def test_an_event_so_near_that_the_build_is_cut_and_the_base_left_out(tmp_path: Path) -> None:
    # Five weeks: taper 2, peak 2, build 1 of its 3, no base.
    methodology = loaded(tmp_path, four_phases)
    built = build_outline(inputs(methodology, event_day=sunday(4)))

    assert built.phases == (
        PlanPhase("build", monday(0), sunday(0)),
        PlanPhase("peak", monday(1), sunday(2)),
        PlanPhase("taper", monday(3), sunday(4)),
    )
    # n = 3, 2, 1 before the taper: places 2, 0, 1.
    assert [one.kind for one in built.weeks] == ["recovery", "build", "build", "taper", "taper"]
    assert targets(built) == pytest.approx(
        [
            70.0,  # 100 x 0.7
            105.0,  # 100 x 1.05
            110.25,  # 105 x 1.05
            82.6875,  # 0.75 x 110.25
            47.25,  # 82.6875 x 0.5 / 0.75 = 55.125, x 6 / 7
        ]
    )
    assert validate_outline(built, methodology, 40.0) == []


def test_an_event_on_a_monday_leaves_its_week_no_planned_days(tmp_path: Path) -> None:
    methodology = loaded(tmp_path, four_phases)
    built = build_outline(inputs(methodology, event_day=monday(1)))

    assert built.phases == (PlanPhase("taper", monday(0), monday(1)),)
    assert [(one.kind, one.planned_days, one.set_by) for one in built.weeks] == [
        ("taper", 7, "progression"),
        ("taper", 0, "progression"),
    ]
    # 0.75 x 100; and a week with no planned days aims at nothing (spec 10.2).
    assert targets(built) == pytest.approx([75.0, 0.0])
    assert validate_outline(built, methodology, 40.0) == []


def test_a_file_without_a_taper_ends_with_a_build_week_in_the_events_week(
    tmp_path: Path,
) -> None:
    # Build 3 weeks, no peak, no taper; five weeks to an event on the Sunday of
    # week 4: base 2, build 3.
    def change(data: dict[str, Any]) -> None:
        no_ramp(data)
        phased(data, peak=None, taper=None)

    methodology = loaded(tmp_path, change)
    built = build_outline(inputs(methodology, event_day=sunday(4)))

    assert methodology.weeks("taper") == 0
    assert built.phases == (
        PlanPhase("base", monday(0), sunday(1)),
        PlanPhase("build", monday(2), sunday(4)),
    )
    # With no taper, week 1 counted back is the event's week: n = 5, ..., 1 give
    # places 0, 1, 2, 0, 1.
    assert [one.kind for one in built.weeks] == ["build", "build", "recovery", "build", "build"]
    assert targets(built) == pytest.approx(
        [
            105.0,
            110.25,
            77.175,
            115.7625,
            104.18625,  # 115.7625 x 1.05 = 121.550625, x 6 / 7
        ]
    )
    assert validate_outline(built, methodology, 40.0) == []


def test_the_week_before_the_taper_is_the_last_build_week_of_a_cycle(tmp_path: Path) -> None:
    # A cycle of 3 build weeks and 1 recovery week (a recovery week at least
    # every 4), a taper of 2, seven weeks to an event on the Sunday of week 6.
    def change(data: dict[str, Any]) -> None:
        no_ramp(data)
        phased(data, build=None, peak=None)
        data["progression"]["weekly_load"]["params"]["build_weeks"] = 3
        set_rule(data, "recovery_week_every", 4)

    built = build_outline(inputs(loaded(tmp_path, change), event_day=sunday(6)))

    # Week n before the taper has place (3 - n) mod 4: n = 5, 4, 3, 2, 1 give
    # 2, 3, 0, 1, 2; place 2 is the last of the three build weeks.
    assert [one.kind for one in built.weeks] == [
        "build",
        "recovery",
        "build",
        "build",
        "build",
        "taper",
        "taper",
    ]


# --- loads ------------------------------------------------------------------------------


def test_a_reference_load_of_zero_aims_every_week_at_zero(tmp_path: Path) -> None:
    methodology = loaded(tmp_path, phased)  # with the ramp of 4
    built = build_outline(inputs(methodology, event_day=sunday(9), reference_load=0.0))

    assert targets(built) == [0.0] * 10
    assert {one.set_by for one in built.weeks} == {"progression"}
    # Two zeros in a row pass the taper's check.
    assert validate_outline(built, methodology, 40.0) == []


def test_a_phase_with_its_own_increase_and_recovery_factor(tmp_path: Path) -> None:
    # The build phase climbs 10% a week and eases to 50%; the base keeps 5% and
    # 70%. Six weeks to an event on the Sunday of week 5, no taper: base 3, build 3.
    def change(data: dict[str, Any]) -> None:
        no_ramp(data)
        phased(data, peak=None, taper=None)
        data["phases"]["build"]["progression"] = {
            "weekly_load": {
                "strategy": "step_cycle",
                "params": {
                    "build_weeks": 2,
                    "recovery_weeks": 1,
                    "increase": 0.1,
                    "recovery_factor": 0.5,
                },
            }
        }

    methodology = loaded(tmp_path, change)
    built = build_outline(inputs(methodology, event_day=sunday(5)))

    # n = 6, ..., 1 give places 2, 0, 1, 2, 0, 1.
    assert [(one.phase, one.kind) for one in built.weeks] == [
        ("base", "recovery"),
        ("base", "build"),
        ("base", "build"),
        ("build", "recovery"),
        ("build", "build"),
        ("build", "build"),
    ]
    assert targets(built) == pytest.approx(
        [
            70.0,  # 100 x 0.7
            105.0,  # 100 x 1.05
            110.25,  # 105 x 1.05
            55.125,  # 110.25 x 0.5, the build phase's factor
            121.275,  # 110.25 x 1.1, the build phase's increase
            114.345,  # 121.275 x 1.1 = 133.4025, x 6 / 7
        ]
    )
    assert validate_outline(built, methodology, 40.0) == []


# --- cuts -------------------------------------------------------------------------------


def test_the_ramp_cuts_a_week_and_the_next_builds_on_the_cut_value(tmp_path: Path) -> None:
    # The made-up file's ramp of 4, a fitness of 40 and a reference load of 500.
    # Week 0: the progression is 525; the most under the ramp is the L with
    # c (L / 7 - 40) = 4, L = 7 (40 + 4 / c) = 280 + 28 / c = 462.3888...
    methodology = loaded(tmp_path)
    built = build_outline(inputs(methodology, reference_load=500.0))

    cut = 280 + 28 / C
    assert cut == pytest.approx(most_under(4, 40))
    # Fitness after week 0 is 40 + 4 = 44. Week 1: the progression is
    # 1.05 x cut = 485.508...; the most under the ramp is
    # 7 (44 + 4 / c) = 490.388..., so the progression stands. Week 2 is a
    # recovery week at 0.7 of week 1.
    assert [one.set_by for one in built.weeks[:3]] == ["ramp", "progression", "progression"]
    assert targets(built)[:3] == pytest.approx([cut, 1.05 * cut, 0.7 * 1.05 * cut])
    assert validate_outline(built, methodology, 40.0) == []


def test_the_ceiling_cuts_and_later_weeks_build_on_the_cut_value(tmp_path: Path) -> None:
    # Without an event every week is of the base: the base's ceiling.
    methodology = loaded(tmp_path, no_ramp)
    built = build_outline(inputs(methodology, ceilings={"base": 100.0}))

    assert [one.set_by for one in built.weeks[:4]] == [
        "ceiling",
        "ceiling",
        "progression",
        "ceiling",
    ]
    assert targets(built)[:4] == pytest.approx(
        [
            100.0,  # 100 x 1.05 = 105, cut to 100
            100.0,  # 100 x 1.05 = 105 again, from the cut value
            70.0,  # 100 x 0.7, not 110.25 x 0.7
            100.0,  # 100 x 1.05 = 105, cut to 100
        ]
    )
    assert validate_outline(built, methodology, 40.0) == []


def test_the_ceiling_in_the_events_week_is_in_proportion_to_its_days(tmp_path: Path) -> None:
    # One week to an event on Sunday, no taper: a build week of six days. The
    # progression is 105 x 6 / 7 = 90 and the ceiling 70 x 6 / 7 = 60. The
    # file has no build, peak or taper weeks: the week is of the base.
    methodology = loaded(tmp_path, no_ramp)
    built = build_outline(inputs(methodology, event_day=sunday(0), ceilings={"base": 70.0}))

    assert [(one.kind, one.set_by) for one in built.weeks] == [("build", "ceiling")]
    assert targets(built) == pytest.approx([60.0])


def test_the_ramp_in_the_events_week_spreads_the_load_over_its_days(tmp_path: Path) -> None:
    # One week to an event on Thursday, no taper: three planned days. With a
    # fitness of 40 the most under the ramp of 4 is (4 - drift 40) / slope(3)
    # = (4 + 40 c) / ((e^(-4/42) - e^(-1/6)) / 3) = 10.1407... / 0.020891...
    # = 485.398...; the progression, 2000 x 1.05 x 3 / 7 = 900, is cut.
    methodology = loaded(tmp_path)
    event = monday(0) + timedelta(days=3)
    built = build_outline(inputs(methodology, event_day=event, reference_load=2000.0))

    expected = (4 + 40 * C) / ((math.exp(-4 / 42) - math.exp(-1 / 6)) / 3)
    assert expected == pytest.approx(most_under(4, 40, 3))
    assert [one.set_by for one in built.weeks] == ["ramp"]
    assert targets(built) == pytest.approx([expected])
    assert validate_outline(built, methodology, 40.0) == []


def test_a_tie_of_progression_and_ceiling_is_the_progressions(tmp_path: Path) -> None:
    built = build_outline(inputs(loaded(tmp_path, no_ramp), ceilings={"base": 105.0}))

    # 100 x 1.05 = 105, the ceiling.
    assert (built.weeks[0].set_by, built.weeks[0].target_load) == ("progression", 105.0)


def test_a_tie_of_ramp_and_ceiling_is_the_ramps(tmp_path: Path) -> None:
    # The most under the ramp is 280 + 28 / c, as above, and so is the ceiling.
    cut = 280 + 28 / C
    built = build_outline(inputs(loaded(tmp_path), reference_load=500.0, ceilings={"base": cut}))

    assert built.weeks[0].set_by == "ramp"
    assert built.weeks[0].target_load == pytest.approx(cut)


def test_a_tie_of_progression_and_ramp_is_the_progressions(tmp_path: Path) -> None:
    # A reference load of (280 + 28 / c) / 1.05 makes the progression the most
    # under the ramp.
    cut = 280 + 28 / C
    built = build_outline(inputs(loaded(tmp_path), reference_load=cut / 1.05))

    assert built.weeks[0].set_by == "progression"
    assert built.weeks[0].target_load == pytest.approx(cut)


def test_a_tie_of_all_three_is_the_progressions(tmp_path: Path) -> None:
    cut = 280 + 28 / C
    built = build_outline(
        inputs(loaded(tmp_path), reference_load=cut / 1.05, ceilings={"base": cut})
    )

    assert built.weeks[0].set_by == "progression"


def test_a_phases_ceiling_cuts_its_own_weeks_and_leaves_another_phases_alone(
    tmp_path: Path,
) -> None:
    # A build of two weeks, no peak, no taper, no ramp; four weeks to an event
    # on the Sunday of week 3: the build takes weeks 2 and 3, the base weeks 0
    # and 1. With no taper, week n counted back from the event's week (n = 1)
    # has place (2 - n) mod 3: weeks 0 to 3 are n = 4, 3, 2, 1, places 1, 2,
    # 0, 1: build, recovery, build, build. A ceiling of 100 for the build only.
    #   Week 0, base, build: 100 x 1.05 = 105, above 100 but the base has no
    #   ceiling: 105, the progression.
    #   Week 1, base, recovery: 0.7 x 105 = 73.5.
    #   Week 2, build, build: 105 x 1.05 = 110.25, cut to 100: the ceiling.
    #   Week 3, build, build, six days: 100 x 1.05 x 6 / 7 = 90 against the
    #   ceiling 100 x 6 / 7 = 85.714...: the ceiling.
    def change(data: dict[str, Any]) -> None:
        phased(data, build=2, peak=None, taper=None)
        no_ramp(data)

    methodology = loaded(tmp_path, change)
    built = build_outline(inputs(methodology, event_day=sunday(3), ceilings={"build": 100.0}))

    assert [(one.phase, one.kind, one.set_by) for one in built.weeks] == [
        ("base", "build", "progression"),
        ("base", "recovery", "progression"),
        ("build", "build", "ceiling"),
        ("build", "build", "ceiling"),
    ]
    assert targets(built) == pytest.approx([105.0, 73.5, 100.0, 100.0 * 6 / 7])
    assert validate_outline(built, methodology, 40.0) == []


def test_a_phase_missing_from_the_ceilings_has_none(tmp_path: Path) -> None:
    # Without an event every week is of the base, and a ceiling of 1 for the
    # build cuts nothing: the outline is the one with no ceiling at all.
    methodology = loaded(tmp_path, no_ramp)

    built = build_outline(inputs(methodology, ceilings={"build": 1.0}))

    assert built == build_outline(inputs(methodology))
    assert {one.set_by for one in built.weeks} == {"progression"}


def test_a_cut_taper_week_is_what_the_next_taper_week_falls_from(tmp_path: Path) -> None:
    # A taper of 90%, 60% and 30% whose phase has a ramp of its own, 1; three
    # weeks to an event on the Sunday of week 2, so every week is a taper week.
    # Reference load 700, fitness 40.
    def change(data: dict[str, Any]) -> None:
        phased(data, build=None, peak=None, taper=(0.9, 0.6, 0.3))
        constraints = [
            one for one in data["constraints"] if one["rule"] != "max_fitness_ramp_per_week"
        ]
        data["phases"]["taper"]["constraints"] = [
            *constraints,
            {"rule": "max_fitness_ramp_per_week", "value": 1},
        ]

    methodology = loaded(tmp_path, change)
    built = build_outline(inputs(methodology, event_day=sunday(2), reference_load=700.0))

    # Week 0: 0.9 x 700 = 630; the most under a ramp of 1 is
    # 7 (40 + 1 / c) = 280 + 7 / c = 325.597..., which cuts it.
    cut = 280 + 7 / C
    # Fitness after week 0: 41. Week 1: cut x 0.6 / 0.9 = 217.06..., under
    # 7 (41 + 1 / c) = 332.6...; week 2: (2 cut / 3) x 0.3 / 0.6 = cut / 3,
    # x 6 / 7 for its six days.
    assert [one.set_by for one in built.weeks] == ["ramp", "progression", "progression"]
    assert targets(built) == pytest.approx([cut, 2 * cut / 3, cut / 3 * 6 / 7])
    assert validate_outline(built, methodology, 40.0) == []


# --- the shipped file -------------------------------------------------------------------


def test_the_shipped_file_gives_a_build_of_seven_and_a_taper_of_two() -> None:
    polarized = load_file(INSTALLED_DIR / "polarized_80_20.yaml")
    # Made-up inputs: twelve weeks to an event on the Sunday of week 11.
    built = build_outline(
        OutlineInputs(
            methodology=polarized,
            first_week=week(0),
            event_day=sunday(11),
            reference_load=300.0,
            fitness=45.0,
        )
    )

    assert built.phases == (
        PlanPhase("base", monday(0), sunday(2)),
        PlanPhase("build", monday(3), sunday(9)),
        PlanPhase("taper", monday(10), sunday(11)),
    )
    # A cycle of 3 build weeks and 1 recovery week: before the taper, week n
    # counted back has place (3 - n) mod 4, so n = 10, ..., 1 give 1, 2, 3, 0,
    # 1, 2, 3, 0, 1, 2.
    assert [one.kind for one in built.weeks] == [
        "build",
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
    assert validate_outline(built, polarized, 45.0) == []


# --- the same inputs, the same outline --------------------------------------------------


def test_the_same_inputs_give_an_equal_outline(tmp_path: Path) -> None:
    methodology = loaded(tmp_path, phased)
    given = inputs(
        methodology,
        event_day=sunday(9),
        reference_load=300.0,
        ceilings=dict.fromkeys(PHASE_NAMES, 320.0),
    )

    assert build_outline(given) == build_outline(given)


# --- an event on the first Monday ----------------------------------------------------


def test_an_event_on_the_first_monday_is_accepted(tmp_path: Path) -> None:
    built = build_outline(inputs(loaded(tmp_path, four_phases), event_day=FIRST))

    assert [(one.planned_days, one.target_load) for one in built.weeks] == [(0, 0.0)]


# --- the first week and its brief (the week brief, decided by the athlete on 2026-12-08) ---


def test_a_build_week_is_bounded_by_the_ramp_when_it_is_lower_than_the_ceiling(
    tmp_path: Path,
) -> None:
    # The ramp of 4 from a fitness of 40: 7 (40 + 4 / c) = 280 + 28 / c =
    # 462.388...; the ceiling 600 is above it. The progression is 100 x 1.05.
    found = first_week(inputs(loaded(tmp_path), ceilings={"base": 600.0}))

    assert found == FirstWeek(
        kind="build", planned_days=7, target=105.0, set_by="progression", most=found.most
    )
    assert found.most == pytest.approx(280 + 28 / C)


def test_a_build_week_is_bounded_by_the_ceiling_when_it_is_lower_than_the_ramp(
    tmp_path: Path,
) -> None:
    # The ceiling 300 is below the ramp's 462.388...
    found = first_week(inputs(loaded(tmp_path), ceilings={"base": 300.0}))

    assert found == FirstWeek(
        kind="build", planned_days=7, target=105.0, set_by="progression", most=300.0
    )


def test_a_build_week_with_no_ramp_and_no_ceiling_has_no_most(tmp_path: Path) -> None:
    found = first_week(inputs(loaded(tmp_path, no_ramp)))

    assert found == FirstWeek(
        kind="build", planned_days=7, target=105.0, set_by="progression", most=None
    )


def test_a_recovery_week_may_ask_no_more_than_its_own_target(tmp_path: Path) -> None:
    # Place 2 of the cycle: 100 x 0.7.
    found = first_week(inputs(loaded(tmp_path, no_ramp), first_position=2))

    assert found == FirstWeek(
        kind="recovery", planned_days=7, target=70.0, set_by="progression", most=70.0
    )


def test_a_taper_week_may_ask_no_more_than_its_own_target(tmp_path: Path) -> None:
    # Two weeks to an event on the Sunday of week 1, both of the taper: 0.75 x 100.
    found = first_week(inputs(loaded(tmp_path, four_phases), event_day=sunday(1)))

    assert found == FirstWeek(
        kind="taper", planned_days=7, target=75.0, set_by="progression", most=75.0
    )


def test_a_week_of_no_planned_days_may_ask_nothing(tmp_path: Path) -> None:
    found = first_week(inputs(loaded(tmp_path, four_phases), event_day=FIRST))

    assert found == FirstWeek(
        kind="taper", planned_days=0, target=0.0, set_by="progression", most=0.0
    )


def test_a_first_target_under_the_most_is_the_first_weeks_and_the_next_follow_it(
    tmp_path: Path,
) -> None:
    # The ramp of 4, a fitness of 40, the most 462.388...; the brief asks 200.
    # Fitness after week 0: 40 + c (200 / 7 - 40) = 38.245...; the most under
    # the ramp in week 1 is 7 (38.245... + 4 / c) = 450.1..., above the
    # progression 200 x 1.05 = 210.
    methodology = loaded(tmp_path)
    built = build_outline(replace(inputs(methodology), first_target=200.0))

    assert [one.set_by for one in built.weeks[:4]] == [
        "brief",
        "progression",
        "progression",
        "progression",
    ]
    assert targets(built)[:4] == pytest.approx(
        [
            200.0,
            210.0,  # 200 x 1.05
            147.0,  # 210 x 0.7
            220.5,  # 210 x 1.05, across the recovery week
        ]
    )
    assert validate_outline(built, methodology, 40.0) == []


def test_a_first_target_at_the_most_is_accepted(tmp_path: Path) -> None:
    # As the ramp's cut above: week 1 is 1.05 x cut, under 7 (44 + 4 / c).
    methodology = loaded(tmp_path)
    cut = 280 + 28 / C
    built = build_outline(replace(inputs(methodology), first_target=cut))

    assert [one.set_by for one in built.weeks[:3]] == ["brief", "progression", "progression"]
    assert targets(built)[:3] == pytest.approx([cut, 1.05 * cut, 0.7 * 1.05 * cut])
    assert validate_outline(built, methodology, 40.0) == []


def test_a_first_target_over_the_most_is_refused(tmp_path: Path) -> None:
    given = replace(inputs(loaded(tmp_path)), first_target=280 + 28 / C + 1e-6)

    with pytest.raises(ValueError, match="above the most"):
        build_outline(given)


def test_a_first_target_is_not_bounded_when_the_week_has_no_most(tmp_path: Path) -> None:
    # No ramp, no ceiling: the brief asks 1,000, and week 1 climbs from it.
    methodology = loaded(tmp_path, no_ramp)
    built = build_outline(replace(inputs(methodology), first_target=1000.0))

    assert targets(built)[:3] == pytest.approx([1000.0, 1050.0, 735.0])
    assert validate_outline(built, methodology, 40.0) == []


def test_a_taper_week_set_in_its_brief_is_what_the_next_taper_week_falls_from(
    tmp_path: Path,
) -> None:
    # Two taper weeks to an event on the Sunday of week 1; the brief asks 60 of
    # week 0, under its 75. Week 1: 60 x 0.5 / 0.75 = 40, x 6 / 7.
    methodology = loaded(tmp_path, four_phases)
    built = build_outline(replace(inputs(methodology, event_day=sunday(1)), first_target=60.0))

    assert [one.set_by for one in built.weeks] == ["brief", "progression"]
    assert targets(built) == pytest.approx([60.0, 240 / 7])
    assert validate_outline(built, methodology, 40.0) == []


def test_a_taper_week_may_not_be_made_heavier_by_its_brief(tmp_path: Path) -> None:
    given = replace(inputs(loaded(tmp_path, four_phases), event_day=sunday(1)), first_target=76.0)

    with pytest.raises(ValueError, match="above the most"):
        build_outline(given)


def test_a_recovery_week_set_in_its_brief_leaves_the_next_build_week_where_it_was(
    tmp_path: Path,
) -> None:
    # Place 2: a recovery week, which the brief makes 50 in place of 70. The
    # next build week climbs from the reference load, 100 x 1.05, as without it.
    methodology = loaded(tmp_path, no_ramp)
    built = build_outline(replace(inputs(methodology, first_position=2), first_target=50.0))

    assert [one.set_by for one in built.weeks[:4]] == [
        "brief",
        "progression",
        "progression",
        "progression",
    ]
    assert targets(built)[:4] == pytest.approx([50.0, 105.0, 110.25, 77.175])
    assert validate_outline(built, methodology, 40.0) == []


def test_a_week_of_no_planned_days_takes_a_brief_of_nothing_and_refuses_more(
    tmp_path: Path,
) -> None:
    given = inputs(loaded(tmp_path, four_phases), event_day=FIRST)

    built = build_outline(replace(given, first_target=0.0))

    assert [(one.planned_days, one.target_load, one.set_by) for one in built.weeks] == [
        (0, 0.0, "brief")
    ]
    with pytest.raises(ValueError, match="above the most"):
        build_outline(replace(given, first_target=1.0))


def test_a_week_of_no_planned_days_aims_at_nothing_when_its_brief_asks_within_tied_of_it(
    tmp_path: Path,
) -> None:
    # Half of `TIED` above 0: within the bound the check and the outline allow,
    # and still no load for a week of no planned days.
    given = inputs(loaded(tmp_path, four_phases), event_day=FIRST)

    built = build_outline(replace(given, first_target=5e-10))

    assert [(one.planned_days, one.target_load, one.set_by) for one in built.weeks] == [
        (0, 0.0, "brief")
    ]


# --- a load the athlete typed, taken as typed (decided by the athlete on 2026-12-11) -------


def test_a_first_target_over_the_most_taken_as_typed_is_the_first_weeks(tmp_path: Path) -> None:
    # The most is the ramp's cut, 280 + 28 / c; the athlete typed twice it. Week 0
    # aims at it, set by the brief; week 1 is cut by the ramp from the fitness week 0
    # leaves, 40 + c x (2 x most - 40) after a full week of it, and the progression
    # (1.05 x 2 x most) is far above that.
    methodology = loaded(tmp_path)
    most = 280 + 28 / C
    built = build_outline(
        replace(inputs(methodology), first_target=2 * most, first_target_as_typed=True)
    )

    assert [one.set_by for one in built.weeks[:2]] == ["brief", "ramp"]
    after = 40.0 + C * (2 * most / 7 - 40.0)
    assert targets(built)[:2] == pytest.approx([2 * most, most_under(4.0, after)])
    # W-RAMP finds the week the athlete asked, and only it.
    found = validate_outline(built, methodology, 40.0)
    assert [(one.invariant, one.where.week_first_day) for one in found] == [("W-RAMP", FIRST)]


def test_a_first_target_over_the_most_is_refused_unless_taken_as_typed(tmp_path: Path) -> None:
    given = replace(inputs(loaded(tmp_path)), first_target=280 + 28 / C + 1e-6)

    with pytest.raises(ValueError, match="above the most"):
        build_outline(given)
    assert build_outline(replace(given, first_target_as_typed=True)).weeks[0].target_load == (
        given.first_target
    )


def test_a_first_target_under_the_most_is_the_same_taken_as_typed_or_not(tmp_path: Path) -> None:
    given = replace(inputs(loaded(tmp_path)), first_target=200.0)

    assert build_outline(replace(given, first_target_as_typed=True)) == build_outline(given)


def test_a_taper_week_taken_as_typed_may_be_made_heavier(tmp_path: Path) -> None:
    # Above its own 75; the next taper week falls from it: 76 x 0.5 / 0.75 x 6 / 7.
    given = replace(
        inputs(loaded(tmp_path, four_phases), event_day=sunday(1)),
        first_target=76.0,
        first_target_as_typed=True,
    )

    built = build_outline(given)

    assert [one.set_by for one in built.weeks] == ["brief", "progression"]
    assert targets(built) == pytest.approx([76.0, 76 * 4 / 7])


def test_a_week_of_no_planned_days_refuses_more_than_nothing_even_taken_as_typed(
    tmp_path: Path,
) -> None:
    given = replace(
        inputs(loaded(tmp_path, four_phases), event_day=FIRST),
        first_target=1.0,
        first_target_as_typed=True,
    )

    with pytest.raises(ValueError, match="above the most"):
        build_outline(given)


def test_only_a_first_target_is_taken_as_typed(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="only a first week's target"):
        replace(inputs(loaded(tmp_path)), first_target_as_typed=True)
