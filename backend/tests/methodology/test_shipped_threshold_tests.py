"""The threshold tests that ship (step 16 of stage 3).

Every number is held against the proposal the athlete accepted on 2026-12-09, as
written there, and each test's total is worked out by hand from it.
"""

import hashlib

import pytest

from app.methodology.loader import INSTALLED_DIR
from app.methodology.schema import Repeat, Step
from app.methodology.threshold_tests import (
    THRESHOLD_TESTS_FILE,
    LoadedThresholdTests,
    ThresholdTest,
    load_threshold_tests,
)
from tests.methodology.test_norwegian import NORWEGIAN_SHA256
from tests.methodology.test_pyramidal import PYRAMIDAL_SHA256
from tests.methodology.test_shipped import POLARIZED_SHA256

# The SHA-256 of `threshold_tests.yaml`, as the athlete accepted its numbers on
# 2026-12-09. A change to the file changes this constant: review the change
# against the file's sources, and have the athlete accept the numbers again,
# with the day written in the file's header.
THRESHOLD_TESTS_SHA256 = "9164a9bcff7e2a7a48c71e91c686836392c490cdb54fe450845f6afae92b64dd"

# A step as (type, duration in seconds or None, metres or None, anchor, range),
# a repeat as (count, its steps).
Plain = tuple[str, int | None, int | None, str, tuple[float, float]]
Written = Plain | tuple[int, tuple[Plain, ...]]


@pytest.fixture(scope="module")
def shipped() -> LoadedThresholdTests:
    return load_threshold_tests()


def written(test: ThresholdTest) -> list[Written]:
    def plain(step: Step) -> Plain:
        duration = step.duration if isinstance(step.duration, int) else None
        return (step.type, duration, step.distance_m, step.target.anchor, step.target.range)

    out: list[Written] = []
    for step in test.steps:
        if isinstance(step, Repeat):
            assert isinstance(step.count, int)
            out.append((step.count, tuple(plain(inner) for inner in step.steps)))
        else:
            out.append(plain(step))
    return out


def totals(test: ThresholdTest) -> tuple[int, int]:
    """The seconds of the steps by time and the metres of the steps by distance."""
    seconds = metres = 0
    for step in test.steps:
        count, inner = (step.count, step.steps) if isinstance(step, Repeat) else (1, (step,))
        assert isinstance(count, int)
        for one in inner:
            if isinstance(one.duration, int):
                seconds += count * one.duration
            if one.distance_m is not None:
                metres += count * one.distance_m
    return seconds, metres


def test_the_shipped_file_is_the_one_pinned(shipped: LoadedThresholdTests) -> None:
    data = THRESHOLD_TESTS_FILE.read_bytes()

    assert hashlib.sha256(data).hexdigest() == THRESHOLD_TESTS_SHA256, (
        "threshold_tests.yaml changed: review the change against its sources, have the "
        "athlete accept the numbers again, and pin the new hash"
    )
    assert shipped.sha256 == THRESHOLD_TESTS_SHA256
    assert shipped.file.version == 1


def test_no_methodology_file_changed_for_the_tests() -> None:
    pinned = {
        "polarized_80_20.yaml": POLARIZED_SHA256,
        "pyramidal.yaml": PYRAMIDAL_SHA256,
        "norwegian.yaml": NORWEGIAN_SHA256,
    }

    assert {
        name: hashlib.sha256((INSTALLED_DIR / name).read_bytes()).hexdigest() for name in pinned
    } == pinned
    # The tests are not a file of the methodologies' directory.
    assert THRESHOLD_TESTS_FILE.parent != INSTALLED_DIR
    assert not (INSTALLED_DIR / THRESHOLD_TESTS_FILE.name).exists()


def test_one_test_for_each_marker_with_its_sport_and_place(shipped: LoadedThresholdTests) -> None:
    assert [
        (test.id, test.name, test.marker, test.sport, test.environment)
        for test in shipped.file.tests
    ] == [
        ("bike_ftp_test_20", "FTP test, 20 minutes", "ftp", "bike", "trainer"),
        (
            "run_threshold_test_30",
            "Run threshold test, 30 minutes",
            "threshold_pace",
            "run",
            "outdoor",
        ),
        ("swim_css_test", "CSS test, 400 m and 200 m", "css", "swim", "pool"),
    ]


def test_the_ftp_test_is_the_proposal_step_by_step(shipped: LoadedThresholdTests) -> None:
    test = shipped.by_marker["ftp"]

    assert written(test) == [
        ("warmup", 20 * 60, None, "ftp", (0.56, 0.75)),
        (
            3,
            (
                ("work", 60, None, "ftp", (0.56, 0.75)),
                ("recovery", 60, None, "ftp", (0.45, 0.55)),
            ),
        ),
        ("recovery", 5 * 60, None, "ftp", (0.56, 0.75)),
        ("work", 5 * 60, None, "ftp", (1.06, 1.20)),
        ("recovery", 10 * 60, None, "ftp", (0.56, 0.75)),
        ("work", 20 * 60, None, "ftp", (1.05, 1.10)),
        ("cooldown", 15 * 60, None, "ftp", (0.45, 0.65)),
    ]
    # 20 + 3 x (1 + 1) + 5 + 5 + 10 + 20 + 15 = 81 minutes, and 46 before the
    # time trial: 20 + 6 + 5 + 5 + 10.
    assert totals(test) == (81 * 60, 0)


def test_the_run_test_is_the_proposal_step_by_step(shipped: LoadedThresholdTests) -> None:
    test = shipped.by_marker["threshold_pace"]

    assert written(test) == [
        ("warmup", 10 * 60, None, "threshold_pace", (0.78, 0.88)),
        ("work", 10 * 60, None, "threshold_pace", (1.00, 1.03)),
        ("work", 20 * 60, None, "threshold_pace", (1.00, 1.03)),
        ("cooldown", 10 * 60, None, "threshold_pace", (0.78, 0.88)),
    ]
    # 10 + 10 + 20 + 10 = 50 minutes, 30 of them the trial.
    assert totals(test) == (50 * 60, 0)


def test_the_css_test_is_the_proposal_step_by_step(shipped: LoadedThresholdTests) -> None:
    test = shipped.by_marker["css"]

    assert written(test) == [
        ("warmup", None, 300, "css", (8, 14)),
        (
            4,
            (
                ("work", None, 25, "css", (-4, -1)),
                ("recovery", None, 25, "css", (8, 14)),
            ),
        ),
        (4, (("work", None, 100, "css", (-4, -1)),)),
        ("work", None, 400, "css", (-6, -2)),
        ("recovery", 8 * 60, None, "css", (8, 14)),
        ("work", None, 200, "css", (-8, -3)),
        ("cooldown", None, 100, "css", (8, 14)),
    ]
    # 300 + 4 x (25 + 25) + 4 x 100 + 400 + 200 + 100 = 1,600 m, and 8 minutes.
    assert totals(test) == (8 * 60, 1600)


def test_every_source_says_what_it_supports(shipped: LoadedThresholdTests) -> None:
    sources = shipped.file.sources

    assert len(sources) == 11
    assert all(source.supports for source in sources)
    # Each test is backed by a source that names it.
    for test in shipped.file.tests:
        assert any(test.id in source.supports for source in sources)
