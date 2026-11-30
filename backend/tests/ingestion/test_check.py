import io
import re
from datetime import date

from app.ingestion.check import run_check
from app.ingestion.intervals import IntervalsClient
from tests.ingestion import payloads
from tests.ingestion.conftest import FakeIntervals

TODAY = date(2026, 11, 22)
LIMITS = {"X-RateLimit-Limit": "2500,5000", "X-RateLimit-Remaining": "2493,4871"}


def run(client: IntervalsClient, server: FakeIntervals) -> str:
    server.reply(payloads.ATHLETE)
    server.reply(payloads.SPORT_SETTINGS)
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
        "Sport settings: 2 groups",
        "  Ride, VirtualRide: FTP set, LTHR set, threshold pace not set",
        "  Run: FTP not set, LTHR set, threshold pace set",
        "Activities since 2026-11-08: 3, of which 1 without data (Strava import)",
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
        "Activities since 2026-11-08: 1, of which 1 without data (Strava import)",
        "  sources: STRAVA 1",
        "Streams: no activity with data to ask about",
        "Wellness since 2026-11-08: 0 days; resting HR on 0, HRV on 0, sleep on 0",
        "Rate limit: not reported",
    ]
