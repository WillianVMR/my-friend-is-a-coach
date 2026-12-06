"""The workout text of a planned session (spec 14.3, `app/publishing/text.py`).

Every threshold is made up: an FTP of 250 W and an LTHR of 160 bpm. The texts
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

from app.methodology.loader import INSTALLED_DIR, LoadedMethodology, load_file
from app.methodology.schema import Environment, FillTemplate, KeyTemplate, Sport
from app.planner.model import (
    Anchor,
    Fractions,
    Item,
    PlannedRepeat,
    PlannedSession,
    PlannedStep,
    Snapshot,
    StepKind,
)
from app.planner.sessions import fill_session, key_session
from app.publishing.text import NOT_A_RIDE, percents, workout_text

FTP = 250.0
LTHR = 160.0
SNAPSHOT = Snapshot(ftp=FTP, lthr=LTHR)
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
}

FILL_SECONDS = {"bike_endurance_trainer": 5_400, "bike_endurance_outdoor": 7_200}


def test_every_template_of_the_shipped_file_has_its_text_here(
    polarized: LoadedMethodology,
) -> None:
    # A template added to the file later fails here until its text is written above.
    methodology = polarized.methodology
    shipped = {t.id for t in methodology.key_sessions.templates} | {
        t.id for t in methodology.fill_sessions.templates
    }
    assert shipped == set(EXPECTED)


@pytest.mark.parametrize("template_id", ["bike_short_intervals", "bike_long_intervals"])
def test_a_key_template_at_its_first_level(polarized: LoadedMethodology, template_id: str) -> None:
    session = key_session(
        key_template(polarized, template_id), 0, day=DAY, start=START, snapshot=SNAPSHOT
    )
    assert workout_text(session) == EXPECTED[template_id]


@pytest.mark.parametrize("template_id", ["bike_endurance_trainer", "bike_endurance_outdoor"])
def test_a_fill_template_at_a_made_up_length(
    polarized: LoadedMethodology, template_id: str
) -> None:
    session = fill_session(
        fill_template(polarized, template_id),
        FILL_SECONDS[template_id],
        day=DAY,
        start=START,
        snapshot=SNAPSHOT,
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


# --- a run or a swim (piece 4 of step 6 of stage 3 replaces this) ----------------------------


@pytest.mark.parametrize(
    ("sport", "environment", "one"),
    [
        (
            "run",
            "outdoor",
            PlannedStep(
                kind="work",
                seconds=3_600,
                anchor="threshold_pace",
                range=(0.80, 0.88),
                power_equivalent=None,
                resolved=(307, 338),
            ),
        ),
        (
            "swim",
            "pool",
            PlannedStep(
                kind="work",
                seconds=424,
                anchor="css",
                range=(4.0, 8.0),
                power_equivalent=None,
                resolved=(104, 108),
                metres=400,
            ),
        ),
    ],
)
def test_the_text_of_a_run_or_a_swim_is_refused_with_a_fixed_sentence(
    sport: Sport, environment: Environment, one: PlannedStep
) -> None:
    planned = dataclasses.replace(
        session(step(600)), sport=sport, environment=environment, steps=(one,)
    )

    with pytest.raises(ValueError, match=re.escape(NOT_A_RIDE)):
        workout_text(planned)
