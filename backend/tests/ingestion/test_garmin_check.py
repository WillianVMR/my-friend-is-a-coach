"""The check of Garmin's data, `app.ingestion.garmin_check`, against stand-ins on both sides.

Every answer is made up. No test reaches Garmin, Intervals.icu or the keychain: the ways there
are refused in every test (`tests/conftest.py`).
"""

import io
import json
import logging
import re
import zipfile
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from app.ingestion import garmin_check, reading
from app.ingestion.garmin import Answer, GarminReads
from app.ingestion.garmin_check import open_garmin as open_the_stand_in
from app.ingestion.intervals import IntervalsClient
from tests.ingestion import both_sides, fit_files
from tests.ingestion.fake import FakeIntervals
from tests.ingestion.garmin_payloads import heart_rate, hrv, jwt, listed, night, summaries

# Midnight has passed in Lisbon, an hour ahead of UTC in May, and not in UTC.
NOW = datetime(2026, 5, 19, 23, 30, tzinfo=UTC)
TODAY = date(2026, 5, 20)
# The first of the 40 days asked about, today being the last.
FIRST = date(2026, 4, 11)
DAYS = 40

INTERVALS_KEY = "made-up-intervals-key-51"
GARMIN_KEY = "made-up-garmin-key-52"
TOKEN = jwt({"exp": 4_000_000_000, "sub": "made-up-subject"})
ATHLETE = {"id": "i555444", "name": "Invented Athlete", "timezone": "Europe/Lisbon"}

LIST = "/activitylist-service/activities/search/activities"
FILE = "/download-service/files/activity/"
SLEEP = "/sleep-service/sleep/dailySleepSummariesByDate"
HRV = "/hrv-service/hrv/daily/"
SUMMARIES = "/usersummary-service/v2/dailysummaries"
ONE_DAY = "/wellness-service/wellness/dailyHeartRate"


def zipped(*files: tuple[str, bytes]) -> bytes:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:
        for name, data in files:
            archive.writestr(name, data)
    return packed.getvalue()


def fit_zip(data: bytes) -> bytes:
    return zipped(("900777_ACTIVITY.fit", data))


class FakeGarmin:
    """Answers each address with what it holds, and keeps the requests."""

    def __init__(self) -> None:
        self.token = httpx2.Response(200, text=TOKEN)
        self.workouts: list[dict[str, Any]] = []
        self.files: dict[int, bytes | int] = {}
        self.nights: list[dict[str, Any]] = []
        self.hrv: dict[date, tuple[int, int, int]] = {}
        self.summed: dict[date, int | None] = {}
        self.resting: dict[date, int] = {}
        # A reply in place of the one held, by how the address begins.
        self.instead: dict[str, Callable[[], httpx2.Response]] = {}
        self.sent: list[httpx2.Request] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.sent.append(request)
        path, params = request.url.path, request.url.params
        if request.method == "POST":
            return self.token
        for begins, reply in self.instead.items():
            if path.startswith(begins):
                return reply()
        if path == LIST:
            at = int(params["start"])
            return httpx2.Response(200, json=self.workouts[at : at + 20])
        if path.startswith(FILE):
            held = self.files.get(int(path.removeprefix(FILE)), 404)
            if isinstance(held, int):
                return httpx2.Response(held)
            return httpx2.Response(200, content=held)
        if path == ONE_DAY:
            day = date.fromisoformat(params["date"])
            return httpx2.Response(200, json=heart_rate(day, self.resting.get(day)))
        if path.startswith(HRV):
            first, last = path.removeprefix(HRV).split("/")
            return httpx2.Response(200, json=hrv(values=_between(self.hrv, first, last)))
        first, last = params["startDate"], params["endDate"]
        if path == SLEEP:
            nights = [one for one in self.nights if first <= one["calendarDate"] <= last]
            return httpx2.Response(200, json=nights)
        assert path == SUMMARIES
        return httpx2.Response(200, json=summaries(_between(self.summed, first, last)))

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.sent]


def _between[V](values: dict[date, V], first: str, last: str) -> dict[date, V]:
    return {day: value for day, value in values.items() if first <= day.isoformat() <= last}


class Outcome:
    def __init__(self, code: int, out: str, err: str) -> None:
        self.code = code
        self.out = out
        self.err = err
        self.lines = [line.strip() for line in out.splitlines()]

    def after(self, label: str) -> str:
        (found,) = [line for line in self.lines if line.startswith(f"{label}: ")]
        return found.removeprefix(f"{label}: ")

    def days(self, label: str) -> str:
        """What a candidate counts, without the days moved."""
        return self.after(label).split(";")[0]


class Check:
    """The command with everything given to it."""

    def __init__(self, server: FakeIntervals, client: IntervalsClient) -> None:
        self.server = server
        self.garmin = FakeGarmin()
        self.client = client
        self.activities: list[dict[str, Any]] = []
        self.wellness: list[dict[str, Any]] = []
        # How many times Garmin was opened.
        self.opened = 0

    def open_garmin(self, key: SecretStr) -> tuple[Answer, GarminReads | None]:
        self.opened += 1
        transport = httpx2.MockTransport(self.garmin.handle)
        return open_the_stand_in(key, transport=transport, wait=lambda _: None)

    def intervals_answers(self, *, wellness: bool) -> None:
        self.server.reply(ATHLETE)
        self.server.reply(self.activities)
        if wellness:
            self.server.reply(self.wellness)

    def run(self, *argv: str, answers: bool = True) -> Outcome:
        if answers:
            # Before the replies of the files, which the test may have queued.
            files, self.server._replies = self.server._replies, []
            self.intervals_answers(wellness="--unpaired" not in argv)
            self.server._replies += files
        out, err = io.StringIO(), io.StringIO()
        code = garmin_check.main(
            ["--days", str(DAYS), *argv],
            connect=lambda _: self.client,
            read_key=lambda: SecretStr(GARMIN_KEY),
            open_reads=self.open_garmin,
            clock=lambda: NOW,
            out=out,
            err=err,
        )
        return Outcome(code, out.getvalue(), err.getvalue())


@pytest.fixture
def check(server: FakeIntervals, client: IntervalsClient, monkeypatch: pytest.MonkeyPatch) -> Check:
    monkeypatch.setenv("INTERVALS_API_KEY", INTERVALS_KEY)
    return Check(server, client)


# --- the invented history -----------------------------------------------------------------------


def at(day: int) -> datetime:
    return datetime(2026, 5, day, 6, 30, tzinfo=UTC)


def workout(garmin_id: int, day: int, type_key: str = "road_biking", **says: Any) -> dict[str, Any]:
    values = {
        "activityId": garmin_id,
        "beginTimestamp": int(at(day).timestamp() * 1000),
        "startTimeGMT": f"{at(day):%Y-%m-%d %H:%M:%S}",
        "elapsedDuration": 1800.0,
        "activityType": {"typeId": 1, "typeKey": type_key},
    }
    return listed(1, **(values | says))


def activity(number: int, day: int, source: str = "GARMIN_CONNECT", **says: Any) -> dict[str, Any]:
    values = {
        "id": f"i9876{number}",
        "name": "Invented ride to Nowhere",
        "start_date": f"{at(day):%Y-%m-%dT%H:%M:%SZ}",
        "type": "Ride",
        "elapsed_time": 1800,
        "source": source,
    }
    return values | says


def day_of(number: int) -> date:
    return FIRST + timedelta(days=number)


def by_three(number: int, first: int, step: int) -> int:
    """A value that is never the day before's nor the day after's."""
    return first + step * (number % 3)


def fill(check: Check) -> None:
    """Forty days on both sides. The counts in `EXPECTED` are worked out from here by hand."""
    garmin = check.garmin
    garmin.workouts = [
        # Its elapsed time is not known. Its file is a FIT in no ZIP, which our reader takes.
        workout(900010, 17, "lap_swimming", elapsedDuration=None),
        # Both have these two: the file of the first fails, the second has none.
        workout(900009, 16, "running"),
        workout(900008, 15, "running"),
        # A triathlon of two legs listed. Intervals.icu has nothing at that time.
        workout(900005, 14, "multi_sport", isParent=True),
        workout(900006, 14, "open_water_swimming", parentId=900005, elapsedDuration=300.0),
        workout(900007, 14, "road_biking", parentId=900005, elapsedDuration=1200.0),
        # Typed by hand, so its file is not asked for; then one kept as a GPX.
        workout(900004, 13, "yoga", manualActivity=True),
        workout(900003, 12, "running"),
        # Both have these two: other files of the same start, then the very same file.
        workout(900002, 11, "running"),
        workout(900001, 10),
    ]
    garmin.files = {
        900010: fit_files.pool_swim(),
        900009: 500,
        900005: fit_zip(fit_files.triathlon()),
        900003: zipped(("900003.GPX", b"<gpx>Invented</gpx>")),
        900002: fit_zip(both_sides.run().file),
        900001: fit_zip(both_sides.ride().file),
    }
    check.activities = [
        activity(1, 10),
        activity(2, 11),
        activity(3, 15),
        activity(4, 16, "STRAVA"),
        activity(5, 18, "ZWIFT"),
        {"id": "i98766", "start_date_local": "2026-05-09T10:00:00", "source": "STRAVA"},
    ]
    # The run's, a ride of the same start and length and of another distance; then the ride's.
    check.server.reply(content=both_sides.ride().file)
    check.server.reply(content=zipped(("x.fit", both_sides.ride().file)))

    # Intervals.icu: resting heart rate, sleep and score on the first 35 days, HRV on 29.
    check.wellness = [
        {
            "id": day_of(number).isoformat(),
            "restingHR": by_three(number, 61, 10),
            "sleepSecs": by_three(number, 25600, 1000),
            "sleepScore": by_three(number, 72, 5),
            "hrv": float(by_three(number, 110, 10)) if number < 29 else None,
        }
        for number in range(35)
    ]
    for number in range(DAYS):
        # The one-day call: 5 beats off on the first day, 1 on the second, the same after.
        garmin.resting[day_of(number)] = by_three(number, 61, 10) + {0: 5, 1: 1}.get(number, 0)
        # The summaries, every date a day late.
        garmin.summed[day_of(number)] = by_three(number - 1, 61, 10)
        # The night alone is the 10 minutes of naps short, twice the limit.
        garmin.nights.append(
            night(
                day_of(number),
                sleepTimeSeconds=by_three(number, 25000, 1000),
                sleepScores={
                    "overall": {"value": by_three(number, 72, 5)},
                    "remPercentage": {"value": 97},
                },
            )
        )
    # HRV from the second day to the thirtieth: 28 days both have, two too few.
    garmin.hrv = {
        day_of(number): (value := by_three(number, 110, 10), value + 50, value + 1)
        for number in range(1, 30)
    }


EXPECTED = """\
Garmin's data against Intervals.icu's, the last 40 days: counts only
Garmin's list:
  workouts: 8
  legs of a workout: 2
  workouts typed by hand: 1
  workouts that a leg names: 1
  requests the list took: 2
  workouts by type: lap_swimming 1, multi_sport 1, road_biking 1, running 4, yoga 1
  legs by type: open_water_swimming 1, road_biking 1
Pairs, by the time they share:
  Garmin's workouts with a pair: 4
  Garmin's workouts with none, recorded: 2
  those, by type: multi_sport 1, running 1
  Garmin's workouts with none, typed by hand: 1
  Garmin's workouts with no elapsed time, not compared: 1
  workouts of several sports: every leg with a pair 0, some 0, none 1; paired by their own time 0
  Intervals.icu's activities, by source, with and without a pair: \
GARMIN_CONNECT 3 with and 0 without, STRAVA 1 with and 0 without, ZWIFT 0 with and 1 without
  Intervals.icu's activities with no start or no elapsed time, not compared: 1
Files of the newest 7 recorded workouts:
  asked for: 7
  a ZIP of one FIT: 3
  something else: 2
  something else, by the extensions inside: gpx 1, not_a_zip 1
  no file: 1
  failed, by kind: other 1
  read by our reader: 4
  refused by our reader, by reason: not_one_file 1
  failures of our own, by kind: none
  recordings a file gave: one from 3, two from 0, three or more from 1
Files of the workouts with a pair, against Intervals.icu's original:
  the same bytes: 1
  different: 1
  Intervals.icu has none: 0
  not compared, one of the two being no FIT that unpacks: 0
  not given by Intervals.icu, by kind: none
  of those different, agreeing: start 1 of 1, elapsed time within 2 seconds 1 of 1, \
distance within 1% 0 of 1
Daily values, in days:
  sleep, seconds: both 35, equal 0, within the limit 0, apart 35, only Garmin 5, \
only Intervals.icu 0, meets the limit: no; \
equal with Garmin's date one day earlier 0, one day later 0
  sleep, seconds + nap_seconds: both 35, equal 35, within the limit 0, apart 0, only Garmin 5, \
only Intervals.icu 0, meets the limit: yes; \
equal with Garmin's date one day earlier 0, one day later 0
  sleep score, overall: both 35, equal 35, within the limit 0, apart 0, only Garmin 5, \
only Intervals.icu 0, meets the limit: yes; \
equal with Garmin's date one day earlier 0, one day later 0
  sleep score, remPercentage: both 35, equal 0, within the limit 0, apart 35, only Garmin 5, \
only Intervals.icu 0, meets the limit: no; \
equal with Garmin's date one day earlier 0, one day later 0
  HRV, last_night_avg: both 28, equal 28, within the limit 0, apart 0, only Garmin 1, \
only Intervals.icu 1, meets the limit: no; \
equal with Garmin's date one day earlier 0, one day later 0
  HRV, five_minute_high: both 28, equal 0, within the limit 0, apart 28, only Garmin 1, \
only Intervals.icu 1, meets the limit: no; \
equal with Garmin's date one day earlier 0, one day later 0
  HRV, weekly_avg: both 28, equal 0, within the limit 28, apart 0, only Garmin 1, \
only Intervals.icu 1, meets the limit: no; \
equal with Garmin's date one day earlier 0, one day later 0
  resting heart rate, the summaries: both 35, equal 0, within the limit 0, apart 35, \
only Garmin 5, only Intervals.icu 0, meets the limit: no; \
equal with Garmin's date one day earlier 35, one day later 0
  resting heart rate, the one-day call: both 35, equal 33, within the limit 1, apart 1, \
only Garmin 5, only Intervals.icu 0, meets the limit: yes; \
equal with Garmin's date one day earlier 0, one day later 0
  resting heart rate, the one-day call, days that could not be read, by kind: none
Requests sent to Garmin after the one for the token: 55
A rate limit came: no
Ran through
"""


# --- a whole run --------------------------------------------------------------------------------


def test_a_run_of_the_check_says_what_agrees(check: Check) -> None:
    fill(check)

    outcome = check.run()

    assert outcome.out == EXPECTED
    assert outcome.code == 0
    # 2 of the list, 7 files, 2 pieces each of sleep, HRV and the summaries, and 40 days.
    assert len(check.garmin.sent) == 1 + 2 + 7 + 6 + 40
    # How far it is, apart from the result.
    assert "files 7 of 7" in outcome.err
    assert "days 40 of 40" in outcome.err


def test_a_run_asks_for_one_token_and_the_days_of_the_athlete(check: Check) -> None:
    fill(check)

    check.run()

    assert [request.method for request in check.garmin.sent].count("POST") == 1
    assert check.garmin.sent[0].headers["authorization"] == f"ApiKey {GARMIN_KEY}"
    assert {request.headers["authorization"] for request in check.garmin.sent[1:]} == {
        f"Bearer {TOKEN}"
    }
    period = {"oldest": "2026-04-11", "newest": "2026-05-20"}
    asked = check.server.requests
    assert {request.method for request in asked} == {"GET"}
    assert [request.url.path.removeprefix("/api/v1") for request in asked] == [
        "/athlete/0",
        "/athlete/0/activities",
        "/athlete/0/wellness",
        "/activity/i98762/file",
        "/activity/i98761/file",
    ]
    assert dict(asked[1].url.params) == dict(asked[2].url.params) == period
    first = check.garmin.sent[1].url.params
    assert (first["startDate"], first["endDate"]) == ("2026-04-11", "2026-05-20")


@pytest.mark.parametrize("status", [200, 429, 500])
def test_nothing_personal_is_printed(
    check: Check, status: int, caplog: pytest.LogCaptureFixture
) -> None:
    fill(check)
    if status != 200:
        check.garmin.instead = {HRV: lambda: httpx2.Response(status, text="Invented text 113")}

    with caplog.at_level(logging.DEBUG, logger="app"):
        outcome = check.run()

    for told in (outcome.out, outcome.err, caplog.text):
        # Every id, date, heart rate, HRV, score and length of the history has a number over
        # 40, which the days asked about and the counts, but that of the requests, do not.
        numbers = {int(number) for number in re.findall(r"\d+", told)}
        requests = len(check.garmin.sent) - 1
        assert {number for number in numbers if number > DAYS} <= {status, requests}
        for never in (GARMIN_KEY, INTERVALS_KEY, *TOKEN.split("."), "Invented", "Madeup", "Nobody"):
            assert never not in told


def test_only_the_newest_files_are_asked_for(check: Check) -> None:
    fill(check)

    outcome = check.run("--files", "2")

    assert outcome.after("asked for") == "2"
    assert [path for path in check.garmin.paths if path.startswith(FILE)] == [
        f"{FILE}900010",
        f"{FILE}900009",
    ]


def test_an_empty_history_is_counted_as_one(check: Check) -> None:
    outcome = check.run()

    assert outcome.code == 0
    assert outcome.after("workouts") == "0"
    assert outcome.after("workouts by type") == "none"
    assert outcome.after("legs by type") == "none"
    assert outcome.after("those, by type") == "none"
    assert outcome.after("sleep score") == "Garmin gave none"
    assert outcome.days("HRV, last_night_avg").endswith("meets the limit: no")


# --- the pairs and the files --------------------------------------------------------------------


def test_a_workout_is_held_against_the_nearest_of_two(check: Check) -> None:
    # Two copies at Intervals.icu, the first listed starting a minute later.
    check.garmin.workouts = [workout(900001, 10)]
    check.garmin.files = {900001: fit_zip(both_sides.ride().file)}
    late = activity(8, 10, "ZWIFT", start_date="2026-05-10T06:31:00Z")
    check.activities = [late, activity(1, 10)]
    check.server.reply(content=both_sides.ride().file)

    outcome = check.run()

    assert check.server.requests[-1].url.path.endswith("/activity/i98761/file")
    assert outcome.after("the same bytes") == "1"
    assert outcome.after("Intervals.icu's activities, by source, with and without a pair") == (
        "GARMIN_CONNECT 1 with and 0 without, ZWIFT 1 with and 0 without"
    )


def test_the_legs_of_a_workout_are_held_against_intervals_too(check: Check) -> None:
    def leg(garmin_id: int, day: int, parent: int, elapsed: float | None = 1800.0) -> Any:
        return workout(garmin_id, day, parentId=parent, elapsedDuration=elapsed)

    longer = {"elapsedDuration": 9000.0}
    check.garmin.workouts = [
        # Every leg here, one of two, none (one of no known length), and one held whole.
        workout(900001, 10, "multi_sport", **longer),
        leg(900011, 10, 900001),
        workout(900002, 11, "multi_sport", **longer),
        leg(900021, 11, 900002),
        leg(900022, 18, 900002),
        workout(900003, 12, "multi_sport", **longer),
        leg(900031, 12, 900003, None),
        workout(900004, 13, "multi_sport", **longer),
        leg(900041, 13, 900004),
        # A leg whose workout is not listed belongs to none of them.
        leg(900051, 10, 900005),
    ]
    check.activities = [
        activity(1, 10),
        activity(2, 11),
        activity(3, 12),
        activity(4, 13, elapsed_time=9000),
    ]

    outcome = check.run()

    assert outcome.after("workouts that a leg names") == "4"
    assert outcome.after("workouts of several sports") == (
        "every leg with a pair 1, some 1, none 2; paired by their own time 1"
    )


@pytest.mark.parametrize(
    ("data", "said"),
    [
        (zipped(("a.fit", b"x"), ("b.FIT", b"x")), "fit 2"),
        (zipped(("a.tcx", b"x")), "tcx 1"),
        (zipped(("Invented Town.Somewhere", b"x")), "no known kind 1"),
        (zipped(("a.1987", b"x")), "no known kind 1"),
        (zipped(), "nothing inside 1"),
        (b"PK\x03\x04 cut", "not_a_zip 1"),
    ],
)
def test_what_is_no_zip_of_one_fit_is_told_by_its_kind(
    check: Check, data: bytes, said: str
) -> None:
    check.garmin.workouts = [workout(900001, 10)]
    check.garmin.files = {900001: data}

    outcome = check.run()

    assert outcome.after("something else, by the extensions inside") == said
    assert outcome.after("a ZIP of one FIT") == "0"
    assert outcome.after("read by our reader") == "0"


def test_a_file_over_the_limit_of_an_upload_is_not_read(
    check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reading, "LARGEST_FILE_BYTES", 1000)
    check.garmin.workouts = [workout(900001, 10)]
    check.garmin.files = {900001: fit_zip(both_sides.ride().file)}
    check.activities = [activity(1, 10)]

    outcome = check.run()

    assert outcome.after("refused by our reader, by reason") == "too_large 1"
    assert outcome.after("not compared, one of the two being no FIT that unpacks") == "1"


@pytest.mark.parametrize(
    ("status", "label", "said", "asked"),
    [
        (404, "Intervals.icu has none", "2", 2),
        (403, "not given by Intervals.icu, by kind", "IntervalsAuthError HTTP 403 2", 2),
        # Once the key is refused, the others are not asked for.
        (
            401,
            "not given by Intervals.icu, by kind",
            "IntervalsAuthError HTTP 401 1, not asked 1",
            1,
        ),
    ],
)
def test_an_original_intervals_does_not_give_is_counted(
    check: Check, status: int, label: str, said: str, asked: int
) -> None:
    check.garmin.workouts = [workout(900002, 11), workout(900001, 10)]
    check.garmin.files = dict.fromkeys((900001, 900002), fit_zip(both_sides.ride().file))
    check.activities = [activity(1, 10), activity(2, 11)]
    for _ in range(asked):
        check.server.reply(status=status)

    outcome = check.run()

    assert outcome.code == 0
    assert outcome.after(label) == said
    assert len(check.server.requests) == 3 + asked


def test_a_fault_of_our_reader_does_not_end_the_run(
    check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(data: bytes, timezone: str) -> None:
        raise RuntimeError("made up, heart rate 147")

    monkeypatch.setattr(garmin_check, "read_fit", fails)
    check.garmin.workouts = [workout(900001, 10)]
    check.garmin.files = {900001: fit_zip(both_sides.ride().file)}

    outcome = check.run()

    assert outcome.code == 0
    assert outcome.after("failures of our own, by kind") == "RuntimeError 1"
    assert "147" not in outcome.out


# --- the limit of a daily value -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("days", "apart", "meets"),
    # 95% of 40 is 38, and of 30 it is 28.5.
    [(40, 2, "yes"), (40, 3, "no"), (30, 1, "yes"), (30, 2, "no"), (29, 0, "no")],
)
def test_a_value_meets_the_limit_on_95_of_100_days_and_on_30_days(
    check: Check, days: int, apart: int, meets: str
) -> None:
    check.wellness = [{"id": day_of(n).isoformat(), "restingHR": 61} for n in range(days)]
    check.garmin.resting = {day_of(n): 63 if n < apart else 62 for n in range(days)}

    outcome = check.run()

    assert outcome.days("resting heart rate, the one-day call") == (
        f"both {days}, equal 0, within the limit {days - apart}, apart {apart}, "
        f"only Garmin 0, only Intervals.icu 0, meets the limit: {meets}"
    )


# --- what fails ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("begins", "label"),
    [
        (SLEEP, "sleep and sleep score"),
        (HRV, "HRV"),
        (SUMMARIES, "resting heart rate, the summaries"),
    ],
)
def test_a_group_that_fails_does_not_end_the_run(check: Check, begins: str, label: str) -> None:
    fill(check)
    check.garmin.instead = {begins: lambda: httpx2.Response(500)}

    outcome = check.run("--files", "1")

    assert outcome.code == 0
    assert outcome.after(label) == "could not be read (other, HTTP 500)"
    assert sum("could not be read (" in line for line in outcome.lines) == 1
    kept = [line for line in EXPECTED.splitlines() if "one day earlier" in line]
    lost = {SLEEP: 4, HRV: 3}.get(begins, 1)
    assert sum(line in outcome.out for line in kept) == len(kept) - lost
    assert outcome.lines[-1] == "Ran through"


ONE_BY_ONE = "resting heart rate, the one-day call"
NOT_READ = f"{ONE_BY_ONE}, days that could not be read, by kind"
ENDED = f"{ONE_BY_ONE}, ended early after 5 days in a row that could not be read"


def failing_on(garmin: FakeGarmin, days: dict[int, httpx2.Response]) -> None:
    """The one-day call answers for each day with a beat of its own, but for these."""
    asked = iter(range(DAYS))

    def reply() -> httpx2.Response:
        number = next(asked)
        return days.get(number) or httpx2.Response(200, json=heart_rate(day_of(number), 61))

    garmin.instead = {ONE_DAY: reply}


def test_a_day_that_fails_does_not_lose_the_others(check: Check) -> None:
    check.wellness = [{"id": day_of(n).isoformat(), "restingHR": 61} for n in range(DAYS)]
    # Four in a row, a day that is read, and one more: never five in a row.
    failed = {n: httpx2.Response(500) for n in (3, 4, 5, 6)}
    misfit = httpx2.Response(200, json={"restingHeartRate": "Invented 61"})
    failing_on(check.garmin, failed | {8: misfit})

    outcome = check.run()

    assert outcome.code == 0
    # The five days that were not read are on neither side.
    assert outcome.days(ONE_BY_ONE) == (
        "both 35, equal 35, within the limit 0, apart 0, only Garmin 0, only Intervals.icu 0, "
        "meets the limit: yes"
    )
    assert outcome.after(NOT_READ) == "other HTTP 200 (restingHeartRate) 1, other HTTP 500 4"
    assert ENDED not in outcome.lines
    assert check.garmin.paths.count(ONE_DAY) == DAYS


def test_five_failed_days_in_a_row_end_the_group_and_not_the_run(check: Check) -> None:
    check.wellness = [{"id": day_of(n).isoformat(), "restingHR": 61} for n in range(DAYS)]
    unanswered = {n: httpx2.Response(503) for n in range(32, 37)}
    failing_on(check.garmin, unanswered)

    outcome = check.run()

    assert outcome.code == 0
    assert outcome.days(ONE_BY_ONE).startswith("both 32, equal 32,")
    assert "only Intervals.icu 0, meets the limit: yes" in outcome.days(ONE_BY_ONE)
    assert outcome.after(NOT_READ) == "unreachable HTTP 503 5"
    assert ENDED in outcome.lines
    assert check.garmin.paths.count(ONE_DAY) == 37
    assert outcome.lines[-1] == "Ran through"


@pytest.mark.parametrize("status", [401, 429])
def test_a_rate_limit_among_the_days_ends_the_run(check: Check, status: int) -> None:
    failing_on(check.garmin, {2: httpx2.Response(status)})

    outcome = check.run()

    assert outcome.code == 1
    assert check.garmin.paths.count(ONE_DAY) == 3
    assert outcome.lines[-1].startswith("Stopped early: ")


def test_an_answer_that_does_not_fit_names_its_fields(check: Check) -> None:
    body = {"hrvSummaries": [{"lastNightAvg": "Invented 113"}]}
    check.garmin.instead = {HRV: lambda: httpx2.Response(200, text=json.dumps(body))}

    outcome = check.run()

    assert outcome.after("HRV") == (
        "could not be read (other, HTTP 200, fields: hrvSummaries, lastNightAvg)"
    )


def test_without_the_list_the_daily_values_are_still_counted(check: Check) -> None:
    fill(check)
    check.garmin.instead = {LIST: lambda: httpx2.Response(500)}

    outcome = check.run()

    assert outcome.code == 0
    assert "could not be read (other, HTTP 500), so no pair and no file is counted" in outcome.lines
    assert "a pair:" not in outcome.out
    assert outcome.days("HRV, last_night_avg").startswith("both 28, equal 28")


@pytest.mark.parametrize(
    ("status", "said", "limited"),
    [
        (429, "rate_limited, HTTP 429", "yes"),
        (401, "unauthorized, HTTP 401", "no"),
    ],
)
def test_a_rate_limit_or_a_refused_token_ends_the_run(
    check: Check, status: int, said: str, limited: str
) -> None:
    fill(check)
    check.garmin.instead = {HRV: lambda: httpx2.Response(status)}

    outcome = check.run()

    assert outcome.code == 1
    # All that came before is printed as it was: the list, the pairs, the files and the sleep.
    before = EXPECTED[: EXPECTED.index("  HRV, last_night_avg")]
    assert outcome.out == before + (
        "Requests sent to Garmin after the one for the token: 12\n"
        f"A rate limit came: {limited}\n"
        f"Stopped early: {said}\n"
    )
    assert SUMMARIES not in check.garmin.paths


def test_a_rate_limit_among_the_files_says_the_files_before_it(check: Check) -> None:
    fill(check)
    check.garmin.instead = {f"{FILE}900005": lambda: httpx2.Response(429)}

    outcome = check.run()

    assert outcome.code == 1
    assert outcome.after("asked for") == "3"
    assert outcome.after("no file") == "1"
    assert "Daily values, in days:" not in outcome.lines
    assert outcome.after("Stopped early") == "rate_limited, HTTP 429"


@pytest.mark.parametrize("read", [0, 1, 2])
def test_no_token_is_spent_when_intervals_fails(check: Check, read: int) -> None:
    for payload in [ATHLETE, [], []][:read]:
        check.server.reply(payload)
    check.server.reply({"error": "Invented text 47"}, status=404)

    outcome = check.run(answers=False)

    assert outcome.code == 1
    assert outcome.lines == [
        f"Could not read {('the athlete', 'the list of activities', 'the wellness days')[read]}: "
        "IntervalsRequestError HTTP 404"
    ]
    assert check.opened == 0
    assert check.garmin.sent == []


def test_no_token_is_spent_without_a_time_zone(check: Check) -> None:
    check.server.reply({**ATHLETE, "timezone": None})

    assert check.run(answers=False).code == 1
    assert (check.opened, check.garmin.sent) == (0, [])


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        (httpx2.Response(500), "refused"),
        (httpx2.Response(401, text="Invented text"), "wrong_key"),
        (httpx2.Response(200, text="YQ.Y.Yw"), "granted, but its end cannot be read"),
    ],
)
def test_without_a_token_the_run_does_not_begin(
    check: Check, reply: httpx2.Response, said: str
) -> None:
    check.garmin.token = reply

    outcome = check.run()

    assert (outcome.code, outcome.out) == (1, f"Garmin gave no token: {said}\n")
    assert len(check.garmin.sent) == 1


# --- a closer look at what has no pair ----------------------------------------------------------


def fill_unpaired(check: Check) -> None:
    """The counts in `CLOSER` are worked out from here by hand. Starts are 06:30 unless said."""

    def starting(day: int, clock: str) -> dict[str, str]:
        return {"start_date": f"2026-05-{day:02}T{clock}:00Z"}

    lengths = {"elapsedDuration": 3600.0, "duration": 2000.0, "movingDuration": 1800.0}
    unknown: dict[str, Any] = {"duration": None, "movingDuration": None}
    check.garmin.workouts = [
        # Nothing that day; one that ends 7 hours before, on the same day in Lisbon; one that
        # starts 10 minutes after the end.
        workout(900018, 18, "running", **unknown),
        workout(900016, 16, "running", **unknown),
        workout(900015, 15, "running", **unknown),
        # Runs of 20 minutes earlier, one a little shorter than Intervals.icu's.
        workout(900014, 14, "running", **unknown),
        workout(900012, 12, "running", **unknown),
        # Intervals.icu's lies in the middle of it.
        workout(900013, 13, elapsedDuration=9000.0, **unknown),
        # Half of Intervals.icu's, whose moving time would pair.
        workout(900011, 11, "lap_swimming", **unknown),
        # Twice Intervals.icu's, and either shorter time of its own would pair.
        workout(900010, 10, "lap_swimming", **lengths),
        # Not looked at: one with a pair, one of no known length, one typed, a triathlon.
        workout(900008, 8),
        workout(900009, 9, elapsedDuration=None),
        workout(900007, 7, manualActivity=True),
        workout(900006, 6, "multi_sport", elapsedDuration=9000.0),
        workout(900061, 6, parentId=900006),
    ]
    check.garmin.files = {
        # Of a triathlon's file the first recording is held: ten seconds.
        900015: fit_zip(fit_files.triathlon()),
        900014: zipped(("900014.gpx", b"Invented")),
        900013: 500,
        # Every invented file starts on the 10th, at 06:30, and the ride's lasts half an hour.
        900011: fit_zip(both_sides.ride().file),
        900010: fit_zip(both_sides.ride().file),
    }
    check.activities = [
        activity(1, 10, type="Swim", moving_time=1700),
        activity(2, 11, **starting(11, "06:28"), type="Swim", elapsed_time=3600, moving_time=1800),
        # It shares five minutes with the swim, less than the one above.
        activity(3, 11, **starting(11, "06:55"), type="Run"),
        activity(4, 12, **starting(12, "06:50"), type="Run"),
        activity(5, 13, **starting(13, "08:00"), elapsed_time=3000),
        activity(6, 14, **starting(14, "06:50"), type="Run", elapsed_time=2000),
        activity(7, 15, **starting(15, "07:10"), type="Run"),
        activity(8, 16, **starting(15, "23:30")),
        activity(9, 8),
        # The triathlon's leg, and one of no length.
        activity(10, 6),
        activity(11, 9, elapsed_time=None),
        activity(12, 19, "ZWIFT", type="VirtualRide"),
    ]


CLOSER = """\
A closer look at Garmin's recorded workouts with no pair: 8
  an Intervals.icu activity shares some time with it: 5
  those, by Garmin's type and Intervals.icu's type and source: \
lap_swimming with Swim GARMIN_CONNECT 2, road_biking with Ride GARMIN_CONNECT 1, \
running with Run GARMIN_CONNECT 2
  those, the starts: within 5 minutes 2, 5 to 30 minutes 2, further 1
  those, the lengths apart: within 5% 1, 5 to 20% 1, 20 to 50% 2, more 1
  those, the longer one: Garmin's 2, Intervals.icu's 2, neither 1
  those, the shared time of the longer: 80% or more 0, 50 to 80% 2, less 3
  those that would pair with Intervals.icu's moving time: 1
  those that would pair with Garmin's timer time: 1
  those that would pair with Garmin's moving time: 1
  those that would pair with both moving times: 1
  none shares time, but one starts within an hour: 1
  none shares time, but one starts the same day: 1
  none that day: 1
Their files:
  asked for: 8; read by our reader: 3; refused or failed: 5
  refused or failed, by kind: no file 3, not_one_file 1, other HTTP 500 1
  the file's start equal to the list's: 1 of 3
  the file's elapsed time within 2 seconds of the list's: 1 of 3
  the file's recording shares enough time with an Intervals.icu activity: 2 of 3
Intervals.icu's activities with no pair among Garmin's workouts and legs: 9
  by type and source: Ride GARMIN_CONNECT 2, Run GARMIN_CONNECT 4, Swim GARMIN_CONNECT 2, \
VirtualRide ZWIFT 1
  a workout or a leg of Garmin's shares some time with it: 6
"""


def test_a_closer_look_at_what_has_no_pair(check: Check) -> None:
    fill_unpaired(check)

    outcome = check.run("--unpaired")

    assert outcome.code == 0
    before, closer = outcome.out.split("A closer look", 1)
    assert "A closer look" + closer == CLOSER + (
        "Requests sent to Garmin after the one for the token: 10\n"
        "A rate limit came: no\n"
        "Ran through\n"
    )
    # The list's and the pairs' lines, as in the usual mode.
    assert before == check_again(check).split("Files of the newest")[0]
    assert "workouts: 12" in before
    assert "files 8 of 8" in outcome.err


def check_again(check: Check) -> str:
    """The usual mode over the same history."""
    fake = FakeIntervals()
    transport = httpx2.MockTransport(fake.handle)
    with IntervalsClient(INTERVALS_KEY, transport=transport, sleep=fake.sleep) as client:
        again = Check(fake, client)
        again.garmin.workouts, again.activities = check.garmin.workouts, check.activities
        return again.run("--files", "1").out


def test_the_closer_look_asks_for_no_more_than_it_needs(check: Check) -> None:
    fill_unpaired(check)

    check.run("--unpaired")

    assert [request.url.path.removeprefix("/api/v1") for request in check.server.requests] == [
        "/athlete/0",
        "/athlete/0/activities",
    ]
    files = [path.removeprefix(FILE) for path in check.garmin.paths if path.startswith(FILE)]
    # Newest first, and only of the workouts looked at.
    looked_at = ("18", "16", "15", "14", "13", "12", "11", "10")
    assert files == [f"9000{number}" for number in looked_at]
    assert {path for path in check.garmin.paths[1:] if not path.startswith(FILE)} == {LIST}


def test_the_closer_look_asks_for_ten_files_at_the_most(check: Check) -> None:
    check.garmin.workouts = [workout(900000 + day, day) for day in range(1, 13)]

    outcome = check.run("--unpaired")

    assert outcome.after("A closer look at Garmin's recorded workouts with no pair") == "12"
    assert outcome.after("asked for") == "10; read by our reader: 0; refused or failed: 10"


def test_the_closer_look_with_nothing_to_look_at(check: Check) -> None:
    outcome = check.run("--unpaired")

    assert outcome.code == 0
    assert outcome.after("asked for") == "0; read by our reader: 0; refused or failed: 0"
    assert outcome.after("by type and source") == "none"


@pytest.mark.parametrize(
    ("status", "said"), [(429, "rate_limited, HTTP 429"), (401, "unauthorized, HTTP 401")]
)
def test_a_rate_limit_in_the_closer_look_says_what_was_counted(
    check: Check, status: int, said: str
) -> None:
    fill_unpaired(check)
    check.garmin.instead = {f"{FILE}900014": lambda: httpx2.Response(status)}

    outcome = check.run("--unpaired")

    assert outcome.code == 1
    assert outcome.after("asked for") == "3; read by our reader: 1; refused or failed: 2"
    # Nothing more had to be asked for this.
    assert CLOSER[CLOSER.index("Intervals.icu's activities with no pair among") :] in outcome.out
    assert outcome.lines[-1] == f"Stopped early: {said}"


def test_the_closer_look_goes_on_after_a_fault_of_our_reader(
    check: Check, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(data: bytes, timezone: str) -> None:
        raise RuntimeError("made up, heart rate 147")

    monkeypatch.setattr(garmin_check, "read_fit", fails)
    fill_unpaired(check)

    outcome = check.run("--unpaired")

    assert outcome.code == 0
    assert outcome.after("asked for") == "8; read by our reader: 0; refused or failed: 8"
    assert "RuntimeError 3" in outcome.after("refused or failed, by kind")
    assert "147" not in outcome.out


def test_the_closer_look_prints_nothing_personal(check: Check) -> None:
    fill_unpaired(check)

    outcome = check.run("--unpaired")

    # The labels' percents and a status are the only numbers over the days asked about.
    text = re.sub(r"80%|50%|50 to|HTTP 500", "", outcome.out)
    for told in (text, outcome.err):
        assert all(int(number) <= DAYS for number in re.findall(r"\d+", told))
        for never in (GARMIN_KEY, INTERVALS_KEY, *TOKEN.split("."), "Invented", "Madeup", "Nobody"):
            assert never not in told


def test_the_closer_look_takes_no_number_of_files(capsys: pytest.CaptureFixture[str]) -> None:
    argv = ("--unpaired", "--files", "3")

    code = garmin_check.main(argv, connect=nothing_is_opened, read_key=lambda: nothing_is_opened(0))

    assert code == 2
    assert "--files cannot be given with --unpaired" in capsys.readouterr().err


# --- the keys and the command line ---------------------------------------------------------------


def nothing_is_opened(key: object) -> Any:
    raise AssertionError("asked without a key")


def test_without_a_key_of_intervals_the_keychain_is_not_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("INTERVALS_API_KEY", raising=False)
    out = io.StringIO()

    code = garmin_check.main([], read_key=lambda: nothing_is_opened(None), out=out)

    assert code == 2
    assert len(out.getvalue().splitlines()) == 1
    assert "INTERVALS_API_KEY" in out.getvalue()


def test_without_a_key_of_garmins_it_says_how_to_add_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTERVALS_API_KEY", INTERVALS_KEY)
    out = io.StringIO()

    code = garmin_check.main(
        [], connect=nothing_is_opened, read_key=lambda: None, open_reads=nothing_is_opened, out=out
    )

    assert code == 2
    assert out.getvalue() == (
        "No Garmin key was read from the keychain. Add it with: "
        'security add-generic-password -a "$USER" -s garmin-personal-api-key -w\n'
    )


@pytest.mark.parametrize("argv", [("--days", "0"), ("--files", "many"), ("--files", "-1")])
def test_a_number_that_cannot_be_is_refused_before_anything_is_asked(argv: tuple[str, str]) -> None:
    assert (
        garmin_check.main(argv, connect=nothing_is_opened, read_key=lambda: nothing_is_opened(0))
        == 2
    )


def test_a_token_that_is_not_granted_opens_no_reads() -> None:
    transport = httpx2.MockTransport(lambda _: httpx2.Response(429))

    assert open_the_stand_in(SecretStr(GARMIN_KEY), transport=transport) == (
        Answer("rate_limited", 429),
        None,
    )
