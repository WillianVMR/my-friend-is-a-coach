"""A stand-in for the athlete's Intervals.icu calendar that keeps its events (spec 14.2).

`FakeIntervals` replays canned replies; this one holds events as a calendar does,
so a test can write, read back and see what is left. It imitates what the API's
public description says the events calls do (read on 2026-12-02), with made-up
ids, uids and stamps. Connect a client with `httpx2.MockTransport(calendar.handle)`,
or with `connect()`.

What the real service does with a personal API key is not known until the probe
of spec 14.2 has run. Where the description leaves a point open, the calendar takes
the hopeful reading by default and has a switch for the other.

It is test equipment: it never reaches the real service, and it holds no real data.
"""

import json
import re
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal, NoReturn, Self

import httpx2

from app.ingestion.intervals import IntervalsClient
from tests.ingestion import payloads
from tests.ingestion.fake import API_KEY

# What a request asks for, by the name of the client's call that makes it.
Call = Literal[
    "get_athlete", "list_events", "upsert_events", "bulk_delete", "update_event", "delete_event"
]

FIRST_EVENT_ID = 5001
# The made-up clock behind `updated`: it moves one second at every write of an event.
CLOCK_START = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)

# The fields every stored event has, null until something sets them. The real
# service has about sixty; these are the ones the application reads.
_EMPTY_EVENT: dict[str, Any] = {
    "id": None,
    "uid": None,
    "external_id": None,
    "oauth_client_id": None,
    "athlete_id": None,
    "category": None,
    "type": None,
    "name": None,
    "description": None,
    "start_date_local": None,
    "end_date_local": None,
    "indoor": None,
    "updated": None,
}

# What the server sets: never taken from what was sent.
_SERVER_FIELDS = frozenset(
    {"id", "athlete_id", "oauth_client_id", "updated", "moving_time", "icu_training_load"}
)

_ATHLETE_PATH = re.compile(r"/api/v1/athlete/(?P<athlete>[^/]+)(?P<rest>/.*)?")
_ONE_EVENT = re.compile(r"/events/(?P<id>[1-9][0-9]*)")
# A step of minutes: `- 10m 50-60%`. Not `- 400mtr`, `- 2h` or `- 3x8m`.
_STEP_OF_MINUTES = re.compile(r"-\s+(?P<minutes>[0-9]+)m(?=\s|$)")
_FLAGS = ("upsert", "upsertOnUid", "updatePlanApplied")

# What a garbled answer holds by default: not what any of the calls returns.
GARBLED: dict[str, Any] = {"made_up": "not what this call returns"}


@dataclass(frozen=True)
class Fault:
    """What goes wrong with one request; arranged with `fault_at` or `fault_every`.

    - `Fault.answer(status, headers=...)`: answered with that status (a 500, a 429
      with Retry-After, a 403, a 422); the request is not applied.
    - `Fault.before(error)`: the error (such as httpx2.ConnectError) is raised
      before the request is applied.
    - `Fault.cut(error)`: the request is applied, then the error (such as
      httpx2.ReadTimeout) is raised instead of the answer. The write landed and
      its answer was lost.
    - `Fault.garbled(body=..., text=...)`: the request is applied and answered 200
      with a body that is not what the call returns (`GARBLED`, or `text`).
    """

    kind: Literal["answer", "before", "cut", "garbled"]
    status: int = 200
    headers: Mapping[str, str] = field(default_factory=dict)
    error: httpx2.RequestError | None = None
    body: Any = None
    text: str | None = None

    @classmethod
    def answer(cls, status: int, *, headers: Mapping[str, str] | None = None) -> Self:
        return cls("answer", status=status, headers=dict(headers or {}))

    @classmethod
    def before(cls, error: httpx2.RequestError) -> Self:
        return cls("before", error=error)

    @classmethod
    def cut(cls, error: httpx2.RequestError) -> Self:
        return cls("cut", error=error)

    @classmethod
    def garbled(cls, body: Any = None, *, text: str | None = None) -> Self:
        return cls("garbled", body=GARBLED if body is None and text is None else body, text=text)


class FakeCalendar:
    """The athlete's Intervals.icu calendar, as its API describes it.

    Holds events as plain dicts, as the API returns them. Every request is kept in
    `requests`, in order. A call the application must never make is kept in
    `violations` and raised as AssertionError.

    Each switch is one way the real service may turn out to behave with a personal
    key; the defaults are the hopeful case, where everything matches:

    - `upsert_matches_external_id`: off, `upsert=true` always creates.
    - `bulk_delete_matches_external_id`: off, a bulk delete by external_id deletes
      nothing and answers `eventsDeleted` 0.
    - `keeps_external_id`: off, a written event's external_id is dropped (null).
    - `upsert_matches_uid`: off, `upsertOnUid=true` always creates.
    - `keeps_sent_uid`: off, a new event gets a uid the server makes, whatever was sent.
    - `keeps_indoor`: off, a written event's `indoor` is dropped (null).
    - `answers_duration_and_load`: off, written events carry no `moving_time` and no
      `icu_training_load`, so no answer carries them.
    - `bulk_delete_matches_id`: off, a bulk delete by id deletes nothing and answers 0.
    - `delete_event_refused_with`: a status, such as 403, that every
      `DELETE .../events/{id}` is answered with, deleting nothing.
    - `rate_limit_headers`: headers, such as `X-RateLimit-Limit`, put on every answer.

    Failures on demand: requests are numbered from 1 in the order received, and
    `fault_at(number, fault)` makes one go wrong; `fault_every(call, fault)` makes
    every request for a call go wrong until `stop_faults`. See `Fault`.
    """

    def __init__(
        self,
        *,
        timezone: str | None = None,
        first_event_id: int = FIRST_EVENT_ID,
        upsert_matches_external_id: bool = True,
        bulk_delete_matches_external_id: bool = True,
        keeps_external_id: bool = True,
        upsert_matches_uid: bool = True,
        keeps_sent_uid: bool = True,
        keeps_indoor: bool = True,
        answers_duration_and_load: bool = True,
        bulk_delete_matches_id: bool = True,
        delete_event_refused_with: int | None = None,
        rate_limit_headers: Mapping[str, str] | None = None,
    ) -> None:
        self.requests: list[httpx2.Request] = []
        self.sleeps: list[float] = []
        self.violations: list[str] = []
        self._upsert_matches_external_id = upsert_matches_external_id
        self._bulk_delete_matches_external_id = bulk_delete_matches_external_id
        self._keeps_external_id = keeps_external_id
        self._upsert_matches_uid = upsert_matches_uid
        self._keeps_sent_uid = keeps_sent_uid
        self._keeps_indoor = keeps_indoor
        self._answers_duration_and_load = answers_duration_and_load
        self._bulk_delete_matches_id = bulk_delete_matches_id
        self._delete_event_refused_with = delete_event_refused_with
        self._rate_limit_headers = dict(rate_limit_headers or {})
        self._athlete: dict[str, Any] = dict(payloads.ATHLETE)
        if timezone is not None:
            self._athlete["timezone"] = timezone
        self._events: dict[int, dict[str, Any]] = {}
        self._next_id = first_event_id
        self._uids_made = 0
        self._clock = CLOCK_START
        # The athlete's own events, as added: id and `updated` stamp.
        self._own: dict[int, str] = {}
        self._faults_at: dict[int, Fault] = {}
        self._faults_every: dict[Call, Fault] = {}

    # --- for tests ---------------------------------------------------------------------

    def sleep(self, seconds: float) -> None:
        """Hand this to a client or a command as its sleep: it only records the wait."""
        self.sleeps.append(seconds)

    @property
    def writes(self) -> list[httpx2.Request]:
        """Every request received that is not a GET, in order."""
        return [request for request in self.requests if request.method != "GET"]

    @property
    def events(self) -> list[dict[str, Any]]:
        """A copy of every event the calendar holds, by id."""
        return [deepcopy(self._events[event_id]) for event_id in sorted(self._events)]

    def event(self, event_id: int) -> dict[str, Any] | None:
        """A copy of one event, or None when the calendar does not hold it."""
        event = self._events.get(event_id)
        return None if event is None else deepcopy(event)

    def events_on(self, day: date) -> list[dict[str, Any]]:
        """A copy of every event whose local days include this one."""
        return [event for event in self.events if _on_days(event, day, day)]

    def with_external_id(self, external_id: str) -> list[dict[str, Any]]:
        """A copy of every event that carries this external_id."""
        return [event for event in self.events if event["external_id"] == external_id]

    def add(
        self,
        *,
        start_date_local: str,
        category: str = "NOTE",
        name: str = "Invented note",
        **fields: Any,
    ) -> dict[str, Any]:
        """Put a made-up event of the athlete's own on the calendar; returns a copy.

        A note, or a workout planned by hand: not sent by the application, so
        nothing the application does may change it (see `own_events`). `fields`
        sets any other field, such as `end_date_local`, `description`, or an
        `external_id` and `oauth_client_id` of another application. Its duration
        is not worked out. Not a request: it is not in `requests`.
        """
        event = {
            **_EMPTY_EVENT,
            "uid": self._make_uid(),
            "athlete_id": self._athlete["id"],
            "category": category,
            "name": name,
            "start_date_local": start_date_local,
            **fields,
        }
        event["id"] = self._make_id()
        event["updated"] = self._tick()
        self._events[event["id"]] = event
        self._own[event["id"]] = event["updated"]
        return deepcopy(event)

    def edit_as_the_athlete(self, event_id: int, **fields: Any) -> dict[str, Any]:
        """Change fields of an event held, as the athlete would in Intervals.icu; returns a copy.

        A field set to None is made null; the event's `updated` stamp moves.
        Not a request: it is not in `requests`. For the check for outside edits
        (step 21 of stage 3).
        """
        event = self._events[event_id]
        event.update(fields)
        event["updated"] = self._tick()
        return deepcopy(event)

    def delete_as_the_athlete(self, event_id: int) -> None:
        """Delete an event held, as the athlete would in Intervals.icu. Not a request."""
        del self._events[event_id]

    def own_events(self) -> dict[int, str]:
        """The athlete's own events still on the calendar: id and `updated` stamp.

        Taken before and after, two of these compare equal only when none of the
        athlete's own events was deleted or written in between.
        """
        return {
            event_id: self._events[event_id]["updated"]
            for event_id in self._own
            if event_id in self._events
        }

    def assert_own_events_untouched(self) -> None:
        """Raise AssertionError unless every event of the athlete's own is as it was added."""
        now = self.own_events()
        gone = sorted(set(self._own) - set(now))
        changed = sorted(event_id for event_id in now if now[event_id] != self._own[event_id])
        if gone or changed:
            raise AssertionError(
                "the athlete's own events were touched:"
                f" gone: {_ids(gone)}; changed: {_ids(changed)}"
            )

    def connect(self, *, allow_writes: bool = False, **options: Any) -> IntervalsClient:
        """A real client whose every request comes to this calendar.

        It cannot write unless `allow_writes=True`, as in the application.
        `options` go to IntervalsClient, such as `athlete_id`.
        """
        return IntervalsClient(
            API_KEY,
            transport=httpx2.MockTransport(self.handle),
            sleep=self.sleep,
            allow_writes=allow_writes,
            **options,
        )

    # --- the transport -----------------------------------------------------------------

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        """Answer one request as the calendar would; give it to httpx2.MockTransport.

        In order: the request is recorded and numbered; a violation is recorded and
        raised, whatever fault was arranged; then a fault arranged for its number,
        or else for its call, takes effect; otherwise the request is applied.
        """
        self.requests.append(request)
        number = len(self.requests)
        call, event_id = self._call_of(request)
        fault = self._faults_at.pop(number, None) or self._faults_every.get(call)
        if fault is None:
            return self._apply(call, event_id, request)
        if fault.kind == "answer":
            headers = {**self._rate_limit_headers, **fault.headers}
            return httpx2.Response(
                fault.status, json={"error": "made up: failure on demand"}, headers=headers
            )
        if fault.kind == "before":
            assert fault.error is not None
            raise fault.error
        self._apply(call, event_id, request)
        if fault.kind == "cut":
            assert fault.error is not None
            raise fault.error
        if fault.text is not None:
            return httpx2.Response(200, text=fault.text, headers=self._rate_limit_headers)
        return self._response(200, fault.body)

    @property
    def next_request_number(self) -> int:
        """The number the next request will have; requests are numbered from 1."""
        return len(self.requests) + 1

    def fault_at(self, number: int, fault: Fault) -> None:
        """Make request number `number` (counted from 1) go wrong as `fault` says."""
        if number < self.next_request_number:
            raise ValueError(f"request {number} was already received")
        self._faults_at[number] = fault

    def fault_every(self, call: Call, fault: Fault) -> None:
        """Make every request for `call` go wrong from now on, until `stop_faults`.

        For instance `fault_every("list_events", Fault.answer(503))`: the calendar
        can no longer be read, and the other calls still work.
        """
        self._faults_every[call] = fault

    def stop_faults(self, call: Call | None = None) -> None:
        """End the faults arranged by call: for `call`, or for every call."""
        if call is None:
            self._faults_every.clear()
        else:
            self._faults_every.pop(call, None)

    def _call_of(self, request: httpx2.Request) -> tuple[Call, int | None]:
        """What the request asks for. A violation is recorded and raised here."""
        method, path = request.method, request.url.path
        where = f"{method} {path}"
        found = _ATHLETE_PATH.fullmatch(path)
        if found is None or found["athlete"] not in ("0", self._athlete["id"]):
            self._violation(f"{where}: not a call this calendar knows")
        rest = found["rest"] or ""
        if rest == "" and method == "GET":
            return "get_athlete", None
        if rest == "/events":
            if method in ("DELETE", "PUT"):
                self._violation(
                    f"{where}: changes every event of a period, which the application never does"
                )
            if method == "GET":
                params = request.url.params
                if not params.get("oldest") or not params.get("newest"):
                    self._violation(f"{where}: a list of events must give both days")
                return "list_events", None
        if rest == "/events/bulk" and method == "POST":
            self._check_flags(request, where)
            return "upsert_events", None
        if rest == "/events/bulk-delete" and method == "PUT":
            self._check_entries(request, where)
            return "bulk_delete", None
        one = _ONE_EVENT.fullmatch(rest)
        if one is not None and method in ("PUT", "DELETE"):
            if method == "DELETE" and request.url.params:
                names = ", ".join(sorted(request.url.params.keys()))
                self._violation(f"{where}: a query ({names}), which can delete other events too")
            return ("update_event" if method == "PUT" else "delete_event"), int(one["id"])
        self._violation(f"{where}: not a call this calendar knows")

    def _check_flags(self, request: httpx2.Request, where: str) -> None:
        params = request.url.params
        if any(params.get(flag) not in ("true", "false") for flag in _FLAGS):
            self._violation(
                f"{where}: a bulk create must give its three flags"
                f" ({', '.join(_FLAGS)}), each true or false"
            )

    def _check_entries(self, request: httpx2.Request, where: str) -> None:
        entries = _body(request)
        if not isinstance(entries, list):
            return  # answered 422 when applied
        for entry in entries:
            if isinstance(entry, dict) and ("id" in entry) == ("external_id" in entry):
                self._violation(
                    f"{where}: each bulk-delete entry must hold exactly one of id and external_id"
                )

    def _violation(self, sentence: str) -> NoReturn:
        self.violations.append(sentence)
        raise AssertionError(sentence)

    def _apply(self, call: Call, event_id: int | None, request: httpx2.Request) -> httpx2.Response:
        if call == "get_athlete":
            return self._response(200, self._athlete)
        if call == "list_events":
            return self._list(request)
        if call == "upsert_events":
            return self._upsert(request)
        if call == "bulk_delete":
            return self._bulk_delete(request)
        assert event_id is not None
        if call == "update_event":
            return self._update(event_id, request)
        return self._delete(event_id)

    # --- the calls ---------------------------------------------------------------------

    def _list(self, request: httpx2.Request) -> httpx2.Response:
        params = request.url.params
        try:
            oldest = date.fromisoformat(params["oldest"])
            newest = date.fromisoformat(params["newest"])
        except ValueError:
            return self._unprocessable()
        listed = [event for event in self.events if _on_days(event, oldest, newest)]
        listed.sort(key=lambda event: (event["start_date_local"], event["id"]))
        if categories := params.get("category"):
            wanted = set(categories.split(","))
            listed = [event for event in listed if event["category"] in wanted]
        if fields := params.get("fields"):
            names = fields.split(",")
            listed = [
                {name: event[name] for name in names if event.get(name) is not None}
                for event in listed
            ]
        return self._response(200, listed)

    def _upsert(self, request: httpx2.Request) -> httpx2.Response:
        params = request.url.params
        upsert = params["upsert"] == "true"
        upsert_on_uid = params["upsertOnUid"] == "true"
        sent = _body(request)
        if not isinstance(sent, list) or not all(
            isinstance(fields, dict) and _local_time(fields.get("start_date_local"))
            for fields in sent
        ):
            return self._unprocessable()
        written = []
        for fields in sent:
            target = None
            if upsert:
                if self._upsert_matches_external_id:
                    target = self._matching_external_id(fields.get("external_id"))
            elif upsert_on_uid and self._upsert_matches_uid:
                target = self._matching_uid(fields.get("uid"))
            written.append(self._write(fields, target))
        return self._response(200, written)

    def _bulk_delete(self, request: httpx2.Request) -> httpx2.Response:
        entries = _body(request)
        if not isinstance(entries, list) or not all(_entry(entry) for entry in entries):
            return self._unprocessable()
        deleted = 0
        for entry in entries:
            doomed: list[int] = []
            if "id" in entry:
                if self._bulk_delete_matches_id and entry["id"] in self._events:
                    doomed = [entry["id"]]
            elif self._bulk_delete_matches_external_id:
                doomed = [event["id"] for event in self._ours(entry["external_id"])]
            for event_id in doomed:
                del self._events[event_id]
            deleted += len(doomed)
        return self._response(200, {"eventsDeleted": deleted})

    def _update(self, event_id: int, request: httpx2.Request) -> httpx2.Response:
        fields = _body(request)
        if not isinstance(fields, dict) or (
            "start_date_local" in fields and not _local_time(fields["start_date_local"])
        ):
            return self._unprocessable()
        target = self._events.get(event_id)
        if target is None:
            return self._not_found()
        return self._response(200, self._write(fields, target))

    def _delete(self, event_id: int) -> httpx2.Response:
        if self._delete_event_refused_with is not None:
            return self._response(self._delete_event_refused_with, {"error": "made up: refused"})
        if event_id not in self._events:
            return self._not_found()
        del self._events[event_id]
        return self._response(200, {})

    # --- the events --------------------------------------------------------------------

    def _ours(self, external_id: object) -> list[dict[str, Any]]:
        """Stored events with this external_id, made by the same application as the caller.

        The description's condition is "created by the same OAuth application". A
        personal key belongs to none, so the events that qualify are those with no
        oauth_client_id: an event another application sent never does.
        """
        if not isinstance(external_id, str) or not external_id:
            return []
        return [
            event
            for event in (self._events[event_id] for event_id in sorted(self._events))
            if event["external_id"] == external_id and event["oauth_client_id"] is None
        ]

    def _matching_external_id(self, external_id: object) -> dict[str, Any] | None:
        matching = self._ours(external_id)
        return matching[0] if matching else None

    def _matching_uid(self, uid: object) -> dict[str, Any] | None:
        if not isinstance(uid, str) or not uid:
            return None
        for event_id in sorted(self._events):
            if self._events[event_id]["uid"] == uid:
                return self._events[event_id]
        return None

    def _write(self, fields: Mapping[str, Any], target: dict[str, Any] | None) -> dict[str, Any]:
        """Create an event from what was sent, or update `target`; returns a copy."""
        sent = {name: value for name, value in fields.items() if name not in _SERVER_FIELDS}
        uid = sent.pop("uid", None)
        if target is None:
            event = {
                **_EMPTY_EVENT,
                "id": self._make_id(),
                "uid": uid if self._keeps_sent_uid and isinstance(uid, str) and uid else None,
                "athlete_id": self._athlete["id"],
            }
            event["uid"] = event["uid"] or self._make_uid()
        else:
            # An update keeps the id and the uid.
            event = target
        event.update(sent)
        if not self._keeps_external_id:
            event["external_id"] = None
        if not self._keeps_indoor:
            event["indoor"] = None
        if self._answers_duration_and_load:
            minutes = _minutes_of_steps(event.get("description"))
            event["moving_time"] = minutes * 60
            # Made up: one point of load a minute.
            event["icu_training_load"] = minutes
        else:
            event.pop("moving_time", None)
            event.pop("icu_training_load", None)
        event["updated"] = self._tick()
        self._events[event["id"]] = event
        return deepcopy(event)

    def _make_id(self) -> int:
        event_id = self._next_id
        self._next_id += 1
        return event_id

    def _make_uid(self) -> str:
        self._uids_made += 1
        return f"5e4d0000-0000-4000-8000-{self._uids_made:012d}"

    def _tick(self) -> str:
        self._clock += timedelta(seconds=1)
        return self._clock.isoformat(timespec="milliseconds")

    def _response(self, status: int, payload: Any) -> httpx2.Response:
        return httpx2.Response(status, json=payload, headers=self._rate_limit_headers)

    def _unprocessable(self) -> httpx2.Response:
        return self._response(422, {"error": "made up: the request could not be read"})

    def _not_found(self) -> httpx2.Response:
        return self._response(404, {"error": "made up: no such event"})


def _ids(event_ids: list[int]) -> str:
    return ", ".join(str(event_id) for event_id in event_ids) or "none"


def _body(request: httpx2.Request) -> Any:
    try:
        return json.loads(request.content)
    except ValueError:
        return None


def _entry(entry: object) -> bool:
    """A bulk-delete entry the calendar can read (holding one key is checked before)."""
    if not isinstance(entry, dict):
        return False
    if "id" in entry:
        return isinstance(entry["id"], int) and not isinstance(entry["id"], bool)
    return isinstance(entry.get("external_id"), str)


def _local_time(value: object) -> bool:
    """A local wall-clock time as the API takes it: `2027-02-01T07:00:00`, no zone."""
    if not isinstance(value, str):
        return False
    try:
        return datetime.fromisoformat(value).utcoffset() is None
    except ValueError:
        return False


def _on_days(event: Mapping[str, Any], oldest: date, newest: date) -> bool:
    """True when the event's local days, start to end, meet the range (both ends in)."""
    start = datetime.fromisoformat(event["start_date_local"]).date()
    end = start
    if event.get("end_date_local"):
        end = max(start, datetime.fromisoformat(event["end_date_local"]).date())
    return start <= newest and end >= oldest


def _minutes_of_steps(description: object) -> int:
    """The minutes of the step lines `- <n>m ...`; every other line counts for nothing.

    Enough for a simple workout. A repeat (`5x`) is not multiplied out.
    """
    if not isinstance(description, str):
        return 0
    return sum(
        int(step["minutes"])
        for line in description.splitlines()
        if (step := _STEP_OF_MINUTES.match(line.strip()))
    )
