"""Garmin's Personal API: its door, and the reads behind it (spec 7.5).

A personal key buys an access token that lasts a day, but not from every server: some hosts
are refused, whatever the key. `ask_for_a_token` asks once, answers what came of it and
throws the token away; `app.ingestion.garmin_tries` decides when it is asked.
`request_token` asks the same way and keeps the token, and `GarminReads` reads with it: the
list of workouts, the file of one, and the daily values of sleep, HRV and resting heart rate.

- Every request is sent once. The first failure is the caller's to stop at.
- Only the fields named here are read. A listed workout comes with coordinates, a place, its
  owner's name and pictures: they are dropped where the answer is parsed.
- Neither the key, the token nor the body of a reply reaches an error or a log.

The addresses, parameters and fields are those of Garmin's own description. What a 401, an
empty 500 and a 429 mean, that a list of more than about 45 workouts fails, and that a workout
typed by hand has no file (404) are reported by users, not by Garmin (**Verify**).
"""

import base64
import re
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from types import TracebackType
from typing import Annotated, Any, Literal, Self

import httpx2
from pydantic import BaseModel, ConfigDict, Field, SecretStr, TypeAdapter, ValidationError

from app.ingestion.intervals import USER_AGENT

_HOST = "https://personal.connectapi.garmin.com"
_ADDRESS = f"{_HOST}/personalapitoken-service/personal-api/personal-api-key/token"

type Outcome = Literal["granted", "wrong_key", "refused", "rate_limited", "unreachable", "other"]

# Visible ASCII, the only characters a key or a token can have in a header as it was given.
_A_KEY = re.compile(r"[!-~]+")
# A token is a JWT: three parts of base64url. Anything else with a 200 is no token.
_A_TOKEN = re.compile(rb"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


@dataclass(frozen=True)
class Answer:
    """What came of one request."""

    outcome: Outcome
    # None when nothing was answered.
    status_code: int | None


@dataclass(frozen=True)
class Token:
    """An access token, and when it ends."""

    value: SecretStr
    # The token's own `exp`, read without checking its signature: it is Garmin's to check.
    expires_at: datetime


def ask_for_a_token(key: SecretStr, *, transport: httpx2.BaseTransport | None = None) -> Answer:
    """Ask for a token once, and throw it away. Never asks again, whatever comes back."""
    return request_token(key, transport=transport)[0]


def request_token(
    key: SecretStr, *, transport: httpx2.BaseTransport | None = None
) -> tuple[Answer, Token | None]:
    """Ask for a token once. Never asks again, whatever comes back.

    The token is None unless it was granted, and also when it was and its end cannot be read.
    """
    # Checked before a request is built: the library's own error for a character it cannot
    # send holds the key.
    if _A_KEY.fullmatch(key.get_secret_value()) is None:
        return Answer("wrong_key", None), None
    with httpx2.Client(
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "*/*",
            "Authorization": f"ApiKey {key.get_secret_value()}",
        },
        timeout=httpx2.Timeout(10.0, read=15.0),
        follow_redirects=False,
        transport=transport,
    ) as http:
        try:
            response = http.post(_ADDRESS)
        except httpx2.RequestError:
            return Answer("unreachable", None), None
    answer = Answer(_outcome(response), response.status_code)
    return answer, _token(response.content.strip()) if answer.outcome == "granted" else None


class _Claims(BaseModel):
    """What a token says of itself, of which only its end is read."""

    exp: Annotated[float, Field(strict=True, allow_inf_nan=False)]


def _token(jwt: bytes) -> Token | None:
    payload = jwt.split(b".")[1]
    try:
        claims = _Claims.model_validate_json(
            base64.urlsafe_b64decode(payload + b"=" * (-len(payload) % 4))
        )
        expires_at = datetime.fromtimestamp(claims.exp, UTC)
    except ValueError, OverflowError, OSError:
        return None
    return Token(SecretStr(jwt.decode("ascii")), expires_at)


def _outcome(response: httpx2.Response) -> Outcome:
    status = response.status_code
    if status == 200 and _A_TOKEN.fullmatch(response.content.strip()):
        return "granted"
    if status == 401:
        return "wrong_key"
    if status == 429:
        return "rate_limited"
    if status == 500 and not response.content:
        return "refused"
    if 500 <= status <= 599:
        return "unreachable"
    return "other"


# --- the reads --------------------------------------------------------------------------

type ErrorKind = Literal["unauthorized", "rate_limited", "unreachable", "too_large", "other"]


class GarminError(Exception):
    """A read that gave nothing usable. It says its kind and the status, and nothing else."""

    def __init__(
        self, kind: ErrorKind, status_code: int | None, fields: tuple[str, ...] = ()
    ) -> None:
        answered = "no answer" if status_code is None else f"HTTP {status_code}"
        super().__init__(f"Garmin: {kind}, {answered}")
        self.kind: ErrorKind = kind
        # None when nothing was answered.
        self.status_code = status_code
        # Garmin's names of the fields that did not fit, where an answer did not. Never a value.
        self.fields = fields


@dataclass(frozen=True)
class ListedActivity:
    """One workout of Garmin's list, or one leg of a workout of several sports."""

    garmin_id: int
    start: datetime  # UTC
    elapsed_seconds: int | None
    # Garmin's own name for the sport, empty when it gives none.
    type_key: str
    # Typed by hand rather than recorded.
    manual: bool
    # The workout this one is a leg of.
    parent_id: int | None
    # The watch's running time, and the time spent moving.
    timer_seconds: int | None = None
    moving_seconds: int | None = None


@dataclass(frozen=True)
class SleepNight:
    seconds: int | None  # without naps
    nap_seconds: int | None
    # Garmin's names of its scores, and their values.
    scores: Mapping[str, int]


@dataclass(frozen=True)
class HrvNight:
    last_night_avg: int | None
    five_minute_high: int | None
    weekly_avg: int | None


class _Read(BaseModel):
    """A part of an answer: the fields named, any of which may be missing, and no other."""

    model_config = ConfigDict(extra="ignore", allow_inf_nan=False, hide_input_in_errors=True)


class _ActivityType(_Read):
    typeKey: str | None = None


class _Listed(_Read):
    activityId: int | None = None
    parentId: int | None = None
    # Milliseconds since 1970, up to the last year a datetime holds.
    beginTimestamp: Annotated[int, Field(ge=0, lt=253_402_300_800_000)] | None = None
    startTimeGMT: datetime | None = None
    elapsedDuration: float | None = None
    duration: float | None = None
    movingDuration: float | None = None
    activityType: _ActivityType | None = None
    manualActivity: bool | None = None
    isManualActivity: bool | None = None


class _Sleep(_Read):
    calendarDate: date | None = None
    sleepTimeSeconds: int | None = None
    napTimeSeconds: int | None = None
    sleepScores: dict[str, Any] | None = None


class _Hrv(_Read):
    calendarDate: date | None = None
    lastNightAvg: int | None = None
    lastNight5MinHigh: int | None = None
    weeklyAvg: int | None = None


class _HrvRange(_Read):
    # Asked for by name, so that an answer that is something else is not read as no nights.
    hrvSummaries: list[_Hrv] | None


class _HeartRate(_Read):
    restingHeartRate: int | None = None


class _SummaryHeartRate(_Read):
    restingValue: int | None = None


class _Summary(_Read):
    calendarDate: date | None = None
    heartRate: _SummaryHeartRate | None = None


class _Summaries(_Read):
    data: list[_Summary] | None


_LIST = TypeAdapter(list[_Listed])
_NIGHTS = TypeAdapter(list[_Sleep])
_HRV = TypeAdapter(_HrvRange)
_HEART_RATE = TypeAdapter(_HeartRate)
_SUMMARIES = TypeAdapter(_Summaries)

_JSON = "application/json"
# Garmin gives a file only to a request that names its type.
_ZIP = "application/x-zip-compressed, application/zip, application/octet-stream"

# Most days a request. Garmin says 31 for sleep. It says none for HRV and a year for the
# summaries, which users saw fail well before that; 28 days worked for both.
_SLEEP_DAYS = 31
_HRV_DAYS = 28
_SUMMARY_DAYS = 28

# Fifty pages in one read is a list that does not end.
_MOST_PAGES = 50

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class GarminReads:
    """The reads of one token. Each request is sent once, and a failure is a `GarminError`."""

    # Garmin's own default of 99 is reported to fail.
    PAGE = 20
    GAP_SECONDS = 1.0
    LARGEST_ANSWER_BYTES = 12 * 1024 * 1024

    def __init__(
        self,
        token: SecretStr,
        *,
        transport: httpx2.BaseTransport | None = None,
        wait: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        # The library's own error for a character it cannot send holds the token.
        if _A_KEY.fullmatch(token.get_secret_value()) is None:
            raise ValueError("a token holds visible ASCII only")
        self._http = httpx2.Client(
            base_url=_HOST,
            headers={
                "User-Agent": USER_AGENT,
                "Authorization": f"Bearer {token.get_secret_value()}",
            },
            timeout=httpx2.Timeout(10.0, read=30.0),
            follow_redirects=False,
            transport=transport,
        )
        self._wait = wait
        self._clock = clock
        self._last_began: float | None = None
        # How many were sent, answered or not.
        self.requests = 0

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def activities(self, first: date, last: date) -> list[ListedActivity]:
        """The workouts whose local start is in the days, newest first, legs included.

        One without an id or a start is left out. One that a late upload pushed from a page
        onto the next is listed once.

        The end is an empty page, or one with nothing new. A short page is not one: whether
        legs count toward the limit is not known.
        """
        found: dict[int, ListedActivity] = {}
        seen: set[int] = set()
        for page in range(_MOST_PAGES):
            params = {
                "startDate": first.isoformat(),
                "endDate": last.isoformat(),
                "start": str(page * self.PAGE),
                "limit": str(self.PAGE),
                "excludeChildren": "false",
            }
            items = self._read(_LIST, "/activitylist-service/activities/search/activities", params)
            ids = {item.activityId for item in items or [] if item.activityId is not None}
            if items is None or ids <= seen:
                return list(found.values())
            seen |= ids
            for item in items:
                listed = _listed(item)
                if listed is not None:
                    found.setdefault(listed.garmin_id, listed)
        raise GarminError("other", 200)

    def activity_file(self, garmin_id: int, *, within: float | None = None) -> bytes | None:
        """The ZIP that holds the file of one workout, as sent; None when it has none.

        `within` is the most seconds a file may take, from the request to its last byte; one
        that takes longer is `unreachable`, with no status. A late refusal, or a late 404, is
        still what it says. The time is looked at as each part arrives, so silence is cut by
        the client's own limit of 30 seconds.
        """
        path = f"/download-service/files/activity/{garmin_id}"
        body = self._get(path, accept=_ZIP, nothing=404, within=within)
        if body == b"":
            raise GarminError("other", 200)
        return body

    def sleep(self, first: date, last: date) -> dict[date, SleepNight]:
        """The nights Garmin has in the days, both included, by its calendar date."""
        path = "/sleep-service/sleep/dailySleepSummariesByDate"
        return {
            night.calendarDate: SleepNight(
                seconds=night.sleepTimeSeconds,
                nap_seconds=night.napTimeSeconds,
                scores=_scores(night.sleepScores),
            )
            for start, end in _pieces(first, last, _SLEEP_DAYS)
            for night in self._read(_NIGHTS, path, _between(start, end)) or []
            if night.calendarDate is not None
        }

    def hrv(self, first: date, last: date) -> dict[date, HrvNight]:
        """The nights with an HRV in the days, both included, by Garmin's calendar date."""
        found: dict[date, HrvNight] = {}
        for start, end in _pieces(first, last, _HRV_DAYS):
            answer = self._read(_HRV, f"/hrv-service/hrv/daily/{start}/{end}")
            if answer is None:
                continue
            for night in answer.hrvSummaries or []:
                if night.calendarDate is not None:
                    found[night.calendarDate] = HrvNight(
                        last_night_avg=night.lastNightAvg,
                        five_minute_high=night.lastNight5MinHigh,
                        weekly_avg=night.weeklyAvg,
                    )
        return found

    def resting_heart_rate(self, day: date) -> int | None:
        """One day's resting heart rate, None when Garmin has none."""
        path = "/wellness-service/wellness/dailyHeartRate"
        answer = self._read(_HEART_RATE, path, {"date": day.isoformat()})
        return None if answer is None else answer.restingHeartRate

    def summary_resting(self, first: date, last: date) -> dict[date, int]:
        """The resting heart rate of the daily summaries, for the days that have one.

        Garmin says it is the lowest of the day where there is no resting one, and marks
        neither. On 2026-12-23 these and `resting_heart_rate` were both equal to
        Intervals.icu's on 90 of 90 days, and the summaries take fewer requests.
        """
        path = "/usersummary-service/v2/dailysummaries"
        answers = (
            self._read(_SUMMARIES, path, _between(start, end))
            for start, end in _pieces(first, last, _SUMMARY_DAYS)
        )
        return {
            day.calendarDate: day.heartRate.restingValue
            for answer in answers
            if answer is not None
            for day in answer.data or []
            if day.calendarDate is not None
            and day.heartRate is not None
            and day.heartRate.restingValue is not None
        }

    def _read[T](
        self, shape: TypeAdapter[T], path: str, params: Mapping[str, str] | None = None
    ) -> T | None:
        """The answer in its shape; None for a 204, which says there is nothing."""
        body = self._get(path, params, nothing=204)
        return None if body is None else _parse(shape, body)

    def _get(
        self,
        path: str,
        params: Mapping[str, str] | None = None,
        *,
        accept: str = _JSON,
        nothing: int | None = None,
        within: float | None = None,
    ) -> bytes | None:
        """The body of a 200, or None for the status that says there is nothing."""
        self._hold_the_gap()
        until = None if within is None else self._clock() + within
        self.requests += 1
        try:
            with self._http.stream("GET", path, params=params, headers={"Accept": accept}) as reply:
                # A status that is not 200 is an answer however late: a limit taken for a
                # silence would be gone past.
                if reply.status_code == nothing:
                    return None
                if reply.status_code != 200:
                    raise GarminError(_kind(reply.status_code), reply.status_code)
                self._hold_to(until)
                return self._body(reply, until)
        except httpx2.RequestError:
            pass
        # Raised out here so that the library's error, which holds the request and so the
        # token, is not carried along as its context.
        raise GarminError("unreachable", None)

    def _body(self, reply: httpx2.Response, until: float | None) -> bytes:
        """The whole body, not read past the most it may be, nor past the time it has."""
        said = reply.headers.get("Content-Length", "")
        if said.isdecimal() and int(said) > self.LARGEST_ANSWER_BYTES:
            raise GarminError("too_large", reply.status_code)
        body = bytearray()
        for piece in reply.iter_bytes():
            self._hold_to(until)
            body += piece
            if len(body) > self.LARGEST_ANSWER_BYTES:
                raise GarminError("too_large", reply.status_code)
        # The end may come well after the last piece.
        self._hold_to(until)
        return bytes(body)

    def _hold_to(self, until: float | None) -> None:
        if until is not None and self._clock() > until:
            raise GarminError("unreachable", None)

    def _hold_the_gap(self) -> None:
        """Wait for what is left of the second since the request before began."""
        if self._last_began is not None:
            left = self._last_began + self.GAP_SECONDS - self._clock()
            if left > 0:
                self._wait(left)
        self._last_began = self._clock()


def _kind(status: int) -> ErrorKind:
    if status == 401:
        return "unauthorized"
    if status == 429:
        return "rate_limited"
    # A 500 also stands for a range or a page too large, so it does not say Garmin is away.
    if 501 <= status <= 599:
        return "unreachable"
    return "other"


def _parse[T](shape: TypeAdapter[T], body: bytes) -> T:
    try:
        return shape.validate_json(body)
    except ValidationError as error:
        # Of each place, only the names: no input, and no number of an item in a list.
        places = error.errors(include_url=False, include_context=False, include_input=False)
        fields = {part for place in places for part in place["loc"] if isinstance(part, str)}
    # Out here for the same reason as in `_get`: that error knows the body.
    raise GarminError("other", 200, tuple(sorted(fields)))


def _listed(item: _Listed) -> ListedActivity | None:
    if item.beginTimestamp is not None:
        start = _EPOCH + timedelta(milliseconds=item.beginTimestamp)
    elif item.startTimeGMT is not None:
        # Written without an offset, in UTC as its name says.
        start = item.startTimeGMT.replace(tzinfo=UTC)
    else:
        return None
    if item.activityId is None:
        return None
    return ListedActivity(
        garmin_id=item.activityId,
        start=start,
        elapsed_seconds=_whole(item.elapsedDuration),
        type_key=(item.activityType and item.activityType.typeKey) or "",
        manual=bool(item.manualActivity or item.isManualActivity),
        parent_id=item.parentId,
        timer_seconds=_whole(item.duration),
        moving_seconds=_whole(item.movingDuration),
    )


def _whole(seconds: float | None) -> int | None:
    return None if seconds is None else round(seconds)


def _scores(scores: Mapping[str, Any] | None) -> dict[str, int]:
    """The scores that have a whole number for a value."""
    values = {
        name: score.get("value")
        for name, score in (scores or {}).items()
        if isinstance(score, dict)
    }
    # Not `isinstance`: true and false are ints to it.
    return {name: value for name, value in values.items() if type(value) is int}


def _pieces(first: date, last: date, days: int) -> Iterator[tuple[date, date]]:
    """The days from `first` to `last`, both included, cut into runs of at most `days`."""
    while first <= last:
        end = min(first + timedelta(days=days - 1), last)
        yield first, end
        first = end + timedelta(days=1)


def _between(first: date, last: date) -> dict[str, str]:
    return {"startDate": first.isoformat(), "endDate": last.isoformat()}
