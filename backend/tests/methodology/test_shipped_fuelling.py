"""The fuelling numbers that ship (step F1), proposed and not yet accepted by the athlete.

Every band and number is held against the proposal, written out here by hand.
"""

import hashlib

import pytest

from app.methodology.citation import cited
from app.methodology.fuel.numbers import FUELLING_FILE, LoadedFuelling, Take, load_fuelling
from app.methodology.loader import INSTALLED_DIR
from app.methodology.race.numbers import RACE_DAY_FILE
from app.methodology.threshold_tests import THRESHOLD_TESTS_FILE
from tests.methodology.test_long_distance_file import LONG_DISTANCE_SHA256
from tests.methodology.test_norwegian import NORWEGIAN_SHA256
from tests.methodology.test_pyramidal import PYRAMIDAL_SHA256
from tests.methodology.test_shipped import POLARIZED_SHA256
from tests.methodology.test_shipped_race_day import RACE_DAY_SHA256
from tests.methodology.test_shipped_threshold_tests import THRESHOLD_TESTS_SHA256

# The SHA-256 of `fuelling.yaml` as proposed. A change to the file changes this
# constant: review it against the file's sources, have the athlete accept the numbers,
# and write the day in the file's header.
FUELLING_SHA256 = "57a0e44804c963201dc9c75b38a90afced08bbf6af8f8c84fb89d30b646c9d0b"

NONE = ("none", None, None)
OPTIONAL = ("optional", None, None)
MINUTE = 60


@pytest.fixture(scope="module")
def shipped() -> LoadedFuelling:
    return load_fuelling()


def written(take: Take) -> tuple[str, int | None, int | None]:
    return (take.kind, take.low_g_per_hour, take.high_g_per_hour)


def test_the_shipped_file_is_the_one_pinned(shipped: LoadedFuelling) -> None:
    data = FUELLING_FILE.read_bytes()

    assert hashlib.sha256(data).hexdigest() == FUELLING_SHA256, (
        "fuelling.yaml changed: review the change against its sources, have the athlete "
        "accept the numbers, and pin the new hash"
    )
    assert shipped.sha256 == FUELLING_SHA256
    assert shipped.file.version == 1


def test_it_says_the_athlete_has_not_accepted_it() -> None:
    header = FUELLING_FILE.read_text(encoding="utf-8").split("\nversion:")[0]

    assert "PROPOSED, NOT YET ACCEPTED BY THE ATHLETE" in header


def test_the_bands(shipped: LoadedFuelling) -> None:
    assert [
        (band.starts_at, written(band.easy), written(band.key)) for band in shipped.file.bands
    ] == [
        (0, NONE, NONE),
        (45 * MINUTE, NONE, OPTIONAL),
        (75 * MINUTE, ("range", 30, 60), ("range", 30, 60)),
        (150 * MINUTE, ("range", 60, 90), ("range", 60, 90)),
    ]


def test_the_ranges_most_and_the_mix(shipped: LoadedFuelling) -> None:
    assert shipped.file.range_most_g_per_hour.value == 90
    assert shipped.file.mix_above_g_per_hour.value == 60


def test_what_is_taken_with_practice_is_said_of_the_longest_key_session_alone(
    shipped: LoadedFuelling,
) -> None:
    found = {
        (band.starts_at, column): take.practised_up_to_g_per_hour.value
        for band in shipped.file.bands
        for column, take in (("easy", band.easy), ("key", band.key))
        if take.practised_up_to_g_per_hour is not None
    }

    assert found == {(150 * MINUTE, "key"): 120}


def test_the_practised_amount_says_it_is_no_gain(shipped: LoadedFuelling) -> None:
    practised = shipped.file.bands[-1].key.practised_up_to_g_per_hour
    assert practised is not None

    assert practised.sources == (
        "podlogar-2022",
        "hearris-2022",
        "viribay-2020",
        "thomas-2016",
        "smith-2013",
    )
    assert practised.our_reading is not None
    assert "None of them shows that 120 makes anyone faster than 90" in practised.our_reading
    assert "smith-2013 points the other way" in practised.our_reading
    assert "in runners who had practised up to 90, not 120" in practised.our_reading


def test_nothing_in_the_file_calls_90_a_ceiling() -> None:
    assert "ceiling" not in FUELLING_FILE.read_text(encoding="utf-8").lower()


def test_what_each_number_stands_on(shipped: LoadedFuelling) -> None:
    file = shipped.file
    position, review = "thomas-2016", "jeukendrup-2014"

    assert [one.id for one in cited(file.sources)] == [
        position,
        review,
        "podlogar-2022",
        "hearris-2022",
        "viribay-2020",
        "smith-2013",
    ]
    assert file.range_most_g_per_hour.sources == (position,)
    assert file.mix_above_g_per_hour.sources == (review,)
    assert [(band.sources, band.easy.sources, band.key.sources) for band in file.bands] == [
        ((), (position,), (position,)),
        ((position,), (), (position,)),
        ((), (position,), (position,)),
        ((), (position, review), (position, review)),
    ]
    # What is ours and no source's: when a mix is needed, an easy session of 45 to 75
    # minutes, the two later cut points, and the low end of the longest band.
    assert file.mix_above_g_per_hour.our_reading is not None
    assert [
        tuple(one.our_reading is not None for one in (band, band.easy, band.key))
        for band in file.bands
    ] == [
        (False, False, False),
        (False, True, False),
        (True, False, False),
        (True, True, True),
    ]


def test_the_sources_say_who_paid_and_what_was_not_read(shipped: LoadedFuelling) -> None:
    position, review, podlogar, hearris, viribay, smith = shipped.file.sources

    assert "(Table 2) was read in full on 2026-12-29" in position.supports
    assert "doi 10.1249/MSS.0000000000001162), not read here" in position.supports
    assert "Gatorade Sports Science Institute" in review.supports
    assert "an employee of that institute, a division of PepsiCo" in review.supports
    assert "Funded by a training software company" in podlogar.supports
    assert "Performance was not measured" in podlogar.supports
    assert "affiliation is a sports nutrition company" in hearris.supports
    assert "race time did not differ" in viribay.supports
    assert "evidence against a gain from more" in smith.supports
    assert "a sports drink maker's institute" in smith.supports
    assert ["Only the abstract was read" in one.supports for one in shipped.file.sources] == [
        False,
        False,
        False,
        True,
        False,
        True,
    ]


def test_no_other_file_of_numbers_changed() -> None:
    pinned = {
        INSTALLED_DIR / "polarized_80_20.yaml": POLARIZED_SHA256,
        INSTALLED_DIR / "pyramidal.yaml": PYRAMIDAL_SHA256,
        INSTALLED_DIR / "norwegian.yaml": NORWEGIAN_SHA256,
        INSTALLED_DIR / "long_distance.yaml": LONG_DISTANCE_SHA256,
        THRESHOLD_TESTS_FILE: THRESHOLD_TESTS_SHA256,
        RACE_DAY_FILE: RACE_DAY_SHA256,
    }

    assert set(INSTALLED_DIR.glob("*.yaml")) <= set(pinned)
    assert {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in pinned} == pinned
