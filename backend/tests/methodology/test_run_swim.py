"""Runs and swims in a methodology file: sports, environments, anchors, distances (spec 9.2).

The rulings of step 6 of stage 3, decided by the athlete on 2026-12-06. Each
refusal changes one thing in the valid made-up file of three sports
(`three_sports`) and expects the exact lines, naming the file and the field at
fault. Where the reason is Pydantic's wording, the file and the path are
checked, as in `test_schema`. Every sentence is written out here rather than
taken from the module.
"""

import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from app.methodology.loader import load_file
from app.methodology.schema import CssTarget, Repeat, Step, ThresholdPaceTarget
from tests.methodology.documents import (
    FILE_NAME,
    css,
    document,
    ftp,
    lthr,
    refusal,
    three_sports,
    threshold_pace,
    write,
)

Change = Callable[[dict[str, Any]], object]

BIKE_ENVIRONMENT = "a bike template's environment is trainer or outdoor"
RUN_ENVIRONMENT = "a run template's environment is outdoor or treadmill"
SWIM_ENVIRONMENT = "a swim template's environment is pool or open_water"
BIKE_ANCHORS = "a bike template's targets are against ftp or lthr"
RUN_ANCHORS = "a run template's targets are against threshold_pace"
SWIM_ANCHORS = "a swim template's targets are against css"
BOTH_LENGTHS = "a step has a duration or a distance_m, never both"
NO_LENGTH = "a step has a duration, or in a swim a distance_m"
DISTANCE_NOT_A_SWIM = (
    "only a swim step is measured by distance: a step of another sport has a duration"
)
ONE_KIND = "one target kind per workout: its steps are all against one anchor (spec 14.3)"
DOWNWARDS = "the low end is above the high end"

# Where the run's and the swim's templates are in `three_sports`.
RUN_KEY = "key_sessions.templates[2]"
SWIM_KEY = "key_sessions.templates[3]"
RUN_FILL = "fill_sessions.templates[2]"
SWIM_FILL = "fill_sessions.templates[3]"


def key(data: dict[str, Any], index: int) -> dict[str, Any]:
    template: dict[str, Any] = data["key_sessions"]["templates"][index]
    return template


def fill(data: dict[str, Any], index: int) -> dict[str, Any]:
    template: dict[str, Any] = data["fill_sessions"]["templates"][index]
    return template


def run_key(data: dict[str, Any]) -> dict[str, Any]:
    return key(data, 2)


def swim_key(data: dict[str, Any]) -> dict[str, Any]:
    return key(data, 3)


def by_distance(step: dict[str, Any], metres: object) -> dict[str, Any]:
    """Measure a step by distance in place of time."""
    step.pop("duration")
    step["distance_m"] = metres
    return step


def changed(change: Change) -> dict[str, Any]:
    data = three_sports()
    change(data)
    return data


# --- the usual case ---------------------------------------------------------------------


def test_a_file_of_three_sports_loads(tmp_path: Path) -> None:
    methodology = load_file(write(tmp_path, three_sports())).methodology

    assert methodology.sports == ("bike", "run", "swim")
    assert methodology.key_sessions.per_sport_max == {"bike": 2, "run": 1, "swim": 1}
    assert {
        sport: one.max_share_of_week
        for sport, one in methodology.fill_sessions.long_session.items()
    } == {"bike": 0.4, "run": 0.3, "swim": 0.5}
    keys = methodology.key_sessions.templates
    fills = methodology.fill_sessions.templates
    assert [(one.sport, one.environment) for one in keys] == [
        ("bike", "trainer"),
        ("bike", "trainer"),
        ("run", "outdoor"),
        ("swim", "pool"),
    ]
    assert [(one.sport, one.environment) for one in fills] == [
        ("bike", "trainer"),
        ("bike", "outdoor"),
        ("run", "treadmill"),
        ("swim", "open_water"),
    ]


def test_a_run_template_holds_its_threshold_pace_targets_and_its_levels(tmp_path: Path) -> None:
    run = load_file(write(tmp_path, three_sports())).methodology.key_sessions.templates[2]

    warmup, repeat, cooldown = run.steps
    assert isinstance(warmup, Step)
    assert isinstance(repeat, Repeat)
    assert isinstance(cooldown, Step)
    assert (warmup.duration, warmup.distance_m) == (15 * 60, None)
    assert warmup.target == ThresholdPaceTarget(anchor="threshold_pace", range=(0.7, 0.8))
    work, recovery = repeat.steps
    assert (work.duration, work.target.range) == (3 * 60, (1.0, 1.05))
    assert (recovery.duration, recovery.target.range) == (2 * 60, (0.6, 0.7))
    assert run.level_values(0) == {"reps": 4}
    assert run.level_values(1) == {"reps": 5}


def test_a_swim_template_holds_steps_by_distance_and_by_time_against_css(tmp_path: Path) -> None:
    swim = load_file(write(tmp_path, three_sports())).methodology.key_sessions.templates[3]

    warmup, repeat, cooldown = swim.steps
    assert isinstance(warmup, Step)
    assert isinstance(repeat, Repeat)
    assert isinstance(cooldown, Step)
    assert (warmup.duration, warmup.distance_m) == (None, 400)
    assert warmup.target == CssTarget(anchor="css", range=(6, 10))
    work, recovery = repeat.steps
    # A repeat's inner step of a swim may be by distance, and one by time.
    assert (work.duration, work.distance_m, work.target.range) == (None, 200, (-2, 2))
    assert (recovery.duration, recovery.distance_m, recovery.target.range) == (30, None, (10, 15))
    assert (cooldown.duration, cooldown.distance_m) == (5 * 60, None)


def test_the_fill_templates_of_a_run_and_a_swim_hold_a_length_and_one_target(
    tmp_path: Path,
) -> None:
    fills = load_file(write(tmp_path, three_sports())).methodology.fill_sessions.templates

    run, swim = fills[2], fills[3]
    assert (run.duration.min, run.duration.max) == (30 * 60, 60 * 60)
    assert run.target == ThresholdPaceTarget(anchor="threshold_pace", range=(0.65, 0.75))
    assert (swim.duration.min, swim.duration.max) == (20 * 60, 45 * 60)
    assert swim.target == CssTarget(anchor="css", range=(5, 10))


@pytest.mark.parametrize(
    ("ends", "expected"),
    [([2, 6], (2, 6)), ([-2.5, 0], (-2.5, 0)), ([0, 0], (0, 0))],
    ids=["above css", "below css to css", "css itself"],
)
def test_a_css_range_may_be_at_or_below_css(
    tmp_path: Path, ends: list[float], expected: tuple[float, float]
) -> None:
    data = three_sports()
    fill(data, 3)["target"] = css(*ends)

    target = load_file(write(tmp_path, data)).methodology.fill_sessions.templates[3].target

    assert target == CssTarget(anchor="css", range=expected)


def test_a_swim_step_may_be_measured_by_time_alone(tmp_path: Path) -> None:
    data = three_sports()
    swim_key(data)["steps"][0] = {"type": "warmup", "duration": "8m", "target": css(6, 10)}

    warmup = load_file(write(tmp_path, data)).methodology.key_sessions.templates[3].steps[0]

    assert isinstance(warmup, Step)
    assert (warmup.duration, warmup.distance_m) == (8 * 60, None)


# --- refusals whose reason is ours ------------------------------------------------------

REFUSED: list[tuple[str, Change, list[str]]] = [
    # A template's environment is its sport's own.
    (
        "a bike fill template in a pool",
        lambda data: fill(data, 0).update(environment="pool"),
        [f"fill_sessions.templates[0].environment: {BIKE_ENVIRONMENT}"],
    ),
    (
        "a bike fill template on a treadmill",
        lambda data: fill(data, 0).update(environment="treadmill"),
        [f"fill_sessions.templates[0].environment: {BIKE_ENVIRONMENT}"],
    ),
    (
        "a run key template on the trainer",
        lambda data: run_key(data).update(environment="trainer"),
        [f"{RUN_KEY}.environment: {RUN_ENVIRONMENT}"],
    ),
    (
        "a run fill template in open water",
        lambda data: fill(data, 2).update(environment="open_water"),
        [f"{RUN_FILL}.environment: {RUN_ENVIRONMENT}"],
    ),
    (
        "a swim key template outdoors",
        lambda data: swim_key(data).update(environment="outdoor"),
        [f"{SWIM_KEY}.environment: {SWIM_ENVIRONMENT}"],
    ),
    (
        "a swim fill template on a treadmill",
        lambda data: fill(data, 3).update(environment="treadmill"),
        [f"{SWIM_FILL}.environment: {SWIM_ENVIRONMENT}"],
    ),
    # A template's targets are against its sport's anchors.
    (
        "a bike fill template against css",
        lambda data: fill(data, 0).update(target=css(5, 10)),
        [f"fill_sessions.templates[0].target: {BIKE_ANCHORS}"],
    ),
    (
        "a bike fill template against threshold pace",
        lambda data: fill(data, 0).update(target=threshold_pace(0.65, 0.75)),
        [f"fill_sessions.templates[0].target: {BIKE_ANCHORS}"],
    ),
    (
        "a run fill template against ftp",
        lambda data: fill(data, 2).update(target=ftp(0.5, 0.7)),
        [f"{RUN_FILL}.target: {RUN_ANCHORS}"],
    ),
    (
        "a run fill template against lthr",
        lambda data: fill(data, 2).update(target=lthr(0.7, 0.8, 0.55, 0.7)),
        [f"{RUN_FILL}.target: {RUN_ANCHORS}"],
    ),
    (
        "a run fill template against css",
        lambda data: fill(data, 2).update(target=css(5, 10)),
        [f"{RUN_FILL}.target: {RUN_ANCHORS}"],
    ),
    (
        "a swim fill template against threshold pace",
        lambda data: fill(data, 3).update(target=threshold_pace(0.65, 0.75)),
        [f"{SWIM_FILL}.target: {SWIM_ANCHORS}"],
    ),
    (
        "a swim fill template against lthr",
        lambda data: fill(data, 3).update(target=lthr(0.7, 0.8, 0.55, 0.7)),
        [f"{SWIM_FILL}.target: {SWIM_ANCHORS}"],
    ),
    (
        # Every step against one anchor, css: one kind, but not the run's.
        "a run key template whose every step is against css",
        lambda data: [
            step.update(target=css(2, 6))
            for step in (
                run_key(data)["steps"][0],
                *run_key(data)["steps"][1]["steps"],
                run_key(data)["steps"][2],
            )
        ],
        [
            f"{RUN_KEY}.steps[0].target: {RUN_ANCHORS}",
            f"{RUN_KEY}.steps[1].steps[0].target: {RUN_ANCHORS}",
            f"{RUN_KEY}.steps[1].steps[1].target: {RUN_ANCHORS}",
            f"{RUN_KEY}.steps[2].target: {RUN_ANCHORS}",
        ],
    ),
    (
        "a run key template that mixes threshold pace and ftp",
        lambda data: run_key(data)["steps"][0].update(target=ftp(0.5, 0.6)),
        [
            f"{RUN_KEY}.steps[0].target: {RUN_ANCHORS}",
            f"{RUN_KEY}: {ONE_KIND}",
        ],
    ),
    (
        "a swim key template with a step against lthr inside a repeat",
        lambda data: swim_key(data)["steps"][1]["steps"][0].update(
            target=lthr(0.7, 0.8, 0.55, 0.7)
        ),
        [
            f"{SWIM_KEY}.steps[1].steps[0].target: {SWIM_ANCHORS}",
            f"{SWIM_KEY}: {ONE_KIND}",
        ],
    ),
    # The two new targets.
    (
        "a threshold pace target with a power equivalent",
        lambda data: fill(data, 2).update(
            target={**threshold_pace(0.65, 0.75), "power_equivalent": [0.5, 0.6]}
        ),
        [f"{RUN_FILL}.target.power_equivalent: is not a field here"],
    ),
    (
        "a css target with a power equivalent",
        lambda data: fill(data, 3).update(target={**css(5, 10), "power_equivalent": [0.5, 0.6]}),
        [f"{SWIM_FILL}.target.power_equivalent: is not a field here"],
    ),
    (
        "a threshold pace range that runs downwards",
        lambda data: fill(data, 2).update(target=threshold_pace(0.75, 0.65)),
        [f"{RUN_FILL}.target.range: {DOWNWARDS}"],
    ),
    (
        "a css range that runs downwards",
        lambda data: fill(data, 3).update(target=css(6, 2)),
        [f"{SWIM_FILL}.target.range: {DOWNWARDS}"],
    ),
    (
        "a target against no known anchor",
        lambda data: fill(data, 2).update(target={"anchor": "pace", "range": [0.65, 0.75]}),
        [f"{RUN_FILL}.target: a target's anchor is ftp, lthr, threshold_pace or css"],
    ),
    # A step by time or by distance.
    (
        "a swim step with a duration and a distance",
        lambda data: swim_key(data)["steps"][0].update(duration="8m"),
        [f"{SWIM_KEY}.steps[0]: {BOTH_LENGTHS}"],
    ),
    (
        "a swim step with neither a duration nor a distance",
        lambda data: swim_key(data)["steps"][0].pop("distance_m"),
        [f"{SWIM_KEY}.steps[0]: {NO_LENGTH}"],
    ),
    (
        "a bike step with neither a duration nor a distance",
        lambda data: key(data, 1)["steps"][1].pop("duration"),
        [f"key_sessions.templates[1].steps[1]: {NO_LENGTH}"],
    ),
    (
        "a swim step inside a repeat with a duration and a distance",
        lambda data: swim_key(data)["steps"][1]["steps"][0].update(duration="3m"),
        [f"{SWIM_KEY}.steps[1].steps[0]: {BOTH_LENGTHS}"],
    ),
    (
        "a duration written as null beside a distance",
        lambda data: swim_key(data)["steps"][0].update(duration=None),
        [f"{SWIM_KEY}.steps[0].duration: is empty"],
    ),
    (
        "a distance written as null beside a duration",
        lambda data: swim_key(data)["steps"][2].update(distance_m=None),
        [f"{SWIM_KEY}.steps[2].distance_m: is empty"],
    ),
    (
        "a run step by distance",
        lambda data: by_distance(run_key(data)["steps"][0], 1000),
        [f"{RUN_KEY}.steps[0].distance_m: {DISTANCE_NOT_A_SWIM}"],
    ),
    (
        "a run step by distance inside a repeat",
        lambda data: by_distance(run_key(data)["steps"][1]["steps"][0], 800),
        [f"{RUN_KEY}.steps[1].steps[0].distance_m: {DISTANCE_NOT_A_SWIM}"],
    ),
    (
        "a bike step by distance",
        lambda data: by_distance(key(data, 1)["steps"][1], 10000),
        [f"key_sessions.templates[1].steps[1].distance_m: {DISTANCE_NOT_A_SWIM}"],
    ),
    (
        "a bike step by distance inside a repeat",
        lambda data: by_distance(key(data, 0)["steps"][1]["steps"][1], 1000),
        [f"key_sessions.templates[0].steps[1].steps[1].distance_m: {DISTANCE_NOT_A_SWIM}"],
    ),
    (
        "a sport of the templates that the file does not name",
        lambda data: data.update(sports=["bike", "run"]),
        [
            "key_sessions.per_sport_max.swim: is not a sport of this file",
            "fill_sessions.long_session.swim: is not a sport of this file",
            f"{SWIM_KEY}.sport: is not a sport of this file",
            f"{SWIM_FILL}.sport: is not a sport of this file",
        ],
    ),
]


@pytest.mark.parametrize(
    ("change", "lines"),
    [(change, lines) for _, change, lines in REFUSED],
    ids=[name for name, _, _ in REFUSED],
)
def test_a_refusal_names_the_file_the_path_and_the_reason(
    tmp_path: Path, change: Change, lines: list[str]
) -> None:
    assert refusal(tmp_path, changed(change)) == [f"{FILE_NAME}: {line}" for line in lines]


# --- refusals in Pydantic's words: the file and the path are checked ---------------------

WORDED: list[tuple[str, Change, str]] = [
    (
        "an environment no sport has",
        lambda data: fill(data, 2).update(environment="any"),
        f"{RUN_FILL}.environment",
    ),
    (
        "a threshold pace range with a zero at its low end",
        lambda data: fill(data, 2).update(target=threshold_pace(0, 0.75)),
        f"{RUN_FILL}.target.range[0]",
    ),
    (
        "a css range with a boolean end",
        lambda data: fill(data, 3).update(target={"anchor": "css", "range": [True, 6]}),
        f"{SWIM_FILL}.target.range[0]",
    ),
    (
        "a css range with an end that is not a number",
        lambda data: fill(data, 3).update(target={"anchor": "css", "range": [2, math.nan]}),
        f"{SWIM_FILL}.target.range[1]",
    ),
    (
        "a css range with an infinite end",
        lambda data: fill(data, 3).update(target={"anchor": "css", "range": [-math.inf, 0]}),
        f"{SWIM_FILL}.target.range[0]",
    ),
    (
        "a css range with an end as text",
        lambda data: fill(data, 3).update(target={"anchor": "css", "range": ["2s", 6]}),
        f"{SWIM_FILL}.target.range[0]",
    ),
    (
        "a distance of zero",
        lambda data: swim_key(data)["steps"][0].update(distance_m=0),
        f"{SWIM_KEY}.steps[0].distance_m",
    ),
    (
        "a distance as a fraction",
        lambda data: swim_key(data)["steps"][0].update(distance_m=400.0),
        f"{SWIM_KEY}.steps[0].distance_m",
    ),
    (
        "a distance as text with units",
        lambda data: swim_key(data)["steps"][0].update(distance_m="400m"),
        f"{SWIM_KEY}.steps[0].distance_m",
    ),
    (
        "a distance as true",
        lambda data: swim_key(data)["steps"][0].update(distance_m=True),
        f"{SWIM_KEY}.steps[0].distance_m",
    ),
    (
        "a distance that names a level",
        lambda data: swim_key(data)["steps"][0].update(distance_m={"level": "x"}),
        f"{SWIM_KEY}.steps[0].distance_m",
    ),
]


@pytest.mark.parametrize(
    ("change", "path"),
    [(change, path) for _, change, path in WORDED],
    ids=[name for name, _, _ in WORDED],
)
def test_a_refusal_in_pydantics_words_names_the_file_and_the_path(
    tmp_path: Path, change: Change, path: str
) -> None:
    [line] = refusal(tmp_path, changed(change))

    assert line.startswith(f"{FILE_NAME}: {path}: ")


# --- the order of one template's problems -----------------------------------------------


def test_one_templates_problems_come_in_the_order_of_its_checks(tmp_path: Path) -> None:
    # The run's key template: a sport the file does not name, then its
    # levels, then its environment, its anchors and a distance, then one
    # target kind. Every other template is left as it was.
    data = three_sports()
    data["sports"] = ["bike", "swim"]
    data["key_sessions"]["per_sport_max"].pop("run")
    data["fill_sessions"]["long_session"].pop("run")
    fill(data, 2).update(sport="swim", environment="pool", target=css(5, 10))
    run_key(data).update(environment="pool")
    run_key(data).pop("progression")
    run_key(data)["steps"][0].update(target=ftp(0.5, 0.6))
    by_distance(run_key(data)["steps"][2], 1000)

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: {line}"
        for line in [
            f"{RUN_KEY}.sport: is not a sport of this file",
            f"{RUN_KEY}.progression: is required with levels",
            f"{RUN_KEY}.environment: {RUN_ENVIRONMENT}",
            f"{RUN_KEY}.steps[0].target: {RUN_ANCHORS}",
            f"{RUN_KEY}.steps[2].distance_m: {DISTANCE_NOT_A_SWIM}",
            f"{RUN_KEY}: {ONE_KIND}",
        ]
    ]


def test_a_bike_template_outdoors_by_css_is_refused_by_both_checks(tmp_path: Path) -> None:
    # Its sport's anchors first, then the outdoor ride's heart rate (spec 10.5).
    data = three_sports()
    fill(data, 1)["target"] = css(5, 10)

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: fill_sessions.templates[1].target: {BIKE_ANCHORS}",
        f"{FILE_NAME}: fill_sessions.templates[1].target: "
        "an outdoor ride has heart rate targets, against lthr (spec 10.5)",
    ]


# --- a phase ------------------------------------------------------------------------------


def a_run_fill(environment: str) -> dict[str, Any]:
    return {
        "id": "run_made_up_phase_easy",
        "name": "Made-up easy run of a phase",
        "description": "An invented easy run that only the base phase has.",
        "sport": "run",
        "environment": environment,
        "category": "low",
        "duration": {"min": "30m", "max": "50m"},
        "target": threshold_pace(0.65, 0.75),
    }


def bike_and_run_with_a_base_phase_of(run_fill: dict[str, Any]) -> dict[str, Any]:
    """`document()`, of the bike and the run, whose base phase adds a run fill template."""
    data = document()
    data["sports"] = ["bike", "run"]
    data["phases"]["base"]["fill_sessions"] = {
        "templates": [*data["fill_sessions"]["templates"], run_fill]
    }
    return data


def test_a_phase_that_adds_a_run_template_holds_it_merged(tmp_path: Path) -> None:
    loaded = load_file(write(tmp_path, bike_and_run_with_a_base_phase_of(a_run_fill("outdoor"))))

    base = loaded.phase("base").fill_sessions.templates
    assert [(one.sport, one.environment) for one in base] == [
        ("bike", "trainer"),
        ("bike", "outdoor"),
        ("run", "outdoor"),
    ]
    assert base[2].target == ThresholdPaceTarget(anchor="threshold_pace", range=(0.65, 0.75))
    assert len(loaded.methodology.fill_sessions.templates) == 2


def test_a_phase_that_adds_a_run_template_is_checked_like_the_file(tmp_path: Path) -> None:
    data = bike_and_run_with_a_base_phase_of(a_run_fill("pool"))

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: phases.base(merged).fill_sessions.templates[2].environment: "
        f"{RUN_ENVIRONMENT}"
    ]
