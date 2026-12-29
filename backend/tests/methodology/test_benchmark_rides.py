"""The benchmark rides' loader (step B2). Every file here is made up.

A test changes one thing in a file that loads and expects that one thing to be
refused, at its field, in the loader's form.
"""

import hashlib
from pathlib import Path
from typing import Any

import pytest

from app.methodology.benchmark_rides import LoadedBenchmarks, is_benchmark, load_benchmarks, shipped
from app.methodology.errors import MethodologyError
from app.methodology.schema import FtpTarget
from tests.methodology.documents import write

FILE_NAME = "made_up_benchmarks.yaml"
ONE_WORK_STEP = (
    f"{FILE_NAME}: benchmarks[0].steps: a benchmark has exactly one work step, done once"
)


def step(kind: str, low: float, high: float, duration: object) -> dict[str, Any]:
    return {"type": kind, "duration": duration, "target": {"anchor": "ftp", "range": [low, high]}}


def made_up() -> dict[str, Any]:
    """A file that loads. Every name and number is invented, none a recommendation."""
    return {
        "version": 1,
        "sources": [
            {"title": "A made-up study", "author": "Doe J", "year": 2001, "supports": "all"}
        ],
        "benchmarks": [
            {
                "id": "made_up_benchmark",
                "name": "Made-up benchmark",
                "sport": "bike",
                "environment": "trainer",
                "steps": [
                    step("warmup", 0.4, 0.5, "7m"),
                    step("work", 0.62, 0.62, "33m"),
                    step("cooldown", 0.3, 0.4, "4m"),
                ],
            }
        ],
    }


def repeat(count: object, *steps: dict[str, Any]) -> dict[str, Any]:
    return {"type": "repeat", "count": count, "steps": list(steps)}


def load(directory: Path, data: object) -> LoadedBenchmarks:
    return load_benchmarks(write(directory, data, FILE_NAME))


def refusal(directory: Path, data: object) -> list[str]:
    with pytest.raises(MethodologyError) as refused:
        load(directory, data)
    return list(refused.value.lines)


def test_a_file_that_holds_loads_with_its_steady_step(tmp_path: Path) -> None:
    path = write(tmp_path, made_up(), FILE_NAME)

    loaded = load_benchmarks(path)

    assert loaded.file_name == FILE_NAME
    assert loaded.sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    assert loaded.ride.id == "made_up_benchmark"
    assert loaded.ride.steady.duration == 33 * 60
    assert loaded.ride.steady.target == FtpTarget(anchor="ftp", range=(0.62, 0.62))


def test_the_ride_is_the_files_first(tmp_path: Path) -> None:
    data = made_up()
    data["benchmarks"].append({**data["benchmarks"][0], "id": "another"})

    assert load(tmp_path, data).ride.id == "made_up_benchmark"


def test_the_yaml_is_read_as_strictly_as_a_methodology_file(tmp_path: Path) -> None:
    path = tmp_path / FILE_NAME
    path.write_text("version: 1\nversion: 2\n", encoding="utf-8")

    with pytest.raises(MethodologyError) as refused:
        load_benchmarks(path)

    assert refused.value.lines == (f"{FILE_NAME}: line 2: the key version appears twice",)


def test_an_unknown_field_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["benchmarks"][0]["levels"] = []

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: benchmarks[0].levels: is not a field here"]


def test_only_the_bike_on_the_trainer(tmp_path: Path) -> None:
    data = made_up()
    data["benchmarks"][0] |= {"sport": "run", "environment": "treadmill"}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: benchmarks[0].sport: a benchmark's sport is bike, the only one for now",
        f"{FILE_NAME}: benchmarks[0].environment: "
        "a benchmark's environment is trainer, the only one for now",
    ]


def test_no_levels(tmp_path: Path) -> None:
    data = made_up()
    steps = data["benchmarks"][0]["steps"]
    steps[0]["duration"] = {"level": "warm"}
    steps.append(repeat({"level": "reps"}, step("recovery", 0.3, 0.4, "1m")))
    said = "a benchmark has no levels: a duration or a count is written as it is"

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: benchmarks[0].steps[3].count: {said}",
        f"{FILE_NAME}: benchmarks[0].steps[0].duration: {said}",
    ]


def test_every_target_is_against_ftp(tmp_path: Path) -> None:
    data = made_up()
    data["benchmarks"][0]["steps"][2]["target"] = {
        "anchor": "lthr",
        "range": [0.6, 0.7],
        "power_equivalent": [0.4, 0.5],
    }

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: benchmarks[0].steps[2].target: a benchmark has its targets against ftp"
    ]


def test_every_step_is_by_duration(tmp_path: Path) -> None:
    data = made_up()
    steps = data["benchmarks"][0]["steps"]
    del steps[1]["duration"]
    steps[1]["distance_m"] = 9000

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: benchmarks[0].steps[1].distance_m: "
        "a benchmark's steps are measured by time: each has a duration"
    ]


@pytest.mark.parametrize(
    "steps",
    [
        [step("warmup", 0.4, 0.5, "7m")],
        [step("work", 0.6, 0.6, "7m"), step("work", 0.6, 0.6, "7m")],
        [repeat(2, step("work", 0.6, 0.6, "7m"))],
    ],
    ids=["none", "two", "one done twice"],
)
def test_exactly_one_work_step(tmp_path: Path, steps: list[dict[str, Any]]) -> None:
    data = made_up()
    data["benchmarks"][0]["steps"] = steps

    assert refusal(tmp_path, data) == [ONE_WORK_STEP]


def test_the_work_step_is_one_value(tmp_path: Path) -> None:
    data = made_up()
    data["benchmarks"][0]["steps"][1]["target"]["range"] = [0.6, 0.62]

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: benchmarks[0].steps[1].target.range: "
        "the work step's range is one value, both its ends the same"
    ]


def test_every_problem_of_every_benchmark_is_listed_at_once(tmp_path: Path) -> None:
    data = made_up()
    data["benchmarks"].append({**data["benchmarks"][0], "environment": "outdoor"})
    data["benchmarks"][0] = {**data["benchmarks"][0], "steps": [step("cooldown", 0.3, 0.4, "4m")]}

    assert refusal(tmp_path, data) == [
        ONE_WORK_STEP,
        f"{FILE_NAME}: benchmarks[1].id: another benchmark has this id",
        f"{FILE_NAME}: benchmarks[1].environment: "
        "a benchmark's environment is trainer, the only one for now",
    ]


def test_a_session_is_known_as_a_benchmark_by_a_shipped_id_alone() -> None:
    assert is_benchmark("benchmark_ride")
    assert not is_benchmark("bike_ftp_test_20")
    # A session the coach wrote has no template.
    assert not is_benchmark(None)


def test_the_shipped_file_is_read_once() -> None:
    assert shipped() is shipped()
