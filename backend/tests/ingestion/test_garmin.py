"""Garmin's door and the reads behind it (spec 7.5).

Nothing here reaches Garmin. The key and the token are made up.
"""

import json
import logging
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from app.ingestion.garmin import (
    Answer,
    ErrorKind,
    GarminError,
    GarminReads,
    HrvNight,
    ListedActivity,
    Outcome,
    SleepNight,
    Token,
    ask_for_a_token,
    request_token,
)
from app.ingestion.intervals import USER_AGENT
from tests.ingestion.garmin_payloads import (
    NEVER_KEPT,
    NEWEST,
    heart_rate,
    hrv,
    jwt,
    listed,
    night,
    summaries,
)

KEY = "made-up-garmin-key"
TOKEN = "bWFkZQ.dXA-dG9r_ZW4.c2ln"
ADDRESS = (
    "https://personal.connectapi.garmin.com"
    "/personalapitoken-service/personal-api/personal-api-key/token"
)

type Reply = httpx2.Response | httpx2.RequestError


class Garmin:
    """Answers every request with one reply, and keeps the requests."""

    def __init__(self, reply: Reply) -> None:
        self.reply = reply
        self.requests: list[httpx2.Request] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if isinstance(self.reply, httpx2.RequestError):
            raise self.reply
        return self.reply

    def ask(self, key: str = KEY) -> Answer:
        return ask_for_a_token(SecretStr(key), transport=httpx2.MockTransport(self.handle))


def says(status: int, text: str = "", **headers: str) -> Callable[[], Reply]:
    return lambda: httpx2.Response(status, text=text, headers=headers)


# What came back, the outcome and the status kept with it.
CASES: dict[str, tuple[Callable[[], Reply], Outcome, int | None]] = {
    "a token": (says(200, TOKEN), "granted", 200),
    "a token and a line break": (says(200, f" {TOKEN}\n"), "granted", 200),
    "a wrong key": (says(401), "wrong_key", 401),
    "a wrong key, with a body": (says(401, f"no {KEY}"), "wrong_key", 401),
    "a refused server": (says(500), "refused", 500),
    "a rate limit": (says(429, "slow down"), "rate_limited", 429),
    "a 500 with a body": (says(500, "it broke"), "unreachable", 500),
    "a 500 with a blank": (says(500, " "), "unreachable", 500),
    "another 5xx": (says(503), "unreachable", 503),
    "a timeout": (lambda: httpx2.ReadTimeout("made up"), "unreachable", None),
    "no connection": (lambda: httpx2.ConnectError("made up"), "unreachable", None),
    "an empty 200": (says(200), "other", 200),
    "a blank 200": (says(200, " \n"), "other", 200),
    "a page": (says(200, "<html><body>a.b.c</body></html>"), "other", 200),
    "a token in quotes": (says(200, f'"{TOKEN}"'), "other", 200),
    "two parts": (says(200, "YQ.Yg"), "other", 200),
    "four parts": (says(200, "YQ.Yg.Yw.ZA"), "other", 200),
    "an empty part": (says(200, "YQ..Yw"), "other", 200),
    "a letter with an accent": (says(200, "YQ.Yé.Yw"), "other", 200),
    "a token with a 201": (says(201, TOKEN), "other", 201),
    "a 403": (says(403), "other", 403),
    "a 404": (says(404), "other", 404),
    "a redirect": (says(302, location="https://elsewhere.test/"), "other", 302),
}


def test_the_request_is_garmins_own() -> None:
    garmin = Garmin(httpx2.Response(200, text=TOKEN))

    garmin.ask()

    (request,) = garmin.requests
    assert request.method == "POST"
    assert str(request.url) == ADDRESS
    assert request.headers["accept"] == "*/*"
    assert request.headers["authorization"] == f"ApiKey {KEY}"
    # Our own name, not that of Garmin's client.
    assert request.headers["user-agent"] == USER_AGENT
    assert request.read() == b""
    assert "content-type" not in request.headers


def test_it_waits_10_seconds_to_connect_and_15_to_read() -> None:
    garmin = Garmin(httpx2.Response(200, text=TOKEN))

    garmin.ask()

    timeout = garmin.requests[0].extensions["timeout"]
    assert (timeout["connect"], timeout["read"]) == (10.0, 15.0)


@pytest.mark.parametrize("case", CASES)
def test_each_answer_has_its_outcome(case: str) -> None:
    reply, outcome, status = CASES[case]

    assert Garmin(reply()).ask() == Answer(outcome, status)


@pytest.mark.parametrize("case", ["a refused server", "a rate limit", "a timeout", "a redirect"])
def test_it_asks_once(case: str) -> None:
    garmin = Garmin(CASES[case][0]())

    garmin.ask()

    assert len(garmin.requests) == 1


@pytest.mark.parametrize(
    "key",
    ["", "made-up-“key”", "made-up\nkey", "made-up\r\nX-Other: 1", "made up key", "made-up\x7f"],
)
def test_a_key_that_cannot_be_sent_is_not_sent(key: str, caplog: pytest.LogCaptureFixture) -> None:
    garmin = Garmin(httpx2.Response(200, text=TOKEN))

    with caplog.at_level(logging.DEBUG):
        answer = garmin.ask(key)

    assert answer == Answer("wrong_key", None)
    assert garmin.requests == []
    assert "made" not in caplog.text


@pytest.mark.parametrize("case", CASES)
def test_nothing_secret_is_logged_or_answered(case: str, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        answer = Garmin(CASES[case][0]()).ask()

    for told in (caplog.text, repr(answer)):
        assert KEY not in told
        assert TOKEN not in told


def token_from(text: str) -> tuple[Answer, Token | None]:
    garmin = Garmin(httpx2.Response(200, text=text))
    return request_token(SecretStr(KEY), transport=httpx2.MockTransport(garmin.handle))


def test_a_token_knows_when_it_ends() -> None:
    end = datetime(2031, 5, 21, 6, 30, tzinfo=UTC)
    text = jwt({"exp": int(end.timestamp()), "sub": "made up"})

    answer, token = token_from(f"{text}\n")

    assert answer == Answer("granted", 200)
    assert token == Token(SecretStr(text), end)
    assert text not in repr(token)


@pytest.mark.parametrize(
    "text",
    [
        TOKEN,
        "YQ.Y.Yw",
        jwt({"sub": "made up"}),
        jwt({"exp": None}),
        jwt({"exp": "tomorrow"}),
        jwt({"exp": 1e300}),
        jwt({"exp": float("nan")}),
        jwt([1]),
    ],
)
def test_a_token_whose_end_cannot_be_read_is_granted_and_not_kept(text: str) -> None:
    assert token_from(text) == (Answer("granted", 200), None)


def test_no_token_without_a_grant() -> None:
    garmin = Garmin(httpx2.Response(401, text=jwt({"exp": 1})))

    asked = request_token(SecretStr(KEY), transport=httpx2.MockTransport(garmin.handle))

    assert asked == (Answer("wrong_key", 401), None)


HOST = "https://personal.connectapi.garmin.com"
ACCESS = "bWFkZQ.dXAtYWNjZXNz.c2ln"
DAY = date(2031, 5, 1)
LAST = date(2031, 5, 7)
JSON = "application/json"
SECRET_NAME = "made-up-value"
ZIP = "application/x-zip-compressed, application/zip, application/octet-stream"


class Clock:
    """A clock that moves only when it is told to, or waited on."""

    def __init__(self) -> None:
        self.now = 100.0
        self.waits: list[float] = []

    def read(self) -> float:
        return self.now

    def wait(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


class Data:
    """Answers the data calls with its replies in turn, and keeps the requests."""

    def __init__(self, *replies: Reply, takes: float = 0.0) -> None:
        self.replies = list(replies)
        self.takes = takes
        self.sent: list[httpx2.Request] = []
        self.clock = Clock()
        self.reads = GarminReads(
            SecretStr(ACCESS),
            transport=httpx2.MockTransport(self.handle),
            wait=self.clock.wait,
            clock=self.clock.read,
        )

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.sent.append(request)
        self.clock.now += self.takes
        reply = self.replies.pop(0)
        if isinstance(reply, httpx2.RequestError):
            raise reply
        return reply

    @property
    def asked(self) -> list[tuple[str, dict[str, str]]]:
        """The path and the parameters of each request."""
        return [(request.url.path, dict(request.url.params)) for request in self.sent]


def ok(body: object) -> httpx2.Response:
    return httpx2.Response(200, json=body)


def listing(*pages: list[dict[str, Any]], takes: float = 0.0) -> Data:
    """The list's pages in turn, and the empty one that ends it."""
    return Data(*(ok(page) for page in pages), ok([]), takes=takes)


# Each read, the reply that satisfies it, and the request Garmin's description names.
READS: dict[
    str,
    tuple[Callable[[GarminReads], object], Callable[[], Reply], str, dict[str, str], str],
] = {
    "activities": (
        lambda reads: reads.activities(DAY, LAST),
        lambda: ok([]),
        "/activitylist-service/activities/search/activities",
        {
            "startDate": "2031-05-01",
            "endDate": "2031-05-07",
            "start": "0",
            "limit": "20",
            "excludeChildren": "false",
        },
        JSON,
    ),
    "activity_file": (
        lambda reads: reads.activity_file(1001),
        lambda: httpx2.Response(200, content=b"PK made up"),
        "/download-service/files/activity/1001",
        {},
        ZIP,
    ),
    "sleep": (
        lambda reads: reads.sleep(DAY, LAST),
        lambda: ok([]),
        "/sleep-service/sleep/dailySleepSummariesByDate",
        {"startDate": "2031-05-01", "endDate": "2031-05-07"},
        JSON,
    ),
    "hrv": (
        lambda reads: reads.hrv(DAY, LAST),
        lambda: ok(hrv()),
        "/hrv-service/hrv/daily/2031-05-01/2031-05-07",
        {},
        JSON,
    ),
    "resting_heart_rate": (
        lambda reads: reads.resting_heart_rate(DAY),
        lambda: ok(heart_rate(DAY, 47)),
        "/wellness-service/wellness/dailyHeartRate",
        {"date": "2031-05-01"},
        JSON,
    ),
    "summary_resting": (
        lambda reads: reads.summary_resting(DAY, LAST),
        lambda: ok(summaries({})),
        "/usersummary-service/v2/dailysummaries",
        {"startDate": "2031-05-01", "endDate": "2031-05-07"},
        JSON,
    ),
}


@pytest.mark.parametrize("name", READS)
def test_each_read_is_garmins_own_request(name: str) -> None:
    read, reply, path, params, accept = READS[name]
    data = Data(reply())

    read(data.reads)

    (request,) = data.sent
    assert request.method == "GET"
    assert str(request.url).startswith(f"{HOST}/")
    assert data.asked == [(path, params)]
    assert request.headers["authorization"] == f"Bearer {ACCESS}"
    assert request.headers["accept"] == accept
    assert request.headers["user-agent"] == USER_AGENT
    timeout = request.extensions["timeout"]
    assert (timeout["connect"], timeout["read"]) == (10.0, 30.0)
    assert data.reads.requests == 1


def test_the_list_is_read_page_by_page() -> None:
    items = [listed(number) for number in range(45)]
    data = listing(items[:20], items[20:40], items[40:])

    found = data.reads.activities(DAY, LAST)

    assert [one.garmin_id for one in found] == [1000 + number for number in range(45)]
    assert [one.start for one in found] == sorted((one.start for one in found), reverse=True)
    assert [params["start"] for _, params in data.asked] == ["0", "20", "40", "60"]
    assert data.reads.requests == 4


def test_a_short_page_does_not_end_the_list() -> None:
    # Whether legs count toward the limit is not known, so a page may be short or long.
    items = [listed(number) for number in range(30)]

    found = listing(items[:7], items[7:29], items[29:]).reads.activities(DAY, LAST)

    assert [one.garmin_id for one in found] == [1000 + number for number in range(30)]


def test_a_page_with_nothing_new_ends_the_list() -> None:
    items = [listed(number) for number in range(20)]
    data = Data(ok(items), ok(items[10:]))

    assert len(data.reads.activities(DAY, LAST)) == 20
    assert len(data.sent) == 2


def test_a_page_of_workouts_that_cannot_be_kept_does_not_end_the_list() -> None:
    lost = listed(1, beginTimestamp=None, startTimeGMT=None)

    found = listing([lost], [listed(2)]).reads.activities(DAY, LAST)

    assert [one.garmin_id for one in found] == [1002]


def test_an_empty_first_page_is_an_empty_list() -> None:
    data = Data(ok([]))

    assert data.reads.activities(DAY, LAST) == []
    assert len(data.sent) == 1


def test_a_workout_on_two_pages_is_listed_once() -> None:
    # A workout uploaded between two requests pushes the last of a page onto the next.
    items = [listed(number) for number in range(20)]
    data = listing(items, [items[-1], listed(20)])

    found = data.reads.activities(DAY, LAST)

    assert [one.garmin_id for one in found] == [1000 + number for number in range(21)]


def test_a_list_without_an_end_is_refused() -> None:
    data = Data(*(ok([listed(number)]) for number in range(51)))

    with pytest.raises(GarminError) as raised:
        data.reads.activities(DAY, LAST)

    assert raised.value.kind == "other"
    assert len(data.sent) == 50


def test_a_listed_workout_keeps_only_what_we_name() -> None:
    (found,) = listing([listed(1)]).reads.activities(DAY, LAST)

    assert found == ListedActivity(
        garmin_id=1001,
        start=NEWEST - timedelta(days=1),
        elapsed_seconds=1831,
        type_key="running",
        manual=False,
        parent_id=None,
        timer_seconds=1800,
        moving_seconds=1712,
    )
    for never in NEVER_KEPT:
        assert never not in repr(found)


def one_listed(**changes: Any) -> ListedActivity:
    (found,) = listing([listed(1, **changes)]).reads.activities(DAY, LAST)
    return found


def test_a_start_without_a_timestamp_is_read_from_the_text_as_utc() -> None:
    found = one_listed(beginTimestamp=None, startTimeGMT="2031-05-03 04:05:06")

    assert found.start == datetime(2031, 5, 3, 4, 5, 6, tzinfo=UTC)
    assert found.start.utcoffset() == timedelta(0)


def test_what_a_listed_workout_lacks_is_said_as_lacking() -> None:
    found = one_listed(elapsedDuration=None, activityType=None, manualActivity=None)

    assert (found.elapsed_seconds, found.type_key, found.manual) == (None, "", False)
    assert one_listed(activityType={"typeId": 1}).type_key == ""
    found = one_listed(duration=None, movingDuration=None)
    assert (found.timer_seconds, found.moving_seconds) == (None, None)


@pytest.mark.parametrize("field", ["manualActivity", "isManualActivity"])
def test_either_field_says_a_workout_was_typed(field: str) -> None:
    assert one_listed(**{field: True}).manual


def test_an_item_with_no_id_or_no_start_is_left_out() -> None:
    items = [
        listed(1, activityId=None),
        listed(2, beginTimestamp=None, startTimeGMT=None),
        listed(3),
    ]

    found = listing(items).reads.activities(DAY, LAST)

    assert [one.garmin_id for one in found] == [1003]


def test_legs_are_asked_for() -> None:
    data = listing([listed(1, isParent=True), listed(2, parentId=1001)])

    whole, leg = data.reads.activities(DAY, LAST)

    assert data.asked[0][1]["excludeChildren"] == "false"
    assert (whole.parent_id, leg.parent_id) == (None, 1001)


def test_a_night_of_sleep_is_read() -> None:
    bare = {"calendarDate": "2031-05-02", "sleepScores": None}

    found = Data(ok([night(DAY), bare, night(DAY, calendarDate=None)])).reads.sleep(DAY, LAST)

    assert found == {
        DAY: SleepNight(25000, 600, {"overall": 71, "remPercentage": 22}),
        date(2031, 5, 2): SleepNight(None, None, {}),
    }


def test_a_night_of_hrv_is_read() -> None:
    assert Data(ok(hrv(DAY))).reads.hrv(DAY, LAST) == {DAY: HrvNight(51, 77, 53)}


@pytest.mark.parametrize("resting", [47, None])
def test_a_days_resting_heart_rate_is_read(resting: int | None) -> None:
    assert Data(ok(heart_rate(DAY, resting))).reads.resting_heart_rate(DAY) == resting


def test_the_summaries_give_the_days_that_have_a_value() -> None:
    body = summaries({DAY: 47, LAST: None})
    body["data"].append({"calendarDate": "2031-05-03", "heartRate": None})

    assert Data(ok(body)).reads.summary_resting(DAY, LAST) == {DAY: 47}


def test_a_range_is_split() -> None:
    last = DAY + timedelta(days=39)

    data = Data(ok([night(DAY)]), ok([night(last)]))
    assert set(data.reads.sleep(DAY, last)) == {DAY, last}
    assert [params for _, params in data.asked] == [
        {"startDate": "2031-05-01", "endDate": "2031-05-31"},
        {"startDate": "2031-06-01", "endDate": "2031-06-09"},
    ]

    data = Data(httpx2.Response(204), ok(hrv(last)))
    assert set(data.reads.hrv(DAY, last)) == {last}
    assert [path for path, _ in data.asked] == [
        "/hrv-service/hrv/daily/2031-05-01/2031-05-28",
        "/hrv-service/hrv/daily/2031-05-29/2031-06-09",
    ]

    data = Data(ok(summaries({DAY: 47})), ok(summaries({last: 48})))
    assert data.reads.summary_resting(DAY, last) == {DAY: 47, last: 48}
    assert [params["endDate"] for _, params in data.asked] == ["2031-05-28", "2031-06-09"]


def test_a_range_of_one_full_piece_is_one_request() -> None:
    data = Data(ok([]))

    data.reads.sleep(DAY, DAY + timedelta(days=30))

    assert len(data.sent) == 1


@pytest.mark.parametrize(
    ("name", "nothing"),
    [
        ("activities", []),
        ("sleep", {}),
        ("hrv", {}),
        ("resting_heart_rate", None),
        ("summary_resting", {}),
    ],
)
def test_a_204_is_nothing(name: str, nothing: object) -> None:
    data = Data(httpx2.Response(204))

    assert READS[name][0](data.reads) == nothing
    assert len(data.sent) == 1


def test_a_204_ends_the_list_and_skips_a_piece_of_a_range() -> None:
    assert len(Data(ok([listed(1)]), httpx2.Response(204)).reads.activities(DAY, LAST)) == 1

    last = DAY + timedelta(days=39)
    data = Data(httpx2.Response(204), ok([night(last)]))
    assert set(data.reads.sleep(DAY, last)) == {last}
    data = Data(httpx2.Response(204), ok(summaries({last: 48})))
    assert data.reads.summary_resting(DAY, last) == {last: 48}


def test_a_204_is_no_file_and_a_failure() -> None:
    with pytest.raises(GarminError) as raised:
        Data(httpx2.Response(204)).reads.activity_file(1001)

    assert (raised.value.kind, raised.value.status_code) == ("other", 204)


@pytest.mark.parametrize(
    ("name", "body", "fields"),
    [
        (
            "activities",
            [
                listed(1, activityId=SECRET_NAME, elapsedDuration=SECRET_NAME),
                listed(2, activityId=SECRET_NAME, activityType={"typeKey": 7}),
            ],
            ("activityId", "activityType", "elapsedDuration", "typeKey"),
        ),
        ("sleep", [night(DAY, sleepScores=[SECRET_NAME])], ("sleepScores",)),
        ("hrv", {SECRET_NAME: []}, ("hrvSummaries",)),
        ("resting_heart_rate", {"restingHeartRate": SECRET_NAME}, ("restingHeartRate",)),
        (
            "summary_resting",
            {"data": [{"heartRate": {"restingValue": SECRET_NAME}}]},
            ("data", "heartRate", "restingValue"),
        ),
        # Not one field, but the whole answer.
        ("sleep", {SECRET_NAME: 7}, ()),
    ],
)
def test_an_answer_that_does_not_fit_says_which_fields(
    name: str, body: object, fields: tuple[str, ...]
) -> None:
    with pytest.raises(GarminError) as raised:
        READS[name][0](Data(ok(body)).reads)

    assert raised.value.fields == fields
    assert str(raised.value) == "Garmin: other, HTTP 200"
    assert SECRET_NAME not in repr(vars(raised.value))
    assert raised.value.__context__ is None


def test_a_failure_that_is_no_misfit_names_no_field() -> None:
    assert GarminError("rate_limited", 429).fields == ()


def test_a_file_comes_as_it_was_sent() -> None:
    data = Data(httpx2.Response(200, content=b"PK made up"))

    assert data.reads.activity_file(1001) == b"PK made up"


def test_a_file_that_is_not_there_is_none() -> None:
    assert Data(httpx2.Response(404)).reads.activity_file(1001) is None


def test_an_empty_file_is_refused() -> None:
    with pytest.raises(GarminError) as raised:
        Data(httpx2.Response(200)).reads.activity_file(1001)

    assert (raised.value.kind, raised.value.status_code) == ("other", 200)


class Pieces(httpx2.SyncByteStream):
    """A body that counts the pieces taken from it."""

    def __init__(self, pieces: int) -> None:
        self.pieces = pieces
        self.taken = 0

    def __iter__(self) -> Iterator[bytes]:
        for _ in range(self.pieces):
            self.taken += 1
            yield b"0123456789"


@pytest.mark.parametrize(
    ("headers", "taken"),
    # Without a length, the body is read until it passes the limit of 25 bytes.
    [({}, 3), ({"Content-Length": "1000"}, 0)],
)
def test_a_file_too_large_is_refused(
    headers: dict[str, str], taken: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(GarminReads, "LARGEST_ANSWER_BYTES", 25)
    body = Pieces(100)

    with pytest.raises(GarminError) as raised:
        Data(httpx2.Response(200, stream=body, headers=headers)).reads.activity_file(1001)

    assert raised.value.kind == "too_large"
    assert body.taken == taken


def test_a_file_at_the_limit_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(GarminReads, "LARGEST_ANSWER_BYTES", 30)

    found = Data(httpx2.Response(200, stream=Pieces(3))).reads.activity_file(1001)

    assert found == b"0123456789" * 3


class SlowPieces(Pieces):
    """A body whose every piece takes a second."""

    def __init__(self, pieces: int, clock: Clock) -> None:
        super().__init__(pieces)
        self.clock = clock

    def __iter__(self) -> Iterator[bytes]:
        for piece in super().__iter__():
            self.clock.now += 1.0
            yield piece


def slowly(pieces: int, *, takes: float) -> tuple[Data, SlowPieces]:
    """A file whose headers take `takes` seconds and whose every piece takes one more."""
    data = Data(takes=takes)
    body = SlowPieces(pieces, data.clock)
    data.replies.append(httpx2.Response(200, stream=body))
    return data, body


def test_a_file_has_its_seconds_from_the_request_to_the_last_byte() -> None:
    # 5 seconds to the headers and 5 more to the end: 10 in all, and no more.
    data, _ = slowly(5, takes=5.0)
    assert data.reads.activity_file(1001, within=10.0) == b"0123456789" * 5

    data, body = slowly(100, takes=5.0)
    with pytest.raises(GarminError) as raised:
        data.reads.activity_file(1001, within=10.0)

    assert (raised.value.kind, raised.value.status_code) == ("unreachable", None)
    assert raised.value.__context__ is None
    # Left at the first piece past them, and never asked for again.
    assert body.taken == 6
    assert len(data.sent) == 1


def test_a_file_whose_headers_come_too_late_is_not_read() -> None:
    data, body = slowly(1, takes=10.5)

    with pytest.raises(GarminError) as raised:
        data.reads.activity_file(1001, within=10.0)

    assert raised.value.kind == "unreachable"
    assert body.taken == 0


@pytest.mark.parametrize(
    ("status", "kind"), [(401, "unauthorized"), (429, "rate_limited"), (500, "other")]
)
def test_a_refusal_that_comes_late_is_still_that_refusal(status: int, kind: ErrorKind) -> None:
    # Taken for a silence, a run would go on past a limit.
    data = Data(httpx2.Response(status), takes=10.5)

    with pytest.raises(GarminError) as raised:
        data.reads.activity_file(1001, within=10.0)

    assert (raised.value.kind, raised.value.status_code) == (kind, status)


def test_a_late_answer_that_there_is_no_file_is_that_answer() -> None:
    assert Data(httpx2.Response(404), takes=10.5).reads.activity_file(1001, within=10.0) is None


def test_the_wait_between_two_requests_is_not_the_files() -> None:
    data = Data(httpx2.Response(404), httpx2.Response(200, content=b"PK made up"), takes=0.25)
    data.reads.activity_file(1000)

    assert data.reads.activity_file(1001, within=0.5) == b"PK made up"
    assert data.clock.waits == [0.75]


def test_with_no_seconds_named_a_file_takes_as_long_as_it_takes() -> None:
    data, _ = slowly(100, takes=100.0)

    assert data.reads.activity_file(1001) == b"0123456789" * 100


SECRET_BODY = "made-up-body"

FAILURES: dict[str, tuple[Callable[[], Reply], ErrorKind, int | None]] = {
    "a 401": (says(401, SECRET_BODY), "unauthorized", 401),
    "a 429": (says(429, SECRET_BODY), "rate_limited", 429),
    "a timeout": (lambda: httpx2.ReadTimeout(SECRET_BODY), "unreachable", None),
    "no connection": (lambda: httpx2.ConnectError(SECRET_BODY), "unreachable", None),
    # On a data call a 500 stands for a range or a page too large as well.
    "a 500": (says(500, SECRET_BODY), "other", 500),
    "a 503": (says(503, SECRET_BODY), "unreachable", 503),
    "a 403": (says(403, SECRET_BODY), "other", 403),
    "a redirect": (says(302, SECRET_BODY, location="https://elsewhere.test/"), "other", 302),
}
NOT_THE_JSON: dict[str, tuple[Callable[[], Reply], ErrorKind, int | None]] = {
    "a page": (says(200, SECRET_BODY), "other", 200),
    "another shape": (says(200, json.dumps({"message": SECRET_BODY})), "other", 200),
    "a number": (says(200, "7"), "other", 200),
    "nothing": (says(200), "other", 200),
}


@pytest.mark.parametrize(
    ("name", "case"),
    [(name, case) for name in READS for case in FAILURES]
    # A file is not JSON, and one day's heart rate without the field is a day without one.
    + [
        (name, case)
        for name in READS
        for case in NOT_THE_JSON
        if name != "activity_file" and (name, case) != ("resting_heart_rate", "another shape")
    ],
)
def test_each_failure_has_its_kind(name: str, case: str, caplog: pytest.LogCaptureFixture) -> None:
    reply, kind, status = (FAILURES | NOT_THE_JSON)[case]
    data = Data(reply())

    with caplog.at_level(logging.DEBUG), pytest.raises(GarminError) as raised:
        READS[name][0](data.reads)

    error = raised.value
    assert (error.kind, error.status_code) == (kind, status)
    assert len(data.sent) == data.reads.requests == 1
    # What the libraries raise holds the request or the body, so it does not travel along.
    assert error.__cause__ is None
    assert error.__context__ is None
    for told in (caplog.text, str(error), repr(error)):
        assert ACCESS not in told
        assert SECRET_BODY not in told
    for told in (str(error), repr(error)):
        assert "1001" not in told
        assert "garmin.com" not in told


@pytest.mark.parametrize("name", READS)
def test_nothing_secret_is_logged(name: str, caplog: pytest.LogCaptureFixture) -> None:
    read, reply, *_ = READS[name]
    if name == "activities":
        reply = lambda: ok([listed(1)])  # noqa: E731
    data = Data(reply(), ok([]))

    with caplog.at_level(logging.DEBUG):
        read(data.reads)

    for told in (caplog.text, repr(data.reads), repr(vars(data.reads))):
        assert ACCESS not in told
        assert "PK made up" not in told
        for never in NEVER_KEPT:
            assert never not in told


def test_a_token_that_cannot_be_sent_is_not_told() -> None:
    with pytest.raises(ValueError, match="visible ASCII") as raised:
        GarminReads(SecretStr("made-up\ntoken"))

    assert "made-up" not in str(raised.value)


def test_requests_are_a_second_apart() -> None:
    data = listing([listed(1)], [listed(2)], takes=0.25)
    data.reads.activities(DAY, LAST)
    assert data.clock.waits == [0.75, 0.75]

    # A request that took the second itself leaves nothing to wait for.
    slow = listing([listed(1)], takes=1.5)
    slow.reads.activities(DAY, LAST)
    assert slow.clock.waits == []
