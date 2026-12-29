"""The check of Intervals.icu's rating, `app.ingestion.rating_check`, against the stand-in.

Every record, name, id and key is made up. No test reaches Intervals.icu: the command goes
there by the probe's own way, which every test of this file refuses.
"""

import io
import logging
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest

from app.ingestion import rating_check
from app.ingestion.intervals import IntervalsClient
from app.ingestion.rating_check import (
    IN_RANGE,
    NOT_A_NUMBER,
    NOT_WHOLE,
    OUT_OF_RANGE,
    ZERO,
    Counts,
    Group,
    class_of,
    count,
    report,
)
from app.ingestion.schemas import Activity
from app.publishing import probe
from tests.ingestion.fake import FakeIntervals

# Midnight has passed in Lisbon, an hour ahead of UTC in May, and not in UTC.
NOW = datetime(2026, 5, 19, 23, 30, tzinfo=UTC)
KEY = "made-up-rating-check-key-4b8d"
ATHLETE = {"id": "i555444", "name": "Invented Athlete", "timezone": "Europe/Lisbon"}
STUB = {
    "id": "i111222",
    "start_date_local": "2026-05-09T10:00:00",
    "source": "STRAVA",
    "icu_rpe": 7,
    "feel": 2,
    "odd_effort": 3,
}
CUT = {"error": "Invented text about resting HR 47"}


@pytest.fixture(autouse=True)
def _nothing_reaches_the_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """The refusal of `tests/publishing/conftest.py`, which holds that package alone."""

    def refuse(api_key: str, allow_writes: bool) -> IntervalsClient:
        pytest.fail("a test of the rating's check tried to connect to the real Intervals.icu")

    monkeypatch.setattr(probe, "connect_to_intervals", refuse)


def payload(**said: Any) -> dict[str, Any]:
    return {
        "id": "i987654",
        "name": "Invented ride to Nowhere",
        "type": "Ride",
        "start_date_local": "2026-05-10T07:30:00",
        "moving_time": 1799,
        "source": "GARMIN_CONNECT",
        **said,
    }


def counts_of(*listed: dict[str, Any], newest_from: date | None = None) -> Counts:
    return count([Activity.model_validate(one) for one in listed], newest_from=newest_from)


def group(records: int, icu_rpe: int, feel: int) -> Group:
    return Group(records, {"icu_rpe": icu_rpe, "feel": feel})


# --- the counting -------------------------------------------------------------------------------


def test_records_that_carry_neither_field() -> None:
    counts = counts_of(payload(), payload(type="Run"))

    assert (counts.read, counts.without_data) == (2, 0)
    assert counts.named == {"icu_rpe": 0, "feel": 0}
    assert counts.every == group(2, 0, 0)
    assert counts.both == 0
    assert counts.keys == {}
    lines = report(counts)
    assert "Values of icu_rpe: none" in lines
    assert "Values of feel: none" in lines


def test_a_key_that_is_null_is_named_and_not_carried() -> None:
    counts = counts_of(payload(icu_rpe=None, feel=None), payload(icu_rpe=None))

    assert counts.named == {"icu_rpe": 2, "feel": 1}
    assert counts.every == group(2, 0, 0)
    assert counts.keys == {"feel": 0, "icu_rpe": 0}


def test_both_counts_a_record_that_carries_the_two() -> None:
    counts = counts_of(payload(icu_rpe=7, feel=2), payload(icu_rpe=7, feel=None), payload(feel=2))

    assert counts.named == {"icu_rpe": 2, "feel": 3}
    assert counts.every == group(3, 2, 2)
    assert counts.both == 1


@pytest.mark.parametrize(
    ("value", "rpe", "feel"),
    [
        (1, IN_RANGE, IN_RANGE),
        (5, IN_RANGE, IN_RANGE),
        (6, IN_RANGE, OUT_OF_RANGE),
        (10, IN_RANGE, OUT_OF_RANGE),
        (11, OUT_OF_RANGE, OUT_OF_RANGE),
        (-1, OUT_OF_RANGE, OUT_OF_RANGE),
        (4.0, IN_RANGE, IN_RANGE),
        (0, ZERO, ZERO),
        (0.0, ZERO, ZERO),
        (3.5, NOT_WHOLE, NOT_WHOLE),
        (float("inf"), NOT_WHOLE, NOT_WHOLE),
        ("7", NOT_A_NUMBER, NOT_A_NUMBER),
        (True, NOT_A_NUMBER, NOT_A_NUMBER),
        (False, NOT_A_NUMBER, NOT_A_NUMBER),
        ([3], NOT_A_NUMBER, NOT_A_NUMBER),
        ({"value": 3}, NOT_A_NUMBER, NOT_A_NUMBER),
    ],
)
def test_the_class_of_a_value(value: object, rpe: str, feel: str) -> None:
    assert class_of(value, "icu_rpe") == rpe
    assert class_of(value, "feel") == feel


def test_every_value_is_counted_in_one_class() -> None:
    values = (7, 7.0, 6.5, "hard", True, 0, 11, 6, [3], None)
    counts = counts_of(*(payload(icu_rpe=value, feel=value) for value in values))

    # 7, 7.0 and 6; 0; 11; 6.5; the text, the boolean and the list. The null is no value.
    assert counts.values["icu_rpe"].classes == {
        IN_RANGE: 3,
        ZERO: 1,
        OUT_OF_RANGE: 1,
        NOT_WHOLE: 1,
        NOT_A_NUMBER: 3,
    }
    # 7, 7.0, 11 and 6 are all over 5.
    assert counts.values["feel"].classes == {
        IN_RANGE: 0,
        ZERO: 1,
        OUT_OF_RANGE: 4,
        NOT_WHOLE: 1,
        NOT_A_NUMBER: 3,
    }
    # Nine values, 7 and 7.0 being one.
    assert counts.values["icu_rpe"].carried == 9
    assert counts.values["icu_rpe"].different == 8


def test_one_value_everywhere_is_told_from_several() -> None:
    lines = report(counts_of(payload(icu_rpe=5, feel=3), payload(icu_rpe=5.0, feel=4)))

    at = lines.index("Values of icu_rpe: 2")
    assert lines[at + 6 : at + 9] == [
        "  every value a whole number in range: yes",
        "  all one and the same value: yes",
        "  different values: 1",
    ]
    at = lines.index("Values of feel: 2")
    assert lines[at + 6 : at + 9] == [
        "  every value a whole number in range: yes",
        "  all one and the same value: no",
        "  different values: 2",
    ]


def test_one_and_true_are_two_values() -> None:
    assert counts_of(payload(feel=1), payload(feel=True)).values["feel"].different == 2


def test_a_single_value_is_not_said_to_be_the_same_everywhere() -> None:
    lines = report(counts_of(payload(icu_rpe=11)))

    assert "  every value a whole number in range: no" in lines
    assert not [line for line in lines if "same value" in line or "different" in line]


def test_the_counts_by_service_and_by_sport() -> None:
    counts = counts_of(
        payload(icu_rpe=7, feel=2),
        payload(type="VirtualRide", source="ZWIFT"),
        payload(type="Run", icu_rpe=6),
        payload(type="OpenWaterSwim", feel=1, source=None),
        payload(type="Kayaking", feel=4, source="An odd name"),
        payload(type="Pilates", feel=4, source="Another odd name"),
    )

    assert counts.by_service == {
        "GARMIN_CONNECT": group(2, 2, 1),
        "ZWIFT": group(1, 0, 0),
        "none": group(1, 0, 1),
        "not a plain name": group(2, 0, 2),
    }
    assert counts.by_sport == {
        "bike": group(2, 1, 1),
        "run": group(1, 1, 0),
        "swim": group(1, 0, 1),
        "other": group(2, 0, 2),
    }


def test_the_newest_days_are_counted_alone_from_their_first_day_on() -> None:
    listed = (
        payload(start_date_local="2026-04-20T00:00:00", icu_rpe=7),
        payload(start_date_local="2026-04-19T23:59:59", icu_rpe=7, feel=2),
        payload(start_date_local="2026-05-20T06:00:00"),
    )

    assert counts_of(*listed, newest_from=date(2026, 4, 20)).newest == group(2, 1, 0)
    assert counts_of(*listed).newest is None


def test_a_record_without_data_is_counted_once_and_left_out_of_the_rest() -> None:
    counts = counts_of(STUB, payload(feel=3), newest_from=date(2026, 4, 20))

    assert (counts.read, counts.without_data) == (2, 1)
    assert counts.named == {"icu_rpe": 0, "feel": 1}
    assert counts.every == counts.newest == group(1, 0, 1)
    assert list(counts.by_service) == ["GARMIN_CONNECT"]
    assert counts.values["icu_rpe"].carried == 0
    assert counts.keys == {"feel": 1}


def test_a_rating_under_another_name_is_found() -> None:
    counts = counts_of(
        payload(perceivedExertion=6, session_RPE=None, Effort=2),
        payload(perceivedExertion=5, **{"feel of Nowhere": 3, "how-i-feel": 2}),
        payload(**{"feel of Nowhere": None}),
    )

    assert counts.keys == {"Effort": 1, "perceivedExertion": 2, "session_RPE": 0}
    assert (counts.other_names, counts.under_other_names) == (2, 1)
    lines = report(counts)
    assert lines[-1] == "  other names, not printed: 2, with a value on 1"
    assert "Nowhere" not in "\n".join(lines)


# --- the command --------------------------------------------------------------------------------


class Check:
    """The command with everything given to it, against the stand-in."""

    def __init__(self, server: FakeIntervals, client: IntervalsClient) -> None:
        self.server = server
        self.client = client
        self.connected: list[tuple[str, bool]] = []

    def _connect(self, api_key: str, allow: bool) -> IntervalsClient:
        self.connected.append((api_key, allow))
        return self.client

    def run(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        code = rating_check.main(list(argv), connect=self._connect, clock=lambda: NOW, out=out)
        return code, out.getvalue()


@pytest.fixture
def check(server: FakeIntervals, client: IntervalsClient, monkeypatch: pytest.MonkeyPatch) -> Check:
    monkeypatch.setenv("INTERVALS_API_KEY", KEY)
    return Check(server, client)


EXPECTED = """\
The rating of a workout at Intervals.icu, the last 90 days: counts only
Activities read: 4, of which records without data: 1
Of the records with data, how many name each field, with a value or without:
  icu_rpe: 3
  feel: 2
How many carry a value:
  every record: icu_rpe on 2, feel on 2, of 3
  both fields on one record: 1
  the newest 30 days: icu_rpe on 1, feel on 1, of 2
By the service the record came from:
  GARMIN_CONNECT: icu_rpe on 2, feel on 1, of 2
  none: icu_rpe on 0, feel on 1, of 1
By sport:
  bike: icu_rpe on 1, feel on 1, of 1
  run: icu_rpe on 1, feel on 0, of 1
  swim: icu_rpe on 0, feel on 1, of 1
  other: icu_rpe on 0, feel on 0, of 0
Values of icu_rpe: 2
  whole and in range: 1
  zero: 0
  whole, out of range otherwise: 0
  a number that is not whole: 1
  not a number: 0
  every value a whole number in range: no
  all one and the same value: no
  different values: 2
Values of feel: 2
  whole and in range: 2
  zero: 0
  whole, out of range otherwise: 0
  a number that is not whole: 0
  not a number: 0
  every value a whole number in range: yes
  all one and the same value: yes
  different values: 1
Fields whose name holds rpe, feel, exertion, effort, and the records with a value under each:
  feel: 2
  icu_rpe: 2
  other names, not printed: 0, with a value on 0
"""


def test_a_run_says_what_the_records_carry(check: Check, server: FakeIntervals) -> None:
    server.reply(ATHLETE)
    server.reply(
        [
            payload(type="Swim", source=None, icu_rpe=None, feel=2),
            payload(type="Run", icu_rpe=7),
            STUB,
            payload(start_date_local="2026-03-01T07:30:00", icu_rpe=6.5, feel=2),
        ]
    )

    assert check.run() == (0, EXPECTED)


def test_it_makes_two_reads_from_the_athletes_day_with_a_client_that_cannot_write(
    check: Check, server: FakeIntervals
) -> None:
    server.reply(ATHLETE)
    server.reply([])

    code, _ = check.run()

    assert code == 0
    assert [(r.method, r.url.path) for r in server.requests] == [
        ("GET", "/api/v1/athlete/0"),
        ("GET", "/api/v1/athlete/0/activities"),
    ]
    # In Lisbon it is 20 May already. 90 days back: 20 to 30 April, 30 to 31 March, 31 to
    # 28 February and 9 more is 19 February.
    assert dict(server.last_request.url.params) == {"oldest": "2026-02-19", "newest": "2026-05-20"}
    assert check.connected == [(KEY, False)]
    assert not check.client.writes_allowed


@pytest.mark.parametrize(("days", "oldest", "alone"), [(30, 20, False), (31, 19, True)])
def test_the_days_may_be_said(
    check: Check, server: FakeIntervals, days: int, oldest: int, alone: bool
) -> None:
    server.reply(ATHLETE)
    server.reply([payload()])

    code, out = check.run("--days", str(days))

    assert code == 0
    assert f"the last {days} days" in out.splitlines()[0]
    assert server.last_request.url.params["oldest"] == f"2026-04-{oldest}"
    assert ("the newest 30 days" in out) is alone


def test_ten_years_may_be_asked(check: Check, server: FakeIntervals) -> None:
    server.reply(ATHLETE)
    server.reply([])

    code, _ = check.run("--days", "3650")

    assert code == 0
    # Ten years of 365 days before 2026-05-20, with 29 February of 2020 and of 2024 in them.
    assert server.last_request.url.params["oldest"] == "2016-05-22"


@pytest.mark.parametrize("days", ["0", "-3", "7.5", "a week", "", "3651", "9" * 40])
def test_days_that_cannot_be_are_refused_before_anything_is_asked(
    check: Check, capsys: pytest.CaptureFixture[str], days: str
) -> None:
    assert check.run("--days", days) == (2, "")
    assert "must be a whole number of days, 1 to 3650" in capsys.readouterr().err
    assert check.connected == []
    assert check.server.requests == []


def test_without_a_key_nothing_is_asked(check: Check, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INTERVALS_API_KEY")

    assert check.run() == (2, f"{probe.NO_KEY}\n")
    assert check.connected == []
    assert check.server.requests == []


def test_the_key_is_read_from_the_file_named(
    check: Check, server: FakeIntervals, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("INTERVALS_API_KEY")
    named = tmp_path / "keys"
    named.write_text(f"DATABASE_URL=not-a-url\nINTERVALS_API_KEY={KEY}\n")
    server.reply(ATHLETE)
    server.reply([])

    code, _ = check.run("--env-file", str(named))

    assert (code, check.connected) == (0, [(KEY, False)])


@pytest.mark.parametrize(("before", "what"), [(0, "the athlete"), (1, "the list of activities")])
def test_a_read_that_fails_is_said_by_its_kind_and_status(
    check: Check, server: FakeIntervals, before: int, what: str
) -> None:
    if before:
        server.reply(ATHLETE)
    server.reply(CUT, status=503)

    assert check.run() == (1, f"Could not read {what}: IntervalsUnavailable HTTP 503\n")


def test_one_record_that_cannot_be_read_ends_it_with_no_count(
    check: Check, server: FakeIntervals
) -> None:
    server.reply(ATHLETE)
    server.reply([payload(icu_rpe=7), payload(moving_time="Invented words")])

    assert check.run() == (
        1,
        "Could not read the list of activities: IntervalsUnexpectedResponse\n",
    )


def test_no_answer_is_said_by_its_kind_alone(check: Check, server: FakeIntervals) -> None:
    server.reply(ATHLETE)
    server.fail_with(httpx2.ConnectError("Invented text of the network"))

    assert check.run() == (1, "Could not read the list of activities: IntervalsUnavailable\n")


@pytest.mark.parametrize("zone", [None, "Nowhere/Invented"])
def test_without_a_time_zone_it_says_so(
    check: Check, server: FakeIntervals, zone: str | None
) -> None:
    server.reply({**ATHLETE, "timezone": zone})

    assert check.run() == (1, f"{probe.NO_ZONE}\n")
    assert len(server.requests) == 1


# --- what it never does -------------------------------------------------------------------------


def test_it_prints_nothing_personal(
    check: Check, server: FakeIntervals, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    server.reply(ATHLETE)
    server.reply(
        [
            payload(icu_rpe=6.5, feel="Invented words", device_name="Invented watch"),
            payload(icu_rpe="Nowhere near", feel=[8643], distance=14400.0),
            payload(source="Invented service", **{"effort to Nowhere": 8642}),
            STUB,
        ]
    )

    code, out = check.run()

    assert code == 0
    # The library of the requests names each address it asks, at INFO, as for every command of
    # ours; nothing of ours is logged, and a run of the command shows no log.
    logged = "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith("http"))
    said = out + logged
    for private in (
        *(KEY, "Invented", "Nowhere", "words", "watch", "Lisbon"),
        *("i555444", "987654", "i111222", "/athlete", "/activity"),
        *("2026", "05-10", "07:30", "1799", "14400"),
        *("6.5", "8642", "8643"),
    ):
        assert private not in said, private


def test_it_opens_no_database_and_builds_no_settings() -> None:
    source = Path(rating_check.__file__).read_text()

    for name in (
        *("app.db", "get_session", "create_engine", "Session", "DATABASE_URL"),
        *("get_settings", "Settings(", "app.settings"),
    ):
        assert name not in source, name


def test_the_help_names_the_way_it_is_run(capsys: pytest.CaptureFixture[str]) -> None:
    assert rating_check.main(["--help"]) == 0
    assert "python -m app.ingestion.rating_check" in capsys.readouterr().out
