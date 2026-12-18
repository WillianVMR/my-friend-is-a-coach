"""The probe of a pool swim's laps, `check --laps` (stage 5, step A3), against the stand-in.

Every swim is made up (`payloads.py`): laps as lengths, laps as sets, one interval a
swim, no intervals, and a swim whose intervals are refused.
"""

import io
import re
from datetime import date
from typing import Any

import pytest

from app.ingestion import check
from app.ingestion.check import band, run_laps
from app.ingestion.intervals import IntervalsClient, IntervalsRequestError
from app.ingestion.schemas import Activity, ActivityIntervals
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
    output = "\n".join(run(client, server))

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


def _swim_and_answer(
    distances: list[float | None], **record: Any
) -> tuple[Activity, ActivityIntervals]:
    distance = record.pop("distance", 1000.0)
    swim = Activity.model_validate(
        payloads.swim("i700009", "2026-11-11T06:00:00", distance, **record)
    )
    answer = ActivityIntervals.model_validate(
        {"icu_intervals": [payloads.interval(distance, 30.0) for distance in distances]}
    )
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
