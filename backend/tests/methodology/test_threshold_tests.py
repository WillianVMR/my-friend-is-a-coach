"""The threshold tests' loader (step 16 of stage 3). Every file here is made up.

A test changes one thing in a file that loads and expects that one thing to be
refused, at its field, in the loader's form.
"""

import hashlib
from pathlib import Path
from typing import Any

import pytest

from app.methodology.errors import MethodologyError
from app.methodology.schema import Repeat, Step
from app.methodology.threshold_tests import LoadedThresholdTests, load_threshold_tests
from tests.methodology.documents import write

FILE_NAME = "made_up_tests.yaml"


def step(kind: str, target: dict[str, Any], **length: object) -> dict[str, Any]:
    return {"type": kind, **length, "target": target}


def made_up() -> dict[str, Any]:
    """A file that loads. Every name and number is invented, none a recommendation."""
    return {
        "version": 1,
        "sources": [
            {"title": "A made-up study", "author": "Doe J", "year": 2001, "supports": "all"}
        ],
        "tests": [
            {
                "id": "made_up_ride",
                "name": "Made-up ride test",
                "marker": "ftp",
                "sport": "bike",
                "environment": "trainer",
                "steps": [
                    step("warmup", {"anchor": "ftp", "range": [0.5, 0.6]}, duration="10m"),
                    {
                        "type": "repeat",
                        "count": 2,
                        "steps": [
                            step("work", {"anchor": "ftp", "range": [1.0, 1.1]}, duration="3m"),
                            step("recovery", {"anchor": "ftp", "range": [0.4, 0.5]}, duration="1m"),
                        ],
                    },
                ],
            },
            {
                "id": "made_up_run",
                "name": "Made-up run test",
                "marker": "threshold_pace",
                "sport": "run",
                "environment": "outdoor",
                "steps": [
                    step("work", {"anchor": "threshold_pace", "range": [1.0, 1.02]}, duration="7m"),
                ],
            },
            {
                "id": "made_up_swim",
                "name": "Made-up swim test",
                "marker": "css",
                "sport": "swim",
                "environment": "pool",
                "steps": [
                    step("work", {"anchor": "css", "range": [-3, -1]}, distance_m=150),
                    step("recovery", {"anchor": "css", "range": [5, 9]}, duration="2m"),
                ],
            },
        ],
    }


def load(directory: Path, data: object) -> LoadedThresholdTests:
    return load_threshold_tests(write(directory, data, FILE_NAME))


def refusal(directory: Path, data: object) -> list[str]:
    with pytest.raises(MethodologyError) as refused:
        load(directory, data)
    return list(refused.value.lines)


def test_a_file_that_holds_loads_with_its_tests_by_marker(tmp_path: Path) -> None:
    loaded = load(tmp_path, made_up())

    assert loaded.file_name == FILE_NAME
    assert [test.id for test in loaded.file.tests] == [
        "made_up_ride",
        "made_up_run",
        "made_up_swim",
    ]
    assert {marker: test.id for marker, test in loaded.by_marker.items()} == {
        "ftp": "made_up_ride",
        "threshold_pace": "made_up_run",
        "css": "made_up_swim",
    }
    ride = loaded.by_marker["ftp"]
    # The steps are a key template's steps: the same models.
    assert isinstance(ride.steps[1], Repeat)
    assert isinstance(ride.steps[0], Step)
    assert ride.steps[0].duration == 600
    swim = loaded.by_marker["css"].steps
    assert isinstance(swim[0], Step)
    assert swim[0].distance_m == 150
    assert swim[0].target.range == (-3, -1)


def test_the_hash_is_of_the_bytes_read(tmp_path: Path) -> None:
    path = write(tmp_path, made_up(), FILE_NAME)

    assert load_threshold_tests(path).sha256 == hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_yaml_is_read_as_strictly_as_a_methodology_file(tmp_path: Path) -> None:
    path = tmp_path / FILE_NAME
    path.write_text("version: 1\nversion: 2\n", encoding="utf-8")

    with pytest.raises(MethodologyError) as refused:
        load_threshold_tests(path)

    assert refused.value.lines == (f"{FILE_NAME}: line 2: the key version appears twice",)


def test_an_unknown_field_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["tests"][1]["level"] = 3

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: tests[1].level: is not a field here"]


def test_a_marker_that_is_not_one_of_the_three_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["tests"][0]["marker"] = "lthr"

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: tests[0].marker: Input should be 'ftp', 'threshold_pace' or 'css'"
    ]


def test_every_problem_of_the_models_is_listed_at_once(tmp_path: Path) -> None:
    data = made_up()
    del data["version"]
    data["tests"][0]["steps"][0]["duration"] = 10
    data["tests"][2]["name"] = " "

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: version: is required",
        f"{FILE_NAME}: tests[0].steps[0].duration: "
        "a duration is written with units, like 15m or 1h30m",
        f"{FILE_NAME}: tests[2].name: is empty",
    ]


def test_a_marker_missing_and_a_marker_twice_are_each_refused(tmp_path: Path) -> None:
    data = made_up()
    # The run's test made a second ride test: no test for the threshold pace.
    data["tests"][1] = {**data["tests"][0], "id": "second_ride"}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: tests[1].marker: another test is for this marker",
        f"{FILE_NAME}: tests: no test is for threshold_pace",
    ]


def test_two_tests_with_one_id_are_refused(tmp_path: Path) -> None:
    data = made_up()
    data["tests"][2]["id"] = "made_up_ride"

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: tests[2].id: another test has this id"]


def test_a_sport_that_is_not_the_markers_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["tests"][1]["sport"] = "bike"

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: tests[1].sport: a test's sport is its marker's: "
        "bike for ftp, run for threshold_pace, swim for css",
    ]


def test_an_environment_not_of_the_sport_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["tests"][2]["environment"] = "treadmill"

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: tests[2].environment: a swim test's environment is open_water or pool"
    ]


def test_a_target_against_another_anchor_than_the_marker_is_refused(tmp_path: Path) -> None:
    data = made_up()
    # LTHR is a bike's anchor, but not the FTP test's: a test needs no other threshold.
    data["tests"][0]["steps"][1]["steps"][1]["target"] = {
        "anchor": "lthr",
        "range": [0.7, 0.8],
        "power_equivalent": [0.5, 0.6],
    }
    data["tests"][1]["steps"][0]["target"] = {"anchor": "css", "range": [0, 1]}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: tests[0].steps[1].steps[1].target: "
        "a test of ftp has its targets against ftp",
        f"{FILE_NAME}: tests[1].steps[0].target: "
        "a test of threshold_pace has its targets against threshold_pace",
    ]


def test_only_a_swim_step_is_by_distance(tmp_path: Path) -> None:
    data = made_up()
    data["tests"][1]["steps"][0] = step(
        "work", {"anchor": "threshold_pace", "range": [1.0, 1.02]}, distance_m=2000
    )

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: tests[1].steps[0].distance_m: "
        "only a swim step is measured by distance: a step of another sport has a duration"
    ]


def test_a_test_has_no_levels(tmp_path: Path) -> None:
    data = made_up()
    data["tests"][0]["steps"][1]["count"] = {"level": "reps"}
    data["tests"][0]["steps"][0]["duration"] = {"level": "warm"}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: tests[0].steps[1].count: "
        "a test has no levels: a duration or a count is written as it is",
        f"{FILE_NAME}: tests[0].steps[0].duration: "
        "a test has no levels: a duration or a count is written as it is",
    ]


def test_a_test_without_a_work_step_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["tests"][2]["steps"][0]["type"] = "warmup"

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: tests[2].steps: a test has at least one work step"
    ]


def test_the_cross_checks_list_every_problem_of_every_test_at_once(tmp_path: Path) -> None:
    data = made_up()
    data["tests"][0]["environment"] = "pool"
    data["tests"][1]["steps"][0]["type"] = "cooldown"
    data["tests"][2]["sport"] = "run"

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: tests[0].environment: a bike test's environment is outdoor or trainer",
        f"{FILE_NAME}: tests[1].steps: a test has at least one work step",
        f"{FILE_NAME}: tests[2].sport: a test's sport is its marker's: "
        "bike for ftp, run for threshold_pace, swim for css",
        f"{FILE_NAME}: tests[2].environment: a run test's environment is outdoor or treadmill",
        f"{FILE_NAME}: tests[2].steps[0].distance_m: "
        "only a swim step is measured by distance: a step of another sport has a duration",
    ]
