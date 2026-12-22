"""The command that backfills a development database (spec 7.2)."""

import io
import re
from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.db.models import Activity, ActivityStream, DailyLoad
from app.ingestion.backfill import backfill_to_the_end, main
from app.ingestion.intervals import IntervalsClient
from app.ingestion.sync import run_backfill
from tests.accounts import whose
from tests.conftest import make_settings
from tests.ingestion import payloads
from tests.ingestion.fake import FakeIntervals

pytestmark = pytest.mark.db

NOW = datetime(2026, 11, 22, 15, 0, tzinfo=UTC)


def serve_the_history(server: FakeIntervals) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.OUTDOOR_RIDE, payloads.TRAINER_RIDE, payloads.STRAVA_STUB])
    server.reply([payloads.WELLNESS_DAY, payloads.WELLNESS_EMPTY_DAY])


def run(
    engine: Engine, client: IntervalsClient, *, months: int = 24, batch_activities: int = 50
) -> list[str]:
    output = io.StringIO()
    backfill_to_the_end(
        engine,
        client,
        clock=lambda: NOW,
        out=output,
        months=months,
        batch_activities=batch_activities,
    )
    return output.getvalue().splitlines()


def test_the_command_brings_in_the_history_then_streams_until_none_is_waiting(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve_the_history(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    # One activity per batch, to see it go round more than once.
    lines = run(engine, client, batch_activities=1)

    assert lines == [
        "Last 24 months: 2 activities new, 0 changed, 0 unchanged, 0 marked deleted; "
        "1 without data, 0 of them from Garmin Connect",
        "Wellness: 2 days new, 0 changed, 0 unchanged",
        "Copies of another activity, set aside: 0",
        "Streams: 1 activities read, 0 refused, 1 waiting",
        "Streams: 1 activities read, 0 refused, 0 waiting",
        "Laps: 0 pool swims read, 0 refused, 0 waiting",
        "Numbers: 2 activities computed, 0 waiting",
        # Five samples are too few for a normalized power, so no load of ours.
        "Loads: 0 activities written",
        # The 21st and the 22nd, for all sports together and for the bike.
        "Daily load: 2 days, 4 rows written",
    ]
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Activity)) == 2
        assert session.scalar(select(func.count(ActivityStream.activity_id.distinct()))) == 2


def test_the_command_run_again_changes_nothing_and_fetches_nothing(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve_the_history(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(payloads.TRAINER_RIDE_STREAMS)
    run(engine, client)
    server.requests.clear()

    serve_the_history(server)
    lines = run(engine, client)

    assert lines == [
        "Last 24 months: 0 activities new, 0 changed, 2 unchanged, 0 marked deleted; "
        "1 without data, 0 of them from Garmin Connect",
        "Wellness: 0 days new, 0 changed, 2 unchanged",
        "Copies of another activity, set aside: 0",
        "Streams: 0 activities read, 0 refused, 0 waiting",
        "Laps: 0 pool swims read, 0 refused, 0 waiting",
        "Numbers: 0 activities computed, 0 waiting",
        "Loads: 0 activities written",
        "Daily load: 2 days, 0 rows written",
    ]
    assert len(server.requests) == 3  # the profile and the two lists


def test_the_command_says_how_many_empty_records_came_from_garmin(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.GARMIN_STUB, payloads.STRAVA_STUB])
    server.reply([])

    lines = run(engine, client)

    assert lines[0] == (
        "Last 24 months: 0 activities new, 0 changed, 0 unchanged, 0 marked deleted; "
        "2 without data, 1 of them from Garmin Connect"
    )


def test_the_command_says_how_many_copies_are_set_aside(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.TRAINER_RIDE, payloads.WATCH_COPY_OF_TRAINER_RIDE])
    server.reply([])
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    lines = run(engine, client)

    assert lines[2] == "Copies of another activity, set aside: 1"
    assert lines[-5:] == [
        "Streams: 2 activities read, 0 refused, 0 waiting",
        "Laps: 0 pool swims read, 0 refused, 0 waiting",
        "Numbers: 2 activities computed, 0 waiting",
        "Loads: 0 activities written",
        # The copy does not count, so the series holds the one ride.
        "Daily load: 2 days, 4 rows written",
    ]


def test_the_command_works_out_the_loads_before_the_daily_series(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    server.reply(payloads.ATHLETE)
    server.reply([payloads.TRAINER_RIDE])
    server.reply([])
    # A minute at 200 W, for a ride with an hour of moving time and an FTP of
    # 250: 1 h x (200 / 250)^2 x 100 = 64.
    server.reply(
        [{"type": "time", "data": list(range(60))}, {"type": "watts", "data": [200.0] * 60}]
    )

    lines = run(engine, client)

    assert lines[-3:] == [
        "Numbers: 1 activities computed, 0 waiting",
        "Loads: 1 activities written",
        "Daily load: 2 days, 4 rows written",
    ]
    with Session(engine) as session:
        ride = session.scalars(select(Activity)).one()
        assert ride.load == pytest.approx(64.0)
        assert (ride.load_ftp, ride.load_ftp_source) == (250, "intervals")
        bike = session.scalars(
            select(DailyLoad).where(
                DailyLoad.sport == "bike", DailyLoad.local_date == date(2026, 11, 21)
            )
        ).one()
        assert bike.load == pytest.approx(64.0)


def test_the_command_takes_the_number_of_months(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    serve_the_history(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    lines = run(engine, client, months=6)

    assert lines[0].startswith("Last 6 months: ")
    assert server.requests[1].url.params["oldest"] == "2026-05-22"


def test_the_command_prints_no_names_and_no_measurements(
    engine: Engine, client: IntervalsClient, server: FakeIntervals
) -> None:
    # Like the connection check, its output is meant to be safe to paste.
    serve_the_history(server)
    server.reply(payloads.OUTDOOR_RIDE_STREAMS)
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    output = "\n".join(run(engine, client))

    for private in ("Test Athlete", "i0001", "i100001", "Morning trainer ride", "Long ride"):
        assert private not in output
    for measurement in ("182", "195", "141", "47", "68.5", "27000", "31250"):
        assert not re.search(rf"\b{re.escape(measurement)}\b", output), measurement


def rides_in_march(count: int) -> list[dict[str, Any]]:
    return [
        {
            **payloads.TRAINER_RIDE,
            "id": f"i2{number:05d}",
            "start_date_local": f"2026-03-{number + 1:02d}T07:00:00",
            "start_date": f"2026-03-{number + 1:02d}T10:00:00Z",
        }
        for number in range(count)
    ]


def eleven_of_twelve_gone(
    engine: Engine, client: IntervalsClient, server: FakeIntervals, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Twelve rides stored, and a reply that holds only the first; `main` talks to the fake."""
    history = rides_in_march(12)
    server.reply(payloads.ATHLETE)
    server.reply(history)
    server.reply([])
    run_backfill(engine, client, whose(engine), now=NOW)
    server.reply(payloads.ATHLETE)
    server.reply(history[:1])
    server.reply([])
    monkeypatch.setattr(IntervalsClient, "from_settings", lambda _settings: client)


def live_activities(engine: Engine) -> int:
    with Session(engine) as session:
        return (
            session.scalar(
                select(func.count()).select_from(Activity).where(Activity.deleted_at.is_(None))
            )
            or 0
        )


def test_the_command_marks_as_deleted_as_many_as_it_was_told_to_accept(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    migrated_database: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    eleven_of_twelve_gone(engine, client, server, monkeypatch)
    server.reply(payloads.TRAINER_RIDE_STREAMS)

    exit_code = main(
        ["--accept-deletions", "11"], settings=make_settings(database_url=migrated_database)
    )

    assert exit_code == 0
    assert capsys.readouterr().out.splitlines()[1] == (
        "Last 24 months: 0 activities new, 0 changed, 1 unchanged, 11 marked deleted; "
        "0 without data, 0 of them from Garmin Connect"
    )
    assert live_activities(engine) == 1


def test_the_command_told_nothing_marks_nothing_and_says_how_to_go_on(
    engine: Engine,
    client: IntervalsClient,
    server: FakeIntervals,
    migrated_database: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    eleven_of_twelve_gone(engine, client, server, monkeypatch)

    exit_code = main([], settings=make_settings(database_url=migrated_database))

    assert exit_code == 1
    assert live_activities(engine) == 12
    printed = capsys.readouterr()
    # Counts only: no name, no day, no measurement.
    assert printed.err.splitlines() == [
        "Backfill stopped: 11 of 12 stored activities are missing from the reply. "
        "Nothing was changed. If they really are gone, run it again with "
        "--accept-deletions 11."
    ]


@pytest.mark.parametrize("accepted", ["-1", "all"])
def test_the_command_refuses_a_number_of_deletions_that_makes_no_sense(
    accepted: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(["--accept-deletions", accepted])

    assert stopped.value.code == 2
    assert "--accept-deletions" in capsys.readouterr().err


def test_the_command_says_which_database_it_works_on_before_anything_else(
    migrated_database: str, capsys: pytest.CaptureFixture[str]
) -> None:
    # No API key, so it stops right after saying where it would have written.
    settings = make_settings(database_url=migrated_database, intervals_api_key=None)

    exit_code = main([], settings=settings)

    printed = capsys.readouterr()
    url = make_url(migrated_database)
    assert printed.out.splitlines()[0] == f"Database: {url.database} on {url.host}"
    assert "coach:coach" not in printed.out + printed.err
    assert exit_code == 1
    assert "INTERVALS_API_KEY is not set" in printed.err
