"""The benchmark ride that ships (step B2), proposed and not yet accepted by the athlete.

Every number is held against the proposal, written out here by hand.
"""

import hashlib
import re
from pathlib import Path

import pytest

from app.methodology.benchmark_rides import BENCHMARKS_FILE, load_benchmarks, shipped
from app.methodology.citation import cited
from app.methodology.fuel.numbers import FUELLING_FILE
from app.methodology.loader import INSTALLED_DIR
from app.methodology.race.numbers import RACE_DAY_FILE
from app.methodology.schema import Step
from app.methodology.threshold_tests import THRESHOLD_TESTS_FILE
from tests.methodology.test_long_distance_file import LONG_DISTANCE_SHA256
from tests.methodology.test_norwegian import NORWEGIAN_SHA256
from tests.methodology.test_pyramidal import PYRAMIDAL_SHA256
from tests.methodology.test_shipped import POLARIZED_SHA256
from tests.methodology.test_shipped_fuelling import FUELLING_SHA256
from tests.methodology.test_shipped_race_day import RACE_DAY_SHA256
from tests.methodology.test_shipped_threshold_tests import THRESHOLD_TESTS_SHA256

# The SHA-256 of `benchmarks.yaml` as proposed. A change to the file changes this constant:
# review it against the file's source, have the athlete accept the numbers, and write the day
# in the file's header.
BENCHMARKS_SHA256 = "f6657fa00746f2649d07b69d6a1b23a3a96fab464c75cbf4b5caac7c4837bcb9"

# The SHA-256 of what makes the ride's session, which a series is held to. When this one
# changes, every series started before takes no new ride. It is worked out from this text.
RIDE = (
    '{"environment":"trainer","id":"benchmark_ride","sport":"bike","steps":['
    '{"anchor":"ftp","range":[0.5,0.6],"seconds":600,"type":"warmup"},'
    '{"anchor":"ftp","range":[0.7,0.7],"seconds":3600,"type":"work"},'
    '{"anchor":"ftp","range":[0.45,0.55],"seconds":300,"type":"cooldown"}]}'
)
RIDE_SHA256 = "7d5eb2adf953811bd58f7d9710737462c20c99b75a893bdc40dbc991f66c58a4"

MINUTE = 60


def text() -> str:
    return BENCHMARKS_FILE.read_text(encoding="utf-8")


def test_the_shipped_file_is_the_one_pinned() -> None:
    assert hashlib.sha256(BENCHMARKS_FILE.read_bytes()).hexdigest() == BENCHMARKS_SHA256, (
        "benchmarks.yaml changed: review the change against its source, have the athlete "
        "accept the numbers, and pin the new hash"
    )
    assert shipped().sha256 == BENCHMARKS_SHA256
    assert shipped().file.version == 1


def test_the_ride_is_the_one_pinned() -> None:
    assert hashlib.sha256(RIDE.encode()).hexdigest() == RIDE_SHA256
    assert shipped().ride_sha256 == RIDE_SHA256


def changed(directory: Path, old: str, new: str) -> str:
    """The ride's hash once `old` in the shipped file is `new`."""
    assert text().count(old) == 1
    path = directory / "changed_benchmarks.yaml"
    path.write_text(text().replace(old, new), encoding="utf-8")
    loaded = load_benchmarks(path)
    assert loaded.sha256 != BENCHMARKS_SHA256
    return loaded.ride_sha256


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("PROPOSED, NOT YET ACCEPTED BY THE ATHLETE", "ACCEPTED BY THE ATHLETE"),
        ("It gives no cool-down.", "No cool-down is given."),
        ("duration: 60m", "duration: 1h"),
        ("name: Benchmark ride", "name: Another name"),
    ],
    ids=["a comment", "a source's wording", "the same length written otherwise", "the name"],
)
def test_what_makes_no_session_leaves_the_rides_hash(tmp_path: Path, old: str, new: str) -> None:
    assert changed(tmp_path, old, new) == RIDE_SHA256


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("duration: 5m", "duration: 6m"),
        ("range: [0.50, 0.60]", "range: [0.50, 0.61]"),
        ("range: [0.70, 0.70]", "range: [0.71, 0.71]"),
    ],
)
def test_a_number_of_a_step_changes_the_rides_hash(tmp_path: Path, old: str, new: str) -> None:
    assert changed(tmp_path, old, new) != RIDE_SHA256


def test_it_says_the_athlete_has_not_accepted_it() -> None:
    assert "PROPOSED, NOT YET ACCEPTED BY THE ATHLETE" in text().split("\nversion:")[0]


def test_the_ride_is_the_proposal_step_by_step() -> None:
    (ride,) = shipped().file.benchmarks

    assert (ride.id, ride.name) == ("benchmark_ride", "Benchmark ride")
    assert (ride.sport, ride.environment) == ("bike", "trainer")
    steps = [one for one in ride.steps if isinstance(one, Step)]
    assert len(steps) == len(ride.steps)
    # 10 + 60 + 5 = 75 minutes.
    assert [(one.type, one.duration, one.target.anchor, one.target.range) for one in steps] == [
        ("warmup", 10 * MINUTE, "ftp", (0.50, 0.60)),
        ("work", 60 * MINUTE, "ftp", (0.70, 0.70)),
        ("cooldown", 5 * MINUTE, "ftp", (0.45, 0.55)),
    ]


def test_each_number_says_its_source_or_that_there_is_none() -> None:
    beside = re.findall(r"^ +(?:duration|target): .*?  # (.*)$", text(), flags=re.MULTILINE)
    no_source = "no published source (R9)"

    assert [one.startswith(no_source) for one in beside] == [False, True, False, True, True, True]
    assert [one for one in beside if not one.startswith(no_source)] == ["Barsumyan"] * 2


def test_its_one_source_says_what_it_backs_and_what_it_does_not() -> None:
    (source,) = cited(shipped().file.sources)

    assert source.id == "barsumyan-2025"
    assert source.source.url == "https://doi.org/10.3389/frai.2025.1623384"
    for said in (
        "twenty well-trained men",
        "60 minutes steady at 75% of their current FTP",
        "that ours are held the same is our reading and not the study's",
        "It gives no cool-down",
        "A weak design",
    ):
        assert said in source.source.supports


def test_no_other_file_of_numbers_changed() -> None:
    pinned = {
        INSTALLED_DIR / "polarized_80_20.yaml": POLARIZED_SHA256,
        INSTALLED_DIR / "pyramidal.yaml": PYRAMIDAL_SHA256,
        INSTALLED_DIR / "norwegian.yaml": NORWEGIAN_SHA256,
        INSTALLED_DIR / "long_distance.yaml": LONG_DISTANCE_SHA256,
        THRESHOLD_TESTS_FILE: THRESHOLD_TESTS_SHA256,
        RACE_DAY_FILE: RACE_DAY_SHA256,
        FUELLING_FILE: FUELLING_SHA256,
    }

    assert set(INSTALLED_DIR.glob("*.yaml")) <= set(pinned)
    assert {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in pinned} == pinned
