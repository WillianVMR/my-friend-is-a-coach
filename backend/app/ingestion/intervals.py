"""Client for the Intervals.icu REST API (spec 7.1). Read-only so far.

- Personal API key: HTTP Basic with the literal user name `API_KEY`.
- Athlete id `0` in a path means "the athlete this key belongs to".
- Rate limits: the client records what the response headers report and, on a
  429, waits only when the server says how long and the wait is short. It never
  retries blindly, and it retries nothing else: the sync that uses it is
  idempotent and runs again on its own schedule (spec 7.2).
- Errors carry a path and a status, never a response body: bodies are health
  data, and errors end up in logs (spec 5.6).
- Writes are off unless the client is built with `allow_writes=True`, which
  `from_settings` takes from ALLOW_INTERVALS_WRITES (spec 14.2). Until then every
  request that is not a GET is refused before it is sent.
"""

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from types import TracebackType
from typing import Any, Self

import httpx2
from pydantic import TypeAdapter, ValidationError

from app.ingestion.schemas import (
    Activity,
    ActivityPowerCurves,
    ActivityStream,
    Athlete,
    Event,
    SportSettings,
    WellnessDay,
)
from app.settings import Settings

BASE_URL = "https://intervals.icu/api/v1"

# Cloudflare, in front of Intervals.icu, may challenge a library's default user
# agent. This one names neither the athlete nor the project.
USER_AGENT = "training-engine/0.1"

# A 429 that asks for a longer wait than this is passed to the caller instead.
DEFAULT_MAX_WAIT_SECONDS = 60.0


class IntervalsError(Exception):
    """Any failure talking to Intervals.icu."""


class IntervalsNotConfigured(IntervalsError):
    """No API key is set."""


class IntervalsAuthError(IntervalsError):
    """The API key was rejected."""


class IntervalsRateLimited(IntervalsError):
    """Over the rate limit. `retry_after_seconds` is None when the server did not say."""

    def __init__(self, path: str, retry_after_seconds: int | None) -> None:
        wait = "an unknown time" if retry_after_seconds is None else f"{retry_after_seconds} s"
        super().__init__(f"{path}: rate limited, retry after {wait}")
        self.retry_after_seconds = retry_after_seconds


class IntervalsRequestError(IntervalsError):
    """The API refused the request (a 4xx other than auth and rate limit)."""

    def __init__(self, path: str, status_code: int) -> None:
        super().__init__(f"{path}: HTTP {status_code}")
        self.status_code = status_code


class IntervalsUnavailable(IntervalsError):
    """No usable answer: network failure, timeout or a server error."""


class IntervalsUnexpectedResponse(IntervalsError):
    """The answer did not have the shape this client understands."""


class IntervalsWritesOff(IntervalsError):
    """A request that is not a read, refused before it was sent (ALLOW_INTERVALS_WRITES)."""

    def __init__(self, method: str, path: str) -> None:
        super().__init__(
            f"{method} {path}: writes to Intervals.icu are off (ALLOW_INTERVALS_WRITES)"
        )
        self.method = method
        self.path = path


@dataclass(frozen=True)
class RateLimitStatus:
    """What the last response reported: the rolling 15-minute window and the day."""

    window_limit: int
    window_remaining: int
    daily_limit: int
    daily_remaining: int


_ACTIVITIES = TypeAdapter(list[Activity])
_WELLNESS = TypeAdapter(list[WellnessDay])
_STREAMS = TypeAdapter(list[ActivityStream])
_SPORT_SETTINGS = TypeAdapter(list[SportSettings])
_ATHLETE = TypeAdapter(Athlete)
_POWER_CURVES = TypeAdapter(ActivityPowerCurves)
_EVENTS = TypeAdapter(list[Event])


class IntervalsClient:
    def __init__(
        self,
        api_key: str,
        *,
        athlete_id: str = "0",
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        max_wait_seconds: float = DEFAULT_MAX_WAIT_SECONDS,
        allow_writes: bool = False,
    ) -> None:
        self._athlete_id = athlete_id
        self._sleep = sleep
        self._max_wait_seconds = max_wait_seconds
        self._allow_writes = allow_writes
        # Every request this client makes goes through this one object, so the wall
        # against writes sits on it: a request hook runs just before a request is
        # sent, and what it raises reaches the caller as it is.
        self._http = httpx2.Client(
            base_url=BASE_URL,
            auth=httpx2.BasicAuth("API_KEY", api_key),
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            timeout=httpx2.Timeout(10.0, read=30.0),
            transport=transport,
            event_hooks={"request": [] if allow_writes else [_refuse_writes]},
        )
        self.rate_limit: RateLimitStatus | None = None

    @classmethod
    def from_settings(cls, settings: Settings) -> Self:
        if settings.intervals_api_key is None:
            raise IntervalsNotConfigured("INTERVALS_API_KEY is not set")
        return cls(
            settings.intervals_api_key.get_secret_value(),
            allow_writes=settings.allow_intervals_writes,
        )

    @property
    def writes_allowed(self) -> bool:
        """True only when the client was built to send requests other than reads."""
        return self._allow_writes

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

    # --- endpoints ---------------------------------------------------------------

    def get_athlete(self) -> Athlete:
        path = f"/athlete/{self._athlete_id}"
        return _parse(_ATHLETE, self._get(path), path)

    def list_activities(self, *, oldest: date, newest: date) -> list[Activity]:
        """Activities whose local start date is in the range, newest first."""
        path = f"/athlete/{self._athlete_id}/activities"
        params = {"oldest": oldest.isoformat(), "newest": newest.isoformat()}
        return _parse(_ACTIVITIES, self._get(path, params), path)

    def list_wellness(self, *, oldest: date, newest: date) -> list[WellnessDay]:
        """One record per local day in the range, both ends included."""
        path = f"/athlete/{self._athlete_id}/wellness"
        params = {"oldest": oldest.isoformat(), "newest": newest.isoformat()}
        return _parse(_WELLNESS, self._get(path, params), path)

    def get_activity_streams(
        self, activity_id: str, types: Sequence[str] | None = None
    ) -> list[ActivityStream]:
        """Per-second channels of one activity; all of them when `types` is None."""
        path = f"/activity/{activity_id}/streams"
        params = {"types": ",".join(types)} if types else None
        return _parse(_STREAMS, self._get(path, params), path)

    def list_activity_power_curves(
        self, athlete_id: str, *, oldest: date, newest: date, secs: Sequence[int]
    ) -> ActivityPowerCurves:
        """Each ride's best power at the given durations, for rides in the range.

        Intervals.icu's own figures, to compare ours against (spec 8.8). Unlike
        the other calls, this one refuses athlete `0` with a 403 even for the
        key's own athlete (seen on 2026-11-30), so it takes the athlete's id.
        """
        path = f"/athlete/{athlete_id}/activity-power-curves"
        params = {
            "oldest": oldest.isoformat(),
            "newest": newest.isoformat(),
            "type": "Ride",
            "secs": ",".join(str(duration) for duration in secs),
        }
        return _parse(_POWER_CURVES, self._get(path, params), path)

    def list_sport_settings(self) -> list[SportSettings]:
        """Thresholds and zones per sport, as set in Intervals.icu."""
        path = f"/athlete/{self._athlete_id}/sport-settings"
        return _parse(_SPORT_SETTINGS, self._get(path), path)

    def list_events(
        self,
        *,
        oldest: date,
        newest: date,
        category: Sequence[str] | None = None,
        fields: Sequence[str] | None = None,
    ) -> list[Event]:
        """Events on the athlete's calendar whose local day is in the range, both included.

        Both days are always sent: the API has defaults for them, which this client
        never relies on. `category` (such as WORKOUT) and `fields` (the field names
        to include; the API then also leaves out null values) are sent only when given.
        """
        path = f"/athlete/{self._athlete_id}/events"
        params = {"oldest": oldest.isoformat(), "newest": newest.isoformat()}
        if category:
            params["category"] = ",".join(category)
        if fields:
            params["fields"] = ",".join(fields)
        return _parse(_EVENTS, self._get(path, params), path)

    # --- transport ---------------------------------------------------------------

    def _get(self, path: str, params: Mapping[str, str] | None = None) -> Any:
        response = self._send(path, params)
        if response.status_code == 429:
            wait = _retry_after_seconds(response)
            if wait is None or wait > self._max_wait_seconds:
                raise IntervalsRateLimited(path, wait)
            self._sleep(wait)
            response = self._send(path, params)
            if response.status_code == 429:
                raise IntervalsRateLimited(path, _retry_after_seconds(response))

        status = response.status_code
        if status in (401, 403):
            raise IntervalsAuthError(f"{path}: HTTP {status}, the API key was not accepted")
        if status >= 500:
            raise IntervalsUnavailable(f"{path}: HTTP {status}")
        if status >= 400:
            raise IntervalsRequestError(path, status)

        # Each error below is raised after its `except` block has ended, not inside
        # it. Raised inside, the original exception stays attached as context, and
        # those originals hold the response body or the rejected values.
        try:
            return response.json()
        except ValueError:
            pass
        raise IntervalsUnexpectedResponse(f"{path}: the reply is not JSON")

    def _send(self, path: str, params: Mapping[str, str] | None) -> httpx2.Response:
        failure: str | None = None
        try:
            response = self._http.get(path, params=params)
        except httpx2.TransportError as error:
            failure = type(error).__name__
        if failure is not None:
            raise IntervalsUnavailable(f"{path}: {failure}")
        self.rate_limit = _rate_limit_status(response) or self.rate_limit
        return response


_BASE_PATH = httpx2.URL(BASE_URL).path.rstrip("/")


def _refuse_writes(request: httpx2.Request) -> None:
    """A request hook: refuse, before it is sent, any request that is not a read."""
    if request.method != "GET":
        # The path as the other errors give it, relative to the base URL, and
        # nothing else of the request: no query, no body.
        raise IntervalsWritesOff(request.method, request.url.path.removeprefix(_BASE_PATH))


def _parse[T](adapter: TypeAdapter[T], payload: Any, path: str) -> T:
    try:
        return adapter.validate_python(payload)
    except ValidationError as error:
        # Say where the reply went wrong, never what it contained.
        problems = [
            f"{'.'.join(str(part) for part in problem['loc']) or 'reply'} ({problem['type']})"
            for problem in error.errors(include_input=False, include_url=False)[:5]
        ]
    # Raised out here so the validation error, which holds the values, is not attached.
    raise IntervalsUnexpectedResponse(f"{path}: unexpected reply: {', '.join(problems)}")


def _retry_after_seconds(response: httpx2.Response) -> int | None:
    """The wait a 429 asks for, when it is given as a whole number of seconds."""
    value = response.headers.get("Retry-After", "")
    return int(value) if value.isdigit() else None


def _rate_limit_status(response: httpx2.Response) -> RateLimitStatus | None:
    """Parse `X-RateLimit-Limit: <15 min>,<day>` and the matching `-Remaining`."""
    try:
        window_limit, daily_limit = _pair(response.headers["X-RateLimit-Limit"])
        window_remaining, daily_remaining = _pair(response.headers["X-RateLimit-Remaining"])
    except KeyError, ValueError:
        return None
    return RateLimitStatus(window_limit, window_remaining, daily_limit, daily_remaining)


def _pair(value: str) -> tuple[int, int]:
    first, second = value.split(",")
    return int(first), int(second)
