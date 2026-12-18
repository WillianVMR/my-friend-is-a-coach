"""The probe of a pool swim's laps, `check --laps` (stage 5, step A3), against the stand-in.

Every swim is made up (`payloads.py`): laps as lengths, laps as sets, one interval a
swim, no intervals, and a swim whose intervals are refused.
"""

import io
import re
from collections.abc import Sequence
from datetime import date
from typing import Any

import pytest

from app.ingestion import check
from app.ingestion.check import band, run_laps
from app.ingestion.intervals import IntervalsClient, IntervalsRequestError
from app.ingestion.schemas import Activity, ActivityInterval, ActivityIntervals
from app.settings import Settings
from tests.conftest import make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals

TODAY = date(2026, 11, 22)

# Newest first, as the API lists them; the two that are not pool swims are not asked.
LISTED = [
    payloads.SWIM_LAPS_AS_LENGTHS,
    payloads.OPEN_WATER_SWIM,
    payloads.SWIM_LAPS_AS_SETS,
    payloads.OUTDOOR_RIDE,
    payloads.SWIM_ONE_INTERVAL,
    payloads.STRAVA_STUB,
    payloads.SWIM_NO_INTERVALS,
    payloads.SWIM_REFUSED,
]


def run(client: IntervalsClient, server: FakeIntervals) -> list[str]:
    server.reply(LISTED)
    server.reply(payloads.INTERVALS_AS_LENGTHS)
    server.reply(payloads.INTERVALS_AS_SETS)
    server.reply(payloads.INTERVALS_ONE)
    server.reply(payloads.INTERVALS_NONE)
    server.reply({"error": "Invented pool swim refused"}, status=404)
    output = io.StringIO()
    run_laps(client, today=TODAY, out=output)
    return output.getvalue().splitlines()


def test_the_probe_says_what_the_intervals_of_the_pool_swims_are(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    assert run(client, server) == [
        "Pool swims' intervals, the last 90 days",
        "Swims: 6, pool swims 5; asked 5, answered 4, refused 1 (IntervalsRequestError HTTP 404 1)",
        "Pool swims carrying, as a number: pool_length 4, lengths 3, icu_lap_count 4",
        "  holding something else: pool_length 1, lengths 0, icu_lap_count 0",
        "Intervals per swim: 0: 1, 1: 1, 2 to 5: 1, 6 to 20: 1, 21 to 60: 0, over 60: 0",
        "Keys of the answer: analyzed, icu_groups, icu_intervals, id",
        "Interval fields with a value: average_heartrate, average_speed, distance, "
        "elapsed_time, end_index, label, moving_time, start_index, type",
        "Intervals by type: RECOVERY 3, WORK 9",
        "Of the 3 swims answered with at least one interval:",
        # As lengths 100 of 100, as sets 1450 of 1450; one interval 987.5 of 1000 is off by 1.25%.
        "  distances add up to the swim's within 1%: 2 of 3",
        # 987.5 / 50 = 19.75 lengths.
        "  every distance a whole number of pool lengths: 2 of 3",
        # Lap counts 2, 7 and 1 against 4, 7 and 1 intervals; lengths 4, 58 and 20.
        "  as many intervals as icu_lap_count: 2 of 3; as many as lengths: 1 of 3",
        "  an interval of 200 m or longer: 2",
        "  an interval of 400 m or longer: 2",
        # The sets' rests have no moving time.
        "  every moving time above zero: 2 of 3",
        # The WORK intervals alone: 100 of 100, 1450 of 1450, 987.5 of 1000.
        "  the WORK intervals' distances alone add up to the swim's within 1%: 2 of 3",
        "  every WORK distance a whole number of pool lengths: 2 of 3",
        # 4 intervals against a lap count of 2; 7 against 7; 1 against 1.
        "  not as many intervals as icu_lap_count: more on 1, fewer on 0",
        # The sets hold 400, 200, 400 and 450.
        "  a WORK interval of exactly 200 m and one of exactly 400 m: 1; either: 1",
        "Intervals' distances by type: WORK above zero 9, zero 0, none 0; "
        "RECOVERY above zero 0, zero 3, none 0; other above zero 0, zero 0, none 0",
        "WORK intervals with a distance above zero: 9",
        # 25 four times; 200; 400 twice; 450; 987.5.
        "  by distance: under 100 m 4, 100 to under 200 m 0, 200 m 1, "
        "over 200 to under 400 m 0, 400 m 2, over 400 to 800 m 1, over 800 m 1",
        # 987.5 m is 12.5 m from 1000, within the 50 m pool's length.
        "  in a swim with a pool length: 9; a whole number of pool lengths 8, not 1; "
        "of those not, within a pool length of a whole number of 50 m 1",
        "  average speed within 2% of distance over moving time: 9 of 9",
        # Every made-up interval's elapsed time is its moving time and 7 s.
        "Moving time equal to elapsed time: WORK 0 of 9, RECOVERY 0 of 3, other 0 of 0",
        # Of the five pool swims, the one whose length came as text too.
        "Pool lengths of the pool swims: 25 3, 50 1, not a number 1",
    ]


def test_the_probe_sends_nothing_but_reads_of_the_90_days_and_the_pool_swims(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    run(client, server)

    assert {request.method for request in server.requests} == {"GET"}
    assert all(request.content == b"" for request in server.requests)
    listing, *asked = server.requests
    assert listing.url.path == "/api/v1/athlete/0/activities"
    assert dict(listing.url.params) == {"oldest": "2026-08-24", "newest": "2026-11-22"}
    assert [request.url.path for request in asked] == [
        f"/api/v1/activity/i70000{n}/intervals" for n in (1, 2, 3, 4, 5)
    ]
    assert all(dict(request.url.params) == {} for request in asked)


def test_the_probe_prints_no_value_id_label_date_or_name(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    # A pool's length is the one number of a record printed, tallied: it is not personal.
    lines = [line for line in run(client, server) if not line.startswith("Pool lengths of")]
    output = "\n".join(lines)
    # The fixed bands and names of distances are words of the probe, not values.
    for words in (*check.DISTANCE_BANDS, "a whole number of 50 m"):
        output = output.replace(words, "")

    for private in (
        "i700",
        "i100002",
        "9000000001",
        "Invented",
        "invented-group",
        "Long ride",
        "GARMIN",
        "2026-11",
        "07:",
        "06:3",
        "25m",
    ):
        assert private not in output, private
    # Distances of a swim or an interval, times, speeds, a pool's length, counts of a record.
    for value in (
        "25.0",
        "50",
        "100",
        "1450",
        "987.5",
        "1000",
        "750",
        "1200",
        "450",
        "377.3",
        "1111",
        "1777",
        "2333",
        "23.4",
        "131",
        "58",
        "390",
        "13",
        "1.06",
    ):
        assert not re.search(rf"(?<![\d.]){re.escape(value)}(?![\d.])", output), value


def test_without_any_swim_the_probe_asks_nothing_more(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([payloads.OUTDOOR_RIDE, payloads.OPEN_WATER_SWIM])
    output = io.StringIO()

    run_laps(client, today=TODAY, out=output)

    assert len(server.requests) == 1
    assert output.getvalue().splitlines() == [
        "Pool swims' intervals, the last 90 days",
        "Swims: 1, pool swims 0; asked 0, answered 0, refused 0",
        "Pool swims carrying, as a number: pool_length 0, lengths 0, icu_lap_count 0",
        "  holding something else: pool_length 0, lengths 0, icu_lap_count 0",
        "Intervals per swim: 0: 0, 1: 0, 2 to 5: 0, 6 to 20: 0, 21 to 60: 0, over 60: 0",
        "Keys of the answer: none",
        "Interval fields with a value: none",
        "Intervals by type: none",
        "Of the 0 swims answered with at least one interval:",
        "  distances add up to the swim's within 1%: 0 of 0",
        "  every distance a whole number of pool lengths: 0 of 0",
        "  as many intervals as icu_lap_count: 0 of 0; as many as lengths: 0 of 0",
        "  an interval of 200 m or longer: 0",
        "  an interval of 400 m or longer: 0",
        "  every moving time above zero: 0 of 0",
        "  the WORK intervals' distances alone add up to the swim's within 1%: 0 of 0",
        "  every WORK distance a whole number of pool lengths: 0 of 0",
        "  not as many intervals as icu_lap_count: more on 0, fewer on 0",
        "  a WORK interval of exactly 200 m and one of exactly 400 m: 0; either: 0",
        "Intervals' distances by type: WORK above zero 0, zero 0, none 0; "
        "RECOVERY above zero 0, zero 0, none 0; other above zero 0, zero 0, none 0",
        "WORK intervals with a distance above zero: 0",
        "  by distance: under 100 m 0, 100 to under 200 m 0, 200 m 0, "
        "over 200 to under 400 m 0, 400 m 0, over 400 to 800 m 0, over 800 m 0",
        "  in a swim with a pool length: 0; a whole number of pool lengths 0, not 0; "
        "of those not, within a pool length of a whole number of 50 m 0",
        "  average speed within 2% of distance over moving time: 0 of 0",
        "Moving time equal to elapsed time: WORK 0 of 0, RECOVERY 0 of 0, other 0 of 0",
        "Pool lengths of the pool swims: none",
    ]


def test_at_most_40_swims_are_asked_the_newest_first(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    # Listed oldest first here, to see the probe order them itself.
    swims = [
        payloads.swim(f"i71{n:04d}", f"2026-10-{n:02d}T06:00:00", 500.0) for n in range(1, 31)
    ] + [payloads.swim(f"i72{n:04d}", f"2026-11-{n:02d}T06:00:00", 500.0) for n in range(1, 16)]
    server.reply(swims)
    for _ in range(40):
        server.reply({"icu_intervals": []})
    output = io.StringIO()

    run_laps(client, today=TODAY, out=output)

    asked = [request.url.path for request in server.requests[1:]]
    assert len(asked) == 40
    assert asked[0] == "/api/v1/activity/i720015/intervals"
    assert asked[-1] == "/api/v1/activity/i710006/intervals"
    assert output.getvalue().splitlines()[1] == (
        "Swims: 45, pool swims 45; asked 40, answered 40, refused 0"
    )


def test_every_kind_of_refusal_is_counted_by_its_kind_and_status_and_passed(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([payloads.SWIM_LAPS_AS_LENGTHS, payloads.SWIM_LAPS_AS_SETS, payloads.SWIM_REFUSED])
    server.reply({"error": "nope"}, status=403)
    server.reply(status=503, text="Invented outage")
    server.reply("not an answer")
    output = io.StringIO()

    run_laps(client, today=TODAY, out=output)

    assert output.getvalue().splitlines()[1] == (
        "Swims: 3, pool swims 3; asked 3, answered 0, refused 3 (IntervalsAuthError HTTP 403 1, "
        "IntervalsUnavailable HTTP 503 1, IntervalsUnexpectedResponse 1)"
    )


def test_an_interval_type_that_is_not_a_plain_name_is_counted_not_printed(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([payloads.SWIM_LAPS_AS_LENGTHS])
    server.reply(
        {
            "icu_intervals": [
                payloads.interval(25.0, 23.4, kind="\x1b[31mWORK"),
                payloads.interval(25.0, 23.4, kind=None),
                {"distance": 25.0, "odd name!": 1},
            ]
        }
    )
    output = io.StringIO()

    run_laps(client, today=TODAY, out=output)

    lines = output.getvalue().splitlines()
    assert lines[7] == "Intervals by type: none 2, not a plain name 1"
    assert lines[6].endswith("start_index, type; 1 more not a plain name, not printed")
    assert "\x1b" not in output.getvalue()


@pytest.mark.parametrize(
    ("count", "name"),
    [
        (0, "0"),
        (1, "1"),
        (2, "2 to 5"),
        (5, "2 to 5"),
        (6, "6 to 20"),
        (20, "6 to 20"),
        (21, "21 to 60"),
        (60, "21 to 60"),
        (61, "over 60"),
        (400, "over 60"),
    ],
)
def test_the_bands_of_how_many_intervals_a_swim_has(count: int, name: str) -> None:
    assert band(count) == name


@pytest.mark.parametrize(
    ("distances", "pool", "whole"),
    [
        # 24.8 / 25 = 0.992, within a hundredth of a length; 24.7 / 25 = 0.988, not.
        ([24.8, 50.0], 25.0, True),
        ([24.7, 50.0], 25.0, False),
        # A rest of no distance is a whole number of lengths, none.
        ([0.0, 100.0], 25.0, True),
        # A yard pool: 22.86 m, 45.72 m.
        ([22.86, 45.72], 22.86, True),
        # An interval without a distance cannot be said to be whole.
        ([25.0, None], 25.0, False),
    ],
)
def test_a_whole_number_of_pool_lengths(
    distances: list[float | None], pool: float, whole: bool
) -> None:
    swim, answer = _swim_and_answer(distances, pool_length=pool)

    assert check.swim_laps(swim, answer).whole_lengths is whole


@pytest.mark.parametrize(
    ("distances", "adds_up"),
    [
        # 1% of 1000 m is 10 m: 990 and 1010 are in, 989.9 and 1010.1 are not.
        ([500.0, 490.0], True),
        ([500.0, 510.0], True),
        ([500.0, 489.9], False),
        ([500.0, 510.1], False),
        # Not told when an interval has no distance.
        ([500.0, None], None),
    ],
)
def test_the_distances_add_up_to_the_swims_within_one_percent(
    distances: list[float | None], adds_up: bool | None
) -> None:
    swim, answer = _swim_and_answer(distances, distance=1000.0)

    assert check.swim_laps(swim, answer).adds_up is adds_up


def test_nothing_is_told_of_a_swim_with_no_pool_length_lap_count_or_distance() -> None:
    swim, answer = _swim_and_answer([25.0], distance=None)

    facts = check.swim_laps(swim, answer)

    assert (facts.adds_up, facts.whole_lengths, facts.as_many_as_lap_count) == (None, None, None)
    assert facts.as_many_as_lengths is None


def test_the_work_intervals_alone_are_told_when_a_rest_has_no_distance() -> None:
    swim, answer = _swim_and_answer(
        [(400.0, "WORK"), (None, "RECOVERY"), (600.0, "WORK")], distance=1000.0, pool_length=25.0
    )

    facts = check.swim_laps(swim, answer)

    # Every interval: not told, and not whole; the WORK intervals alone: both yes.
    assert (facts.adds_up, facts.whole_lengths) == (None, False)
    assert (facts.work_adds_up, facts.work_whole_lengths) == (True, True)
    assert facts.work_exactly_200_400 == (False, True)


@pytest.mark.parametrize(
    ("intervals", "adds_up", "whole"),
    [
        # A WORK interval without a distance: the sum is not told; the others are whole.
        ([(500.0, "WORK"), (None, "WORK")], None, True),
        # 525 of 500 is off by more than 1%, and 21 lengths; 512.5 is 20.5 lengths.
        ([(525.0, "WORK"), (0.0, "RECOVERY")], False, True),
        ([(512.5, "WORK")], False, False),
        # A WORK interval of zero is left out of whole lengths; nothing above zero, not told.
        ([(0.0, "WORK"), (500.0, "RECOVERY")], False, None),
        # No WORK interval: neither is told.
        ([(500.0, "RECOVERY")], None, None),
    ],
)
def test_the_work_intervals_facts(
    intervals: list[tuple[float | None, str]], adds_up: bool | None, whole: bool | None
) -> None:
    swim, answer = _swim_and_answer(intervals, distance=500.0, pool_length=25.0)

    facts = check.swim_laps(swim, answer)

    assert (facts.work_adds_up, facts.work_whole_lengths) == (adds_up, whole)


@pytest.mark.parametrize(("lap_count", "beyond"), [(3, 0), (2, 1), (5, -2), (None, None)])
def test_how_many_intervals_beyond_the_lap_count(lap_count: int | None, beyond: int | None) -> None:
    swim, answer = _swim_and_answer([100.0, 100.0, 100.0], icu_lap_count=lap_count)

    assert check.swim_laps(swim, answer).beyond_lap_count == beyond


def test_swims_with_200_and_400_and_more_or_fewer_intervals_are_counted(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(
        [
            payloads.swim(
                "i700011", "2026-11-11T06:00:00", 600.0, pool_length=25.0, icu_lap_count=1
            ),
            payloads.swim(
                "i700012", "2026-11-10T06:00:00", 200.0, pool_length=25.0, icu_lap_count=5
            ),
            payloads.swim("i700013", "2026-11-09T06:00:00", 300.0, pool_length=25.0),
        ]
    )
    server.reply(
        {"icu_intervals": [payloads.interval(199.9, 200.0), payloads.interval(400.2, 400.0)]}
    )
    server.reply({"icu_intervals": [payloads.interval(200.0, 200.0, kind="RECOVERY")]})
    server.reply({"icu_intervals": [payloads.interval(300.0, 300.0)]})
    output = io.StringIO()

    run_laps(client, today=TODAY, out=output)

    lines = output.getvalue().splitlines()
    assert "  not as many intervals as icu_lap_count: more on 1, fewer on 1" in lines
    # A RECOVERY interval of 200 m is not one.
    assert "  a WORK interval of exactly 200 m and one of exactly 400 m: 1; either: 1" in lines


@pytest.mark.parametrize(
    ("distance", "name"),
    [
        (25.0, "under 100 m"),
        (99.9, "under 100 m"),
        (100.0, "100 to under 200 m"),
        (199.7, "100 to under 200 m"),
        (199.75, "200 m"),
        (200.25, "200 m"),
        (200.3, "over 200 to under 400 m"),
        (399.7, "over 200 to under 400 m"),
        (400.0, "400 m"),
        (400.3, "over 400 to 800 m"),
        (800.0, "over 400 to 800 m"),
        (800.1, "over 800 m"),
    ],
)
def test_the_bands_of_a_work_intervals_distance(distance: float, name: str) -> None:
    assert check.distance_band(distance) == name


@pytest.mark.parametrize(
    ("distance", "pool", "whole", "nearly"),
    [
        (100.0, 25.0, True, True),
        # 112.5 m in a 25 m pool: 4.5 lengths, 12.5 m from 100.
        (112.5, 25.0, False, True),
        # A yard pool: 137.5 m is 6.015 lengths, 12.5 m from 150; 165 m, 15 m from 150.
        (137.5, 22.86, False, True),
        (165.0, 22.86, False, True),
        # 85 m in a 10 m pool: 8.5 lengths, 15 m from 100, more than a length.
        (85.0, 10.0, False, False),
    ],
)
def test_whole_lengths_and_nearly_a_whole_number_of_50_m(
    distance: float, pool: float, whole: bool, nearly: bool
) -> None:
    assert check.whole_lengths_of(distance, pool) is whole
    assert check.nearly_fifties(distance, pool) is nearly


@pytest.mark.parametrize(
    ("distance", "kind"), [(None, "none"), (0.0, "zero"), (-1.0, "zero"), (0.1, "above zero")]
)
def test_what_an_intervals_distance_is(distance: float | None, kind: str) -> None:
    assert check.distance_kind(distance) == kind


def test_intervals_are_counted_by_type_and_distance(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([payloads.SWIM_LAPS_AS_SETS])
    server.reply(
        {
            "icu_intervals": [
                payloads.interval(None, 30.0),
                payloads.interval(0.0, 30.0),
                payloads.interval(None, 30.0, kind="RECOVERY"),
                payloads.interval(50.0, 30.0, kind="WARMUP"),
                payloads.interval(50.0, 30.0, kind=None),
            ]
        }
    )
    output = io.StringIO()

    run_laps(client, today=TODAY, out=output)

    assert (
        "Intervals' distances by type: WORK above zero 0, zero 1, none 1; "
        "RECOVERY above zero 0, zero 0, none 1; other above zero 2, zero 0, none 0"
    ) in output.getvalue().splitlines()


@pytest.mark.parametrize(
    ("record", "agrees", "equal"),
    [
        ({"distance": 100.0, "moving_time": 100.0, "average_speed": 1.0}, True, None),
        ({"distance": 100.0, "moving_time": 100.0, "average_speed": 1.019}, True, None),
        ({"distance": 100.0, "moving_time": 100.0, "average_speed": 0.981}, True, None),
        ({"distance": 100.0, "moving_time": 100.0, "average_speed": 1.021}, False, None),
        ({"distance": 100.0, "moving_time": 100.0, "average_speed": 0.979}, False, None),
        ({"distance": 100.0, "moving_time": 0.0, "average_speed": 1.0}, None, None),
        ({"distance": 100.0, "moving_time": 100.0, "average_speed": None}, None, None),
        ({"moving_time": 90.0, "elapsed_time": 90.0}, None, True),
        ({"moving_time": 90.0, "elapsed_time": 97.0}, None, False),
        ({"moving_time": None, "elapsed_time": 97.0}, None, None),
    ],
)
def test_speed_agrees_and_moving_time_equals_elapsed_time(
    record: dict[str, Any], agrees: bool | None, equal: bool | None
) -> None:
    interval = ActivityInterval.model_validate(record)

    assert check.speed_agrees(interval) is agrees
    assert check.moving_is_elapsed(interval) is equal


def test_moving_time_equal_to_elapsed_time_and_speeds_are_counted_by_type(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply([payloads.SWIM_LAPS_AS_SETS])
    server.reply(
        {
            "icu_intervals": [
                payloads.interval(100.0, 90.0, elapsed_time=90.0),
                payloads.interval(100.0, 90.0, average_speed=2.0),
                payloads.interval(0.0, 20.0, kind="RECOVERY", elapsed_time=20.0),
                payloads.interval(50.0, 40.0, kind="DRILL"),
            ]
        }
    )
    output = io.StringIO()

    run_laps(client, today=TODAY, out=output)

    lines = output.getvalue().splitlines()
    assert "  average speed within 2% of distance over moving time: 1 of 2" in lines
    assert "Moving time equal to elapsed time: WORK 1 of 2, RECOVERY 1 of 1, other 0 of 1" in lines


@pytest.mark.parametrize(
    ("value", "name"),
    [
        (25, "25"),
        (25.0, "25"),
        (50.0, "50"),
        (22.86, "22.86"),
        (33.333, "33.333"),
        (None, "none"),
        ("25m", "not a number"),
        (True, "not a number"),
        (float("nan"), "not a number"),
    ],
)
def test_a_pool_length_as_it_is_printed(value: object, name: str) -> None:
    assert check.pool_length_name(value) == name


def test_pool_lengths_are_tallied_numbers_first(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(
        [
            payloads.swim("i700021", "2026-11-11T06:00:00", 500.0, pool_length=50.0),
            payloads.swim("i700022", "2026-11-10T06:00:00", 500.0, pool_length=22.86),
            payloads.swim("i700023", "2026-11-09T06:00:00", 500.0, pool_length="x"),
            payloads.swim("i700024", "2026-11-08T06:00:00", 500.0),
            payloads.swim("i700025", "2026-11-07T06:00:00", 500.0, pool_length=25),
            payloads.swim("i700026", "2026-11-06T06:00:00", 500.0, pool_length=25.0),
        ]
    )
    for _ in range(6):
        server.reply({"icu_intervals": []})
    output = io.StringIO()

    run_laps(client, today=TODAY, out=output)

    assert output.getvalue().splitlines()[-1] == (
        "Pool lengths of the pool swims: 22.86 1, 25 2, 50 1, none 1, not a number 1"
    )


def _swim_and_answer(
    distances: Sequence[float | tuple[float | None, str] | None], **record: Any
) -> tuple[Activity, ActivityIntervals]:
    distance = record.pop("distance", 1000.0)
    swim = Activity.model_validate(
        payloads.swim("i700009", "2026-11-11T06:00:00", distance, **record)
    )
    intervals = [
        payloads.interval(item[0], 30.0, kind=item[1])
        if isinstance(item, tuple)
        else payloads.interval(item, 30.0)
        for item in distances
    ]
    answer = ActivityIntervals.model_validate({"icu_intervals": intervals})
    return swim, answer


def test_the_command_without_the_flag_still_runs_the_check(monkeypatch: Any) -> None:
    called: list[str] = []
    monkeypatch.setattr(check, "run_check", lambda *_, **__: called.append("check"))
    monkeypatch.setattr(check, "run_laps", lambda *_, **__: called.append("laps"))
    monkeypatch.setattr(check, "get_settings", _settings)

    assert check.main([]) == 0
    assert check.main(["--laps"]) == 0
    assert called == ["check", "laps"]


def test_a_failed_probe_says_the_errors_kind_and_status_only(
    monkeypatch: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(*_: Any, **__: Any) -> None:
        raise IntervalsRequestError(check.ACTIVITIES_PATH, 422)

    monkeypatch.setattr(check, "run_laps", refuse)
    monkeypatch.setattr(check, "get_settings", _settings)

    assert check.main(["--laps"]) == 1
    assert capsys.readouterr().err == (
        "Intervals.icu laps probe failed: IntervalsRequestError HTTP 422\n"
    )


def _settings() -> Settings:
    return make_settings(intervals_api_key="test-intervals-key-not-real")
