"""The fuelling numbers' loader (step F1). Every file here is made up.

A test changes one thing in a file that loads and expects that one thing to be
refused, at its field, in the loader's form.
"""

from pathlib import Path
from typing import Any

import pytest

from app.methodology.errors import MethodologyError
from app.methodology.fuel.numbers import (
    ABOVE_THE_RANGES_MOST,
    FIRST_STARTS_AT_NOTHING,
    LOW_ABOVE_HIGH,
    MIX_NOT_BELOW_THE_RANGES_MOST,
    NEEDS_A_SOURCE,
    NEEDS_AT_LEAST,
    NO_NUMBER_HERE,
    NO_SUCH_SOURCE,
    NOT_LONGER_THAN_THE_LAST,
    PRACTISED_IS_A_KEY_SESSIONS,
    PRACTISED_MOST_G_PER_HOUR,
    PRACTISED_NEEDS_A_MIX,
    PRACTISED_NOT_ABOVE_THE_RANGE,
    PRACTISED_TOO_HIGH,
    RANGE_MOST_G_PER_HOUR,
    RANGE_MOST_TOO_HIGH,
    RANGE_NEEDS_BOTH_ENDS,
    SOURCE_NOT_USED,
    LoadedFuelling,
    band_of,
    load_fuelling,
)
from tests.methodology.documents import write

FILE_NAME = "made_up_fuelling.yaml"
DOE = {"sources": ["doe-2001"]}


def made_up() -> dict[str, Any]:
    """A file that loads. Every name and number is invented, none a recommendation."""
    return {
        "version": 1,
        "sources": [
            {"title": "A made-up study", "author": "Doe J", "year": 2001, "supports": "most"},
            {"title": "Another", "author": "Roe R", "supports": "the mix"},
        ],
        "range_most_g_per_hour": {"value": 50, **DOE},
        "mix_above_g_per_hour": {"value": 35, "sources": ["roe-nd"]},
        "bands": [
            {"easy": {"kind": "none", **DOE}, "key": {"kind": "none", **DOE}},
            {
                "at_least": "20m",
                "our_reading": "made up",
                "easy": {"kind": "optional", **DOE},
                "key": {"kind": "range", "low_g_per_hour": 10, "high_g_per_hour": 20, **DOE},
            },
            {
                "at_least": "1h",
                **DOE,
                "easy": {"kind": "range", "low_g_per_hour": 20, "high_g_per_hour": 40, **DOE},
                "key": {"kind": "range", "low_g_per_hour": 30, "high_g_per_hour": 50, **DOE},
            },
        ],
    }


def load(directory: Path, data: object) -> LoadedFuelling:
    return load_fuelling(write(directory, data, FILE_NAME))


def refusal(directory: Path, data: object) -> list[str]:
    with pytest.raises(MethodologyError) as refused:
        load(directory, data)
    return list(refused.value.lines)


def test_a_file_that_holds_loads(tmp_path: Path) -> None:
    loaded = load(tmp_path, made_up())

    assert loaded.file_name == FILE_NAME
    assert [band.starts_at for band in loaded.file.bands] == [0, 1_200, 3_600]
    assert len(loaded.sha256) == 64


def test_a_length_falls_in_the_band_it_starts(tmp_path: Path) -> None:
    bands = load(tmp_path, made_up()).file.bands

    found = [bands.index(band_of(bands, one)) for one in (0, 1, 1_199, 1_200, 3_599, 3_600, 10**6)]

    assert found == [0, 0, 0, 1, 1, 2, 2]


def test_an_unknown_key_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["bands"][1]["easy"]["sodium_mg"] = 1

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: bands[1].easy.sodium_mg: is not a field here"]


@pytest.mark.parametrize(
    "text",
    [
        "version: 1\nversion: 2\n",
        "version: &one 1\n",
        "version: !!int 1\n",
    ],
    ids=["a key twice", "an anchor", "a tag"],
)
def test_the_yaml_is_read_strictly(tmp_path: Path, text: str) -> None:
    path = tmp_path / FILE_NAME
    path.write_text(text, encoding="utf-8")

    with pytest.raises(MethodologyError) as refused:
        load_fuelling(path)
    assert len(refused.value.lines) == 1
    assert refused.value.lines[0].startswith(f"{FILE_NAME}: line ")


def test_a_bare_number_of_a_duration_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["bands"][1]["at_least"] = 20

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: bands[1].at_least: a duration is written with units, like 15m or 1h30m"
    ]


def test_the_first_band_starts_at_nothing(tmp_path: Path) -> None:
    data = made_up()
    data["bands"][0].update({"at_least": "5m", **DOE})

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: bands[0].at_least: {FIRST_STARTS_AT_NOTHING}"]


def test_a_later_band_needs_a_lower_bound(tmp_path: Path) -> None:
    data = made_up()
    del data["bands"][2]["at_least"]

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: bands[2]: {NEEDS_AT_LEAST}"]


@pytest.mark.parametrize("at_least", ["20m", "19m"])
def test_the_bands_rise_strictly(tmp_path: Path, at_least: str) -> None:
    data = made_up()
    data["bands"][2]["at_least"] = at_least

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: bands[2].at_least: {NOT_LONGER_THAN_THE_LAST}"
    ]


@pytest.mark.parametrize("low", [0, 10.5, "10"])
def test_a_range_is_whole_grams_from_one(tmp_path: Path, low: object) -> None:
    data = made_up()
    data["bands"][1]["key"]["low_g_per_hour"] = low

    lines = refusal(tmp_path, data)

    assert len(lines) == 1
    assert lines[0].startswith(f"{FILE_NAME}: bands[1].key.low_g_per_hour: ")


def test_a_range_has_both_ends_the_low_one_first(tmp_path: Path) -> None:
    data = made_up()
    data["bands"][1]["key"]["low_g_per_hour"] = 21
    del data["bands"][2]["easy"]["high_g_per_hour"]

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: bands[1].key: {LOW_ABOVE_HIGH}",
        f"{FILE_NAME}: bands[2].easy: {RANGE_NEEDS_BOTH_ENDS}",
    ]


def test_no_range_is_above_the_files_most(tmp_path: Path) -> None:
    data = made_up()
    data["bands"][2]["key"]["high_g_per_hour"] = 51

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: bands[2].key.high_g_per_hour: {ABOVE_THE_RANGES_MOST}"
    ]


def test_none_and_optional_carry_no_number(tmp_path: Path) -> None:
    data = made_up()
    data["bands"][0]["easy"]["low_g_per_hour"] = 5
    data["bands"][1]["easy"]["high_g_per_hour"] = 5

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: bands[0].easy.low_g_per_hour: {NO_NUMBER_HERE}",
        f"{FILE_NAME}: bands[1].easy.high_g_per_hour: {NO_NUMBER_HERE}",
    ]


@pytest.mark.parametrize("mix", [50, 51])
def test_the_mix_is_needed_from_below_the_ranges_most(tmp_path: Path, mix: int) -> None:
    data = made_up()
    data["mix_above_g_per_hour"]["value"] = mix

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: mix_above_g_per_hour.value: {MIX_NOT_BELOW_THE_RANGES_MOST}"
    ]


def test_a_most_above_the_codes_own_is_refused(tmp_path: Path) -> None:
    assert RANGE_MOST_G_PER_HOUR == 90
    data = made_up()
    data["range_most_g_per_hour"]["value"] = 90
    assert load(tmp_path, data).file.range_most_g_per_hour.value == 90

    data["range_most_g_per_hour"]["value"] = 91

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: range_most_g_per_hour.value: {RANGE_MOST_TOO_HIGH}"
    ]


def test_every_source_named_is_listed_and_every_one_listed_is_named(tmp_path: Path) -> None:
    data = made_up()
    data["mix_above_g_per_hour"]["sources"] = ["roe-2002"]

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: mix_above_g_per_hour.sources[0]: {NO_SUCH_SOURCE}",
        f"{FILE_NAME}: sources[1]: {SOURCE_NOT_USED}",
    ]


def test_every_number_says_where_it_comes_from(tmp_path: Path) -> None:
    data = made_up()
    del data["range_most_g_per_hour"]["sources"]
    del data["bands"][1]["our_reading"]
    del data["bands"][2]["key"]["sources"]

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: range_most_g_per_hour: {NEEDS_A_SOURCE}",
        f"{FILE_NAME}: bands[1]: {NEEDS_A_SOURCE}",
        f"{FILE_NAME}: bands[2].key: {NEEDS_A_SOURCE}",
    ]


def test_every_problem_is_listed_at_once(tmp_path: Path) -> None:
    data = made_up()
    data["range_most_g_per_hour"]["value"] = 91
    data["mix_above_g_per_hour"]["value"] = 91
    data["bands"][0]["key"]["low_g_per_hour"] = 1
    data["bands"][2]["at_least"] = "1m"
    data["bands"][2]["easy"]["sources"] = ["nobody-1999"]

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: range_most_g_per_hour.value: {RANGE_MOST_TOO_HIGH}",
        f"{FILE_NAME}: mix_above_g_per_hour.value: {MIX_NOT_BELOW_THE_RANGES_MOST}",
        f"{FILE_NAME}: bands[0].key.low_g_per_hour: {NO_NUMBER_HERE}",
        f"{FILE_NAME}: bands[2].at_least: {NOT_LONGER_THAN_THE_LAST}",
        f"{FILE_NAME}: bands[2].easy.sources[0]: {NO_SUCH_SOURCE}",
    ]


# --- what some athletes take with practice ----------------------------------------------------

PRACTISED = "practised_up_to_g_per_hour"


def practised(value: object, band: int = 2, column: str = "key") -> dict[str, Any]:
    """The made-up file with that number beside one range, on a source of its own."""
    data = made_up()
    data["bands"][band][column][PRACTISED] = {"value": value, **DOE}
    return data


@pytest.mark.parametrize("value", [51, 120])
def test_a_key_range_may_say_what_is_taken_with_practice(tmp_path: Path, value: int) -> None:
    # Above the range's 50, up to the code's own limit of 120.
    assert PRACTISED_MOST_G_PER_HOUR == 120

    bands = load(tmp_path, practised(value)).file.bands

    said = bands[2].key.practised_up_to_g_per_hour
    assert said is not None
    assert (said.value, said.sources) == (value, ("doe-2001",))
    others = [band.easy for band in bands] + [band.key for band in bands[:2]]
    assert [one.practised_up_to_g_per_hour for one in others] == [None] * 5


def test_it_is_a_whole_number(tmp_path: Path) -> None:
    lines = refusal(tmp_path, practised(60.5))

    assert len(lines) == 1
    assert lines[0].startswith(f"{FILE_NAME}: bands[2].key.{PRACTISED}.value: ")


@pytest.mark.parametrize(("band", "column"), [(0, "key"), (0, "easy"), (1, "easy")])
def test_only_a_range_says_it(tmp_path: Path, band: int, column: str) -> None:
    assert refusal(tmp_path, practised(60, band, column)) == [
        f"{FILE_NAME}: bands[{band}].{column}.{PRACTISED}: {NO_NUMBER_HERE}"
    ]


def test_an_easy_range_never_says_it(tmp_path: Path) -> None:
    # 20 to 40 g an hour, above the mix's 35: only that it is an easy session is wrong.
    assert refusal(tmp_path, practised(60, 2, "easy")) == [
        f"{FILE_NAME}: bands[2].easy.{PRACTISED}: {PRACTISED_IS_A_KEY_SESSIONS}"
    ]


@pytest.mark.parametrize("value", [49, 50])
def test_it_is_above_the_range(tmp_path: Path, value: int) -> None:
    assert refusal(tmp_path, practised(value)) == [
        f"{FILE_NAME}: bands[2].key.{PRACTISED}.value: {PRACTISED_NOT_ABOVE_THE_RANGE}"
    ]


def test_it_is_within_the_codes_own_limit(tmp_path: Path) -> None:
    assert refusal(tmp_path, practised(121)) == [
        f"{FILE_NAME}: bands[2].key.{PRACTISED}.value: {PRACTISED_TOO_HIGH}"
    ]


@pytest.mark.parametrize("high", [34, 35])
def test_it_stands_beside_a_range_that_needs_a_mix(tmp_path: Path, high: int) -> None:
    # A mix is needed above 35, so a range up to 35 needs none; one up to 36 does.
    data = practised(60)
    data["bands"][2]["key"]["high_g_per_hour"] = high
    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: bands[2].key.{PRACTISED}: {PRACTISED_NEEDS_A_MIX}"
    ]

    data["bands"][2]["key"]["high_g_per_hour"] = 36
    assert load(tmp_path, data).file.bands[2].key.high_g_per_hour == 36


def test_a_range_without_its_high_end_is_said_once(tmp_path: Path) -> None:
    data = practised(60)
    del data["bands"][2]["key"]["high_g_per_hour"]

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: bands[2].key: {RANGE_NEEDS_BOTH_ENDS}"]


def test_it_says_where_it_comes_from_itself(tmp_path: Path) -> None:
    # The range's own source beside it does not back it.
    data = practised(60)
    data["bands"][2]["key"][PRACTISED] = {"value": 60}
    assert refusal(tmp_path, data) == [f"{FILE_NAME}: bands[2].key.{PRACTISED}: {NEEDS_A_SOURCE}"]

    data["bands"][2]["key"][PRACTISED] = {"value": 60, "sources": ["nobody-1999"]}
    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: bands[2].key.{PRACTISED}.sources[0]: {NO_SUCH_SOURCE}"
    ]


def test_a_source_only_it_names_is_a_source_named(tmp_path: Path) -> None:
    data = practised(60)
    data["sources"].append({"title": "A third", "author": "Poe P", "year": 2003, "supports": "it"})
    assert refusal(tmp_path, data) == [f"{FILE_NAME}: sources[2]: {SOURCE_NOT_USED}"]

    data["bands"][2]["key"][PRACTISED]["sources"] = ["poe-2003"]

    assert load(tmp_path, data).file.bands[2].key.practised_up_to_g_per_hour is not None


def test_every_problem_of_it_is_listed_at_once(tmp_path: Path) -> None:
    # The easy range made to end at 35, where no mix is needed: 121 is above the code's
    # 120 and stands beside an easy session's range. The key one's 50 is its range's end.
    data = practised(121, 2, "easy")
    data["bands"][2]["easy"]["high_g_per_hour"] = 35
    data["bands"][2]["key"][PRACTISED] = {"value": 50}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: bands[2].easy.{PRACTISED}.value: {PRACTISED_TOO_HIGH}",
        f"{FILE_NAME}: bands[2].easy.{PRACTISED}: {PRACTISED_NEEDS_A_MIX}",
        f"{FILE_NAME}: bands[2].easy.{PRACTISED}: {PRACTISED_IS_A_KEY_SESSIONS}",
        f"{FILE_NAME}: bands[2].key.{PRACTISED}.value: {PRACTISED_NOT_ABOVE_THE_RANGE}",
        f"{FILE_NAME}: bands[2].key.{PRACTISED}: {NEEDS_A_SOURCE}",
    ]
