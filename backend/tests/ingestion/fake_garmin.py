"""A stand-in for Garmin that holds workouts and nights, and answers by path (spec 7.5).

It imitates what Garmin's own description says the calls do, with made-up ids and values: a
test arranges what Garmin holds and what goes wrong, and reads with the real `GarminReads`
over it. `ask` stands for the hook that buys a token, `open` for the one that reads with it.

Time passes only when a request is waited for or a file is slow, on a clock of its own that
is handed to what `open` answers.

It is test equipment: it never reaches Garmin, and it holds no real data.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal, NoReturn

import httpx2
from pydantic import SecretStr

from app.ingestion.garmin import Answer, GarminReads, Token, request_token
from tests.ingestion import garmin_payloads as payloads

# What a request asks for.
type Call = Literal["token", "list", "file", "sleep", "hrv", "summaries"]

_TOKEN = "/personalapitoken-service/personal-api/personal-api-key/token"
_LIST = "/activitylist-service/activities/search/activities"
_FILE = re.compile(r"/download-service/files/activity/(?P<id>[1-9][0-9]*)")
_SLEEP = "/sleep-service/sleep/dailySleepSummariesByDate"
_HRV = re.compile(r"/hrv-service/hrv/daily/(?P<first>[0-9-]{10})/(?P<last>[0-9-]{10})")
_SUMMARIES = "/usersummary-service/v2/dailysummaries"

# Into how many pieces a slow file is cut, its time shared among them.
_PIECES = 10


@dataclass
class _Fault:
    status: int | None
    # How many more requests it meets; None for every one.
    left: int | None


@dataclass(frozen=True)
class _Night:
    sleep_seconds: int | None
    hrv: int | None
    resting: int | None


class FakeGarmin:
    """What Garmin holds, and every call made of it, in order.

    `requests` names each call as `fail` does, a file's with its id: "list", "file 900001".
    Each page of the list is a call of its own.

    A call the application must never make is kept in `violations` and raised as
    AssertionError, which a job would swallow: a fixture that hands this out ends by holding
    `violations` to be empty. `opened_with` keeps the token of each `open`, in order, whether
    `ask` granted it or a test made it up; a read that bears any other is a violation.
    """

    def __init__(self, *, now: datetime) -> None:
        self.now = now
        self.requests: list[str] = []
        self.violations: list[str] = []
        self.opened_with: list[SecretStr] = []
        self._seconds = 0.0
        self._listed: dict[int, dict[str, Any]] = {}
        self._starts: dict[int, datetime] = {}
        self._files: dict[int, bytes | None] = {}
        self._nights: dict[date, _Night] = {}
        self._faults: dict[tuple[Call, int | None], _Fault] = {}
        self._slow: dict[int, float] = {}

    # --- what a test arranges ---------------------------------------------------------------

    def add_workout(
        self, garmin_id: int, start: datetime, seconds: int, *, file: bytes | None, **listed: object
    ) -> None:
        """A workout in the list, and its file as sent; None for one that has none.

        `listed` changes fields of its item by Garmin's names: `parentId`, `manualActivity`,
        `elapsedDuration`. The watch is on UTC unless `startTimeLocal` says otherwise.
        """
        written = f"{start:%Y-%m-%d %H:%M:%S}"
        self._listed[garmin_id] = payloads.listed() | {
            "activityId": garmin_id,
            "beginTimestamp": int(start.timestamp() * 1000),
            "startTimeGMT": written,
            "startTimeLocal": written,
            "duration": float(seconds),
            "elapsedDuration": float(seconds),
            "movingDuration": float(seconds),
            **listed,
        }
        self._starts[garmin_id] = start
        self._files[garmin_id] = file

    def add_night(
        self, day: date, *, sleep_seconds: int | None, hrv: int | None, resting: int | None
    ) -> None:
        """What Garmin has for a day; None for what it lacks."""
        self._nights[day] = _Night(sleep_seconds, hrv, resting)

    def fail(
        self,
        call: Call,
        status: int | None,
        *,
        garmin_id: int | None = None,
        times: int | None = None,
    ) -> None:
        """Answer a call with this status and no body, or not at all when it is None.

        Every time, or the next `times`; 0 ends it. `garmin_id` is for the file of one workout.
        """
        assert garmin_id is None or call == "file", "only a file has an id"
        self._faults[call, garmin_id] = _Fault(status, times)

    def slow(self, garmin_id: int, seconds: float) -> None:
        """Make the file of one workout take this long, a part of it before each piece."""
        self._slow[garmin_id] = seconds

    # --- what stands in for the application's two hooks -------------------------------------

    def ask(self, key: SecretStr) -> tuple[Answer, Token | None]:
        """Ask for a token, one that lasts a day from `now`."""
        return request_token(key, transport=httpx2.MockTransport(self.handle))

    def open(self, token: SecretStr) -> GarminReads:
        self.opened_with.append(token)
        return GarminReads(
            token, transport=httpx2.MockTransport(self.handle), wait=self.wait, clock=self.clock
        )

    def clock(self) -> float:
        return self._seconds

    def wait(self, seconds: float) -> None:
        self._seconds += seconds

    # --- the answers ------------------------------------------------------------------------

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        path, params = request.url.path, request.url.params
        if request.method == "POST" and path == _TOKEN:
            return self._told("token") or httpx2.Response(200, text=self._a_token())
        if request.method != "GET":
            self._violation(f"{request.method} {path}: the application only reads")
        # The token itself is never told, made up as it is.
        if request.headers.get("authorization") not in [
            f"Bearer {token.get_secret_value()}" for token in self.opened_with
        ]:
            self._violation(f"{path}: not with a token the reads were opened with")
        if path == _LIST:
            return self._told("list") or self._page(params)
        if file := _FILE.fullmatch(path):
            garmin_id = int(file["id"])
            return self._told("file", garmin_id) or self._file(garmin_id)
        if path == _SLEEP:
            return self._told("sleep") or httpx2.Response(
                200,
                json=[
                    payloads.night(day, sleepTimeSeconds=night.sleep_seconds)
                    for day, night in self._between(params["startDate"], params["endDate"])
                    if night.sleep_seconds is not None
                ],
            )
        if hrv := _HRV.fullmatch(path):
            values = {
                day: (night.hrv, night.hrv + 20, night.hrv)
                for day, night in self._between(hrv["first"], hrv["last"])
                if night.hrv is not None
            }
            return self._told("hrv") or httpx2.Response(200, json=payloads.hrv(values=values))
        if path != _SUMMARIES:
            self._violation(f"{path}: not a call Garmin knows")
        resting = {
            day: night.resting
            for day, night in self._between(params["startDate"], params["endDate"])
        }
        return self._told("summaries") or httpx2.Response(200, json=payloads.summaries(resting))

    def _violation(self, sentence: str) -> NoReturn:
        self.violations.append(sentence)
        raise AssertionError(sentence)

    def _told(self, call: Call, garmin_id: int | None = None) -> httpx2.Response | None:
        """Write the call down, and answer the fault it meets, if any."""
        self.requests.append(call if garmin_id is None else f"{call} {garmin_id}")
        for key in dict.fromkeys(((call, garmin_id), (call, None))):
            fault = self._faults.get(key)
            if fault is None or fault.left == 0:
                continue
            if fault.left is not None:
                fault.left -= 1
            if fault.status is None:
                raise httpx2.ReadTimeout("made up")
            return httpx2.Response(fault.status)
        return None

    def _a_token(self) -> str:
        return payloads.jwt({"exp": int((self.now + timedelta(days=1)).timestamp())})

    def _page(self, params: httpx2.QueryParams) -> httpx2.Response:
        """One page of the workouts whose local start is in the days, newest first."""
        newest_first = sorted(self._listed, key=lambda one: self._starts[one], reverse=True)
        items = [
            self._listed[one]
            for one in newest_first
            if params["startDate"] <= self._listed[one]["startTimeLocal"][:10] <= params["endDate"]
        ]
        at = int(params["start"])
        return httpx2.Response(200, json=items[at : at + int(params["limit"])])

    def _file(self, garmin_id: int) -> httpx2.Response:
        seconds = self._slow.get(garmin_id, 0.0)
        data = self._files.get(garmin_id)
        if data is None:
            self.wait(seconds)
            return httpx2.Response(404)
        return httpx2.Response(200, stream=_Slowly(self, data, seconds))

    def _between(self, first: str, last: str) -> list[tuple[date, _Night]]:
        return [
            (day, night)
            for day, night in sorted(self._nights.items())
            if first <= day.isoformat() <= last
        ]


class _Slowly(httpx2.SyncByteStream):
    """A body in pieces, the clock moving before each."""

    def __init__(self, garmin: FakeGarmin, data: bytes, seconds: float) -> None:
        self._garmin = garmin
        self._data = data
        self._seconds = seconds

    def __iter__(self) -> Iterator[bytes]:
        size = -(-len(self._data) // _PIECES) or 1
        for number in range(_PIECES):
            self._garmin.wait(self._seconds / _PIECES)
            yield self._data[number * size : (number + 1) * size]
