"""A session set on other thresholds (`on_thresholds`, `can_set`; step 14 of stage 3).

The made-up file of three sports (`tests.methodology.documents`). Every session is
made on the thresholds of `BEFORE` (an FTP of 250 W, an LTHR of 160 bpm, a
threshold pace of 270 s/km and a CSS of 100 s/100 m) and set on those of `AFTER`
(300 W, 150 bpm, 240 s/km and 90 s/100 m), all made up. Every expected number is
worked out by hand beside it; the property at the end holds that a session set on
other thresholds is the session made from its template on them, heart rate ceilings
and the run's LTHR drawn too.
"""

from dataclasses import replace
from datetime import date, time
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.methodology.loader import LoadedMethodology, load_file
from app.methodology.schema import FillTemplate, KeyTemplate
from app.planner.model import (
    PlannedHrCeiling,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Snapshot,
)
from app.planner.sessions import can_resolve, can_set, fill_session, key_session, on_thresholds
from tests.methodology.documents import three_sports, write
from tests.strategies import (
    hr_ceilinged,
    made_up,
    shown_made_up,
    shown_polarized,
    shown_pyramidal,
    snapshots,
)

BEFORE = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=100.0)
AFTER = Snapshot(ftp=300.0, lthr=150.0, threshold_pace=240.0, css=90.0)

DAY = date(2026, 11, 26)
START = time(18, 0)
TOLERANCE = 1e-9  # a load carries the float error of a sum


@pytest.fixture(scope="module")
def three(tmp_path_factory: pytest.TempPathFactory) -> LoadedMethodology:
    return load_file(write(tmp_path_factory.mktemp("three_sports"), three_sports()))


def key_of(methodology: LoadedMethodology, template_id: str) -> KeyTemplate:
    (found,) = [
        one for one in methodology.methodology.key_sessions.templates if one.id == template_id
    ]
    return found


def fill_of(methodology: LoadedMethodology, template_id: str) -> FillTemplate:
    (found,) = [
        one for one in methodology.methodology.fill_sessions.templates if one.id == template_id
    ]
    return found


def test_a_ride_by_power_takes_the_new_ftp_and_keeps_its_load(three: LoadedMethodology) -> None:
    made = key_session(
        key_of(three, "bike_made_up_intervals"), 0, day=DAY, start=START, snapshot=BEFORE
    )

    moved = on_thresholds(made, AFTER)

    # At 300 W: warm-up and cool-down (0.5, 0.6) 150-180 W, work (1.0, 1.1)
    # 300-330 W, recovery (0.4, 0.5) 120-150 W. A ride's load reads no threshold.
    warm = PlannedStep("warmup", 600, "ftp", (0.5, 0.6), None, (150, 180))
    work = PlannedStep("work", 180, "ftp", (1.0, 1.1), None, (300, 330))
    rest = PlannedStep("recovery", 120, "ftp", (0.4, 0.5), None, (120, 150))
    cool = PlannedStep("cooldown", 300, "ftp", (0.5, 0.6), None, (150, 180))
    assert moved == replace(
        made,
        steps=(warm, PlannedRepeat(count=3, steps=(work, rest)), cool),
        snapshot=AFTER,
    )
    assert moved.load == made.load


def test_a_ride_by_heart_rate_takes_the_new_lthr_and_keeps_its_power_equivalent(
    three: LoadedMethodology,
) -> None:
    made = fill_session(
        fill_of(three, "bike_made_up_easy_outdoor"),
        3_600,
        day=DAY,
        start=START,
        snapshot=BEFORE,
        long=True,
        brick=1,
    )

    moved = on_thresholds(made, AFTER)

    # At 150 bpm: (0.7, 0.8) is 105-120 bpm; its power equivalent stays, and so
    # does the load worked out from it, the reason and the place in the brick.
    step = PlannedStep("work", 3_600, "lthr", (0.7, 0.8), (0.55, 0.7), (105, 120))
    assert moved == replace(made, steps=(step,), snapshot=AFTER)
    assert (moved.reason, moved.brick, moved.load) == ("long", 1, made.load)


def test_a_run_by_pace_takes_the_new_threshold_pace(three: LoadedMethodology) -> None:
    made = key_session(
        key_of(three, "run_made_up_repeats"), 1, day=DAY, start=START, snapshot=BEFORE
    )

    moved = on_thresholds(made, AFTER)

    # At 240 s/km, 240 / fraction, the faster end first, a half going up:
    # (0.7, 0.8) 300-342.86 -> 300-343; (1.0, 1.05) 228.57-240 -> 229-240;
    # (0.6, 0.7) 342.86-400 -> 343-400. A run's load reads no threshold: level 1
    # stays 5 / 6 x (13 / 16)^2 x 100.
    warm = PlannedStep("warmup", 900, "threshold_pace", (0.7, 0.8), None, (300, 343))
    work = PlannedStep("work", 180, "threshold_pace", (1.0, 1.05), None, (229, 240))
    rest = PlannedStep("recovery", 120, "threshold_pace", (0.6, 0.7), None, (343, 400))
    cool = PlannedStep("cooldown", 600, "threshold_pace", (0.7, 0.8), None, (300, 343))
    assert moved == replace(
        made,
        steps=(warm, PlannedRepeat(count=5, steps=(work, rest)), cool),
        snapshot=AFTER,
    )
    assert moved.load == pytest.approx(5 / 6 * 169 / 256 * 100, rel=TOLERANCE)


def test_a_run_with_a_heart_rate_ceiling_takes_the_new_run_lthr(three: LoadedMethodology) -> None:
    # The made-up file with a ceiling 5 beats below LTHR on its key templates of the
    # bike and the run (the Norwegian step of stage 3), made on a run's LTHR of 170 bpm.
    ceilinged = hr_ceilinged(three, 5)
    made = key_session(
        key_of(ceilinged, "run_made_up_repeats"),
        1,
        day=DAY,
        start=START,
        snapshot=replace(BEFORE, run_lthr=170.0),
    )
    # 170 - 5 = 165 on the work steps alone.
    assert made.steps[1] == PlannedRepeat(
        count=5,
        steps=(
            PlannedStep(
                "work",
                180,
                "threshold_pace",
                (1.0, 1.05),
                None,
                (257, 270),
                hr_ceiling=PlannedHrCeiling(below_lthr=5, beats=165),
            ),
            PlannedStep("recovery", 120, "threshold_pace", (0.6, 0.7), None, (386, 450)),
        ),
    )

    moved = on_thresholds(made, replace(AFTER, run_lthr=180.0))
    gone = on_thresholds(made, AFTER)

    # The paces as in the run by pace above; the ceiling keeps its 5 beats below
    # LTHR, its beats 180 - 5 = 175, and with no run's LTHR none. The bike's LTHR
    # of 150 is not read for a run.
    warm = PlannedStep("warmup", 900, "threshold_pace", (0.7, 0.8), None, (300, 343))
    rest = PlannedStep("recovery", 120, "threshold_pace", (0.6, 0.7), None, (343, 400))
    cool = PlannedStep("cooldown", 600, "threshold_pace", (0.7, 0.8), None, (300, 343))

    def work(beats: int | None) -> PlannedStep:
        return PlannedStep(
            "work",
            180,
            "threshold_pace",
            (1.0, 1.05),
            None,
            (229, 240),
            hr_ceiling=PlannedHrCeiling(below_lthr=5, beats=beats),
        )

    assert moved == replace(
        made,
        steps=(warm, PlannedRepeat(count=5, steps=(work(175), rest)), cool),
        snapshot=replace(AFTER, run_lthr=180.0),
    )
    assert gone == replace(
        made,
        steps=(warm, PlannedRepeat(count=5, steps=(work(None), rest)), cool),
        snapshot=AFTER,
    )
    assert can_set(made, AFTER)


def test_a_swim_by_distance_takes_new_seconds_and_a_new_load(three: LoadedMethodology) -> None:
    made = key_session(
        key_of(three, "swim_made_up_sets"), None, day=DAY, start=START, snapshot=BEFORE
    )

    moved = on_thresholds(made, AFTER)

    # At CSS 90: a step by distance lasts its metres at the middle of its pace,
    # 400 x 98 / 100 = 392 s and 200 x 90 / 100 = 180 s; paces CSS + offsets:
    # 96-100, 88-92, 100-105, 98-102.
    warm = PlannedStep("warmup", 392, "css", (6, 10), None, (96, 100), metres=400)
    work = PlannedStep("work", 180, "css", (-2, 2), None, (88, 92), metres=200)
    rest = PlannedStep("recovery", 30, "css", (10, 15), None, (100, 105))
    cool = PlannedStep("cooldown", 300, "css", (8, 12), None, (98, 102))
    assert moved == replace(
        made,
        steps=(warm, PlannedRepeat(count=4, steps=(work, rest)), cool),
        load=moved.load,
        snapshot=AFTER,
    )
    # 392 + 4 x 210 + 300 = 1,532 s. Metres 400 + 800 + 4 x 100 x 30 / 102.5
    # + 100 x 300 / 100 = 66,300 / 41. Load = hours x (speed / CSS speed)^3 x 100.
    load = 1_532 / 3_600 * (66_300 / 41 / 1_532 * 90 / 100) ** 3 * 100
    assert moved.load == pytest.approx(load, rel=TOLERANCE)
    # At CSS 100 the same sets lasted 1,652 s.
    assert made.seconds == 1_652
    assert moved.seconds == 1_532


def test_a_session_on_the_same_thresholds_is_itself(three: LoadedMethodology) -> None:
    made = key_session(
        key_of(three, "swim_made_up_sets"), None, day=DAY, start=START, snapshot=BEFORE
    )

    assert on_thresholds(made, BEFORE) == made


def test_a_threshold_a_step_is_against_missing_cannot_set_it(three: LoadedMethodology) -> None:
    ride = key_session(
        key_of(three, "bike_made_up_intervals"), 0, day=DAY, start=START, snapshot=BEFORE
    )
    no_ftp = replace(AFTER, ftp=None)

    assert not can_set(ride, no_ftp)
    with pytest.raises(ValueError, match="no ftp"):
        on_thresholds(ride, no_ftp)
    # A threshold the session is not against is not needed.
    assert can_set(ride, replace(AFTER, lthr=None, threshold_pace=None, css=None))


def swim_step(seconds: int, offsets: tuple[float, float], metres: int | None) -> PlannedSession:
    """A made-up swim of one step against CSS, made on `BEFORE`'s CSS (100)."""
    low, high = offsets
    step = PlannedStep(
        "work", seconds, "css", offsets, None, (round(100 + low), round(100 + high)), metres
    )
    return PlannedSession(
        day=DAY,
        start=START,
        sport="swim",
        environment="pool",
        template_id="a_made_up_swim",
        level=None,
        key=False,
        reason="fill",
        category="low",
        steps=(step,),
        load=0.0,
        snapshot=BEFORE,
    )


def test_a_pace_not_above_zero_cannot_set_a_swim() -> None:
    # Offsets (-20, -10) at CSS 12: the middle's pace is 12 - 15 = -3 s/100 m.
    swim = swim_step(600, (-20, -10), None)

    assert can_set(swim, replace(AFTER, css=20.0))
    assert not can_set(swim, replace(AFTER, css=12.0))
    with pytest.raises(ValueError, match="no pace above zero"):
        on_thresholds(swim, replace(AFTER, css=12.0))


def test_a_step_by_distance_shorter_than_a_second_cannot_set_a_swim() -> None:
    # 25 m at offsets (-9, -9): at CSS 10 a pace of 1 s/100 m, 25 x 1 / 100 = 0.25 s.
    swim = swim_step(23, (-9, -9), 25)

    assert not can_set(swim, replace(AFTER, css=10.0))
    with pytest.raises(ValueError, match="less than a second"):
        on_thresholds(swim, replace(AFTER, css=10.0))
    # At CSS 13, 25 x 4 / 100 = 1 s.
    assert on_thresholds(swim, replace(AFTER, css=13.0)).seconds == 1


def test_the_made_up_file_is_where_the_tests_say(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, three_sports()))
    keys = {one.id for one in loaded.methodology.key_sessions.templates}
    fills = {one.id for one in loaded.methodology.fill_sessions.templates}
    assert {"bike_made_up_intervals", "run_made_up_repeats", "swim_made_up_sets"} <= keys
    assert "bike_made_up_easy_outdoor" in fills


# --- the property -------------------------------------------------------------------------


def files() -> st.SearchStrategy[LoadedMethodology]:
    """The two shipped files, each one time in four, or a made-up file of the bike."""
    return st.integers(0, 3).flatmap(
        lambda one: (
            st.just(shown_polarized())
            if one == 0
            else st.just(shown_pyramidal())
            if one == 1
            else made_up().map(shown_made_up)
        )
    )


@given(
    files(),
    snapshots(every=True, run_lthr=True) | snapshots(run_lthr=True),
    snapshots(every=True, run_lthr=True) | snapshots(run_lthr=True),
    st.integers(1, 300),
    st.booleans(),
    st.none() | st.integers(1, 3),
    st.none() | st.integers(1, 20),
)
def test_a_session_set_on_other_thresholds_is_the_session_made_on_them(
    drawn: LoadedMethodology,
    first: Snapshot,
    second: Snapshot,
    minutes: int,
    long: bool,
    brick: int | None,
    below: int | None,
) -> None:
    # The run's LTHR and heart rate ceilings drawn too (the Norwegian step of stage 3):
    # `below` puts a ceiling that many beats below LTHR on the key templates of the
    # bike and the run that may have one (`hr_ceilinged`), None leaves the file as drawn.
    methodology = drawn if below is None else hr_ceilinged(drawn, below)
    for phase in methodology.phases.values():
        for template in phase.key_sessions.templates:
            if not can_resolve(template, first):
                continue
            levels = [None] if template.levels is None else list(range(len(template.levels)))
            for level in levels:
                made = key_session(template, level, day=DAY, start=START, snapshot=first)
                assert can_set(made, second) == can_resolve(template, second)
                if can_resolve(template, second):
                    again = key_session(template, level, day=DAY, start=START, snapshot=second)
                    assert on_thresholds(made, second) == again
        for easy in phase.fill_sessions.templates:
            if not can_resolve(easy, first):
                continue
            made = fill_session(
                easy, minutes * 60, day=DAY, start=START, snapshot=first, long=long, brick=brick
            )
            assert can_set(made, second) == can_resolve(easy, second)
            if can_resolve(easy, second):
                again = fill_session(
                    easy,
                    minutes * 60,
                    day=DAY,
                    start=START,
                    snapshot=second,
                    long=long,
                    brick=brick,
                )
                assert on_thresholds(made, second) == again
