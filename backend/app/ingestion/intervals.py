"""Client for the Intervals.icu REST API (spec 7.1 and 14.2).

It reads activities, wellness and settings, and it can write events on the
athlete's calendar. In the application only the publisher calls the writes
(`app.publishing.publish`, step 13 of stage 2), and only two of them: the upsert
matched on `external_id` and the delete by id. The probe of spec 14.2, run by
hand, calls the others.

- Personal API key: HTTP Basic with the literal user name `API_KEY`.
- Athlete id `0` in a path means "the athlete this key belongs to".
- Rate limits: the client records what the response headers report and, on a
  429 to a read, waits only when the server says how long and the wait is short.
  It never retries blindly, and it retries nothing else: the sync that uses it is
  idempotent and runs again on its own schedule (spec 7.2).
- Writes are off unless the client is built with `allow_writes=True`, which
  `with_key` takes from ALLOW_INTERVALS_WRITES, whatever the key (spec 14.2). Until
  then every request that is not a GET is refused before it is sent.
- A write is sent once and never again by the client: not on a 429, not after a
  timeout, not on a server error. When a write ends in IntervalsUnavailable, it is
  not known whether it was applied.
- Errors carry a path and a status, never a response body or a request body:
  bodies are health data, and errors end up in logs (spec 5.6). A read's errors
  name the path alone; a write's name the method as well.
- The calls that change every event of a period are never made. They are the
  by-id paths without the id, so an event id is checked before a path is built.
"""

import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from types import TracebackType
from typing import Any, Literal, Self

import httpx2
from pydantic import SecretStr, TypeAdapter, ValidationError

from app.ingestion.schemas import (
    Activity,
    ActivityIntervals,
    ActivityPositions,
    ActivityPowerCurves,
    ActivityStream,
    Athlete,
    Event,
    EventToSend,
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
    """The API key was rejected: a 401, or a 403, as `status_code` says."""

    def __init__(self, path: str, status_code: int) -> None:
        super().__init__(f"{path}: HTTP {status_code}, the API key was not accepted")
        self.status_code = status_code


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
    """No usable answer: network failure, timeout or a server error.

    For a write, it means it is not known whether the write was applied.
    """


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
_INTERVALS = TypeAdapter(ActivityIntervals)
_EVENTS = TypeAdapter(list[Event])
_EVENT = TypeAdapter(Event)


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
    def with_key(cls, settings: Settings, key: SecretStr) -> Self:
        """The client that uses `key`, an account's (spec 5.6). Whether it may write is the
        host's to say, for every account alike."""
        return cls(key.get_secret_value(), allow_writes=settings.allow_intervals_writes)

    @classmethod
    def from_settings(cls, settings: Settings) -> Self:
        """The client of a command: its key is the environment's, the owner's."""
        if settings.intervals_api_key is None:
            raise IntervalsNotConfigured("INTERVALS_API_KEY is not set")
        return cls.with_key(settings, settings.intervals_api_key)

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

    def get_activity_positions(self, activity_id: str) -> ActivityPositions:
        """The times and the positions of one activity, whatever shape they come in.

        Whether positions come at all is not yet known (spec 7.1, **Verify**): the probe
        `check --positions` asks, and nothing else does. The sync never asks for them.
        """
        path = f"/activity/{activity_id}/streams"
        return ActivityPositions.from_reply(self._get(path, {"types": "time,latlng"}))

    def get_activity_intervals(self, activity_id: str) -> ActivityIntervals:
        """The intervals Intervals.icu drew in one activity, and its groups of them.

        What they are for a pool swim, its laps, its lengths or something else, is
        not yet known (spec 7.1, **Verify**): the probe `check --laps` asks.
        """
        path = f"/activity/{activity_id}/intervals"
        return _parse(_INTERVALS, self._get(path), path)

    def get_activity_file(self, activity_id: str, *, max_bytes: int) -> bytes:
        """The file one activity came from, as Intervals.icu gives it back.

        A plain FIT each time so far, on 97 activities of Garmin's and Zwift's (spec
        7.1); another format was not seen and may come. A file longer than `max_bytes`, counted
        after any packing made for the way here, is not read to its end and is
        IntervalsUnexpectedResponse, as is any success but a 200.
        """
        path = f"/activity/{activity_id}/file"
        response = self._read(path, accept="*/*", stream=True)
        try:
            if response.status_code != 200:
                raise IntervalsUnexpectedResponse(f"{path}: HTTP {response.status_code}")
            return _up_to(max_bytes, response, path)
        finally:
            response.close()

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

    # --- writes (spec 14.2): each is sent once, and only by a client allowed to write ---

    def upsert_events(
        self, events: Sequence[EventToSend], *, match: Literal["external_id", "uid"]
    ) -> list[Event]:
        """Create the events, or update those that match on `external_id` or on `uid`.

        The API's three flags are always sent, written out. Every event must carry
        what it is matched on, or nothing is sent. Returns one event per event
        created or updated. Never sent twice: IntervalsUnavailable means it is not
        known whether the events were written.
        """
        if match not in ("external_id", "uid"):
            raise ValueError("events are matched on external_id or on uid")
        if not events:
            return []
        for event in events:
            if not getattr(event, match):
                raise ValueError(f"every event must carry its {match} to be matched on it")
        path = f"/athlete/{self._athlete_id}/events/bulk"
        params = {
            "upsert": "true" if match == "external_id" else "false",
            "upsertOnUid": "true" if match == "uid" else "false",
            "updatePlanApplied": "false",
        }
        body = [event.to_payload() for event in events]
        response = self._write("POST", path, params=params, body=body)
        where = f"POST {path}"
        return _parse(_EVENTS, _json(response, where), where)

    def delete_events_by_external_id(self, external_ids: Sequence[str]) -> int:
        """Delete the events with these external ids; returns how many were deleted.

        Events that do not exist are ignored by the API. IntervalsUnavailable means
        it is not known whether anything was deleted.
        """
        if isinstance(external_ids, str):
            raise ValueError("external ids must be given as a list, not as one string")
        for external_id in external_ids:
            if not isinstance(external_id, str) or not external_id:
                raise ValueError("an external id must be a string that is not empty")
        return self._bulk_delete([{"external_id": external_id} for external_id in external_ids])

    def delete_events_by_id(self, event_ids: Sequence[int]) -> int:
        """Delete the events with these ids; returns how many were deleted.

        Events that do not exist are ignored by the API. IntervalsUnavailable means
        it is not known whether anything was deleted.
        """
        return self._bulk_delete([{"id": _event_id(event_id)} for event_id in event_ids])

    def update_event(self, event_id: int, event: EventToSend) -> Event:
        """Replace what one event says; returns the event as the API now has it.

        IntervalsUnavailable means it is not known whether the event was changed.
        """
        path = f"/athlete/{self._athlete_id}/events/{_event_id(event_id)}"
        response = self._write("PUT", path, body=event.to_payload())
        where = f"PUT {path}"
        return _parse(_EVENT, _json(response, where), where)

    def delete_event(self, event_id: int) -> None:
        """Delete one event. Any success will do; what the reply holds is not read.

        No query is ever sent: not `others`, which deletes the events added at the
        same time, and not `notBefore`. IntervalsUnavailable means it is not known
        whether the event was deleted.
        """
        path = f"/athlete/{self._athlete_id}/events/{_event_id(event_id)}"
        self._write("DELETE", path)

    def _bulk_delete(self, entries: list[dict[str, Any]]) -> int:
        # Each entry holds one key: given both, the API would use external_id.
        if not entries:
            return 0
        path = f"/athlete/{self._athlete_id}/events/bulk-delete"
        where = f"PUT {path}"
        reply = _json(self._write("PUT", path, body=entries), where)
        deleted = reply.get("eventsDeleted") if isinstance(reply, dict) else None
        if isinstance(deleted, bool) or not isinstance(deleted, int):
            raise IntervalsUnexpectedResponse(f"{where}: the reply has no eventsDeleted count")
        return deleted

    # --- transport ---------------------------------------------------------------

    def _get(self, path: str, params: Mapping[str, str] | None = None) -> Any:
        """A read of a JSON reply."""
        return _json(self._read(path, params), path)

    def _read(
        self,
        path: str,
        params: Mapping[str, str] | None = None,
        *,
        accept: str | None = None,
        stream: bool = False,
    ) -> httpx2.Response:
        """A read. On a 429 with a short wait it waits and asks once more.

        With `stream` the reply's body is still to be read, and the caller closes the
        reply; one that ends in an error here is closed here.
        """
        response = self._send("GET", path, params=params, accept=accept, stream=stream)
        if response.status_code == 429:
            response.close()
            wait = _retry_after_seconds(response)
            if wait is None or wait > self._max_wait_seconds:
                raise IntervalsRateLimited(path, wait)
            self._sleep(wait)
            response = self._send("GET", path, params=params, accept=accept, stream=stream)
            if response.status_code == 429:
                response.close()
                raise IntervalsRateLimited(path, _retry_after_seconds(response))
        if response.status_code >= 400:
            response.close()
        _check_status(response, path)
        return response

    def _write(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str] | None = None,
        body: Any = None,
    ) -> httpx2.Response:
        """A write, sent once and never again by this client.

        Not on a 429 (the wait is handed to the caller at once), not after a
        timeout, not on a server error. IntervalsUnavailable from a write means
        it is not known whether the write was applied. Only a 2xx is a success;
        any other status that is not an error above is IntervalsUnexpectedResponse.
        """
        where = f"{method} {path}"
        response = self._send(method, path, params=params, body=body)
        if response.status_code == 429:
            raise IntervalsRateLimited(where, _retry_after_seconds(response))
        _check_status(response, where)
        # Only 200 to 299 is a success for a write: a 1xx or a 3xx (not followed)
        # does not say the write was done.
        if not 200 <= response.status_code < 300:
            raise IntervalsUnexpectedResponse(f"{where}: HTTP {response.status_code}")
        return response

    def _send(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str] | None = None,
        body: Any = None,
        accept: str | None = None,
        stream: bool = False,
    ) -> httpx2.Response:
        # A read's errors name the path alone, as they always have: the sync stores
        # them as its last failure. A write's name the method as well.
        where = path if method == "GET" else f"{method} {path}"
        # Every failure of a request becomes IntervalsUnavailable: a transport error,
        # and also a reply that could not be decoded or too many redirects. For a
        # write, each means it was perhaps sent and it is not known whether it was
        # applied. Only the class's name is kept, raised after the `except` block.
        failure: str | None = None
        try:
            request = self._http.build_request(
                method,
                path,
                params=params,
                json=body,
                headers=None if accept is None else {"Accept": accept},
            )
            response = self._http.send(request, stream=stream)
        except httpx2.RequestError as error:
            failure = type(error).__name__
        if failure is not None:
            raise IntervalsUnavailable(f"{where}: {failure}")
        self.rate_limit = _rate_limit_status(response) or self.rate_limit
        return response


def _check_status(response: httpx2.Response, where: str) -> None:
    """Raise for an answer that is not a success; a 429 is handled before this."""
    status = response.status_code
    if status in (401, 403):
        raise IntervalsAuthError(where, status)
    if status >= 500:
        raise IntervalsUnavailable(f"{where}: HTTP {status}")
    if status >= 400:
        raise IntervalsRequestError(where, status)


def _up_to(max_bytes: int, response: httpx2.Response, where: str) -> bytes:
    """The body of a reply still to be read, in pieces, and never more than `max_bytes`."""
    pieces: list[bytes] = []
    size = 0
    failure: str | None = None
    try:
        for piece in response.iter_bytes():
            size += len(piece)
            if size > max_bytes:
                break
            pieces.append(piece)
    except httpx2.RequestError as error:
        # Cut on its way, or packed in a way that cannot be undone.
        failure = type(error).__name__
    if failure is not None:
        raise IntervalsUnavailable(f"{where}: {failure}")
    if size > max_bytes:
        raise IntervalsUnexpectedResponse(f"{where}: the file is over {max_bytes} bytes")
    return b"".join(pieces)


def _json(response: httpx2.Response, where: str) -> Any:
    # Each error in this module is raised after its `except` block has ended, not
    # inside it. Raised inside, the original exception stays attached as context,
    # and those originals hold the response body or the rejected values.
    try:
        return response.json()
    except ValueError:
        pass
    raise IntervalsUnexpectedResponse(f"{where}: the reply is not JSON")


def _event_id(value: object) -> int:
    """An event id, checked before it goes into a path or a delete entry.

    The calls that change every event of a period are the by-id paths without
    the id, so anything but a positive whole number is refused here.
    """
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("an event id must be a positive whole number")
    return value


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
