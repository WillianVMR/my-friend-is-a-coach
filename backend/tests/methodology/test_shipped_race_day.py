"""The race day's numbers that ship (step B1 of stage 5).

Every number is held against the proposal of 2026-12-18 (`b1-numbers-proposed.md`),
not yet accepted by the athlete, as the checker's rulings built it: no run ceiling at
or above the run's LTHR (1), no bike warm-up in a triathlon (5), a custom triathlon's
cut points at the midpoints of the named formats' legs (6). The half's and the full's
ranges are held to the Long distance file's, read from that file.
"""

import hashlib
import itertools
from typing import Any

import pytest

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.race.numbers import (
    RACE_DAY_FILE,
    LoadedRaceDay,
    Warmup,
    WarmupBlock,
    WarmupRepeat,
    load_race_day,
)
from app.methodology.schema import KeyTemplate, LevelRef, Repeat, Step
from app.methodology.threshold_tests import THRESHOLD_TESTS_FILE
from tests.methodology.test_long_distance_file import LONG_DISTANCE_SHA256
from tests.methodology.test_norwegian import NORWEGIAN_SHA256
from tests.methodology.test_pyramidal import PYRAMIDAL_SHA256
from tests.methodology.test_shipped import POLARIZED_SHA256
from tests.methodology.test_shipped_threshold_tests import THRESHOLD_TESTS_SHA256

# The SHA-256 of `race_day.yaml` as proposed on 2026-12-18, not yet accepted by the
# athlete. A change to the file changes this constant: review it against the file's
# sources, have the athlete accept the numbers, and write the day in the file's header.
RACE_DAY_SHA256 = "daf38286e6bdc3fbccce784aeb1f2eb8cfc1603628495acaf1b62aa77c9ed87c"

EASY_RUN = ("threshold_pace", (0.78, 0.88))
RUN_RECOVERY = ("threshold_pace", (0.65, 0.78))
EASY_RIDE = ("lthr", (0.69, 0.83), (0.56, 0.75))
EASY_SWIM = ("css", (8.0, 14.0))


@pytest.fixture(scope="module")
def shipped() -> LoadedRaceDay:
    return load_race_day()


@pytest.fixture(scope="module")
def long_distance() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "long_distance.yaml")


def written(steps: Warmup) -> list[Any]:
    """A step as (type, seconds, its target or "race"), a repeat as (count, its steps)."""

    def plain(step: Any) -> tuple[Any, ...]:
        if step.target is None:
            return (step.type, step.duration, "race")
        target = step.target
        if target.anchor == "lthr":
            return (
                step.type,
                step.duration,
                (target.anchor, target.range, target.power_equivalent),
            )
        return (step.type, step.duration, (target.anchor, target.range))

    return [
        (item.count, tuple(plain(one) for one in item.steps))
        if isinstance(item, WarmupRepeat)
        else plain(item)
        for item in steps
    ]


def seconds(steps: Warmup) -> int:
    return sum(
        item.count * sum(one.duration for one in item.steps)
        if isinstance(item, WarmupRepeat)
        else item.duration
        for item in steps
    )


def blocks(warmup: tuple[WarmupBlock, ...]) -> list[tuple[str, int]]:
    return [(block.sport, seconds(block.steps)) for block in warmup]


def test_the_shipped_file_is_the_one_pinned(shipped: LoadedRaceDay) -> None:
    data = RACE_DAY_FILE.read_bytes()

    assert hashlib.sha256(data).hexdigest() == RACE_DAY_SHA256, (
        "race_day.yaml changed: review the change against its sources, have the athlete "
        "accept the numbers, and pin the new hash"
    )
    assert shipped.sha256 == RACE_DAY_SHA256
    assert shipped.file.version == 1


def test_it_says_it_is_proposed_and_not_yet_accepted() -> None:
    header = RACE_DAY_FILE.read_text(encoding="utf-8").split("\nversion:")[0]

    assert "PROPOSED ON 2026-12-18 AND NOT YET ACCEPTED BY THE ATHLETE" in header


def test_no_methodology_file_nor_the_threshold_tests_changed() -> None:
    pinned = {
        INSTALLED_DIR / "polarized_80_20.yaml": POLARIZED_SHA256,
        INSTALLED_DIR / "pyramidal.yaml": PYRAMIDAL_SHA256,
        INSTALLED_DIR / "norwegian.yaml": NORWEGIAN_SHA256,
        INSTALLED_DIR / "long_distance.yaml": LONG_DISTANCE_SHA256,
        THRESHOLD_TESTS_FILE: THRESHOLD_TESTS_SHA256,
    }

    assert {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in pinned} == pinned
    # The race day is not a file of the methodologies' directory.
    assert RACE_DAY_FILE.parent != INSTALLED_DIR
    assert not (INSTALLED_DIR / RACE_DAY_FILE.name).exists()


def test_the_triathlons_ranges_and_ceilings(shipped: LoadedRaceDay) -> None:
    assert [
        (
            row.id,
            row.swim.range,
            row.bike.range,
            row.bike.power_equivalent,
            row.run.range,
            row.hr_ceiling,
        )
        for row in shipped.file.triathlon.rows
    ] == [
        ("sprint", (-2, 2), (0.93, 1.00), (0.95, 1.04), (0.97, 1.02), None),
        ("olympic", (0, 3), (0.91, 0.98), (0.90, 0.95), (0.94, 0.99), None),
        ("half", (2, 6), (0.81, 0.88), (0.77, 0.83), (0.86, 0.91), 0.92),
        ("full", (5, 9), (0.78, 0.84), (0.68, 0.74), (0.78, 0.84), 0.87),
    ]


def test_a_custom_triathlons_cut_points_are_the_midpoints(shipped: LoadedRaceDay) -> None:
    bands = shipped.file.triathlon.bands
    legs = {
        "swim": (750, 1_500, 1_900, 3_800),
        "bike": (20_000, 40_000, 90_000, 180_000),
        "run": (5_000, 10_000, 21_100, 42_200),
    }

    for sport, lengths in legs.items():
        cut = [band.under_m for band in getattr(bands, sport)][:-1]
        assert cut == [(a + b) // 2 for a, b in itertools.pairwise(lengths)]
    assert [band.under_m for band in bands.swim] == [1_125, 1_700, 2_850, None]
    assert [band.under_m for band in bands.bike] == [30_000, 65_000, 135_000, None]
    assert [band.under_m for band in bands.run] == [7_500, 15_550, 31_650, None]


def test_the_triathlons_warm_ups(shipped: LoadedRaceDay) -> None:
    rows = {row.id: row for row in shipped.file.triathlon.rows}
    swim_pick_ups = (("work", 15, "race"), ("recovery", 45, EASY_SWIM))

    # 10 + 6 + 4 x (15 s + 45 s) = 20 minutes; the half 6 + 2 = 8; the full 5.
    assert blocks(rows["sprint"].warmup) == [("run", 600), ("swim", 600)]
    assert blocks(rows["olympic"].warmup) == [("run", 600), ("swim", 600)]
    assert blocks(rows["half"].warmup) == [("swim", 480)]
    assert blocks(rows["full"].warmup) == [("swim", 300)]
    for name in ("sprint", "olympic"):
        run, swim = rows[name].warmup
        assert written(run.steps) == [("warmup", 600, EASY_RUN)]
        assert written(swim.steps) == [("warmup", 360, EASY_SWIM), (4, swim_pick_ups)]
    assert written(rows["half"].warmup[0].steps) == [
        ("warmup", 360, EASY_SWIM),
        (2, swim_pick_ups),
    ]
    assert written(rows["full"].warmup[0].steps) == [("warmup", 300, EASY_SWIM)]


def test_the_running_rows(shipped: LoadedRaceDay) -> None:
    running = shipped.file.running
    pick_ups = (("work", 20, "race"), ("recovery", 40, RUN_RECOVERY))

    assert [(row.id, row.run.range, row.hr_ceiling) for row in running.rows] == [
        ("five_k", (1.00, 1.06), None),
        ("ten_k", (0.97, 1.02), None),
        ("half_marathon", (0.92, 0.97), 0.99),
        ("marathon", (0.80, 0.90), 0.94),
        ("ultra", (0.70, 0.80), 0.89),
    ]
    assert [band.ends for band in running.by_distance] == [
        (None, 7_500),
        (7_500, 15_000),
        (15_000, 30_000),
        (30_000, 50_000),
        (50_000, None),
    ]
    minutes = 60
    assert [band.ends for band in running.by_duration] == [
        (None, 30 * minutes),
        (30 * minutes, 75 * minutes),
        (75 * minutes, 165 * minutes),
        (165 * minutes, 300 * minutes),
        (300 * minutes, None),
    ]
    warmups = [row.warmup for row in running.rows]
    # 14, 14, 10, 5 and 0 minutes.
    assert [seconds(one) for one in warmups] == [840, 840, 600, 300, 0]
    assert written(warmups[0]) == [("warmup", 600, EASY_RUN), (4, pick_ups)]
    assert written(warmups[1]) == [("warmup", 600, EASY_RUN), (4, pick_ups)]
    assert written(warmups[2]) == [("warmup", 480, EASY_RUN), (2, pick_ups)]
    assert written(warmups[3]) == [("warmup", 300, EASY_RUN)]


def test_the_cycling_rows(shipped: LoadedRaceDay) -> None:
    cycling = shipped.file.cycling
    hour = 3_600

    assert [(row.id, row.bike.range, row.bike.power_equivalent) for row in cycling.rows] == [
        ("under_30_min", (1.00, 1.06), (1.05, 1.15)),
        ("to_1h30", (0.94, 1.02), (0.90, 1.04)),
        ("to_4h", (0.84, 0.93), (0.80, 0.89)),
        ("to_8h", (0.78, 0.86), (0.70, 0.79)),
        ("over_8h", (0.69, 0.80), (0.60, 0.70)),
    ]
    assert [band.ends for band in cycling.by_duration] == [
        (None, hour // 2),
        (hour // 2, 3 * hour // 2),
        (3 * hour // 2, 4 * hour),
        (4 * hour, 8 * hour),
        (8 * hour, None),
    ]
    warmups = [row.warmup for row in cycling.rows]
    surges = (("work", 30, "race"), ("recovery", 90, EASY_RIDE))
    # 12 + 3 x 2 + 3 = 21 minutes; 10 + 2 x 2 + 1 = 15; 10; none; none.
    assert [seconds(one) for one in warmups] == [1_260, 900, 600, 0, 0]
    assert written(warmups[0]) == [
        ("warmup", 720, EASY_RIDE),
        (3, surges),
        ("warmup", 180, EASY_RIDE),
    ]
    assert written(warmups[1]) == [
        ("warmup", 600, EASY_RIDE),
        (2, surges),
        ("warmup", 60, EASY_RIDE),
    ]
    assert written(warmups[2]) == [("warmup", 600, EASY_RIDE)]


def test_the_swimming_rows(shipped: LoadedRaceDay) -> None:
    swimming = shipped.file.swimming
    pick_ups = (("work", 15, "race"), ("recovery", 45, EASY_SWIM))

    assert [(row.id, row.swim.range) for row in swimming.rows] == [
        ("under_800_m", (-4, -1)),
        ("to_2_5_km", (-1, 2)),
        ("to_7_5_km", (2, 4)),
        ("to_15_km", (6, 10)),
        ("to_30_km", (10, 20)),
        ("over_30_km", (20, 30)),
    ]
    assert [band.ends for band in swimming.by_distance] == [
        (None, 800),
        (800, 2_500),
        (2_500, 7_500),
        (7_500, 15_000),
        (15_000, 30_000),
        (30_000, None),
    ]
    warmups = [row.warmup for row in swimming.rows]
    assert [seconds(one) for one in warmups] == [600, 600, 480, 300, 300, 300]
    assert written(warmups[0]) == [("warmup", 360, EASY_SWIM), (4, pick_ups)]
    assert written(warmups[2]) == [("warmup", 360, EASY_SWIM), (2, pick_ups)]
    assert written(warmups[5]) == [("warmup", 300, EASY_SWIM)]


def _template(loaded: LoadedMethodology, template_id: str) -> KeyTemplate:
    (found,) = [t for t in loaded.phase("peak").key_sessions.templates if t.id == template_id]
    return found


def _race_step(template: KeyTemplate) -> Step:
    """The step a template is raced at: a long session's late block, or a race-pace set's
    work."""
    plain: list[Step] = []
    for step in template.steps:
        plain.extend(step.steps if isinstance(step, Repeat) else (step,))
    work = [step for step in plain if step.type == "work"]
    late = [s for s in work if isinstance(s.duration, LevelRef) and s.duration.level == "late"]
    (found,) = late or work
    return found


def test_the_half_and_the_full_are_the_long_distance_files(
    shipped: LoadedRaceDay, long_distance: LoadedMethodology
) -> None:
    rows = {row.id: row for row in shipped.file.triathlon.rows}
    for distance in ("half", "full"):
        row = rows[distance]
        swim = _race_step(_template(long_distance, f"swim_{distance}_race_pace")).target
        bike = _race_step(_template(long_distance, f"bike_{distance}_durability")).target
        run_id = "run_half_race_pace" if distance == "half" else "run_full_durability"
        run = _race_step(_template(long_distance, run_id)).target

        assert row.swim == swim
        assert row.bike == bike
        assert row.run == run
    # The half's power is also its race-pace ride's on the trainer.
    trainer = _race_step(_template(long_distance, "bike_half_race_pace")).target
    assert trainer.range == rows["half"].bike.power_equivalent
