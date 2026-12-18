"""The raise held for an outline's first week (spec 10.2, 13.2; step 7 of stage 4, ruling 2).

Every number is made up and worked out by hand, as in `tests.planner.test_outline`: the
made-up file's cycle is 2 build weeks at 5% above the last build week and 1 recovery
week at 70% of it; `no_ramp` drops its ramp. Unless a test says otherwise the reference
load is 100 and the fitness 40.
"""

from dataclasses import replace
from pathlib import Path

import pytest

from app.planner.outline import FirstWeek, OutlineInputs, build_outline, first_week
from app.validation.outline import validate_outline
from tests.planner.outlines import (
    C,
    four_phases,
    inputs,
    loaded,
    most_under,
    no_ramp,
    sunday,
    targets,
)


def held(one: OutlineInputs) -> OutlineInputs:
    return replace(one, raise_held=True)


def test_a_held_first_build_week_aims_at_the_reference_load_and_the_next_build_on_it(
    tmp_path: Path,
) -> None:
    methodology = loaded(tmp_path, no_ramp)
    plain = build_outline(inputs(methodology))
    built = build_outline(held(inputs(methodology)))

    assert targets(plain)[:4] == pytest.approx([105.0, 110.25, 77.175, 115.7625])
    assert targets(built)[:4] == pytest.approx(
        [
            100.0,  # the reference load itself, not 100 x 1.05
            105.0,  # 100 x 1.05: the week after builds on the first week's target
            73.5,  # 105 x 0.7
            110.25,  # 105 x 1.05, across the recovery week
        ]
    )
    assert [one.kind for one in built.weeks] == [one.kind for one in plain.weeks]
    assert {one.set_by for one in built.weeks} == {"progression"}
    assert validate_outline(built, methodology, 40.0) == []


def test_first_week_answers_what_the_held_outline_gives_its_first_week(tmp_path: Path) -> None:
    one = held(inputs(loaded(tmp_path, no_ramp)))

    found = first_week(one)

    assert found == FirstWeek(
        kind="build", planned_days=7, target=100.0, set_by="progression", most=None
    )
    assert build_outline(one).weeks[0].target_load == found.target


def test_the_ramp_still_cuts_a_held_week(tmp_path: Path) -> None:
    # The made-up file's ramp of 4, a fitness of 40 and a reference load of 500: held, the
    # progression is 500; the most under the ramp is 7 (40 + 4 / c) = 462.388..., lower.
    methodology = loaded(tmp_path)
    built = build_outline(held(inputs(methodology, reference_load=500.0)))

    cut = 280 + 28 / C
    assert cut == pytest.approx(most_under(4, 40))
    assert built.weeks[0].set_by == "ramp"
    # Week 1 builds on the cut value: 1.05 x cut, under its ramp as in the plain outline.
    assert targets(built)[:2] == pytest.approx([cut, 1.05 * cut])
    assert first_week(held(inputs(methodology, reference_load=500.0))).most == pytest.approx(cut)
    assert validate_outline(built, methodology, 40.0) == []


def test_the_ceiling_still_cuts_a_held_week(tmp_path: Path) -> None:
    # Held, the progression is 120; the base's ceiling of 100 cuts it. Week 1: 100 x 1.05 =
    # 105, cut to 100 again; week 2 a recovery week at 100 x 0.7.
    methodology = loaded(tmp_path, no_ramp)
    built = build_outline(held(inputs(methodology, reference_load=120.0, ceilings={"base": 100.0})))

    assert [one.set_by for one in built.weeks[:3]] == ["ceiling", "ceiling", "progression"]
    assert targets(built)[:3] == pytest.approx([100.0, 100.0, 70.0])


def test_a_held_week_under_its_ceiling_is_set_by_the_progression(tmp_path: Path) -> None:
    # Plain, 100 x 1.05 = 105 is cut to the ceiling of 102; held, 100 stands.
    methodology = loaded(tmp_path, no_ramp)
    one = inputs(methodology, ceilings={"base": 102.0})

    assert (build_outline(one).weeks[0].set_by, targets(build_outline(one))[0]) == (
        "ceiling",
        102.0,
    )
    assert (build_outline(held(one)).weeks[0].set_by, targets(build_outline(held(one)))[0]) == (
        "progression",
        100.0,
    )


def test_a_recovery_first_week_is_unchanged_by_the_raise_held(tmp_path: Path) -> None:
    # Place 2 of the cycle: 100 x 0.7, held or not; the weeks after are the same too.
    one = inputs(loaded(tmp_path, no_ramp), first_position=2)

    assert targets(build_outline(held(one))) == targets(build_outline(one))
    assert targets(build_outline(one))[:2] == pytest.approx([70.0, 105.0])
    assert first_week(held(one)) == first_week(one)


def test_a_taper_first_week_is_unchanged_by_the_raise_held(tmp_path: Path) -> None:
    # Two weeks to an event on the Sunday of week 1, both of the taper: 0.75 x 100, then
    # 0.5 x 100 over the six days planned before the event, 50 x 6 / 7.
    one = inputs(loaded(tmp_path, four_phases), event_day=sunday(1))

    assert [week.kind for week in build_outline(one).weeks] == ["taper", "taper"]
    assert targets(build_outline(held(one))) == targets(build_outline(one))
    assert targets(build_outline(one)) == pytest.approx([75.0, 50.0 * 6 / 7])
    assert first_week(held(one)) == first_week(one)


def test_a_load_set_in_a_brief_wins_over_the_raise_held(tmp_path: Path) -> None:
    # The brief asks 200, under the most 462.388...: the first week aims at it, held or not,
    # and the weeks after build on it (200 x 1.05, then 210 x 0.7).
    methodology = loaded(tmp_path)
    one = replace(inputs(methodology), first_target=200.0)

    built = build_outline(held(one))

    assert targets(built) == targets(build_outline(one))
    assert built.weeks[0].set_by == "brief"
    assert targets(built)[:3] == pytest.approx([200.0, 210.0, 147.0])


def test_only_true_or_false_holds_the_raise(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="raise is held"):
        replace(inputs(loaded(tmp_path, no_ramp)), raise_held=1)  # type: ignore[arg-type]
