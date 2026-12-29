"""The workout text of a planned session (spec 14.3, `app/publishing/text.py`).

Every threshold is made up: an FTP of 250 W, an LTHR of 160 bpm, and for a run
and a swim a threshold pace of 270 s/km and a CSS of 100 s/100 m. The texts
are written out by hand from the rules of step 12: the steps only, no title; a
block per item, one blank line between; `Warm-up`, `Cool-down` or `<count>x`
above a block, nothing above a work or recovery step standing alone; a
duration in h, m and s with the parts that are 0 left out; a target in whole
percentages of its anchor, a half going up, written once when both ends round
alike; ` LTHR` after a step against LTHR.
"""

import dataclasses
import re
from datetime import date, time

import pytest

from app.methodology.benchmark_rides import shipped
from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import FillTemplate, KeyTemplate
from app.planner.model import (
    Anchor,
    Fractions,
    Item,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Snapshot,
    StepKind,
    flat_steps,
)
from app.planner.sessions import benchmark_session, fill_session, key_session, test_session
from app.publishing.text import percents, workout_text
from tests.methodology.documents import three_sports, write
from tests.strategies import shipped_threshold_tests

FTP = 250.0
LTHR = 160.0
SNAPSHOT = Snapshot(ftp=FTP, lthr=LTHR)
# A threshold pace of 270 s/km and a CSS of 100 s/100 m, made up, with the bike's too.
RUN_AND_SWIM = Snapshot(ftp=FTP, lthr=LTHR, threshold_pace=270.0, css=100.0)
DAY = date(2026, 11, 25)
START = time(18, 0)


@pytest.fixture(scope="module")
def polarized() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "polarized_80_20.yaml")


def key_template(loaded: LoadedMethodology, template_id: str) -> KeyTemplate:
    (found,) = [t for t in loaded.methodology.key_sessions.templates if t.id == template_id]
    return found


def fill_template(loaded: LoadedMethodology, template_id: str) -> FillTemplate:
    (found,) = [t for t in loaded.methodology.fill_sessions.templates if t.id == template_id]
    return found


# --- every template of the Polarized file, at its first level -------------------------------
#
# The file's ranges as percentages: 0.56-0.75 is 56-75%, 1.06-1.15 is 106-115%,
# 0.45-0.55 is 45-55%, 0.45-0.65 is 45-65%, 1.01-1.06 is 101-106%, and the
# outdoor ride's LTHR range 0.69-0.83 is 69-83% (its power_equivalent is never
# written). Level 0 of the short intervals is 4 reps of 4m work and 3m rest;
# level 0 of the long intervals is 3 reps of 8m work and 2m rest.
#
# A run's range is fractions of threshold speed: at 270 s/km the faster end is
# 270 / high and the slower 270 / low, each to whole seconds, a half going up.
#   (0.78, 0.88), warm-ups, cool-downs and easy runs: 270 / 0.88 = 306.82 -> 307 = 5:07
#     and 270 / 0.78 = 346.15 -> 346 = 5:46;
#   (0.65, 0.78), recoveries: 270 / 0.78 -> 346 = 5:46 and 270 / 0.65 = 415.38 -> 415 = 6:55;
#   (1.04, 1.10), the short intervals' work: 270 / 1.10 = 245.45 -> 245 = 4:05 and
#     270 / 1.04 = 259.62 -> 260 = 4:20;
#   (1.00, 1.03), the long intervals' work: 270 / 1.03 = 262.14 -> 262 = 4:22 and
#     270 / 1.00 = 270 = 4:30.
# Level 0 of the run's short intervals is 4 reps of 4m and 3m, of its long ones 3
# reps of 8m and 2m; the warm-up is 900 s, 15m, and the cool-down 600 s, 10m.
#
# A swim's range is an offset from the CSS: at 100 s/100 m, 100 + each end.
#   (8, 14), warm-ups, recoveries and cool-downs: 108 = 1:48 and 114 = 1:54;
#   (-4, -1), the short intervals' work: 96 = 1:36 and 99 = 1:39;
#   (-2, 0), the long intervals' work: 98 = 1:38 and 100 = 1:40;
#   (8, 15), easy swims: 108 = 1:48 and 115 = 1:55.
# Every step of a swim key session is by distance, written as its metres and mtr:
# a 400 m warm-up, a 200 m cool-down, the rest between repeats 50 m. Level 0 of the
# short intervals is 6 reps of 100 m, of the long ones 4 reps of 200 m.


def lines(*written: str) -> str:
    """A text written one line an argument, an empty one for a blank line."""
    return "\n".join(written)


EXPECTED: dict[str, str] = {
    "bike_short_intervals": lines(
        "Warm-up",
        "- 20m 56-75%",
        "",
        "4x",
        "- 4m 106-115%",
        "- 3m 45-55%",
        "",
        "Cool-down",
        "- 15m 45-65%",
    ),
    "bike_long_intervals": lines(
        "Warm-up",
        "- 20m 56-75%",
        "",
        "3x",
        "- 8m 101-106%",
        "- 2m 45-55%",
        "",
        "Cool-down",
        "- 15m 45-65%",
    ),
    # A made-up length of 5,400 s: one hour and 1,800 s, thirty minutes.
    "bike_endurance_trainer": "- 1h30m 56-75%",
    # A made-up length of 7,200 s: two hours.
    "bike_endurance_outdoor": "- 2h 69-83% LTHR",
    "run_short_intervals": lines(
        "Warm-up",
        "- 15m 5:07/km-5:46/km Pace",
        "",
        "4x",
        "- 4m 4:05/km-4:20/km Pace",
        "- 3m 5:46/km-6:55/km Pace",
        "",
        "Cool-down",
        "- 10m 5:07/km-5:46/km Pace",
    ),
    "run_long_intervals": lines(
        "Warm-up",
        "- 15m 5:07/km-5:46/km Pace",
        "",
        "3x",
        "- 8m 4:22/km-4:30/km Pace",
        "- 2m 5:46/km-6:55/km Pace",
        "",
        "Cool-down",
        "- 10m 5:07/km-5:46/km Pace",
    ),
    "swim_short_intervals": lines(
        "Warm-up",
        "- 400mtr 1:48/100m-1:54/100m Pace",
        "",
        "6x",
        "- 100mtr 1:36/100m-1:39/100m Pace",
        "- 50mtr 1:48/100m-1:54/100m Pace",
        "",
        "Cool-down",
        "- 200mtr 1:48/100m-1:54/100m Pace",
    ),
    "swim_long_intervals": lines(
        "Warm-up",
        "- 400mtr 1:48/100m-1:54/100m Pace",
        "",
        "4x",
        "- 200mtr 1:38/100m-1:40/100m Pace",
        "- 50mtr 1:48/100m-1:54/100m Pace",
        "",
        "Cool-down",
        "- 200mtr 1:48/100m-1:54/100m Pace",
    ),
    # A made-up length of 4,500 s: one hour and 900 s, fifteen minutes.
    "run_endurance_outdoor": "- 1h15m 5:07/km-5:46/km Pace",
    # A made-up length of 2,700 s: forty-five minutes.
    "run_endurance_treadmill": "- 45m 5:07/km-5:46/km Pace",
    # A made-up length of 3,000 s: fifty minutes.
    "swim_endurance_pool": "- 50m 1:48/100m-1:55/100m Pace",
    # A made-up length of 1,800 s: thirty minutes.
    "swim_endurance_open_water": "- 30m 1:48/100m-1:55/100m Pace",
}

FILL_SECONDS = {
    "bike_endurance_trainer": 5_400,
    "bike_endurance_outdoor": 7_200,
    "run_endurance_outdoor": 4_500,
    "run_endurance_treadmill": 2_700,
    "swim_endurance_pool": 3_000,
    "swim_endurance_open_water": 1_800,
}
KEY_TEMPLATES = [
    "bike_short_intervals",
    "bike_long_intervals",
    "run_short_intervals",
    "run_long_intervals",
    "swim_short_intervals",
    "swim_long_intervals",
]


def test_every_template_of_the_shipped_file_has_its_text_here(
    polarized: LoadedMethodology,
) -> None:
    # A template added to the file later fails here until its text is written above.
    methodology = polarized.methodology
    shipped = {t.id for t in methodology.key_sessions.templates} | {
        t.id for t in methodology.fill_sessions.templates
    }
    assert shipped == set(EXPECTED)


@pytest.mark.parametrize("template_id", KEY_TEMPLATES)
def test_a_key_template_at_its_first_level(polarized: LoadedMethodology, template_id: str) -> None:
    session = key_session(
        key_template(polarized, template_id), 0, day=DAY, start=START, snapshot=RUN_AND_SWIM
    )
    assert workout_text(session) == EXPECTED[template_id]


@pytest.mark.parametrize("template_id", list(FILL_SECONDS))
def test_a_fill_template_at_a_made_up_length(
    polarized: LoadedMethodology, template_id: str
) -> None:
    session = fill_session(
        fill_template(polarized, template_id),
        FILL_SECONDS[template_id],
        day=DAY,
        start=START,
        snapshot=RUN_AND_SWIM,
    )
    assert workout_text(session) == EXPECTED[template_id]


# --- every template of the Pyramidal file, at its first level -------------------------------
#
# The same made-up snapshot. What differs from the Polarized file, worked out by hand:
#   bike_threshold_intervals: level 0 is 5 reps of 6m work; its work (0.95, 1.00) is
#     95-100%, its 2m recovery 45-55%, the warm-up and cool-down as Polarized's;
#   run_tempo_intervals: level 0 is 3 reps of 10m work and 2m recovery; its work
#     (0.88, 0.94) is 270 / 0.94 = 287.23 -> 287 = 4:47 and 270 / 0.88 = 306.82 -> 307
#     = 5:07; the recovery, warm-up and cool-down as the Polarized runs';
#   swim_css_100s: level 0 is 8 reps; its work, 100 m at (0, 3), is 100 + 0 = 100 = 1:40
#     and 100 + 3 = 103 = 1:43; the rest is by time, 15 s, written 15s as any duration,
#     at (8, 14), 108 = 1:48 and 114 = 1:54, as every easy swim step.
# The three VO2 templates are copies of Polarized's short intervals, and the fill
# templates are Polarized's: their texts are the same, written once above.


@pytest.fixture(scope="module")
def pyramidal() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "pyramidal.yaml")


PYRAMIDAL_KEY_TEXTS: dict[str, str] = {
    "bike_threshold_intervals": lines(
        "Warm-up",
        "- 20m 56-75%",
        "",
        "5x",
        "- 6m 95-100%",
        "- 2m 45-55%",
        "",
        "Cool-down",
        "- 15m 45-65%",
    ),
    "bike_vo2_intervals": EXPECTED["bike_short_intervals"],
    "run_vo2_intervals": EXPECTED["run_short_intervals"],
    "run_tempo_intervals": lines(
        "Warm-up",
        "- 15m 5:07/km-5:46/km Pace",
        "",
        "3x",
        "- 10m 4:47/km-5:07/km Pace",
        "- 2m 5:46/km-6:55/km Pace",
        "",
        "Cool-down",
        "- 10m 5:07/km-5:46/km Pace",
    ),
    "swim_css_100s": lines(
        "Warm-up",
        "- 400mtr 1:48/100m-1:54/100m Pace",
        "",
        "8x",
        "- 100mtr 1:40/100m-1:43/100m Pace",
        "- 15s 1:48/100m-1:54/100m Pace",
        "",
        "Cool-down",
        "- 200mtr 1:48/100m-1:54/100m Pace",
    ),
    "swim_vo2_intervals": EXPECTED["swim_short_intervals"],
}
PYRAMIDAL_EXPECTED: dict[str, str] = {
    **PYRAMIDAL_KEY_TEXTS,
    **{template_id: EXPECTED[template_id] for template_id in FILL_SECONDS},
}


def test_every_template_of_the_pyramidal_file_has_its_text_here(
    pyramidal: LoadedMethodology,
) -> None:
    # A template added to the file later fails here until its text is written above.
    methodology = pyramidal.methodology
    shipped = {t.id for t in methodology.key_sessions.templates} | {
        t.id for t in methodology.fill_sessions.templates
    }
    assert shipped == set(PYRAMIDAL_EXPECTED)


@pytest.mark.parametrize("template_id", list(PYRAMIDAL_KEY_TEXTS))
def test_a_pyramidal_key_template_at_its_first_level(
    pyramidal: LoadedMethodology, template_id: str
) -> None:
    session = key_session(
        key_template(pyramidal, template_id), 0, day=DAY, start=START, snapshot=RUN_AND_SWIM
    )
    assert workout_text(session) == PYRAMIDAL_EXPECTED[template_id]


@pytest.mark.parametrize("template_id", list(FILL_SECONDS))
def test_a_pyramidal_fill_template_at_a_made_up_length(
    pyramidal: LoadedMethodology, template_id: str
) -> None:
    session = fill_session(
        fill_template(pyramidal, template_id),
        FILL_SECONDS[template_id],
        day=DAY,
        start=START,
        snapshot=RUN_AND_SWIM,
    )
    assert workout_text(session) == PYRAMIDAL_EXPECTED[template_id]


# --- every key template of the Norwegian file, at its first and its last level -------------
#
# The same made-up snapshot, with a run's LTHR of 170 bpm beside the bike's 160, so the
# four templates with a heart rate ceiling carry it on their work steps: a ceiling adds
# nothing to the text. Worked out by hand:
#   bike_threshold_8min: 4 reps at the first level, 7 at the last; its work, 8m at
#     (0.88, 0.94), is 88-94%; its 2m recovery 45-55%; the warm-up and cool-down as
#     every ride's above;
#   bike_threshold_12min: 3 reps, then 5; 12m at 88-94% and 2m at 45-55%;
#   bike_vo2_intervals: Pyramidal's, so Polarized's short intervals at the first level;
#     at the last, 6 reps of 5m work and 2m30s rest;
#   run_vo2_intervals: Polarized's short intervals at the first level, 6 reps at the last;
#   run_threshold_6min: 4 reps, then 6; its work, 6m at (0.92, 0.97), is
#     270 / 0.97 = 278.35 -> 278 = 4:38 and 270 / 0.92 = 293.48 -> 293 = 4:53; its
#     1m recovery at (0.65, 0.78), 5:46-6:55, as every run recovery;
#   run_threshold_3min: 8 reps, then 12; its work, 3m at (0.95, 1.00), is
#     270 / 1.00 = 270 = 4:30 and 270 / 0.95 = 284.21 -> 284 = 4:44; 1m recovery as above;
#   swim_threshold_100s: 12 reps, then 25; its work, 100 m at (3, 6), is 100 + 3 = 103 =
#     1:43 and 100 + 6 = 106 = 1:46; the rest, 15s by time at (8, 14), 1:48-1:54;
#   swim_vo2_intervals: Polarized's short intervals at the first level, 12 reps at the last;
#   swim_threshold_200s: 6 reps, then 12; 200 m at 1:43-1:46 and 30s at 1:48-1:54.
# The fill templates are Pyramidal's, and so Polarized's: their texts are written above.

NORWEGIAN_SNAPSHOT = dataclasses.replace(RUN_AND_SWIM, run_lthr=170.0)


@pytest.fixture(scope="module")
def norwegian() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "norwegian.yaml")


def ride(reps: int, work: str, rest: str) -> str:
    return lines(
        "Warm-up",
        "- 20m 56-75%",
        "",
        f"{reps}x",
        f"- {work}",
        f"- {rest}",
        "",
        "Cool-down",
        "- 15m 45-65%",
    )


def a_run(reps: int, work: str, rest: str) -> str:
    return lines(
        "Warm-up",
        "- 15m 5:07/km-5:46/km Pace",
        "",
        f"{reps}x",
        f"- {work}",
        f"- {rest}",
        "",
        "Cool-down",
        "- 10m 5:07/km-5:46/km Pace",
    )


def a_swim(reps: int, work: str, rest: str) -> str:
    return lines(
        "Warm-up",
        "- 400mtr 1:48/100m-1:54/100m Pace",
        "",
        f"{reps}x",
        f"- {work}",
        f"- {rest}",
        "",
        "Cool-down",
        "- 200mtr 1:48/100m-1:54/100m Pace",
    )


# Each key template's text at its first level and at its last.
NORWEGIAN_KEY_TEXTS: dict[str, tuple[str, str]] = {
    "bike_threshold_8min": (
        ride(4, "8m 88-94%", "2m 45-55%"),
        ride(7, "8m 88-94%", "2m 45-55%"),
    ),
    "bike_threshold_12min": (
        ride(3, "12m 88-94%", "2m 45-55%"),
        ride(5, "12m 88-94%", "2m 45-55%"),
    ),
    "bike_vo2_intervals": (
        EXPECTED["bike_short_intervals"],
        ride(6, "5m 106-115%", "2m30s 45-55%"),
    ),
    "run_vo2_intervals": (
        EXPECTED["run_short_intervals"],
        a_run(6, "4m 4:05/km-4:20/km Pace", "3m 5:46/km-6:55/km Pace"),
    ),
    "run_threshold_6min": (
        a_run(4, "6m 4:38/km-4:53/km Pace", "1m 5:46/km-6:55/km Pace"),
        a_run(6, "6m 4:38/km-4:53/km Pace", "1m 5:46/km-6:55/km Pace"),
    ),
    "run_threshold_3min": (
        a_run(8, "3m 4:30/km-4:44/km Pace", "1m 5:46/km-6:55/km Pace"),
        a_run(12, "3m 4:30/km-4:44/km Pace", "1m 5:46/km-6:55/km Pace"),
    ),
    "swim_threshold_100s": (
        a_swim(12, "100mtr 1:43/100m-1:46/100m Pace", "15s 1:48/100m-1:54/100m Pace"),
        a_swim(25, "100mtr 1:43/100m-1:46/100m Pace", "15s 1:48/100m-1:54/100m Pace"),
    ),
    "swim_vo2_intervals": (
        EXPECTED["swim_short_intervals"],
        a_swim(12, "100mtr 1:36/100m-1:39/100m Pace", "50mtr 1:48/100m-1:54/100m Pace"),
    ),
    "swim_threshold_200s": (
        a_swim(6, "200mtr 1:43/100m-1:46/100m Pace", "30s 1:48/100m-1:54/100m Pace"),
        a_swim(12, "200mtr 1:43/100m-1:46/100m Pace", "30s 1:48/100m-1:54/100m Pace"),
    ),
}


def test_every_template_of_the_norwegian_file_has_its_text_here(
    norwegian: LoadedMethodology,
) -> None:
    # A template added to the file later fails here until its text is written above.
    methodology = norwegian.methodology
    assert {t.id for t in methodology.key_sessions.templates} == set(NORWEGIAN_KEY_TEXTS)
    assert {t.id for t in methodology.fill_sessions.templates} == set(FILL_SECONDS)


@pytest.mark.parametrize("template_id", list(NORWEGIAN_KEY_TEXTS))
def test_a_norwegian_key_template_at_its_first_and_its_last_level(
    norwegian: LoadedMethodology, template_id: str
) -> None:
    template = key_template(norwegian, template_id)
    assert template.levels is not None
    first, last = NORWEGIAN_KEY_TEXTS[template_id]

    for level, expected in ((0, first), (len(template.levels) - 1, last)):
        session = key_session(template, level, day=DAY, start=START, snapshot=NORWEGIAN_SNAPSHOT)
        assert workout_text(session) == expected


@pytest.mark.parametrize("template_id", list(FILL_SECONDS))
def test_a_norwegian_fill_template_at_a_made_up_length(
    norwegian: LoadedMethodology, template_id: str
) -> None:
    session = fill_session(
        fill_template(norwegian, template_id),
        FILL_SECONDS[template_id],
        day=DAY,
        start=START,
        snapshot=NORWEGIAN_SNAPSHOT,
    )
    assert workout_text(session) == EXPECTED[template_id]


def test_a_heart_rate_ceiling_adds_nothing_to_the_text(norwegian: LoadedMethodology) -> None:
    # The same session with its ceilings and with them taken off writes the same text.
    for template_id in ("bike_threshold_8min", "run_threshold_6min"):
        session = key_session(
            key_template(norwegian, template_id),
            0,
            day=DAY,
            start=START,
            snapshot=NORWEGIAN_SNAPSHOT,
        )
        work = [one for one in flat_steps(session.steps) if one.kind == "work"]
        assert work
        assert all(one.hr_ceiling is not None for one in work)
        without = dataclasses.replace(
            session,
            steps=tuple(
                dataclasses.replace(
                    item,
                    steps=tuple(dataclasses.replace(one, hr_ceiling=None) for one in item.steps),
                )
                if isinstance(item, PlannedRepeat)
                else dataclasses.replace(item, hr_ceiling=None)
                for item in session.steps
            ),
        )
        assert workout_text(without) == workout_text(session)


# --- every key template of the Long distance file, at its first and its last level -------------
#
# The same made-up snapshot. The file's key templates stand in its phases: its six of the
# base and the build are Pyramidal's, whose texts are written above, and the peak and the
# taper add ten more, worked out by hand:
#   bike_half_durability: easy 1h40m at the outdoor ride's 69-83% of LTHR, then the late
#     block, 20m at (0.81, 0.88), 81-88% LTHR, then 10m easy; at the last level 2h40m and
#     50m. A step standing alone has no heading, so the two work steps have none;
#   bike_full_durability: easy 2h, then 50m at (0.78, 0.84), 78-84% LTHR, then 10m easy;
#     at the last level 2h40m and 2h10m;
#   run_half_race_pace: 3 reps of 10m, then 4 of 15m; its work at (0.86, 0.91) is
#     270 / 0.91 = 296.70 -> 297 = 4:57 and 270 / 0.86 = 313.95 -> 314 = 5:14; its 2m
#     recovery, warm-up and cool-down as every run's above;
#   run_half_durability: easy 60m (3,600 s, written 1h) at 5:07-5:46, then 15m at
#     4:57-5:14, then 5m easy; at the last level 1h30m and 30m;
#   run_full_durability: easy 1h15m, then 25m at (0.78, 0.84), 270 / 0.84 = 321.43 -> 321
#     = 5:21 and 270 / 0.78 = 346.15 -> 346 = 5:46, then 5m easy; at the last level 1h30m
#     and 55m;
#   swim_half_race_pace: 3 reps, then 5, of 400 m at (2, 6), 102 = 1:42 and 106 = 1:46,
#     with 30s easy at 1:48-1:54;
#   swim_full_race_pace: 2 reps, then 4, of 800 m at (5, 9), 105 = 1:45 and 109 = 1:49,
#     with 30s easy;
#   bike_half_race_pace: 3 reps of 12m, then 4 of 20m, at (0.77, 0.83), 77-83%, with 3m
#     at 45-55%;
#   bike_full_threshold_intervals and run_full_tempo_intervals: Pyramidal's threshold ride
#     and tempo run, 5 reps of 6m at 95-100% then 6 of 8m, and 3 reps then 6 of 10m at
#     4:47-5:07.
# The fill templates are Pyramidal's, and so Polarized's: their texts are written above.


@pytest.fixture(scope="module")
def long_distance() -> LoadedMethodology:
    return load_file(INSTALLED_DIR / "long_distance.yaml")


def every_key_template(loaded: LoadedMethodology) -> dict[str, KeyTemplate]:
    """Each key template of the file's phases by its id; a template in two phases is one."""
    found: dict[str, KeyTemplate] = {}
    for name in ("base", "build", "peak", "taper"):
        for template in loaded.phase(name).key_sessions.templates:
            assert found.setdefault(template.id, template) == template
    return found


RUN_EASY = "5:07/km-5:46/km Pace"
LONG_DISTANCE_KEY_TEXTS: dict[str, tuple[str, str]] = {
    "bike_half_durability": (
        lines("- 1h40m 69-83% LTHR", "", "- 20m 81-88% LTHR", "", "Cool-down", "- 10m 69-83% LTHR"),
        lines("- 2h40m 69-83% LTHR", "", "- 50m 81-88% LTHR", "", "Cool-down", "- 10m 69-83% LTHR"),
    ),
    "run_half_race_pace": (
        a_run(3, "10m 4:57/km-5:14/km Pace", "2m 5:46/km-6:55/km Pace"),
        a_run(4, "15m 4:57/km-5:14/km Pace", "2m 5:46/km-6:55/km Pace"),
    ),
    "swim_half_race_pace": (
        a_swim(3, "400mtr 1:42/100m-1:46/100m Pace", "30s 1:48/100m-1:54/100m Pace"),
        a_swim(5, "400mtr 1:42/100m-1:46/100m Pace", "30s 1:48/100m-1:54/100m Pace"),
    ),
    "bike_half_race_pace": (
        ride(3, "12m 77-83%", "3m 45-55%"),
        ride(4, "20m 77-83%", "3m 45-55%"),
    ),
    "run_half_durability": (
        lines(
            f"- 1h {RUN_EASY}",
            "",
            "- 15m 4:57/km-5:14/km Pace",
            "",
            "Cool-down",
            f"- 5m {RUN_EASY}",
        ),
        lines(
            f"- 1h30m {RUN_EASY}",
            "",
            "- 30m 4:57/km-5:14/km Pace",
            "",
            "Cool-down",
            f"- 5m {RUN_EASY}",
        ),
    ),
    "bike_full_durability": (
        lines("- 2h 69-83% LTHR", "", "- 50m 78-84% LTHR", "", "Cool-down", "- 10m 69-83% LTHR"),
        lines(
            "- 2h40m 69-83% LTHR", "", "- 2h10m 78-84% LTHR", "", "Cool-down", "- 10m 69-83% LTHR"
        ),
    ),
    "run_full_tempo_intervals": (
        PYRAMIDAL_KEY_TEXTS["run_tempo_intervals"],
        a_run(6, "10m 4:47/km-5:07/km Pace", "2m 5:46/km-6:55/km Pace"),
    ),
    "swim_full_race_pace": (
        a_swim(2, "800mtr 1:45/100m-1:49/100m Pace", "30s 1:48/100m-1:54/100m Pace"),
        a_swim(4, "800mtr 1:45/100m-1:49/100m Pace", "30s 1:48/100m-1:54/100m Pace"),
    ),
    "bike_full_threshold_intervals": (
        PYRAMIDAL_KEY_TEXTS["bike_threshold_intervals"],
        ride(6, "8m 95-100%", "2m 45-55%"),
    ),
    "run_full_durability": (
        lines(
            f"- 1h15m {RUN_EASY}",
            "",
            "- 25m 5:21/km-5:46/km Pace",
            "",
            "Cool-down",
            f"- 5m {RUN_EASY}",
        ),
        lines(
            f"- 1h30m {RUN_EASY}",
            "",
            "- 55m 5:21/km-5:46/km Pace",
            "",
            "Cool-down",
            f"- 5m {RUN_EASY}",
        ),
    ),
}


def test_every_template_of_the_long_distance_file_has_its_text_here(
    long_distance: LoadedMethodology,
) -> None:
    # A template added to the file later fails here until its text is written above.
    assert set(every_key_template(long_distance)) == set(PYRAMIDAL_KEY_TEXTS) | set(
        LONG_DISTANCE_KEY_TEXTS
    )
    assert {t.id for t in long_distance.methodology.fill_sessions.templates} == set(FILL_SECONDS)


@pytest.mark.parametrize("template_id", list(PYRAMIDAL_KEY_TEXTS))
def test_a_long_distance_general_key_template_at_its_first_level(
    long_distance: LoadedMethodology, template_id: str
) -> None:
    session = key_session(
        every_key_template(long_distance)[template_id],
        0,
        day=DAY,
        start=START,
        snapshot=RUN_AND_SWIM,
    )
    assert workout_text(session) == PYRAMIDAL_KEY_TEXTS[template_id]


@pytest.mark.parametrize("template_id", list(LONG_DISTANCE_KEY_TEXTS))
def test_a_long_distance_key_template_at_its_first_and_its_last_level(
    long_distance: LoadedMethodology, template_id: str
) -> None:
    template = every_key_template(long_distance)[template_id]
    assert template.levels is not None
    first, last = LONG_DISTANCE_KEY_TEXTS[template_id]

    for level, expected in ((0, first), (len(template.levels) - 1, last)):
        session = key_session(template, level, day=DAY, start=START, snapshot=RUN_AND_SWIM)
        assert workout_text(session) == expected


@pytest.mark.parametrize("template_id", list(FILL_SECONDS))
def test_a_long_distance_fill_template_at_a_made_up_length(
    long_distance: LoadedMethodology, template_id: str
) -> None:
    session = fill_session(
        fill_template(long_distance, template_id),
        FILL_SECONDS[template_id],
        day=DAY,
        start=START,
        snapshot=RUN_AND_SWIM,
    )
    assert workout_text(session) == EXPECTED[template_id]


# --- the rules one by one, on sessions made by hand -------------------------------------------


def step(
    seconds: int,
    range: Fractions = (0.56, 0.75),
    *,
    anchor: Anchor = "ftp",
    kind: StepKind = "work",
) -> PlannedStep:
    # The resolved numbers are never written into the text, so any whole pair will do.
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor=anchor,
        range=range,
        power_equivalent=(0.56, 0.75) if anchor == "lthr" else None,
        resolved=(100, 120),
    )


def session(*items: Item) -> PlannedSession:
    return PlannedSession(
        day=DAY,
        start=START,
        sport="bike",
        environment="trainer",
        template_id="made_up",
        level=None,
        key=False,
        reason="fill",
        category="low",
        steps=items,
        load=50.0,
        snapshot=SNAPSHOT,
    )


@pytest.mark.parametrize(
    ("seconds", "written"),
    [
        (900, "15m"),  # 900 / 60 = 15 minutes
        (5_400, "1h30m"),  # 3,600 + 30 x 60
        (3_600, "1h"),
        (90, "1m30s"),  # 60 + 30
        (45, "45s"),
        (3_661, "1h1m1s"),  # 3,600 + 60 + 1
        (3_605, "1h5s"),  # 3,600 + 5, no minutes
    ],
)
def test_a_duration_leaves_out_the_parts_that_are_zero(seconds: int, written: str) -> None:
    assert workout_text(session(step(seconds))) == f"- {written} 56-75%"


def test_a_half_goes_up_and_just_under_a_half_goes_down() -> None:
    # 0.565 x 100 is 56.5 on paper (56.49999999999999 in floats): up to 57.
    # 0.5649 x 100 is 56.49: down to 56. 0.705 x 100 is 70.5: up to 71.
    assert workout_text(session(step(600, (0.565, 0.705)))) == "- 10m 57-71%"
    assert workout_text(session(step(600, (0.5649, 0.7049)))) == "- 10m 56-70%"


def test_the_percentages_of_a_step_are_the_ones_its_text_writes() -> None:
    # The page of a planned session shows these beside the watts (a ruling of step 12):
    # 0.565 x 100 is 56.5, up to 57; 0.705 x 100 is 70.5, up to 71; 0.75 x 100 is 75.
    assert percents(step(600, (0.565, 0.705))) == (57, 71)
    assert percents(step(600, (0.75, 0.75))) == (75, 75)
    # Against LTHR, the fraction of LTHR: 0.70 and 0.86 are 70 and 86.
    assert percents(step(600, (0.70, 0.86), anchor="lthr")) == (70, 86)


def test_both_ends_alike_are_written_once() -> None:
    assert workout_text(session(step(600, (0.75, 0.75)))) == "- 10m 75%"
    # 0.748 x 100 is 74.8 and 0.752 x 100 is 75.2: both round to 75.
    assert workout_text(session(step(600, (0.748, 0.752)))) == "- 10m 75%"


def test_a_step_against_lthr_ends_in_lthr_and_writes_its_fraction_of_lthr() -> None:
    # The fraction 0.70-0.86 of LTHR, never the power_equivalent 0.56-0.75.
    assert workout_text(session(step(7_200, (0.70, 0.86), anchor="lthr"))) == "- 2h 70-86% LTHR"


def test_work_and_recovery_standing_alone_have_no_heading() -> None:
    text = workout_text(
        session(
            step(600, (0.56, 0.75), kind="warmup"),
            step(1_200, (0.88, 0.94), kind="work"),
            step(300, (0.45, 0.55), kind="recovery"),
            PlannedRepeat(
                count=2,
                steps=(
                    step(60, (1.20, 1.30), kind="work"),
                    step(60, (0.45, 0.55), kind="recovery"),
                ),
            ),
            step(600, (0.45, 0.65), kind="cooldown"),
        )
    )
    assert text == lines(
        "Warm-up",
        "- 10m 56-75%",
        "",
        "- 20m 88-94%",
        "",
        "- 5m 45-55%",
        "",
        "2x",
        "- 1m 120-130%",
        "- 1m 45-55%",
        "",
        "Cool-down",
        "- 10m 45-65%",
    )


# The refusal's fixed sentence, written out here rather than taken from the module.
TWO_KINDS = "a workout has one target kind: its steps are all against FTP or all against LTHR"


def test_a_session_with_two_target_kinds_is_refused() -> None:
    mixed = session(step(600, kind="warmup"), step(3_600, (0.69, 0.83), anchor="lthr"))
    with pytest.raises(ValueError, match=re.escape(TWO_KINDS)) as refused:
        workout_text(mixed)
    assert str(refused.value) == TWO_KINDS


def test_two_kinds_inside_a_repeat_are_refused_too() -> None:
    repeat = PlannedRepeat(count=3, steps=(step(60), step(60, (0.69, 0.83), anchor="lthr")))
    with pytest.raises(ValueError, match=re.escape(TWO_KINDS)) as refused:
        workout_text(session(repeat))
    assert str(refused.value) == TWO_KINDS


# --- a run and a swim (rulings of step 6 of stage 3, after spec 14.3's table) ---------------


@pytest.fixture(scope="module")
def three(tmp_path_factory: pytest.TempPathFactory) -> LoadedMethodology:
    return load_file(write(tmp_path_factory.mktemp("three_sports"), three_sports()))


def pace_step(
    seconds: int,
    resolved: tuple[int, int],
    *,
    anchor: Anchor = "threshold_pace",
    metres: int | None = None,
    kind: StepKind = "work",
) -> PlannedStep:
    # The range is never written into a run's or a swim's text, only `resolved`.
    return PlannedStep(
        kind=kind,
        seconds=seconds,
        anchor=anchor,
        range=(0.9, 1.0) if anchor == "threshold_pace" else (-4.0, 6.0),
        power_equivalent=None,
        resolved=resolved,
        metres=metres,
    )


def run(*items: Item) -> PlannedSession:
    return dataclasses.replace(
        session(step(600)), sport="run", environment="outdoor", steps=items, snapshot=RUN_AND_SWIM
    )


def swim(*items: Item) -> PlannedSession:
    return dataclasses.replace(
        session(step(600)), sport="swim", environment="pool", steps=items, snapshot=RUN_AND_SWIM
    )


def test_the_examples_of_spec_14_3() -> None:
    # 180 s is 3m; 234 s/km is 3:54/km and 245 s/km is 4:05/km.
    assert workout_text(run(pace_step(180, (234, 245)))) == "- 3m 3:54/km-4:05/km Pace"
    # 400 m by distance; 93 s/100 m is 1:33/100m and 98 is 1:38/100m.
    assert (
        workout_text(swim(pace_step(424, (93, 98), anchor="css", metres=400)))
        == "- 400mtr 1:33/100m-1:38/100m Pace"
    )
    # The same by time: 300 s is 5m.
    assert (
        workout_text(swim(pace_step(300, (93, 98), anchor="css")))
        == "- 5m 1:33/100m-1:38/100m Pace"
    )
    # Both ends 234 s/km: written once.
    assert workout_text(run(pace_step(180, (234, 234)))) == "- 3m 3:54/km Pace"


@pytest.mark.parametrize(
    ("pace", "written"),
    [
        (59, "0:59"),  # 0 minutes and 59 seconds
        (60, "1:00"),  # 1 minute, the seconds two digits
        (3_700, "61:40"),  # 61 x 60 + 40: minutes pass 59 and are not padded
    ],
)
def test_a_pace_is_minutes_and_two_digits_of_seconds(pace: int, written: str) -> None:
    assert workout_text(run(pace_step(60, (pace, pace)))) == f"- 1m {written}/km Pace"
    assert (
        workout_text(swim(pace_step(60, (pace, pace), anchor="css"))) == f"- 1m {written}/100m Pace"
    )


def test_a_whole_run_session(three: LoadedMethodology) -> None:
    planned = key_session(
        key_template(three, "run_made_up_repeats"), 0, day=DAY, start=START, snapshot=RUN_AND_SWIM
    )

    # At a threshold pace of 270 s/km, the faster end 270 / high, the slower 270 / low:
    # warm-up and cool-down (0.7, 0.8): 337.5 -> 338 = 5:38 and 385.71 -> 386 = 6:26;
    # work (1.0, 1.05): 257.14 -> 257 = 4:17 and 270 = 4:30;
    # recovery (0.6, 0.7): 386 = 6:26 and 450 = 7:30.
    # 900 s is 15m, 180 s 3m, 120 s 2m, 600 s 10m; level 0 is 4 reps.
    assert workout_text(planned) == lines(
        "Warm-up",
        "- 15m 5:38/km-6:26/km Pace",
        "",
        "4x",
        "- 3m 4:17/km-4:30/km Pace",
        "- 2m 6:26/km-7:30/km Pace",
        "",
        "Cool-down",
        "- 10m 5:38/km-6:26/km Pace",
    )


def test_a_whole_swim_session(three: LoadedMethodology) -> None:
    planned = key_session(
        key_template(three, "swim_made_up_sets"), None, day=DAY, start=START, snapshot=RUN_AND_SWIM
    )

    # At a CSS of 100 s/100 m, CSS + each offset:
    # warm-up 400 m at (6, 10): 106 = 1:46 and 110 = 1:50;
    # work 200 m at (-2, 2): 98 = 1:38 and 102 = 1:42;
    # recovery 30 s at (10, 15): 110 = 1:50 and 115 = 1:55;
    # cool-down 300 s = 5m at (8, 12): 108 = 1:48 and 112 = 1:52. 4 reps.
    assert workout_text(planned) == lines(
        "Warm-up",
        "- 400mtr 1:46/100m-1:50/100m Pace",
        "",
        "4x",
        "- 200mtr 1:38/100m-1:42/100m Pace",
        "- 30s 1:50/100m-1:55/100m Pace",
        "",
        "Cool-down",
        "- 5m 1:48/100m-1:52/100m Pace",
    )


def test_an_easy_run_and_an_easy_swim(three: LoadedMethodology) -> None:
    easy_run = fill_session(
        fill_template(three, "run_made_up_easy"),
        1_800,
        day=DAY,
        start=START,
        snapshot=RUN_AND_SWIM,
    )
    easy_swim = fill_session(
        fill_template(three, "swim_made_up_easy"),
        1_800,
        day=DAY,
        start=START,
        snapshot=RUN_AND_SWIM,
    )

    # 1,800 s is 30m. The run at (0.65, 0.75): 270 / 0.75 = 360 = 6:00 and
    # 270 / 0.65 = 415.38 -> 415 = 6:55. The swim at (5, 10): 105 = 1:45 and 110 = 1:50.
    assert workout_text(easy_run) == "- 30m 6:00/km-6:55/km Pace"
    assert workout_text(easy_swim) == "- 30m 1:45/100m-1:50/100m Pace"


# The refusal's fixed sentence, written out here rather than taken from the module.
NO_PACE = "a pace is written only when it is above zero"


@pytest.mark.parametrize("resolved", [(-4, 6), (0, 5)])
def test_a_pace_not_above_zero_is_refused(resolved: tuple[int, int]) -> None:
    planned = swim(pace_step(300, (100, 105), anchor="css"), pace_step(60, resolved, anchor="css"))

    with pytest.raises(ValueError, match=re.escape(NO_PACE)) as refused:
        workout_text(planned)
    assert str(refused.value) == NO_PACE


def test_a_pace_not_above_zero_inside_a_repeat_is_refused_too() -> None:
    planned = swim(PlannedRepeat(count=2, steps=(pace_step(60, (-4, 6), anchor="css"),)))

    with pytest.raises(ValueError, match=re.escape(NO_PACE)):
        workout_text(planned)


def test_an_offset_from_the_css_is_not_a_percentage() -> None:
    with pytest.raises(ValueError, match="an offset from the CSS is not a percentage"):
        percents(pace_step(300, (100, 105), anchor="css"))


def test_a_fraction_of_threshold_speed_is_a_percentage() -> None:
    # 0.80 and 0.88 of threshold speed are 80% and 88%; 0.875 x 100 = 87.5, up to 88.
    run_step = dataclasses.replace(pace_step(3_600, (307, 338)), range=(0.80, 0.88))
    assert percents(run_step) == (80, 88)
    assert percents(dataclasses.replace(run_step, range=(0.80, 0.875))) == (80, 88)


# --- the shipped threshold tests (step 16 of stage 3, part 2) -------------------------------
#
# The same made-up snapshot, every number from `app/methodology/tests/threshold_tests.yaml`:
#   bike_ftp_test_20: the warm-up and easy riding (0.56, 0.75) are 56-75%, the recoveries
#     of the three fast efforts (0.45, 0.55) 45-55%, the 5-minute effort (1.06, 1.20)
#     106-120%, the time trial (1.05, 1.10) 105-110% and the cool-down (0.45, 0.65) 45-65%;
#     the steps standing alone between the repeat and the cool-down each a block of its own;
#   run_threshold_test_30: the warm-up and cool-down (0.78, 0.88) are 5:07/km-5:46/km as
#     the Polarized runs', the two work steps (1.00, 1.03) 4:22/km-4:30/km as its long
#     intervals';
#   swim_css_test: at 100 s/100 m, (8, 14) is 1:48/100m-1:54/100m, (-4, -1) 1:36/100m-
#     1:39/100m, the 400 m trial (-6, -2) 94 = 1:34 and 98 = 1:38, the 200 m trial (-8, -3)
#     92 = 1:32 and 97 = 1:37; the recovery between them is by time, 8m; a repeat of one
#     step is written as any repeat.
TEST_TEXTS: dict[str, str] = {
    "bike_ftp_test_20": lines(
        "Warm-up",
        "- 20m 56-75%",
        "",
        "3x",
        "- 1m 56-75%",
        "- 1m 45-55%",
        "",
        "- 5m 56-75%",
        "",
        "- 5m 106-120%",
        "",
        "- 10m 56-75%",
        "",
        "- 20m 105-110%",
        "",
        "Cool-down",
        "- 15m 45-65%",
    ),
    "run_threshold_test_30": lines(
        "Warm-up",
        "- 10m 5:07/km-5:46/km Pace",
        "",
        "- 10m 4:22/km-4:30/km Pace",
        "",
        "- 20m 4:22/km-4:30/km Pace",
        "",
        "Cool-down",
        "- 10m 5:07/km-5:46/km Pace",
    ),
    "swim_css_test": lines(
        "Warm-up",
        "- 300mtr 1:48/100m-1:54/100m Pace",
        "",
        "4x",
        "- 25mtr 1:36/100m-1:39/100m Pace",
        "- 25mtr 1:48/100m-1:54/100m Pace",
        "",
        "4x",
        "- 100mtr 1:36/100m-1:39/100m Pace",
        "",
        "- 400mtr 1:34/100m-1:38/100m Pace",
        "",
        "- 8m 1:48/100m-1:54/100m Pace",
        "",
        "- 200mtr 1:32/100m-1:37/100m Pace",
        "",
        "Cool-down",
        "- 100mtr 1:48/100m-1:54/100m Pace",
    ),
}


def test_the_shipped_benchmark_ride_is_written_in_watts() -> None:
    # Its series' FTP is 250 W: 0.50 and 0.60 are 125 and 150 W, 0.70 is 175 W, and 0.45
    # and 0.55 are 112.5 and 137.5 W, the halves going up, 113 and 138.
    on_the_series = dataclasses.replace(RUN_AND_SWIM, ftp=250.0)
    session = benchmark_session(shipped().ride, on_the_series, day=DAY, start=START)

    assert workout_text(session) == lines(
        "Warm-up", "- 10m 125-150w", "", "- 1h 175w", "", "Cool-down", "- 5m 113-138w"
    )
    # The same steps in a session of any other template are written as percentages.
    other = dataclasses.replace(session, template_id="bike_endurance_trainer")
    assert workout_text(other) == lines(
        "Warm-up", "- 10m 50-60%", "", "- 1h 70%", "", "Cool-down", "- 5m 45-55%"
    )


def test_every_shipped_threshold_test_has_its_text_here() -> None:
    # A test added to the file later fails here until its text is written above.
    assert {one.id for one in shipped_threshold_tests().file.tests} == set(TEST_TEXTS)


@pytest.mark.parametrize("test_id", list(TEST_TEXTS))
def test_a_shipped_threshold_test(test_id: str) -> None:
    (test,) = [one for one in shipped_threshold_tests().file.tests if one.id == test_id]
    session = test_session(test, day=DAY, start=START, snapshot=RUN_AND_SWIM)
    assert workout_text(session) == TEST_TEXTS[test_id]
