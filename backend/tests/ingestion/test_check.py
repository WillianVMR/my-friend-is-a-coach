import io
import math
import re
from datetime import date
from typing import Any

import pytest

from app.ingestion.check import PaceForm, pace_form, run_check
from app.ingestion.intervals import IntervalsClient
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals

TODAY = date(2026, 11, 22)
LIMITS = {"X-RateLimit-Limit": "2500,5000", "X-RateLimit-Remaining": "2493,4871"}


def run(
    client: IntervalsClient,
    server: FakeIntervals,
    sport_settings: list[dict[str, Any]] = payloads.SPORT_SETTINGS,
) -> str:
    server.reply(payloads.ATHLETE)
    server.reply(sport_settings)
    server.reply([payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE, payloads.STRAVA_STUB])
    server.reply(payloads.STREAMS)  # every stream of the newest activity with data
    server.reply(payloads.STREAMS)  # the same, asked for by name
    server.reply([payloads.WELLNESS_DAY, payloads.WELLNESS_EMPTY_DAY], headers=LIMITS)
    output = io.StringIO()
    run_check(client, today=TODAY, out=output)
    return output.getvalue()


def test_check_reports_what_each_endpoint_returned(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    assert run(client, server).splitlines() == [
        "Athlete: found, time zone America/Sao_Paulo",
        "Sport settings: 3 groups",
        "  Ride, VirtualRide: FTP set, indoor FTP set, LTHR set, maximum HR set, "
        "threshold pace not set, pace units not set",
        "    fields with a value: ftp, hr_zones, id, indoor_ftp, lthr, max_hr, power_zones, types",
        "  Run: FTP not set, indoor FTP not set, LTHR set, maximum HR set, "
        "threshold pace set, pace units MINS_KM",
        "    fields with a value: id, lthr, max_hr, pace_units, pace_zones, threshold_pace, types",
        "    threshold pace: below 30 yes; 1000 / pace whole no; 100 / pace whole no; "
        "pace x 60 whole yes",
        "  Swim: FTP not set, indoor FTP not set, LTHR not set, maximum HR not set, "
        "threshold pace set, pace units SECS_100M",
        "    fields with a value: id, pace_units, threshold_pace, types, warmup_time",
        "    threshold pace: below 30 yes; 1000 / pace whole no; 100 / pace whole no; "
        "pace x 60 whole no",
        "Activities since 2026-11-08: 3, of which 1 without data",
        "  types: Ride 1, VirtualRide 1",
        "  sources: GARMIN_CONNECT 1, STRAVA 1, ZWIFT 1",
        "Streams of the newest activity with data: heartrate (5 samples), watts (5 samples)",
        "  asked for watts and heartrate by name, got: heartrate, watts",
        "Wellness since 2026-11-08: 2 days; resting HR on 1, HRV on 1, sleep on 1",
        "Rate limit: 2493 of 2500 left in this 15-minute window, 4871 of 5000 today",
    ]


def test_check_asks_for_the_last_14_days_and_the_newest_activity_with_data(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    run(client, server)

    activities, all_streams, named_streams, wellness = server.requests[2:]
    assert dict(activities.url.params) == {"oldest": "2026-11-08", "newest": "2026-11-22"}
    assert all_streams.url.path == "/api/v1/activity/i100002/streams"
    assert dict(all_streams.url.params) == {}
    assert dict(named_streams.url.params) == {"types": "watts,heartrate"}
    assert dict(wellness.url.params) == {"oldest": "2026-11-08", "newest": "2026-11-22"}


def test_check_prints_no_names_and_no_measurements(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    # The output is meant to be pasted into a chat or an issue.
    output = run(client, server)

    for private in ("Test Athlete", "i0001", "Morning trainer ride", "Long ride", "Garmin fenix"):
        assert private not in output
    for measurement in ("250", "245", "165", "188", "47", "68.5", "27000", "182", "195"):
        assert not re.search(rf"\b{re.escape(measurement)}\b", output), measurement


def test_check_prints_no_value_of_the_sport_settings(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    # Field names, a unit's name and yes or no only: never a threshold, a heart
    # rate, a pace, a zone or the value of a field the schema does not read.
    output = run(client, server)

    for value in ("250", "245", "165", "188", "172", "192", "4.1", "1.18", "600", "77.5", "999"):
        assert not re.search(rf"(?<![\d.]){re.escape(value)}(?![\d.])", output), value
    # Nor what can be worked out from a pace: 1000 / 4.1, 4.1 x 60, 1000 / 1.18, 1.18 x 60.
    for derived in ("243.9", "246", "847", "70.8"):
        assert derived not in output, derived


def test_a_field_name_that_is_not_a_plain_name_is_counted_not_printed(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    odd = {"types": ["Run"], "lthr": 172, "bad name": 1, "\x1b[31mred": 2, "pace_units": "M/S?"}

    lines = run(client, server, [odd]).splitlines()

    assert lines[1:4] == [
        "Sport settings: 1 groups",
        "  Run: FTP not set, indoor FTP not set, LTHR set, maximum HR not set, "
        "threshold pace not set, pace units set, not a plain name",
        "    fields with a value: lthr, pace_units, types; 2 more not plain names, not printed",
    ]
    assert "\x1b" not in "\n".join(lines)


def test_a_group_with_no_threshold_pace_prints_nothing_about_its_form(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    lines = run(client, server, [{"types": ["Ride"], "threshold_pace": None}]).splitlines()

    assert lines[1:4] == [
        "Sport settings: 1 groups",
        "  Ride: FTP not set, indoor FTP not set, LTHR not set, maximum HR not set, "
        "threshold pace not set, pace units not set",
        "    fields with a value: types",
    ]
    assert lines[4].startswith("Activities since")


def test_a_threshold_pace_of_zero_is_said_not_to_be_a_positive_number(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    lines = run(client, server, [{"types": ["Swim"], "threshold_pace": 0}]).splitlines()

    assert lines[2:5] == [
        "  Swim: FTP not set, indoor FTP not set, LTHR not set, maximum HR not set, "
        "threshold pace set, pace units not set",
        "    fields with a value: threshold_pace, types",
        "    threshold pace: not a positive number",
    ]


# --- the form of a threshold pace, worked out by hand --------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # 270 s/km as a speed: 1000 / 270 = 3.7037037 m/s. Back: 1000 / 3.7037037 =
        # 270.0000003, whole; 100 / 3.7037037 = 27.0000003, whole too (a whole number
        # of seconds per km that is a multiple of ten is one per 100 m as well);
        # 3.7037037 x 60 = 222.22, not whole.
        (3.7037037, PaceForm(True, True, True, False)),
        # 245 s/km as a speed: 1000 / 245 = 4.0816327 m/s. Back: 245.0000, whole;
        # 100 / 4.0816327 = 24.5, not whole; x 60 = 244.898, not whole.
        (1000 / 245, PaceForm(True, True, False, False)),
        # 105 s/100 m as a speed: 100 / 105 = 0.952381 m/s. Back: 1000 / 0.952381 =
        # 1050.0, whole; 100 / 0.952381 = 105.0, whole; x 60 = 57.14, not whole.
        (100 / 105, PaceForm(True, True, True, False)),
        # 4.5 min/km: 1000 / 4.5 = 222.22, no; 100 / 4.5 = 22.22, no; 4.5 x 60 = 270, yes.
        (4.5, PaceForm(True, False, False, True)),
        # 4.1 min/km: 243.90, no; 24.39, no; 4.1 x 60 = 246 (245.99999999999997), yes.
        (4.1, PaceForm(True, False, False, True)),
        # 270 s/km: not below 30; 1000 / 270 = 3.70, no; 100 / 270 = 0.37, no;
        # 270 x 60 = 16200, yes.
        (270, PaceForm(False, False, False, True)),
        # 30 itself is not below 30; 1000 / 30 = 33.33, no; 100 / 30 = 3.33, no; 1800, yes.
        (30, PaceForm(False, False, False, True)),
        # Within 0.01 counts, outside it does not. 3.9997: 1000 / it = 250.019, no;
        # 100 / it = 25.0019, yes; x 60 = 239.982, no.
        (3.9997, PaceForm(True, False, True, False)),
        # 3.99985: 1000 / it = 250.0094, yes; 100 / it = 25.0009, yes; x 60 = 239.991, yes.
        (3.99985, PaceForm(True, True, True, True)),
    ],
)
def test_the_form_of_a_threshold_pace(value: float, expected: PaceForm) -> None:
    assert pace_form(value) == expected


@pytest.mark.parametrize("value", [0, -4.1, math.nan, math.inf])
def test_a_threshold_pace_that_is_not_a_positive_number_has_no_form(value: float) -> None:
    assert pace_form(value) is None


def test_check_counts_a_stub_that_carries_a_type_as_without_data(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([])
    server.reply([payloads.GARMIN_STUB, payloads.STRAVA_STUB])
    server.reply([])
    output = io.StringIO()

    run_check(client, today=TODAY, out=output)

    lines = output.getvalue().splitlines()
    assert lines[2:5] == [
        "Activities since 2026-11-08: 2, of which 2 without data",
        "  sources: GARMIN_CONNECT 1, STRAVA 1",
        "Streams: no activity with data to ask about",
    ]


def test_check_without_any_activity_skips_the_streams(
    client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([])
    server.reply([payloads.STRAVA_STUB])
    server.reply([])
    output = io.StringIO()

    run_check(client, today=TODAY, out=output)

    assert output.getvalue().splitlines() == [
        "Athlete: found, time zone America/Sao_Paulo",
        "Sport settings: 0 groups",
        "Activities since 2026-11-08: 1, of which 1 without data",
        "  sources: STRAVA 1",
        "Streams: no activity with data to ask about",
        "Wellness since 2026-11-08: 0 days; resting HR on 0, HRV on 0, sleep on 0",
        "Rate limit: not reported",
    ]
