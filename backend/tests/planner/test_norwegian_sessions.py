"""Key sessions of the shipped Norwegian file (spec 9.5, 10.2): the heart rate ceiling
and the planned load of each key template at its first level.

Every threshold is made up: an FTP of 250 W and a bike's LTHR of 160 bpm, a run's
LTHR of 170 bpm, a threshold pace of 270 s/km and a CSS of 100 s/100 m. Every
expected number is worked out by hand beside it.
"""

import math
from datetime import date, time
from itertools import pairwise

import pytest

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import KeyTemplate
from app.planner.model import PlannedHrCeiling, PlannedSession, Snapshot, flat_steps
from app.planner.sessions import key_session

SNAPSHOT = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=100.0, run_lthr=170.0)
DAY = date(2026, 11, 25)
START = time(18, 0)
TOLERANCE = 1e-9  # as in test_load: the load carries the float error of a rolling sum

WITH_HR_CEILING = {
    # The bike's LTHR less 5: 160 - 5 = 155. The run's: 170 - 5 = 165.
    "bike_threshold_8min": 155,
    "bike_threshold_12min": 155,
    "run_threshold_6min": 165,
    "run_threshold_3min": 165,
}
WITHOUT = [
    "bike_vo2_intervals",
    "run_vo2_intervals",
    "swim_threshold_100s",
    "swim_vo2_intervals",
    "swim_threshold_200s",
]


@pytest.fixture(scope="module")
def norwegian() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "norwegian.yaml")


def key_template(loaded: LoadedMethodology, template_id: str) -> KeyTemplate:
    (found,) = [t for t in loaded.methodology.key_sessions.templates if t.id == template_id]
    return found


def first_level(
    loaded: LoadedMethodology, template_id: str, snapshot: Snapshot = SNAPSHOT
) -> PlannedSession:
    return key_session(
        key_template(loaded, template_id), 0, day=DAY, start=START, snapshot=snapshot
    )


@pytest.mark.parametrize("template_id", list(WITH_HR_CEILING))
def test_a_threshold_ride_or_run_holds_its_ceiling_on_every_work_step_and_on_no_other(
    norwegian: LoadedMethodology, template_id: str
) -> None:
    template = key_template(norwegian, template_id)
    assert template.levels is not None

    for level in range(len(template.levels)):
        session = key_session(template, level, day=DAY, start=START, snapshot=SNAPSHOT)
        steps = flat_steps(session.steps)
        work = [one for one in steps if one.kind == "work"]
        assert work
        assert all(
            one.hr_ceiling == PlannedHrCeiling(below_lthr=5, beats=WITH_HR_CEILING[template_id])
            for one in work
        )
        assert all(one.hr_ceiling is None for one in steps if one.kind != "work")


@pytest.mark.parametrize("template_id", list(WITH_HR_CEILING))
def test_without_the_lthr_of_its_sport_the_ceiling_has_no_beats(
    norwegian: LoadedMethodology, template_id: str
) -> None:
    # A ride reads the bike's LTHR alone and a run the run's alone.
    if template_id.startswith("bike"):
        without = Snapshot(ftp=250.0, lthr=None, threshold_pace=270.0, css=100.0, run_lthr=170.0)
    else:
        without = Snapshot(ftp=250.0, lthr=160.0, threshold_pace=270.0, css=100.0)

    work = [
        one
        for one in flat_steps(first_level(norwegian, template_id, without).steps)
        if one.kind == "work"
    ]

    assert work
    assert all(one.hr_ceiling == PlannedHrCeiling(below_lthr=5, beats=None) for one in work)


@pytest.mark.parametrize("template_id", WITHOUT)
def test_the_swims_and_the_high_templates_hold_no_ceiling(
    norwegian: LoadedMethodology, template_id: str
) -> None:
    steps = flat_steps(first_level(norwegian, template_id).steps)

    assert all(one.hr_ceiling is None for one in steps)


# --- the planned load at the first level -------------------------------------------------------
#
# A ride: hours x NP^2 x 100, NP over one value a second, the middle of each step's
# range as a fraction of FTP (spec 8.2, 8.5). Every stretch at one value lasts at
# least 120 s, so of the N - 29 rolling 30-second averages, L - 29 lie wholly inside a
# stretch of L seconds at v, and the 29 across each change from a to b are
# a + (b - a) x k / 30 for k = 1 to 29. NP^4 is the mean of their fourth powers.
# Middles: warm-up (0.56 + 0.75) / 2 = 0.655, threshold work (0.88 + 0.94) / 2 = 0.91,
# VO2 work (1.06 + 1.15) / 2 = 1.105, recovery (0.45 + 0.55) / 2 = 0.50, cool-down
# (0.45 + 0.65) / 2 = 0.55.


def across(a: float, b: float) -> float:
    """The fourth powers of the 29 rolling averages across a change from a to b, added."""
    return sum((a + (b - a) * k / 30) ** 4 for k in range(1, 30))


def ride_load(stretches: list[tuple[int, float]]) -> float:
    """hours x NP^2 x 100 for stretches of (seconds, value), each at least 30 s."""
    total = sum(seconds for seconds, _ in stretches)
    fourth = sum((seconds - 29) * value**4 for seconds, value in stretches)
    fourth += sum(across(a, b) for (_, a), (_, b) in pairwise(stretches))
    np_squared = math.sqrt(fourth / (total - 29))
    return total / 3_600 * np_squared * 100


def test_the_8_minute_ride_at_its_first_level(norwegian: LoadedMethodology) -> None:
    # 1,200 s at 0.655, 4 x (480 s at 0.91, 120 s at 0.50), 900 s at 0.55: 4,500 s.
    stretches = [(1_200, 0.655), *[(480, 0.91), (120, 0.50)] * 4, (900, 0.55)]
    planned = first_level(norwegian, "bike_threshold_8min")

    assert planned.seconds == 4_500
    assert planned.load == pytest.approx(ride_load(stretches), rel=TOLERANCE)


def test_the_12_minute_ride_at_its_first_level(norwegian: LoadedMethodology) -> None:
    # 1,200 s at 0.655, 3 x (720 s at 0.91, 120 s at 0.50), 900 s at 0.55: 4,620 s.
    stretches = [(1_200, 0.655), *[(720, 0.91), (120, 0.50)] * 3, (900, 0.55)]
    planned = first_level(norwegian, "bike_threshold_12min")

    assert planned.seconds == 4_620
    assert planned.load == pytest.approx(ride_load(stretches), rel=TOLERANCE)


def test_the_vo2_ride_at_its_first_level(norwegian: LoadedMethodology) -> None:
    # 1,200 s at 0.655, 4 x (240 s at 1.105, 180 s at 0.50), 900 s at 0.55: 3,780 s.
    stretches = [(1_200, 0.655), *[(240, 1.105), (180, 0.50)] * 4, (900, 0.55)]
    planned = first_level(norwegian, "bike_vo2_intervals")

    assert planned.seconds == 3_780
    assert planned.load == pytest.approx(ride_load(stretches), rel=TOLERANCE)


# A run: hours x mean^2 x 100, the mean of the middles weighted by seconds.
# Middles: warm-up and cool-down (0.78 + 0.88) / 2 = 0.83, recovery (0.65 + 0.78) / 2
# = 0.715. The hours times the mean squared are (sum of seconds x middle)^2 /
# (total seconds x 3,600), times 100: S^2 / (T x 36).


def test_the_vo2_run_at_its_first_level(norwegian: LoadedMethodology) -> None:
    # 900 s at 0.83, 4 x (240 s at (1.04 + 1.10) / 2 = 1.07, 180 s at 0.715), 600 s at
    # 0.83: T = 900 + 4 x 420 + 600 = 3,180 s. S = 747 + 1,027.2 + 514.8 + 498 = 2,787.
    planned = first_level(norwegian, "run_vo2_intervals")

    assert planned.seconds == 3_180
    assert planned.load == pytest.approx(2_787**2 / (3_180 * 36), rel=TOLERANCE)


def test_the_6_minute_run_at_its_first_level(norwegian: LoadedMethodology) -> None:
    # 900 s at 0.83, 4 x (360 s at (0.92 + 0.97) / 2 = 0.945, 60 s at 0.715), 600 s at
    # 0.83: T = 900 + 4 x 420 + 600 = 3,180 s. S = 747 + 1,360.8 + 171.6 + 498 = 2,777.4.
    planned = first_level(norwegian, "run_threshold_6min")

    assert planned.seconds == 3_180
    assert planned.load == pytest.approx(2_777.4**2 / (3_180 * 36), rel=TOLERANCE)


def test_the_3_minute_run_at_its_first_level(norwegian: LoadedMethodology) -> None:
    # 900 s at 0.83, 8 x (180 s at (0.95 + 1.00) / 2 = 0.975, 60 s at 0.715), 600 s at
    # 0.83: T = 900 + 8 x 240 + 600 = 3,420 s. S = 747 + 1,404 + 343.2 + 498 = 2,992.2.
    planned = first_level(norwegian, "run_threshold_3min")

    assert planned.seconds == 3_420
    assert planned.load == pytest.approx(2_992.2**2 / (3_420 * 36), rel=TOLERANCE)


# A swim: hours x ratio^3 x 100, the ratio being the average speed over the CSS speed,
# which at a CSS of 100 s/100 m is 1 m/s, so the ratio is the metres over the seconds.
# A step by distance takes its metres at CSS + the middle of its offsets, to whole
# seconds, a half going up: the warm-up 400 m at 100 + 11 = 111 s/100 m is 444 s, the
# cool-down 200 m 222 s. A rest by time covers 100 x seconds / 111 metres.


def swim_load(seconds: float, metres: float) -> float:
    return seconds / 3_600 * (metres / seconds) ** 3 * 100


def test_the_100_m_swim_at_its_first_level(norwegian: LoadedMethodology) -> None:
    # 12 x (100 m at 100 + 4.5 = 104.5 -> 105 s, 15 s covering 1,500 / 111 m).
    # T = 444 + 12 x 120 + 222 = 2,106 s; metres 400 + 1,200 + 18,000 / 111 + 200.
    planned = first_level(norwegian, "swim_threshold_100s")

    assert planned.seconds == 2_106
    assert planned.load == pytest.approx(swim_load(2_106, 1_800 + 18_000 / 111), rel=TOLERANCE)


def test_the_vo2_swim_at_its_first_level(norwegian: LoadedMethodology) -> None:
    # 6 x (100 m at 100 - 2.5 = 97.5 -> 98 s, 50 m at 111 -> 55.5 -> 56 s).
    # T = 444 + 6 x 154 + 222 = 1,590 s; metres 400 + 6 x 150 + 200 = 1,500.
    planned = first_level(norwegian, "swim_vo2_intervals")

    assert planned.seconds == 1_590
    assert planned.load == pytest.approx(swim_load(1_590, 1_500), rel=TOLERANCE)


def test_the_200_m_swim_at_its_first_level(norwegian: LoadedMethodology) -> None:
    # 6 x (200 m at 104.5 -> 209 s, 30 s covering 3,000 / 111 m).
    # T = 444 + 6 x 239 + 222 = 2,100 s; metres 400 + 1,200 + 18,000 / 111 + 200.
    planned = first_level(norwegian, "swim_threshold_200s")

    assert planned.seconds == 2_100
    assert planned.load == pytest.approx(swim_load(2_100, 1_800 + 18_000 / 111), rel=TOLERANCE)
