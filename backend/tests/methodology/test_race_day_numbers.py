"""The race day's loader (step B1 of stage 5). Every file here is made up.

A test changes one thing in a file that loads and expects that one thing to be
refused, at its field, in the loader's form.
"""

from pathlib import Path
from typing import Any

import pytest

from app.methodology.errors import MethodologyError
from app.methodology.race.numbers import (
    A_RIDE_BEFORE_A_TRIATHLON,
    A_SPORT_TWICE,
    CEILING_LOST,
    ENDS_BEFORE_IT_STARTS,
    FIRST_HAS_NO_LOWER_END,
    HARDER_THAN_A_SHORTER_ONE,
    LAST_HAS_NO_UPPER_END,
    NEEDS_A_LOWER_END,
    NOT_EACH_ROW_ONCE,
    NOT_THE_FORMATS,
    NOT_WHERE_THE_LAST_ENDED,
    ONE_TARGET,
    LoadedRaceDay,
    MetreBand,
    band_of,
    load_race_day,
)
from tests.methodology.documents import write

FILE_NAME = "made_up_race_day.yaml"


def css(lo: float, hi: float) -> dict[str, Any]:
    return {"anchor": "css", "range": [lo, hi]}


def lthr(lo: float, hi: float, power_lo: float, power_hi: float) -> dict[str, Any]:
    return {"anchor": "lthr", "range": [lo, hi], "power_equivalent": [power_lo, power_hi]}


def pace(lo: float, hi: float) -> dict[str, Any]:
    return {"anchor": "threshold_pace", "range": [lo, hi]}


def easy(sport: str, duration: str = "5m") -> dict[str, Any]:
    target = {"swim": css(9, 12), "bike": lthr(0.6, 0.7, 0.5, 0.6), "run": pace(0.7, 0.8)}
    return {"type": "warmup", "duration": duration, "target": target[sport]}


def pick_ups(sport: str) -> dict[str, Any]:
    return {
        "type": "repeat",
        "count": 2,
        "steps": [
            {"type": "work", "duration": "10s", "race": True},
            {**easy(sport, "50s"), "type": "recovery"},
        ],
    }


def made_up() -> dict[str, Any]:
    """A file that loads. Every name and number is invented, none a recommendation."""

    def tri(name: str, step: int) -> dict[str, Any]:
        row: dict[str, Any] = {
            "id": name,
            "swim": css(step, step + 3),
            "bike": lthr(0.95 - step / 100, 0.99 - step / 100, 0.9 - step / 100, 1 - step / 100),
            "run": pace(0.95 - step / 100, 1 - step / 100),
            "warmup": [
                {"sport": "run", "steps": [easy("run")]},
                {"sport": "swim", "steps": [easy("swim"), pick_ups("swim")]},
            ],
        }
        if step >= 2:
            row["hr_ceiling"] = 0.95 - step / 100
        return row

    return {
        "version": 1,
        "sources": [{"title": "A made-up study", "author": "Doe J", "supports": "all"}],
        "triathlon": {
            "rows": [
                tri(name, step) for step, name in enumerate(("sprint", "olympic", "half", "full"))
            ],
            "bands": {
                sport: [
                    {"row": "sprint", "under_m": 100},
                    {"row": "olympic", "at_least_m": 100, "under_m": 200},
                    {"row": "half", "at_least_m": 200, "under_m": 300},
                    {"row": "full", "at_least_m": 300},
                ]
                for sport in ("swim", "bike", "run")
            },
        },
        "running": {
            "rows": [
                {"id": "short", "run": pace(1.0, 1.05), "warmup": [easy("run"), pick_ups("run")]},
                {"id": "long", "run": pace(0.8, 0.9), "hr_ceiling": 0.9, "warmup": []},
            ],
            "by_distance": [{"row": "short", "under_m": 5000}, {"row": "long", "at_least_m": 5000}],
            "by_duration": [{"row": "short", "under": "20m"}, {"row": "long", "at_least": "20m"}],
        },
        "cycling": {
            "rows": [
                {"id": "short", "bike": lthr(1.0, 1.05, 1.0, 1.1), "warmup": [easy("bike")]},
                {"id": "long", "bike": lthr(0.7, 0.8, 0.6, 0.7), "warmup": []},
            ],
            "by_duration": [{"row": "short", "under": "1h"}, {"row": "long", "at_least": "1h"}],
        },
        "swimming": {
            "rows": [
                {"id": "short", "swim": css(-3, 0), "warmup": [easy("swim"), pick_ups("swim")]},
                {"id": "long", "swim": css(4, 8), "warmup": [easy("swim")]},
            ],
            "by_distance": [{"row": "short", "under_m": 1000}, {"row": "long", "at_least_m": 1000}],
        },
    }


def load(directory: Path, data: object) -> LoadedRaceDay:
    return load_race_day(write(directory, data, FILE_NAME))


def refusal(directory: Path, data: object) -> list[str]:
    with pytest.raises(MethodologyError) as refused:
        load(directory, data)
    return list(refused.value.lines)


def test_a_file_that_holds_loads(tmp_path: Path) -> None:
    loaded = load(tmp_path, made_up())

    assert loaded.file_name == FILE_NAME
    assert [row.id for row in loaded.file.triathlon.rows] == ["sprint", "olympic", "half", "full"]
    assert loaded.file.running.by_duration[1].at_least == 20 * 60
    assert len(loaded.sha256) == 64


def test_an_unknown_key_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["running"]["rows"][0]["target_time"] = "20m"

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: running.rows[0].target_time: is not a field here"
    ]


def test_a_range_whose_low_end_is_above_its_high_end_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["cycling"]["rows"][1]["bike"]["range"] = [0.8, 0.7]

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: cycling.rows[1].bike.range: the low end is above the high end"
    ]


def test_a_ceiling_at_the_lthr_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["running"]["rows"][1]["hr_ceiling"] = 1.0

    lines = refusal(tmp_path, data)

    assert len(lines) == 1
    assert lines[0].startswith(f"{FILE_NAME}: running.rows[1].hr_ceiling: ")


def test_a_longer_event_that_is_harder_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["running"]["rows"][1]["run"] = pace(0.8, 1.06)
    data["swimming"]["rows"][1]["swim"] = css(-4, 8)
    data["cycling"]["rows"][1]["bike"]["power_equivalent"] = [0.6, 1.2]

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: running.rows[1].run: {HARDER_THAN_A_SHORTER_ONE}",
        f"{FILE_NAME}: cycling.rows[1].bike.power_equivalent: {HARDER_THAN_A_SHORTER_ONE}",
        f"{FILE_NAME}: swimming.rows[1].swim: {HARDER_THAN_A_SHORTER_ONE}",
    ]


def test_an_equal_range_is_not_harder(tmp_path: Path) -> None:
    data = made_up()
    data["running"]["rows"][1]["run"] = pace(1.0, 1.05)

    assert load(tmp_path, data).file.running.rows[1].run.range == (1.0, 1.05)


def test_a_ceiling_that_rises_or_is_lost_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["triathlon"]["rows"][2]["hr_ceiling"] = 0.9
    data["triathlon"]["rows"][3]["hr_ceiling"] = 0.91

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: triathlon.rows[3].hr_ceiling: {HARDER_THAN_A_SHORTER_ONE}"
    ]
    del data["triathlon"]["rows"][3]["hr_ceiling"]
    assert refusal(tmp_path, data) == [f"{FILE_NAME}: triathlon.rows[3]: {CEILING_LOST}"]


def test_a_triathlons_rows_are_the_named_formats_in_order(tmp_path: Path) -> None:
    data = made_up()
    rows = data["triathlon"]["rows"]
    rows[0], rows[1] = rows[1], rows[0]

    lines = refusal(tmp_path, data)

    assert lines[0] == f"{FILE_NAME}: triathlon.rows: {NOT_THE_FORMATS}"


def test_bands_name_every_row_once_in_order(tmp_path: Path) -> None:
    data = made_up()
    bands = data["running"]["by_distance"]
    bands[0]["row"], bands[1]["row"] = "long", "short"

    assert refusal(tmp_path, data) == [f"{FILE_NAME}: running.by_distance: {NOT_EACH_ROW_ONCE}"]


def test_a_band_with_no_such_row_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["cycling"]["by_duration"][1]["row"] = "middle"

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: cycling.by_duration[1].row: no row has this id",
        f"{FILE_NAME}: cycling.by_duration: {NOT_EACH_ROW_ONCE}",
    ]


def test_bands_with_a_gap_or_an_overlap_are_refused(tmp_path: Path) -> None:
    gap = made_up()
    gap["swimming"]["by_distance"][1]["at_least_m"] = 1001
    overlap = made_up()
    overlap["triathlon"]["bands"]["bike"][2]["at_least_m"] = 150

    assert refusal(tmp_path, gap) == [
        f"{FILE_NAME}: swimming.by_distance[1].at_least_m: {NOT_WHERE_THE_LAST_ENDED}"
    ]
    assert refusal(tmp_path, overlap) == [
        f"{FILE_NAME}: triathlon.bands.bike[2].at_least_m: {NOT_WHERE_THE_LAST_ENDED}"
    ]


def test_bands_reach_from_nothing_to_no_end(tmp_path: Path) -> None:
    data = made_up()
    data["running"]["by_duration"][0]["at_least"] = "1m"
    data["running"]["by_duration"][1]["under"] = "5h"
    del data["cycling"]["by_duration"][1]["at_least"]

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: running.by_duration[0].at_least: {FIRST_HAS_NO_LOWER_END}",
        f"{FILE_NAME}: running.by_duration[1].under: {LAST_HAS_NO_UPPER_END}",
        f"{FILE_NAME}: cycling.by_duration[1]: {NEEDS_A_LOWER_END}",
    ]


def test_a_band_that_ends_before_it_starts_is_refused(tmp_path: Path) -> None:
    data = made_up()
    bands = data["triathlon"]["bands"]["run"]
    bands[1]["under_m"] = 100
    bands[2]["at_least_m"] = 100

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: triathlon.bands.run[1].under_m: {ENDS_BEFORE_IT_STARTS}"
    ]


def test_a_warm_up_against_another_sports_anchor_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["running"]["rows"][0]["warmup"][1]["steps"][1]["target"] = css(9, 12)

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: running.rows[0].warmup[1].steps[1].target: "
        "a run warm-up's targets are against threshold_pace"
    ]


def test_a_warm_up_by_power_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["cycling"]["rows"][0]["warmup"][0]["target"] = {"anchor": "ftp", "range": [0.5, 0.6]}

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: cycling.rows[0].warmup[0].target: a bike warm-up's targets are against lthr"
    ]


def test_a_warm_up_step_has_a_target_or_race_never_both(tmp_path: Path) -> None:
    data = made_up()
    data["running"]["rows"][0]["warmup"][1]["steps"][0]["target"] = pace(1, 1.05)
    data["running"]["rows"][0]["warmup"][0].pop("target")

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: running.rows[0].warmup[0]: {ONE_TARGET}",
        f"{FILE_NAME}: running.rows[0].warmup[1].steps[0]: {ONE_TARGET}",
    ]


def test_a_triathlon_has_no_bike_warm_up_and_no_sport_twice(tmp_path: Path) -> None:
    data = made_up()
    warmup = data["triathlon"]["rows"][0]["warmup"]
    warmup.append({"sport": "bike", "steps": [easy("bike")]})
    warmup.append({"sport": "run", "steps": [easy("run")]})

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: triathlon.rows[0].warmup[2].sport: {A_RIDE_BEFORE_A_TRIATHLON}",
        f"{FILE_NAME}: triathlon.rows[0].warmup[3].sport: {A_SPORT_TWICE}",
    ]


def test_a_warm_up_step_by_distance_is_refused(tmp_path: Path) -> None:
    data = made_up()
    data["swimming"]["rows"][1]["warmup"][0] = {
        "type": "warmup",
        "distance_m": 200,
        "target": css(9, 12),
    }

    assert refusal(tmp_path, data) == [
        f"{FILE_NAME}: swimming.rows[1].warmup[0].duration: is required",
        f"{FILE_NAME}: swimming.rows[1].warmup[0].distance_m: is not a field here",
    ]


def test_a_length_falls_in_its_band_a_cut_point_in_the_longer_one() -> None:
    bands = (
        MetreBand(row="a", under_m=100),
        MetreBand(row="b", at_least_m=100, under_m=200),
        MetreBand(row="c", at_least_m=200),
    )

    assert [band_of(bands, length).row for length in (1, 99, 100, 199, 200, 10**9)] == [
        "a",
        "a",
        "b",
        "b",
        "c",
        "c",
    ]
